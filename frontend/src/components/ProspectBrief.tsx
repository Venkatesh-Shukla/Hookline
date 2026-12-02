import type { Signal } from "../api";
import { hostOf } from "../ui";

export interface SocialProfile {
  platform: string;
  url: string;
  title: string;
}

const PLATFORM: Record<string, { label: string; cls: string }> = {
  linkedin: { label: "LinkedIn", cls: "bg-sky-50 text-sky-700 border-sky-200" },
  x: { label: "X", cls: "bg-slate-900 text-white border-slate-900" },
  github: { label: "GitHub", cls: "bg-slate-100 text-slate-800 border-slate-300" },
  substack: { label: "Substack", cls: "bg-orange-50 text-orange-700 border-orange-200" },
  medium: { label: "Medium", cls: "bg-slate-50 text-slate-700 border-slate-200" },
  youtube: { label: "YouTube", cls: "bg-red-50 text-red-700 border-red-200" },
  website: { label: "Website", cls: "bg-indigo-50 text-indigo-700 border-indigo-200" },
};

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

export default function ProspectBrief({ name, identity, signals }: { name: string; identity: any; signals: Signal[] }) {
  if (!identity) return null;
  const profiles: SocialProfile[] = identity.profiles || [];
  const usable = signals.filter((s) => !s.excluded_reason);
  const interests = usable.filter((s) => s.type === "interest");
  const activity = usable
    .filter((s) => s.about === "person" && s.type !== "interest")
    .sort((a, b) => (b.total_score || 0) - (a.total_score || 0))
    .slice(0, 3);
  const moved = identity.original_company && identity.original_company !== identity.company_name;

  return (
    <div className="card p-5">
      <div className="flex items-start gap-4">
        <div className="h-12 w-12 rounded-full bg-indigo-100 text-indigo-700 grid place-items-center font-semibold shrink-0">{initials(name)}</div>
        <div className="min-w-0">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">Prospect brief</div>
          <div className="font-semibold text-slate-900">{identity.full_name || name}</div>
          <div className="text-sm text-slate-600">
            {identity.title ? `${identity.title} · ` : ""}{identity.company_name}
            {moved && <span className="ml-1 text-amber-700">(recently moved from {identity.original_company})</span>}
          </div>
          {identity.person_summary && <p className="text-sm text-slate-500 mt-1">{identity.person_summary}</p>}
        </div>
      </div>

      <div className="mt-4">
        <div className="text-xs font-medium text-slate-500 mb-1.5">Public profiles</div>
        {profiles.length ? (
          <div className="flex flex-wrap gap-2">
            {profiles.map((p) => {
              const st = PLATFORM[p.platform] || PLATFORM.website;
              return (
                <a key={p.url} href={p.url} target="_blank" rel="noreferrer" title={p.title || p.url}
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs font-medium hover:opacity-80 ${st.cls}`}>
                  {st.label} <span className="opacity-60 font-normal">{p.platform === "website" ? hostOf(p.url) : "↗"}</span>
                </a>
              );
            })}
          </div>
        ) : (
          <div className="text-xs text-slate-400">No public profiles matched this name. Paste their LinkedIn About to add context.</div>
        )}
        <div className="text-[11px] text-slate-400 mt-1">LinkedIn is never scraped; only search-engine snippets are used.</div>
      </div>

      <div className="mt-4">
        <div className="text-xs font-medium text-slate-500 mb-1.5">Talks / writes about</div>
        {interests.length ? (
          <div className="flex flex-wrap gap-2">
            {interests.map((s) => (
              <a key={s.id} href={s.source_url.startsWith("http") ? s.source_url : undefined} target="_blank" rel="noreferrer"
                title={`"${s.evidence_snippet}" — ${s.source_title || s.source_url}`}
                className="rounded-full bg-indigo-50 text-indigo-800 px-3 py-1 text-xs hover:bg-indigo-100 cursor-help">
                {s.claim}
              </a>
            ))}
          </div>
        ) : <div className="text-xs text-slate-400">No recurring topics found in public sources.</div>}
      </div>

      {activity.length > 0 && (
        <div className="mt-4">
          <div className="text-xs font-medium text-slate-500 mb-1.5">Recent activity</div>
          <ul className="space-y-1.5">
            {activity.map((s) => (
              <li key={s.id} className="text-sm text-slate-700 flex gap-2">
                <span className="text-slate-300">•</span>
                <span>{s.claim}{" "}
                  {s.source_url.startsWith("http") && <a href={s.source_url} target="_blank" rel="noreferrer" className="text-xs text-indigo-600 hover:underline">{hostOf(s.source_url)}</a>}
                  {s.published_at && <span className="text-xs text-slate-400"> · {s.published_at}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
