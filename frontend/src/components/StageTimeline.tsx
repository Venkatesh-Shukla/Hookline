import { useState, type ReactNode } from "react";
import type { RunEvent, Signal } from "../api";
import { fmtMs, hostOf } from "../ui";
import SignalCard from "./SignalCard";

export const STAGES: { key: string; label: string }[] = [
  { key: "resolve_identity", label: "Resolve identity" },
  { key: "gather_signals", label: "Gather signals" },
  { key: "extract_signals", label: "Extract signals" },
  { key: "rank_signals", label: "Rank signals" },
  { key: "fit_check", label: "Fit check" },
  { key: "draft", label: "Draft" },
  { key: "verify", label: "Verify claims" },
];

function Icon({ status }: { status: string | undefined }) {
  const base = "h-7 w-7 rounded-full grid place-items-center text-xs font-bold shrink-0";
  switch (status) {
    case "running":
      return <div className={`${base} border-2 border-indigo-200 border-t-indigo-600 animate-spin`} />;
    case "ok": return <div className={`${base} bg-emerald-100 text-emerald-700`}>✓</div>;
    case "warn": return <div className={`${base} bg-amber-100 text-amber-700`}>!</div>;
    case "fail": return <div className={`${base} bg-red-100 text-red-700`}>✕</div>;
    case "needs_input": return <div className={`${base} bg-amber-100 text-amber-700`}>❚❚</div>;
    case "skipped": return <div className={`${base} bg-slate-100 text-slate-400`}>–</div>;
    default: return <div className={`${base} border-2 border-slate-200 bg-white`} />;
  }
}

function Detail({ ev, signals, chosenId }: { ev: RunEvent; signals: Signal[]; chosenId: number | null }) {
  const p = ev.payload || {};
  const live = (id: number) => signals.find((s) => s.id === id);
  switch (ev.stage) {
    case "resolve_identity":
      return p.identity ? (
        <div className="text-sm space-y-1">
          <div><span className="text-slate-500">Person:</span> {p.identity.full_name}{p.identity.title ? `, ${p.identity.title}` : ""}</div>
          <div><span className="text-slate-500">Company:</span> {p.identity.company_name}
            {p.role_change && <span className="text-amber-700"> (moved from {p.role_change.from})</span>}</div>
          <div className="text-slate-500">{p.identity.person_summary}</div>
          {p.identity.evidence_urls?.map((u: string) => <a key={u} href={u} target="_blank" rel="noreferrer" className="block text-xs text-indigo-600 hover:underline">{u}</a>)}
        </div>
      ) : p.searched ? <div className="text-sm text-slate-500">Searched: {p.searched.join(" · ")}</div> : null;
    case "gather_signals":
      return (
        <div className="space-y-1.5">
          {p.profiles?.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pb-1">
              {p.profiles.map((pr: any) => <a key={pr.url} href={pr.url} target="_blank" rel="noreferrer" className="rounded-md border border-slate-200 px-2 py-0.5 text-xs text-slate-700 hover:border-indigo-300">{pr.platform} ↗</a>)}
            </div>
          )}
          {(p.sources || []).map((s: any) => (
            <div key={s.url} className="flex items-center gap-2 text-sm">
              <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${s.fetched ? "bg-emerald-500" : "bg-slate-300"}`} title={s.fetched ? "page read" : "search snippet only"} />
              {s.url.startsWith("http") ? <a href={s.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline truncate">{s.title || s.url}</a> : <span className="text-slate-600">{s.title}</span>}
              <span className="text-xs text-slate-400 shrink-0">{s.url.startsWith("http") ? hostOf(s.url) : ""}{s.published_at ? ` · ${s.published_at}` : ""}</span>
            </div>
          ))}
          {p.queries && <div className="text-xs text-slate-400 pt-1">Queries: {p.queries.join(" · ")}</div>}
        </div>
      );
    case "extract_signals":
      return (
        <div className="space-y-2">
          {(p.signals || []).map((s: Signal) => <SignalCard key={s.id} s={live(s.id) || s} compact />)}
          {p.dropped > 0 && (
            <div className="text-xs text-slate-500 rounded-md bg-slate-50 p-2">
              Dropped {p.dropped} signal(s) whose evidence was not found verbatim in the source:
              {p.dropped_detail?.map((d: any, i: number) => <div key={i} className="line-through">{d.claim}</div>)}
            </div>
          )}
        </div>
      );
    case "rank_signals":
      return (
        <div className="space-y-2">
          {[...(p.ranked || []), ...(p.excluded || [])].map((s: Signal) => (
            <SignalCard key={s.id} s={live(s.id) || s} chosen={s.id === chosenId} />
          ))}
        </div>
      );
    case "fit_check":
      return p.fit ? <div className="text-sm"><span className="font-medium capitalize">{p.fit}</span> — {p.reason}</div> : null;
    case "draft":
      return p.subject ? <div className="text-sm"><span className="text-slate-500">Subject:</span> {p.subject} <span className="text-slate-400">(v{p.version}, hook {p.hook_label})</span></div> : null;
    case "verify":
      if (p.failures && !p.checks) {
        return <ul className="text-sm text-amber-800 list-disc pl-5">{p.failures.map((f: string, i: number) => <li key={i}>{f}</li>)}</ul>;
      }
      return p.checks ? (
        <div className="text-sm space-y-1">
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-600">
            <span>{p.checks.word_count} words</span><span>subject {p.checks.subject_words} words</span>
            <span>{p.checks.factual_count} factual sentences</span>
            <span className={p.checks.unsupported_count ? "text-red-600 font-medium" : ""}>{p.checks.unsupported_count} unsupported</span>
            {p.regenerated && <span className="text-amber-700">regenerated once</span>}
          </div>
          {p.failures?.length > 0 && <ul className="text-red-700 list-disc pl-5">{p.failures.map((f: string, i: number) => <li key={i}>{f}</li>)}</ul>}
        </div>
      ) : null;
  }
  return null;
}

export default function StageTimeline({ events, signals, chosenId, children }:
  { events: RunEvent[]; signals: Signal[]; chosenId: number | null; children?: Record<string, ReactNode> }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const latest: Record<string, RunEvent> = {};
  const final: Record<string, RunEvent> = {};
  for (const e of events) {
    latest[e.stage] = e;
    if (e.status !== "running") final[e.stage] = e;
    else if (final[e.stage] && final[e.stage].seq < e.seq) delete final[e.stage]; // re-run (resume / regenerate)
  }
  return (
    <ol className="relative">
      {STAGES.map((st, i) => {
        const ev = latest[st.key];
        const done = final[st.key];
        const shown = ev?.status === "running" ? ev : done || ev;
        const hasDetail = !!done?.payload && Object.keys(done.payload).length > 0;
        const isOpen = open[st.key] ?? (done?.status === "warn" || done?.status === "fail");
        return (
          <li key={st.key} className="relative pl-11 pb-5">
            {i < STAGES.length - 1 && <span className="absolute left-[13px] top-8 bottom-0 w-px bg-slate-200" />}
            <span className="absolute left-0 top-0"><Icon status={shown?.status} /></span>
            <div className="flex items-baseline gap-3">
              <button disabled={!hasDetail} onClick={() => setOpen({ ...open, [st.key]: !isOpen })}
                className={`text-sm font-medium ${shown ? "text-slate-900" : "text-slate-400"} ${hasDetail ? "hover:text-indigo-700" : "cursor-default"}`}>
                {st.label} {hasDetail && <span className="text-slate-400 text-xs">{isOpen ? "▾" : "▸"}</span>}
              </button>
              <span className="ml-auto text-xs text-slate-400">{done ? fmtMs(done.duration_ms) : ""}</span>
            </div>
            {shown && <div className={`text-sm mt-0.5 ${shown.status === "fail" ? "text-red-700" : shown.status === "warn" || shown.status === "needs_input" ? "text-amber-800" : "text-slate-500"}`}>{shown.summary}</div>}
            {children?.[st.key]}
            {isOpen && hasDetail && done && <div className="mt-3"><Detail ev={done} signals={signals} chosenId={chosenId} /></div>}
          </li>
        );
      })}
    </ol>
  );
}
