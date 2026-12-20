"""Sprint 4 tests: corporate anomalies, disqualified-officer check, full HTML tables, and BODS v0.4 export."""

from __future__ import annotations

import json
import os

import httpx
import pytest
import respx
from httpx import AsyncClient

from app.analysis.anomalies import detect_corporate_anomalies
from app.reporting.generator import render_bods_export, render_html_report


def test_detect_corporate_anomalies() -> None:
    filings = [
        {"type": "AD01"},
        {"type": "AD01"},
        {"type": "AD01"},
        {"type": "GAZ1"},
        {"type": "TM01"},
        {"type": "TM01"},
    ]
    connected = [
        {"company_number": "01111111", "company_status": "dissolved"},
        {"company_number": "02222222", "company_status": "liquidation"},
    ]
    eccta = {"overdue_count": 1}

    signals = detect_corporate_anomalies(
        company_number="00445790",
        profile={},
        filings=filings,
        connected_companies=connected,
        eccta_summary=eccta,
    )
    codes = {s.code for s in signals}
    assert codes == {
        "address_churn",
        "strike_off_notice",
        "multiple_director_terminations",
        "eccta_verification_overdue",
        "serial_dissolved_connections",
    }
    assert all(s.requires_human_context for s in signals)


def test_upgraded_html_draft_banner_and_bods_export() -> None:
    data = {
        "investigation_id": "inv-1",
        "company_number": "00445790",
        "company_name": "TESCO PLC",
        "status": "pending_review",
        "executive_summary": "Summary",
        "profile": {"company_name": "TESCO PLC", "company_status": "active"},
        "ownership": {
            "nodes": [],
            "edges": [],
            "warnings": [],
            "bods": {
                "entities": [{"statement_id": "ent-1", "statement_type": "entity", "name": "TESCO PLC"}],
                "persons": [],
                "relationships": [],
            },
        },
        "officers": {"items": [{"name": "DOE, John", "officer_role": "director"}]},
        "connected_entities": {"connected_companies": []},
        "screening": {"sanctions": [], "pep": [], "sanctions_records_loaded": 0},
        "adverse": {"items": []},
        "financials": {"accounts_summary": {"accounts_overdue": False}, "charges_summary": {"total": 0, "outstanding": 0}, "filing_count": 0},
        "findings": [{"id": "f-1", "category": "corporate", "severity": "high", "title": "Test", "evidence_ids": ["ev-1"], "review_status": "pending_review"}],
        "unresolved_questions": [],
        "evidence": [{"id": "ev-1", "claim_type": "profile", "claim_value": "active", "source_organisation": "CH", "extraction_method": "direct_source", "retrieval_timestamp": "2026-12-20"}],
        "audit_events": [],
    }
    html = render_html_report(data)
    assert "DRAFT — PENDING MANDATORY HUMAN REVIEW" in html
    assert "DOE, John" in html
    assert 'href="#ev-1"' in html

    bods = json.loads(render_bods_export(data))
    assert bods["bodsVersion"] == "0.4"
    assert len(bods["statements"]) == 1


@pytest.mark.asyncio
@respx.mock
async def test_disqualified_officer_check_and_bods_export_endpoint(client: AsyncClient) -> None:
    os.environ["COMPANIES_HOUSE_API_KEY"] = "test-ch-key"
    from app.config import get_settings

    get_settings.cache_clear()

    base = "https://api.company-information.service.gov.uk"
    respx.get(f"{base}/company/00445790").mock(
        return_value=httpx.Response(200, json={"company_number": "00445790", "company_name": "TEST CO LTD", "company_status": "active"})
    )
    respx.get(f"{base}/company/00445790/officers", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {
                        "name": "BAD, Director",
                        "date_of_birth": {"year": 1975, "month": 4},
                        "nationality": "British",
                        "links": {"officer": {"appointments": "/officers/O9/appointments"}},
                    }
                ],
                "total_results": 1,
            },
        )
    )
    respx.get(f"{base}/officers/O9/appointments", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": [], "total_results": 0})
    )
    respx.get(f"{base}/search/disqualified-officers", params={"q": "BAD, Director", "items_per_page": 10}).mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {
                        "title": "BAD, Director",
                        "name": "BAD, Director",
                        "date_of_birth": {"year": 1975, "month": 4},
                        "nationality": "British",
                    }
                ]
            },
        )
    )
    for ep in ("persons-with-significant-control", "persons-with-significant-control-statements", "filing-history", "charges"):
        respx.get(f"{base}/company/00445790/{ep}", params={"items_per_page": 100, "start_index": 0}).mock(
            return_value=httpx.Response(200, json={"items": [], "total_results": 0})
        )
    respx.get(f"{base}/company/00445790/insolvency").mock(return_value=httpx.Response(404))
    respx.get(f"{base}/company/00445790/exemptions").mock(return_value=httpx.Response(404))

    inv_id = (await client.post("/api/v1/investigations", json={"company_number": "00445790"})).json()["id"]
    detail = (await client.get(f"/api/v1/investigations/{inv_id}")).json()
    disq = [f for f in detail["findings"] if f["category"] == "disqualification"]
    assert len(disq) == 1

    bods_resp = await client.get(f"/api/v1/investigations/{inv_id}/export?format=bods&draft=true")
    assert bods_resp.status_code == 200
    assert bods_resp.json()["bodsVersion"] == "0.4"
