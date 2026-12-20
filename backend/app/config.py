"""Environment-based application configuration."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Open Corporate Intelligence & Due Diligence Platform"
    app_env: Literal["development", "test", "production"] = "development"
    app_secret_key: str = "dev-secret-change-in-production"
    log_level: str = "INFO"

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/opencorp.db"

    # Redis (optional)
    redis_url: str = "redis://localhost:6379/0"

    # Companies House Official API (never hardcoded)
    companies_house_api_key: str = ""
    companies_house_base_url: str = "https://api.company-information.service.gov.uk"
    companies_house_cache_ttl_seconds: int = 86400

    # Data licensing & retention
    allow_non_commercial_datasets: bool = False
    retention_days: int = 90

    # Interchangeable AI provider
    llm_provider: Literal["none", "ollama", "openai_compatible"] = "none"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "llama3.1:8b"
    llm_api_key: str = ""
    llm_timeout_seconds: float = 30.0

    # Auth tokens for local/API RBAC (analyst vs reviewer)
    analyst_api_token: str = "dev-analyst-token"
    reviewer_api_token: str = "dev-reviewer-token"

    # Ownership graph limits
    max_ownership_depth: int = Field(default=5, ge=1, le=10)
    max_related_companies: int = Field(default=25, ge=1, le=100)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
