"""Stage 3: score facts, exclude sensitive ones, pick the hook + runners-up."""
from __future__ import annotations

import datetime as dt
import re

from ..context import RunContext
from ..db import SessionLocal
from ..llm import complete_json
from ..models import Run, Signal
from ..schemas import RankOut
from .base import StageResult, load_signals, prompt_signal

MIN_TOTAL = 0.35

# Code-side backstop: these topics are never used as hooks, whatever the model says.
SENSITIVE_PATTERNS = {
    "layoffs": r"\blay ?offs?\b|\blaid off\b|\bjob cuts\b|\bredundanc",
    "legal": r"\blawsuits?\b|\bsued\b|\bsuing\b|\blitigation\b|\bindict",
    "death": r"\bdied\b|\bdeath\b|\bpassed away\b|\bobituar",
    "scandal": r"\bscandal\b|\bmisconduct\b|\bfraud\b|\barrest",
    "health": r"\bdiagnos|\bcancer\b|\bmedical leave\b|\billness\b",
    "personal life": r"\bdivorce\b|\bwedding\b|\bpregnan",
    "politics / religion": r"\belection\b|\bpolitical\b|\bcampaign donation|\breligio",
}


def recency_score(published_at: str | None, today: dt.date | None = None) -> float:
    if not published_at:
        return 0.3
    try:
        d = dt.date.fromisoformat(published_at[:10])
    except ValueError:
        return 0.3
    age = ((today or dt.date.today()) - d).days
    if age <= 30:
        return 1.0
    if age >= 365:
        return 0.0
    return round(1 - (age - 30) / (365 - 30), 3)


def sensitive_hit(text: str) -> str | None:
    for reason, pat in SENSITIVE_PATTERNS.items():
        if re.search(pat, text, re.I):
            return reason
    return None


def total_score(sc: dict) -> float:
    return round(0.3 * sc["relevance"] + 0.25 * sc["recency"] + 0.2 * sc["specificity"]
                 + 0.15 * sc["personal"] + 0.1 * sc["safety"], 3)


async def run(ctx: RunContext) -> StageResult:
    signals = load_signals(ctx.run_id)
    if not signals:
        return StageResult("fail", "No usable facts", {"ranked": [], "excluded": []},
                           stop_status="insufficient_signal",
                           final_reason=("No verifiable facts about this person were found in the pages read. "
                                         "Rather than invent personalisation, Hookline stopped. Try pasting "
                                         "their LinkedIn About section or a recent post."))

    out = await complete_json(ctx, "rank_signals", {
        "sender": ctx.profile, "prospect": {"name": ctx.prospect_name, "company": ctx.prospect_company},
        "signals": [prompt_signal(s) for s in signals],
    }, RankOut)
    judged = {j.label: j for j in out.judgements}

    ranked, excluded = [], []
    with SessionLocal() as s:
        for sig in signals:
            j = judged.get(sig["label"])
            kw = sensitive_hit(sig["claim"] + " " + sig["evidence_snippet"])
            reason = None
            if j and j.sensitive:
                reason = j.sensitive_reason or "sensitive topic"
            elif kw:
                reason = f"sensitive topic ({kw})"
            sc = {
                "recency": recency_score(sig["published_at"]),
                "specificity": round(j.specificity, 3) if j else 0.3,
                "personal": 1.0 if sig["about"] == "person" else 0.6,
                "relevance": round(j.relevance, 3) if j else 0.3,
                "safety": 0.0 if reason else 1.0,
            }
            row = s.get(Signal, sig["id"])
            row.scores = sc
            row.total_score = total_score(sc)
            row.excluded_reason = reason
            sig.update(scores=sc, total_score=row.total_score, excluded_reason=reason)
            (excluded if reason else ranked).append(sig)
        s.commit()

    ranked.sort(key=lambda x: -x["total_score"])
    payload = {"ranked": ranked, "excluded": excluded}
    if not ranked:
        return StageResult("fail", f"All {len(excluded)} facts were sensitive and excluded", payload,
                           stop_status="insufficient_signal",
                           final_reason=("Every fact found touched a sensitive topic (e.g. layoffs or legal "
                                         "issues), which Hookline never uses as a hook. Paste something else "
                                         "they've written to give it an appropriate starting point."))
    best = ranked[0]
    if best["total_score"] < MIN_TOTAL:
        return StageResult("fail", f"Best fact scored {best['total_score']:.2f} (< {MIN_TOTAL})", payload,
                           stop_status="insufficient_signal",
                           final_reason=(f"The strongest fact found was weak (\"{best['claim']}\", score "
                                         f"{best['total_score']:.2f}), so no message was written. Paste a recent "
                                         "post or their LinkedIn About to give Hookline a real hook."))

    level = "person" if best["about"] == "person" else "company"
    with SessionLocal() as s:
        r = s.get(Run, ctx.run_id)
        r.chosen_signal_id = best["id"]
        r.personalisation_level = level
        s.commit()
    runners = [x for x in ranked if x["id"] != best["id"]][:2]
    payload.update(chosen=best, runners_up=runners, personalisation_level=level)
    ex = f", {len(excluded)} excluded as sensitive" if excluded else ""
    return StageResult("ok", f"Hook: {best['type'].replace('_', ' ')} ({best['total_score']:.2f}){ex}", payload)
