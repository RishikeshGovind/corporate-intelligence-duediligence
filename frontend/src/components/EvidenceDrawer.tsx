"use client";

import { Check, Copy, ExternalLink, FileText, X } from "lucide-react";
import { useEffect, useState } from "react";

export function formatLabel(raw: unknown): string {
  const s = String(raw || "").trim();
  if (!s) return "—";
  return s
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatSentence(raw: unknown): string {
  const s = String(raw || "").trim();
  if (!s) return "—";
  const spaced = s.replace(/[_-]+/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function toPublicSourceUrl(rawUrl: string): string {
  return rawUrl.replace(
    "https://api.company-information.service.gov.uk/",
    "https://find-and-update.company-information.service.gov.uk/"
  );
}

export function EvidenceDrawer({
  evidence,
  onClose,
}: {
  evidence: Record<string, unknown> | undefined;
  onClose: () => void;
}) {
  const [copiedHash, setCopiedHash] = useState(false);

  useEffect(() => {
    if (!evidence) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [evidence, onClose]);

  if (!evidence) return null;

  const hash = String(evidence.content_hash || "");
  const copyHash = () => {
    if (!hash) return;
    navigator.clipboard.writeText(hash).then(() => {
      setCopiedHash(true);
      setTimeout(() => setCopiedHash(false), 1800);
    });
  };

  return (
    <>
      <div
        className="fixed inset-0 z-40 bg-slate-900/30 backdrop-blur-[1px] transition-opacity"
        onClick={onClose}
      />
      <aside className="fixed inset-y-0 right-0 z-50 w-full max-w-md border-l border-slate-200 bg-white p-6 shadow-2xl overflow-y-auto flex flex-col">
        <div className="flex items-center justify-between border-b border-slate-200 pb-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
              <FileText className="h-4 w-4" />
            </div>
            <div>
              <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
                Evidence Record
              </p>
              <h3 className="font-mono text-sm font-bold text-blue-700">
                {String(evidence.id)}
              </h3>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close evidence drawer"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <dl className="mt-5 space-y-4 text-xs flex-1">
          <div className="rounded-xl bg-slate-50 p-3.5 border border-slate-200/80 space-y-2">
            <div>
              <dt className="font-semibold text-slate-500">What It Shows</dt>
              <dd className="mt-0.5 text-sm font-medium text-slate-900">
                {formatLabel(evidence.claim_type)}
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-slate-500">Summary</dt>
              <dd className="mt-0.5 text-slate-800 leading-relaxed">
                {String(evidence.claim_value)}
              </dd>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <dt className="font-semibold text-slate-500">Official Source</dt>
              <dd className="mt-0.5 text-slate-900 font-medium">
                {String(evidence.source_organisation)}
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-slate-500">Checked On</dt>
              <dd className="mt-0.5 text-slate-900">
                {new Date(String(evidence.retrieval_timestamp)).toLocaleString()}
              </dd>
            </div>
          </div>

          {Boolean(evidence.source_url) && (
            <div>
              <dt className="font-semibold text-slate-500 mb-1.5">View Official Record</dt>
              <dd>
                <a
                  href={toPublicSourceUrl(String(evidence.source_url))}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-50 px-3 py-2 font-medium text-blue-700 hover:bg-blue-100 transition-colors"
                >
                  Open on Companies House
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </dd>
            </div>
          )}

          <details className="pt-3 border-t border-slate-200 text-slate-500" open>
            <summary className="cursor-pointer font-medium text-slate-700 hover:text-slate-900">
              Technical audit details
            </summary>
            <div className="mt-3 space-y-3">
              <div>
                <dt className="font-semibold text-slate-500">Extraction Method</dt>
                <dd className="mt-0.5 text-slate-800">
                  {formatLabel(evidence.extraction_method)}
                </dd>
              </div>
              <div>
                <div className="flex items-center justify-between">
                  <dt className="font-semibold text-slate-500">
                    Tamper-Check Fingerprint (SHA-256)
                  </dt>
                  {hash && (
                    <button
                      type="button"
                      onClick={copyHash}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-700 hover:underline"
                    >
                      {copiedHash ? (
                        <>
                          <Check className="h-3 w-3" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" /> Copy
                        </>
                      )}
                    </button>
                  )}
                </div>
                <dd className="text-[11px] text-slate-500 mt-0.5 mb-1">
                  Public checksum proving this record has not been altered:
                </dd>
                <dd className="break-all rounded-lg bg-slate-100 p-2 font-mono text-[11px] text-slate-700">
                  {hash || "—"}
                </dd>
              </div>
            </div>
          </details>
        </dl>
      </aside>
    </>
  );
}
