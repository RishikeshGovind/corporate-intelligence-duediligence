"""Interchangeable LLM provider interface (None/Deterministic, Ollama, OpenAI-compatible)."""

from __future__ import annotations

import json
from typing import Any, Protocol

import httpx

from app.config import get_settings


class LLMProvider(Protocol):
    """Protocol for interchangeable structured narrative providers."""

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Return a structured JSON object."""
        ...


class DeterministicFallbackProvider:
    """Zero-LLM deterministic provider that organises verified evidence without an external API."""

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        # Parse the structured packet passed in user_prompt if possible
        try:
            start = user_prompt.find("{")
            end = user_prompt.rfind("}")
            packet = json.loads(user_prompt[start : end + 1]) if start != -1 and end != -1 else {}
        except Exception:
            packet = {}

        company_name = packet.get("company_name", "Investigated Company")
        company_number = packet.get("company_number", "")
        evidence_items = [e for e in packet.get("evidence", []) if "id" in e]
        evidence_ids = [e["id"] for e in evidence_items]
        gap_ids = [
            e["id"]
            for e in evidence_items
            if e.get("claim_type") in ("source_gap", "unverified_limitation")
        ]
        cited_ids = list(dict.fromkeys([*evidence_ids[:2], *gap_ids]))

        claims = []
        if cited_ids:
            claims.append(
                {
                    "claim_id": "brief-1",
                    "statement": (
                        f"Investigation compiled public-register records for {company_name} "
                        f"({company_number}) with {len(evidence_ids)} traceable evidence item(s)."
                    ),
                    "evidence_ids": cited_ids,
                }
            )

        return {
            "executive_summary": (
                f"Automated public-data investigation completed for {company_name} ({company_number}). "
                f"{len(evidence_ids)} evidence record(s) collected. Human review is required."
            ),
            "claims": claims,
            "unresolved_questions": packet.get("default_unresolved_questions", []),
        }


class OpenAICompatibleProvider:
    """Adapter for Ollama (/v1), LM Studio (/v1), or external OpenAI-compatible endpoints."""

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload = {
            "model": self._model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)


def get_llm_provider() -> LLMProvider:
    """Return the configured LLM provider (defaults to DeterministicFallbackProvider)."""
    settings = get_settings()
    if settings.llm_provider in ("ollama", "openai_compatible"):
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            timeout=settings.llm_timeout_seconds,
        )
    return DeterministicFallbackProvider()
