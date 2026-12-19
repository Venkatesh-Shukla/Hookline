import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Claim, Draft, MessageType, Signal } from "../api";
import { Badge, fmtPct } from "../ui";

interface Props {
  draft: Draft;
  signals: Signal[];
  messageType: MessageType;
  personalisation: string | null;
  confidence: number | null;
  approved: boolean;
  busy: boolean;
  onHover: (labels: string[]) => void;
  onSave: (body: string) => Promise<void>;
  onApprove: () => Promise<void>;
  onRegenerate: (signalId: number) => Promise<void>;
}

/** Wraps each claimed sentence in a span so hovering reveals its sources; unsupported ones get a red underline. */
function annotate(body: string, claims: Claim[], onHover: (l: string[]) => void): ReactNode[] {
  const parts: ReactNode[] = [];
  let cursor = 0;
  const located = claims
    .map((c) => ({ c, idx: body.indexOf(c.sentence) }))
    .filter((x) => x.idx >= 0)
    .sort((a, b) => a.idx - b.idx);
  located.forEach(({ c, idx }, i) => {
    if (idx < cursor) return;
    if (idx > cursor) parts.push(body.slice(cursor, idx));
    const unsupported = c.supported === false;
    const cited = c.signal_ids.length > 0;
    parts.push(
      <span key={i}
        onMouseEnter={() => onHover(c.signal_ids)} onMouseLeave={() => onHover([])}
        title={unsupported ? `Not verified: ${c.note || "unsupported"}` : cited ? `Sources: ${c.signal_ids.join(", ")}` : "No factual claim"}
        className={`rounded-sm transition ${unsupported ? "underline decoration-red-500 decoration-wavy decoration-2 underline-offset-4 bg-red-50"
          : cited ? "hover:bg-indigo-100 cursor-help border-b border-dotted border-indigo-300" : ""}`}>
        {c.sentence}
        {cited && <sup className="ml-0.5 text-[10px] text-indigo-500 font-mono">{c.signal_ids.join(",")}</sup>}
      </span>,
    );
    cursor = idx + c.sentence.length;
  });
  parts.push(body.slice(cursor));
  return parts;
}

export default function DraftEditor(p: Props) {
  const { draft, signals } = p;
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.edited_body ?? draft.body);
  const [menu, setMenu] = useState(false);
  const [copied, setCopied] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => { setSubject(draft.subject); setBody(draft.edited_body ?? draft.body); setEditing(false); }, [draft.id]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  const claims = draft.claims || [];
  const unsupported = claims.filter((c) => c.supported === false);
  const isEdited = (draft.edited_body ?? draft.body) !== draft.body;
  const alternatives = useMemo(
    () => signals.filter((s) => !s.excluded_reason && s.id !== draft.hook_signal_id)
      .sort((a, b) => (b.total_score || 0) - (a.total_score || 0)).slice(0, 4),
    [signals, draft.hook_signal_id],
  );

  const isNote = p.messageType === "linkedin";
  async function copy() {
    await navigator.clipboard.writeText(isNote ? body : `Subject: ${subject}\n\n${body}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }
  const mailto = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 px-5 py-3 border-b border-slate-100 bg-slate-50/60">
        <div className="text-sm font-medium text-slate-900">Draft v{draft.version}</div>
        {p.personalisation && <Badge tone={p.personalisation === "person" ? "indigo" : "slate"}>{p.personalisation === "person" ? "about them personally" : "about their company"}</Badge>}
        {p.confidence != null && <Badge tone={p.confidence >= 0.75 ? "emerald" : "amber"}>confidence {fmtPct(p.confidence)}</Badge>}
        {unsupported.length > 0 ? <Badge tone="rose">{unsupported.length} unverified sentence{unsupported.length > 1 ? "s" : ""}</Badge>
          : <Badge tone="emerald">all claims verified</Badge>}
        {isEdited && <Badge>edited</Badge>}
        {p.approved && <Badge tone="emerald">✓ approved</Badge>}
        <span className={`ml-auto text-xs ${isNote && body.length > 300 ? "text-red-600 font-medium" : "text-slate-400"}`}>
          {isNote ? `${body.length} / 300 characters` : `${draft.checks?.word_count ?? "—"} words`}
        </span>
      </div>

      <div className="p-5 space-y-3">
        {!isNote && (
          <div>
            <label className="label">Subject</label>
            <input className="input font-medium" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
        )}
        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="label !mb-0">{isNote ? "Note" : "Body"} {!editing && <span className="font-normal text-slate-400">— hover a sentence to see its source</span>}</label>
            <button className="text-xs text-indigo-600 hover:underline" onClick={async () => {
              if (editing) await p.onSave(body);
              setEditing(!editing);
            }}>{editing ? "Done editing" : "Edit"}</button>
          </div>
          {editing ? (
            <textarea className="input min-h-72 font-[inherit] leading-relaxed" value={body} onChange={(e) => setBody(e.target.value)} onBlur={() => p.onSave(body)} />
          ) : (
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-[15px] leading-relaxed whitespace-pre-wrap">
              {isEdited ? body : annotate(draft.body, claims, p.onHover)}
            </div>
          )}
          {isEdited && !editing && <div className="text-xs text-slate-400 mt-1">Edited text isn't re-checked. Source highlights apply to the original draft.</div>}
        </div>
        {unsupported.length > 0 && (
          <div className="rounded-lg bg-red-50 border border-red-100 p-3 text-sm text-red-800">
            <div className="font-medium">Review before sending. These couldn't be verified against the sources:</div>
            <ul className="list-disc pl-5 mt-1">{unsupported.map((c, i) => <li key={i}>{c.sentence} <span className="text-red-600/70">({c.note})</span></li>)}</ul>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 px-5 py-3 border-t border-slate-100">
        <button className="btn-primary" disabled={p.busy || p.approved} onClick={p.onApprove}>{p.approved ? "✓ Approved" : "Approve"}</button>
        <div className="relative" ref={menuRef}>
          <button className="btn-secondary" disabled={p.busy || alternatives.length === 0} onClick={() => setMenu(!menu)}>Regenerate with hook ▾</button>
          {menu && (
            <div className="absolute z-20 bottom-full mb-2 w-96 card p-2 shadow-lg">
              {alternatives.map((s) => (
                <button key={s.id} className="w-full text-left rounded-md p-2 hover:bg-slate-50" onClick={() => { setMenu(false); p.onRegenerate(s.id); }}>
                  <div className="flex items-center gap-2 text-xs"><span className="font-mono text-slate-400">{s.label}</span><Badge>{s.type.replace("_", " ")}</Badge><span className="ml-auto text-slate-500">{s.total_score?.toFixed(2)}</span></div>
                  <div className="text-sm text-slate-700 mt-0.5 line-clamp-2">{s.claim}</div>
                </button>
              ))}
            </div>
          )}
        </div>
        <button className="btn-ghost" onClick={copy}>{copied ? "Copied ✓" : "Copy"}</button>
        {!isNote && <a className="btn-ghost" href={mailto}>Open in mail app</a>}
        <span className="ml-auto text-xs text-slate-400">Hookline never sends anything: you do.</span>
      </div>
    </div>
  );
}
