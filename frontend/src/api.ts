export type StageStatus = "running" | "ok" | "warn" | "fail" | "needs_input" | "skipped";
export type RunStatus = "queued" | "running" | "drafted" | "insufficient_signal" | "failed" | "approved";
export type MessageType = "email" | "linkedin";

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
  linkedin_url: string | null;
  website_url: string | null;
  pasted_context: string | null;
  sender_name: string | null;
  goal: string | null;
  message_type: MessageType;
  status: RunStatus;
  final_reason: string | null;
  confidence: number | null;
  personalisation_level: string | null;
  chosen_signal_id: number | null;
  llm_tokens_in: number;
  llm_tokens_out: number;
  fetch_calls: number;
  est_cost_usd: number;
  duration_ms: number;
  hook_type: string | null;
  is_demo: boolean;
}

export interface RunDetail extends Run {
  events: RunEvent[];
  signals: Signal[];
  drafts: Draft[];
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

export interface Example {
  key: string;
  scenario: string;
  name: string;
  company: string;
  linkedin_url: string;
  website_url: string;
  paste: string;
  sender_name: string;
  sender_context: string;
  goal: string;
  message_type: MessageType;
}

export interface PublicConfig {
  demo_mode: boolean;
  live_enabled: boolean;
  live_runs_per_day: number;
  provider: string;
  model: string;
  examples: Example[];
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// Owner-only: opening the site once with ?key=<ACCESS_CODE> stores it here (never shown in the UI).
const CODE_KEY = "hookline_access_code";
export const getAccessCode = () => localStorage.getItem(CODE_KEY) || "";
export const setAccessCode = (c: string) =>
  c ? localStorage.setItem(CODE_KEY, c) : localStorage.removeItem(CODE_KEY);

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const code = getAccessCode();
  const r = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(code ? { "X-Access-Code": code } : {}),
      ...(init?.headers || {}),
    },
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
  regenerate: (id: string, signal_id: number) =>
    req(`/api/runs/${id}/regenerate`, { method: "POST", body: JSON.stringify({ signal_id }) }),
  patchDraft: (id: string, edited_body: string) =>
    req<Draft>(`/api/runs/${id}/draft`, { method: "PATCH", body: JSON.stringify({ edited_body }) }),
  approve: (id: string) => req(`/api/runs/${id}/approve`, { method: "POST" }),
};
