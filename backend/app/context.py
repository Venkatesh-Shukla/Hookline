"""Per-run working state shared by pipeline stages."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from .config import settings


@lru_cache(maxsize=1)
def load_fixtures() -> list[dict]:
    if not settings.fixtures_path.exists():
        return []
    return json.loads(settings.fixtures_path.read_text(encoding="utf-8"))["prospects"]


def find_fixture(name: str, company: str) -> dict | None:
    for f in load_fixtures():
        if f["name"].lower() == name.strip().lower() and f["company"].lower() == company.strip().lower():
            return f
    return None


@dataclass
class RunContext:
    run_id: str
    prospect_name: str
    prospect_company: str
    prospect_domain: str | None
    pasted_context: str | None
    profile: dict
    fixture: dict | None = None
    identity: dict | None = None
    sources: list[dict] = field(default_factory=list)
    override_signal_id: int | None = None
    # usage counters for this execution (added onto the run row at the end)
    tokens_in: int = 0
    tokens_out: int = 0
    search_calls: int = 0
    fetch_calls: int = 0
    cost_usd: float = 0.0
    scratch: dict[str, Any] = field(default_factory=dict)
