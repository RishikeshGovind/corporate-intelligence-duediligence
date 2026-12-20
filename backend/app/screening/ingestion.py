"""Official public sanctions list ingestion, versioning, and DB persistence.

Adapts empty-list guards and SHA-256 dataset hashing from moov-io/watchman (Apache-2.0)
and versioned index refresh concepts from opensanctions/yente (MIT).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tools import validate_safe_public_url
from app.db.models import DataSourceRecord, SanctionsRecordORM
from app.screening.sources import (
    OFFICIAL_DATA_SOURCES,
    SanctionsRecord,
    parse_eu_sanctions_xml,
    parse_ofac_sdn_csv,
    parse_uk_sanctions_xml,
    parse_un_consolidated_xml,
)

OFFICIAL_LIST_ENDPOINTS: dict[str, tuple[str, str, Callable[[str, str], list[SanctionsRecord]]]] = {
    "un_consolidated_list": (
        "UN Consolidated List",
        "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
        parse_un_consolidated_xml,
    ),
    "ofac_sdn": (
        "OFAC SDN",
        "https://www.treasury.gov/ofac/downloads/sdn.csv",
        parse_ofac_sdn_csv,
    ),
    "uk_sanctions_list": (
        "UK Sanctions List",
        "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml",
        parse_uk_sanctions_xml,
    ),
    "eu_financial_sanctions": (
        "EU Financial Sanctions",
        "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content",
        parse_eu_sanctions_xml,
    ),
}


class SanctionsIngestionError(Exception):
    """Raised when an official sanctions list download or parse fails."""


async def ingest_sanctions_list(
    db: AsyncSession,
    *,
    source_id: str,
    raw_content: str | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, object]:
    """Download (or parse provided content) and persist an official sanctions list."""
    if source_id not in OFFICIAL_LIST_ENDPOINTS:
        raise SanctionsIngestionError(
            f"Source '{source_id}' is not an enabled official list. "
            f"Permitted sources: {sorted(OFFICIAL_LIST_ENDPOINTS.keys())}"
        )

    source_list_name, url, parser = OFFICIAL_LIST_ENDPOINTS[source_id]
    if raw_content is None:
        validate_safe_public_url(url)
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=30.0, follow_redirects=True)
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            raw_content = resp.text
        except Exception as exc:
            raise SanctionsIngestionError(f"Failed to download {source_id}: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

    dataset_version = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()[:16]
    try:
        parsed = parser(raw_content, dataset_version)
    except Exception as exc:
        raise SanctionsIngestionError(
            f"Failed to parse {source_id} (the upstream URL may require an API/portal token or returned non-XML): {exc}"
        ) from exc
    if not parsed:
        raise SanctionsIngestionError(
            f"Parsed 0 records from {source_id}; refusing to overwrite existing data (empty-list guard)."
        )

    now = datetime.now(UTC)
    await db.execute(
        delete(SanctionsRecordORM).where(SanctionsRecordORM.source_list == source_list_name)
    )
    for rec in parsed:
        db.add(
            SanctionsRecordORM(
                source_list=rec.source_list,
                source_record_id=rec.source_record_id,
                entity_type=rec.entity_type,
                primary_name=rec.primary_name,
                aliases_json=rec.aliases,
                dates_of_birth_json=rec.dates_of_birth,
                nationalities_json=rec.nationalities,
                identifiers_json=rec.identifiers,
                program=rec.program,
                dataset_version=dataset_version,
                retrieved_at=now,
            )
        )

    # Update DataSourceRecord metadata
    meta = next((s for s in OFFICIAL_DATA_SOURCES if s.source_id == source_id), None)
    ds = await db.get(DataSourceRecord, source_id)
    if ds is None and meta is not None:
        ds = DataSourceRecord(
            source_id=meta.source_id,
            name=meta.name,
            url=meta.url,
            jurisdiction=meta.jurisdiction,
            data_type=meta.data_type,
            update_frequency=meta.update_frequency,
            licence=meta.licence,
            commercial_status=meta.commercial_status,
            last_successful_retrieval=now,
            dataset_version=dataset_version,
            health_status="healthy",
        )
        db.add(ds)
    elif ds is not None:
        ds.last_successful_retrieval = now
        ds.dataset_version = dataset_version
        ds.health_status = "healthy"

    await db.commit()
    return {
        "source_id": source_id,
        "source_list": source_list_name,
        "records_loaded": len(parsed),
        "dataset_version": dataset_version,
        "retrieved_at": now.isoformat(),
    }


async def load_persisted_sanctions_records(db: AsyncSession) -> list[SanctionsRecord]:
    """Load all persisted official sanctions records from the database."""
    res = await db.execute(select(SanctionsRecordORM))
    rows = res.scalars().all()
    return [
        SanctionsRecord(
            source_list=r.source_list,
            source_record_id=r.source_record_id,
            entity_type=r.entity_type,  # type: ignore[arg-type]
            primary_name=r.primary_name,
            aliases=r.aliases_json,
            dates_of_birth=r.dates_of_birth_json,
            nationalities=r.nationalities_json,
            identifiers=r.identifiers_json,
            program=r.program,
            dataset_version=r.dataset_version,
            retrieved_at=r.retrieved_at.isoformat(),
        )
        for r in rows
    ]


async def get_screening_status(db: AsyncSession) -> dict[str, object]:
    """Return counts of persisted sanctions records per official list."""
    stmt = select(
        SanctionsRecordORM.source_list,
        func.count(SanctionsRecordORM.id),
        func.max(SanctionsRecordORM.retrieved_at),
    ).group_by(SanctionsRecordORM.source_list)
    res = await db.execute(stmt)
    lists = [
        {
            "source_list": row[0],
            "record_count": row[1],
            "last_retrieved_at": row[2].isoformat() if row[2] else None,
        }
        for row in res.all()
    ]
    return {
        "total_records": sum(x["record_count"] for x in lists),
        "lists": lists,
    }
