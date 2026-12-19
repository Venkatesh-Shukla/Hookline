"""Settings loaded from environment (.env supported)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
load_dotenv(REPO_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _f(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


_PROVIDER = (_f("LLM_PROVIDER") or "mock").lower()
_DEFAULT_MODELS = {
    "anthropic": ("claude-haiku-5-5", "claude-opus-5-5"),
    "gemini": ("gemini-2.5-flash", "gemini-2.5-flash"),
    "openai": ("gpt-4o-mini", "gpt-4o"),
    "mock": ("mock-fast", "mock-draft"),
}


class Settings:
    database_url: str = _f("DATABASE_URL") or f"sqlite:///{(BACKEND_DIR / 'hookline.db').as_posix()}"
    jina_api_key: str = _f("JINA_API_KEY")
    # anthropic | openai | gemini | mock  (mock = offline demo mode using fixtures)
    llm_provider: str = (_f("LLM_PROVIDER") or "mock").lower()
    llm_api_key: str = _f("LLM_API_KEY")
    llm_model_fast: str = _f("LLM_MODEL_FAST") or _DEFAULT_MODELS.get(_PROVIDER, ("", ""))[0]
    llm_model_draft: str = _f("LLM_MODEL_DRAFT") or _DEFAULT_MODELS.get(_PROVIDER, ("", ""))[1]
    # Client-side pacing for rate-limited (free) tiers, e.g. 10 for Gemini free tier. 0 = no pacing.
    llm_max_rpm: int = int(_f("LLM_MAX_RPM") or ("10" if _PROVIDER == "gemini" else "0"))
    access_code: str = _f("ACCESS_CODE")
    # Daily caps. Live runs (real links) spend LLM calls; built-in examples are offline and free.
    daily_run_limit_per_ip: int = int(_f("DAILY_RUN_LIMIT_PER_IP") or "30")      # all runs, per visitor
    daily_live_runs_per_ip: int = int(_f("DAILY_LIVE_RUNS_PER_IP") or "5")       # live runs, per visitor
    daily_live_run_limit: int = int(_f("DAILY_LIVE_RUN_LIMIT") or "40")          # live runs, all visitors
    max_drafts_per_run: int = int(_f("MAX_DRAFTS_PER_RUN") or "6")               # caps "regenerate" clicks
    # Number of trusted reverse proxies appending to X-Forwarded-For (Render = 1). 0 = ignore the header.
    trusted_proxy_hops: int = int(_f("TRUSTED_PROXY_HOPS") or "1")
    static_dir: Path = Path(_f("STATIC_DIR") or (REPO_DIR / "frontend" / "dist"))
    fixtures_path: Path = BACKEND_DIR / "tests" / "fixtures" / "demo_prospects.json"

    @property
    def demo_mode(self) -> bool:
        return self.llm_provider == "mock"


settings = Settings()

# USD per 1M tokens (input, output). Unknown models cost 0 in estimates.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.0, 40.0),
    # Gemini paid-tier list prices (approx.); AI Studio free tier actually costs $0.
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.0),
}
FETCH_COST_USD = 0.0  # Jina reader free tier
