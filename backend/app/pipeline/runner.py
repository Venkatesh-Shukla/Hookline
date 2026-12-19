"""Orchestrates pipeline stages, persists events, and resumes from a stage for regeneration."""
from __future__ import annotations

import asyncio
import logging
import time

from ..context import RunContext, find_fixture
from ..db import SessionLocal
from ..events import emit, publish_done
from ..models import Run, utcnow
from . import draft, extract_signals, rank_signals, read_links, verify
from .base import StageResult

log = logging.getLogger("hookline.runner")

STAGES = [
    ("read_links", read_links.run),
    ("extract_signals", extract_signals.run),
    ("rank_signals", rank_signals.run),
    ("draft", draft.run),
    ("verify", verify.run),
]
STAGE_NAMES = [n for n, _ in STAGES]
STAGE_START = {
    "read_links": "Checking the links and reading the pages…",
    "extract_signals": "Extracting verifiable facts and interests…",
    "rank_signals": "Scoring facts and filtering sensitive topics…",
    "draft": "Writing the message from the strongest hook…",
    "verify": "Fact-checking every sentence against its sources…",
}
TERMINAL = {"drafted", "insufficient_signal", "failed", "approved"}

_tasks: set[asyncio.Task] = set()


def sender_profile(r: Run) -> dict:
    name = (r.sender_name or "").strip()
    about = (r.sender_context or "").strip()
    goal = (r.goal or "").strip()
    return {"sender_name": name, "about": about, "goal": goal, "message_type": r.message_type or "email",
            "signature": name, "offer": f"{about} {goal}".strip()}


def build_context(run_id: str) -> RunContext:
    with SessionLocal() as s:
        r = s.get(Run, run_id)
        return RunContext(run_id=r.id, prospect_name=r.prospect_name, prospect_company=r.prospect_company or "",
                          linkedin_url=r.linkedin_url, website_url=r.website_url, pasted_context=r.pasted_context,
                          profile=sender_profile(r),
                          fixture=find_fixture(r.prospect_name, [r.linkedin_url, r.website_url]) if r.is_demo else None)


def _finish(ctx: RunContext, status: str, reason: str | None, elapsed_ms: int) -> None:
    with SessionLocal() as s:
        r = s.get(Run, ctx.run_id)
        r.status = status
        r.final_reason = reason
        r.finished_at = utcnow()
        r.llm_tokens_in += ctx.tokens_in
        r.llm_tokens_out += ctx.tokens_out
        r.search_calls += ctx.search_calls
        r.fetch_calls += ctx.fetch_calls
        r.est_cost_usd = round(r.est_cost_usd + ctx.cost_usd, 5)
        r.duration_ms += elapsed_ms
        s.commit()


async def execute(run_id: str, start_at: str = "read_links", override_signal_id: int | None = None) -> str:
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


def start_background(run_id: str, start_at: str = "read_links", override_signal_id: int | None = None) -> None:
    task = asyncio.create_task(execute(run_id, start_at, override_signal_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
