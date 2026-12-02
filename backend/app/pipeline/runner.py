"""Orchestrates pipeline stages, persists events, handles pause (needs_input) and resume."""
from __future__ import annotations

import asyncio
import logging
import time

from ..context import RunContext, find_fixture
from ..db import SessionLocal
from ..events import emit, publish_done
from ..models import Run, SenderProfile, utcnow
from . import (draft, extract_signals, fit_check, gather_signals, rank_signals, resolve_identity,
               verify)
from .base import StageResult

log = logging.getLogger("hookline.runner")

STAGES = [
    ("resolve_identity", resolve_identity.run),
    ("gather_signals", gather_signals.run),
    ("extract_signals", extract_signals.run),
    ("rank_signals", rank_signals.run),
    ("fit_check", fit_check.run),
    ("draft", draft.run),
    ("verify", verify.run),
]
STAGE_NAMES = [n for n, _ in STAGES]
STAGE_START = {
    "resolve_identity": "Searching for the person and company…",
    "gather_signals": "Searching news, funding, hiring, launches, talks and social profiles…",
    "extract_signals": "Reading sources and extracting verifiable facts and interests…",
    "rank_signals": "Scoring signals and filtering sensitive topics…",
    "fit_check": "Checking fit against your ICP and exclusions…",
    "draft": "Writing the email from the strongest hook…",
    "verify": "Fact-checking every sentence against its sources…",
}
TERMINAL = {"drafted", "insufficient_signal", "disqualified", "failed", "approved", "needs_input"}

_tasks: set[asyncio.Task] = set()


def profile_dict(p: SenderProfile) -> dict:
    return {"name": p.name, "sender_name": p.sender_name, "sender_role": p.sender_role,
            "company_or_self": p.company_or_self, "offer": p.offer, "icp": p.icp,
            "exclusions": p.exclusions, "tone": p.tone, "signature": p.signature}


def build_context(run_id: str) -> RunContext:
    with SessionLocal() as s:
        r = s.get(Run, run_id)
        p = s.get(SenderProfile, r.sender_profile_id)
        ident = r.resolved_identity if r.resolved_identity and "pending_candidates" not in r.resolved_identity else None
        return RunContext(run_id=r.id, prospect_name=r.prospect_name, prospect_company=r.prospect_company,
                          prospect_domain=r.prospect_domain, pasted_context=r.pasted_context,
                          profile=profile_dict(p), fixture=find_fixture(r.prospect_name, r.prospect_company),
                          identity=ident)


def _finish(ctx: RunContext, status: str, reason: str | None, elapsed_ms: int) -> None:
    with SessionLocal() as s:
        r = s.get(Run, ctx.run_id)
        r.status = status
        r.final_reason = reason
        if status != "needs_input":
            r.finished_at = utcnow()
        r.llm_tokens_in += ctx.tokens_in
        r.llm_tokens_out += ctx.tokens_out
        r.search_calls += ctx.search_calls
        r.fetch_calls += ctx.fetch_calls
        r.est_cost_usd = round(r.est_cost_usd + ctx.cost_usd, 5)
        r.duration_ms += elapsed_ms
        s.commit()


async def execute(run_id: str, start_at: str = "resolve_identity", override_signal_id: int | None = None) -> str:
    """Runs stages from `start_at` to the end. Returns the final run status."""
    t_run = time.perf_counter()
    ctx = build_context(run_id)
    ctx.override_signal_id = override_signal_id
    with SessionLocal() as s:
        s.get(Run, run_id).status = "running"
        s.commit()

    final_status, final_reason = "failed", "Pipeline ended unexpectedly."
    started = False
    for name, fn in STAGES:
        if name == start_at:
            started = True
        if not started:
            continue
        ctx.scratch["stage"] = name
        emit(run_id, name, "running", STAGE_START.get(name, name))
        t0 = time.perf_counter()
        try:
            res: StageResult = await asyncio.wait_for(fn(ctx), timeout=420)
        except asyncio.TimeoutError:
            res = StageResult("fail", f"{name} timed out", stop_status="failed",
                              final_reason=f"The {name} stage timed out. Try again in a moment.")
        except Exception as e:  # every stage failure is surfaced, never silent
            log.exception("stage %s failed", name)
            res = StageResult("fail", f"{name} failed: {str(e)[:300]}", {"error": str(e)[:2000]},
                              stop_status="failed", final_reason=f"{name} failed: {str(e)[:300]}")
        emit(run_id, name, res.status, res.summary, res.payload, int((time.perf_counter() - t0) * 1000))
        if res.stop_status:
            final_status, final_reason = res.stop_status, res.final_reason
            break

    _finish(ctx, final_status, final_reason, int((time.perf_counter() - t_run) * 1000))
    publish_done(run_id)
    return final_status


def start_background(run_id: str, start_at: str = "resolve_identity", override_signal_id: int | None = None) -> None:
    task = asyncio.create_task(execute(run_id, start_at, override_signal_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
