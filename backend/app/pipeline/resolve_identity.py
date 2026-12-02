"""Stage 1: figure out exactly who the prospect is (and whether they changed jobs)."""
from __future__ import annotations

import asyncio
from urllib.parse import urlparse

from ..context import RunContext
from ..db import SessionLocal
from ..llm import complete_json
from ..models import Run
from ..schemas import Candidate, ResolveOut
from ..search import search
from .base import StageResult


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def calibrated_confidence(c: Candidate, domain_hint: str | None) -> float:
    """Don't trust the model's number alone: a match backed by fewer than two independent sites
    (and not confirmed by the domain the user typed) is capped at 0.6."""
    hosts = {_host(u) for u in c.evidence_urls if u.startswith("http")}
    hint = (domain_hint or "").lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").strip("/")
    confirmed = bool(hint) and (hint in (c.domain or "").lower() or any(hint in h for h in hosts))
    if len(hosts) < 2 and not confirmed:
        return min(c.confidence, 0.6)
    return c.confidence


def identity_from_candidate(c: Candidate | dict, typed_company: str) -> dict:
    c = c if isinstance(c, dict) else c.model_dump()
    ident = dict(c)
    ident["original_company"] = typed_company
    if c.get("left_company") and c.get("current_company"):
        ident["company_name"] = c["current_company"]
    return ident


def save_identity(run_id: str, identity: dict) -> None:
    with SessionLocal() as s:
        run = s.get(Run, run_id)
        run.resolved_identity = identity
        s.commit()


async def run(ctx: RunContext) -> StageResult:
    name, company = ctx.prospect_name, ctx.prospect_company
    queries = [f'"{name}" "{company}"', f'"{company}" official site', f'"{company}" company founders team']
    if ctx.prospect_domain:
        queries.append(f'"{name}" {ctx.prospect_domain}')
    batches = await asyncio.gather(*[search(ctx, q, max_results=6) for q in queries])
    seen, results = set(), []
    for r in (x for b in batches for x in b):
        if r["url"] not in seen:
            seen.add(r["url"])
            results.append({"title": r["title"], "url": r["url"], "snippet": r["content"][:500]})

    out = await complete_json(ctx, "resolve_identity", {
        "name": name, "company": company, "domain": ctx.prospect_domain or "(none)",
        "pasted_context": ctx.pasted_context or "(none)", "results": results,
    }, ResolveOut)

    for c in out.candidates:
        c.confidence = calibrated_confidence(c, ctx.prospect_domain)
    cands = sorted(out.candidates, key=lambda c: -c.confidence)
    if not cands:
        return StageResult("fail", f"No public trace of {name} at {company}", {"searched": queries},
                           stop_status="insufficient_signal",
                           final_reason=(f"Searched {len(queries)} queries and found nothing that matches "
                                         f"{name} at {company}. Check the spelling, add the company domain, "
                                         "or paste their LinkedIn About / a recent post."))

    top = cands[0]
    ambiguous = len(cands) >= 2 and cands[1].confidence >= 0.3 and cands[1].confidence >= top.confidence - 0.2
    weak_single = len(cands) == 1 and top.confidence < 0.7 and not ctx.prospect_domain
    cand_payload = [c.model_dump() for c in cands]
    if top.confidence < 0.5 or ambiguous or weak_single:
        with SessionLocal() as s:
            r = s.get(Run, ctx.run_id)
            r.resolved_identity = {"pending_candidates": cand_payload}
            s.commit()
        why = ("Several people match" if ambiguous else
               "Only weak evidence for this match — please confirm" if weak_single else "Low-confidence match")
        return StageResult("needs_input", f"{why} — pick the right {name}", {"candidates": cand_payload},
                           stop_status="needs_input",
                           final_reason="Waiting for you to choose the correct person.")

    ctx.identity = identity_from_candidate(top, company)
    save_identity(ctx.run_id, ctx.identity)
    payload = {"identity": ctx.identity, "candidates": cand_payload}
    if top.left_company and top.current_company:
        return StageResult("warn", f"Role change: {name} left {company}, now at {top.current_company}",
                           {**payload, "role_change": {"from": company, "to": top.current_company}})
    title = f"{top.title} at " if top.title else ""
    if top.confidence < 0.7:
        return StageResult("warn", f"Moderate-confidence match: {title}{top.company_name}", payload)
    return StageResult("ok", f"Matched {top.full_name}, {title}{top.company_name}", payload)
