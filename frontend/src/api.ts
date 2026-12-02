export type StageStatus = "running" | "ok" | "warn" | "fail" | "needs_input" | "skipped";
export type RunStatus =
  | "queued" | "running" | "needs_input" | "drafted" | "insufficient_signal"
  | "disqualified" | "failed" | "approved";

export interface RunEvent {
  seq: number;
  stage: string;
  status: StageStatus;
  summary: string;
  payload: any;
  duration_ms: number | null;
  started_at?: string | null;
}

export interface Signal {
  id: number;
  label: string;
  type: string;
  about: "person" | "company";
  claim: string;
  evidence_snippet: string;
  source_url: string;
  source_title: string;
  published_at: string | null;
  scores: { recency: number; specificity: number; personal: number; relevance: number; safety: number } | null;
  total_score: number | null;
  excluded_reason: string | null;
}

export interface Claim {
  sentence: string;
  signal_ids: string[];
  supported?: boolean;
  factual?: boolean;
  note?: string;
}

export interface Draft {
  id: number;
  version: number;
  subject: string;
  body: string;
  hook_signal_id: number | null;
  claims: Claim[] | null;
  checks: Record<string, any> | null;
  edited_body: string | null;
  approved_at: string | null;
  created_at: string | null;
}

export interface Run {
  id: string;
  created_at: string;
  finished_at: string | null;
  prospect_name: string;
  prospect_company: string;
  prospect_domain: string | null;
  pasted_context: string | null;
  sender_profile_id: number;
  status: RunStatus;
  final_reason: string | null;
  confidence: number | null;
  personalisation_level: string | null;
  resolved_identity: any;
  chosen_signal_id: number | null;
  llm_tokens_in: number;
  llm_tokens_out: number;
  search_calls: number;
  fetch_calls: number;
  est_cost_usd: number;
  duration_ms: number;
  hook_type: string | null;
}

export interface RunDetail extends Run {
  events: RunEvent[];
  signals: Signal[];
  drafts: Draft[];
}

export interface Profile {
  id: number;
  name: string;
  sender_name: string;
  sender_role: string;
  company_or_self: string;
  offer: string;
  icp: string;
  exclusions: string;
  tone: "warm" | "direct" | "formal";
  signature: string;
}

export interface Stats {
  total_runs: number;
  by_status: Record<string, number>;
  drafted_pct: number;
  approval_rate: number;
  edit_rate: number;
  avg_duration_ms: number;
  avg_cost_usd: number;
}

export interface PublicConfig {
  demo_mode: boolean;
  access_code_required: boolean;
  provider: string;
  model: string;
  demo_prospects: { name: string; company: string; scenario: string }[];
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try {
      const d = await r.json();
      if (typeof d.detail === "string") msg = d.detail;
      else if (Array.isArray(d.detail)) msg = d.detail.map((x: any) => x.msg).join("; ");
    } catch {}
    throw new ApiError(r.status, msg);
  }
  return r.json();
}

export const api = {
  config: () => req<PublicConfig>("/api/config"),
  stats: () => req<Stats>("/api/stats"),
  runs: (params: { status?: string; q?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]);
    return req<Run[]>(`/api/runs?${qs}`);
  },
  run: (id: string) => req<RunDetail>(`/api/runs/${id}`),
  createRun: (body: Record<string, unknown>) =>
    req<{ run_id: string }>("/api/runs", { method: "POST", body: JSON.stringify(body) }),
  resolve: (id: string, candidate_index: number) =>
    req(`/api/runs/${id}/resolve`, { method: "POST", body: JSON.stringify({ candidate_index }) }),
  regenerate: (id: string, signal_id: number) =>
    req(`/api/runs/${id}/regenerate`, { method: "POST", body: JSON.stringify({ signal_id }) }),
  patchDraft: (id: string, edited_body: string) =>
    req<Draft>(`/api/runs/${id}/draft`, { method: "PATCH", body: JSON.stringify({ edited_body }) }),
  approve: (id: string) => req(`/api/runs/${id}/approve`, { method: "POST" }),
  profiles: () => req<Profile[]>("/api/profiles"),
  createProfile: (p: Omit<Profile, "id">) =>
    req<Profile>("/api/profiles", { method: "POST", body: JSON.stringify(p) }),
  updateProfile: (id: number, p: Omit<Profile, "id">) =>
    req<Profile>(`/api/profiles/${id}`, { method: "PUT", body: JSON.stringify(p) }),
};
