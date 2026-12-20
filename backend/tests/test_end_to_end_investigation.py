"""End-to-end integration test for investigation -> human review -> export."""

from __future__ import annotations

import os

import httpx
import pytest
import respx
from httpx import AsyncClient


@pytest.mark.asyncio
@respx.mock
async def test_full_investigation_human_review_and_export(client: AsyncClient) -> None:
    os.environ["COMPANIES_HOUSE_API_KEY"] = "test-ch-key"
    from app.config import get_settings

    get_settings.cache_clear()

    base = "https://api.company-information.service.gov.uk"
    respx.get(f"{base}/company/00445790").mock(
        return_value=httpx.Response(
            200,
            json={
                "company_number": "00445790",
                "company_name": "TESCO PLC",
                "company_status": "active",
                "type": "plc",
                "date_of_creation": "1947-11-27",
                "accounts": {"overdue": False, "last_accounts": {"made_up_to": "2026-02-28", "type": "full"}},
                "confirmation_statement": {"overdue": False},
            },
        )
    )
    respx.get(f"{base}/company/00445790/officers", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {
                        "name": "MURPHY, Ken",
                        "officer_role": "director",
                        "date_of_birth": {"year": 1966, "month": 11},
                        "nationality": "Irish",
                        "links": {"officer": {"appointments": "/officers/OFF123/appointments"}},
                    }
                ],
                "total_results": 1,
            },
        )
    )
    respx.get(f"{base}/officers/OFF123/appointments", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": [], "total_results": 0})
    )
    respx.get(
        f"{base}/company/00445790/persons-with-significant-control",
        params={"items_per_page": 100, "start_index": 0},
    ).mock(return_value=httpx.Response(200, json={"items": [], "total_results": 0}))
    respx.get(
        f"{base}/company/00445790/persons-with-significant-control-statements",
        params={"items_per_page": 100, "start_index": 0},
    ).mock(return_value=httpx.Response(200, json={"items": [], "total_results": 0}))
    respx.get(f"{base}/company/00445790/filing-history", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": [{"type": "AA"}], "total_results": 1})
    )
    respx.get(f"{base}/company/00445790/charges", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": [], "total_results": 0})
    )
    respx.get(f"{base}/company/00445790/insolvency").mock(return_value=httpx.Response(404))
    respx.get(f"{base}/company/00445790/exemptions").mock(return_value=httpx.Response(404))

    # 1. Create investigation
    create_resp = await client.post(
        "/api/v1/investigations",
        json={"company_number": "445790"},
        headers={"X-API-Token": "dev-analyst-token", "X-Actor-Id": "alice"},
    )
    assert create_resp.status_code == 201
    inv_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == "pending_review"

    # 2. Fetch detail
    detail_resp = await client.get(f"/api/v1/investigations/{inv_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["company_number"] == "00445790"
    assert len(detail["evidence"]) >= 4
    assert len(detail["findings"]) >= 1
    finding_id = detail["findings"][0]["id"]

    # 3. Analyst cannot approve/review finding (403)
    forbidden_resp = await client.post(
        f"/api/v1/investigations/{inv_id}/findings/{finding_id}/review",
        json={"decision": "confirmed", "comments": "Attempted by analyst"},
        headers={"X-API-Token": "dev-analyst-token", "X-Actor-Id": "alice"},
    )
    assert forbidden_resp.status_code == 403

    # 4. Human reviewer confirms all findings
    for f in detail["findings"]:
        review_resp = await client.post(
            f"/api/v1/investigations/{inv_id}/findings/{f['id']}/review",
            json={"decision": "confirmed", "comments": "Verified on Companies House."},
            headers={"X-API-Token": "dev-reviewer-token", "X-Actor-Id": "bob"},
        )
        assert review_resp.status_code == 200
        assert review_resp.json()["review_status"] == "confirmed"

    # Export still locked (409) until G1..G5 release gates are confirmed
    still_locked = await client.get(f"/api/v1/investigations/{inv_id}/export?format=json")
    assert still_locked.status_code == 409

    # Confirm G1..G5 gates
    for gid, kw in [
        ("G1_IDENTITY", "confirm-identity"),
        ("G2_OWNERSHIP", "confirm-ownership"),
        ("G3_SCREENING", "confirm-screening"),
        ("G4_FINANCIALS", "confirm-financials"),
        ("G5_RELEASE", "release-report"),
    ]:
        gate_resp = await client.post(
            f"/api/v1/investigations/{inv_id}/gates/{gid}/confirm",
            json={"keyword": kw},
            headers={"X-API-Token": "dev-reviewer-token", "X-Actor-Id": "bob"},
        )
        assert gate_resp.status_code == 200

    # 5. Export HTML, JSON, CSV
    for fmt in ("html", "json", "csv"):
        exp = await client.get(f"/api/v1/investigations/{inv_id}/export?format={fmt}")
        assert exp.status_code == 200
        assert len(exp.text) > 50
