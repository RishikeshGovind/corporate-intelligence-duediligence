"use client";

import {
  Check,
  CheckCircle2,
  CircleDot,
  ExternalLink,
  Lock,
  ShieldAlert,
} from "lucide-react";
import { formatLabel, formatSentence, toPublicSourceUrl } from "./EvidenceDrawer";

interface GateInfo {
  gate_id: string;
  status: string;
  expected_keywords: string[];
}

export function GuidedReviewTab({
  data,
  profile,
  ownership,
  officersCount,
  connected,
  filings,
  charges,
  screening,
  findings,
  evidence,
  gates,
  pendingFindingsCount,
  confirmedGatesCount,
  reviewerToken,
  notesByFinding,
  setNotesByFinding,
  onSelectEvidence,
  onReviewFinding,
  onConfirmGate,
  isReviewPending,
  isGatePending,
}: {
  data: Record<string, unknown>;
  profile: Record<string, unknown>;
  ownership: {
    nodes?: unknown[];
    edges?: unknown[];
    warnings?: Array<{ code: string; message: string }>;
  };
  officersCount: number;
  connected: Array<Record<string, unknown>>;
  filings: Array<Record<string, unknown>>;
  charges: Array<Record<string, unknown>>;
  screening: {
    sanctions?: Array<Record<string, unknown>>;
    sanctions_records_loaded?: number;
  };
  findings: Array<Record<string, unknown>>;
  evidence: Array<Record<string, unknown>>;
  gates: Record<string, GateInfo>;
  pendingFindingsCount: number;
  confirmedGatesCount: number;
  reviewerToken: string;
  notesByFinding: Record<string, string>;
  setNotesByFinding: (next: Record<string, string>) => void;
  onSelectEvidence: (id: string) => void;
  onReviewFinding: (findingId: string, decision: string) => void;
  onConfirmGate: (gateId: string, keyword: string) => void;
  isReviewPending: boolean;
  isGatePending: boolean;
}) {
  const regAddr = (profile.registered_office_address || {}) as Record<string, unknown>;
  const addressText = [
    regAddr.address_line_1,
    regAddr.address_line_2,
    regAddr.locality,
    regAddr.postal_code,
    regAddr.country,
  ]
    .filter(Boolean)
    .join(", ");

  const outstandingCharges = charges.filter((c) =>
    ["outstanding", "part-satisfied"].includes(String(c.status || "").toLowerCase())
  );
  const tm01Filings = filings.filter((f) => String(f.filing_type || "").toUpperCase() === "TM01");
  const dissolvedLinks = connected.filter((c) =>
    ["dissolved", "liquidation", "converted-closed"].includes(String(c.company_status || "").toLowerCase())
  );

  const stepCategories: Record<string, string[]> = {
    G1_IDENTITY: ["corporate_profile"],
    G2_OWNERSHIP: ["ownership"],
    G3_SCREENING: ["sanctions", "disqualification"],
    G4_FINANCIALS: ["financial_filing", "corporate_anomaly"],
    G5_RELEASE: [],
  };

  const gateMeta: Record<string, { title: string; summary: string }> = {
    G1_IDENTITY: {
      title: "1. Company Identity",
      summary: `${String(data.company_name)} (${String(data.company_number)}) · ${formatLabel(profile.company_status || "unknown")} · Inc. ${String(profile.date_of_creation || "unknown")}`,
    },
    G2_OWNERSHIP: {
      title: "2. Ownership & Control",
      summary:
        (ownership.warnings || []).some((w) => w.code === "psc_exempt_regulated_market")
          ? "Exempt from PSC register (UK regulated market)."
          : `${(ownership.nodes || []).length} nodes · ${(ownership.edges || []).length} links · ${officersCount} officers`,
    },
    G3_SCREENING: {
      title: "3. Watchlists & Disqualifications",
      summary:
        (screening.sanctions_records_loaded ?? 0) === 0
          ? "0 watchlist records loaded — update lists on Dashboard."
          : `${(screening.sanctions || []).length} subjects screened against ${(screening.sanctions_records_loaded ?? 0).toLocaleString()} records`,
    },
    G4_FINANCIALS: {
      title: "4. Financials, Charges & Activity",
      summary: `${charges.length} charges (${outstandingCharges.length} outstanding) · ${filings.length} filings · ${connected.length} connected`,
    },
    G5_RELEASE: {
      title: "5. Final Sign-Off",
      summary:
        pendingFindingsCount === 0
          ? "All findings reviewed. Ready for release."
          : `${pendingFindingsCount} finding(s) pending decision above.`,
    },
  };

  const renderInlineProof = (f: Record<string, unknown>) => {
    const title = String(f.title || "").toLowerCase();
    const cat = String(f.category || "");
    if (title.includes("charge") && outstandingCharges.length > 0) {
      return (
        <div className="rounded-md bg-slate-50 border border-slate-200 px-3 py-2 text-xs text-slate-700 space-y-0.5 tabular-nums">
          {outstandingCharges.slice(0, 4).map((ch, idx) => {
            const entitled = ((ch.persons_entitled as Array<Record<string, unknown>>) || [])
              .map((p) => String(p.name || ""))
              .filter(Boolean)
              .join(", ");
            return (
              <p key={idx}>
                {String(ch.created_on || "—")} · {entitled || "Lender unspecified"} ({formatLabel(ch.status)})
              </p>
            );
          })}
        </div>
      );
    }
    if (title.includes("tm01") && tm01Filings.length > 0) {
      return (
        <div className="rounded-md bg-slate-50 border border-slate-200 px-3 py-2 text-xs text-slate-700 space-y-0.5 tabular-nums">
          {tm01Filings.slice(0, 4).map((tf, idx) => (
            <p key={idx}>
              {String(tf.date || "")} · {formatSentence(tf.description)}
            </p>
          ))}
        </div>
      );
    }
    if (title.includes("dissolved") && dissolvedLinks.length > 0) {
      return (
        <div className="rounded-md bg-slate-50 border border-slate-200 px-3 py-2 text-xs text-slate-700 space-y-0.5">
          {dissolvedLinks.slice(0, 4).map((dc, idx) => (
            <p key={idx}>
              {String(dc.company_name || "")} ({String(dc.company_number || "")}) · {formatLabel(dc.company_status)}
            </p>
          ))}
        </div>
      );
    }
    if (cat === "sanctions" && f.matching_attributes) {
      const ma = f.matching_attributes as Record<string, unknown>;
      return (
        <div className="rounded-md bg-red-50/70 border border-red-200 px-3 py-2 text-xs text-red-900 flex items-center gap-2 tabular-nums">
          <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-red-600" />
          <span>
            Score: <strong>{String(ma.score ?? "—")}</strong> · Matched:{" "}
            {((ma.matching as string[]) || []).join(", ") || "name"}
          </span>
        </div>
      );
    }
    return null;
  };

  const getEvidenceLink = (f: Record<string, unknown>): string | null => {
    const evIds = (f.evidence_ids as string[]) || [];
    const matchedEv = evidence.find((e) => evIds.includes(String(e.id)));
    if (matchedEv?.source_url) {
      return toPublicSourceUrl(String(matchedEv.source_url));
    }
    return null;
  };

  const totalGates = Object.values(gates).length || 5;
  const progressPct = Math.round((confirmedGatesCount / totalGates) * 100);
  const companyActive = String(profile.company_status).toLowerCase() === "active";

  return (
    <div className="space-y-4">
      {/* 12-Col Snapshot + Progress */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <section className="lg:col-span-8 rounded-xl border border-slate-200 bg-white px-4 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0 space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold text-slate-900">
                {String(data.company_name)}
              </span>
              <span className="font-mono text-xs text-slate-500">
                {String(data.company_number)}
              </span>
              <span
                className={`text-xs font-medium ${
                  companyActive ? "text-slate-600" : "text-amber-700"
                }`}
              >
                ● {formatLabel(profile.company_status || "unknown")}
              </span>
            </div>
            {addressText && (
              <p className="text-xs text-slate-500 truncate">{addressText}</p>
            )}
          </div>
          <a
            href={`https://find-and-update.company-information.service.gov.uk/company/${String(data.company_number)}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Companies House
            <ExternalLink className="h-3 w-3" />
          </a>
        </section>

        <section className="lg:col-span-4 rounded-xl border border-slate-200 bg-white px-4 py-3.5 flex flex-col justify-center space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-slate-600">Release Gates</span>
            <span className="font-mono font-semibold text-slate-900 tabular-nums">
              {confirmedGatesCount}/{totalGates}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-slate-900 transition-all duration-300"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </section>
      </div>

      {/* 5-Step Gates */}
      <div className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white overflow-hidden">
        {Object.values(gates).map((g, idx, arr) => {
          const prevLocked = idx > 0 && arr[idx - 1].status !== "confirmed";
          const meta = gateMeta[g.gate_id] || { title: g.gate_id, summary: "" };
          const cats = stepCategories[g.gate_id] || [];
          const stepFindings = findings.filter((f) => cats.includes(String(f.category)));
          const stepPending = stepFindings.filter((f) => f.review_status === "pending_review").length;
          const isReleaseBlocked = g.gate_id === "G5_RELEASE" && pendingFindingsCount > 0;
          const isConfirmed = g.status === "confirmed";

          return (
            <section key={g.gate_id} className="p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-start gap-2.5 min-w-0">
                  <div className="mt-0.5 shrink-0">
                    {isConfirmed ? (
                      <CheckCircle2 className="h-4 w-4 text-slate-700" />
                    ) : prevLocked ? (
                      <Lock className="h-4 w-4 text-slate-300" />
                    ) : (
                      <CircleDot className="h-4 w-4 text-amber-600" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-slate-900">{meta.title}</h2>
                      <span
                        className={`text-[11px] font-medium ${
                          isConfirmed
                            ? "text-slate-500"
                            : prevLocked
                            ? "text-slate-400"
                            : "text-amber-700"
                        }`}
                      >
                        {isConfirmed
                          ? "✓ Confirmed"
                          : prevLocked
                          ? `Locked (Step ${idx})`
                          : "Ready"}
                      </span>
                      {stepPending > 0 && (
                        <span className="text-[11px] font-medium text-amber-700 tabular-nums">
                          · {stepPending} pending
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">{meta.summary}</p>
                  </div>
                </div>

                {!isConfirmed && (
                  <button
                    disabled={!reviewerToken || prevLocked || isReleaseBlocked || isGatePending}
                    onClick={() => onConfirmGate(g.gate_id, g.expected_keywords[0])}
                    className="shrink-0 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-35 transition-colors"
                  >
                    {g.gate_id === "G5_RELEASE" ? "Sign Off" : `Confirm ${idx + 1}`}
                  </button>
                )}
              </div>

              {stepFindings.length > 0 && (
                <div className="pl-6 space-y-2.5">
                  {stepFindings.map((f) => {
                    const fid = String(f.id);
                    const rStatus = String(f.review_status);
                    const isPending = rStatus === "pending_review";
                    const isFlagged = rStatus === "requires_further_investigation";
                    const isMatchType = ["sanctions", "disqualification"].includes(String(f.category));
                    const extUrl = getEvidenceLink(f);
                    const evIds = (f.evidence_ids as string[]) || [];
                    const decisions = isMatchType
                      ? ([
                          ["confirmed", "Real Match", "red"],
                          ["rejected", "False Alarm", "slate"],
                          ["requires_further_investigation", "Escalate", "amber"],
                        ] as const)
                      : ([
                          ["confirmed", "Normal", "slate"],
                          ["rejected", "Not Applicable", "slate"],
                          ["requires_further_investigation", "Flag Risk", "red"],
                        ] as const);

                    return (
                      <div
                        key={fid}
                        className={`rounded-lg border p-3.5 space-y-2 ${
                          isFlagged
                            ? "border-red-200 bg-red-50/20"
                            : isPending
                            ? "border-amber-200/80 bg-amber-50/15"
                            : "border-slate-200 bg-white"
                        }`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="space-y-0.5 min-w-0">
                            <p className="text-xs font-semibold text-slate-900">
                              {formatSentence(f.title)}
                            </p>
                            <p className="text-xs text-slate-600">{String(f.description)}</p>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            {extUrl && (
                              <a
                                href={extUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-600 hover:text-slate-900"
                              >
                                Record <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                            <span
                              className={`text-[11px] font-medium ${
                                isFlagged
                                  ? "text-red-700"
                                  : isPending
                                  ? "text-amber-700"
                                  : "text-slate-500"
                              }`}
                            >
                              {isFlagged ? "▲ " : isPending ? "● " : "✓ "}
                              {formatLabel(rStatus)}
                            </span>
                          </div>
                        </div>

                        {evIds.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1 text-[11px]">
                            {evIds.map((eid) => (
                              <button
                                key={eid}
                                type="button"
                                onClick={() => onSelectEvidence(eid)}
                                className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700 hover:bg-slate-200"
                              >
                                {eid}
                              </button>
                            ))}
                          </div>
                        )}

                        {renderInlineProof(f)}

                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <input
                            type="text"
                            value={notesByFinding[fid] ?? String(f.reviewer_comments || "")}
                            onChange={(e) =>
                              setNotesByFinding({ ...notesByFinding, [fid]: e.target.value })
                            }
                            placeholder="Note..."
                            className="flex-1 min-w-40 rounded-md border border-slate-200 bg-slate-50/50 px-2.5 py-1 text-xs focus:border-slate-900 focus:bg-white focus:outline-none"
                          />
                          <div className="flex flex-wrap gap-1">
                            {decisions.map(([decision, label, tone]) => {
                              const isSelected = rStatus === decision;
                              const cls = isSelected
                                ? tone === "red"
                                  ? "bg-red-700 text-white border-red-700"
                                  : tone === "amber"
                                  ? "bg-amber-600 text-white border-amber-600"
                                  : "bg-slate-900 text-white border-slate-900"
                                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50";
                              return (
                                <button
                                  key={decision}
                                  disabled={!reviewerToken || isReviewPending}
                                  onClick={() => onReviewFinding(fid, decision)}
                                  className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-35 ${cls}`}
                                >
                                  {isSelected && <Check className="h-3 w-3" />}
                                  {label}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
