from __future__ import annotations

import asyncio
import datetime as dt
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select

from ..config import settings
from ..context import find_fixture
from ..db import SessionLocal
from ..events import DONE, emit, event_dict, subscribe, unsubscribe
from ..models import Draft, Run, RunEvent, Signal, utcnow
from ..pipeline.base import signal_dict
from ..pipeline.read_links import validate_linkedin, validate_website
from ..pipeline.runner import start_background
from ..schemas import DraftPatch, RegenerateIn, RunCreate
from ..security import client_ip, has_code, require_code

router = APIRouter(prefix="/api/runs", tags=["runs"])
ACTIVE = {"queued", "running"}


def _iso(d: dt.datetime | None) -> str | None:
    return d.isoformat() + "Z" if d else None


def run_dict(r: Run, hook_type: str | None = None) -> dict:
    return {
        "id": r.id, "created_at": _iso(r.created_at), "finished_at": _iso(r.finished_at),
        "prospect_name": r.prospect_name, "prospect_company": r.prospect_company,
        "linkedin_url": r.linkedin_url, "website_url": r.website_url, "pasted_context": r.pasted_context,
        "sender_name": r.sender_name, "goal": r.goal, "message_type": r.message_type or "email",
        "status": r.status, "final_reason": r.final_reason,
        "confidence": r.confidence, "personalisation_level": r.personalisation_level,
        "chosen_signal_id": r.chosen_signal_id,
        "llm_tokens_in": r.llm_tokens_in, "llm_tokens_out": r.llm_tokens_out, "fetch_calls": r.fetch_calls,
        "est_cost_usd": r.est_cost_usd, "duration_ms": r.duration_ms, "hook_type": hook_type,
        "is_demo": bool(r.is_demo),
    }


def draft_dict(d: Draft) -> dict:
    return {"id": d.id, "version": d.version, "subject": d.subject, "body": d.body,
            "hook_signal_id": d.hook_signal_id, "claims": d.claims, "checks": d.checks,
            "edited_body": d.edited_body, "approved_at": _iso(d.approved_at), "created_at": _iso(d.created_at)}


def _count(s, *where) -> int:
    return s.scalar(select(func.count(Run.id)).where(*where)) or 0


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


@router.post("")
async def create_run(body: RunCreate, request: Request):
    linkedin, website, paste = _clean(body.linkedin_url), _clean(body.website_url), _clean(body.pasted_context)
    if not (linkedin or website or paste):
        raise HTTPException(400, "Add a LinkedIn link, a website link, or paste some text about the person.")
    for err in (linkedin and validate_linkedin(linkedin), website and validate_website(website)):
        if err:
            raise HTTPException(400, err)

    is_demo = settings.demo_mode or find_fixture(body.prospect_name, [linkedin, website]) is not None
    owner = has_code(request) and bool(settings.access_code)  # the owner's hidden code skips the daily caps
    ip = client_ip(request)
    since = utcnow() - dt.timedelta(days=1)
    with SessionLocal() as s:
        if not owner:
            if _count(s, Run.client_ip == ip, Run.created_at >= since) >= settings.daily_run_limit_per_ip:
                raise HTTPException(429, "You've reached today's limit. Please come back tomorrow.")
            if not is_demo:
                mine = _count(s, Run.client_ip == ip, Run.is_demo.is_(False), Run.created_at >= since)
                if mine >= settings.daily_live_runs_per_ip:
                    raise HTTPException(429, f"You've used today's {settings.daily_live_runs_per_ip} free runs on "
                                             "real profiles. The built-in examples still work, or come back tomorrow.")
                if _count(s, Run.is_demo.is_(False), Run.created_at >= since) >= settings.daily_live_run_limit:
                    raise HTTPException(429, "Today's free runs on real profiles are used up. Try a built-in "
                                             "example, or come back tomorrow.")
        r = Run(prospect_name=body.prospect_name.strip(), prospect_company=(body.prospect_company or "").strip(),
                linkedin_url=linkedin, website_url=website, pasted_context=paste,
                sender_name=body.sender_name.strip(), sender_context=body.sender_context.strip(),
                goal=body.goal.strip(), message_type=body.message_type, client_ip=ip, is_demo=is_demo)
        s.add(r)
        s.commit()
        run_id = r.id
    start_background(run_id)
    return {"run_id": run_id}


@router.get("")
def list_runs(request: Request, status: str | None = None, q: str | None = None, limit: int = 100):
    with SessionLocal() as s:
        stmt = (select(Run, Signal.type).outerjoin(Signal, Signal.id == Run.chosen_signal_id)
                .where(Run.sender_name.is_not(None)))  # hide runs made by the v1 pipeline
        if not has_code(request):  # visitors see the built-in examples and their own runs, nobody else's
            stmt = stmt.where(or_(Run.is_demo.is_(True), Run.client_ip == client_ip(request)))
        if status:
            stmt = stmt.where(Run.status == status)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(or_(Run.prospect_name.ilike(like), Run.prospect_company.ilike(like)))
        rows = s.execute(stmt.order_by(Run.created_at.desc()).limit(max(1, min(limit, 500)))).all()
        return [run_dict(r, t) for r, t in rows]


def _get_run(s, run_id: str) -> Run:
    r = s.get(Run, run_id)
    if not r:
        raise HTTPException(404, "Run not found.")
    return r


@router.get("/{run_id}")
def get_run(run_id: str):
    with SessionLocal() as s:
        r = _get_run(s, run_id)
        events = s.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)).all()
        sigs = s.scalars(select(Signal).where(Signal.run_id == run_id).order_by(Signal.id)).all()
        drafts = s.scalars(select(Draft).where(Draft.run_id == run_id).order_by(Draft.version)).all()
        hook_type = next((x.type for x in sigs if x.id == r.chosen_signal_id), None)
        return {**run_dict(r, hook_type), "events": [event_dict(e) for e in events],
                "signals": [signal_dict(x) for x in sigs], "drafts": [draft_dict(d) for d in drafts]}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("/{run_id}/stream")
async def stream(run_id: str, request: Request):
    with SessionLocal() as s:
        _get_run(s, run_id)

    async def gen():
        q = subscribe(run_id)  # subscribe first so nothing is missed between replay and live
        try:
            last = 0
            with SessionLocal() as s:
                for e in s.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)):
                    last = e.seq
                    yield _sse("stage", event_dict(e))
                status = s.get(Run, run_id).status
            if status not in ACTIVE:
                yield _sse("done", {"status": status})
                return
            while True:
                if await request.is_disconnected():
                    return
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if item is DONE:
                    with SessionLocal() as s:
                        yield _sse("done", {"status": s.get(Run, run_id).status})
                    return
                if item["seq"] > last:
                    last = item["seq"]
                    yield _sse("stage", item)
        finally:
            unsubscribe(run_id, q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{run_id}/regenerate")
async def regenerate(run_id: str, body: RegenerateIn, request: Request):
    with SessionLocal() as s:
        r = _get_run(s, run_id)
        if r.status in ACTIVE:
            raise HTTPException(409, "Run is still in progress.")
        n = s.scalar(select(func.count(Draft.id)).where(Draft.run_id == run_id)) or 0
        if n >= settings.max_drafts_per_run and not (has_code(request) and settings.access_code):
            raise HTTPException(429, "This run has reached its regeneration limit. Start a new run instead.")
        sig = s.get(Signal, body.signal_id)
        if not sig or sig.run_id != run_id:
            raise HTTPException(404, "Signal not found for this run.")
        if sig.excluded_reason:
            raise HTTPException(400, f"That signal is excluded ({sig.excluded_reason}) and can't be used as a hook.")
        r.chosen_signal_id = sig.id
        r.personalisation_level = "person" if sig.about == "person" else "company"
        r.status = "running"
        s.commit()
    start_background(run_id, start_at="draft", override_signal_id=body.signal_id)
    return {"ok": True}


def _latest_draft(s, run_id: str) -> Draft:
    d = s.scalars(select(Draft).where(Draft.run_id == run_id).order_by(Draft.version.desc())).first()
    if not d:
        raise HTTPException(404, "No draft for this run.")
    return d


@router.patch("/{run_id}/draft")
def patch_draft(run_id: str, body: DraftPatch, request: Request):
    with SessionLocal() as s:
        _get_run(s, run_id)
        d = _latest_draft(s, run_id)
        d.edited_body = body.edited_body if body.edited_body.strip() != d.body.strip() else None
        s.commit()
        return draft_dict(d)


@router.delete("/{run_id}")
def delete_run(run_id: str, request: Request):
    """Removes a run and everything collected for it (prospect data deletion)."""
    require_code(request, what="Deleting runs")
    with SessionLocal() as s:
        r = _get_run(s, run_id)
        if r.status in ACTIVE:
            raise HTTPException(409, "Run is still in progress.")
        for M in (RunEvent, Signal, Draft):
            s.query(M).filter(M.run_id == run_id).delete()
        s.delete(r)
        s.commit()
    return {"ok": True}


@router.post("/{run_id}/approve")
def approve(run_id: str, request: Request):
    """Marks the draft approved. Hookline never sends email."""
    with SessionLocal() as s:
        r = _get_run(s, run_id)
        if r.status not in ("drafted", "approved"):
            raise HTTPException(409, "Only drafted runs can be approved.")
        d = _latest_draft(s, run_id)
        d.approved_at = utcnow()
        r.status = "approved"
        s.commit()
        return {"ok": True}
