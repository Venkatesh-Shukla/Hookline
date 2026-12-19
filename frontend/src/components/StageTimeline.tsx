import { useState } from "react";
import type { RunEvent, Signal } from "../api";
import { fmtMs, hostOf } from "../ui";
import SignalCard from "./SignalCard";

export const STAGES: { key: string; label: string }[] = [
  { key: "read_links", label: "Read links" },
  { key: "extract_signals", label: "Extract facts" },
  { key: "rank_signals", label: "Pick a hook" },
  { key: "draft", label: "Draft" },
  { key: "verify", label: "Verify claims" },
];

const LINK_STYLE: Record<string, string> = {
  used: "bg-emerald-500", blocked: "bg-amber-500", skipped: "bg-slate-300",
};

function Icon({ status }: { status: string | undefined }) {
  const base = "h-7 w-7 rounded-full grid place-items-center text-xs font-bold shrink-0";
  switch (status) {
    case "running":
      return <div className={`${base} border-2 border-indigo-200 border-t-indigo-600 animate-spin`} />;
    case "ok": return <div className={`${base} bg-emerald-100 text-emerald-700`}>✓</div>;
    case "warn": return <div className={`${base} bg-amber-100 text-amber-700`}>!</div>;
    case "fail": return <div className={`${base} bg-red-100 text-red-700`}>✕</div>;
    case "skipped": return <div className={`${base} bg-slate-100 text-slate-400`}>–</div>;
    default: return <div className={`${base} border-2 border-slate-200 bg-white`} />;
  }
}

function Detail({ ev, signals, chosenId }: { ev: RunEvent; signals: Signal[]; chosenId: number | null }) {
  const p = ev.payload || {};
  const live = (id: number) => signals.find((s) => s.id === id);
  switch (ev.stage) {
    case "read_links":
      return (
        <div className="space-y-1.5">
          {(p.links || []).map((l: any) => (
            <div key={l.url} className="flex items-start gap-2 text-sm">
              <span className={`mt-1.5 h-1.5 w-1.5 rounded-full shrink-0 ${LINK_STYLE[l.status] || "bg-slate-300"}`} />
              <div className="min-w-0">
                <span className="capitalize text-slate-500">{l.kind}: </span>
                {l.url.startsWith("http") ? <a href={l.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline break-all">{hostOf(l.url)}</a> : <span>{l.url}</span>}
                <span className={`ml-2 text-xs ${l.status === "used" ? "text-emerald-700" : "text-amber-700"}`}>{l.status}{l.why ? `: ${l.why}` : ""}</span>
              </div>
            </div>
          ))}
        </div>
      );
    case "extract_signals":
      return (
        <div className="space-y-2">
          {(p.signals || []).map((s: Signal) => <SignalCard key={s.id} s={live(s.id) || s} compact />)}
          {p.dropped > 0 && (
            <div className="text-xs text-slate-500 rounded-md bg-slate-50 p-2">
              Dropped {p.dropped} fact(s) whose quote was not found word for word in the page:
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
    case "draft":
      return p.version ? <div className="text-sm">{p.subject ? <><span className="text-slate-500">Subject:</span> {p.subject} </> : null}<span className="text-slate-400">(v{p.version}, hook {p.hook_label})</span></div> : null;
    case "verify":
      if (p.failures && !p.checks) {
        return <ul className="text-sm text-amber-800 list-disc pl-5">{p.failures.map((f: string, i: number) => <li key={i}>{f}</li>)}</ul>;
      }
      return p.checks ? (
        <div className="text-sm space-y-1">
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-600">
            {p.checks.message_type === "linkedin" ? <span>{p.checks.char_count} / 300 characters</span>
              : <><span>{p.checks.word_count} words</span><span>subject {p.checks.subject_words} words</span></>}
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

export default function StageTimeline({ events, signals, chosenId }:
  { events: RunEvent[]; signals: Signal[]; chosenId: number | null }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const latest: Record<string, RunEvent> = {};
  const final: Record<string, RunEvent> = {};
  for (const e of events) {
    latest[e.stage] = e;
    if (e.status !== "running") final[e.stage] = e;
    else if (final[e.stage] && final[e.stage].seq < e.seq) delete final[e.stage]; // re-run (regenerate)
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
            {shown && <div className={`text-sm mt-0.5 ${shown.status === "fail" ? "text-red-700" : shown.status === "warn" ? "text-amber-800" : "text-slate-500"}`}>{shown.summary}</div>}
            {isOpen && hasDetail && done && <div className="mt-3"><Detail ev={done} signals={signals} chosenId={chosenId} /></div>}
          </li>
        );
      })}
    </ol>
  );
}
