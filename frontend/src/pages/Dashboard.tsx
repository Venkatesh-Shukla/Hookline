import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Run, type Stats } from "../api";
import { Badge, StatusPill, fmtDate, fmtMs, fmtPct, useToast } from "../ui";

const STATUSES = ["", "drafted", "approved", "insufficient_signal", "failed", "running"];

function Tile({ label, value, sub }: { label: string; value: string | number | null; sub?: string }) {
  return (
    <div className="card p-4">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      {value === null ? <div className="skeleton h-7 w-16 mt-1.5" /> : <div className="text-2xl font-semibold text-slate-900 mt-1">{value}</div>}
      {sub && <div className="text-xs text-slate-400 mt-0.5">{sub}</div>}
    </div>
  );
}

export default function Dashboard() {
  const nav = useNavigate();
  const toast = useToast();
  const [stats, setStats] = useState<Stats | null>(null);
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => { api.stats().then(setStats).catch((e) => toast("error", e.message)); }, [toast]);
  useEffect(() => {
    const t = setTimeout(() => api.runs({ status, q }).then(setRuns).catch((e) => toast("error", e.message)), 200);
    return () => clearTimeout(t);
  }, [status, q, toast]);

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900">History</h1>
      <p className="text-sm text-slate-500 mt-1">Your messages and the built-in examples. Nobody else's runs are shown here.</p>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-5">
        <Tile label="Messages written (all users)" value={stats ? stats.total_runs : null} />
        <Tile label="Got a draft" value={stats ? fmtPct(stats.drafted_pct) : null} sub="the rest refused for lack of real facts" />
        <Tile label="Approved" value={stats ? fmtPct(stats.approval_rate) : null} sub={stats ? `edited before approval: ${fmtPct(stats.edit_rate)}` : undefined} />
        <Tile label="Avg time" value={stats ? fmtMs(stats.avg_duration_ms) : null} />
      </div>

      <div className="card mt-6">
        <div className="flex flex-wrap items-center gap-3 p-4 border-b border-slate-100">
          <input className="input max-w-xs" placeholder="Search name or company…" value={q} onChange={(e) => setQ(e.target.value)} />
          <select className="input max-w-[200px]" value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s ? s.replace("_", " ") : "All statuses"}</option>)}
          </select>
          <span className="ml-auto text-xs text-slate-400">{runs ? `${runs.length} messages` : ""}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-slate-500 text-left">
              <tr className="border-b border-slate-100">
                {["To", "Company", "Format", "Status", "Hook", "Confidence", "Time", "Created"].map((h) => (
                  <th key={h} className="px-4 py-2.5 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runs === null && [0, 1, 2].map((i) => (
                <tr key={i}><td colSpan={8} className="px-4 py-3"><div className="skeleton h-5" /></td></tr>
              ))}
              {runs?.length === 0 && (
                <tr><td colSpan={8} className="px-4 py-12 text-center text-slate-500">
                  Nothing yet. <Link to="/app" className="text-indigo-600 hover:underline">Write your first message →</Link>
                </td></tr>
              )}
              {runs?.map((r) => (
                <tr key={r.id} onClick={() => nav(`/runs/${r.id}`)} className="border-b border-slate-50 hover:bg-slate-50 cursor-pointer">
                  <td className="px-4 py-3 font-medium text-slate-900">{r.prospect_name}{r.is_demo && <span className="ml-2"><Badge tone="amber">example</Badge></span>}</td>
                  <td className="px-4 py-3 text-slate-600">{r.prospect_company || "—"}</td>
                  <td className="px-4 py-3 text-slate-600">{r.message_type === "linkedin" ? "LinkedIn note" : "Email"}</td>
                  <td className="px-4 py-3"><StatusPill status={r.status} /></td>
                  <td className="px-4 py-3 text-slate-600">{r.hook_type?.replace("_", " ") || "—"}</td>
                  <td className="px-4 py-3 text-slate-600">{r.confidence != null ? fmtPct(r.confidence) : "—"}</td>
                  <td className="px-4 py-3 text-slate-600">{fmtMs(r.duration_ms)}</td>
                  <td className="px-4 py-3 text-slate-500">{fmtDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
