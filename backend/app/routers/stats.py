from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select

from ..db import SessionLocal
from ..models import Draft, Run

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats")
def stats():
    with SessionLocal() as s:
        v2 = Run.sender_name.is_not(None)  # ignore runs made by the v1 pipeline
        total = s.scalar(select(func.count(Run.id)).where(v2)) or 0
        by_status = dict(s.execute(select(Run.status, func.count(Run.id)).where(v2).group_by(Run.status)).all())
        finished = select(Run).where(Run.finished_at.is_not(None), v2).subquery()
        avg_dur = s.scalar(select(func.avg(finished.c.duration_ms))) or 0
        avg_cost = s.scalar(select(func.avg(finished.c.est_cost_usd))) or 0
        drafted = by_status.get("drafted", 0) + by_status.get("approved", 0)
        approved = by_status.get("approved", 0)
        # edit rate: share of drafted runs whose latest draft was edited by a human
        latest = (select(Draft.run_id, func.max(Draft.version).label("v")).join(Run, Run.id == Draft.run_id)
                  .where(v2).group_by(Draft.run_id).subquery())
        edited = s.scalar(select(func.count()).select_from(Draft).join(
            latest, (Draft.run_id == latest.c.run_id) & (Draft.version == latest.c.v)
        ).where(Draft.edited_body.is_not(None))) or 0
    return {
        "total_runs": total,
        "by_status": by_status,
        "drafted_pct": round(drafted / total, 3) if total else 0,
        "approval_rate": round(approved / drafted, 3) if drafted else 0,
        "edit_rate": round(edited / drafted, 3) if drafted else 0,
        "avg_duration_ms": int(avg_dur),
        "avg_cost_usd": round(float(avg_cost), 5),
    }
