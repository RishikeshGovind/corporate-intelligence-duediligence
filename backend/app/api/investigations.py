"""API routes for investigations, human review queue, data sources, and report exports."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.adverse import AdverseCategory, AdverseInformationItem, DeterminationNature
from app.auth.dependencies import Actor, get_current_actor, require_reviewer
from app.connectors.companies_house import (
    CompaniesHouseConfigError,
    CompaniesHouseNotFoundError,
    CompaniesHouseRateLimitError,
    CompaniesHouseUpstreamError,
)
from app.db.models import AuditEvent, EvidenceRecord, Finding, Investigation
from app.db.session import get_db
from app.evidence.capture import capture_web_evidence
from app.evidence.store import add_evidence, append_audit_event
from app.reporting.generator import (
    render_bods_export,
    render_csv_evidence_register,
    render_html_report,
    render_json_report,
    render_pdf_report,
)
from app.review.gates import GateTransitionError, is_release_gate_confirmed
from app.review.service import (
    ReviewDecisionStatus,
    confirm_review_gate,
    record_finding_review,
    reopen_review_gate,
    run_company_investigation,
)
from app.screening.sources import OFFICIAL_DATA_SOURCES

router = APIRouter(tags=["investigations"])


class CreateInvestigationRequest(BaseModel):
    company_number: str = Field(..., min_length=2, max_length=16)


class ReviewFindingRequest(BaseModel):
    decision: ReviewDecisionStatus
    comments: str = Field(default="", max_length=2000)


@router.get("/data-sources")
async def list_data_sources() -> list[dict[str, Any]]:
    """Return the configured data-source registry with licensing and commercial status."""
    return [s.model_dump() for s in OFFICIAL_DATA_SOURCES]


@router.get("/investigations")
async def list_investigations(
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    """List investigations and dashboard summary counts."""
    res = await db.execute(select(Investigation).order_by(Investigation.created_at.desc()))
    invs = list(res.scalars().all())
    f_res = await db.execute(select(Finding))
    findings = list(f_res.scalars().all())

    return {
        "metrics": {
            "total_investigations": len(invs),
            "pending_human_review": sum(1 for i in invs if i.status == "pending_review"),
            "potential_sanctions_matches": sum(
                1 for f in findings if f.category == "sanctions" and f.review_status == "pending_review"
            ),
            "unresolved_ownership_chains": sum(
                len((i.ownership_json or {}).get("warnings") or []) for i in invs
            ),
            "high_priority_findings": sum(
                1 for f in findings if f.severity == "high" and f.review_status == "pending_review"
            ),
            "recently_completed_reports": sum(1 for i in invs if i.status in ("reviewed", "escalated")),
        },
        "items": [
            {
                "id": i.id,
                "company_number": i.company_number,
                "company_name": i.company_name,
                "status": i.status,
                "created_by": i.created_by,
                "created_at": i.created_at.isoformat(),
            }
            for i in invs
        ],
    }


@router.post("/investigations", status_code=status.HTTP_201_CREATED)
async def create_investigation(
    req: CreateInvestigationRequest,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    """Launch a public-data investigation for a UK company number."""
    try:
        inv = await run_company_investigation(db, company_number=req.company_number, actor=actor)
    except CompaniesHouseConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except CompaniesHouseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CompaniesHouseRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except CompaniesHouseUpstreamError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return {
        "id": inv.id,
        "company_number": inv.company_number,
        "company_name": inv.company_name,
        "status": inv.status,
    }


async def _load_full_investigation(db: AsyncSession, inv_id: str) -> dict[str, Any]:
    inv = await db.get(Investigation, inv_id)
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found.")

    ev_res = await db.execute(select(EvidenceRecord).where(EvidenceRecord.investigation_id == inv_id))
    evidence = [
        {
            "id": e.id,
            "investigation_id": e.investigation_id,
            "subject_entity_id": e.subject_entity_id,
            "claim_type": e.claim_type,
            "claim_value": e.claim_value,
            "source_organisation": e.source_organisation,
            "source_url": e.source_url,
            "source_record_id": e.source_record_id,
            "retrieval_timestamp": e.retrieval_timestamp.isoformat(),
            "publication_date": e.publication_date,
            "content_hash": e.content_hash,
            "extraction_method": e.extraction_method,
            "verification_status": e.verification_status,
        }
        for e in ev_res.scalars().all()
    ]

    f_res = await db.execute(select(Finding).where(Finding.investigation_id == inv_id))
    findings = [
        {
            "id": f.id,
            "category": f.category,
            "severity": f.severity,
            "title": f.title,
            "description": f.description,
            "confidence": f.confidence,
            "source": f.source,
            "explanation": f.explanation,
            "matching_attributes": f.matching_attributes_json,
            "evidence_ids": f.evidence_ids_json,
            "review_status": f.review_status,
            "reviewer_id": f.reviewer_id,
            "reviewer_notes": f.reviewer_notes,
            "reviewed_at": f.reviewed_at.isoformat() if f.reviewed_at else None,
        }
        for f in f_res.scalars().all()
    ]

    a_res = await db.execute(
        select(AuditEvent).where(AuditEvent.investigation_id == inv_id).order_by(AuditEvent.id.asc())
    )
    audit_events = [
        {
            "id": a.id,
            "finding_id": a.finding_id,
            "event_type": a.event_type,
            "actor_id": a.actor_id,
            "actor_role": a.actor_role,
            "previous_status": a.previous_status,
            "new_status": a.new_status,
            "comments": a.comments,
            "event_hash": a.event_hash,
            "created_at": a.created_at.isoformat(),
        }
        for a in a_res.scalars().all()
    ]

    brief = inv.agent_brief_json or {}
    return {
        "investigation_id": inv.id,
        "company_number": inv.company_number,
        "company_name": inv.company_name,
        "status": inv.status,
        "created_at": inv.created_at.isoformat(),
        "executive_summary": brief.get("executive_summary", ""),
        "agent_brief": brief,
        "profile": inv.profile_json or {},
        "officers": inv.officers_json or {},
        "pscs": inv.pscs_json or {},
        "ownership": inv.ownership_json or {},
        "connected_entities": inv.connected_entities_json or {},
        "filings": inv.filings_json or {},
        "charges": inv.charges_json or {},
        "insolvency": inv.insolvency_json or {},
        "financials": inv.financials_json or {},
        "screening": inv.screening_json or {},
        "adverse": inv.adverse_json or {},
        "risk_indicators": inv.risk_indicators_json or [],
        "unresolved_questions": inv.unresolved_questions_json or [],
        "gates": inv.gates_json or {},
        "release_ready": is_release_gate_confirmed(inv.gates_json) and inv.status != "pending_review",
        "findings": findings,
        "evidence": evidence,
        "audit_events": audit_events,
    }


@router.get("/investigations/{investigation_id}")
async def get_investigation(
    investigation_id: str,
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    """Return full investigation details, findings, evidence register, and audit trail."""
    return await _load_full_investigation(db, investigation_id)


@router.post("/investigations/{investigation_id}/findings/{finding_id}/review")
async def review_finding(
    investigation_id: str,
    finding_id: str,
    req: ReviewFindingRequest,
    db: AsyncSession = Depends(get_db),
    reviewer: Actor = Depends(require_reviewer),
) -> dict[str, Any]:
    """Record a mandatory human reviewer decision (analyst/AI cannot call this)."""
    try:
        finding = await record_finding_review(
            db,
            investigation_id=investigation_id,
            finding_id=finding_id,
            decision=req.decision,
            comments=req.comments,
            reviewer=reviewer,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {
        "id": finding.id,
        "review_status": finding.review_status,
        "reviewer_id": finding.reviewer_id,
        "reviewed_at": finding.reviewed_at.isoformat() if finding.reviewed_at else None,
    }


class GateConfirmRequest(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=64)


class GateReopenRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


class AdverseEvidenceRequest(BaseModel):
    publisher: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=8, max_length=1024)
    publication_date: str | None = None
    entity_discussed: str = Field(..., min_length=1, max_length=255)
    relevant_passage: str = Field(..., min_length=1, max_length=4000)
    relationship_to_investigated_entity: str = Field(..., min_length=1, max_length=255)
    classification: AdverseCategory
    determination_nature: DeterminationNature
    raw_html: str | None = None


@router.post("/investigations/{investigation_id}/adverse-evidence", status_code=status.HTTP_201_CREATED)
async def attach_adverse_evidence(
    investigation_id: str,
    req: AdverseEvidenceRequest,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    """Capture and archive an adverse public-record URL with SSRF protection and SHA-256 snapshot."""
    inv = await db.get(Investigation, investigation_id)
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found.")

    try:
        snapshot = await capture_web_evidence(
            investigation_id=investigation_id,
            url=req.url,
            raw_html=req.raw_html,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    item = AdverseInformationItem(
        item_id=f"adv-{snapshot.content_hash[:10]}",
        publisher=req.publisher,
        original_url=snapshot.final_url,
        publication_date=req.publication_date,
        entity_discussed=req.entity_discussed,
        relevant_passage=req.relevant_passage,
        relationship_to_investigated_entity=req.relationship_to_investigated_entity,
        classification=req.classification,
        determination_nature=req.determination_nature,
    )

    adverse = dict(inv.adverse_json or {"items": []})
    items = list(adverse.get("items") or [])
    items.append(item.model_dump())
    adverse["items"] = items
    inv.adverse_json = adverse

    ev = await add_evidence(
        db,
        investigation_id=investigation_id,
        subject_entity_id=f"company:{inv.company_number}",
        claim_type=f"adverse_{req.classification}",
        claim_value=f"{req.publisher}: {req.relevant_passage[:200]}",
        source_organisation=req.publisher,
        source_url=snapshot.final_url,
        source_record_id=item.item_id,
        publication_date=req.publication_date,
        source_extract={
            "snapshot_path": snapshot.snapshot_path,
            "content_hash": snapshot.content_hash,
            "http_status": snapshot.http_status,
            "injection_signals": snapshot.injection_signals_detected,
        },
    )
    await append_audit_event(
        db,
        investigation_id=investigation_id,
        event_type="adverse_evidence_archived",
        actor_id=actor.actor_id,
        actor_role=actor.role,
        comments=f"Archived {req.publisher} ({snapshot.final_url})",
        evidence_ids=[ev.id],
    )
    await db.commit()
    return {"item": item.model_dump(), "evidence_id": ev.id, "snapshot_hash": snapshot.content_hash}


@router.post("/investigations/{investigation_id}/gates/{gate_id}/confirm")
async def confirm_gate_endpoint(
    investigation_id: str,
    gate_id: str,
    req: GateConfirmRequest,
    db: AsyncSession = Depends(get_db),
    reviewer: Actor = Depends(require_reviewer),
) -> dict[str, Any]:
    """Confirm an ordered human-review stage gate."""
    try:
        gates = await confirm_review_gate(
            db,
            investigation_id=investigation_id,
            gate_id=gate_id,
            keyword=req.keyword,
            reviewer=reviewer,
        )
    except GateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"gates": gates}


@router.post("/investigations/{investigation_id}/gates/{gate_id}/reopen")
async def reopen_gate_endpoint(
    investigation_id: str,
    gate_id: str,
    req: GateReopenRequest,
    db: AsyncSession = Depends(get_db),
    reviewer: Actor = Depends(require_reviewer),
) -> dict[str, Any]:
    """Reopen a human-review stage gate and reset downstream gates."""
    try:
        gates = await reopen_review_gate(
            db,
            investigation_id=investigation_id,
            gate_id=gate_id,
            reason=req.reason,
            reviewer=reviewer,
        )
    except GateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"gates": gates}


@router.get("/investigations/{investigation_id}/export")
async def export_investigation(
    investigation_id: str,
    format: str = Query("json", pattern="^(html|pdf|json|csv|bods)$"),
    draft: bool = Query(False, description="Allow exporting unreviewed draft"),
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> Response:
    """Export investigation report as HTML, PDF, JSON, CSV evidence register, or BODS v0.4 JSON.

    Final exports are locked (409 Conflict) while status is pending_review unless draft=true.
    """
    data = await _load_full_investigation(db, investigation_id)
    if (data["status"] == "pending_review" or not data["release_ready"]) and not draft:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Final report export is locked until all pending findings are reviewed and G1-G5 release gates are confirmed.",
        )
    if format == "html":
        return Response(content=render_html_report(data), media_type="text/html")
    if format == "pdf":
        pdf_bytes = render_pdf_report(data)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{data["company_number"]}_dd_report.pdf"'},
        )
    if format == "csv":
        csv_text = render_csv_evidence_register(data["evidence"])
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{data["company_number"]}_evidence.csv"'},
        )
    if format == "bods":
        return Response(
            content=render_bods_export(data),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{data["company_number"]}_bods_v0_4.json"'},
        )
    return Response(content=render_json_report(data), media_type="application/json")
