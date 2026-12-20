"""Deterministic ordered human-review stage-gate machine.

Adapted from toMCustos/tcaml-framework (MIT) GateMachine pattern:
separates content generation from control, enforces sequential gate confirmation
with exact keywords, and blocks out-of-order approvals or unreviewed releases.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel

GATE_SEQUENCE: list[str] = [
    "G1_IDENTITY",
    "G2_OWNERSHIP",
    "G3_SCREENING",
    "G4_FINANCIALS",
    "G5_RELEASE",
]

DEFAULT_GATE_KEYWORDS: dict[str, list[str]] = {
    "G1_IDENTITY": ["confirm-identity"],
    "G2_OWNERSHIP": ["confirm-ownership"],
    "G3_SCREENING": ["confirm-screening"],
    "G4_FINANCIALS": ["confirm-financials"],
    "G5_RELEASE": ["release-report", "escalate-report"],
}


class GateTransitionError(ValueError):
    """Raised when a gate transition violates ordering or keyword rules."""


class GateState(BaseModel):
    """State of a single human-review gate."""

    gate_id: str
    status: Literal["pending", "confirmed", "reopened"] = "pending"
    expected_keywords: list[str]
    keyword_received: str | None = None
    confirmed_by: str | None = None
    confirmed_at: str | None = None
    reopened_reason: str | None = None


def init_gates() -> dict[str, dict[str, Any]]:
    """Initialize ordered G1-G5 gates in pending state."""
    return {
        gid: GateState(
            gate_id=gid,
            status="pending",
            expected_keywords=list(DEFAULT_GATE_KEYWORDS[gid]),
        ).model_dump()
        for gid in GATE_SEQUENCE
    }


def confirm_gate(
    gates_dict: dict[str, dict[str, Any]],
    *,
    gate_id: str,
    keyword: str,
    actor_id: str,
) -> dict[str, dict[str, Any]]:
    """Confirm a gate in strict sequential order using an exact expected keyword."""
    if gate_id not in GATE_SEQUENCE:
        raise GateTransitionError(f"Unknown gate '{gate_id}'.")

    idx = GATE_SEQUENCE.index(gate_id)
    for prev_gid in GATE_SEQUENCE[:idx]:
        prev_state = gates_dict.get(prev_gid) or {}
        if prev_state.get("status") != "confirmed":
            raise GateTransitionError(
                f"Cannot confirm '{gate_id}' before prior gate '{prev_gid}' is confirmed."
            )

    current = GateState(**gates_dict[gate_id])
    if keyword not in current.expected_keywords:
        raise GateTransitionError(
            f"Invalid keyword '{keyword}' for '{gate_id}'. Expected one of: {current.expected_keywords}"
        )

    current.status = "confirmed"
    current.keyword_received = keyword
    current.confirmed_by = actor_id
    current.confirmed_at = datetime.now(UTC).isoformat()
    current.reopened_reason = None

    updated = dict(gates_dict)
    updated[gate_id] = current.model_dump()
    return updated


def reopen_gate(
    gates_dict: dict[str, dict[str, Any]],
    *,
    gate_id: str,
    reason: str,
) -> dict[str, dict[str, Any]]:
    """Reopen a gate and reset all downstream gates to pending."""
    if gate_id not in GATE_SEQUENCE:
        raise GateTransitionError(f"Unknown gate '{gate_id}'.")

    idx = GATE_SEQUENCE.index(gate_id)
    updated = dict(gates_dict)

    target = GateState(**updated[gate_id])
    target.status = "reopened"
    target.keyword_received = None
    target.confirmed_by = None
    target.confirmed_at = None
    target.reopened_reason = reason
    updated[gate_id] = target.model_dump()

    for downstream_gid in GATE_SEQUENCE[idx + 1 :]:
        ds = GateState(**updated[downstream_gid])
        ds.status = "pending"
        ds.keyword_received = None
        ds.confirmed_by = None
        ds.confirmed_at = None
        updated[downstream_gid] = ds.model_dump()

    return updated


def is_release_gate_confirmed(gates_dict: dict[str, dict[str, Any]] | None) -> bool:
    """Return True iff all gates G1-G5 are confirmed."""
    if not gates_dict:
        return False
    return all((gates_dict.get(gid) or {}).get("status") == "confirmed" for gid in GATE_SEQUENCE)
