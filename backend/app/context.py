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


def find_fixture(name: str, urls: list[str | None]) -> dict | None:
    """A run is a built-in example only if the name AND one of its links match a fixture,
    so a real person who happens to share a demo name still gets a live run."""
    given = {u.strip().rstrip("/").lower() for u in urls if u}
    for f in load_fixtures():
        links = {(f.get(k) or "").rstrip("/").lower() for k in ("linkedin_url", "website_url")} - {""}
        if f["name"].lower() == name.strip().lower() and given & links:
            return f
    return None


@dataclass
class RunContext:
    run_id: str
    prospect_name: str
    prospect_company: str = ""
    linkedin_url: str | None = None
    website_url: str | None = None
    pasted_context: str | None = None
    # sender: {sender_name, about, goal, message_type, signature, offer}
    profile: dict = field(default_factory=dict)
    fixture: dict | None = None
    sources: list[dict] = field(default_factory=list)
    override_signal_id: int | None = None
    # usage counters for this execution (added onto the run row at the end)
    tokens_in: int = 0
    tokens_out: int = 0
    search_calls: int = 0
    fetch_calls: int = 0
    cost_usd: float = 0.0
    scratch: dict[str, Any] = field(default_factory=dict)

    @property
    def demo(self) -> bool:
        """Offline fixture run: global mock mode, or a fictional demo prospect (free, even on a live deploy)."""
        return settings.demo_mode or self.fixture is not None
