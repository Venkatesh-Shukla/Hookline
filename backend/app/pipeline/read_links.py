"""Stage 1: validate the links the user gave, read each page, and keep only pages about this person.

- LinkedIn: must be a linkedin.com/in/<profile> URL. LinkedIn usually blocks logged-out reads; when it
  does, the user is asked to paste the About / Experience text instead (we never work around the block).
- Website / GitHub / blog: read once via Jina Reader. Kept only if the page mentions the person's name,
  so a wrong or unrelated link can't leak someone else's facts into the message.
- Pasted text is always used as a source ("pasted by user").
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

from ..context import RunContext
from ..fetch import fetch_text
from .base import StageResult

MAX_URL = 300
_LINKEDIN = re.compile(r"^https?://([a-z]{2,3}\.)?(www\.)?linkedin\.com/in/[A-Za-z0-9\-_%.]+/?(\?.*)?$", re.I)
_AUTHWALL = ("authwall", "sign in to linkedin", "join linkedin", "join now to see", "agree & join")


def validate_linkedin(url: str) -> str | None:
    """Returns an error message, or None when the URL is a LinkedIn profile link."""
    if len(url) > MAX_URL or not _LINKEDIN.match(url.strip()):
        return "LinkedIn link must look like https://www.linkedin.com/in/their-profile"
    return None


def validate_website(url: str) -> str | None:
    u = url.strip()
    if len(u) > MAX_URL:
        return "Website link is too long."
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        return "Website link must start with http:// or https://"
    host = p.hostname.lower()
    if "linkedin.com" in host:
        return "Put LinkedIn links in the LinkedIn field."
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")) or "." not in host:
        return "Website link must be a public site."
    try:
        if not ipaddress.ip_address(host).is_global:
            return "Website link must be a public site."
    except ValueError:
        pass  # a hostname, not an IP literal
    return None


def name_tokens(name: str) -> list[str]:
    return [t for t in re.findall(r"[^\W\d_]+", name.lower()) if len(t) >= 3]


def mentions_person(text: str, name: str) -> bool:
    low = text.lower()
    return any(t in low for t in name_tokens(name))


def _title(text: str, fallback: str) -> str:
    m = re.search(r"^Title:\s*(.+)$", text, re.M)  # Jina Reader puts "Title: ..." first
    return (m.group(1).strip() if m else fallback)[:200]


async def run(ctx: RunContext) -> StageResult:
    ctx.sources = []
    links: list[dict] = []
    name = ctx.prospect_name

    if ctx.linkedin_url:
        url = ctx.linkedin_url.strip()
        text = await fetch_text(ctx, url)
        low = (text or "").lower()
        if text and len(text) > 300 and mentions_person(text, name) and not any(m in low for m in _AUTHWALL):
            ctx.sources.append({"url": url, "title": _title(text, f"{name} on LinkedIn"), "text": text,
                                "kind": "linkedin"})
            links.append({"url": url, "kind": "linkedin", "status": "used"})
        else:
            links.append({"url": url, "kind": "linkedin", "status": "blocked",
                          "why": "LinkedIn didn't allow the profile to be read without signing in"})

    if ctx.website_url:
        url = ctx.website_url.strip()
        text = await fetch_text(ctx, url)
        if not text:
            links.append({"url": url, "kind": "website", "status": "skipped", "why": "page could not be read"})
        elif not mentions_person(text, name):
            links.append({"url": url, "kind": "website", "status": "skipped",
                          "why": f"page doesn't mention {name}, so it may be the wrong link"})
        else:
            ctx.sources.append({"url": url, "title": _title(text, urlparse(url).hostname or url), "text": text,
                                "kind": "website"})
            links.append({"url": url, "kind": "website", "status": "used"})

    if ctx.pasted_context:
        ctx.sources.append({"url": "pasted by user", "title": "Text pasted by you",
                            "text": ctx.pasted_context[:8000], "kind": "pasted"})
        links.append({"url": "pasted by user", "kind": "pasted", "status": "used"})

    payload = {"links": links}
    used = sum(x["status"] == "used" for x in links)
    blocked_li = any(x["kind"] == "linkedin" and x["status"] == "blocked" for x in links)
    if not ctx.sources:
        why = " ".join(f"The {x['kind']} link was skipped: {x['why']}." for x in links
                       if x["kind"] == "website" and x["status"] != "used")
        hint = (" LinkedIn blocked reading the profile: open it, copy the About and Experience sections, and "
                "paste them in the box." if blocked_li else "")
        return StageResult("fail", "Nothing usable to read", payload, stop_status="insufficient_signal",
                           final_reason=(f"None of the links gave usable information about {name}. {why}{hint} "
                                         "Hookline won't write a personalised message without real facts."))
    problems = [x for x in links if x["status"] != "used"]
    summary = f"Read {used} source{'s' if used != 1 else ''}"
    if problems:
        label = {"linkedin": "LinkedIn", "website": "website"}
        summary += "; " + ", ".join(f"{label.get(x['kind'], x['kind'])} {x['status']}" for x in problems)
        if blocked_li and not ctx.pasted_context:
            summary += ". Tip: paste their LinkedIn About text"
        return StageResult("warn", summary, payload)
    return StageResult("ok", summary, payload)
