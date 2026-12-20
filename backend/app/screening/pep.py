"""PEP screening module for directors, PSCs, and beneficial owners."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.resolution.resolver import normalise_person_name
from app.screening.matcher import ScreenedSubject, ScreeningStatus


class PEPRecord(BaseModel):
    """A Politically Exposed Person record from a lawful public or licensed dataset."""

    record_id: str
    full_name: str
    pep_category: str  # e.g. national_legislator, senior_judicial, state_enterprise_exec
    position: str
    country: str
    source: str
    is_current: bool = True
    validity_period: str = ""
    birth_year: int | None = None


class PEPMatch(BaseModel):
    """A potential PEP match requiring human verification."""

    subject_id: str
    subject_name: str
    candidate_name: str
    pep_category: str
    position: str
    country: str
    source: str
    pep_status: Literal["current_pep", "former_pep"]
    validity_period: str
    matching_attributes: list[str] = Field(default_factory=list)
    conflicting_attributes: list[str] = Field(default_factory=list)
    match_score: float
    review_status: ScreeningStatus


def screen_pep(
    subject: ScreenedSubject,
    pep_records: list[PEPRecord],
    *,
    min_score: float = 85.0,
) -> list[PEPMatch]:
    """Screen an individual against configured lawful PEP records.

    Never infers PEP status from job titles or media mentions alone.
    """
    if subject.entity_type != "individual":
        return []

    norm_subj = normalise_person_name(subject.name)
    matches: list[PEPMatch] = []

    for rec in pep_records:
        norm_cand = normalise_person_name(rec.full_name)
        score = float(fuzz.token_sort_ratio(norm_subj, norm_cand))
        matching: list[str] = []
        conflicting: list[str] = []

        if score >= 98.0:
            matching.append("normalised_name_exact")
        elif score >= min_score:
            matching.append("normalised_name_fuzzy")
        else:
            continue

        if subject.date_of_birth_year and rec.birth_year:
            if subject.date_of_birth_year == rec.birth_year:
                matching.append("birth_year")
                score = min(100.0, score + 5.0)
            else:
                conflicting.append("birth_year_mismatch")
                score = max(0.0, score - 30.0)

        if score < min_score:
            continue

        status: ScreeningStatus = (
            "strong_potential_match" if score >= 95.0 and not conflicting else "potential_match"
        )
        matches.append(
            PEPMatch(
                subject_id=subject.subject_id,
                subject_name=subject.name,
                candidate_name=rec.full_name,
                pep_category=rec.pep_category,
                position=rec.position,
                country=rec.country,
                source=rec.source,
                pep_status="current_pep" if rec.is_current else "former_pep",
                validity_period=rec.validity_period,
                matching_attributes=matching,
                conflicting_attributes=conflicting,
                match_score=round(score, 2),
                review_status=status,
            )
        )

    matches.sort(key=lambda m: m.match_score, reverse=True)
    return matches
