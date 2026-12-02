import { useState } from "react";
import { hostOf } from "../ui";

export interface Candidate {
  full_name: string;
  person_summary: string;
  title: string | null;
  company_name: string;
  domain: string | null;
  evidence_urls: string[];
  confidence: number;
}

export default function CandidatePicker({ candidates, onPick }: { candidates: Candidate[]; onPick: (i: number) => Promise<void> }) {
  const [busy, setBusy] = useState<number | null>(null);
  return (
    <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50/50 p-4">
      <div className="text-sm font-medium text-amber-900">{candidates.length > 1 ? "Which person did you mean?" : "Is this the right person?"}</div>
      <div className="text-xs text-amber-800/80 mb-3">
        {candidates.length > 1 ? "Hookline found more than one plausible match and won't guess."
          : "The evidence for this match is thin, so Hookline wants you to confirm before researching further."}
      </div>
      <div className="grid sm:grid-cols-2 gap-3">
        {candidates.map((c, i) => (
          <button key={i} disabled={busy !== null}
            onClick={async () => { setBusy(i); try { await onPick(i); } finally { setBusy(null); } }}
            className="text-left rounded-lg border border-slate-200 bg-white p-3 hover:border-indigo-400 hover:shadow-sm transition disabled:opacity-60">
            <div className="flex items-center justify-between">
              <div className="font-medium text-slate-900">{c.full_name}</div>
              <span className="text-xs text-slate-500">{Math.round(c.confidence * 100)}% match</span>
            </div>
            <div className="text-sm text-slate-600">{c.title ? `${c.title} · ` : ""}{c.company_name}</div>
            <div className="text-xs text-slate-500 mt-1">{c.person_summary}</div>
            {c.evidence_urls?.[0] && <div className="text-xs text-indigo-600 mt-1 truncate">{hostOf(c.evidence_urls[0])}</div>}
            <div className="mt-2 text-xs font-medium text-indigo-600">{busy === i ? "Resuming…" : "This one →"}</div>
          </button>
        ))}
      </div>
      <div className="mt-3 text-xs text-slate-500">
        None of these? <a href="/" className="text-indigo-600 hover:underline">Start again with the company domain</a> or paste their LinkedIn About — Hookline won't guess.
      </div>
    </div>
  );
}
