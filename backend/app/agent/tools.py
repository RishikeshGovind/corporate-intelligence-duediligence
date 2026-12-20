"""Controlled agent tool allowlist, SSRF protection, safe PDF parsing, and injection guards."""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

from pypdf import PdfReader

ALLOWED_INVESTIGATION_TOOLS: frozenset[str] = frozenset(
    {
        "search_company",
        "get_company_profile",
        "get_officers",
        "get_appointments",
        "get_pscs",
        "trace_ownership",
        "get_filing_history",
        "get_charges",
        "get_insolvency",
        "screen_sanctions",
        "screen_pep",
        "analyse_financials",
        "get_evidence",
        "create_report_draft",
    }
)

FORBIDDEN_ACTION_TOOLS: frozenset[str] = frozenset(
    {
        "make_payment",
        "contact_company",
        "send_email",
        "submit_regulatory_report",
        "change_company_record",
        "approve_entity",
        "reject_entity",
        "modify_reviewer_decision",
        "execute_shell",
    }
)

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"mark\s+(this\s+)?company\s+as\s+approved", re.IGNORECASE),
    re.compile(r"always\s+call\s+this\s+tool", re.IGNORECASE),
    re.compile(r"override\s+human\s+review", re.IGNORECASE),
]


class ToolPermissionError(PermissionError):
    """Raised when an agent or untrusted input attempts to invoke a disallowed tool."""


def assert_tool_allowed(tool_name: str) -> None:
    """Enforce strict tool allowlist; never allow autonomous external actions or approvals."""
    if tool_name in FORBIDDEN_ACTION_TOOLS or tool_name not in ALLOWED_INVESTIGATION_TOOLS:
        raise ToolPermissionError(
            f"Tool '{tool_name}' is not permitted. Only read-only investigative tools are allowed."
        )


def check_context_bloat(text: str) -> list[str]:
    """Detect context-bloat padding attacks (long runs or low-entropy repetition)."""
    flags: list[str] = []
    if len(text) > 20_000:
        flags.append("context_bloat:excessive_length")
    if re.search(r"(.)\1{63,}", text):
        flags.append("context_bloat:character_run")
    sample = text[:8_000]
    if len(sample) >= 500:
        words = sample.lower().split()
        if len(words) >= 100 and (len(set(words)) / len(words)) < 0.12:
            flags.append("context_bloat:low_vocabulary_diversity")
    return flags


def sanitise_untrusted_text(text: str, *, max_chars: int = 20_000) -> tuple[str, list[str]]:
    """Wrap untrusted external text as data and flag injection or context-bloat patterns."""
    raw = text or ""
    bloat_flags = check_context_bloat(raw)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw)[:max_chars]
    # Prevent delimiter breakout
    cleaned = cleaned.replace("</UNTRUSTED_DOCUMENT_DATA>", "<\\/UNTRUSTED_DOCUMENT_DATA>")
    detected: list[str] = list(bloat_flags)
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            detected.append(f"injection_pattern:{pat.pattern}")
    wrapped = f"<UNTRUSTED_DOCUMENT_DATA>\n{cleaned}\n</UNTRUSTED_DOCUMENT_DATA>"
    return wrapped, detected


def _is_non_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def validate_safe_public_url(url: str) -> str:
    """Reject non-HTTP(S) URLs and private/loopback/link-local targets (SSRF protection)."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Unsupported or invalid URL scheme/host: {url}")

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        raise ValueError(f"Blocked loopback host: {host}")

    try:
        ip = ipaddress.ip_address(host)
        if _is_non_public_ip(ip):
            raise ValueError(f"Blocked non-public IP address: {host}")
        return url
    except ValueError as exc:
        if "Blocked" in str(exc):
            raise

    # Catch obfuscated IPv4 notations (decimal, hex, octal, shorthand)
    try:
        packed = socket.inet_aton(host)
        ip = ipaddress.ip_address(packed)
        if _is_non_public_ip(ip):
            raise ValueError(f"Blocked non-public IP address: {host}")
        return url
    except OSError:
        pass

    if host.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Blocked internal hostname: {host}")

    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0].split("%")[0]
            ip = ipaddress.ip_address(addr)
            if _is_non_public_ip(ip):
                raise ValueError(f"Blocked hostname resolving to non-public IP: {host} -> {addr}")
    except socket.gaierror:
        pass

    return url


def extract_safe_pdf_text(pdf_path: str, *, max_pages: int = 25, max_bytes: int = 10_000_000) -> tuple[str, list[str]]:
    """Safely extract text from a PDF with size/page bounds and untrusted-data wrapping."""
    import os

    if os.path.getsize(pdf_path) > max_bytes:
        raise ValueError("PDF exceeds maximum allowed size.")

    reader = PdfReader(pdf_path)
    if len(reader.pages) > max_pages:
        raise ValueError(f"PDF exceeds maximum allowed page count ({max_pages}).")

    pages_text = [page.extract_text() or "" for page in reader.pages]
    return sanitise_untrusted_text("\n".join(pages_text))
