"""Stage events: persisted to DB and fanned out to live SSE subscribers."""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import func, select

from .db import SessionLocal
from .models import RunEvent

log = logging.getLogger("hookline.events")
_subs: dict[str, set[asyncio.Queue]] = {}

DONE = {"__done__": True}


def event_dict(e: RunEvent) -> dict:
    return {
        "seq": e.seq,
        "stage": e.stage,
        "status": e.status,
        "summary": e.summary,
        "payload": e.payload,
        "duration_ms": e.duration_ms,
        "started_at": e.started_at.isoformat() + "Z" if e.started_at else None,
    }


def emit(run_id: str, stage: str, status: str, summary: str,
         payload: dict | None = None, duration_ms: int | None = None) -> dict:
    with SessionLocal() as s:
        seq = (s.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run_id)) or 0) + 1
        ev = RunEvent(run_id=run_id, seq=seq, stage=stage, status=status, summary=summary,
                      payload=payload, duration_ms=duration_ms)
        s.add(ev)
        s.commit()
        data = event_dict(ev)
    log.info("run=%s seq=%s %s %s: %s", run_id[:8], seq, stage, status, summary)
    for q in list(_subs.get(run_id, ())):
        q.put_nowait(data)
    return data


def publish_done(run_id: str) -> None:
    for q in list(_subs.get(run_id, ())):
        q.put_nowait(DONE)


def subscribe(run_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    _subs.setdefault(run_id, set()).add(q)
    return q


def unsubscribe(run_id: str, q: asyncio.Queue) -> None:
    _subs.get(run_id, set()).discard(q)
