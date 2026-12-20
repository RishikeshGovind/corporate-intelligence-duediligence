"""Modular adverse-information & public-records framework."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

AdverseCategory = Literal[
    "insolvency",
    "disqualification",
    "regulatory_enforcement",
    "published_sanctions",
    "official_investigation",
    "court_record",
    "regulatory_warning",
    "adverse_media",
]

DeterminationNature = Literal[
    "conviction_or_order",
    "regulatory_finding",
    "official_investigation",
    "allegation",
    "historical_reporting",
]


class AdverseInformationItem(BaseModel):
    """A structured adverse-information record with provenance and distinction of allegations."""

    item_id: str
    publisher: str
    original_url: str
    publication_date: str | None = None
    retrieval_date: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    entity_discussed: str
    relevant_passage: str
    relationship_to_investigated_entity: str
    classification: AdverseCategory
    determination_nature: DeterminationNature
    confidence: Literal["low", "medium", "high"] = "medium"
    human_review_status: str = "pending_review"
