"""Deterministic evaluation benchmark suite (precision, recall, false-positive rate)."""

from __future__ import annotations

from app.connectors.identification import disambiguate_company_search
from app.screening.matcher import ScreenedSubject, screen_subject
from app.screening.sources import SanctionsRecord


def test_sanctions_precision_recall_and_fp_rate_benchmark() -> None:
    """Measure precision, recall, and false-positive rate on a synthetic labelled dataset."""
    watchlist = [
        SanctionsRecord(
            source_list="UK Sanctions List",
            source_record_id="S1",
            entity_type="individual",
            primary_name="Viktor Sokolov",
            aliases=["Vitya Sokolov"],
            dates_of_birth=["1968-02-10"],
            nationalities=["Russian"],
        ),
        SanctionsRecord(
            source_list="OFAC SDN",
            source_record_id="S2",
            entity_type="entity",
            primary_name="NORTHERN STAR SHIPPING LTD",
            identifiers=["SC900001"],
        ),
    ]

    # Labelled evaluation cases: (ScreenedSubject, expected_positive)
    eval_cases = [
        (ScreenedSubject(subject_id="1", entity_type="individual", name="SOKOLOV, Viktor", date_of_birth_year=1968), True),
        (ScreenedSubject(subject_id="2", entity_type="individual", name="Vitya Sokolov", date_of_birth_year=1968), True),
        (ScreenedSubject(subject_id="3", entity_type="entity", name="Northern Star Shipping Limited", identifiers=["SC900001"]), True),
        # Hard negative: namesake with different DOB
        (ScreenedSubject(subject_id="4", entity_type="individual", name="Viktor Sokolov", date_of_birth_year=1993), False),
        # Unrelated names
        (ScreenedSubject(subject_id="5", entity_type="individual", name="Oliver Bennett", date_of_birth_year=1981), False),
        (ScreenedSubject(subject_id="6", entity_type="entity", name="SOUTHERN CROSS BAKERY LTD", identifiers=["01234567"]), False),
    ]

    tp = fp = tn = fn = 0
    for subj, expected in eval_cases:
        res = screen_subject(subj, watchlist)
        predicted = res.status in ("potential_match", "strong_potential_match")
        if predicted and expected:
            tp += 1
        elif predicted and not expected:
            fp += 1
        elif not predicted and not expected:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    assert precision == 1.0
    assert recall == 1.0
    assert fpr == 0.0


def test_company_identification_accuracy_benchmark() -> None:
    items = [
        {"company_number": "00445790", "title": "TESCO PLC", "company_status": "active"},
        {"company_number": "00102498", "title": "TESCO STORES LIMITED", "company_status": "active"},
    ]
    res_num = disambiguate_company_search("445790", items)
    assert res_num.selected_candidate is not None
    assert res_num.selected_candidate.company_number == "00445790"

    res_ambig = disambiguate_company_search("Tesco", items)
    assert res_ambig.requires_user_selection is True
