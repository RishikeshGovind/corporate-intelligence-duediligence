"use client";

import { ExternalLink, FileText, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { formatLabel, formatSentence } from "./EvidenceDrawer";

function formatCompactMoney(val: unknown): string {
  if (val === null || val === undefined || val === "") return "—";
  const num = Number(val);
  if (Number.isNaN(num)) return "—";
  const abs = Math.abs(num);
  const sign = num < 0 ? "-" : "";
  if (abs >= 1_000_000_000) return `${sign}£${(abs / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${sign}£${(abs / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${sign}£${(abs / 1_000).toFixed(1)}K`;
  return `${sign}£${abs.toLocaleString()}`;
}

const FORM_NAMES: Record<string, string> = {
  AA: "Annual Accounts",
  AAMD: "Amended Accounts",
  AA01: "Change of Accounting Reference Date",
  CS01: "Confirmation Statement",
  AR01: "Annual Return",
  AP01: "Director Appointed",
  AP02: "Corporate Director Appointed",
  AP03: "Secretary Appointed",
  TM01: "Director Terminated",
  TM02: "Secretary Terminated",
  CH01: "Director Details Changed",
  CH02: "Corporate Director Changed",
  AD01: "Registered Office Changed",
  AD02: "SAIL Address Changed",
  SH01: "Share Allotment",
  SH02: "Share Consolidation / Sub-division",
  SH06: "Share Cancellation",
  SH07: "Notice of Cancellation of Shares",
  MR01: "Charge Registered",
  MR04: "Charge Satisfied",
  MR05: "Part Release of Charge",
  MG01: "Mortgage / Charge",
  PSC01: "Individual PSC Notified",
  PSC02: "Relevant Legal Entity PSC",
  PSC04: "PSC Details Changed",
  PSC07: "PSC Ceased",
  IN01: "Incorporation",
  NEWINC: "Incorporation",
  DS01: "Strike-Off Application",
  RES15: "Special Resolution",
};

const SIGNAL_CATEGORIES = new Set([
  "accounts",
  "officer_change",
  "ownership_change",
  "incorporation",
]);

const SIGNAL_CODES = new Set([
  "MR01",
  "MR04",
  "MR05",
  "MG01",
  "DS01",
  "DS02",
  "LIQ01",
  "LIQ02",
]);

const FILING_CATEGORIES = [
  ["all", "All"],
  ["accounts", "Accounts"],
  ["officer_change", "Officers"],
  ["ownership_change", "Ownership"],
  ["confirmation_statement", "Confirmation"],
  ["address_change", "Address"],
  ["incorporation", "Incorporation"],
  ["other", "Other"],
] as const;

export function FinancialsAndFilingsTab({
  companyNumber,
  financials,
  charges,
  filings,
}: {
  companyNumber: string;
  financials: Record<string, unknown>;
  charges: Array<Record<string, unknown>>;
  filings: Array<Record<string, unknown>>;
}) {
  const [filingFilter, setFilingFilter] = useState("");
  const [filingCategory, setFilingCategory] = useState<string>("all");
  const [signalOnly, setSignalOnly] = useState(true);
  const [showAllFilings, setShowAllFilings] = useState(false);
  const [chargeFilter, setChargeFilter] = useState<"all" | "outstanding" | "satisfied">("all");
  const [expandedCharge, setExpandedCharge] = useState<number | null>(null);

  const accounts = (financials.accounts_summary || {}) as Record<string, unknown>;
  const chargesSummary = (financials.charges_summary || {}) as Record<string, unknown>;
  const insolvencySummary = (financials.insolvency_summary || {}) as Record<string, unknown>;
  const finIndicators = (financials.indicators || []) as Array<Record<string, unknown>>;
  const parsedStatements = (financials.parsed_statements || []) as Array<Record<string, unknown>>;

  // Key milestone filings for the First-Glance Signals card
  const latestAccounts = useMemo(
    () => filings.find((f) => String(f.event_category) === "accounts"),
    [filings]
  );
  const latestConfirmation = useMemo(
    () => filings.find((f) => String(f.event_category) === "confirmation_statement"),
    [filings]
  );
  const latestOfficerChange = useMemo(
    () => filings.find((f) => String(f.event_category) === "officer_change"),
    [filings]
  );

  // Yearly filing volume (last 5 years present in data)
  const yearlyCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const f of filings) {
      const yr = String(f.date || "").slice(0, 4);
      if (/^\d{4}$/.test(yr)) {
        map.set(yr, (map.get(yr) || 0) + 1);
      }
    }
    return Array.from(map.entries())
      .sort((a, b) => a[0].localeCompare(b[0]))
      .slice(-6);
  }, [filings]);

  const maxYearCount = Math.max(1, ...yearlyCounts.map(([, c]) => c));

  // Category counts
  const categoryCounts = useMemo(() => {
    return filings.reduce<Record<string, number>>((acc, f) => {
      const cat = String(f.event_category || "other");
      acc[cat] = (acc[cat] || 0) + 1;
      return acc;
    }, {});
  }, [filings]);

  // Charges filtering
  const filteredCharges = charges.filter((c) => {
    const st = String(c.status || "").toLowerCase();
    const isOut = st === "outstanding" || st === "part-satisfied";
    if (chargeFilter === "outstanding") return isOut;
    if (chargeFilter === "satisfied") return !isOut;
    return true;
  });

  // Filings filtering
  const fQuery = filingFilter.trim().toLowerCase();
  const isSignalFiling = (f: Record<string, unknown>) =>
    SIGNAL_CATEGORIES.has(String(f.event_category || "")) ||
    SIGNAL_CODES.has(String(f.filing_type || "").toUpperCase());

  const signalCount = useMemo(() => filings.filter(isSignalFiling).length, [filings]);

  const visibleFilings = filings.filter((f) => {
    const cat = String(f.event_category || "other");
    if (signalOnly && filingCategory === "all" && !isSignalFiling(f)) return false;
    if (filingCategory !== "all" && cat !== filingCategory) return false;
    if (!fQuery) return true;
    const code = String(f.filing_type || "").toUpperCase();
    const friendly = (FORM_NAMES[code] || "").toLowerCase();
    return (
      code.toLowerCase().includes(fQuery) ||
      friendly.includes(fQuery) ||
      String(f.description || "").toLowerCase().includes(fQuery)
    );
  });

  const displayedFilings = showAllFilings ? visibleFilings : visibleFilings.slice(0, 40);

  return (
    <div className="space-y-4">
      {/* Row 1: Statutory Health Strip */}
      <section className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-slate-200 rounded-xl border border-slate-200 bg-white overflow-hidden text-xs">
        {/* Accounts */}
        <div className="p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-slate-900">Accounts &amp; Statutory</p>
            <span className={accounts.accounts_overdue ? "text-red-700 font-medium" : "text-slate-500"}>
              {accounts.accounts_overdue ? "▲ Overdue" : "✓ Current"}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-y-1 text-slate-600 tabular-nums">
            <span>Last made up to</span>
            <strong className="text-right text-slate-900">
              {String(accounts.last_accounts_made_up_to || "N/A")}
            </strong>
            <span>Accounts type</span>
            <strong className="text-right text-slate-900">
              {formatLabel(accounts.last_accounts_type || "N/A")}
            </strong>
            <span>Next due</span>
            <strong className="text-right text-slate-900">
              {String(accounts.next_accounts_due || "N/A")}
            </strong>
          </div>
          <div className="pt-1 border-t border-slate-100 flex items-center justify-between text-[11px]">
            <span className="text-slate-500">Confirmation stmt</span>
            <span
              className={
                accounts.confirmation_statement_overdue
                  ? "text-amber-700 font-medium"
                  : "text-slate-600"
              }
            >
              {accounts.confirmation_statement_overdue ? "● Overdue" : "✓ Current"}
            </span>
          </div>
          {Boolean(accounts.abbreviated_accounts_note) && (
            <p className="text-[11px] text-slate-500">{String(accounts.abbreviated_accounts_note)}</p>
          )}
        </div>

        {/* Secured Charges */}
        <div className="p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-slate-900">Secured Charges</p>
            {Number(chargesSummary.outstanding ?? 0) > 0 ? (
              <span className="text-amber-700 font-medium tabular-nums">
                ● {Number(chargesSummary.outstanding)} active
              </span>
            ) : (
              <span className="text-slate-500">✓ None active</span>
            )}
          </div>
          <div className="grid grid-cols-3 gap-2 tabular-nums pt-0.5">
            <div>
              <p className="text-xl font-semibold text-slate-900">
                {Number(chargesSummary.total ?? 0)}
              </p>
              <p className="text-[11px] text-slate-500">Total</p>
            </div>
            <div>
              <p className="text-xl font-semibold text-slate-600">
                {Number(chargesSummary.satisfied ?? 0)}
              </p>
              <p className="text-[11px] text-slate-500">Satisfied</p>
            </div>
            <div>
              <p
                className={`text-xl font-semibold ${
                  Number(chargesSummary.outstanding ?? 0) > 0 ? "text-amber-700" : "text-slate-900"
                }`}
              >
                {Number(chargesSummary.outstanding ?? 0)}
              </p>
              <p className="text-[11px] text-slate-500">Outstanding</p>
            </div>
          </div>
          <p className="text-[11px] text-slate-500 tabular-nums pt-1 border-t border-slate-100">
            Fixed: {Number(chargesSummary.fixed_charges ?? 0)} · Floating:{" "}
            {Number(chargesSummary.floating_charges ?? 0)} · Neg. pledges:{" "}
            {Number(chargesSummary.negative_pledges ?? 0)}
          </p>
        </div>

        {/* Insolvency */}
        <div className="p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-slate-900">Insolvency History</p>
            {Number(insolvencySummary.distress_cases_count ?? 0) > 0 ? (
              <span className="text-red-700 font-medium">▲ Distressed</span>
            ) : (
              <span className="text-slate-500">✓ Clear</span>
            )}
          </div>
          <div className="grid grid-cols-2 gap-y-1 text-slate-600 tabular-nums">
            <span>History on record</span>
            <strong
              className={`text-right ${
                insolvencySummary.has_insolvency_history ? "text-amber-700" : "text-slate-900"
              }`}
            >
              {insolvencySummary.has_insolvency_history ? "Yes" : "No"}
            </strong>
            <span>Total cases (MVL)</span>
            <strong className="text-right text-slate-900">
              {Number(insolvencySummary.cases_count ?? 0)} ({Number(insolvencySummary.mvl_cases_count ?? 0)})
            </strong>
            <span>Distressed cases</span>
            <strong
              className={`text-right ${
                Number(insolvencySummary.distress_cases_count ?? 0) > 0
                  ? "text-red-700"
                  : "text-slate-900"
              }`}
            >
              {Number(insolvencySummary.distress_cases_count ?? 0)}
            </strong>
          </div>
        </div>
      </section>

      {/* Row 2: 12-Col Filing Activity Chart + Key Milestones */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left 7 Cols: Filing Cadence & Breakdown */}
        <section className="lg:col-span-7 rounded-xl border border-slate-200 bg-white p-4 space-y-3">
          <div className="flex items-center justify-between text-xs">
            <h3 className="font-semibold text-slate-900">Filing Activity by Year</h3>
            <span className="text-slate-500 tabular-nums">
              {filings.length} recent filings analyzed
            </span>
          </div>

          {yearlyCounts.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">No filing history recorded.</p>
          ) : (
            <div className="flex items-end gap-2 h-24 pt-2">
              {yearlyCounts.map(([yr, count]) => {
                const heightPct = Math.max(10, Math.round((count / maxYearCount) * 100));
                return (
                  <div key={yr} className="flex-1 flex flex-col items-center gap-1 group">
                    <span className="text-[10px] font-mono text-slate-500 tabular-nums">
                      {count}
                    </span>
                    <div className="w-full flex items-end justify-center h-14">
                      <div
                        className="w-full max-w-10 rounded-t bg-slate-800/85 group-hover:bg-slate-900 transition-colors"
                        style={{ height: `${heightPct}%` }}
                        title={`${yr}: ${count} filings`}
                      />
                    </div>
                    <span className="text-[11px] font-mono text-slate-600 tabular-nums">{yr}</span>
                  </div>
                );
              })}
            </div>
          )}

          {/* Category breakdown pills */}
          <div className="flex flex-wrap gap-x-4 gap-y-1 pt-2 border-t border-slate-100 text-[11px] text-slate-600 tabular-nums">
            <span>Accounts: <strong className="text-slate-900">{categoryCounts.accounts || 0}</strong></span>
            <span>Officers: <strong className="text-slate-900">{categoryCounts.officer_change || 0}</strong></span>
            <span>Ownership: <strong className="text-slate-900">{categoryCounts.ownership_change || 0}</strong></span>
            <span>Confirmations: <strong className="text-slate-900">{categoryCounts.confirmation_statement || 0}</strong></span>
            <span>Other/Capital: <strong className="text-slate-900">{categoryCounts.other || 0}</strong></span>
          </div>
        </section>

        {/* Right 5 Cols: Latest Key Filings & Risk Indicators */}
        <section className="lg:col-span-5 rounded-xl border border-slate-200 bg-white divide-y divide-slate-100 text-xs">
          <div className="px-4 py-3 flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">Key Statutory Milestones</h3>
            <span className="text-[11px] text-slate-500">Most recent</span>
          </div>

          <div className="px-4 py-2.5 flex items-center justify-between gap-2">
            <span className="text-slate-600">Last Annual Accounts</span>
            <span className="font-mono text-slate-900 tabular-nums">
              {latestAccounts ? `${String(latestAccounts.date)} (${String(latestAccounts.filing_type)})` : "None in feed"}
            </span>
          </div>

          <div className="px-4 py-2.5 flex items-center justify-between gap-2">
            <span className="text-slate-600">Last Confirmation Stmt</span>
            <span className="font-mono text-slate-900 tabular-nums">
              {latestConfirmation ? String(latestConfirmation.date) : "None in feed"}
            </span>
          </div>

          <div className="px-4 py-2.5 flex items-center justify-between gap-2">
            <span className="text-slate-600">Last Officer Change</span>
            <span className="font-mono text-slate-900 tabular-nums">
              {latestOfficerChange
                ? `${String(latestOfficerChange.date)} (${String(latestOfficerChange.filing_type)})`
                : "None in feed"}
            </span>
          </div>

          {finIndicators.slice(0, 2).map((ind, idx) => (
            <div key={idx} className="px-4 py-2.5 flex items-center justify-between gap-2">
              <span className="text-slate-700 truncate">{String(ind.title || ind.code)}</span>
              <span
                className={`shrink-0 font-medium ${
                  ind.severity === "high"
                    ? "text-red-700"
                    : ind.severity === "medium"
                    ? "text-amber-700"
                    : "text-slate-500"
                }`}
              >
                {ind.severity === "high" ? "▲ High" : ind.severity === "medium" ? "● Med" : "Low"}
              </span>
            </div>
          ))}
        </section>
      </div>

      {/* Parsed Financial Statements (if iXBRL data was extracted) */}
      {parsedStatements.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Parsed Financial Statements ({parsedStatements.length})
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Period End</th>
                  <th className="px-4 py-2 font-medium text-right">Turnover</th>
                  <th className="px-4 py-2 font-medium text-right">Op. Profit</th>
                  <th className="px-4 py-2 font-medium text-right">Net Profit</th>
                  <th className="px-4 py-2 font-medium text-right">Net Assets</th>
                  <th className="px-4 py-2 font-medium text-right">Cash</th>
                  <th className="px-4 py-2 font-medium text-right">Curr. Ratio</th>
                  <th className="px-4 py-2 font-medium">Auditor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {parsedStatements.map((st, idx) => {
                  const netAssets = st.net_assets != null ? Number(st.net_assets) : null;
                  const netProfit = st.net_profit != null ? Number(st.net_profit) : null;
                  return (
                    <tr key={idx} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-mono font-medium text-slate-900">
                        {String(st.period_end || "—")}
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-700">
                        {formatCompactMoney(st.turnover)}
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-700">
                        {formatCompactMoney(st.operating_profit)}
                      </td>
                      <td
                        className={`px-4 py-2.5 text-right ${
                          netProfit !== null && netProfit < 0 ? "text-red-700 font-medium" : "text-slate-700"
                        }`}
                      >
                        {formatCompactMoney(st.net_profit)}
                      </td>
                      <td
                        className={`px-4 py-2.5 text-right font-medium ${
                          netAssets !== null && netAssets < 0 ? "text-red-700" : "text-slate-900"
                        }`}
                      >
                        {formatCompactMoney(st.net_assets)}
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-700">
                        {formatCompactMoney(st.cash)}
                      </td>
                      <td className="px-4 py-2.5 text-right text-slate-700">
                        {st.current_ratio != null ? Number(st.current_ratio).toFixed(2) : "—"}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600 truncate max-w-44">
                        {String(st.auditor || "—")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Registered Charges Register */}
      {charges.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
              Charges Register ({filteredCharges.length})
            </h2>
            <div className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-medium">
              {(
                [
                  ["all", "All"],
                  ["outstanding", "Outstanding"],
                  ["satisfied", "Satisfied"],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setChargeFilter(val)}
                  className={`rounded px-2.5 py-1 transition-colors ${
                    chargeFilter === val
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">#</th>
                  <th className="px-4 py-2 font-medium">Created</th>
                  <th className="px-4 py-2 font-medium">Lender / Entitled</th>
                  <th className="px-4 py-2 font-medium">Particulars &amp; Type</th>
                  <th className="px-4 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCharges.map((ch, idx) => {
                  const st = String(ch.status || "").toLowerCase();
                  const isOut = st === "outstanding" || st === "part-satisfied";
                  const entitled = ((ch.persons_entitled as Array<Record<string, unknown>>) || [])
                    .map((p) => String(p.name || ""))
                    .filter(Boolean)
                    .join(", ");
                  const cls = (ch.classification as Record<string, unknown>)?.description;
                  const particulars = (ch.particulars as Record<string, unknown>)?.description;
                  const isExp = expandedCharge === idx;
                  return (
                    <tr
                      key={idx}
                      onClick={() => setExpandedCharge(isExp ? null : idx)}
                      className="hover:bg-slate-50 cursor-pointer"
                    >
                      <td className="px-4 py-2.5 font-mono text-slate-400 tabular-nums whitespace-nowrap">
                        {ch.charge_number != null ? String(ch.charge_number) : idx + 1}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-600 tabular-nums whitespace-nowrap">
                        {String(ch.created_on || "—")}
                        {Boolean(ch.satisfied_on) && (
                          <span className="block text-[10px] text-slate-400">
                            Paid {String(ch.satisfied_on)}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-900">
                        {entitled || "Not specified"}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600 max-w-md">
                        <span className="font-medium text-slate-700">
                          {cls ? String(cls) : "Charge"}
                        </span>
                        {Boolean(particulars) && (
                          <p
                            className={`text-[11px] text-slate-500 mt-0.5 ${
                              isExp ? "" : "line-clamp-1"
                            }`}
                          >
                            {String(particulars)}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        <span className={isOut ? "text-amber-700 font-medium" : "text-slate-500"}>
                          {isOut ? "● " : "✓ "}
                          {formatLabel(ch.status)}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Signal-First Filing History with PDF Links */}
      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="border-b border-slate-200 px-4 py-3 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
                Filing History ({visibleFilings.length})
              </h2>
              <div className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-medium">
                <button
                  type="button"
                  onClick={() => {
                    setSignalOnly(true);
                    setFilingCategory("all");
                  }}
                  className={`rounded px-2.5 py-1 transition-colors tabular-nums ${
                    signalOnly && filingCategory === "all"
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Key Signals ({signalCount})
                </button>
                <button
                  type="button"
                  onClick={() => setSignalOnly(false)}
                  className={`rounded px-2.5 py-1 transition-colors tabular-nums ${
                    !signalOnly || filingCategory !== "all"
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  All ({filings.length})
                </button>
              </div>
              <a
                href={`https://find-and-update.company-information.service.gov.uk/company/${companyNumber}/filing-history`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-900"
              >
                Companies House <ExternalLink className="h-3 w-3" />
              </a>
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={filingFilter}
                onChange={(e) => setFilingFilter(e.target.value)}
                placeholder="Search code or form..."
                className="w-44 rounded-md border border-slate-200 bg-slate-50/60 pl-7 pr-2.5 py-1 text-xs focus:border-slate-900 focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-1 text-[11px] font-medium">
            {FILING_CATEGORIES.map(([cat, label]) => {
              const count = cat === "all" ? filings.length : categoryCounts[cat] || 0;
              if (cat !== "all" && count === 0) return null;
              const active = filingCategory === cat && (!signalOnly || cat !== "all");
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => {
                    setFilingCategory(cat);
                    if (cat !== "all") setSignalOnly(false);
                  }}
                  className={`rounded-md px-2.5 py-1 transition-colors tabular-nums ${
                    active
                      ? "bg-slate-900 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {label} ({count})
                </button>
              );
            })}
          </div>
        </div>

        {displayedFilings.length === 0 ? (
          <p className="py-10 text-center text-xs text-slate-500">
            No filings match your filter.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Date</th>
                  <th className="px-4 py-2 font-medium">Form</th>
                  <th className="px-4 py-2 font-medium">Meaning / Description</th>
                  <th className="px-4 py-2 font-medium text-right">Document</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {displayedFilings.map((f, i) => {
                  const code = String(f.filing_type || "").toUpperCase();
                  const friendly = FORM_NAMES[code];
                  const txId = String(f.transaction_id || "");
                  const pdfUrl = txId
                    ? `https://find-and-update.company-information.service.gov.uk/company/${companyNumber}/filing-history/${txId}/document?format=pdf&download=0`
                    : null;
                  return (
                    <tr key={i} className="hover:bg-slate-50">
                      <td className="px-4 py-2 font-mono text-slate-500 tabular-nums whitespace-nowrap">
                        {String(f.date || "—")}
                      </td>
                      <td className="px-4 py-2 whitespace-nowrap">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700">
                          {code || "—"}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-slate-800">
                        <span className="font-medium text-slate-900">
                          {friendly || formatLabel(f.event_category || "other")}
                        </span>
                        <span className="text-slate-500 ml-2">
                          {formatSentence(f.description)}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-right whitespace-nowrap">
                        {pdfUrl ? (
                          <a
                            href={pdfUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-700 hover:underline"
                          >
                            <FileText className="h-3 w-3" /> PDF
                          </a>
                        ) : (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {visibleFilings.length > 40 && (
          <div className="border-t border-slate-200 px-4 py-2.5 text-center">
            <button
              type="button"
              onClick={() => setShowAllFilings(!showAllFilings)}
              className="text-xs font-medium text-slate-700 hover:text-slate-900 hover:underline"
            >
              {showAllFilings
                ? "Show first 40 filings"
                : `Show all ${visibleFilings.length} filings`}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
