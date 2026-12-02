from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import init_db
from .routers import profiles, runs, stats
from .seed import seed_profiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("hookline")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_profiles()
    log.info("Hookline started (provider=%s, demo_mode=%s)", settings.llm_provider, settings.demo_mode)
    yield


app = FastAPI(title="Hookline", lifespan=lifespan)
app.include_router(runs.router)
app.include_router(profiles.router)
app.include_router(stats.router)


@app.get("/api/health")
def health():
    return {"ok": True, "provider": settings.llm_provider, "demo_mode": settings.demo_mode,
            "access_code_required": bool(settings.access_code)}


@app.get("/api/config")
def public_config():
    from .context import load_fixtures
    demos = [{"name": f["name"], "company": f["company"], "scenario": f["scenario"]} for f in load_fixtures()] \
        if settings.demo_mode else []
    return {"demo_mode": settings.demo_mode, "access_code_required": bool(settings.access_code),
            "provider": settings.llm_provider, "model": settings.llm_model_draft, "demo_prospects": demos}


# ---- static frontend (SPA) ----
_static = settings.static_dir
if (_static / "assets").exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    f = _static / path
    if path and f.is_file():
        return FileResponse(f)
    index = _static / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Frontend not built. Run `npm run build` in frontend/."}, status_code=404)
