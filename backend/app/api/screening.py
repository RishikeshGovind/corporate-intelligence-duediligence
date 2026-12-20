"""API routes for official sanctions list ingestion and status."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import Actor, get_current_actor
from app.db.session import get_db
from app.screening.ingestion import (
    SanctionsIngestionError,
    get_screening_status,
    ingest_sanctions_list,
)

router = APIRouter(prefix="/screening", tags=["screening"])


class RefreshSanctionsRequest(BaseModel):
    source_id: str = Field(
        ...,
        description="Official list ID: uk_sanctions_list, un_consolidated_list, ofac_sdn, eu_financial_sanctions",
    )
    raw_content: str | None = Field(
        default=None,
        description="Optional raw XML/CSV payload for offline or pre-downloaded list ingestion",
    )


@router.get("/status")
async def screening_status(
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    """Return counts and freshness of loaded official sanctions lists."""
    return await get_screening_status(db)


@router.post("/refresh")
async def refresh_sanctions(
    req: RefreshSanctionsRequest,
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    """Ingest or refresh an official public sanctions list."""
    try:
        return await ingest_sanctions_list(
            db,
            source_id=req.source_id,
            raw_content=req.raw_content,
        )
    except SanctionsIngestionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
