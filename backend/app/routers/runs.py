from __future__ import annotations

import asyncio
import datetime as dt
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select

from ..config import settings
from ..db import SessionLocal
from ..events import DONE, emit, event_dict, subscribe, unsubscribe
from ..models import Draft, Run, RunEvent, SenderProfile, Signal, utcnow
from ..pipeline.base import signal_dict
from ..pipeline.resolve_identity import identity_from_candidate, save_identity
from ..pipeline.runner import start_background
from ..schemas import DraftPatch, RegenerateIn, ResolveIn, RunCreate

router = APIRouter(prefix="/api/runs", tags=["runs"])
ACTIVE = {"queued", "running"}


def _iso(d: dt.datetime | None) -> str | None:
    return d.isoformat() + "Z" if d else None


def run_dict(r: Run, hook_type: str | None = None) -> dict:
    return {
        "id": r.id, "created_at": _iso(r.created_at), "finished_at": _iso(r.finished_at),
        "prospect_name": r.prospect_name, "prospect_company": r.prospect_company,
        "prospect_domain": r.prospect_domain, "pasted_context": r.pasted_context,
        "sender_profile_id": r.sender_profile_id, "status": r.status, "final_reason": r.final_reason,
        "confidence": r.confidence, "personalisation_level": r.personalisation_level,
        "resolved_identity": r.resolved_identity, "chosen_signal_id": r.chosen_signal_id,
        "llm_tokens_in": r.llm_tokens_in, "llm_tokens_out": r.llm_tokens_out,
        "search_calls": r.search_calls, "fetch_calls": r.fetch_calls,
        "est_cost_usd": r.est_cost_usd, "duration_ms": r.duration_ms, "hook_type": hook_type,
    }


def draft_dict(d: Draft) -> dict:
    return {"id": d.id, "version": d.version, "subject": d.subject, "body": d.body,
            "hook_signal_id": d.hook_signal_id, "claims": d.claims, "checks": d.checks,
            "edited_body": d.edited_body, "approved_at": _iso(d.approved_at), "created_at": _iso(d.created_at)}


def _client_ip(req: Request) -> str:
    fwd = req.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (req.client.host if req.client else "unknown")


@router.post("")
async def create_run(body: RunCreate, request: Request):
    if settings.access_code and body.access_code != settings.access_code:
        raise HTTPException(401, "Invalid access code.")
    ip = _client_ip(request)
    since = utcnow() - dt.timedelta(days=1)
    with SessionLocal() as s:
        if not s.get(SenderProfile, body.sender_profile_id):
            raise HTTPException(404, "Sender profile not found.")
        n = s.scalar(select(func.count(Run.id)).where(Run.client_ip == ip, Run.created_at >= since)) or 0
        if n >= settings.daily_run_limit_per_ip:
            raise HTTPException(429, f"Daily limit reached ({settings.daily_run_limit_per_ip} runs per day). "
                                     "Please come back tomorrow.")
        r = Run(prospect_name=body.prospect_name.strip(), prospect_company=body.prospect_company.strip(),
                prospect_domain=(body.prospect_domain or "").strip() or None,
                pasted_context=(body.pasted_context or "").strip() or None,
                sender_profile_id=body.sender_profile_id, client_ip=ip)
        s.add(r)
        s.commit()
        run_id = r.id
    start_background(run_id)
    return {"run_id": run_id}


@router.get("")
def list_runs(status: str | None = None, q: str | None = None, limit: int = 100):
    with SessionLocal() as s:
        stmt = select(Run, Signal.type).outerjoin(Signal, Signal.id == Run.chosen_signal_id)
        if status:
            stmt = stmt.where(Run.status == status)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(or_(Run.prospect_name.ilike(like), Run.prospect_company.ilike(like)))
        rows = s.execute(stmt.order_by(Run.created_at.desc()).limit(min(limit, 500))).all()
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


@router.post("/{run_id}/resolve")
async def resolve(run_id: str, body: ResolveIn):
    with SessionLocal() as s:
        r = _get_run(s, run_id)
        if r.status != "needs_input":
            raise HTTPException(409, "Run is not waiting for input.")
        cands = (r.resolved_identity or {}).get("pending_candidates") or []
        if not 0 <= body.candidate_index < len(cands):
            raise HTTPException(400, "Invalid candidate index.")
        company = r.prospect_company
        r.status = "running"
        s.commit()
    ident = identity_from_candidate(cands[body.candidate_index], company)
    save_identity(run_id, ident)
    title = f"{ident['title']} at " if ident.get("title") else ""
    emit(run_id, "resolve_identity", "ok", f"You picked {ident['full_name']}, {title}{ident['company_name']}",
         {"identity": ident, "candidates": cands})
    start_background(run_id, start_at="gather_signals")
    return {"ok": True}


@router.post("/{run_id}/regenerate")
async def regenerate(run_id: str, body: RegenerateIn):
    with SessionLocal() as s:
        r = _get_run(s, run_id)
        if r.status in ACTIVE:
            raise HTTPException(409, "Run is still in progress.")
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
def patch_draft(run_id: str, body: DraftPatch):
    with SessionLocal() as s:
        _get_run(s, run_id)
        d = _latest_draft(s, run_id)
        d.edited_body = body.edited_body if body.edited_body.strip() != d.body.strip() else None
        s.commit()
        return draft_dict(d)


@router.delete("/{run_id}")
def delete_run(run_id: str, request: Request):
    """Removes a run and everything collected for it (prospect data deletion)."""
    if settings.access_code and request.headers.get("x-access-code") != settings.access_code:
        raise HTTPException(401, "Invalid access code.")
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
def approve(run_id: str):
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
