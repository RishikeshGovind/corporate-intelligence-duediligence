"""End-to-end investigation pipeline and mandatory human-review gate."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import generate_investigation_brief
from app.analysis.anomalies import detect_corporate_anomalies
from app.analysis.financials import analyse_financials_and_filings
from app.analysis.timeline import build_filing_timeline, extract_eccta_identity_verification
from app.auth.dependencies import Actor
from app.connectors.companies_house import CompaniesHouseClient
from app.connectors.identification import normalise_company_number
from app.db.models import Finding, Investigation
from app.evidence.store import add_evidence, append_audit_event
from app.ownership.graph import build_ownership_graph
from app.resolution.resolver import analyse_connected_companies, resolve_person_records
from app.review.gates import (
    GateTransitionError,
    confirm_gate,
    init_gates,
    is_release_gate_confirmed,
    reopen_gate,
)
from app.screening.ingestion import load_persisted_sanctions_records
from app.screening.matcher import ScreenedSubject, screen_subject
from app.screening.pep import PEPRecord, screen_pep
from app.screening.sources import SanctionsRecord

logger = logging.getLogger(__name__)

ReviewDecisionStatus = Literal[
    "confirmed",
    "rejected",
    "requires_further_investigation",
    "insufficient_evidence",
]


async def run_company_investigation(
    db: AsyncSession,
    *,
    company_number: str,
    actor: Actor,
    ch_client: CompaniesHouseClient | None = None,
    sanctions_records: list[SanctionsRecord] | None = None,
    pep_records: list[PEPRecord] | None = None,
) -> Investigation:
    """Execute the full public-data investigation pipeline and stop at human review."""
    norm_num = normalise_company_number(company_number)
    inv_id = f"inv-{uuid.uuid4().hex[:12]}"
    client = ch_client or CompaniesHouseClient(db=db)

    bundle = await client.fetch_full_company_bundle(norm_num)
    profile_wrap = bundle.get("profile") or {}
    profile = profile_wrap.get("data") or {}
    company_name = str(profile.get("company_name") or norm_num)

    inv = Investigation(
        id=inv_id,
        company_number=norm_num,
        company_name=company_name,
        status="pending_review",
        created_by=actor.actor_id,
        profile_json=profile,
        officers_json=bundle.get("officers"),
        pscs_json=bundle.get("pscs"),
        filings_json=bundle.get("filing_history"),
        charges_json=bundle.get("charges"),
        insolvency_json=bundle.get("insolvency"),
        gates_json=init_gates(),
    )
    db.add(inv)
    await db.flush()

    # 1. Persist core Companies House evidence records
    ev_profile = await add_evidence(
        db,
        investigation_id=inv_id,
        subject_entity_id=f"company:{norm_num}",
        claim_type="company_profile",
        claim_value=f"{company_name} ({norm_num}) — status: {profile.get('company_status', 'unknown')}",
        source_organisation="UK Companies House",
        source_url=str(profile_wrap.get("source_url") or ""),
        source_record_id=norm_num,
        publication_date=profile.get("date_of_creation"),
        source_extract=profile,
    )

    # 2. Build BODS-compatible ownership graph
    ownership = await build_ownership_graph(
        bundle,
        fetch_company_bundle=client.fetch_full_company_bundle,
    )
    inv.ownership_json = ownership.model_dump()

    ev_ownership = await add_evidence(
        db,
        investigation_id=inv_id,
        subject_entity_id=f"company:{norm_num}",
        claim_type="ownership_graph",
        claim_value=f"{len(ownership.nodes)} nodes, {len(ownership.edges)} edges, {len(ownership.warnings)} warning(s)",
        source_organisation="UK Companies House",
        source_url=str((bundle.get("pscs") or {}).get("source_url") or ""),
        source_record_id=norm_num,
        source_extract={"warnings": [w.model_dump() for w in ownership.warnings]},
        extraction_method="derived_calculation",
    )

    # 3. Officer & connected-company intelligence
    officer_items = (bundle.get("officers") or {}).get("items") or []
    appointments_by_officer: dict[str, list[dict[str, Any]]] = {}
    officer_ids_to_fetch: list[str] = []
    for off in officer_items[:10]:  # bounded to avoid excessive API calls on large boards
        links = off.get("links") or {}
        app_link = str((links.get("officer") or {}).get("appointments") or "")
        if "/officers/" in app_link:
            off_id = app_link.split("/")[2]
            if off_id and off_id not in officer_ids_to_fetch:
                officer_ids_to_fetch.append(off_id)

    async def _fetch_appts(off_id: str) -> tuple[str, list[dict[str, Any]]]:
        try:
            appts = await client.get_officer_appointments(off_id)
            return off_id, appts.get("items") or []
        except Exception as exc:
            logger.warning("Failed to fetch appointments for officer %s: %s", off_id, exc)
            return off_id, []

    if officer_ids_to_fetch:
        appt_results = await asyncio.gather(*(_fetch_appts(oid) for oid in officer_ids_to_fetch))
        appointments_by_officer = dict(appt_results)

    connected = analyse_connected_companies(norm_num, officer_items, appointments_by_officer)
    inv.connected_entities_json = connected

    # 4. Sanctions & PEP screening
    subjects: list[ScreenedSubject] = [
        ScreenedSubject(
            subject_id=f"company:{norm_num}",
            entity_type="entity",
            name=company_name,
            identifiers=[norm_num],
        )
    ]
    for off in officer_items:
        dob = off.get("date_of_birth") or {}
        subjects.append(
            ScreenedSubject(
                subject_id=f"officer:{off.get('name', '')}",
                entity_type="individual",
                name=str(off.get("name") or ""),
                date_of_birth_year=dob.get("year"),
                date_of_birth_month=dob.get("month"),
                nationality=off.get("nationality"),
            )
        )
    for node in ownership.nodes:
        if node.get("kind") == "person":
            subjects.append(
                ScreenedSubject(
                    subject_id=str(node["id"]),
                    entity_type="individual",
                    name=str(node.get("label") or ""),
                    date_of_birth_year=node.get("birth_year"),
                    date_of_birth_month=node.get("birth_month"),
                    nationality=node.get("nationality"),
                )
            )

    active_sanctions = (
        sanctions_records
        if sanctions_records is not None
        else await load_persisted_sanctions_records(db)
    )
    sanctions_results = [
        screen_subject(s, active_sanctions).model_dump() for s in subjects
    ]
    pep_results = [
        m.model_dump() for s in subjects for m in screen_pep(s, pep_records or [])
    ]
    inv.screening_json = {
        "sanctions": sanctions_results,
        "pep": pep_results,
        "sanctions_records_loaded": len(active_sanctions),
    }

    if not active_sanctions:
        ev_screening = await add_evidence(
            db,
            investigation_id=inv_id,
            subject_entity_id=f"company:{norm_num}",
            claim_type="source_gap",
            claim_value=(
                f"Sanctions screening gap: 0 official sanctions records loaded in database; "
                f"{len(subjects)} subject(s) could not be screened against live watchlists."
            ),
            source_organisation="Official Sanctions & PEP Screening Engine",
            source_record_id=norm_num,
            source_extract={"subject_count": len(subjects), "records_loaded": 0},
            extraction_method="derived_calculation",
            verification_status="unverified_gap",
        )
    else:
        ev_screening = await add_evidence(
            db,
            investigation_id=inv_id,
            subject_entity_id=f"company:{norm_num}",
            claim_type="sanctions_and_pep_screening",
            claim_value=(
                f"Screened {len(subjects)} subject(s) against {len(active_sanctions)} official "
                f"sanctions record(s); {len(pep_results)} PEP candidate(s)"
            ),
            source_organisation="Official Sanctions & PEP Screening Engine",
            source_record_id=norm_num,
            source_extract={"subject_count": len(subjects), "records_loaded": len(active_sanctions)},
            extraction_method="derived_calculation",
        )

    # 5. Financial, filing timeline & ECCTA analysis
    filing_items = (bundle.get("filing_history") or {}).get("items") or []
    psc_items = (bundle.get("pscs") or {}).get("items") or []
    timeline = [t.model_dump() for t in build_filing_timeline(filing_items)]
    eccta_summary = extract_eccta_identity_verification(officer_items, psc_items)
    if inv.filings_json is not None:
        inv.filings_json = {**inv.filings_json, "timeline": timeline}
    if inv.officers_json is not None:
        inv.officers_json = {**inv.officers_json, "eccta_summary": eccta_summary}

    charges_items = (bundle.get("charges") or {}).get("items") or []
    fin = analyse_financials_and_filings(
        profile=profile,
        filings=filing_items,
        charges=charges_items,
        insolvency=(bundle.get("insolvency") or {}).get("data") or {},
    )
    inv.financials_json = fin
    inv.adverse_json = {"items": []}

    ev_fin = await add_evidence(
        db,
        investigation_id=inv_id,
        subject_entity_id=f"company:{norm_num}",
        claim_type="financial_and_filing_analysis",
        claim_value=f"{len(fin['indicators'])} financial/filing indicator(s) identified",
        source_organisation="UK Companies House",
        source_url=str((bundle.get("filing_history") or {}).get("source_url") or ""),
        source_record_id=norm_num,
        source_extract=fin,
        extraction_method="derived_calculation",
    )
    ev_charges = await add_evidence(
        db,
        investigation_id=inv_id,
        subject_entity_id=f"company:{norm_num}",
        claim_type="registered_charges",
        claim_value=f"{len(charges_items)} registered charge(s) ({fin['charges_summary']['outstanding']} outstanding)",
        source_organisation="UK Companies House",
        source_url=str((bundle.get("charges") or {}).get("source_url") or ""),
        source_record_id=norm_num,
        source_extract={"charges_summary": fin["charges_summary"]},
        extraction_method="direct_source",
    )
    ev_officers = await add_evidence(
        db,
        investigation_id=inv_id,
        subject_entity_id=f"company:{norm_num}",
        claim_type="officers_and_appointments",
        claim_value=f"{len(officer_items)} officer(s), {len(connected.get('connected_companies') or [])} connected company(ies)",
        source_organisation="UK Companies House",
        source_url=str((bundle.get("officers") or {}).get("source_url") or ""),
        source_record_id=norm_num,
        source_extract={"connected_count": len(connected.get("connected_companies") or [])},
        extraction_method="direct_source",
    )

    # 6. Create structured Findings for Human Review Queue
    findings_to_create: list[Finding] = []
    for w in ownership.warnings:
        findings_to_create.append(
            Finding(
                id=f"f-{uuid.uuid4().hex[:10]}",
                investigation_id=inv_id,
                category="ownership",
                severity="medium" if w.code in ("overseas_corporate_psc", "circular_ownership_detected") else "low",
                title=f"Ownership notice: {w.code}",
                description=w.message,
                confidence="high",
                source="UK Companies House PSC Register",
                explanation=w.message,
                evidence_ids_json=[ev_ownership.id],
                review_status="pending_review",
            )
        )

    for ind in fin["indicators"]:
        ind_ev_id = ev_charges.id if ind["code"] == "outstanding_charges" else ev_fin.id
        ind_source = (
            "UK Companies House Charges Register"
            if ind["code"] == "outstanding_charges"
            else "UK Companies House Filings & Charges"
        )
        findings_to_create.append(
            Finding(
                id=f"f-{uuid.uuid4().hex[:10]}",
                investigation_id=inv_id,
                category="financial_filing",
                severity=ind["severity"],
                title=ind["title"],
                description=ind["description"],
                confidence="high",
                source=ind_source,
                explanation=ind["description"],
                evidence_ids_json=[ind_ev_id],
                review_status="pending_review",
            )
        )

    for sr in sanctions_results:
        for cand in sr.get("candidates") or []:
            findings_to_create.append(
                Finding(
                    id=f"f-{uuid.uuid4().hex[:10]}",
                    investigation_id=inv_id,
                    category="sanctions",
                    severity="high" if cand["human_review_status"] == "strong_potential_match" else "medium",
                    title=f"Potential sanctions match: {cand['screened_entity_name']} -> {cand['candidate_name']}",
                    description=cand["explanation"],
                    confidence="medium",
                    source=cand["source_list"],
                    explanation=cand["explanation"],
                    matching_attributes_json={
                        "matching": cand["matching_attributes"],
                        "conflicting": cand["conflicting_attributes"],
                        "score": cand["match_score"],
                    },
                    evidence_ids_json=[ev_screening.id],
                    review_status="pending_review",
                )
            )

    # 5b. Corporate anomalies & disqualified-officer cross-check
    anomalies = detect_corporate_anomalies(
        company_number=norm_num,
        profile=profile,
        filings=filing_items,
        connected_companies=connected.get("connected_companies") or [],
        eccta_summary=eccta_summary,
    )
    async def _check_disqualified(off: dict[str, Any]) -> list[dict[str, Any]]:
        off_name = str(off.get("name") or "")
        if not off_name:
            return []
        matches: list[dict[str, Any]] = []
        try:
            disq_res = await client.search_disqualified_officers(off_name)
            for cand in disq_res.get("items") or []:
                res = resolve_person_records(off, cand)
                if res.classification in ("confirmed_same_record", "probable_match"):
                    matches.append(
                        {
                            "officer_name": off_name,
                            "candidate_name": cand.get("title") or cand.get("name") or off_name,
                            "classification": res.classification,
                            "confidence": res.confidence_score,
                            "matching_attributes": res.matching_attributes,
                        }
                    )
        except Exception as exc:
            logger.warning("Disqualified officer search failed for '%s': %s", off_name, exc)
        return matches

    disq_batches = await asyncio.gather(*(_check_disqualified(off) for off in officer_items[:5]))
    disq_matches: list[dict[str, Any]] = [m for batch in disq_batches for m in batch]

    for dm in disq_matches:
        findings_to_create.append(
            Finding(
                id=f"f-{uuid.uuid4().hex[:10]}",
                investigation_id=inv_id,
                category="disqualification",
                severity="high",
                title=f"Potential disqualified officer match: {dm['officer_name']}",
                description=f"Matched CH disqualified-officers register ({dm['classification']}, score {dm['confidence']}).",
                confidence="medium",
                source="UK Companies House Disqualified Officers",
                explanation=f"Matching attributes: {', '.join(dm['matching_attributes'])}.",
                evidence_ids_json=[ev_profile.id],
                review_status="pending_review",
            )
        )

    for anom in anomalies:
        anom_ev_id = (
            ev_officers.id
            if "dissolved" in anom.code or "officer" in anom.code
            else ev_fin.id
        )
        findings_to_create.append(
            Finding(
                id=f"f-{uuid.uuid4().hex[:10]}",
                investigation_id=inv_id,
                category="corporate_anomaly",
                severity=anom.severity,
                title=anom.title,
                description=anom.description,
                confidence="high",
                source="UK Companies House",
                explanation=anom.description,
                evidence_ids_json=[anom_ev_id],
                review_status="pending_review",
            )
        )

    if not findings_to_create:
        findings_to_create.append(
            Finding(
                id=f"f-{uuid.uuid4().hex[:10]}",
                investigation_id=inv_id,
                category="corporate_profile",
                severity="low",
                title=f"Standard corporate profile verification: {company_name}",
                description=f"Company {norm_num} is '{profile.get('company_status', 'unknown')}'. Confirm profile and close review.",
                confidence="high",
                source="UK Companies House",
                explanation="Baseline human verification gate.",
                evidence_ids_json=[ev_profile.id],
                review_status="pending_review",
            )
        )

    for f in findings_to_create:
        db.add(f)
    await db.flush()

    # 7. Run AI Investigation Brief with mechanical citation validation
    unresolved = [w.message for w in ownership.warnings]
    packet = {
        "investigation_id": inv_id,
        "company_number": norm_num,
        "company_name": company_name,
        "evidence": [
            {"id": ev_profile.id, "claim_type": ev_profile.claim_type, "claim_value": ev_profile.claim_value},
            {"id": ev_ownership.id, "claim_type": ev_ownership.claim_type, "claim_value": ev_ownership.claim_value},
            {"id": ev_screening.id, "claim_type": ev_screening.claim_type, "claim_value": ev_screening.claim_value},
            {"id": ev_fin.id, "claim_type": ev_fin.claim_type, "claim_value": ev_fin.claim_value},
        ],
        "default_unresolved_questions": unresolved,
    }
    brief = await generate_investigation_brief(packet)
    inv.agent_brief_json = brief.model_dump()
    inv.unresolved_questions_json = brief.unresolved_questions or unresolved
    inv.risk_indicators_json = fin["indicators"] + [a.model_dump() for a in anomalies]

    await append_audit_event(
        db,
        investigation_id=inv_id,
        event_type="investigation_completed_pending_review",
        actor_id=actor.actor_id,
        actor_role=actor.role,
        new_status="pending_review",
        comments=f"Collected {len(findings_to_create)} finding(s) awaiting mandatory human review.",
        evidence_ids=[ev_profile.id, ev_ownership.id, ev_screening.id, ev_fin.id],
    )
    await db.commit()
    await db.refresh(inv)
    return inv


async def record_finding_review(
    db: AsyncSession,
    *,
    investigation_id: str,
    finding_id: str,
    decision: ReviewDecisionStatus,
    comments: str,
    reviewer: Actor,
) -> Finding:
    """Record a mandatory human reviewer decision and append to the tamper-evident audit chain."""
    finding = await db.get(Finding, finding_id)
    if finding is None or finding.investigation_id != investigation_id:
        raise ValueError("Finding not found for this investigation.")

    prev_status = finding.review_status
    finding.review_status = decision
    finding.reviewer_id = reviewer.actor_id
    finding.reviewer_notes = comments
    finding.reviewed_at = datetime.now(UTC)

    await append_audit_event(
        db,
        investigation_id=investigation_id,
        finding_id=finding_id,
        event_type="human_finding_review",
        actor_id=reviewer.actor_id,
        actor_role=reviewer.role,
        previous_status=prev_status,
        new_status=decision,
        comments=comments,
        evidence_ids=finding.evidence_ids_json,
    )

    # Update investigation status if all findings have been reviewed
    stmt = select(Finding).where(Finding.investigation_id == investigation_id)
    res = await db.execute(stmt)
    all_findings = list(res.scalars().all())
    inv = await db.get(Investigation, investigation_id)
    if inv is not None:
        if any(f.review_status == "requires_further_investigation" for f in all_findings):
            inv.status = "escalated"
        elif all(f.review_status != "pending_review" for f in all_findings) and is_release_gate_confirmed(
            inv.gates_json
        ):
            inv.status = "reviewed"

    await db.commit()
    await db.refresh(finding)
    return finding


async def confirm_review_gate(
    db: AsyncSession,
    *,
    investigation_id: str,
    gate_id: str,
    keyword: str,
    reviewer: Actor,
) -> dict[str, dict[str, Any]]:
    """Confirm an ordered human-review gate and log to the tamper-evident audit chain."""
    inv = await db.get(Investigation, investigation_id)
    if inv is None:
        raise ValueError("Investigation not found.")

    gates = inv.gates_json or init_gates()
    prev_status = (gates.get(gate_id) or {}).get("status", "pending")
    updated = confirm_gate(gates, gate_id=gate_id, keyword=keyword, actor_id=reviewer.actor_id)
    inv.gates_json = updated

    if gate_id == "G5_RELEASE":
        f_res = await db.execute(select(Finding).where(Finding.investigation_id == investigation_id))
        all_findings = list(f_res.scalars().all())
        if any(f.review_status == "pending_review" for f in all_findings):
            raise GateTransitionError(
                "Cannot confirm G5_RELEASE while findings remain pending_review."
            )
        if keyword == "escalate-report" or any(
            f.review_status == "requires_further_investigation" for f in all_findings
        ):
            inv.status = "escalated"
        else:
            inv.status = "reviewed"

    await append_audit_event(
        db,
        investigation_id=investigation_id,
        event_type=f"gate_confirmed:{gate_id}",
        actor_id=reviewer.actor_id,
        actor_role=reviewer.role,
        previous_status=prev_status,
        new_status="confirmed",
        comments=f"Gate {gate_id} confirmed with keyword '{keyword}'.",
    )
    await db.commit()
    return updated


async def reopen_review_gate(
    db: AsyncSession,
    *,
    investigation_id: str,
    gate_id: str,
    reason: str,
    reviewer: Actor,
) -> dict[str, dict[str, Any]]:
    """Reopen a human-review gate and reset downstream gates."""
    inv = await db.get(Investigation, investigation_id)
    if inv is None:
        raise ValueError("Investigation not found.")

    gates = inv.gates_json or init_gates()
    prev_status = (gates.get(gate_id) or {}).get("status", "pending")
    updated = reopen_gate(gates, gate_id=gate_id, reason=reason)
    inv.gates_json = updated
    inv.status = "pending_review"

    await append_audit_event(
        db,
        investigation_id=investigation_id,
        event_type=f"gate_reopened:{gate_id}",
        actor_id=reviewer.actor_id,
        actor_role=reviewer.role,
        previous_status=prev_status,
        new_status="reopened",
        comments=reason,
    )
    await db.commit()
    return updated
