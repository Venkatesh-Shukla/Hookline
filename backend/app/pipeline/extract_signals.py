"""Stage 3: LLM extracts signals; code drops any whose snippet is not verbatim in the source."""
from __future__ import annotations

import re

from sqlalchemy import delete

from ..context import RunContext
from ..db import SessionLocal
from ..llm import complete_json
from ..models import Signal
from ..schemas import ExtractOut
from .base import StageResult, load_signals

_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.translate(_QUOTES)).strip()


def is_verbatim(snippet: str, text: str) -> bool:
    sn = _norm(snippet)
    return bool(sn) and sn in _norm(text)


async def run(ctx: RunContext) -> StageResult:
    if not ctx.sources:
        with SessionLocal() as s:
            s.execute(delete(Signal).where(Signal.run_id == ctx.run_id))
            s.commit()
        return StageResult("skipped", "No sources to extract from", {"signals": [], "dropped": 0})

    block = "\n\n".join(
        f"[SOURCE {i}] {s['title']} | {s['url']} | published: {s['published_at'] or 'unknown'}"
        f"{' | search snippet only' if s.get('snippet_only') else ''}\n{s['text']}"
        for i, s in enumerate(ctx.sources))
    ident = ctx.identity or {}
    out = await complete_json(ctx, "extract_signals", {
        "name": ctx.prospect_name, "title": ident.get("title") or "unknown role",
        "company": ident.get("company_name") or ctx.prospect_company, "sources": block,
    }, ExtractOut)

    kept, dropped = [], []
    for sig in out.signals[:20]:
        if not (0 <= sig.source_index < len(ctx.sources)):
            dropped.append({"claim": sig.claim, "why": "bad source index"})
            continue
        src = ctx.sources[sig.source_index]
        snippet = sig.evidence_snippet.strip()[:300]
        if not is_verbatim(snippet, src["text"]):
            dropped.append({"claim": sig.claim, "why": "snippet not found verbatim in source"})
            continue
        kept.append((sig, src, snippet))

    with SessionLocal() as s:
        s.execute(delete(Signal).where(Signal.run_id == ctx.run_id))
        for i, (sig, src, snippet) in enumerate(kept, 1):
            is_pasted = src["url"] == "pasted by user"
            s.add(Signal(
                run_id=ctx.run_id, label=f"S{i}",
                type="pasted_context" if is_pasted and sig.type == "other" else sig.type,
                about=sig.about, claim=sig.claim, evidence_snippet=snippet, source_url=src["url"],
                source_title=src["title"], published_at=(sig.published_at or src.get("published_at") or None),
            ))
        s.commit()

    signals = load_signals(ctx.run_id)
    payload = {"signals": signals, "dropped": len(dropped), "dropped_detail": dropped}
    summary = f"{len(signals)} signals extracted"
    if dropped:
        summary += f", {len(dropped)} dropped (snippet not verbatim)"
    return StageResult("ok" if signals else "warn", summary, payload)
