"""Role-based authentication dependencies for analysts and human reviewers."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Literal

from fastapi import Header, HTTPException, status

from app.config import get_settings

Role = Literal["analyst", "reviewer"]

_INSECURE_DEFAULT_TOKENS = frozenset(
    {
        "",
        "dev-analyst-token",
        "dev-reviewer-token",
        "dev-secret-change-in-production",
        "change-me-in-production-use-a-long-random-string",
    }
)


@dataclass(frozen=True)
class Actor:
    """Authenticated API actor."""

    actor_id: str
    role: Role


def get_current_actor(
    x_api_token: str | None = Header(default=None, alias="X-API-Token"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-Id"),
) -> Actor:
    """Authenticate an API caller via X-API-Token.

    In development/test mode, if no token is provided, defaults to a read-only/analyst
    local user unless a reviewer-only endpoint explicitly checks ``require_reviewer``.
    In production, non-default tokens are mandatory.
    """
    settings = get_settings()
    actor_id = (x_actor_id or "local-user").strip() or "local-user"

    if settings.app_env == "production" and (
        settings.analyst_api_token in _INSECURE_DEFAULT_TOKENS
        or settings.reviewer_api_token in _INSECURE_DEFAULT_TOKENS
        or settings.app_secret_key in _INSECURE_DEFAULT_TOKENS
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Production authentication tokens are not securely configured.",
        )

    if x_api_token:
        if hmac.compare_digest(x_api_token, settings.reviewer_api_token):
            return Actor(actor_id=actor_id, role="reviewer")
        if hmac.compare_digest(x_api_token, settings.analyst_api_token):
            return Actor(actor_id=actor_id, role="analyst")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API token.",
        )

    if settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-API-Token header is required in production.",
        )
    return Actor(actor_id=actor_id, role="analyst")


def require_reviewer(
    x_api_token: str | None = Header(default=None, alias="X-API-Token"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-Id"),
) -> Actor:
    """Enforce that only a human with the ``reviewer`` role can record review decisions."""
    actor = get_current_actor(x_api_token=x_api_token, x_actor_id=x_actor_id)
    if actor.role != "reviewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Human reviewer role required for this action.",
        )
    return actor
