"""Company identification, normalisation, and disambiguation tests."""

from __future__ import annotations

from app.connectors.identification import (
    disambiguate_company_search,
    is_valid_uk_company_number,
    normalise_company_name,
    normalise_company_number,
)


def test_company_number_normalisation() -> None:
    assert normalise_company_number("445790") == "00445790"
    assert normalise_company_number(" sc12345 ") == "SC012345"
    assert normalise_company_number("OC301540") == "OC301540"
    assert is_valid_uk_company_number("445790") is True
    assert is_valid_uk_company_number("SC012345") is True
    assert is_valid_uk_company_number("ACME LTD") is False


def test_legal_form_normalisation() -> None:
    assert normalise_company_name("Tesco Public Limited Company") == "TESCO PLC"
    assert normalise_company_name("Acme Widgets Limited.") == "ACME WIDGETS LTD"
    assert normalise_company_name("Smith & Jones L.L.P.") == "SMITH JONES LLP"


def test_disambiguation_never_silently_selects_multiple_matches() -> None:
    items = [
        {
            "company_number": "01234567",
            "title": "ACME HOLDINGS LIMITED",
            "company_status": "active",
            "company_type": "ltd",
        },
        {
            "company_number": "07654321",
            "title": "ACME HOLDINGS (UK) LIMITED",
            "company_status": "dissolved",
            "company_type": "ltd",
        },
    ]
    res = disambiguate_company_search("Acme Holdings", items)
    assert res.requires_user_selection is True
    assert res.selected_candidate is None
    assert len(res.candidates) == 2


def test_disambiguation_matches_previous_names_and_duplicates() -> None:
    items = [
        {
            "company_number": "00000001",
            "title": "NEW NAME LTD",
            "company_status": "active",
            "previous_company_names": [{"name": "OLD TARGET LIMITED"}],
        },
        {
            "company_number": "00000002",
            "title": "NEW NAME LIMITED",
            "company_status": "active",
        },
    ]
    res = disambiguate_company_search("Old Target Limited", items)
    assert res.candidates[0].company_number == "00000001"
    assert res.candidates[0].matched_previous_name is True
    assert ["00000001", "00000002"] in res.duplicate_groups


def test_exact_company_number_auto_selects() -> None:
    items = [
        {
            "company_number": "00445790",
            "title": "TESCO PLC",
            "company_status": "active",
        }
    ]
    res = disambiguate_company_search("445790", items)
    assert res.requires_user_selection is False
    assert res.selected_candidate is not None
    assert res.selected_candidate.company_number == "00445790"
