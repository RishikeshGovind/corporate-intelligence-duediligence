"""Tests for sanctions and PEP screening engine."""

from __future__ import annotations

from app.screening.matcher import ScreenedSubject, screen_subject
from app.screening.pep import PEPRecord, screen_pep
from app.screening.sources import (
    SanctionsRecord,
    parse_ofac_sdn_csv,
    parse_un_consolidated_xml,
)


def test_parse_ofac_and_un_lists() -> None:
    ofac_csv = '1001,"ACME TRADING CO",Entity,"SDGT","","","","","","","", "Company ID 12345"\n'
    ofac_recs = parse_ofac_sdn_csv(ofac_csv)
    assert len(ofac_recs) == 1
    assert ofac_recs[0].primary_name == "ACME TRADING CO"
    assert ofac_recs[0].entity_type == "entity"

    un_xml = """<CONSOLIDATED_LIST>
      <INDIVIDUALS>
        <INDIVIDUAL>
          <DATAID>690001</DATAID>
          <FIRST_NAME>IVAN</FIRST_NAME>
          <SECOND_NAME>PETROV</SECOND_NAME>
          <INDIVIDUAL_ALIAS><ALIAS_NAME>VANYA PETROV</ALIAS_NAME></INDIVIDUAL_ALIAS>
          <INDIVIDUAL_DATE_OF_BIRTH><YEAR>1970</YEAR></INDIVIDUAL_DATE_OF_BIRTH>
          <NATIONALITY><VALUE>Russian</VALUE></NATIONALITY>
        </INDIVIDUAL>
      </INDIVIDUALS>
    </CONSOLIDATED_LIST>"""
    un_recs = parse_un_consolidated_xml(un_xml)
    assert len(un_recs) == 1
    assert un_recs[0].primary_name == "IVAN PETROV"
    assert "VANYA PETROV" in un_recs[0].aliases
    assert "1970" in un_recs[0].dates_of_birth


def test_sanctions_matching_and_false_positive_reduction() -> None:
    records = [
        SanctionsRecord(
            source_list="UK Sanctions List",
            source_record_id="UK001",
            entity_type="individual",
            primary_name="Ivan Petrov",
            aliases=["Vanya Petrov"],
            dates_of_birth=["1970-04-12"],
            nationalities=["Russian"],
            dataset_version="2026-12",
        ),
        SanctionsRecord(
            source_list="OFAC SDN",
            source_record_id="OF999",
            entity_type="entity",
            primary_name="OMEGA LOGISTICS LTD",
            identifiers=["00445790"],
            dataset_version="2026-12",
        ),
    ]

    # 1. Alias + DOB match -> strong_potential_match (never human_confirmed_match!)
    subj_hit = ScreenedSubject(
        subject_id="p1",
        entity_type="individual",
        name="PETROV, Vanya",
        date_of_birth_year=1970,
        nationality="Russian",
    )
    res_hit = screen_subject(subj_hit, records)
    assert res_hit.status == "strong_potential_match"
    assert res_hit.candidates[0].human_review_status == "strong_potential_match"
    assert "alias_match" in res_hit.candidates[0].matching_attributes

    # 2. Same name, different DOB -> false positive suppressed
    subj_fp = ScreenedSubject(
        subject_id="p2",
        entity_type="individual",
        name="Ivan Petrov",
        date_of_birth_year=1995,
    )
    res_fp = screen_subject(subj_fp, records)
    assert res_fp.status == "no_candidate_identified"

    # 3. Transliteration / accent handling
    subj_translit = ScreenedSubject(
        subject_id="p3",
        entity_type="individual",
        name="Iván Pétrov",
        date_of_birth_year=1970,
    )
    res_translit = screen_subject(subj_translit, records)
    assert res_translit.status == "strong_potential_match"

    # 4. Similar company name, different registration number
    subj_co = ScreenedSubject(
        subject_id="c1",
        entity_type="entity",
        name="OMEGA LOGISTICS LIMITED",
        identifiers=["99999999"],
    )
    res_co = screen_subject(subj_co, records)
    assert res_co.candidates[0].source_record_id == "OF999"
    assert res_co.candidates[0].human_review_status != "human_confirmed_match"


def test_pep_screening_current_vs_former() -> None:
    peps = [
        PEPRecord(
            record_id="pep-1",
            full_name="Alice Sterling",
            pep_category="national_legislator",
            position="Member of Parliament",
            country="GB",
            source="UK Parliament Register",
            is_current=False,
            validity_period="2015-2024",
            birth_year=1972,
        )
    ]
    subj = ScreenedSubject(
        subject_id="p10",
        entity_type="individual",
        name="STERLING, Alice",
        date_of_birth_year=1972,
    )
    matches = screen_pep(subj, peps)
    assert len(matches) == 1
    assert matches[0].pep_status == "former_pep"
    assert matches[0].review_status == "strong_potential_match"
