from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from ..db import SessionLocal
from ..models import Signal


@dataclass
class StageResult:
    status: str  # ok | warn | fail | needs_input | skipped
    summary: str
    payload: dict | None = None
    stop_status: str | None = None  # run status to finish with (stops the pipeline)
    final_reason: str | None = None


def signal_dict(s: Signal) -> dict:
    return {
        "id": s.id, "label": s.label, "type": s.type, "about": s.about, "claim": s.claim,
        "evidence_snippet": s.evidence_snippet, "source_url": s.source_url,
        "source_title": s.source_title, "published_at": s.published_at, "scores": s.scores,
        "total_score": s.total_score, "excluded_reason": s.excluded_reason,
    }


def load_signals(run_id: str) -> list[dict]:
    with SessionLocal() as s:
        rows = s.scalars(select(Signal).where(Signal.run_id == run_id).order_by(Signal.id)).all()
        return [signal_dict(r) for r in rows]


def prompt_signal(s: dict) -> dict:
    return {"label": s["label"], "type": s["type"], "about": s["about"], "claim": s["claim"],
            "evidence_snippet": s["evidence_snippet"], "published_at": s["published_at"],
            "source": s["source_title"] or s["source_url"]}
