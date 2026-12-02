import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type RunDetail, type RunEvent } from "../api";
import StageTimeline from "../components/StageTimeline";
import CandidatePicker from "../components/CandidatePicker";
import DraftEditor from "../components/DraftEditor";
import SignalCard from "../components/SignalCard";
import ProspectBrief from "../components/ProspectBrief";
import { StatusPill, fmtCost, fmtMs, useToast } from "../ui";

const ACTIVE = new Set(["queued", "running"]);

function Outcome({ run }: { run: RunDetail }) {
  const map: Record<string, { title: string; tone: string; next: string }> = {
    insufficient_signal: {
      title: "Not enough real signal to personalise",
      tone: "border-orange-200 bg-orange-50/60",
      next: "Paste a recent LinkedIn post, a talk, or their About section and run again — Hookline would rather stop than invent details.",
    },
    disqualified: {
      title: "Disqualified — no draft written",
      tone: "border-rose-200 bg-rose-50/60",
      next: "This prospect matches your exclusions or sits outside your ICP. If that's wrong, adjust the sender profile and re-run.",
    },
    failed: {
      title: "Run failed",
      tone: "border-red-200 bg-red-50/60",
      next: "A stage errored (details in the timeline). Retry in a moment; if it persists, check API keys and limits.",
    },
  };
  const m = map[run.status];
  if (!m) return null;
  return (
    <div className={`rounded-xl border p-5 ${m.tone}`}>
      <div className="font-medium text-slate-900">{m.title}</div>
      {run.final_reason && <p className="text-sm text-slate-700 mt-1">{run.final_reason}</p>}
      <p className="text-sm text-slate-500 mt-3"><span className="font-medium text-slate-600">Next step:</span> {m.next}</p>
      <Link to="/" className="btn-secondary mt-4">Start a new run</Link>
    </div>
  );
}

export default function RunView() {
  const { id = "" } = useParams();
  const toast = useToast();
  const [run, setRun] = useState<RunDetail | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [hover, setHover] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const esRef = useRef<EventSource | null>(null);

  const refresh = useCallback(async () => {
    try {
      const r = await api.run(id);
      setRun(r);
      setEvents((prev) => (r.events.length >= prev.length ? r.events : prev));
      return r;
    } catch (e: any) {
      toast("error", e.message);
    }
  }, [id, toast]);

  const connect = useCallback(() => {
    esRef.current?.close();
    const es = new EventSource(`/api/runs/${id}/stream`);
    esRef.current = es;
    setStreaming(true);
    es.addEventListener("stage", (m) => {
      const ev: RunEvent = JSON.parse((m as MessageEvent).data);
      setEvents((prev) => (prev.some((x) => x.seq === ev.seq) ? prev : [...prev, ev].sort((a, b) => a.seq - b.seq)));
      if (ev.status !== "running") refresh(); // keep brief / signals filling in live
    });
    es.addEventListener("done", () => {
      es.close();
      setStreaming(false);
      refresh();
    });
    es.onerror = () => { es.close(); setStreaming(false); refresh(); };
  }, [id, refresh]);

  useEffect(() => {
    setEvents([]);
    refresh().then((r) => { if (r) connect(); });
    return () => esRef.current?.close();
  }, [id]);

  async function act(fn: () => Promise<unknown>, okMsg?: string, reconnect = false) {
    setBusy(true);
    try {
      await fn();
      if (okMsg) toast("success", okMsg);
      if (reconnect) { setRun((r) => (r ? { ...r, status: "running" } : r)); connect(); }
      else await refresh();
    } catch (e: any) {
      toast("error", e.message);
    }
    setBusy(false);
  }

  if (!run) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-8 w-72" />
        <div className="card p-6 space-y-4">{[...Array(7)].map((_, i) => <div key={i} className="skeleton h-6" />)}</div>
      </div>
    );
  }

  const draft = run.drafts[run.drafts.length - 1];
  const live = streaming || ACTIVE.has(run.status);
  const resolveEv = [...events].reverse().find((e) => e.stage === "resolve_identity" && e.status === "needs_input");
  const ident = run.resolved_identity && !run.resolved_identity.pending_candidates ? run.resolved_identity : null;
  const usedLabels = new Set((draft?.claims || []).flatMap((c) => c.signal_ids));
  const cited = run.signals.filter((s) => usedLabels.has(s.label));

  return (
    <div>
      <div className="flex flex-wrap items-start gap-4">
        <div>
          <Link to="/dashboard" className="text-xs text-slate-500 hover:text-slate-700">← Dashboard</Link>
          <h1 className="text-2xl font-semibold text-slate-900 mt-1">{run.prospect_name} <span className="text-slate-400 font-normal">· {run.prospect_company}</span></h1>
          {ident && <div className="text-sm text-slate-500 mt-0.5">{ident.title ? `${ident.title}, ` : ""}{ident.company_name}{ident.original_company && ident.original_company !== ident.company_name ? ` (formerly ${ident.original_company})` : ""}</div>}
        </div>
        <div className="ml-auto flex items-center gap-3">
          {!live && <span className="text-xs text-slate-400">replay</span>}
          <StatusPill status={live && run.status !== "needs_input" ? "running" : run.status} />
        </div>
      </div>

      <div className="grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)] gap-6 mt-6">
        <div className="card p-5 self-start">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-4">Pipeline</div>
          <StageTimeline events={events} signals={run.signals} chosenId={run.chosen_signal_id}>
            {{
              resolve_identity: run.status === "needs_input" && resolveEv?.payload?.candidates ? (
                <CandidatePicker candidates={resolveEv.payload.candidates}
                  onPick={(i) => act(() => api.resolve(id, i), undefined, true)} />
              ) : null,
            }}
          </StageTimeline>
          <div className="mt-2 pt-4 border-t border-slate-100 grid grid-cols-4 gap-2 text-xs text-slate-500">
            <div><div className="text-slate-400">Time</div>{fmtMs(run.duration_ms)}</div>
            <div><div className="text-slate-400">Tokens</div>{(run.llm_tokens_in + run.llm_tokens_out).toLocaleString()}</div>
            <div><div className="text-slate-400">Searches / fetches</div>{run.search_calls} / {run.fetch_calls}</div>
            <div><div className="text-slate-400">Est. cost</div>{fmtCost(run.est_cost_usd)}</div>
          </div>
        </div>

        <div className="space-y-4">
          {ident && <ProspectBrief name={run.prospect_name} identity={ident} signals={run.signals} />}
          {live && !draft && run.status !== "needs_input" && (
            <div className="card p-6">
              <div className="text-sm text-slate-500 mb-4">Researching… the draft appears here once every claim is checked.</div>
              <div className="space-y-2"><div className="skeleton h-5 w-2/3" /><div className="skeleton h-4" /><div className="skeleton h-4" /><div className="skeleton h-4 w-5/6" /></div>
            </div>
          )}
          {run.status === "needs_input" && (
            <div className="card p-6 text-sm text-slate-600">Paused — choose the right person in the timeline to continue.</div>
          )}
          {draft && (run.status === "drafted" || run.status === "approved" || (live && draft)) && (
            <div className={live ? "opacity-60 pointer-events-none" : ""}>
              <DraftEditor draft={draft} signals={run.signals} personalisation={run.personalisation_level}
                confidence={run.confidence} approved={run.status === "approved"} busy={busy || live}
                onHover={setHover}
                onSave={async (b) => { try { await api.patchDraft(id, b); } catch (e: any) { toast("error", e.message); } }}
                onApprove={() => act(() => api.approve(id), "Approved — copy it into your mail client when ready")}
                onRegenerate={(sid) => act(() => api.regenerate(id, sid), "Regenerating with the new hook…", true)} />
            </div>
          )}
          {!live && <Outcome run={run} />}
          {cited.length > 0 && (run.status === "drafted" || run.status === "approved") && (
            <div className="card p-5">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3">Sources cited in this draft</div>
              <div className="space-y-2">
                {cited.map((s) => <SignalCard key={s.id} s={s} highlight={hover.includes(s.label)} chosen={s.id === draft?.hook_signal_id} />)}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
