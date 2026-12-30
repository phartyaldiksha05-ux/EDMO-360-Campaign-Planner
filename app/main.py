"""FastAPI application entry point and factory."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.routes import access_requests, assets, audit, auth, briefs, campaigns, dashboard, health, launches, pages

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema cleanly on application startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description="Marketing Campaign Planner for Connected University (EDMO SDE Intern Assignment).",
        version="0.1.0",
        lifespan=lifespan,
    )

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(access_requests.router)
    application.include_router(dashboard.router)
    application.include_router(briefs.router)
    application.include_router(campaigns.router)
    application.include_router(assets.router)
    application.include_router(launches.router)
    application.include_router(audit.router)
    application.include_router(pages.router)

    return application


app = create_app()
