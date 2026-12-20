"""Companies House connector tests (pagination, caching, error handling)."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.connectors.companies_house import (
    CompaniesHouseClient,
    CompaniesHouseConfigError,
    CompaniesHouseNotFoundError,
    CompaniesHouseRateLimitError,
)
from app.db.base import Base
from app.db.session import get_engine, get_session_factory, reset_engine


@pytest.mark.asyncio
async def test_missing_api_key_raises_explicitly() -> None:
    client = CompaniesHouseClient(api_key="")
    with pytest.raises(CompaniesHouseConfigError):
        await client.get_company_profile("00445790")


@pytest.mark.asyncio
@respx.mock
async def test_pagination_and_caching() -> None:
    reset_engine()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    base = "https://api.company-information.service.gov.uk"
    respx.get(f"{base}/company/00445790").mock(
        return_value=httpx.Response(
            200,
            json={"company_number": "00445790", "company_name": "TESCO PLC", "company_status": "active"},
        )
    )
    # Page 1 of officers (100 items) + Page 2 (1 item)
    page1_items = [{"name": f"Officer {i}"} for i in range(100)]
    page2_items = [{"name": "Officer 100"}]
    respx.get(f"{base}/company/00445790/officers", params={"items_per_page": 100, "start_index": 0}).mock(
        return_value=httpx.Response(200, json={"items": page1_items, "total_results": 101})
    )
    respx.get(f"{base}/company/00445790/officers", params={"items_per_page": 100, "start_index": 100}).mock(
        return_value=httpx.Response(200, json={"items": page2_items, "total_results": 101})
    )

    factory = get_session_factory()
    async with factory() as db:
        ch = CompaniesHouseClient(db=db, api_key="test-key", base_url=base)
        profile = await ch.get_company_profile("445790")
        assert profile["data"]["company_name"] == "TESCO PLC"
        # Second call should hit cache (even if route wasn't called again)
        profile_cached = await ch.get_company_profile("00445790")
        assert profile_cached["content_hash"] == profile["content_hash"]

        officers = await ch.get_officers("00445790")
        assert len(officers["items"]) == 101
        assert officers["is_complete"] is True

    await engine.dispose()
    reset_engine()


@pytest.mark.asyncio
@respx.mock
async def test_404_and_429_error_mapping() -> None:
    base = "https://api.company-information.service.gov.uk"
    respx.get(f"{base}/company/99999999").mock(return_value=httpx.Response(404))
    respx.get(f"{base}/company/00000001").mock(return_value=httpx.Response(429))

    ch = CompaniesHouseClient(api_key="test-key", base_url=base)
    with pytest.raises(CompaniesHouseNotFoundError):
        await ch.get_company_profile("99999999")
    with pytest.raises(CompaniesHouseRateLimitError):
        await ch.get_company_profile("00000001")
