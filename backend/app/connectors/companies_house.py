"""Official UK Companies House REST API connector.

Adapts rate-limiting and raw-JSON caching patterns from foretak/registry-mcp (MIT)
and list-pagination completeness checks from StephenAbbott/opencheck (MIT).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.connectors.identification import normalise_company_number
from app.db.models import ApiCache

logger = logging.getLogger(__name__)

_LIST_PAGE_SIZE = 100
_MAX_LIST_PAGES = 20
_TIMEOUT = httpx.Timeout(10.0)
_RETRY_BACKOFF_SECONDS = 0.25
_CACHE_NAMESPACE = "companies_house"


class CompaniesHouseError(Exception):
    """Base error for Companies House connector."""


class CompaniesHouseConfigError(CompaniesHouseError):
    """Raised when COMPANIES_HOUSE_API_KEY is missing."""


class CompaniesHouseNotFoundError(CompaniesHouseError):
    """Raised when the requested company or resource returns 404."""


class CompaniesHouseRateLimitError(CompaniesHouseError):
    """Raised when Companies House returns HTTP 429 or token bucket is exhausted."""


class CompaniesHouseUpstreamError(CompaniesHouseError):
    """Raised on upstream 5xx, auth failure, or network timeout."""


class _TokenBucket:
    """In-process async token bucket (600 requests / 5 minutes)."""

    def __init__(self, capacity: float = 600.0, refill_per_second: float = 2.0) -> None:
        self._capacity = capacity
        self._tokens = capacity
        self._refill_per_second = refill_per_second
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, max_wait: float = 2.0) -> None:
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_refill
            self._tokens = min(self._capacity, self._tokens + elapsed * self._refill_per_second)
            self._last_refill = now
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return
            needed = (1.0 - self._tokens) / self._refill_per_second
            if needed > max_wait:
                raise CompaniesHouseRateLimitError("Local Companies House rate-limit budget exceeded.")
            await asyncio.sleep(needed)
            self._tokens = 0.0
            self._last_refill = time.monotonic()


_bucket = _TokenBucket()


def _sha256_json(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class CompaniesHouseClient:
    """Async client for the official UK Companies House REST API."""

    def __init__(
        self,
        db: AsyncSession | None = None,
        http_client: httpx.AsyncClient | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        settings = get_settings()
        self._db = db
        self._api_key = (api_key if api_key is not None else settings.companies_house_api_key).strip()
        self._base_url = (base_url or settings.companies_house_base_url).rstrip("/")
        self._cache_ttl = settings.companies_house_cache_ttl_seconds
        self._external_client = http_client
        self._db_lock = asyncio.Lock()

    def _require_key(self) -> str:
        if not self._api_key:
            raise CompaniesHouseConfigError(
                "COMPANIES_HOUSE_API_KEY is not configured. Register at "
                "https://developer.company-information.service.gov.uk/"
            )
        return self._api_key

    async def _get_cached(self, cache_key: str) -> dict[str, Any] | None:
        if self._db is None:
            return None
        async with self._db_lock:
            stmt = select(ApiCache).where(ApiCache.cache_key == cache_key)
            res = await self._db.execute(stmt)
            row = res.scalar_one_or_none()
            if row is None:
                return None
            now = datetime.now(UTC)
            expires = row.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=UTC)
            if expires < now:
                return None
            return {
                "payload": row.payload_json,
                "content_hash": row.content_hash,
                "fetched_at": row.fetched_at.isoformat(),
                "cached": True,
            }

    async def _set_cached(self, cache_key: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(UTC)
        content_hash = _sha256_json(payload)
        if self._db is not None:
            async with self._db_lock:
                expires = now + timedelta(seconds=self._cache_ttl)
                existing = await self._db.get(ApiCache, cache_key)
                if existing is None:
                    self._db.add(
                        ApiCache(
                            cache_key=cache_key,
                            namespace=_CACHE_NAMESPACE,
                            payload_json=payload,
                            content_hash=content_hash,
                            fetched_at=now,
                            expires_at=expires,
                        )
                    )
                else:
                    existing.payload_json = payload
                    existing.content_hash = content_hash
                    existing.fetched_at = now
                    existing.expires_at = expires
                await self._db.flush()
        return {
            "payload": payload,
            "content_hash": content_hash,
            "fetched_at": now.isoformat(),
            "cached": False,
        }

    async def _request_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        allow_404: bool = False,
    ) -> dict[str, Any]:
        key = self._require_key()
        cache_key = f"{_CACHE_NAMESPACE}:{path}:{json.dumps(params or {}, sort_keys=True)}"
        cached = await self._get_cached(cache_key)
        if cached is not None:
            return cached

        await _bucket.acquire()
        url = f"{self._base_url}{path}"
        auth = httpx.BasicAuth(key, "")

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            timeout=_TIMEOUT,
            headers={"Accept": "application/json"},
        )
        try:
            last_exc: Exception | None = None
            for attempt in range(2):
                try:
                    resp = await client.get(url, params=params, auth=auth)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_exc = exc
                    if attempt == 0:
                        await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
                        continue
                    raise CompaniesHouseUpstreamError(f"Companies House request failed: {exc}") from exc

                if resp.status_code == 200:
                    data = resp.json()
                    return await self._set_cached(cache_key, data)
                if resp.status_code == 404:
                    if allow_404:
                        return await self._set_cached(cache_key, {"_not_found": True, "items": []})
                    raise CompaniesHouseNotFoundError(f"Resource not found: {path}")
                if resp.status_code == 429:
                    raise CompaniesHouseRateLimitError("Companies House API rate limit (429) exceeded.")
                if resp.status_code in (401, 403):
                    raise CompaniesHouseUpstreamError("Companies House API authentication failed (401/403).")
                if resp.status_code >= 500 and attempt == 0:
                    await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
                    continue
                raise CompaniesHouseUpstreamError(
                    f"Companies House API returned HTTP {resp.status_code} for {path}"
                )
            raise CompaniesHouseUpstreamError(f"Companies House request failed: {last_exc}")
        finally:
            if owns_client:
                await client.aclose()

    async def _fetch_paginated(
        self,
        path: str,
        extra_params: dict[str, Any] | None = None,
        *,
        max_pages: int = _MAX_LIST_PAGES,
    ) -> dict[str, Any]:
        """Fetch pages of a Companies House list endpoint up to max_pages."""
        all_items: list[Any] = []
        total_results: int | None = None
        fetched_at = datetime.now(UTC).isoformat()
        capped = False

        for page_idx in range(max_pages):
            params = dict(extra_params or {})
            params["items_per_page"] = _LIST_PAGE_SIZE
            params["start_index"] = page_idx * _LIST_PAGE_SIZE
            res = await self._request_json(path, params=params, allow_404=True)
            payload = res["payload"]
            fetched_at = res["fetched_at"]
            if payload.get("_not_found"):
                return {
                    "items": [],
                    "total_results": 0,
                    "is_complete": True,
                    "fetched_at": fetched_at,
                    "source_url": f"{self._base_url}{path}",
                    "not_found": True,
                }
            items = payload.get("items") or []
            if total_results is None:
                tr = payload.get("total_results")
                if tr is None:
                    tr = payload.get("total_count")
                total_results = int(tr) if isinstance(tr, int) else None
            all_items.extend(items)
            if len(items) < _LIST_PAGE_SIZE:
                break
            if total_results is not None and len(all_items) >= total_results:
                break
        else:
            capped = True

        return {
            "items": all_items,
            "total_results": total_results if total_results is not None else len(all_items),
            "is_complete": not capped,
            "fetched_at": fetched_at,
            "source_url": f"{self._base_url}{path}",
            "not_found": False,
        }

    async def search_companies(self, query: str, items_per_page: int = 20) -> dict[str, Any]:
        res = await self._request_json(
            "/search/companies",
            params={"q": query, "items_per_page": items_per_page},
        )
        return {
            "items": res["payload"].get("items") or [],
            "total_results": res["payload"].get("total_results", 0),
            "fetched_at": res["fetched_at"],
            "source_url": f"{self._base_url}/search/companies",
        }

    async def search_disqualified_officers(self, name: str, items_per_page: int = 10) -> dict[str, Any]:
        res = await self._request_json(
            "/search/disqualified-officers",
            params={"q": name, "items_per_page": items_per_page},
            allow_404=True,
        )
        return {
            "items": res["payload"].get("items") or [],
            "total_results": res["payload"].get("total_results", 0),
            "fetched_at": res["fetched_at"],
            "source_url": f"{self._base_url}/search/disqualified-officers",
        }

    async def get_company_profile(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        res = await self._request_json(f"/company/{num}")
        return {
            "data": res["payload"],
            "content_hash": res["content_hash"],
            "fetched_at": res["fetched_at"],
            "source_url": f"{self._base_url}/company/{num}",
        }

    async def get_officers(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        return await self._fetch_paginated(f"/company/{num}/officers")

    async def get_officer_appointments(self, officer_id: str) -> dict[str, Any]:
        return await self._fetch_paginated(f"/officers/{officer_id}/appointments", max_pages=2)

    async def get_pscs(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        return await self._fetch_paginated(f"/company/{num}/persons-with-significant-control")

    async def get_psc_statements(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        return await self._fetch_paginated(
            f"/company/{num}/persons-with-significant-control-statements"
        )

    async def get_filing_history(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        return await self._fetch_paginated(f"/company/{num}/filing-history", max_pages=2)

    async def get_charges(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        return await self._fetch_paginated(f"/company/{num}/charges")

    async def get_insolvency(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        res = await self._request_json(f"/company/{num}/insolvency", allow_404=True)
        payload = res["payload"]
        return {
            "data": payload,
            "not_found": bool(payload.get("_not_found")),
            "content_hash": res["content_hash"],
            "fetched_at": res["fetched_at"],
            "source_url": f"{self._base_url}/company/{num}/insolvency",
        }

    async def get_exemptions(self, company_number: str) -> dict[str, Any]:
        num = normalise_company_number(company_number)
        res = await self._request_json(f"/company/{num}/exemptions", allow_404=True)
        return {
            "data": res["payload"],
            "content_hash": res["content_hash"],
            "fetched_at": res["fetched_at"],
            "source_url": f"{self._base_url}/company/{num}/exemptions",
        }

    async def fetch_full_company_bundle(self, company_number: str) -> dict[str, Any]:
        """Retrieve complete official Companies House data bundle for a company."""
        num = normalise_company_number(company_number)
        profile, officers, pscs, psc_statements, filings, charges, insolvency, exemptions = (
            await asyncio.gather(
                self.get_company_profile(num),
                self.get_officers(num),
                self.get_pscs(num),
                self.get_psc_statements(num),
                self.get_filing_history(num),
                self.get_charges(num),
                self.get_insolvency(num),
                self.get_exemptions(num),
            )
        )
        return {
            "company_number": num,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "profile": profile,
            "officers": officers,
            "pscs": pscs,
            "psc_statements": psc_statements,
            "filing_history": filings,
            "charges": charges,
            "insolvency": insolvency,
            "exemptions": exemptions,
        }
