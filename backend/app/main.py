from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import init_db
from .routers import runs, stats

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("hookline")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    log.info("Hookline started (provider=%s, demo_mode=%s)", settings.llm_provider, settings.demo_mode)
    yield


app = FastAPI(title="Hookline", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return resp

app.include_router(runs.router)
app.include_router(stats.router)


@app.get("/api/health")
def health():
    return {"ok": True, "provider": settings.llm_provider, "demo_mode": settings.demo_mode}


_EXAMPLE_FIELDS = ("key", "scenario", "name", "company", "linkedin_url", "website_url", "paste",
                   "sender_name", "sender_context", "goal", "message_type")


@app.get("/api/config")
def public_config():
    from .context import load_fixtures
    # Built-in examples are always offered: they run offline and cost nothing, even on a live deploy.
    examples = [{k: f.get(k) for k in _EXAMPLE_FIELDS} for f in load_fixtures()]
    return {"demo_mode": settings.demo_mode, "live_enabled": not settings.demo_mode,
            "live_runs_per_day": settings.daily_live_runs_per_ip,
            "provider": settings.llm_provider, "model": settings.llm_model_draft, "examples": examples}


# ---- static frontend (SPA) ----
_static = settings.static_dir.resolve()
if (_static / "assets").exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    f = (_static / path).resolve()
    if path and f.is_relative_to(_static) and f.is_file():  # no path traversal out of the build dir
        return FileResponse(f)
    index = _static / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Frontend not built. Run `npm run build` in frontend/."}, status_code=404)
