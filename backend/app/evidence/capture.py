"""Forensic web-evidence capture and immutable snapshot archiving.

Adapts HTTP capture metadata preservation, content-addressed snapshots, and
SSRF validation from opensanctions/pravda (MIT).
"""

from __future__ import annotations

import hashlib
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from app.agent.tools import sanitise_untrusted_text, validate_safe_public_url

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


class CapturedWebSnapshot(BaseModel):
    """Immutable capture metadata and content hash for an external public URL."""

    original_url: str
    final_url: str
    http_status: int
    content_hash: str
    retrieved_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    snapshot_path: str
    extracted_text: str
    injection_signals_detected: list[str] = Field(default_factory=list)


def _html_to_plain_text(html: str) -> str:
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", html)
    stripped = _TAG_RE.sub(" ", no_scripts)
    return re.sub(r"\s+", " ", stripped).strip()


async def capture_web_evidence(
    *,
    investigation_id: str,
    url: str,
    snapshot_root: str = "./data/evidence_snapshots",
    raw_html: str | None = None,
    http_client: httpx.AsyncClient | None = None,
    max_bytes: int = 2_000_000,
) -> CapturedWebSnapshot:
    """Safely fetch (or archive) a public web page with SSRF protection and SHA-256 snapshot."""
    safe_url = validate_safe_public_url(url)
    final_url = safe_url
    status_code = 200

    if raw_html is None:
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=15.0, follow_redirects=False)
        try:
            async with client.stream("GET", safe_url) as resp:
                status_code = resp.status_code
                final_url = str(resp.url)
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    remaining = max_bytes - total
                    if remaining <= 0:
                        break
                    chunks.append(chunk[:remaining])
                    total += min(len(chunk), remaining)
                    if total >= max_bytes:
                        break
                raw_bytes = b"".join(chunks)
            raw_html = raw_bytes.decode("utf-8", errors="replace")
        finally:
            if owns_client:
                await client.aclose()

    content_hash = hashlib.sha256(raw_html.encode("utf-8")).hexdigest()
    target_dir = Path(snapshot_root) / investigation_id
    os.makedirs(target_dir, exist_ok=True)
    snap_path = target_dir / f"{content_hash[:16]}.html"
    snap_path.write_text(raw_html, encoding="utf-8")

    plain = _html_to_plain_text(raw_html)
    wrapped_text, injection_signals = sanitise_untrusted_text(plain)

    return CapturedWebSnapshot(
        original_url=safe_url,
        final_url=final_url,
        http_status=status_code,
        content_hash=content_hash,
        snapshot_path=str(snap_path),
        extracted_text=wrapped_text,
        injection_signals_detected=injection_signals,
    )
