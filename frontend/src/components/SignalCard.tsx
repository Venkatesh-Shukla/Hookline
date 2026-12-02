import type { Signal } from "../api";
import { Badge, hostOf } from "../ui";

const SCORE_KEYS = ["relevance", "recency", "specificity", "personal"] as const;

export default function SignalCard({ s, highlight = false, chosen = false, compact = false }:
  { s: Signal; highlight?: boolean; chosen?: boolean; compact?: boolean }) {
  const excluded = !!s.excluded_reason;
  return (
    <div className={`rounded-lg border p-3 text-sm transition ${excluded ? "bg-slate-50 border-slate-200 opacity-70" :
      highlight ? "border-indigo-400 bg-indigo-50/60 ring-2 ring-indigo-100" : chosen ? "border-indigo-200 bg-white" : "border-slate-200 bg-white"}`}>
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-mono text-xs text-slate-400">{s.label}</span>
        <Badge tone={s.about === "person" ? "indigo" : "slate"}>{s.type.replace("_", " ")}</Badge>
        <span className="text-xs text-slate-400">{s.about}</span>
        {chosen && <Badge tone="emerald">hook</Badge>}
        {excluded && <Badge tone="rose">excluded · {s.excluded_reason}</Badge>}
        {s.total_score != null && !excluded && <span className="ml-auto text-xs font-semibold text-slate-700">{s.total_score.toFixed(2)}</span>}
      </div>
      <div className={`mt-1.5 ${excluded ? "line-through decoration-slate-300 text-slate-500" : "text-slate-800"}`}>{s.claim}</div>
      {!compact && (
        <blockquote className="mt-1.5 border-l-2 border-slate-200 pl-2 text-xs text-slate-500 italic">"{s.evidence_snippet}"</blockquote>
      )}
      <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-400">
        {s.source_url.startsWith("http") ? (
          <a href={s.source_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline truncate max-w-[60%]">
            {s.source_title || hostOf(s.source_url)}
          </a>
        ) : <span>{s.source_url}</span>}
        {s.published_at && <span>· {s.published_at}</span>}
      </div>
      {!compact && s.scores && !excluded && (
        <div className="mt-2 grid grid-cols-4 gap-2">
          {SCORE_KEYS.map((k) => (
            <div key={k}>
              <div className="text-[10px] uppercase tracking-wide text-slate-400">{k}</div>
              <div className="h-1.5 rounded bg-slate-100 mt-0.5">
                <div className="h-1.5 rounded bg-indigo-500" style={{ width: `${Math.round(s.scores![k] * 100)}%` }} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
