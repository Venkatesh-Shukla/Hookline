"""Tavily search wrapper with a 24h DB cache. Demo mode serves fixture sources."""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import logging

import httpx

from .config import SEARCH_COST_USD, settings
from .context import RunContext
from .db import SessionLocal
from .models import SearchCache, utcnow

log = logging.getLogger("hookline.search")
SEARCH_TIMEOUT = 15.0
CACHE_TTL = dt.timedelta(hours=24)


def normalise_date(raw: str | None) -> str | None:
    """Tavily returns RFC 2822 ('Thu, 30 Apr 2026 10:00:00 GMT') or ISO dates; store YYYY-MM-DD."""
    if not raw:
        return None
    raw = raw.strip()
    try:
        return dt.date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(raw).date().isoformat()
    except (TypeError, ValueError, IndexError):
        pass
    for fmt in ("%a, %d %b %Y", "%d %b %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _fixture_results(ctx: RunContext) -> list[dict]:
    today = dt.date.today()
    out = []
    for s in (ctx.fixture or {}).get("sources", []):
        pub = None
        if s.get("days_ago") is not None:
            pub = (today - dt.timedelta(days=int(s["days_ago"]))).isoformat()
        out.append({"title": s["title"], "url": s["url"], "content": s["content"][:400],
                    "published_date": pub, "score": s.get("score", 0.5)})
    return out


async def search(ctx: RunContext, query: str, *, max_results: int = 5, topic: str = "general",
                 days: int | None = None, include_domains: list[str] | None = None) -> list[dict]:
    """Returns [{title, url, content, published_date, score}]."""
    if settings.demo_mode:
        ctx.search_calls += 1
        await asyncio.sleep(0.15)  # make the live timeline feel real in demos
        return _fixture_results(ctx)

    if not settings.tavily_api_key:
        raise RuntimeError("TAVILY_API_KEY is not set")
    params: dict = {"query": query, "max_results": max_results, "topic": topic, "search_depth": "basic"}
    if days and topic == "news":
        params["days"] = days
    if include_domains:
        params["include_domains"] = include_domains
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()

    with SessionLocal() as s:
        hit = s.get(SearchCache, key)
        if hit and utcnow() - hit.created_at < CACHE_TTL:
            return hit.results

    ctx.search_calls += 1
    ctx.cost_usd += SEARCH_COST_USD
    data = None
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=SEARCH_TIMEOUT) as c:
                r = await c.post("https://api.tavily.com/search", json=params,
                                 headers={"Authorization": f"Bearer {settings.tavily_api_key}"})
                r.raise_for_status()
                data = r.json()
            break
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            log.warning("search failed (%s): %s", attempt + 1, e)
            if attempt == 1:
                return []
            rate_limited = isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 429
            await asyncio.sleep(6 if rate_limited else 1.5)

    results = [{"title": x.get("title", ""), "url": x.get("url", ""), "content": x.get("content", ""),
                "published_date": normalise_date(x.get("published_date")),
                "score": x.get("score", 0)} for x in (data or {}).get("results", [])]
    with SessionLocal() as s:
        s.merge(SearchCache(key=key, results=results, created_at=utcnow()))
        s.commit()
    return results
