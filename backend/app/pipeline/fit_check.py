"""Stage 5: is this prospect someone the sender should contact at all?"""
from __future__ import annotations

from ..context import RunContext
from ..llm import complete_json
from ..schemas import FitOut
from .base import StageResult, load_signals, prompt_signal


async def run(ctx: RunContext) -> StageResult:
    top = sorted([s for s in load_signals(ctx.run_id) if not s["excluded_reason"]],
                 key=lambda s: -(s["total_score"] or 0))[:5]
    out = await complete_json(ctx, "fit_check", {
        "profile": ctx.profile, "identity": ctx.identity or {},
        "signals": [prompt_signal(s) for s in top],
    }, FitOut)
    payload = out.model_dump()
    if out.fit == "disqualify":
        return StageResult("fail", f"Disqualified: {out.reason}", payload, stop_status="disqualified",
                           final_reason=out.reason)
    if out.fit == "weak":
        return StageResult("warn", f"Weak fit: {out.reason}", payload)
    return StageResult("ok", f"Good fit: {out.reason}", payload)
