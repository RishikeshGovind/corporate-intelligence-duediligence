"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  ChevronRight,
  Loader2,
  RefreshCw,
  Search,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  CompanyCandidate,
  fetchInvestigations,
  fetchScreeningStatus,
  launchInvestigation,
  refreshSanctionsList,
  searchCompanies,
} from "@/lib/api";

const OFFICIAL_WATCHLISTS = [
  { id: "uk_sanctions_list", sourceList: "UK Sanctions List", label: "UK Sanctions (FCDO)" },
  { id: "un_consolidated_list", sourceList: "UN Consolidated List", label: "UN Consolidated" },
  { id: "ofac_sdn", sourceList: "OFAC SDN", label: "US OFAC SDN" },
  { id: "eu_financial_sanctions", sourceList: "EU Financial Sanctions", label: "EU Financial" },
];

export default function DashboardPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [candidates, setCandidates] = useState<CompanyCandidate[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [historyFilter, setHistoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [watchlistMsg, setWatchlistMsg] = useState<{ text: string; isError?: boolean } | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["investigations"],
    queryFn: fetchInvestigations,
  });

  const { data: screeningStatus } = useQuery({
    queryKey: ["screening-status"],
    queryFn: fetchScreeningStatus,
  });

  const searchMutation = useMutation({
    mutationFn: (q: string) => searchCompanies(q),
    onSuccess: async (res) => {
      setErrorMsg(null);
      if (!res.requires_user_selection && res.selected_candidate) {
        const created = await launchInvestigation(res.selected_candidate.company_number);
        await queryClient.invalidateQueries({ queryKey: ["investigations"] });
        router.push(`/investigations/${created.id}`);
      } else {
        setCandidates(res.candidates);
      }
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const startMutation = useMutation({
    mutationFn: (companyNumber: string) => launchInvestigation(companyNumber),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["investigations"] });
      router.push(`/investigations/${created.id}`);
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const refreshListMutation = useMutation({
    mutationFn: (sourceId: string) => refreshSanctionsList(sourceId),
    onSuccess: async () => {
      setWatchlistMsg({ text: "Updated." });
      await queryClient.invalidateQueries({ queryKey: ["screening-status"] });
    },
    onError: (err: Error) => setWatchlistMsg({ text: err.message, isError: true }),
  });

  const refreshAllMutation = useMutation({
    mutationFn: async () => {
      const results = await Promise.allSettled(
        OFFICIAL_WATCHLISTS.map((wl) => refreshSanctionsList(wl.id))
      );
      const failed = results.filter((r) => r.status === "rejected").length;
      if (failed === results.length) {
        throw new Error("Failed to download watchlists.");
      }
      return { loaded: results.length - failed, failed };
    },
    onSuccess: async ({ loaded, failed }) => {
      setWatchlistMsg({
        text: failed > 0 ? `Updated ${loaded}; ${failed} failed.` : "All 4 lists updated.",
        isError: failed > 0,
      });
      await queryClient.invalidateQueries({ queryKey: ["screening-status"] });
    },
    onError: (err: Error) => setWatchlistMsg({ text: err.message, isError: true }),
  });

  const metrics = data?.metrics;
  const allItems = data?.items || [];
  const filteredItems = allItems.filter((item) => {
    const matchesStatus = statusFilter === "all" || item.status === statusFilter;
    const q = historyFilter.trim().toLowerCase();
    const matchesText =
      !q ||
      item.company_name.toLowerCase().includes(q) ||
      item.company_number.toLowerCase().includes(q);
    return matchesStatus && matchesText;
  });

  const kpis = [
    {
      label: "Checked",
      tooltip: "Total UK company lookups run",
      val: metrics?.total_investigations ?? 0,
      filterTarget: "all",
      severity: "neutral" as const,
    },
    {
      label: "Pending Review",
      tooltip: "Investigations waiting for human sign-off",
      val: metrics?.pending_human_review ?? 0,
      filterTarget: "pending_review",
      severity: (metrics?.pending_human_review ?? 0) > 0 ? ("warn" as const) : ("neutral" as const),
    },
    {
      label: "Sanctions Hits",
      tooltip: "Potential watchlist matches requiring verification",
      val: metrics?.potential_sanctions_matches ?? 0,
      filterTarget: "all",
      severity:
        (metrics?.potential_sanctions_matches ?? 0) > 0 ? ("alert" as const) : ("neutral" as const),
    },
    {
      label: "Owner Gaps",
      tooltip: "Unresolved beneficial ownership chains",
      val: metrics?.unresolved_ownership_chains ?? 0,
      filterTarget: "all",
      severity:
        (metrics?.unresolved_ownership_chains ?? 0) > 0 ? ("warn" as const) : ("neutral" as const),
    },
    {
      label: "High Priority",
      tooltip: "High-priority findings flagged for review",
      val: metrics?.high_priority_findings ?? 0,
      filterTarget: "all",
      severity:
        (metrics?.high_priority_findings ?? 0) > 0 ? ("alert" as const) : ("neutral" as const),
    },
    {
      label: "Completed",
      tooltip: "Signed-off reports ready for export",
      val: metrics?.recently_completed_reports ?? 0,
      filterTarget: "reviewed",
      severity: "neutral" as const,
    },
  ];

  const isBusyWatchlist = refreshAllMutation.isPending || refreshListMutation.isPending;
  const totalWatchlistRecords = screeningStatus?.total_records ?? 0;

  return (
    <main className="mx-auto max-w-7xl px-4 sm:px-6 py-5 space-y-4">
      {/* Compact Search Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center gap-3">
          <div className="sm:w-56 shrink-0">
            <h1 className="text-sm font-semibold text-slate-900">New Company Check</h1>
            <p className="text-xs text-slate-500">UK Companies House lookup</p>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (query.trim()) searchMutation.mutate(query.trim());
            }}
            className="flex flex-1 gap-2"
          >
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Company name or 8-digit number (e.g. Tesco, 00445790)"
                className="w-full rounded-lg border border-slate-200 bg-slate-50/60 pl-8.5 pr-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:bg-white focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={!query.trim() || searchMutation.isPending || startMutation.isPending}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-40 transition-colors"
            >
              {searchMutation.isPending ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Searching
                </>
              ) : (
                <>
                  Check
                  <ArrowRight className="h-3.5 w-3.5" />
                </>
              )}
            </button>
          </form>
        </div>

        {errorMsg && (
          <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Candidate Disambiguation */}
        {candidates.length > 0 && (
          <div className="border-t border-slate-100 pt-3 space-y-2">
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
              Select exact company ({candidates.length})
            </p>
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {candidates.map((c) => {
                const isActive = c.company_status?.toLowerCase() === "active";
                const isStarting =
                  startMutation.isPending && startMutation.variables === c.company_number;
                return (
                  <div
                    key={c.company_number}
                    className="flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5 hover:bg-slate-50"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-sm text-slate-900">{c.company_name}</span>
                        <span className="font-mono text-xs text-slate-500">{c.company_number}</span>
                        <span
                          className={`text-[11px] font-medium ${
                            isActive ? "text-slate-600" : "text-amber-700"
                          }`}
                        >
                          ● {c.company_status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 truncate">
                        {c.company_type}
                        {c.date_of_creation ? ` · ${c.date_of_creation}` : ""}
                        {c.address_snippet ? ` · ${c.address_snippet}` : ""}
                      </p>
                    </div>
                    <button
                      disabled={startMutation.isPending}
                      onClick={() => startMutation.mutate(c.company_number)}
                      className="inline-flex items-center gap-1 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                    >
                      {isStarting ? (
                        <>
                          <Loader2 className="h-3 w-3 animate-spin" /> Starting
                        </>
                      ) : (
                        "Run Check"
                      )}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {/* Quiet KPI Strip (Above the Fold) */}
      <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 divide-y sm:divide-y-0 sm:divide-x divide-slate-200 rounded-xl border border-slate-200 bg-white overflow-hidden">
        {kpis.map((k) => {
          const isSelected =
            statusFilter === k.filterTarget &&
            (k.filterTarget !== "all" || k.label === "Checked");
          return (
            <button
              key={k.label}
              title={k.tooltip}
              onClick={() => setStatusFilter(k.filterTarget)}
              className={`px-4 py-3.5 text-left transition-colors hover:bg-slate-50 ${
                isSelected ? "bg-slate-50/90 shadow-[inset_0_-2px_0_0_#0f172a]" : ""
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-xs font-medium text-slate-500">{k.label}</span>
                {k.severity === "alert" && (
                  <span className="text-[10px] font-semibold text-red-600" aria-label="Attention">
                    ▲
                  </span>
                )}
                {k.severity === "warn" && (
                  <span className="text-[10px] font-semibold text-amber-600" aria-label="Pending">
                    ●
                  </span>
                )}
              </div>
              <p
                className={`mt-1 text-2xl font-semibold tracking-tight tabular-nums ${
                  k.severity === "alert"
                    ? "text-red-700"
                    : k.severity === "warn"
                    ? "text-amber-700"
                    : "text-slate-900"
                }`}
              >
                {k.val.toLocaleString()}
              </p>
            </button>
          );
        })}
      </section>

      {/* 12-Column Balanced Workspace: 8 cols Investigations + 4 cols Watchlists */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left 8 Columns: Past Company Checks */}
        <section className="lg:col-span-8 rounded-xl border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-900">Investigations</h2>
              <span className="text-xs text-slate-400 tabular-nums">({filteredItems.length})</span>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={historyFilter}
                  onChange={(e) => setHistoryFilter(e.target.value)}
                  placeholder="Filter..."
                  className="w-36 sm:w-44 rounded-md border border-slate-200 bg-slate-50/60 pl-7 pr-2.5 py-1 text-xs focus:border-slate-900 focus:bg-white focus:outline-none"
                />
              </div>
              <div className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5">
                {(
                  [
                    ["all", "All"],
                    ["pending_review", "Pending"],
                    ["reviewed", "Done"],
                    ["escalated", "Escalated"],
                  ] as const
                ).map(([st, label]) => (
                  <button
                    key={st}
                    onClick={() => setStatusFilter(st)}
                    className={`rounded px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      statusFilter === st
                        ? "bg-white text-slate-900 shadow-2xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {isLoading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading investigations...
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="py-12 px-4 text-center space-y-1">
              <p className="text-sm font-medium text-slate-700">No investigations found</p>
              <p className="text-xs text-slate-500">
                {allItems.length === 0
                  ? "Search for a UK company above to start."
                  : "Adjust your filter or select All."}
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {filteredItems.map((item) => {
                const isDone = item.status === "reviewed";
                const isEscalated = item.status === "escalated";
                return (
                  <Link
                    key={item.id}
                    href={`/investigations/${item.id}`}
                    className="group flex items-center justify-between gap-3 px-4 py-3 hover:bg-slate-50 transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-sm text-slate-900 group-hover:text-blue-700 truncate">
                          {item.company_name}
                        </span>
                        <span className="font-mono text-xs text-slate-500 shrink-0">
                          {item.company_number}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 mt-0.5 tabular-nums">
                        {new Date(item.created_at).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <span
                        className={`inline-flex items-center gap-1 text-xs font-medium ${
                          isEscalated
                            ? "text-red-700"
                            : isDone
                            ? "text-slate-600"
                            : "text-amber-700"
                        }`}
                      >
                        {isEscalated ? "▲ Escalated" : isDone ? "✓ Done" : "● Pending"}
                      </span>
                      <ChevronRight className="h-4 w-4 text-slate-300 group-hover:text-slate-600 transition-colors" />
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </section>

        {/* Right 4 Columns: Watchlist Coverage */}
        <section className="lg:col-span-4 rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Watchlist Coverage</h2>
              <p className="text-xs text-slate-500 tabular-nums">
                {totalWatchlistRecords.toLocaleString()} records loaded
              </p>
            </div>
            <button
              disabled={isBusyWatchlist}
              onClick={() => refreshAllMutation.mutate()}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              <RefreshCw
                className={`h-3 w-3 ${refreshAllMutation.isPending ? "animate-spin" : ""}`}
              />
              Update All
            </button>
          </div>

          {totalWatchlistRecords === 0 && (
            <div className="border-b border-amber-200 bg-amber-50/70 px-4 py-2 text-xs text-amber-800">
              ▲ No sanctions lists loaded yet.
            </div>
          )}

          {watchlistMsg && (
            <div
              className={`border-b px-4 py-2 text-xs ${
                watchlistMsg.isError
                  ? "border-red-200 bg-red-50 text-red-700"
                  : "border-slate-200 bg-slate-50 text-slate-700"
              }`}
            >
              {watchlistMsg.text}
            </div>
          )}

          <div className="divide-y divide-slate-100">
            {OFFICIAL_WATCHLISTS.map((wl) => {
              const loaded = (screeningStatus?.lists || []).find(
                (l) => l.source_list === wl.sourceList
              );
              const count = loaded?.record_count ?? 0;
              const isUpdating =
                refreshListMutation.isPending && refreshListMutation.variables === wl.id;
              return (
                <div
                  key={wl.id}
                  className="flex items-center justify-between gap-2 px-4 py-3 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`h-1.5 w-1.5 rounded-full shrink-0 ${
                          count > 0 ? "bg-slate-400" : "bg-amber-500"
                        }`}
                      />
                      <span className="font-medium text-slate-900 truncate">{wl.label}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5 pl-3 tabular-nums">
                      {loaded?.last_retrieved_at
                        ? `Updated ${new Date(loaded.last_retrieved_at).toLocaleDateString()}`
                        : "Not downloaded"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2.5 shrink-0">
                    <span className="font-mono text-xs font-medium text-slate-700 tabular-nums">
                      {count.toLocaleString()}
                    </span>
                    <button
                      disabled={isBusyWatchlist}
                      onClick={() => refreshListMutation.mutate(wl.id)}
                      title={`Update ${wl.label}`}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40"
                    >
                      <RefreshCw className={`h-3.5 w-3.5 ${isUpdating ? "animate-spin" : ""}`} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </main>
  );
}
