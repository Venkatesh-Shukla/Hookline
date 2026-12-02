import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Profile, type PublicConfig } from "../api";
import { useToast } from "../ui";

// Shared with case-study reviewers. Change ACCESS_CODE on Render (and this hint) after the review window.
const REVIEWER_CODE = "zamp2026";

export default function NewRun({ config }: { config: PublicConfig | null }) {
  const nav = useNavigate();
  const toast = useToast();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [domain, setDomain] = useState("");
  const [paste, setPaste] = useState("");
  const [showPaste, setShowPaste] = useState(false);
  const [profileId, setProfileId] = useState<number | "">("");
  const [code, setCode] = useState(() => localStorage.getItem("hookline_access_code") || "");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.profiles().then((p) => {
      setProfiles(p);
      if (p.length) setProfileId(p[0].id);
    }).catch((e) => toast("error", e.message));
  }, [toast]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!profileId) return toast("error", "Pick a sender profile first.");
    setBusy(true);
    try {
      localStorage.setItem("hookline_access_code", code);
      const { run_id } = await api.createRun({
        prospect_name: name, prospect_company: company, prospect_domain: domain || null,
        pasted_context: paste || null, sender_profile_id: profileId, access_code: code || null,
      });
      nav(`/runs/${run_id}`);
    } catch (err: any) {
      toast("error", err.message);
      setBusy(false);
    }
  }

  const selected = profiles?.find((p) => p.id === profileId);

  return (
    <div className="grid lg:grid-cols-[1fr_340px] gap-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Research a prospect</h1>
        <p className="mt-1 text-slate-500 text-sm max-w-xl">
          Hookline searches the public web, picks the most relevant real hook, drafts a short email where every
          fact links to a source, and verifies each claim. You review before anything leaves your hands.
        </p>

        {config?.demo_mode && config.demo_prospects.length > 0 && (
          <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50/60 p-4">
            <div className="text-xs font-semibold text-amber-900 mb-2">Demo prospects (fictional) — click to fill</div>
            <div className="flex flex-wrap gap-2">
              {config.demo_prospects.map((d) => (
                <button key={d.name} type="button" onClick={() => { setName(d.name); setCompany(d.company); }}
                  className="text-left rounded-lg bg-white border border-amber-200 px-3 py-1.5 hover:border-amber-400">
                  <div className="text-sm font-medium text-slate-800">{d.name} · {d.company}</div>
                  <div className="text-xs text-slate-500">{d.scenario}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        <form onSubmit={submit} className="card mt-5 p-6 space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">Prospect name</label>
              <input className="input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Maya Okafor" />
            </div>
            <div>
              <label className="label">Company</label>
              <input className="input" required value={company} onChange={(e) => setCompany(e.target.value)} placeholder="e.g. Lumen Freight" />
            </div>
          </div>
          <div>
            <label className="label">Company domain <span className="text-slate-400 font-normal">(optional, helps disambiguate)</span></label>
            <input className="input" value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="lumenfreight.com" />
          </div>
          <div>
            {!showPaste ? (
              <button type="button" className="text-sm text-indigo-600 hover:underline" onClick={() => setShowPaste(true)}>
                + Paste a LinkedIn post or About section
              </button>
            ) : (
              <>
                <label className="label">Pasted context <span className="text-slate-400 font-normal">(Hookline never scrapes LinkedIn — paste instead)</span></label>
                <textarea className="input min-h-28" value={paste} onChange={(e) => setPaste(e.target.value)}
                  placeholder="Paste a recent post, their About section, or notes from a talk…" />
              </>
            )}
          </div>
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">Sender profile</label>
              {profiles === null ? <div className="skeleton h-9" /> : (
                <select className="input" value={profileId} onChange={(e) => setProfileId(Number(e.target.value))}>
                  {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              )}
            </div>
            {(config?.access_code_required ?? true) && (
              <div>
                <label className="label">Access code</label>
                <input className="input" type="password" value={code} onChange={(e) => setCode(e.target.value)}
                  placeholder={config?.access_code_required ? "Required" : "Not required locally"} />
                {config?.access_code_required && (
                  <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-500">
                    <span>Reviewers: use access code <span className="font-mono font-semibold text-slate-700">{REVIEWER_CODE}</span></span>
                    {code !== REVIEWER_CODE && (
                      <button type="button" className="text-indigo-600 hover:underline" onClick={() => setCode(REVIEWER_CODE)}>Fill it in</button>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
          <div className="flex items-center justify-between pt-2">
            <span className="text-xs text-slate-400">Typical run: about 1 min live · ~3 s in demo mode</span>
            <button className="btn-primary" disabled={busy}>{busy ? "Starting…" : "Research & draft →"}</button>
          </div>
        </form>
      </div>

      <aside className="space-y-4">
        <div className="card p-5">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">Writing as</div>
          {selected ? (
            <div className="mt-2 space-y-2 text-sm">
              <div className="font-medium text-slate-900">{selected.sender_name} <span className="text-slate-500 font-normal">· {selected.sender_role}</span></div>
              <div><span className="text-slate-500">Offer:</span> {selected.offer}</div>
              <div><span className="text-slate-500">Targets:</span> {selected.icp}</div>
              {selected.exclusions && <div><span className="text-slate-500">Never contact:</span> {selected.exclusions}</div>}
            </div>
          ) : <div className="skeleton h-24 mt-2" />}
        </div>
        <div className="card p-5 text-sm text-slate-600 space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">How it works</div>
          {["Resolve identity", "Gather public signals", "Extract verbatim evidence", "Rank & filter sensitive topics",
            "Check fit against your ICP", "Draft ≤120 words", "Verify every claim"].map((s, i) => (
            <div key={s} className="flex gap-2"><span className="text-slate-400 w-4">{i + 1}</span>{s}</div>
          ))}
        </div>
      </aside>
    </div>
  );
}

