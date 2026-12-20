"""API routes for UK company search, disambiguation, and Companies House data retrieval."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import Actor, get_current_actor
from app.connectors.companies_house import (
    CompaniesHouseClient,
    CompaniesHouseConfigError,
    CompaniesHouseNotFoundError,
    CompaniesHouseRateLimitError,
    CompaniesHouseUpstreamError,
)
from app.connectors.identification import (
    DisambiguationResult,
    disambiguate_company_search,
    is_valid_uk_company_number,
    normalise_company_number,
)
from app.db.session import get_db

router = APIRouter(prefix="/companies", tags=["companies"])


def _handle_ch_error(exc: Exception) -> HTTPException:
    if isinstance(exc, CompaniesHouseConfigError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, CompaniesHouseNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, CompaniesHouseRateLimitError):
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    if isinstance(exc, CompaniesHouseUpstreamError):
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/search", response_model=DisambiguationResult)
async def search_companies(
    q: str = Query(..., min_length=1, description="UK company name or Companies House number"),
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> DisambiguationResult:
    """Search Companies House and return disambiguated candidates."""
    client = CompaniesHouseClient(db=db)
    try:
        if is_valid_uk_company_number(q):
            num = normalise_company_number(q)
            try:
                profile = await client.get_company_profile(num)
                p = profile["data"]
                item = {
                    "company_number": p.get("company_number", num),
                    "title": p.get("company_name", ""),
                    "company_status": p.get("company_status", "unknown"),
                    "company_type": p.get("type", ""),
                    "date_of_creation": p.get("date_of_creation"),
                    "address_snippet": ", ".join(
                        str(v)
                        for v in (p.get("registered_office_address") or {}).values()
                        if v
                    ),
                    "sic_codes": p.get("sic_codes") or [],
                    "previous_company_names": p.get("previous_company_names") or [],
                }
                res = disambiguate_company_search(q, [item])
                await db.commit()
                return res
            except CompaniesHouseNotFoundError:
                pass
        search_res = await client.search_companies(q)
        res = disambiguate_company_search(q, search_res["items"])
        await db.commit()
        return res
    except Exception as exc:
        raise _handle_ch_error(exc) from exc


@router.get("/{company_number}/bundle")
async def get_company_bundle(
    company_number: str,
    db: AsyncSession = Depends(get_db),
    _actor: Actor = Depends(get_current_actor),
) -> dict[str, object]:
    """Retrieve complete Companies House data bundle for a verified company number."""
    client = CompaniesHouseClient(db=db)
    try:
        bundle = await client.fetch_full_company_bundle(company_number)
        await db.commit()
        return bundle
    except Exception as exc:
        raise _handle_ch_error(exc) from exc
