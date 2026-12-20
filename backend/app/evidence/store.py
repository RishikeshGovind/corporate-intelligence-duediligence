"""Central evidence store, mechanical citation validator, and hash-chained audit trail.

Adapts immutable snapshot/content-hashing from opensanctions/pravda (MIT) and
mechanical citation validation from StephenAbbott/opencheck (MIT).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditEvent, EvidenceRecord

_audit_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

ExtractionMethod = Literal[
    "direct_source",
    "derived_calculation",
    "inference",
    "ai_explanation",
    "human_observation",
]


def compute_content_hash(payload: Any) -> str:
    """Compute deterministic SHA-256 hash of source extract."""
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


async def add_evidence(
    db: AsyncSession,
    *,
    investigation_id: str,
    subject_entity_id: str,
    claim_type: str,
    claim_value: str,
    source_organisation: str,
    source_url: str = "",
    source_record_id: str = "",
    publication_date: str | None = None,
    source_extract: dict[str, Any] | None = None,
    extraction_method: ExtractionMethod = "direct_source",
    verification_status: str = "verified_source",
    related_risk_indicators: list[str] | None = None,
) -> EvidenceRecord:
    """Persist an immutable evidence record."""
    ev_id = f"ev-{uuid.uuid4().hex[:12]}"
    content_hash = compute_content_hash(source_extract if source_extract is not None else claim_value)
    record = EvidenceRecord(
        id=ev_id,
        investigation_id=investigation_id,
        subject_entity_id=subject_entity_id,
        claim_type=claim_type,
        claim_value=claim_value,
        source_organisation=source_organisation,
        source_url=source_url,
        source_record_id=source_record_id,
        retrieval_timestamp=datetime.now(UTC),
        publication_date=publication_date,
        content_hash=content_hash,
        source_extract_json=source_extract,
        extraction_method=extraction_method,
        verification_status=verification_status,
        related_risk_indicators_json=related_risk_indicators or [],
    )
    db.add(record)
    await db.flush()
    return record


async def append_audit_event(
    db: AsyncSession,
    *,
    investigation_id: str,
    event_type: str,
    actor_id: str,
    actor_role: str,
    finding_id: str | None = None,
    previous_status: str | None = None,
    new_status: str | None = None,
    comments: str = "",
    evidence_ids: list[str] | None = None,
) -> AuditEvent:
    """Append a tamper-evident hash-chained audit event."""
    async with _audit_locks[investigation_id]:
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.investigation_id == investigation_id)
            .order_by(AuditEvent.id.desc())
            .limit(1)
        )
        bind = db.get_bind()
        if bind is not None and bind.dialect.name != "sqlite":
            stmt = stmt.with_for_update()
        res = await db.execute(stmt)
        last_event = res.scalar_one_or_none()
        prev_hash = last_event.event_hash if last_event else ("0" * 64)

        created_at = datetime.now(UTC)
        ev_ids = evidence_ids or []
        hash_input = json.dumps(
            {
                "prev_hash": prev_hash,
                "investigation_id": investigation_id,
                "finding_id": finding_id,
                "event_type": event_type,
                "actor_id": actor_id,
                "actor_role": actor_role,
                "previous_status": previous_status,
                "new_status": new_status,
                "comments": comments,
                "evidence_ids": ev_ids,
                "created_at": created_at.isoformat(),
            },
            sort_keys=True,
        )
        event_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()

        event = AuditEvent(
            investigation_id=investigation_id,
            finding_id=finding_id,
            event_type=event_type,
            actor_id=actor_id,
            actor_role=actor_role,
            previous_status=previous_status,
            new_status=new_status,
            comments=comments,
            evidence_ids_json=ev_ids,
            prev_hash=prev_hash,
            event_hash=event_hash,
            created_at=created_at,
        )
        db.add(event)
        await db.flush()
        return event


async def verify_audit_chain(db: AsyncSession, investigation_id: str) -> bool:
    """Verify that the audit event hash chain for an investigation is intact."""
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.investigation_id == investigation_id)
        .order_by(AuditEvent.id.asc())
    )
    res = await db.execute(stmt)
    events = list(res.scalars().all())
    expected_prev = "0" * 64
    for ev in events:
        if ev.prev_hash != expected_prev:
            return False
        ts = ev.created_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        hash_input = json.dumps(
            {
                "prev_hash": ev.prev_hash,
                "investigation_id": ev.investigation_id,
                "finding_id": ev.finding_id,
                "event_type": ev.event_type,
                "actor_id": ev.actor_id,
                "actor_role": ev.actor_role,
                "previous_status": ev.previous_status,
                "new_status": ev.new_status,
                "comments": ev.comments,
                "evidence_ids": ev.evidence_ids_json,
                "created_at": ts.isoformat(),
            },
            sort_keys=True,
        )
        computed = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
        if computed != ev.event_hash:
            return False
        expected_prev = ev.event_hash
    return True


class ReportClaim(BaseModel):
    """A factual claim in a due-diligence report."""

    claim_id: str
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)


class CitationValidationResult(BaseModel):
    """Outcome of mechanical citation validation."""

    ok: bool
    valid_claims: list[ReportClaim] = Field(default_factory=list)
    rejected_claims: list[ReportClaim] = Field(default_factory=list)
    uncited_gaps: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


def validate_claims_against_evidence(
    claims: list[ReportClaim],
    known_evidence_ids: set[str],
    *,
    required_gap_ids: set[str] | None = None,
) -> CitationValidationResult:
    """Enforce that no factual claim enters the final report without valid evidence IDs."""
    valid: list[ReportClaim] = []
    rejected: list[ReportClaim] = []
    issues: list[str] = []
    cited_ids: set[str] = set()

    for claim in claims:
        if not claim.evidence_ids:
            rejected.append(claim)
            issues.append(f"Claim '{claim.claim_id}' has no evidence_ids.")
            continue
        unknown = [eid for eid in claim.evidence_ids if eid not in known_evidence_ids]
        if unknown:
            rejected.append(claim)
            issues.append(
                f"Claim '{claim.claim_id}' references unknown evidence IDs: {', '.join(unknown)}"
            )
            continue
        valid.append(claim)
        cited_ids.update(claim.evidence_ids)

    uncited_gaps = sorted((required_gap_ids or set()) - cited_ids)
    for gap_id in uncited_gaps:
        issues.append(f"Required gap/limitation evidence '{gap_id}' was not cited by any claim.")

    return CitationValidationResult(
        ok=len(rejected) == 0,
        valid_claims=valid,
        rejected_claims=rejected,
        uncited_gaps=uncited_gaps,
        issues=issues,
    )
