"""Tests for evidence store, tamper-evident audit chain, citation validation, financials, and reports."""

from __future__ import annotations

import json

import pytest

from app.analysis.financials import FinancialStatementsInput, analyse_financials_and_filings
from app.db.base import Base
from app.db.models import Investigation
from app.db.session import get_engine, get_session_factory, reset_engine
from app.evidence.store import (
    ReportClaim,
    add_evidence,
    append_audit_event,
    validate_claims_against_evidence,
    verify_audit_chain,
)
from app.reporting.generator import (
    render_csv_evidence_register,
    render_html_report,
    render_json_report,
)


@pytest.mark.asyncio
async def test_evidence_and_tamper_evident_audit_chain() -> None:
    reset_engine()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    async with factory() as db:
        inv = Investigation(id="inv-1", company_number="00445790", company_name="TESCO PLC")
        db.add(inv)
        await db.flush()

        ev = await add_evidence(
            db,
            investigation_id="inv-1",
            subject_entity_id="company:00445790",
            claim_type="company_status",
            claim_value="active",
            source_organisation="UK Companies House",
            source_url="https://api.company-information.service.gov.uk/company/00445790",
            source_record_id="00445790",
            source_extract={"company_status": "active"},
        )
        assert ev.id.startswith("ev-")
        assert len(ev.content_hash) == 64

        await append_audit_event(
            db,
            investigation_id="inv-1",
            event_type="investigation_created",
            actor_id="alice",
            actor_role="analyst",
            new_status="pending_review",
            evidence_ids=[ev.id],
        )
        ev2 = await append_audit_event(
            db,
            investigation_id="inv-1",
            finding_id="f-1",
            event_type="finding_reviewed",
            actor_id="bob",
            actor_role="reviewer",
            previous_status="pending_review",
            new_status="confirmed",
            comments="Verified against Companies House.",
            evidence_ids=[ev.id],
        )
        await db.commit()

        assert await verify_audit_chain(db, "inv-1") is True

        # Simulate tampering
        ev2.comments = "Tampered comment"
        await db.commit()
        assert await verify_audit_chain(db, "inv-1") is False

    await engine.dispose()
    reset_engine()


def test_citation_validation_rejects_ungrounded_claims() -> None:
    claims = [
        ReportClaim(claim_id="c1", statement="Company is active.", evidence_ids=["ev-1"]),
        ReportClaim(claim_id="c2", statement="Uncited claim.", evidence_ids=[]),
        ReportClaim(claim_id="c3", statement="Hallucinated citation.", evidence_ids=["ev-999"]),
    ]
    res = validate_claims_against_evidence(claims, {"ev-1"})
    assert res.ok is False
    assert [c.claim_id for c in res.valid_claims] == ["c1"]
    assert {c.claim_id for c in res.rejected_claims} == {"c2", "c3"}


def test_financial_analysis_and_micro_entity_note() -> None:
    profile = {
        "accounts": {
            "overdue": True,
            "last_accounts": {"made_up_to": "2025-12-31", "type": "micro-entity"},
            "next_accounts": {"due_on": "2026-09-30", "overdue": True},
        },
        "confirmation_statement": {"overdue": False},
        "has_insolvency_history": False,
    }
    stmts = [
        FinancialStatementsInput(
            period_end="2025-12-31",
            source_document="Companies House AA",
            total_assets=100_000.0,
            total_liabilities=150_000.0,
            current_assets=40_000.0,
            current_liabilities=80_000.0,
        )
    ]
    res = analyse_financials_and_filings(profile, [], [{"status": "outstanding"}], {}, stmts)
    assert res["accounts_summary"]["abbreviated_accounts_note"] is not None
    codes = {i["code"] for i in res["indicators"]}
    assert "overdue_accounts" in codes
    assert "outstanding_charges" in codes
    assert "negative_net_assets" in codes


def test_report_generation_html_json_csv() -> None:
    data = {
        "investigation_id": "inv-1",
        "company_number": "00445790",
        "company_name": "TESCO PLC",
        "status": "pending_review",
        "executive_summary": "Summary with [ev-1].",
        "profile": {"company_name": "TESCO PLC", "company_status": "active"},
        "ownership": {"nodes": [], "edges": [], "warnings": []},
        "officers": {"items": []},
        "connected_entities": {"connected_companies": []},
        "screening": {"sanctions": [], "pep": []},
        "adverse": {"items": []},
        "financials": {"accounts_summary": {"accounts_overdue": False}, "charges_summary": {"total": 0}, "filing_count": 0},
        "findings": [
            {
                "id": "f-1",
                "category": "corporate",
                "severity": "low",
                "title": "Active UK PLC",
                "evidence_ids": ["ev-1"],
                "review_status": "pending_review",
            }
        ],
        "unresolved_questions": ["Confirm overseas subsidiary"],
        "evidence": [
            {
                "id": "ev-1",
                "investigation_id": "inv-1",
                "subject_entity_id": "company:00445790",
                "claim_type": "company_status",
                "claim_value": "active",
                "source_organisation": "UK Companies House",
                "source_url": "https://api.company-information.service.gov.uk/company/00445790",
                "source_record_id": "00445790",
                "retrieval_timestamp": "2026-12-20T00:00:00Z",
                "publication_date": None,
                "content_hash": "abc",
                "extraction_method": "direct_source",
                "verification_status": "verified_source",
            }
        ],
        "audit_events": [],
    }
    html = render_html_report(data)
    assert "Investigative Aid Disclaimer" in html
    assert "ev-1" in html
    parsed = json.loads(render_json_report(data))
    assert parsed["company_number"] == "00445790"
    csv_out = render_csv_evidence_register(data["evidence"])
    assert "ev-1" in csv_out
    assert "UK Companies House" in csv_out
