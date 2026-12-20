const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = { ...extra };
  if (typeof window !== "undefined") {
    const token =
      sessionStorage.getItem("opencorp_reviewer_token") ||
      sessionStorage.getItem("opencorp_api_token") ||
      "";
    const actorId = sessionStorage.getItem("opencorp_reviewer_id") || "";
    if (token) headers["X-API-Token"] = token;
    if (actorId) headers["X-Actor-Id"] = actorId;
  }
  return headers;
}

export interface DashboardMetrics {
  total_investigations: number;
  pending_human_review: number;
  potential_sanctions_matches: number;
  unresolved_ownership_chains: number;
  high_priority_findings: number;
  recently_completed_reports: number;
}

export interface InvestigationSummary {
  id: string;
  company_number: string;
  company_name: string;
  status: string;
  created_by: string;
  created_at: string;
}

export interface CompanyCandidate {
  company_number: string;
  company_name: string;
  company_status: string;
  company_type: string;
  date_of_creation?: string;
  address_snippet: string;
  match_score: number;
  exact_match: boolean;
}

export interface DisambiguationResult {
  query: string;
  requires_user_selection: boolean;
  selected_candidate: CompanyCandidate | null;
  candidates: CompanyCandidate[];
}

export async function fetchInvestigations(): Promise<{
  metrics: DashboardMetrics;
  items: InvestigationSummary[];
}> {
  const res = await fetch(`${API_BASE}/api/v1/investigations`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to load investigations");
  return res.json();
}

export async function searchCompanies(query: string): Promise<DisambiguationResult> {
  const res = await fetch(
    `${API_BASE}/api/v1/companies/search?q=${encodeURIComponent(query)}`,
    { headers: authHeaders() }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Search failed");
  }
  return res.json();
}

export async function launchInvestigation(companyNumber: string): Promise<{ id: string }> {
  const res = await fetch(`${API_BASE}/api/v1/investigations`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ company_number: companyNumber }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to start investigation");
  }
  return res.json();
}

export async function fetchInvestigationDetail(id: string): Promise<Record<string, unknown>> {
  const res = await fetch(`${API_BASE}/api/v1/investigations/${id}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to load investigation");
  return res.json();
}

export async function submitFindingReview(
  investigationId: string,
  findingId: string,
  decision: string,
  comments: string,
  reviewerToken: string,
  reviewerId: string
): Promise<unknown> {
  const res = await fetch(
    `${API_BASE}/api/v1/investigations/${investigationId}/findings/${findingId}/review`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-API-Token": reviewerToken,
        "X-Actor-Id": reviewerId,
      },
      body: JSON.stringify({ decision, comments }),
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to record review");
  }
  return res.json();
}

export async function confirmGate(
  investigationId: string,
  gateId: string,
  keyword: string,
  reviewerToken: string,
  reviewerId: string
): Promise<unknown> {
  const res = await fetch(
    `${API_BASE}/api/v1/investigations/${investigationId}/gates/${gateId}/confirm`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-API-Token": reviewerToken,
        "X-Actor-Id": reviewerId,
      },
      body: JSON.stringify({ keyword }),
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to confirm gate");
  }
  return res.json();
}

export function exportUrl(
  id: string,
  format: "html" | "pdf" | "json" | "csv" | "bods",
  draft = false
): string {
  return `${API_BASE}/api/v1/investigations/${id}/export?format=${format}${draft ? "&draft=true" : ""}`;
}

export async function downloadExport(
  id: string,
  format: "html" | "pdf" | "json" | "csv" | "bods",
  draft = false
): Promise<void> {
  const res = await fetch(exportUrl(id, format, draft), {
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to export report");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${id}_report.${format === "bods" ? "bods.json" : format}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function fetchScreeningStatus(): Promise<{
  total_records: number;
  lists: Array<{ source_list: string; record_count: number; last_retrieved_at: string | null }>;
}> {
  const res = await fetch(`${API_BASE}/api/v1/screening/status`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to load screening status");
  return res.json();
}

export async function refreshSanctionsList(sourceId: string): Promise<unknown> {
  const res = await fetch(`${API_BASE}/api/v1/screening/refresh`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ source_id: sourceId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to refresh sanctions list");
  }
  return res.json();
}

export async function attachAdverseEvidence(
  investigationId: string,
  payload: {
    publisher: string;
    url: string;
    entity_discussed: string;
    relevant_passage: string;
    relationship_to_investigated_entity: string;
    classification: string;
    determination_nature: string;
  }
): Promise<unknown> {
  const res = await fetch(`${API_BASE}/api/v1/investigations/${investigationId}/adverse-evidence`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to attach adverse evidence");
  }
  return res.json();
}
