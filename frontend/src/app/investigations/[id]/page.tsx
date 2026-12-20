"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Download,
  Loader2,
  Lock,
  Search,
  Unlock,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  EvidenceDrawer,
  formatLabel,
} from "@/components/EvidenceDrawer";
import { FinancialsAndFilingsTab } from "@/components/FinancialsAndFilingsTab";
import { GuidedReviewTab } from "@/components/GuidedReviewTab";
import { OwnershipGraph } from "@/components/OwnershipGraph";
import {
  attachAdverseEvidence,
  confirmGate,
  downloadExport,
  fetchInvestigationDetail,
  submitFindingReview,
} from "@/lib/api";

type TabId =
  | "overview"
  | "ownership"
  | "officers"
  | "financials"
  | "screening"
  | "evidence";

export default function InvestigationDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [reviewerToken, setReviewerToken] = useState("");
  const [reviewerId, setReviewerId] = useState("human-reviewer");
  const [notesByFinding, setNotesByFinding] = useState<Record<string, string>>({});
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string | null>(null);
  const [activeOfficersOnly, setActiveOfficersOnly] = useState(false);
  const [officerSearch, setOfficerSearch] = useState("");
  const [downloadingFmt, setDownloadingFmt] = useState<string | null>(null);

  const [advPublisher, setAdvPublisher] = useState("");
  const [advUrl, setAdvUrl] = useState("");
  const [advPassage, setAdvPassage] = useState("");

  useEffect(() => {
    const savedTok = sessionStorage.getItem("opencorp_reviewer_token");
    const savedId = sessionStorage.getItem("opencorp_reviewer_id");
    if (savedTok) setReviewerToken(savedTok);
    if (savedId) setReviewerId(savedId);
  }, []);

  const updateToken = (val: string) => {
    setReviewerToken(val);
    sessionStorage.setItem("opencorp_reviewer_token", val);
  };
  const updateReviewerId = (val: string) => {
    setReviewerId(val);
    sessionStorage.setItem("opencorp_reviewer_id", val);
  };

  const { data, isLoading } = useQuery({
    queryKey: ["investigation", id],
    queryFn: () => fetchInvestigationDetail(id),
  });

  const reviewMutation = useMutation({
    mutationFn: ({ findingId, decision }: { findingId: string; decision: string }) =>
      submitFindingReview(
        id,
        findingId,
        decision,
        notesByFinding[findingId] || "",
        reviewerToken,
        reviewerId
      ),
    onSuccess: async () => {
      setReviewError(null);
      await queryClient.invalidateQueries({ queryKey: ["investigation", id] });
    },
    onError: (err: Error) => setReviewError(err.message),
  });

  const gateMutation = useMutation({
    mutationFn: ({ gateId, keyword }: { gateId: string; keyword: string }) =>
      confirmGate(id, gateId, keyword, reviewerToken, reviewerId),
    onSuccess: async () => {
      setReviewError(null);
      await queryClient.invalidateQueries({ queryKey: ["investigation", id] });
    },
    onError: (err: Error) => setReviewError(err.message),
  });

  const adverseMutation = useMutation({
    mutationFn: () =>
      attachAdverseEvidence(id, {
        publisher: advPublisher,
        url: advUrl,
        entity_discussed: String(data?.company_name || ""),
        relevant_passage: advPassage,
        relationship_to_investigated_entity: "subject",
        classification: "adverse_media",
        determination_nature: "allegation",
      }),
    onSuccess: async () => {
      setAdvPublisher("");
      setAdvUrl("");
      setAdvPassage("");
      await queryClient.invalidateQueries({ queryKey: ["investigation", id] });
    },
    onError: (err: Error) => setReviewError(err.message),
  });

  const handleExport = async (fmt: "html" | "pdf" | "json" | "csv" | "bods", draft: boolean) => {
    setDownloadingFmt(fmt);
    setReviewError(null);
    try {
      await downloadExport(id, fmt, draft);
    } catch (err) {
      setReviewError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setDownloadingFmt(null);
    }
  };

  if (isLoading) {
    return (
      <main className="mx-auto max-w-7xl px-4 sm:px-6 py-16 flex items-center justify-center gap-2 text-xs text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading investigation...
      </main>
    );
  }
  if (!data) {
    return (
      <main className="mx-auto max-w-7xl px-4 sm:px-6 py-16 text-center space-y-2">
        <p className="text-sm font-medium text-red-700">Investigation not found.</p>
        <Link href="/" className="inline-flex items-center gap-1 text-xs text-slate-600 hover:text-slate-900">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Dashboard
        </Link>
      </main>
    );
  }

  const profile = (data.profile || {}) as Record<string, unknown>;
  const ownership = (data.ownership || {}) as {
    nodes?: Array<{ id: string; label: string; kind: string; is_root?: boolean }>;
    edges?: Array<{
      source: string;
      target: string;
      share_min?: number | null;
      share_max?: number | null;
      interest_kinds?: string[];
    }>;
    warnings?: Array<{ code: string; message: string }>;
  };
  const officers = ((data.officers as Record<string, unknown>)?.items || []) as Array<Record<string, unknown>>;
  const connected = ((data.connected_entities as Record<string, unknown>)?.connected_companies || []) as Array<Record<string, unknown>>;
  const filings = ((data.filings as Record<string, unknown>)?.timeline || []) as Array<Record<string, unknown>>;
  const charges = ((data.charges as Record<string, unknown>)?.items || []) as Array<Record<string, unknown>>;
  const financials = (data.financials || {}) as Record<string, unknown>;
  const screening = (data.screening || {}) as {
    sanctions?: Array<Record<string, unknown>>;
    pep?: Array<Record<string, unknown>>;
    sanctions_records_loaded?: number;
  };
  const adverseItems = ((data.adverse as Record<string, unknown>)?.items || []) as Array<Record<string, unknown>>;
  const findings = (data.findings || []) as Array<Record<string, unknown>>;
  const evidence = (data.evidence || []) as Array<Record<string, unknown>>;
  const auditEvents = (data.audit_events || []) as Array<Record<string, unknown>>;
  const gates = (data.gates || {}) as Record<
    string,
    { gate_id: string; status: string; expected_keywords: string[] }
  >;

  const isPendingReview = String(data.status) === "pending_review" || !Boolean(data.release_ready);
  const pendingFindingsCount = findings.filter((f) => f.review_status === "pending_review").length;
  const confirmedGatesCount = Object.values(gates).filter((g) => g.status === "confirmed").length;
  const selectedEvidence = evidence.find((e) => String(e.id) === selectedEvidenceId);

  const tabs: Array<{ id: TabId; label: string }> = [
    { id: "overview", label: `Review (${pendingFindingsCount})` },
    { id: "ownership", label: "Ownership" },
    { id: "officers", label: `Officers (${officers.length}) & Links (${connected.length})` },
    { id: "financials", label: "Financials & Filings" },
    { id: "screening", label: "Watchlists & News" },
    { id: "evidence", label: `Evidence (${evidence.length}) & Log` },
  ];

  return (
    <main className="mx-auto max-w-7xl px-4 sm:px-6 py-5 space-y-4">
      {/* Header & Reviewer Bar */}
      <section className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-200">
        <div className="p-4 flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href="/"
                className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-900"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Dashboard
              </Link>
              <span className="text-slate-300">/</span>
              <span className="font-mono text-xs text-slate-500">{String(data.company_number)}</span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-lg sm:text-xl font-semibold tracking-tight text-slate-900">
                {String(data.company_name)}
              </h1>
              {Boolean(profile.company_status_detail) && (
                <span className="text-xs font-medium text-red-700">
                  ▲ {String(profile.company_status_detail)}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500 tabular-nums">
              <span>{formatLabel(data.status)}</span>
              <span>·</span>
              <span>Inc. {String(profile.date_of_creation || "unknown")}</span>
              <span>·</span>
              <span className={pendingFindingsCount > 0 ? "text-amber-700 font-medium" : "text-slate-600"}>
                {pendingFindingsCount === 0
                  ? "✓ All findings reviewed"
                  : `● ${pendingFindingsCount} pending`}
              </span>
              <span>·</span>
              <span>{confirmedGatesCount}/5 gates</span>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {(["pdf", "html", "json", "csv", "bods"] as const).map((fmt) => {
              const isPrimary = fmt === "pdf";
              const isDownloading = downloadingFmt === fmt;
              return (
                <button
                  key={fmt}
                  type="button"
                  disabled={downloadingFmt !== null}
                  onClick={() => handleExport(fmt, isPendingReview)}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors disabled:opacity-40 ${
                    isPrimary
                      ? "bg-slate-900 text-white hover:bg-slate-800"
                      : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {isDownloading ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Download className="h-3 w-3" />
                  )}
                  {isPendingReview ? `Draft ${fmt.toUpperCase()}` : fmt.toUpperCase()}
                </button>
              );
            })}
          </div>
        </div>

        {/* Quiet Reviewer Session Bar */}
        <div className="px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 bg-slate-50/60 text-xs">
          <div className="flex items-center gap-2">
            {reviewerToken ? (
              <Unlock className="h-3.5 w-3.5 text-slate-600" />
            ) : (
              <Lock className="h-3.5 w-3.5 text-amber-600" />
            )}
            <span className="font-medium text-slate-800">
              {reviewerToken ? "Reviewer Mode" : "View-Only Mode"}
            </span>
            <span className="text-slate-400 hidden sm:inline">
              · dev token: <code className="font-mono text-slate-600">dev-reviewer-token</code>
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={reviewerId}
              onChange={(e) => updateReviewerId(e.target.value)}
              placeholder="Reviewer ID"
              className="w-36 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs focus:border-slate-900 focus:outline-none"
            />
            <input
              type="password"
              value={reviewerToken}
              onChange={(e) => updateToken(e.target.value)}
              placeholder="Reviewer Token"
              className="w-44 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs focus:border-slate-900 focus:outline-none"
            />
          </div>
        </div>
      </section>

      {/* Responsive Wrapping Tab Bar (No Horizontal Scroll on 375px) */}
      <nav className="flex flex-wrap gap-1 border-b border-slate-200 pb-2 text-xs font-medium">
        {tabs.map(({ id: tid, label }) => (
          <button
            key={tid}
            onClick={() => setActiveTab(tid)}
            className={`rounded-md px-3 py-1.5 transition-colors ${
              activeTab === tid
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-white hover:text-slate-900"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {reviewError && (
        <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
          <span>{reviewError}</span>
        </div>
      )}

      {/* Tab 1: Guided Review */}
      {activeTab === "overview" && (
        <GuidedReviewTab
          data={data}
          profile={profile}
          ownership={ownership}
          officersCount={officers.length}
          connected={connected}
          filings={filings}
          charges={charges}
          screening={screening}
          findings={findings}
          evidence={evidence}
          gates={gates}
          pendingFindingsCount={pendingFindingsCount}
          confirmedGatesCount={confirmedGatesCount}
          reviewerToken={reviewerToken}
          notesByFinding={notesByFinding}
          setNotesByFinding={setNotesByFinding}
          onSelectEvidence={(eid) => setSelectedEvidenceId(eid)}
          onReviewFinding={(findingId, decision) =>
            reviewMutation.mutate({ findingId, decision })
          }
          onConfirmGate={(gateId, keyword) => gateMutation.mutate({ gateId, keyword })}
          isReviewPending={reviewMutation.isPending}
          isGatePending={gateMutation.isPending}
        />
      )}

      {/* Tab 2: Ownership */}
      {activeTab === "ownership" && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              Ownership &amp; Control Graph (BODS v0.4)
            </h2>
            <span className="text-xs text-slate-500 tabular-nums">
              {(ownership.nodes || []).length} nodes · {(ownership.edges || []).length} links
            </span>
          </div>
          <OwnershipGraph rawNodes={ownership.nodes || []} rawEdges={ownership.edges || []} />
          {(ownership.warnings || []).length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900 space-y-1">
              {(ownership.warnings || []).map((w, i) => (
                <p key={i}>
                  <strong className="font-mono">{w.code}:</strong> {w.message}
                </p>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Tab 3: Officers & Connected */}
      {activeTab === "officers" && (() => {
        const q = officerSearch.trim().toLowerCase();
        const visibleOfficers = officers.filter((o) => {
          if (activeOfficersOnly && o.resigned_on) return false;
          if (!q) return true;
          return (
            String(o.name || "").toLowerCase().includes(q) ||
            String(o.officer_role || "").toLowerCase().includes(q)
          );
        });
        return (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
            <section className="lg:col-span-7 rounded-xl border border-slate-200 bg-white overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
                <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
                  Directors &amp; Officers ({visibleOfficers.length})
                </h2>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-slate-400" />
                    <input
                      type="text"
                      value={officerSearch}
                      onChange={(e) => setOfficerSearch(e.target.value)}
                      placeholder="Filter..."
                      className="w-32 rounded-md border border-slate-200 bg-slate-50/60 pl-7 pr-2 py-1 text-xs focus:border-slate-900 focus:bg-white focus:outline-none"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setActiveOfficersOnly(!activeOfficersOnly)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                      activeOfficersOnly
                        ? "border-slate-900 bg-slate-900 text-white"
                        : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    Active Only
                  </button>
                </div>
              </div>
              {visibleOfficers.length === 0 ? (
                <p className="py-10 text-center text-xs text-slate-500">No officers match filter.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                      <tr>
                        <th className="px-4 py-2 font-medium">Name</th>
                        <th className="px-4 py-2 font-medium">Role</th>
                        <th className="px-4 py-2 font-medium">Appointed</th>
                        <th className="px-4 py-2 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {visibleOfficers.map((o, i) => (
                        <tr key={i} className="hover:bg-slate-50">
                          <td className="px-4 py-2.5 font-medium text-slate-900">
                            {String(o.name || "")}
                          </td>
                          <td className="px-4 py-2.5 text-slate-600">
                            {formatLabel(o.officer_role)}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-slate-500 tabular-nums">
                            {String(o.appointed_on || "—")}
                          </td>
                          <td className="px-4 py-2.5">
                            {o.resigned_on ? (
                              <span className="text-slate-500 tabular-nums">
                                Resigned {String(o.resigned_on)}
                              </span>
                            ) : (
                              <span className="text-slate-800 font-medium">● Active</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="lg:col-span-5 rounded-xl border border-slate-200 bg-white overflow-hidden">
              <div className="border-b border-slate-200 px-4 py-3">
                <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
                  Connected Companies ({connected.length})
                </h2>
              </div>
              {connected.length === 0 ? (
                <p className="py-10 text-center text-xs text-slate-500">
                  No connected companies found.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                      <tr>
                        <th className="px-4 py-2 font-medium">Company</th>
                        <th className="px-4 py-2 font-medium">Number</th>
                        <th className="px-4 py-2 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {connected.map((c, i) => {
                        const st = String(c.company_status || "").toLowerCase();
                        return (
                          <tr key={i} className="hover:bg-slate-50">
                            <td className="px-4 py-2.5 font-medium text-slate-900">
                              {String(c.company_name || "")}
                            </td>
                            <td className="px-4 py-2.5 font-mono text-slate-500">
                              {String(c.company_number || "")}
                            </td>
                            <td className="px-4 py-2.5">
                              <span
                                className={
                                  st === "active"
                                    ? "text-slate-700"
                                    : st === "dissolved"
                                    ? "text-slate-400"
                                    : "text-amber-700"
                                }
                              >
                                {formatLabel(c.company_status)}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        );
      })()}

      {/* Tab 4: Financials & Filings */}
      {activeTab === "financials" && (
        <FinancialsAndFilingsTab
          companyNumber={String(data.company_number)}
          financials={financials}
          charges={charges}
          filings={filings}
        />
      )}

      {/* Tab 5: Screening & Adverse */}
      {activeTab === "screening" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          <section className="lg:col-span-7 rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-900">Warning List Checks</h2>
              <span className="text-xs text-slate-500 tabular-nums">
                {(screening.sanctions_records_loaded ?? 0).toLocaleString()} records loaded
              </span>
            </div>
            {(screening.sanctions_records_loaded ?? 0) === 0 && (
              <div className="border-b border-amber-200 bg-amber-50/70 px-4 py-2 text-xs text-amber-900">
                ▲ 0 watchlist records loaded.{" "}
                <Link href="/" className="font-semibold underline">
                  Update on Dashboard
                </Link>
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">Subject</th>
                    <th className="px-4 py-2 font-medium">Result</th>
                    <th className="px-4 py-2 font-medium text-right">Matches</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(screening.sanctions || []).map((s, i) => {
                    const candCount = ((s.candidates as unknown[]) || []).length;
                    const noLists = (screening.sanctions_records_loaded ?? 0) === 0;
                    return (
                      <tr key={i} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-medium text-slate-900">
                          {String(s.subject_name || "")}
                        </td>
                        <td className="px-4 py-2.5">
                          {noLists ? (
                            <span className="text-amber-700 font-medium">● Not Checked</span>
                          ) : candCount > 0 ? (
                            <button
                              type="button"
                              onClick={() => setActiveTab("overview")}
                              className="text-red-700 font-medium hover:underline"
                            >
                              ▲ Review ({candCount})
                            </button>
                          ) : (
                            <span className="text-slate-600">✓ Clear</span>
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-slate-600 tabular-nums">
                          {candCount}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="lg:col-span-5 rounded-xl border border-slate-200 bg-white p-4 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
              Adverse Information ({adverseItems.length})
            </h2>
            {adverseItems.length > 0 && (
              <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {adverseItems.map((adv, idx) => (
                  <div key={idx} className="p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-900">
                        {String(adv.publisher || "Source")}
                      </span>
                      {Boolean(adv.url) && (
                        <a
                          href={String(adv.url)}
                          target="_blank"
                          rel="noreferrer"
                          className="text-blue-700 hover:underline"
                        >
                          Link ↗
                        </a>
                      )}
                    </div>
                    <p className="text-slate-600">{String(adv.relevant_passage || "")}</p>
                  </div>
                ))}
              </div>
            )}
            <div className="space-y-2 text-xs">
              <input
                value={advPublisher}
                onChange={(e) => setAdvPublisher(e.target.value)}
                placeholder="Publisher (e.g. UK FCA)"
                className="w-full rounded-md border border-slate-200 px-3 py-1.5 focus:border-slate-900 focus:outline-none"
              />
              <input
                value={advUrl}
                onChange={(e) => setAdvUrl(e.target.value)}
                placeholder="https://..."
                className="w-full rounded-md border border-slate-200 px-3 py-1.5 focus:border-slate-900 focus:outline-none"
              />
              <input
                value={advPassage}
                onChange={(e) => setAdvPassage(e.target.value)}
                placeholder="Relevant passage..."
                className="w-full rounded-md border border-slate-200 px-3 py-1.5 focus:border-slate-900 focus:outline-none"
              />
              <button
                disabled={!advPublisher || !advUrl || !advPassage || adverseMutation.isPending}
                onClick={() => adverseMutation.mutate()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-800 disabled:opacity-35"
              >
                {adverseMutation.isPending && <Loader2 className="h-3 w-3 animate-spin" />}
                Archive &amp; Attach URL
              </button>
            </div>
          </section>
        </div>
      )}

      {/* Tab 6: Evidence & Audit Log */}
      {activeTab === "evidence" && (
        <div className="space-y-4">
          <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="border-b border-slate-200 px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
                Evidence Records ({evidence.length})
              </h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">ID</th>
                    <th className="px-4 py-2 font-medium">Type</th>
                    <th className="px-4 py-2 font-medium">Summary</th>
                    <th className="px-4 py-2 font-medium">Source</th>
                    <th className="px-4 py-2 font-medium text-right">Refs</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {evidence.map((ev) => {
                    const eid = String(ev.id);
                    const refCount = findings.filter((f) =>
                      ((f.evidence_ids as string[]) || []).includes(eid)
                    ).length;
                    return (
                      <tr key={eid} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5">
                          <button
                            type="button"
                            onClick={() => setSelectedEvidenceId(eid)}
                            className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-medium text-slate-800 hover:bg-slate-200"
                          >
                            {eid}
                          </button>
                        </td>
                        <td className="px-4 py-2.5 font-medium text-slate-800">
                          {formatLabel(ev.claim_type)}
                        </td>
                        <td className="px-4 py-2.5 text-slate-600">{String(ev.claim_value)}</td>
                        <td className="px-4 py-2.5 text-slate-500">
                          {String(ev.source_organisation)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-slate-500 tabular-nums">
                          {refCount}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="border-b border-slate-200 px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-900 tabular-nums">
                Activity Log ({auditEvents.length})
              </h2>
            </div>
            <div className="divide-y divide-slate-100 text-xs">
              {auditEvents.map((a) => (
                <div
                  key={String(a.id)}
                  className="px-4 py-2.5 flex flex-wrap items-center justify-between gap-2"
                >
                  <div>
                    <strong className="text-slate-900">{formatLabel(a.event_type)}</strong>{" "}
                    <span className="text-slate-500">
                      by {String(a.actor_id)} ({formatLabel(a.actor_role)}) ·{" "}
                      {formatLabel(a.previous_status || "start")} →{" "}
                      {formatLabel(a.new_status || "done")}
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-slate-400">
                    {String(a.event_hash).slice(0, 12)}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      <EvidenceDrawer
        evidence={selectedEvidence}
        onClose={() => setSelectedEvidenceId(null)}
      />
    </main>
  );
}
