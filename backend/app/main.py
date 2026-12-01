from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import SessionLocal, init_db
from .models import SchedulerSetting
from .routers import briefs, companies, intelligence, internal_docs, interview, settings_jobs, sources
from .services.scheduler_service import scheduler, sync_scheduler_jobs


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        setting = db.query(SchedulerSetting).filter(SchedulerSetting.company_id == None).first()  # noqa: E711
        if not setting:
            setting = SchedulerSetting(company_id=None)
            db.add(setting)
            db.commit()
            db.refresh(setting)
        sync_scheduler_jobs(setting)
    finally:
        db.close()

    if not scheduler.running:
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(companies.router)
app.include_router(interview.router)
app.include_router(sources.router)
app.include_router(internal_docs.router)
app.include_router(intelligence.router)
app.include_router(briefs.router)
app.include_router(settings_jobs.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.app_name}


# Serve built React frontend when available (single-command production/local mode)
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "Not found"}
        target = FRONTEND_DIST / full_path
        if target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
