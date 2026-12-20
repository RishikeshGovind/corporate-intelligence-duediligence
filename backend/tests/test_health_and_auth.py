"""Foundation tests for health check and role-based auth."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from httpx import AsyncClient

from app.auth.dependencies import get_current_actor, require_reviewer


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["allow_non_commercial_datasets"] is False


def test_role_enforcement() -> None:
    analyst = get_current_actor(x_api_token="dev-analyst-token", x_actor_id="alice")
    assert analyst.role == "analyst"
    assert analyst.actor_id == "alice"

    with pytest.raises(HTTPException) as exc:
        require_reviewer(x_api_token="dev-analyst-token", x_actor_id="alice")
    assert exc.value.status_code == 403

    reviewer = require_reviewer(x_api_token="dev-reviewer-token", x_actor_id="bob")
    assert reviewer.role == "reviewer"
    assert reviewer.actor_id == "bob"


def test_production_rejects_default_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings

    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        with pytest.raises(HTTPException) as exc:
            get_current_actor(x_api_token="dev-reviewer-token", x_actor_id="bob")
        assert exc.value.status_code == 503

        monkeypatch.setenv("APP_SECRET_KEY", "prod-secret-long-random")
        monkeypatch.setenv("ANALYST_API_TOKEN", "prod-analyst-token")
        monkeypatch.setenv("REVIEWER_API_TOKEN", "prod-reviewer-token")
        get_settings.cache_clear()

        with pytest.raises(HTTPException) as exc_missing:
            get_current_actor(x_api_token=None, x_actor_id="bob")
        assert exc_missing.value.status_code == 401

        actor = require_reviewer(x_api_token="prod-reviewer-token", x_actor_id="bob")
        assert actor.role == "reviewer"
    finally:
        get_settings.cache_clear()
