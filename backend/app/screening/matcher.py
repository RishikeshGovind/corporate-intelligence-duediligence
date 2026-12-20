"""Sanctions screening & candidate ranking engine.

Incorporates rare-token blocking (Ethosbtc/sanctions-screening pattern) and
territory/demonym canonicalisation (opensanctions/rigour pattern).
Never returns simple TRUE/FALSE. Never auto-confirms a match from a numeric score.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal

import pycountry
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from unidecode import unidecode

from app.connectors.identification import normalise_company_name
from app.resolution.resolver import normalise_person_name
from app.screening.sources import SanctionsRecord

ScreeningStatus = Literal[
    "no_candidate_identified",
    "potential_match",
    "strong_potential_match",
    "human_confirmed_match",
    "human_rejected_match",
    "unable_to_determine",
]

_GENERIC_STOP_TOKENS: frozenset[str] = frozenset(
    {
        "LTD",
        "LIMITED",
        "PLC",
        "LLP",
        "INC",
        "CORP",
        "CORPORATION",
        "CO",
        "COMPANY",
        "HOLDINGS",
        "HOLDING",
        "GROUP",
        "TRADING",
        "SERVICES",
        "INTERNATIONAL",
        "GLOBAL",
        "ENTERPRISES",
        "UK",
        "THE",
        "AND",
        "OF",
    }
)

_DEMONYM_TO_ISO2: dict[str, str] = {
    "british": "GB",
    "uk": "GB",
    "united kingdom": "GB",
    "english": "GB",
    "scottish": "GB",
    "welsh": "GB",
    "irish": "IE",
    "american": "US",
    "united states": "US",
    "russian": "RU",
    "russian federation": "RU",
    "belarusian": "BY",
    "ukrainian": "UA",
    "iranian": "IR",
    "chinese": "CN",
    "north korean": "KP",
    "syrian": "SY",
    "cuban": "CU",
    "venezuelan": "VE",
    "myanmar": "MM",
    "burmese": "MM",
    "afghan": "AF",
    "iraqi": "IQ",
    "libyan": "LY",
    "sudanese": "SD",
    "zimbabwean": "ZW",
}


_WORD_TO_NUM: dict[str, str] = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5",
    "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10",
}


def _extract_numerals(raw_name: str) -> set[str]:
    """Extract digits, English number words, and standalone Roman numerals before stopword removal."""
    tokens = re.findall(r"[a-z0-9]+", (raw_name or "").lower())
    nums: set[str] = set()
    for t in tokens:
        if t.isdigit():
            nums.add(str(int(t)))
        elif t in _WORD_TO_NUM:
            nums.add(_WORD_TO_NUM[t])
    return nums


def canonicalise_territory(raw: str) -> str:
    """Resolve country names, ISO-2/3 codes, and demonyms to canonical ISO-2 where possible."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    low = cleaned.lower()
    if low in _DEMONYM_TO_ISO2:
        return _DEMONYM_TO_ISO2[low]
    if len(cleaned) == 2 and cleaned.isalpha():
        return cleaned.upper()
    try:
        country = pycountry.countries.lookup(cleaned)
        return str(country.alpha_2).upper()
    except LookupError:
        return low


class ScreenedSubject(BaseModel):
    """An investigated company, officer, or beneficial owner to screen."""

    subject_id: str
    entity_type: Literal["individual", "entity"]
    name: str
    date_of_birth_year: int | None = None
    date_of_birth_month: int | None = None
    nationality: str | None = None
    identifiers: list[str] = Field(default_factory=list)


class SanctionsCandidateMatch(BaseModel):
    """A ranked potential sanctions match requiring human review."""

    screened_entity_id: str
    screened_entity_name: str
    candidate_name: str
    source_list: str
    source_record_id: str
    matching_attributes: list[str] = Field(default_factory=list)
    conflicting_attributes: list[str] = Field(default_factory=list)
    match_score: float
    matching_algorithm: str
    explanation: str
    dataset_version: str
    retrieval_date: str
    human_review_status: ScreeningStatus


class ScreeningResult(BaseModel):
    """Screening summary for a subject (never claims 'not sanctioned')."""

    subject_id: str
    subject_name: str
    status: ScreeningStatus
    datasets_searched: list[str]
    candidates: list[SanctionsCandidateMatch] = Field(default_factory=list)
    disclaimer: str = (
        "Absence of a matching record in searched datasets does not prove an entity is not sanctioned."
    )


def _normalise_for_type(name: str, entity_type: Literal["individual", "entity"]) -> str:
    if entity_type == "entity":
        return normalise_company_name(name)
    return normalise_person_name(name)


def _extract_year(dob_str: str) -> int | None:
    m = re.search(r"\b(19\d{2}|20\d{2})\b", dob_str)
    return int(m.group(1)) if m else None


def _rare_tokens(norm_name: str) -> set[str]:
    return {
        tok
        for tok in norm_name.split()
        if len(tok) >= 3 and tok not in _GENERIC_STOP_TOKENS
    }


def _select_blocked_candidates(
    subject: ScreenedSubject,
    records: list[SanctionsRecord],
) -> list[SanctionsRecord]:
    """Two-tier blocking: exact identifier/name + rare-token overlap."""
    if len(records) <= 250:
        # Small in-memory test/batch list: still filter by entity_type
        return [r for r in records if r.entity_type == subject.entity_type]

    norm_subj = _normalise_for_type(subject.name, subject.entity_type)
    subj_tokens = _rare_tokens(norm_subj)
    subj_idents = {re.sub(r"\s+", "", i).upper() for i in subject.identifiers if i}

    token_index: dict[str, list[int]] = defaultdict(list)
    for idx, rec in enumerate(records):
        if rec.entity_type != subject.entity_type:
            continue
        for cand_name in (rec.primary_name, *rec.aliases):
            for tok in _rare_tokens(_normalise_for_type(cand_name, rec.entity_type)):
                token_index[tok].append(idx)

    candidate_idxs: set[int] = set()
    for tok in subj_tokens:
        candidate_idxs.update(token_index.get(tok, []))

    if subj_idents:
        for idx, rec in enumerate(records):
            if rec.entity_type != subject.entity_type:
                continue
            rec_idents = {re.sub(r"\s+", "", i).upper() for i in rec.identifiers if i}
            if subj_idents & rec_idents:
                candidate_idxs.add(idx)

    return [records[i] for i in sorted(candidate_idxs)]


def screen_subject(
    subject: ScreenedSubject,
    records: list[SanctionsRecord],
    *,
    datasets_searched: list[str] | None = None,
    min_score: float = 78.0,
) -> ScreeningResult:
    """Screen a subject against normalised sanctions records with false-positive reduction."""
    searched = datasets_searched or sorted({r.source_list for r in records}) or ["none_loaded"]
    norm_subject = _normalise_for_type(subject.name, subject.entity_type)
    subj_ascii = unidecode(subject.name).upper().strip()
    subj_idents = {re.sub(r"\s+", "", i).upper() for i in subject.identifiers if i}
    subj_nat = canonicalise_territory(subject.nationality or "")

    blocked_records = _select_blocked_candidates(subject, records)
    candidates: list[SanctionsCandidateMatch] = []
    now_iso = datetime.now(UTC).isoformat()

    for rec in blocked_records:
        matching_attrs: list[str] = []
        conflicting_attrs: list[str] = []
        algos: list[str] = []
        score = 0.0

        # 1. Exact identifier match or mismatch
        rec_idents = {re.sub(r"\s+", "", i).upper() for i in rec.identifiers if i}
        exact_id_hit = False
        if subj_idents and rec_idents:
            if subj_idents & rec_idents:
                exact_id_hit = True
            else:
                conflicting_attrs.append("identifier_mismatch")

        # 2. Exact normalised name, transliteration, & alias matching (skipping short <5-char aliases)
        all_names = [rec.primary_name, *[a for a in rec.aliases if len(a.strip()) >= 5]]
        best_name_score = 0.0
        matched_alias = False
        for idx, cand_name in enumerate(all_names):
            norm_cand = _normalise_for_type(cand_name, rec.entity_type)
            if not norm_cand:
                continue
            if norm_subject and norm_subject == norm_cand:
                best_name_score = 100.0
                algos.append("exact_normalised_name" if idx == 0 else "exact_alias_match")
                matched_alias = idx > 0
                break
            # Require at least one shared rare token if both names have rare tokens
            subj_rt = _rare_tokens(norm_subject)
            cand_rt = _rare_tokens(norm_cand)
            token_score = float(fuzz.token_sort_ratio(norm_subject, norm_cand))
            # Only allow WRatio partial matching when at least 2 rare tokens overlap
            # (or one of the names has <2 rare tokens), preventing single-name collisions
            # like "TAYLOR, Christopher Jon" matching "JON MYONG GUK".
            shared_rt = subj_rt & cand_rt
            if len(subj_rt) >= 2 and len(cand_rt) >= 2 and len(shared_rt) < 2:
                combined = token_score
            else:
                w_score = float(fuzz.WRatio(subj_ascii, unidecode(cand_name).upper().strip()))
                combined = max(token_score, w_score * 0.95)
            if subj_rt and cand_rt and not shared_rt:
                combined *= 0.75
            if combined > best_name_score:
                best_name_score = combined
                matched_alias = idx > 0

        if exact_id_hit:
            if best_name_score >= 65.0:
                matching_attrs.append("exact_identifier")
                algos.append("exact_identifier")
                score = 99.0
            else:
                conflicting_attrs.append("uncorroborated_regnum_collision")
                algos.append("uncorroborated_identifier")
                score = 78.0

        if best_name_score >= 98.0:
            matching_attrs.append("alias_match" if matched_alias else "exact_normalised_name")
        elif best_name_score >= min_score:
            matching_attrs.append("fuzzy_token_similarity")
            algos.append("rapidfuzz_token_sort_wratio")

        score = max(score, best_name_score)
        if "identifier_mismatch" in conflicting_attrs:
            score = max(0.0, score - 15.0)

        # 2b. Numeral conflict penalty (e.g. 'Three' vs 'Five', 'II' vs 'III')
        subj_nums = _extract_numerals(subject.name)
        cand_nums = _extract_numerals(rec.primary_name)
        if subj_nums and cand_nums and subj_nums != cand_nums:
            conflicting_attrs.append("numeral_conflict")
            score = max(0.0, score - 20.0)

        # 3. Date of birth comparison (strong false-positive reducer)
        if subject.date_of_birth_year and rec.dates_of_birth:
            rec_years = {_extract_year(d) for d in rec.dates_of_birth} - {None}
            if rec_years:
                if subject.date_of_birth_year in rec_years:
                    matching_attrs.append("date_of_birth_year")
                    score = min(100.0, score + 8.0)
                else:
                    conflicting_attrs.append("date_of_birth_year_mismatch")
                    score = max(0.0, score - 25.0)
        elif subject.entity_type == "individual" and not subject.date_of_birth_year:
            conflicting_attrs.append("missing_subject_dob")

        # 4. Canonicalised territory / nationality comparison
        if subj_nat and rec.nationalities:
            rec_nats = {canonicalise_territory(n) for n in rec.nationalities if n}
            if subj_nat in rec_nats:
                matching_attrs.append("nationality")
                score = min(100.0, score + 4.0)
            else:
                conflicting_attrs.append("nationality_mismatch")
                score = max(0.0, score - 8.0)

        if score < min_score:
            continue

        status: ScreeningStatus = (
            "strong_potential_match"
            if score >= 92.0 and not any("mismatch" in c for c in conflicting_attrs)
            else "potential_match"
        )
        if "missing_subject_dob" in conflicting_attrs and status == "strong_potential_match" and score < 98.0:
            status = "potential_match"

        explanation = (
            f"Matched via {', '.join(algos or ['fuzzy_name'])} (score {score:.1f}). "
            f"Matching: {', '.join(matching_attrs) or 'none'}. "
            f"Conflicts/gaps: {', '.join(conflicting_attrs) or 'none'}."
        )

        candidates.append(
            SanctionsCandidateMatch(
                screened_entity_id=subject.subject_id,
                screened_entity_name=subject.name,
                candidate_name=rec.primary_name,
                source_list=rec.source_list,
                source_record_id=rec.source_record_id,
                matching_attributes=matching_attrs,
                conflicting_attributes=conflicting_attrs,
                match_score=round(score, 2),
                matching_algorithm="+".join(dict.fromkeys(algos or ["rapidfuzz"])),
                explanation=explanation,
                dataset_version=rec.dataset_version,
                retrieval_date=rec.retrieved_at or now_iso,
                human_review_status=status,
            )
        )

    candidates.sort(key=lambda c: c.match_score, reverse=True)

    overall_status: ScreeningStatus = "no_candidate_identified"
    if any(c.human_review_status == "strong_potential_match" for c in candidates):
        overall_status = "strong_potential_match"
    elif candidates:
        overall_status = "potential_match"

    return ScreeningResult(
        subject_id=subject.subject_id,
        subject_name=subject.name,
        status=overall_status,
        datasets_searched=searched,
        candidates=candidates,
    )
