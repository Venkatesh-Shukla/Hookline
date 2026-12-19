import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type Example, type MessageType, type PublicConfig } from "../api";
import { useToast } from "../ui";

const PRESETS = [
  {
    label: "I'm a student looking for an internship",
    sender_name: "Ria Sharma",
    sender_context: "CS undergraduate. Built a Python ETL pipeline that processes 2M rows a day for a campus research lab; comfortable with FastAPI, Postgres and React.",
    goal: "Ask about a summer backend internship",
  },
  {
    label: "I'm selling a product",
    sender_name: "Jordan Lee",
    sender_context: "Account Executive at Fieldnote. Fieldnote records sales and operations calls, writes CRM-ready notes, and flags follow-ups automatically.",
    goal: "Book a 15-minute intro call",
  },
];

const SENDER_KEY = "hookline_sender";
type Sender = { sender_name: string; sender_context: string; goal: string };
const loadSender = (): Sender => {
  try { return { sender_name: "", sender_context: "", goal: "", ...JSON.parse(localStorage.getItem(SENDER_KEY) || "{}") }; }
  catch { return { sender_name: "", sender_context: "", goal: "" }; }
};

const STEPS = [
  ["Read links", "Checks each link and keeps a page only if it mentions the person"],
  ["Extract facts", "Every quote must appear word for word in the page"],
  ["Pick a hook", "Skips sensitive topics such as layoffs, lawsuits and health"],
  ["Draft", "An email (120 words max) or a LinkedIn note (300 characters max)"],
  ["Verify", "Checks every claim against its source and rewrites once if one fails"],
];

export default function NewRun({ config }: { config: PublicConfig | null }) {
  const nav = useNavigate();
  const toast = useToast();
  const [params] = useSearchParams();
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [linkedin, setLinkedin] = useState("");
  const [website, setWebsite] = useState("");
  const [paste, setPaste] = useState("");
  const [showPaste, setShowPaste] = useState(false);
  const [sender, setSender] = useState<Sender>(loadSender);
  const [type, setType] = useState<MessageType>("email");
  const [busy, setBusy] = useState(false);

  function fillExample(e: Example) {
    setName(e.name); setCompany(e.company); setLinkedin(e.linkedin_url); setWebsite(e.website_url);
    setPaste(e.paste); setShowPaste(!!e.paste); setType(e.message_type);
    setSender({ sender_name: e.sender_name, sender_context: e.sender_context, goal: e.goal });
  }

  // /app?example=<key> (from the landing page) pre-fills that example
  useEffect(() => {
    const ex = config?.examples.find((x) => x.key === params.get("example"));
    if (ex) fillExample(ex);
  }, [config, params]);

  const isExample = !!config?.examples.some(
    (e) => e.name.toLowerCase() === name.trim().toLowerCase() &&
      [e.linkedin_url, e.website_url].some((u) => u && [linkedin.trim(), website.trim()].includes(u)),
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!linkedin.trim() && !website.trim() && !paste.trim()) {
      return toast("error", "Add a LinkedIn link, a website link, or paste some text about them.");
    }
    setBusy(true);
    try {
      if (!isExample) localStorage.setItem(SENDER_KEY, JSON.stringify(sender));
      const { run_id } = await api.createRun({
        prospect_name: name, prospect_company: company || null, linkedin_url: linkedin || null,
        website_url: website || null, pasted_context: paste || null, message_type: type, ...sender,
      });
      nav(`/runs/${run_id}`);
    } catch (err: any) {
      toast("error", err.message);
      setBusy(false);
    }
  }

  const set = (k: keyof Sender) => (e: { target: { value: string } }) => setSender({ ...sender, [k]: e.target.value });

  return (
    <div className="grid lg:grid-cols-[1fr_320px] gap-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Write a personalised message</h1>
        <p className="mt-1 text-slate-500 text-sm max-w-xl">
          Paste someone's LinkedIn or website link. Hookline reads it, picks a real detail to open with, and writes
          an email or LinkedIn note where every claim links back to its source.
        </p>

        {config && config.examples.length > 0 && (
          <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50/60 p-4">
            <div className="text-xs font-semibold text-amber-900">New here? Try an example (fictional people, instant, free)</div>
            <div className="mt-2.5 grid sm:grid-cols-3 gap-2">
              {config.examples.map((ex) => (
                <button key={ex.key} type="button" onClick={() => fillExample(ex)}
                  className="text-left rounded-lg bg-white border border-amber-200 px-3 py-2 hover:border-amber-400">
                  <div className="text-sm font-medium text-slate-800">{ex.name}</div>
                  <div className="text-xs text-slate-500 line-clamp-2">{ex.scenario}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        <form onSubmit={submit} className="card mt-5 p-6 space-y-6">
          <section className="space-y-4">
            <div className="text-sm font-semibold text-slate-900">1 · Who are you writing to?</div>
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="label">Their name</label>
                <input className="input" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Jane Doe" />
              </div>
              <div>
                <label className="label">Company <span className="text-slate-400 font-normal">(optional)</span></label>
                <input className="input" maxLength={200} value={company} onChange={(e) => setCompany(e.target.value)} placeholder="e.g. Acme" />
              </div>
            </div>
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="label">LinkedIn profile link</label>
                <input className="input" type="url" maxLength={300} value={linkedin} onChange={(e) => setLinkedin(e.target.value)} placeholder="https://www.linkedin.com/in/…" />
              </div>
              <div>
                <label className="label">Website, GitHub or blog link</label>
                <input className="input" type="url" maxLength={300} value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://…" />
              </div>
            </div>
            {!showPaste ? (
              <button type="button" className="text-sm text-indigo-600 hover:underline" onClick={() => setShowPaste(true)}>
                + Paste their LinkedIn About section or a recent post (recommended)
              </button>
            ) : (
              <div>
                <label className="label">Pasted text <span className="text-slate-400 font-normal">(LinkedIn often blocks automatic reading, so pasting gives the best results)</span></label>
                <textarea className="input min-h-24" maxLength={8000} value={paste} onChange={(e) => setPaste(e.target.value)}
                  placeholder="Paste their About section, experience, or a recent post…" />
              </div>
            )}
          </section>

          <section className="space-y-4 border-t border-slate-100 pt-5">
            <div className="flex flex-wrap items-center gap-2">
              <div className="text-sm font-semibold text-slate-900 mr-2">2 · About you</div>
              {PRESETS.map((p) => (
                <button key={p.label} type="button" onClick={() => setSender({ sender_name: p.sender_name, sender_context: p.sender_context, goal: p.goal })}
                  className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs text-slate-600 hover:border-indigo-300 hover:text-indigo-700">
                  {p.label}
                </button>
              ))}
            </div>
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="label">Your name <span className="text-slate-400 font-normal">(used to sign off)</span></label>
                <input className="input" required maxLength={120} value={sender.sender_name} onChange={set("sender_name")} />
              </div>
              <div>
                <label className="label">What do you want from this message?</label>
                <input className="input" required maxLength={500} value={sender.goal} onChange={set("goal")} placeholder="e.g. Ask about a backend internship" />
              </div>
            </div>
            <div>
              <label className="label">Who you are and what you offer</label>
              <textarea className="input min-h-20" required maxLength={2000} value={sender.sender_context} onChange={set("sender_context")}
                placeholder="e.g. Final-year CS student. Built a FastAPI + React app that… / Founder of X, which helps teams…" />
            </div>
            <div>
              <label className="label">Format</label>
              <div className="inline-flex rounded-lg border border-slate-300 p-0.5">
                {([["email", "Email"], ["linkedin", "LinkedIn note"]] as const).map(([v, l]) => (
                  <button key={v} type="button" onClick={() => setType(v)}
                    className={`px-3 py-1.5 text-sm rounded-md ${type === v ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-50"}`}>{l}</button>
                ))}
              </div>
            </div>
          </section>

          <div className="flex items-center justify-between border-t border-slate-100 pt-5">
            <span className="text-xs text-slate-400">
              {isExample ? "Example: ready in about 3 s" : `Real links: about 30–60 s · ${config?.live_runs_per_day ?? 5} free runs per day`}
            </span>
            <button className="btn-primary" disabled={busy}>{busy ? "Starting…" : "Write my message →"}</button>
          </div>
        </form>
      </div>

      <aside className="space-y-4">
        <div className="card p-5 text-sm text-slate-600 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">How it works</div>
          {STEPS.map(([t, d], i) => (
            <div key={t} className="flex gap-3">
              <span className="h-5 w-5 rounded-full bg-indigo-50 text-indigo-700 text-xs grid place-items-center font-semibold shrink-0">{i + 1}</span>
              <div><div className="font-medium text-slate-800">{t}</div><div className="text-xs text-slate-500">{d}</div></div>
            </div>
          ))}
        </div>
        <div className="card p-5 text-sm text-slate-600 space-y-1.5">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">What it won't do</div>
          <div>✕ Invent details it can't source</div>
          <div>✕ Use a link that isn't about the person</div>
          <div>✕ Send anything: you copy the message and send it yourself</div>
        </div>
      </aside>
    </div>
  );
}
