"""Page fetcher. Tries Jina Reader (clean text), then falls back to a direct, SSRF-guarded fetch so a
Jina outage or rate limit doesn't break link reading."""
from __future__ import annotations

import asyncio
import html
import ipaddress
import logging
import re
import socket
from urllib.parse import urljoin, urlparse

import httpx

from .config import FETCH_COST_USD, settings
from .context import RunContext

log = logging.getLogger("hookline.fetch")
FETCH_TIMEOUT = 15.0
MAX_CHARS = 6000


async def fetch_text(ctx: RunContext, url: str) -> str | None:
    if ctx.demo:
        ctx.fetch_calls += 1
        await asyncio.sleep(0.1)
        for s in (ctx.fixture or {}).get("sources", []):
            if s["url"].rstrip("/") == url.rstrip("/"):
                return None if s.get("blocked") else s["content"][:MAX_CHARS]
        return None

    ctx.fetch_calls += 1
    ctx.cost_usd += FETCH_COST_USD
    return await _jina(url) or await _direct(url)


async def _jina(url: str) -> str | None:
    headers = {"Accept": "text/plain"}
    if settings.jina_api_key:
        headers["Authorization"] = f"Bearer {settings.jina_api_key}"
    try:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=True) as c:
            r = await c.get(f"https://r.jina.ai/{url}", headers=headers)
            r.raise_for_status()
            return r.text[:MAX_CHARS] or None
    except (httpx.TransportError, httpx.HTTPStatusError) as e:
        log.warning("jina fetch %s failed, falling back to direct fetch: %s", url, str(e)[:200])
        return None


MAX_BYTES = 1_000_000
MAX_REDIRECTS = 3
UA = "Mozilla/5.0 (compatible; HooklineBot/1.0; reads one page the user linked)"


async def _public_host(host: str) -> bool:
    """True only if every address the host resolves to is public (blocks localhost, LAN, cloud metadata)."""
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    except OSError:
        return False
    addrs = {i[4][0] for i in infos}
    return bool(addrs) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addrs)


async def _direct(url: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=False,
                                     headers={"User-Agent": UA, "Accept": "text/html,text/plain"}) as c:
            for _ in range(MAX_REDIRECTS + 1):
                p = urlparse(url)
                if p.scheme not in ("http", "https") or not p.hostname or not await _public_host(p.hostname):
                    return None
                async with c.stream("GET", url) as r:
                    if r.is_redirect and r.headers.get("location"):
                        url = urljoin(url, r.headers["location"])  # re-validated on the next loop
                        continue
                    if r.status_code >= 400 or not r.headers.get("content-type", "").startswith(("text/html", "text/plain")):
                        return None
                    body = b""
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            break
                    return html_to_text(body.decode(r.encoding or "utf-8", "replace"))[:MAX_CHARS] or None
    except (httpx.HTTPError, ValueError) as e:
        log.warning("direct fetch %s failed: %s", url, str(e)[:200])
    return None


def html_to_text(page: str) -> str:
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    page = re.sub(r"<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<(br|p|div|li|h[1-6]|tr|section|article)[^>]*>", "\n", page, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    text = "\n".join(re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return (f"Title: {html.unescape(title.group(1)).strip()}\n\n" if title else "") + text
