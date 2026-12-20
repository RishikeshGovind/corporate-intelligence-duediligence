"""Deterministic financial, filing, charges, and insolvency analysis."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class FinancialStatementsInput(BaseModel):
    """Optional parsed financial figures with explicit reporting period and source."""

    period_end: str
    source_document: str
    turnover: float | None = None
    gross_profit: float | None = None
    operating_profit: float | None = None
    net_profit: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    total_assets: float | None = None
    total_liabilities: float | None = None
    cash: float | None = None
    shareholder_funds: float | None = None
    loans_and_borrowings: float | None = None
    auditor: str | None = None


class FinancialRiskIndicator(BaseModel):
    """A deterministic, explainable financial or filing indicator."""

    code: str
    severity: str  # low | medium | high
    title: str
    description: str


def analyse_financials_and_filings(
    profile: dict[str, Any],
    filings: list[dict[str, Any]],
    charges: list[dict[str, Any]],
    insolvency: dict[str, Any],
    statements: list[FinancialStatementsInput] | None = None,
) -> dict[str, Any]:
    """Analyse Companies House filings, charges, insolvency, and any parsed financial statements.

    Never confuses missing abbreviated/micro-entity account figures with financial distress.
    """
    indicators: list[FinancialRiskIndicator] = []
    accounts_meta = profile.get("accounts") or {}
    last_accounts = accounts_meta.get("last_accounts") or {}
    next_accounts = accounts_meta.get("next_accounts") or {}
    conf_stmt = profile.get("confirmation_statement") or {}

    if accounts_meta.get("overdue") or next_accounts.get("overdue"):
        indicators.append(
            FinancialRiskIndicator(
                code="overdue_accounts",
                severity="high",
                title="Overdue statutory accounts",
                description="Companies House record indicates statutory accounts are overdue.",
            )
        )
    if conf_stmt.get("overdue"):
        indicators.append(
            FinancialRiskIndicator(
                code="overdue_confirmation_statement",
                severity="medium",
                title="Overdue confirmation statement",
                description="Companies House record indicates confirmation statement is overdue.",
            )
        )

    # Check charges (extracting fixed/floating/negative-pledge flags)
    outstanding_charges = [
        c for c in charges if str(c.get("status") or "").lower() in ("outstanding", "part-satisfied")
    ]
    satisfied_charges = [
        c for c in charges if str(c.get("status") or "").lower() in ("fully-satisfied", "satisfied")
    ]
    fixed_charges = sum(
        1 for c in outstanding_charges if (c.get("particulars") or {}).get("contains_fixed_charge")
    )
    floating_charges = sum(
        1 for c in outstanding_charges if (c.get("particulars") or {}).get("contains_floating_charge")
    )
    negative_pledges = sum(
        1 for c in outstanding_charges if (c.get("particulars") or {}).get("contains_negative_pledge")
    )
    if outstanding_charges:
        indicators.append(
            FinancialRiskIndicator(
                code="outstanding_charges",
                severity="low",
                title=f"{len(outstanding_charges)} outstanding charge(s) registered",
                description=(
                    f"Secured lending / charges on register (fixed: {fixed_charges}, "
                    f"floating: {floating_charges}, negative pledge: {negative_pledges})."
                ),
            )
        )

    # Check insolvency (distinguishing benign MVL from distressed insolvency)
    insolvency_cases = insolvency.get("cases") or []
    distress_types = {
        "creditors-voluntary-liquidation",
        "compulsory-liquidation",
        "administration",
        "receivership",
        "administrative-receiver",
        "company-voluntary-arrangement",
    }
    distress_cases = [
        c for c in insolvency_cases if str(c.get("type") or "").lower() in distress_types
    ]
    mvl_cases = [
        c for c in insolvency_cases if "members-voluntary-liquidation" in str(c.get("type") or "").lower()
    ]
    if profile.get("has_insolvency_history") or insolvency_cases:
        severity = "high" if (distress_cases or not mvl_cases) else "low"
        detail = (
            f"{len(distress_cases)} distressed insolvency case(s), {len(mvl_cases)} solvent MVL case(s)."
            if insolvency_cases
            else "Insolvency history flag set on Companies House profile."
        )
        indicators.append(
            FinancialRiskIndicator(
                code="insolvency_history",
                severity=severity,
                title="Insolvency history or active insolvency proceedings",
                description=detail,
            )
        )

    # Abbreviated / micro-entity accounts note
    last_acc_type = str(last_accounts.get("type") or "")
    abbreviated_note: str | None = None
    if any(k in last_acc_type.lower() for k in ("micro", "abbreviated", "total-exemption", "unaudited-abridged")):
        abbreviated_note = (
            f"Last accounts filed as '{last_acc_type}'. Turnover and P&L figures are lawfully "
            "omitted under UK small/micro-entity exemptions; absence of P&L is not evidence of distress."
        )

    # Ratios from any parsed statements
    ratios: list[dict[str, Any]] = []
    for stmt in statements or []:
        net_assets = (
            (stmt.total_assets - stmt.total_liabilities)
            if stmt.total_assets is not None and stmt.total_liabilities is not None
            else stmt.shareholder_funds
        )
        current_ratio = (
            round(stmt.current_assets / stmt.current_liabilities, 2)
            if stmt.current_assets is not None and stmt.current_liabilities not in (None, 0)
            else None
        )
        if net_assets is not None and net_assets < 0:
            indicators.append(
                FinancialRiskIndicator(
                    code="negative_net_assets",
                    severity="high",
                    title=f"Negative net assets ({net_assets:,.2f}) for period ending {stmt.period_end}",
                    description=f"Derived from {stmt.source_document}.",
                )
            )
        ratios.append(
            {
                "period_end": stmt.period_end,
                "source_document": stmt.source_document,
                "net_assets": net_assets,
                "current_ratio": current_ratio,
                "turnover": stmt.turnover,
                "operating_profit": stmt.operating_profit,
                "net_profit": stmt.net_profit,
                "cash": stmt.cash,
                "auditor": stmt.auditor,
            }
        )

    return {
        "accounts_summary": {
            "last_accounts_made_up_to": last_accounts.get("made_up_to"),
            "last_accounts_type": last_acc_type or None,
            "next_accounts_due": next_accounts.get("due_on"),
            "accounts_overdue": bool(accounts_meta.get("overdue") or next_accounts.get("overdue")),
            "confirmation_statement_overdue": bool(conf_stmt.get("overdue")),
            "abbreviated_accounts_note": abbreviated_note,
        },
        "charges_summary": {
            "total": len(charges),
            "outstanding": len(outstanding_charges),
            "satisfied": len(satisfied_charges),
            "fixed_charges": fixed_charges,
            "floating_charges": floating_charges,
            "negative_pledges": negative_pledges,
        },
        "insolvency_summary": {
            "has_insolvency_history": bool(profile.get("has_insolvency_history") or insolvency_cases),
            "cases_count": len(insolvency_cases),
            "distress_cases_count": len(distress_cases),
            "mvl_cases_count": len(mvl_cases),
            "cases": insolvency_cases,
        },
        "filing_count": len(filings),
        "parsed_statements": ratios,
        "indicators": [i.model_dump() for i in indicators],
    }
