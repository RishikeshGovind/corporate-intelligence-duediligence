"""Deterministic & fuzzy entity resolution and connected-company analysis."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from unidecode import unidecode


def normalise_person_name(name: str) -> str:
    """Normalise a natural person's name (handles 'SURNAME, Forenames' and accents)."""
    text = unidecode(name or "").strip()
    if "," in text:
        parts = [p.strip() for p in text.split(",", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            text = f"{parts[1]} {parts[0]}"
    text = re.sub(r"[^\w\s]", " ", text.upper())
    return re.sub(r"\s+", " ", text).strip()


class EntityResolutionResult(BaseModel):
    """Comparison between two person/officer records to distinguish matches from namesakes."""

    entity_a_name: str
    entity_b_name: str
    confidence_score: float
    classification: str  # confirmed_same_record | probable_match | possible_namesake | distinct
    matching_attributes: list[str] = Field(default_factory=list)
    conflicting_attributes: list[str] = Field(default_factory=list)


def resolve_person_records(a: dict[str, Any], b: dict[str, Any]) -> EntityResolutionResult:
    """Compare two person records (name, DOB year/month, nationality, officer_id)."""
    name_a = normalise_person_name(str(a.get("name") or ""))
    name_b = normalise_person_name(str(b.get("name") or ""))
    name_score = float(fuzz.token_sort_ratio(name_a, name_b))

    matching: list[str] = []
    conflicting: list[str] = []

    if name_score >= 95.0:
        matching.append("normalised_name_exact")
    elif name_score >= 82.0:
        matching.append("normalised_name_fuzzy")
    else:
        conflicting.append("name_mismatch")

    # Officer ID check (Companies House appointments link)
    id_a = str(a.get("officer_id") or "")
    id_b = str(b.get("officer_id") or "")
    if id_a and id_b:
        if id_a == id_b:
            matching.append("companies_house_officer_id")
            return EntityResolutionResult(
                entity_a_name=str(a.get("name") or ""),
                entity_b_name=str(b.get("name") or ""),
                confidence_score=100.0,
                classification="confirmed_same_record",
                matching_attributes=matching,
                conflicting_attributes=conflicting,
            )
        conflicting.append("different_officer_id")

    # DOB comparison (year & month)
    dob_a = a.get("date_of_birth") or {}
    dob_b = b.get("date_of_birth") or {}
    ya, yb = dob_a.get("year"), dob_b.get("year")
    ma, mb = dob_a.get("month"), dob_b.get("month")
    dob_bonus = 0.0
    if ya and yb:
        if ya == yb and (not ma or not mb or ma == mb):
            matching.append("date_of_birth_year_month")
            dob_bonus = 15.0
        else:
            conflicting.append("date_of_birth_mismatch")
            dob_bonus = -35.0

    # Nationality comparison
    nat_a = str(a.get("nationality") or "").strip().lower()
    nat_b = str(b.get("nationality") or "").strip().lower()
    if nat_a and nat_b:
        if nat_a == nat_b:
            matching.append("nationality")
            dob_bonus += 5.0
        else:
            conflicting.append("nationality_mismatch")
            dob_bonus -= 10.0

    score = max(0.0, min(100.0, name_score * 0.85 + dob_bonus))
    if "date_of_birth_mismatch" in conflicting:
        classification = "distinct"
    elif score >= 90.0 and "date_of_birth_year_month" in matching:
        classification = "probable_match"
    elif score >= 75.0:
        classification = "possible_namesake"
    else:
        classification = "distinct"

    return EntityResolutionResult(
        entity_a_name=str(a.get("name") or ""),
        entity_b_name=str(b.get("name") or ""),
        confidence_score=round(score, 2),
        classification=classification,
        matching_attributes=matching,
        conflicting_attributes=conflicting,
    )


class NetworkSignal(BaseModel):
    """An explainable corporate network observation (not an automatic suspicion)."""

    signal_type: str
    description: str
    affected_entities: list[str] = Field(default_factory=list)
    requires_human_context: bool = True


def analyse_connected_companies(
    subject_company_number: str,
    officers: list[dict[str, Any]],
    appointments_by_officer: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Identify connected companies, appointment churn, and shared addresses with evidence."""
    connected_companies: dict[str, dict[str, Any]] = {}
    signals: list[NetworkSignal] = []
    resigned_count = 0

    for off in officers:
        if off.get("resigned_on"):
            resigned_count += 1
        off_name = str(off.get("name") or "")
        links = off.get("links") or {}
        app_link = str((links.get("officer") or {}).get("appointments") or "")
        officer_id = app_link.split("/")[2] if "/officers/" in app_link else ""

        for appt in appointments_by_officer.get(officer_id, []):
            appointed_to = appt.get("appointed_to") or {}
            cnum = str(appointed_to.get("company_number") or "")
            cname = str(appointed_to.get("company_name") or "")
            if not cnum or cnum == subject_company_number:
                continue
            entry = connected_companies.setdefault(
                cnum,
                {
                    "company_number": cnum,
                    "company_name": cname,
                    "company_status": appointed_to.get("company_status", "unknown"),
                    "shared_officers": [],
                },
            )
            entry["shared_officers"].append(
                {
                    "name": off_name,
                    "officer_id": officer_id,
                    "role": appt.get("officer_role", ""),
                    "appointed_on": appt.get("appointed_on"),
                    "resigned_on": appt.get("resigned_on"),
                }
            )

    dissolved_links = [
        c["company_number"]
        for c in connected_companies.values()
        if str(c.get("company_status", "")).lower() in ("dissolved", "liquidation", "receivership")
    ]
    if dissolved_links:
        signals.append(
            NetworkSignal(
                signal_type="connected_dissolved_or_insolvent_companies",
                description=(
                    f"Officers hold or held appointments at {len(dissolved_links)} dissolved or "
                    "insolvent connected company/companies. Review context to distinguish normal "
                    "business exits from phoenixing."
                ),
                affected_entities=dissolved_links,
            )
        )

    if resigned_count >= 5:
        signals.append(
            NetworkSignal(
                signal_type="high_officer_turnover",
                description=f"{resigned_count} former/resigned officers recorded on file.",
                affected_entities=[subject_company_number],
            )
        )

    return {
        "connected_companies": list(connected_companies.values()),
        "signals": [s.model_dump() for s in signals],
    }
