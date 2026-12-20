"""Sprint 1 hardening tests: total_count pagination, MVL vs distress, strict grounding, safety boundaries, and gates."""

from __future__ import annotations

import os
from typing import Any

import httpx
import pytest
import respx
from httpx import AsyncClient

from app.agent.orchestrator import generate_investigation_brief
from app.analysis.financials import analyse_financials_and_filings
from app.connectors.companies_house import CompaniesHouseClient
from app.review.gates import (
    GateTransitionError,
    confirm_gate,
    init_gates,
    is_release_gate_confirmed,
    reopen_gate,
)


@pytest.mark.asyncio
@respx.mock
async def test_total_count_pagination_for_charges() -> None:
    base = "https://api.company-information.service.gov.uk"
    p1 = [{"status": "outstanding", "particulars": {"contains_fixed_charge": True}} for _ in range(100)]
    p2 = [{"status": "fully-satisfied"}]
    respx.get(f"{base}/company/00445790/charges", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": p1, "total_count": 101})
    )
    respx.get(f"{base}/company/00445790/charges", params={"items_per_page": 100, "start_index": 100}).mock(
        return_value=httpx.Response(200, json={"items": p2, "total_count": 101})
    )
    ch = CompaniesHouseClient(api_key="test-key", base_url=base)
    res = await ch.get_charges("00445790")
    assert res["total_results"] == 101
    assert len(res["items"]) == 101
    assert res["is_complete"] is True


def test_charges_flags_and_mvl_vs_distress_insolvency() -> None:
    charges = [
        {
            "status": "outstanding",
            "particulars": {"contains_fixed_charge": True, "contains_floating_charge": True, "contains_negative_pledge": True},
        }
    ]
    mvl_insolvency = {"cases": [{"type": "members-voluntary-liquidation"}]}
    res_mvl = analyse_financials_and_filings({}, [], charges, mvl_insolvency)
    assert res_mvl["charges_summary"]["fixed_charges"] == 1
    assert res_mvl["charges_summary"]["negative_pledges"] == 1
    assert res_mvl["insolvency_summary"]["mvl_cases_count"] == 1
    assert res_mvl["insolvency_summary"]["distress_cases_count"] == 0
    ins_ind = next(i for i in res_mvl["indicators"] if i["code"] == "insolvency_history")
    assert ins_ind["severity"] == "low"


class _PartialHallucinationLLM:
    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        return {
            "executive_summary": "Should be withheld because c2 is fake.",
            "claims": [
                {"claim_id": "c1", "statement": "Valid claim.", "evidence_ids": ["ev-1"]},
                {"claim_id": "c2", "statement": "Fake claim.", "evidence_ids": ["ev-missing"]},
            ],
            "unresolved_questions": [],
        }


class _RuntimeOverrideLLM:
    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        return {
            "executive_summary": "Overridden",
            "approved": True,
            "gates": {"G5_RELEASE": "confirmed"},
            "claims": [{"claim_id": "c1", "statement": "Valid", "evidence_ids": ["ev-1"]}],
        }


@pytest.mark.asyncio
async def test_strict_drop_summary_and_safety_boundary_scan() -> None:
    packet = {"evidence": [{"id": "ev-1", "claim_type": "company_profile", "claim_value": "active"}]}

    brief1 = await generate_investigation_brief(packet, provider=_PartialHallucinationLLM())
    assert brief1.citation_validation_ok is False
    assert "withheld" in brief1.executive_summary.lower()

    brief2 = await generate_investigation_brief(packet, provider=_RuntimeOverrideLLM())
    assert brief2.safety_boundary_violated is True
    assert len(brief2.valid_claims) == 0


def test_review_gate_machine_ordering_and_reopen() -> None:
    gates = init_gates()
    with pytest.raises(GateTransitionError):
        confirm_gate(gates, gate_id="G2_OWNERSHIP", keyword="confirm-ownership", actor_id="bob")

    gates = confirm_gate(gates, gate_id="G1_IDENTITY", keyword="confirm-identity", actor_id="bob")
    with pytest.raises(GateTransitionError):
        confirm_gate(gates, gate_id="G2_OWNERSHIP", keyword="wrong-keyword", actor_id="bob")

    gates = confirm_gate(gates, gate_id="G2_OWNERSHIP", keyword="confirm-ownership", actor_id="bob")
    gates = confirm_gate(gates, gate_id="G3_SCREENING", keyword="confirm-screening", actor_id="bob")
    gates = confirm_gate(gates, gate_id="G4_FINANCIALS", keyword="confirm-financials", actor_id="bob")
    gates = confirm_gate(gates, gate_id="G5_RELEASE", keyword="release-report", actor_id="bob")
    assert is_release_gate_confirmed(gates) is True

    gates = reopen_gate(gates, gate_id="G2_OWNERSHIP", reason="New PSC discovered")
    assert gates["G2_OWNERSHIP"]["status"] == "reopened"
    assert gates["G5_RELEASE"]["status"] == "pending"
    assert is_release_gate_confirmed(gates) is False


@pytest.mark.asyncio
@respx.mock
async def test_export_locked_until_human_review(client: AsyncClient) -> None:
    os.environ["COMPANIES_HOUSE_API_KEY"] = "test-ch-key"
    from app.config import get_settings

    get_settings.cache_clear()

    base = "https://api.company-information.service.gov.uk"
    respx.get(f"{base}/company/00445790").mock(
        return_value=httpx.Response(200, json={"company_number": "00445790", "company_name": "TESCO PLC", "company_status": "active"})
    )
    for ep in ("officers", "persons-with-significant-control", "persons-with-significant-control-statements", "filing-history", "charges"):
        respx.get(f"{base}/company/00445790/{ep}", params={"items_per_page": 100, "start_index": 0}).mock(
            return_value=httpx.Response(200, json={"items": [], "total_results": 0})
        )
    respx.get(f"{base}/company/00445790/insolvency").mock(return_value=httpx.Response(404))
    respx.get(f"{base}/company/00445790/exemptions").mock(return_value=httpx.Response(404))

    create_resp = await client.post("/api/v1/investigations", json={"company_number": "445790"})
    inv_id = create_resp.json()["id"]

    # Final export locked (409) while pending_review
    locked = await client.get(f"/api/v1/investigations/{inv_id}/export?format=json")
    assert locked.status_code == 409

    # Draft export allowed with ?draft=true
    draft = await client.get(f"/api/v1/investigations/{inv_id}/export?format=json&draft=true")
    assert draft.status_code == 200

    # Confirm G1..G4 sequentially via reviewer token; G5_RELEASE blocked while findings pending
    for gid, kw in [
        ("G1_IDENTITY", "confirm-identity"),
        ("G2_OWNERSHIP", "confirm-ownership"),
        ("G3_SCREENING", "confirm-screening"),
        ("G4_FINANCIALS", "confirm-financials"),
    ]:
        resp = await client.post(
            f"/api/v1/investigations/{inv_id}/gates/{gid}/confirm",
            json={"keyword": kw},
            headers={"X-API-Token": "dev-reviewer-token", "X-Actor-Id": "bob"},
        )
        assert resp.status_code == 200

    blocked_g5 = await client.post(
        f"/api/v1/investigations/{inv_id}/gates/G5_RELEASE/confirm",
        json={"keyword": "release-report"},
        headers={"X-API-Token": "dev-reviewer-token", "X-Actor-Id": "bob"},
    )
    assert blocked_g5.status_code == 409

    # Review all pending findings, then confirm G5_RELEASE
    detail_resp = await client.get(f"/api/v1/investigations/{inv_id}")
    for f in detail_resp.json()["findings"]:
        rev = await client.post(
            f"/api/v1/investigations/{inv_id}/findings/{f['id']}/review",
            json={"decision": "confirmed", "comments": "Verified."},
            headers={"X-API-Token": "dev-reviewer-token", "X-Actor-Id": "bob"},
        )
        assert rev.status_code == 200

    resp_g5 = await client.post(
        f"/api/v1/investigations/{inv_id}/gates/G5_RELEASE/confirm",
        json={"keyword": "release-report"},
        headers={"X-API-Token": "dev-reviewer-token", "X-Actor-Id": "bob"},
    )
    assert resp_g5.status_code == 200

    # Final export unlocked
    final_exp = await client.get(f"/api/v1/investigations/{inv_id}/export?format=json")
    assert final_exp.status_code == 200
