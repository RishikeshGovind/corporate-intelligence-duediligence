"""Sprint 2 tests: UK/EU parsers, live DB sanctions ingestion, territory canonicalisation, and blocking."""

from __future__ import annotations

import os

import httpx
import pytest
import respx
from httpx import AsyncClient

from app.screening.matcher import ScreenedSubject, canonicalise_territory, screen_subject
from app.screening.sources import SanctionsRecord, parse_eu_sanctions_xml, parse_uk_sanctions_xml


def test_parse_uk_and_eu_sanctions_xml() -> None:
    uk_xml = """<Designations>
      <Designation>
        <UniqueID>RUS0001</UniqueID>
        <IndividualEntityShip>Individual</IndividualEntityShip>
        <RegimeName>Russia</RegimeName>
        <Names><Name><Name1>SERGEI</Name1><Name6>VOLKOV</Name6></Name></Names>
        <DOBs><DOB>1965-08-19</DOB></DOBs>
        <Nationalities><Nationality>Russian</Nationality></Nationalities>
      </Designation>
    </Designations>"""
    uk_recs = parse_uk_sanctions_xml(uk_xml)
    assert len(uk_recs) == 1
    assert uk_recs[0].primary_name == "SERGEI VOLKOV"
    assert uk_recs[0].source_list == "UK Sanctions List"

    eu_xml = """<export>
      <sanctionEntity logicalId="EU.100.1">
        <subjectType code="enterprise" />
        <nameAlias wholeName="BALTIC FREIGHT LTD" />
        <citizenship countryIso2Code="RU" />
      </sanctionEntity>
    </export>"""
    eu_recs = parse_eu_sanctions_xml(eu_xml)
    assert len(eu_recs) == 1
    assert eu_recs[0].primary_name == "BALTIC FREIGHT LTD"
    assert eu_recs[0].entity_type == "entity"


def test_territory_canonicalisation_and_blocking() -> None:
    assert canonicalise_territory("British") == "GB"
    assert canonicalise_territory("United Kingdom") == "GB"
    assert canonicalise_territory("Russian") == "RU"
    assert canonicalise_territory("RU") == "RU"

    # Build > 250 records to trigger two-tier rare-token blocking
    records = [
        SanctionsRecord(
            source_list="UK Sanctions List",
            source_record_id=f"DUMMY-{i}",
            entity_type="entity",
            primary_name=f"DUMMY HOLDINGS {i} LTD",
        )
        for i in range(260)
    ]
    records.append(
        SanctionsRecord(
            source_list="UK Sanctions List",
            source_record_id="TARGET-1",
            entity_type="individual",
            primary_name="Sergei Volkov",
            dates_of_birth=["1965-08-19"],
            nationalities=["RU"],
        )
    )
    subj = ScreenedSubject(
        subject_id="p1",
        entity_type="individual",
        name="VOLKOV, Sergei",
        date_of_birth_year=1965,
        nationality="Russian",
    )
    res = screen_subject(subj, records)
    assert res.status == "strong_potential_match"
    assert "nationality" in res.candidates[0].matching_attributes


@pytest.mark.asyncio
@respx.mock
async def test_ingest_sanctions_and_screen_in_investigation(client: AsyncClient) -> None:
    os.environ["COMPANIES_HOUSE_API_KEY"] = "test-ch-key"
    from app.config import get_settings

    get_settings.cache_clear()

    # 1. Empty list guard & restricted source check
    bad_src = await client.post(
        "/api/v1/screening/refresh",
        json={"source_id": "opensanctions_consolidated"},
    )
    assert bad_src.status_code == 400

    # 2. Ingest UK Sanctions XML
    uk_xml = """<Designations>
      <Designation>
        <UniqueID>UK999</UniqueID>
        <IndividualEntityShip>Individual</IndividualEntityShip>
        <Names><Name><Name1>IVAN</Name1><Name6>MOROZOV</Name6></Name></Names>
        <DOBs><DOB>1970-01-01</DOB></DOBs>
        <Nationalities><Nationality>Russian</Nationality></Nationalities>
      </Designation>
    </Designations>"""
    ref = await client.post(
        "/api/v1/screening/refresh",
        json={"source_id": "uk_sanctions_list", "raw_content": uk_xml},
    )
    assert ref.status_code == 200
    assert ref.json()["records_loaded"] == 1

    st = await client.get("/api/v1/screening/status")
    assert st.status_code == 200
    assert st.json()["total_records"] == 1

    # 3. Run investigation on a company whose officer matches the ingested list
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
                        "name": "MOROZOV, Ivan",
                        "date_of_birth": {"year": 1970, "month": 1},
                        "nationality": "Russian",
                        "links": {"officer": {"appointments": "/officers/O1/appointments"}},
                    }
                ],
                "total_results": 1,
            },
        )
    )
    respx.get(f"{base}/officers/O1/appointments", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": [], "total_results": 0})
    )
    for ep in ("persons-with-significant-control", "persons-with-significant-control-statements", "filing-history", "charges"):
        respx.get(f"{base}/company/00445790/{ep}", params={"items_per_page": 100, "start_index": 0}).mock(
            return_value=httpx.Response(200, json={"items": [], "total_results": 0})
        )
    respx.get(f"{base}/company/00445790/insolvency").mock(return_value=httpx.Response(404))
    respx.get(f"{base}/company/00445790/exemptions").mock(return_value=httpx.Response(404))

    inv_resp = await client.post("/api/v1/investigations", json={"company_number": "00445790"})
    assert inv_resp.status_code == 201
    inv_id = inv_resp.json()["id"]

    detail = (await client.get(f"/api/v1/investigations/{inv_id}")).json()
    assert detail["screening"]["sanctions_records_loaded"] == 1
    sanctions_findings = [f for f in detail["findings"] if f["category"] == "sanctions"]
    assert len(sanctions_findings) == 1
    assert "MOROZOV" in sanctions_findings[0]["title"]
