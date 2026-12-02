"""Stage 2: parallel searches (news, funding, hiring, launches, person content, social profiles)
+ parallel page fetches.

LinkedIn is never fetched or scraped. LinkedIn results are kept only as the search engine's own
snippet, and used only when the person's name matches."""
from __future__ import annotations

import asyncio
import re
from urllib.parse import urlparse

from ..context import RunContext
from ..db import SessionLocal
from ..fetch import fetch_text
from ..models import Run
from ..search import search
from .base import StageResult

MAX_SOURCES = 14
NO_FETCH_DOMAINS = ("linkedin.com",)  # ToS: use the search snippet only
SOCIAL_DOMAINS = ["x.com", "twitter.com", "github.com", "medium.com", "substack.com", "youtube.com"]

PLATFORMS = [
    ("linkedin", re.compile(r"linkedin\.com/in/[^/?#]+/?$", re.I)),
    ("x", re.compile(r"(?:^|\.)(?:x|twitter)\.com/(?!search|hashtag|i/)[A-Za-z0-9_]+/?$", re.I)),
    ("github", re.compile(r"github\.com/[A-Za-z0-9-]+/?$", re.I)),
    ("substack", re.compile(r"[a-z0-9-]+\.substack\.com/?$", re.I)),
    ("medium", re.compile(r"medium\.com/@[^/]+/?$", re.I)),
    ("youtube", re.compile(r"youtube\.com/(?:@|c/|channel/)[^/]+/?$", re.I)),
]


def name_matches(person: str, *texts: str) -> bool:
    """All of first + last name tokens appear in the title/URL (slugs like maya-okafor count)."""
    toks = [t for t in re.split(r"\s+", person.lower().strip()) if len(t) > 1]
    if not toks:
        return False
    hay = " ".join(texts).lower().replace("-", " ").replace("_", " ")
    hay_compact = hay.replace(" ", "")
    need = [toks[0], toks[-1]]
    return all(t in hay or t in hay_compact for t in need)


def discover_profiles(person: str, hits: list[dict], domain: str | None) -> list[dict]:
    found: dict[str, dict] = {}
    for h in hits:
        url = h.get("url", "")
        bare = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        for platform, pat in PLATFORMS:
            if platform not in found and pat.search(bare) and name_matches(person, h.get("title", ""), url):
                found[platform] = {"platform": platform, "url": url, "title": h.get("title", "")}
    out = list(found.values())
    if domain:
        d = domain.strip().removeprefix("https://").removeprefix("http://").strip("/")
        out.append({"platform": "website", "url": f"https://{d}", "title": d})
    return out


def _is_relevant_linkedin(person: str, h: dict) -> bool:
    return name_matches(person, h.get("title", ""), h.get("url", ""), h.get("content", "")[:200])


async def run(ctx: RunContext) -> StageResult:
    ident = ctx.identity or {}
    person = ctx.prospect_name
    company = ident.get("company_name") or ctx.prospect_company
    queries = [
        (f"{company} news", dict(topic="news", days=180)),
        (f"{company} raises funding round", dict(topic="news", days=365)),
        (f"{company} hiring jobs careers", dict()),
        (f"{company} launches new product", dict(topic="news", days=180)),
        (f'"{person}" {company} interview OR podcast', dict()),
        (f'"{person}" talk OR blog OR post', dict()),
        (f'"{person}" {company} said', dict(topic="news", days=365)),
        (f'"{person}" {company}', dict(include_domains=["linkedin.com"])),
        (f'"{person}"', dict(include_domains=SOCIAL_DOMAINS)),
    ]
    batches = await asyncio.gather(*[search(ctx, q, max_results=5, **kw) for q, kw in queries],
                                   return_exceptions=True)
    all_hits = [r for b in batches if not isinstance(b, Exception) for r in b]
    profiles = discover_profiles(person, all_hits, ident.get("domain") or ctx.prospect_domain)

    seen: set[str] = set()
    hits: list[dict] = []
    for r in all_hits:
        u = urlparse(r.get("url", ""))
        key = (u.netloc.lower().removeprefix("www.") + u.path.rstrip("/")).lower()
        if not r.get("url") or key in seen:
            continue
        if any(d in u.netloc for d in NO_FETCH_DOMAINS) and not _is_relevant_linkedin(person, r):
            continue
        seen.add(key)
        hits.append(r)
    hits.sort(key=lambda r: -(r.get("score") or 0))
    hits = hits[:MAX_SOURCES]

    async def get_text(h: dict) -> str | None:
        if any(d in h["url"] for d in NO_FETCH_DOMAINS):
            return None  # snippet only, never fetched
        return await fetch_text(ctx, h["url"])

    texts = await asyncio.gather(*[get_text(h) for h in hits])
    sources = []
    for h, t in zip(hits, texts):
        snippet_only = any(d in h["url"] for d in NO_FETCH_DOMAINS)
        sources.append({"title": h["title"], "url": h["url"], "published_at": h.get("published_date"),
                        "fetched": t is not None, "snippet_only": snippet_only,
                        "text": t if t else h.get("content", "")})
    if ctx.pasted_context:
        sources.append({"title": "Pasted by user", "url": "pasted by user", "published_at": None,
                        "fetched": True, "snippet_only": False, "text": ctx.pasted_context[:6000]})
    ctx.sources = sources

    # profiles live on the identity so the UI can show them in the prospect brief
    ctx.identity = {**ident, "profiles": profiles}
    with SessionLocal() as s:
        r = s.get(Run, ctx.run_id)
        r.resolved_identity = ctx.identity
        s.commit()

    payload = {"queries": [q for q, _ in queries], "profiles": profiles,
               "sources": [{k: s[k] for k in ("title", "url", "published_at", "fetched", "snippet_only")}
                           for s in sources]}
    n_fetched = sum(s["fetched"] for s in sources)
    socials = ", ".join(p["platform"] for p in profiles if p["platform"] != "website")
    prof_txt = f"; profiles: {socials}" if socials else "; no social profiles found"
    if not sources:
        return StageResult("warn", f"No sources found across {len(queries)} searches{prof_txt}", payload)
    return StageResult("ok", f"{len(sources)} sources from {len(queries)} searches "
                             f"({n_fetched} pages read){prof_txt}", payload)
