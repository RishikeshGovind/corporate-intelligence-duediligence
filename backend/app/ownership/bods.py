"""BODS v0.4-compatible ownership & entity models (independent MIT implementation)."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

InterestKind = Literal[
    "economic_ownership",
    "voting_rights",
    "significant_influence",
    "control_other_means",
    "unknown_ownership",
]


class ShareBand(BaseModel):
    """Ownership or voting band extracted from Companies House natures_of_control."""

    minimum: float | None = None
    maximum: float | None = None
    exact: float | None = None
    exclusive_min: bool = False
    inclusive_max: bool = True


class BODSStatement(BaseModel):
    """Base BODS v0.4 statement."""

    statement_id: str
    statement_type: Literal["entity", "person", "relationship"]
    ftm_schema: str
    source_organisation: str = "UK Companies House"
    source_url: str = ""
    retrieval_timestamp: str = ""
    annotations: dict[str, Any] = Field(default_factory=dict)


class BODSEntityStatement(BODSStatement):
    """BODS entityStatement representing a legal entity or arrangement."""

    statement_type: Literal["entity"] = "entity"
    ftm_schema: str = "Company"
    entity_type: str = "registeredEntity"
    name: str
    company_number: str = ""
    jurisdiction: str = "GB"
    status: str = "unknown"
    is_overseas: bool = False


class BODSPersonStatement(BODSStatement):
    """BODS personStatement representing a natural person (PSC or officer)."""

    statement_type: Literal["person"] = "person"
    ftm_schema: str = "Person"
    person_type: Literal["knownPerson", "anonymousPerson", "unknownPerson"] = "knownPerson"
    full_name: str
    birth_year: int | None = None
    birth_month: int | None = None
    nationality: str | None = None
    country_of_residence: str | None = None


class BODSRelationshipStatement(BODSStatement):
    """BODS relationshipStatement representing ownership or control."""

    statement_type: Literal["relationship"] = "relationship"
    ftm_schema: str = "Ownership"
    subject_id: str  # the company being owned/controlled
    interested_party_id: str  # the owner/controller
    interested_party_name: str
    interest_kind: InterestKind
    share_band: ShareBand | None = None
    natures_of_control: list[str] = Field(default_factory=list)
    ceased: bool = False


class BODSBundle(BaseModel):
    """Collection of BODS statements for an investigation."""

    entities: list[BODSEntityStatement] = Field(default_factory=list)
    persons: list[BODSPersonStatement] = Field(default_factory=list)
    relationships: list[BODSRelationshipStatement] = Field(default_factory=list)


def stable_id(prefix: str, *parts: str) -> str:
    """Create a deterministic content-addressed identifier."""
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


_SHARE_BAND_RE = re.compile(r"(\d+)-to-(\d+)-percent")
_MORE_THAN_RE = re.compile(r"more-than-(\d+)-percent-but-not-more-than-(\d+)-percent")


def parse_natures_of_control(natures: list[str]) -> list[tuple[InterestKind, ShareBand | None]]:
    """Parse Companies House PSC natures_of_control into typed interests without inventing data."""
    if not natures:
        return [("unknown_ownership", None)]

    parsed: list[tuple[InterestKind, ShareBand | None]] = []
    for raw in natures:
        n = raw.lower().strip()
        band: ShareBand | None = None
        m = _SHARE_BAND_RE.search(n) or _MORE_THAN_RE.search(n)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2))
            band = ShareBand(minimum=lo, maximum=hi, exclusive_min=lo in (25.0, 50.0))
        elif "75-to-100" in n:
            band = ShareBand(minimum=75.0, maximum=100.0, exclusive_min=True)

        if "ownership-of-shares" in n:
            parsed.append(("economic_ownership", band))
        elif "voting-rights" in n:
            parsed.append(("voting_rights", band))
        elif "significant-influence-or-control" in n:
            parsed.append(("significant_influence", None))
        elif "right-to-appoint-and-remove" in n or "right-to-share-surplus" in n:
            parsed.append(("control_other_means", None))
        else:
            parsed.append(("control_other_means", band))

    return parsed
