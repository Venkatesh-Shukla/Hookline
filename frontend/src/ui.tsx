import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import type { RunStatus } from "./api";

/* ---------- toasts ---------- */
type Toast = { id: number; kind: "error" | "success" | "info"; text: string };
const ToastCtx = createContext<(kind: Toast["kind"], text: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);
  const color = { error: "bg-red-600", success: "bg-emerald-600", info: "bg-slate-800" };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className={`${color[t.kind]} text-white text-sm rounded-lg px-4 py-2.5 shadow-lg max-w-sm`}>
            {t.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

/* ---------- status pill ---------- */
const STATUS_STYLE: Record<string, string> = {
  queued: "bg-slate-100 text-slate-600",
  running: "bg-indigo-50 text-indigo-700",
  needs_input: "bg-amber-50 text-amber-700",
  drafted: "bg-sky-50 text-sky-700",
  approved: "bg-emerald-50 text-emerald-700",
  insufficient_signal: "bg-orange-50 text-orange-700",
  disqualified: "bg-rose-50 text-rose-700",
  failed: "bg-red-50 text-red-700",
};
const STATUS_LABEL: Record<string, string> = {
  needs_input: "needs input",
  insufficient_signal: "insufficient signal",
};

export function StatusPill({ status }: { status: RunStatus | string }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[status] || STATUS_STYLE.queued}`}>
      {status === "running" && <span className="mr-1.5 h-1.5 w-1.5 rounded-full bg-indigo-500 animate-pulse" />}
      {STATUS_LABEL[status] || status}
    </span>
  );
}

export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "indigo" | "amber" | "emerald" | "rose" }) {
  const t = {
    slate: "bg-slate-100 text-slate-700",
    indigo: "bg-indigo-50 text-indigo-700",
    amber: "bg-amber-50 text-amber-800",
    emerald: "bg-emerald-50 text-emerald-700",
    rose: "bg-rose-50 text-rose-700",
  }[tone];
  return <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}

export const fmtMs = (ms: number | null | undefined) =>
  ms == null ? "—" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
export const fmtCost = (c: number | null | undefined) => (c == null ? "—" : `$${c.toFixed(c < 0.01 ? 4 : 3)}`);
export const fmtPct = (x: number) => `${Math.round(x * 100)}%`;
export const fmtDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
export const hostOf = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};
