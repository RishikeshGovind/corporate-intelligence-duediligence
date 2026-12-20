"""UK company identification, number normalisation, legal-form normalisation, and disambiguation."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from unidecode import unidecode

_UK_PREFIXES = (
    "SC", "NI", "OC", "SO", "NC", "LP", "SL", "NL", "FC", "SF", "NF",
    "RC", "SR", "NR", "IC", "SI", "IP", "SP", "NP", "AC", "SA", "NA",
    "PC", "SE", "CE", "CS", "GS", "RS", "OE",
)

_LEGAL_FORM_MAP: dict[str, str] = {
    "PUBLIC LIMITED COMPANY": "PLC",
    "P.L.C.": "PLC",
    "P L C": "PLC",
    "LIMITED LIABILITY PARTNERSHIP": "LLP",
    "L.L.P.": "LLP",
    "L L P": "LLP",
    "LIMITED": "LTD",
    "LTD.": "LTD",
    "UNLIMITED": "UNLIMITED",
    "COMMUNITY INTEREST COMPANY": "CIC",
    "C.I.C.": "CIC",
    "C I C": "CIC",
    "CHARITABLE INCORPORATED ORGANISATION": "CIO",
}

_PUNCT_RE = re.compile(r"[^\w\s]")
_SPACE_RE = re.compile(r"\s+")


def normalise_company_number(raw: str) -> str:
    """Normalise a UK Companies House registration number to 8-character canonical form."""
    cleaned = re.sub(r"\s+", "", raw or "").upper()
    if not cleaned:
        return ""
    if cleaned.isdigit():
        return cleaned.zfill(8)
    for prefix in _UK_PREFIXES:
        if cleaned.startswith(prefix):
            rest = cleaned[len(prefix):]
            if rest.isdigit():
                return f"{prefix}{rest.zfill(8 - len(prefix))}"
    return cleaned


def is_valid_uk_company_number(raw: str) -> bool:
    """Return True if *raw* matches a canonical 8-character UK company number pattern."""
    norm = normalise_company_number(raw)
    if len(norm) != 8:
        return False
    if norm.isdigit():
        return True
    return norm[:2] in _UK_PREFIXES and norm[2:].isdigit()


def normalise_company_name(name: str) -> str:
    """Normalise a company name and its legal-form suffix for comparison/deduplication."""
    text = unidecode(name or "").upper().strip()
    text = _PUNCT_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text).strip()
    # Replace longest legal forms first
    for long_form in sorted(_LEGAL_FORM_MAP.keys(), key=len, reverse=True):
        short_form = _LEGAL_FORM_MAP[long_form]
        pattern = rf"(?:^|\s){re.escape(long_form)}$"
        if re.search(pattern, text):
            text = re.sub(pattern, f" {short_form}", text).strip()
            break
    return text


class CompanyCandidate(BaseModel):
    """A disambiguated company search candidate."""

    company_number: str
    company_name: str
    normalised_name: str
    company_status: str = "unknown"
    company_type: str = ""
    date_of_creation: str | None = None
    address_snippet: str = ""
    sic_codes: list[str] = Field(default_factory=list)
    match_score: float = 0.0
    exact_match: bool = False
    matched_previous_name: bool = False


class DisambiguationResult(BaseModel):
    """Result of searching and disambiguating a company query."""

    query: str
    requires_user_selection: bool
    selected_candidate: CompanyCandidate | None = None
    candidates: list[CompanyCandidate] = Field(default_factory=list)
    duplicate_groups: list[list[str]] = Field(default_factory=list)


def disambiguate_company_search(
    query: str,
    raw_items: list[dict[str, Any]],
) -> DisambiguationResult:
    """Rank and disambiguate Companies House search results.

    Never silently selects a single company when multiple plausible matches exist.
    """
    norm_query_num = normalise_company_number(query)
    is_num_query = is_valid_uk_company_number(query)
    norm_query_name = normalise_company_name(query)

    candidates: list[CompanyCandidate] = []
    seen_numbers: set[str] = set()
    by_norm_name: dict[str, list[str]] = {}

    for item in raw_items:
        raw_num = str(item.get("company_number") or "")
        num = normalise_company_number(raw_num)
        if not num or num in seen_numbers:
            continue
        seen_numbers.add(num)

        title = str(item.get("title") or item.get("company_name") or "")
        norm_title = normalise_company_name(title)
        by_norm_name.setdefault(norm_title, []).append(num)

        prev_names = [
            normalise_company_name(str(p.get("name") or ""))
            for p in (item.get("previous_company_names") or [])
            if isinstance(p, dict)
        ]

        exact_num = is_num_query and num == norm_query_num
        exact_name = bool(norm_query_name) and norm_title == norm_query_name
        matched_prev = bool(norm_query_name) and norm_query_name in prev_names

        if exact_num:
            score = 100.0
        elif exact_name:
            score = 98.0
        elif matched_prev:
            score = 90.0
        else:
            score = float(fuzz.token_sort_ratio(norm_query_name, norm_title))

        candidates.append(
            CompanyCandidate(
                company_number=num,
                company_name=title,
                normalised_name=norm_title,
                company_status=str(item.get("company_status") or "unknown"),
                company_type=str(item.get("company_type") or ""),
                date_of_creation=item.get("date_of_creation"),
                address_snippet=str(item.get("address_snippet") or ""),
                sic_codes=list(item.get("sic_codes") or []),
                match_score=round(score, 2),
                exact_match=exact_num or exact_name,
                matched_previous_name=matched_prev,
            )
        )

    candidates.sort(key=lambda c: (c.exact_match, c.match_score), reverse=True)
    duplicate_groups = [nums for nums in by_norm_name.values() if len(nums) > 1]

    # Only auto-select on exact company number lookup or a single unambiguous exact match
    selected: CompanyCandidate | None = None
    requires_selection = True
    if is_num_query:
        exact_num_matches = [c for c in candidates if c.company_number == norm_query_num]
        if len(exact_num_matches) == 1:
            selected = exact_num_matches[0]
            requires_selection = False
    elif len(candidates) == 1 and candidates[0].match_score >= 95.0:
        selected = candidates[0]
        requires_selection = False

    return DisambiguationResult(
        query=query,
        requires_user_selection=requires_selection,
        selected_candidate=selected,
        candidates=candidates,
        duplicate_groups=duplicate_groups,
    )
