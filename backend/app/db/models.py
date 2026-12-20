"""Core SQLAlchemy ORM models for investigations, evidence, findings, and audit trail."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Investigation(Base):
    """A corporate due-diligence investigation for a UK company."""

    __tablename__ = "investigations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_number: Mapped[str] = mapped_column(String(16), index=True)
    company_name: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(48), default="pending", index=True)
    created_by: Mapped[str] = mapped_column(String(128), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    # Structured domain payloads (JSON)
    profile_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    officers_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    pscs_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ownership_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    connected_entities_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    filings_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    charges_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    insolvency_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    financials_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    screening_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    adverse_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    risk_indicators_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    agent_brief_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    unresolved_questions_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    gates_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class EvidenceRecord(Base):
    """Immutable, source-attributed evidence object."""

    __tablename__ = "evidence_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("investigations.id", ondelete="CASCADE"), index=True
    )
    subject_entity_id: Mapped[str] = mapped_column(String(128), index=True)
    claim_type: Mapped[str] = mapped_column(String(128), index=True)
    claim_value: Mapped[str] = mapped_column(Text)
    source_organisation: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    source_record_id: Mapped[str] = mapped_column(String(255), default="")
    retrieval_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    publication_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(128), default="")
    source_extract_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(64), default="direct_source")
    verification_status: Mapped[str] = mapped_column(String(48), default="unverified")
    related_risk_indicators_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)


class Finding(Base):
    """A structured due-diligence finding requiring human review."""

    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("investigations.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(32), default="medium")
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(String(32), default="medium")
    source: Mapped[str] = mapped_column(String(255))
    explanation: Mapped[str] = mapped_column(Text, default="")
    matching_attributes_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    evidence_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Human review state (never modified autonomously by AI)
    review_status: Mapped[str] = mapped_column(
        String(48), default="pending_review", index=True
    )
    reviewer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditEvent(Base):
    """Append-only, hash-chained audit trail for reviewer and workflow decisions."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("investigations.id", ondelete="CASCADE"), index=True
    )
    finding_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[str] = mapped_column(String(128))
    actor_role: Mapped[str] = mapped_column(String(48))
    previous_status: Mapped[str | None] = mapped_column(String(48), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(48), nullable=True)
    comments: Mapped[str] = mapped_column(Text, default="")
    evidence_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    prev_hash: Mapped[str] = mapped_column(String(64), default="0" * 64)
    event_hash: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ApiCache(Base):
    """Raw upstream API response cache with retrieval timestamp and content hash."""

    __tablename__ = "api_cache"

    cache_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    namespace: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class DataSourceRecord(Base):
    """Data-source registry tracking licensing, commercial readiness, and health."""

    __tablename__ = "data_sources"

    source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(1024))
    jurisdiction: Mapped[str] = mapped_column(String(64))
    data_type: Mapped[str] = mapped_column(String(128))
    update_frequency: Mapped[str] = mapped_column(String(64))
    licence: Mapped[str] = mapped_column(String(255))
    commercial_status: Mapped[str] = mapped_column(String(64))
    last_successful_retrieval: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dataset_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    health_status: Mapped[str] = mapped_column(String(32), default="configured")


class SanctionsRecordORM(Base):
    """Persisted normalised sanctions target from an official public watchlist."""

    __tablename__ = "sanctions_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_list: Mapped[str] = mapped_column(String(128), index=True)
    source_record_id: Mapped[str] = mapped_column(String(128), index=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    primary_name: Mapped[str] = mapped_column(String(512), index=True)
    aliases_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    dates_of_birth_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    nationalities_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    identifiers_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    program: Mapped[str] = mapped_column(String(255), default="")
    dataset_version: Mapped[str] = mapped_column(String(128), default="")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
