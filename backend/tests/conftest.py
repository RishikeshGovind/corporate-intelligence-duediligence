"""Shared pytest fixtures for backend tests."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

os.environ["APP_ENV"] = "test"

from app.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, reset_engine
from app.main import create_app


@pytest.fixture(scope="function")
async def client(tmp_path: Path) -> AsyncGenerator[AsyncClient, None]:
    """Create an isolated per-test SQLite database and AsyncClient."""
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp_path}/test.db"
    get_settings.cache_clear()
    reset_engine()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = create_app()
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        await engine.dispose()
        reset_engine()
