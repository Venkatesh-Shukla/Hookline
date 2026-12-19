import { Link } from "react-router-dom";
import type { PublicConfig } from "../api";
import { SITE } from "../site";

const STEPS = [
  ["Paste a link", "Their LinkedIn profile, personal website, GitHub or blog. Or paste their LinkedIn About text."],
  ["It reads the page", "Each link is checked. A page is used only if it actually mentions the person, so a wrong link is ignored."],
  ["It picks a real hook", "Facts are extracted with word-for-word quotes, and sensitive topics like layoffs, lawsuits and health are filtered out."],
  ["It writes, then fact-checks", "An email or a LinkedIn note. Every claim is checked against its source; if one fails, the message is rewritten."],
];

const PROMISES = [
  ["No made-up details", "If there's nothing real to say, Hookline tells you so instead of writing a generic or invented message."],
  ["Every claim has a source", "Hover any sentence to see the exact quote it came from. Unverifiable sentences are underlined in red."],
  ["Wrong links are ignored", "A page that doesn't mention the person is never used, so facts about the wrong person can't slip in."],
  ["You stay in control", "It only drafts. You edit, copy and send the message yourself."],
];

const STACK = ["Python", "FastAPI", "SQLAlchemy", "Postgres", "React 19", "TypeScript", "Tailwind CSS",
  "Server-Sent Events", "Gemini / Claude / OpenAI", "Jina Reader", "Docker", "Render"];

function Cite({ n }: { n: string }) {
  return <sup className="ml-0.5 rounded bg-indigo-50 px-1 text-[10px] font-semibold text-indigo-700">{n}</sup>;
}

// Mirrors the real output of the "Daniel Brooks" built-in example.
function NoteMock() {
  return (
    <div className="card p-5 text-left shadow-lg shadow-indigo-100/60">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-slate-500">LinkedIn note · to Daniel Brooks</span>
        <span className="rounded-full bg-emerald-50 text-emerald-700 px-2 py-0.5 font-medium">All claims verified</span>
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-700">
        Hi Daniel, I read your post on DockPilot cutting gate wait times from 90 minutes to 25<Cite n="S2" />.
        I'm a CS student who built a Python ETL pipeline for a campus lab, and scheduling problems like this are
        what I want to work on. Is the DockPilot team open to a backend intern this summer?
      </p>
      <p className="mt-2 text-sm text-slate-700">Ria Sharma</p>
      <div className="mt-4 space-y-1.5 text-xs border-t border-slate-100 pt-3">
        <div className="flex gap-2"><span className="text-emerald-600">✓</span><span className="text-slate-600">“90 minutes to 25” found word for word on his website</span></div>
        <div className="flex gap-2"><span className="text-amber-600">⊘</span><span className="text-slate-600">Layoffs and a lawsuit on the same page: excluded as sensitive</span></div>
        <div className="flex gap-2"><span className="text-slate-400">–</span><span className="text-slate-500">LinkedIn blocked reading, so his website was used instead</span></div>
      </div>
    </div>
  );
}

export default function Landing({ config }: { config: PublicConfig | null }) {
  const examples = config?.examples ?? [];
  return (
    <div className="bg-white">
      <section className="border-b border-slate-100 bg-gradient-to-b from-indigo-50/60 to-white">
        <div className="max-w-6xl mx-auto px-6 py-16 lg:py-24 grid lg:grid-cols-2 gap-12 items-center">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white px-3 py-1 text-xs font-medium text-indigo-700">
              AI writing assistant · full-stack project
            </span>
            <h1 className="mt-5 text-4xl lg:text-5xl font-semibold tracking-tight text-slate-900 leading-tight">
              Personalised outreach that <span className="text-indigo-600">never makes things up</span>.
            </h1>
            <p className="mt-5 text-lg text-slate-600 max-w-xl">
              Paste someone's LinkedIn or website link and say what you want. Hookline reads the page, finds a
              real detail to open with, and writes a short cold email or LinkedIn note. Every claim is checked
              against its source before you see it.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/app" className="btn-primary !px-5 !py-2.5 !text-base">Try it free →</Link>
              {examples[0] && <Link to={`/app?example=${examples[0].key}`} className="btn-secondary !px-5 !py-2.5 !text-base">See an example</Link>}
              {SITE.githubUrl && <a href={SITE.githubUrl} target="_blank" rel="noreferrer" className="btn-secondary !px-5 !py-2.5 !text-base">View source</a>}
            </div>
            <p className="mt-4 text-xs text-slate-500">No sign-up. The built-in examples run instantly.</p>
          </div>
          <NoteMock />
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-6 py-16">
        <h2 className="text-2xl font-semibold text-slate-900">How it works</h2>
        <ol className="mt-8 grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {STEPS.map(([t, d], i) => (
            <li key={t} className="card p-5">
              <div className="flex items-center gap-2">
                <span className="h-6 w-6 rounded-full bg-indigo-600 text-white text-xs grid place-items-center font-semibold">{i + 1}</span>
                <span className="font-medium text-slate-900">{t}</span>
              </div>
              <div className="mt-2 text-sm text-slate-600">{d}</div>
            </li>
          ))}
        </ol>
      </section>

      <section className="bg-slate-50 border-y border-slate-100">
        <div className="max-w-6xl mx-auto px-6 py-16">
          <h2 className="text-2xl font-semibold text-slate-900">Why it's different</h2>
          <p className="mt-3 text-slate-600 max-w-3xl">
            Most AI outreach tools happily invent a podcast you never did, or bring up your company's layoffs.
            Hookline's safeguards are enforced in code, not just requested in a prompt.
          </p>
          <div className="mt-8 grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {PROMISES.map(([t, d]) => (
              <div key={t} className="card p-5">
                <div className="font-medium text-slate-900">{t}</div>
                <div className="mt-1.5 text-sm text-slate-600">{d}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {examples.length > 0 && (
        <section className="max-w-6xl mx-auto px-6 py-16">
          <h2 className="text-2xl font-semibold text-slate-900">Try a built-in example</h2>
          <p className="mt-3 text-slate-600 max-w-3xl">
            Fictional people, each showing a different situation. They run instantly, and every check runs for real.
          </p>
          <div className="mt-8 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {examples.map((e) => (
              <Link key={e.key} to={`/app?example=${e.key}`} className="card p-5 hover:border-indigo-300 hover:shadow-md transition group">
                <div className="font-medium text-slate-900">{e.name} <span className="text-slate-400 font-normal">· {e.message_type === "linkedin" ? "LinkedIn note" : "email"}</span></div>
                <div className="mt-1.5 text-sm text-slate-600">{e.scenario}</div>
                <div className="mt-3 text-sm font-medium text-indigo-600 group-hover:underline">Run it →</div>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section className="bg-slate-50 border-t border-slate-100">
        <div className="max-w-6xl mx-auto px-6 py-16">
          <h2 className="text-2xl font-semibold text-slate-900">Under the hood</h2>
          <div className="mt-6 flex flex-wrap gap-2">
            {STACK.map((s) => <span key={s} className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700">{s}</span>)}
          </div>
          <ul className="mt-8 grid md:grid-cols-2 gap-x-10 gap-y-2 text-sm text-slate-600 list-disc pl-5">
            <li>A 5-step AI pipeline running as a background task, streaming each step live to the browser</li>
            <li>Every AI reply is validated against a schema and retried once if it's malformed</li>
            <li>Code-side checks: word-for-word quotes, numbers must appear in the source, length limits, spam phrases</li>
            <li>Link validation, name matching, per-visitor and global daily limits for a safe public demo</li>
            <li>Works with Gemini, Claude or OpenAI through one small wrapper</li>
            <li>Unit tests, plus a CLI that runs every built-in example against its expected outcome</li>
          </ul>
        </div>
      </section>

      <footer className="border-t border-slate-200">
        <div className="max-w-6xl mx-auto px-6 py-8 flex flex-wrap items-center gap-4 text-sm text-slate-500">
          <span>
            Hookline{SITE.authorName && <> · built by {SITE.authorUrl
              ? <a className="text-slate-700 hover:underline" href={SITE.authorUrl} target="_blank" rel="noreferrer">{SITE.authorName}</a>
              : SITE.authorName}</>}
          </span>
          <span className="ml-auto">Drafts only: it never sends anything.</span>
        </div>
      </footer>
    </div>
  );
}
