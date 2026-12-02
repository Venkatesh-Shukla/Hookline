"""Jina Reader page fetcher: GET https://r.jina.ai/<url> returns clean text."""
from __future__ import annotations

import asyncio
import logging

import httpx

from .config import FETCH_COST_USD, settings
from .context import RunContext

log = logging.getLogger("hookline.fetch")
FETCH_TIMEOUT = 15.0
MAX_CHARS = 6000


async def fetch_text(ctx: RunContext, url: str) -> str | None:
    if settings.demo_mode:
        ctx.fetch_calls += 1
        await asyncio.sleep(0.1)
        for s in (ctx.fixture or {}).get("sources", []):
            if s["url"] == url:
                return s["content"][:MAX_CHARS]
        return None

    ctx.fetch_calls += 1
    ctx.cost_usd += FETCH_COST_USD
    headers = {"Accept": "text/plain"}
    if settings.jina_api_key:
        headers["Authorization"] = f"Bearer {settings.jina_api_key}"
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=True) as c:
                r = await c.get(f"https://r.jina.ai/{url}", headers=headers)
                r.raise_for_status()
                return r.text[:MAX_CHARS]
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            log.warning("fetch %s failed (%s): %s", url, attempt + 1, e)
            if attempt == 1:
                return None
            await asyncio.sleep(1.0)
    return None
