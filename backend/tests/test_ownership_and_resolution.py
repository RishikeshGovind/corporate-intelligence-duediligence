"""Tests for BODS ownership graph, recursive UBO tracing, cycles, and entity resolution."""

from __future__ import annotations

import pytest

from app.ownership.graph import build_ownership_graph
from app.resolution.resolver import analyse_connected_companies, resolve_person_records


@pytest.mark.asyncio
async def test_multi_level_ownership_and_indirect_interest() -> None:
    bundles = {
        "00000001": {
            "company_number": "00000001",
            "profile": {"data": {"company_number": "00000001", "company_name": "ALPHA LTD", "company_status": "active"}},
            "pscs": {
                "items": [
                    {
                        "kind": "corporate-entity-person-with-significant-control",
                        "name": "BETA HOLDINGS LTD",
                        "identification": {"registration_number": "00000002", "country_registered": "United Kingdom"},
                        "natures_of_control": ["ownership-of-shares-75-to-100-percent"],
                    }
                ]
            },
        },
        "00000002": {
            "company_number": "00000002",
            "profile": {"data": {"company_number": "00000002", "company_name": "BETA HOLDINGS LTD", "company_status": "active"}},
            "pscs": {
                "items": [
                    {
                        "kind": "individual-person-with-significant-control",
                        "name": "Jane Doe",
                        "date_of_birth": {"year": 1980, "month": 5},
                        "nationality": "British",
                        "natures_of_control": ["ownership-of-shares-50-to-75-percent", "voting-rights-50-to-75-percent"],
                    }
                ]
            },
        },
    }

    async def fetcher(num: str) -> dict:
        return bundles[num]

    res = await build_ownership_graph(bundles["00000001"], fetch_company_bundle=fetcher)
    assert len(res.indirect_ubos) == 1
    ubo = res.indirect_ubos[0]
    assert ubo.ubo_name == "Jane Doe"
    assert ubo.is_indirect_calculation is True
    assert ubo.legal_control_proven is False
    assert ubo.indirect_economic_min_pct == 37.5  # 75% * 50%
    assert ubo.indirect_economic_max_pct == 75.0  # 100% * 75%


@pytest.mark.asyncio
async def test_circular_overseas_and_super_secure_pscs() -> None:
    bundles = {
        "00000010": {
            "company_number": "00000010",
            "profile": {"data": {"company_number": "00000010", "company_name": "CYCLE A LTD", "company_status": "active"}},
            "pscs": {
                "items": [
                    {
                        "kind": "corporate-entity-person-with-significant-control",
                        "name": "CYCLE B LTD",
                        "identification": {"registration_number": "00000011", "country_registered": "England"},
                        "natures_of_control": ["ownership-of-shares-75-to-100-percent"],
                    },
                    {
                        "kind": "corporate-entity-person-with-significant-control",
                        "name": "OFFSHORE TRUST CORP",
                        "identification": {"registration_number": "BVI-999", "country_registered": "British Virgin Islands"},
                        "natures_of_control": ["significant-influence-or-control"],
                    },
                    {
                        "kind": "super-secure-person-with-significant-control",
                        "name": "Protected",
                        "natures_of_control": [],
                    },
                ]
            },
        },
        "00000011": {
            "company_number": "00000011",
            "profile": {"data": {"company_number": "00000011", "company_name": "CYCLE B LTD", "company_status": "active"}},
            "pscs": {
                "items": [
                    {
                        "kind": "corporate-entity-person-with-significant-control",
                        "name": "CYCLE A LTD",
                        "identification": {"registration_number": "00000010", "country_registered": "England"},
                        "natures_of_control": ["ownership-of-shares-75-to-100-percent"],
                    }
                ]
            },
        },
    }

    async def fetcher(num: str) -> dict:
        return bundles[num]

    res = await build_ownership_graph(bundles["00000010"], fetch_company_bundle=fetcher)
    codes = {w.code for w in res.warnings}
    assert "circular_ownership_detected" in codes
    assert "overseas_corporate_psc" in codes
    assert "exempt_or_super_secure_psc" in codes
    assert len(res.circular_paths) >= 1


def test_entity_resolution_distinguishes_namesakes() -> None:
    a = {"name": "SMITH, John", "date_of_birth": {"year": 1975, "month": 3}, "nationality": "British"}
    b_same = {"name": "John Smith", "date_of_birth": {"year": 1975, "month": 3}, "nationality": "British"}
    b_diff = {"name": "John Smith", "date_of_birth": {"year": 1992, "month": 11}, "nationality": "British"}

    res_same = resolve_person_records(a, b_same)
    assert res_same.classification == "probable_match"
    assert "date_of_birth_year_month" in res_same.matching_attributes

    res_diff = resolve_person_records(a, b_diff)
    assert res_diff.classification == "distinct"
    assert "date_of_birth_mismatch" in res_diff.conflicting_attributes


def test_connected_companies_analysis() -> None:
    officers = [
        {"name": "SMITH, John", "links": {"officer": {"appointments": "/officers/OFF1/appointments"}}},
    ]
    appts = {
        "OFF1": [
            {
                "officer_role": "director",
                "appointed_on": "2020-01-01",
                "appointed_to": {"company_number": "09999999", "company_name": "OLD CO LTD", "company_status": "dissolved"},
            }
        ]
    }
    res = analyse_connected_companies("00000001", officers, appts)
    assert len(res["connected_companies"]) == 1
    assert res["signals"][0]["signal_type"] == "connected_dissolved_or_insolvent_companies"
