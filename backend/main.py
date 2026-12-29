"""FastAPI application entry point for Local AI Marketing Agency."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import AppSettings, BASE_DIR, get_settings
from backend.database import DatabaseManager
from backend.routers import (
    analytics,
    automation,
    brand,
    calendar,
    campaigns,
    content_studio,
    dashboard,
    database_admin,
    facebook,
    health,
    media,
    office,
    providers,
    video,
)
from backend.services.ai_router import AIRouter
from backend.services.facebook_service import FacebookGraphService
from backend.services.orchestrator import MultiAgentOrchestrator
from backend.services.resource_guard import ResourceGuard
from backend.services.seed import seed_initial_data


def create_app(settings: AppSettings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    db_manager = DatabaseManager(resolved_settings)
    ai_router = AIRouter(resolved_settings, db_manager.SessionLocal)
    orchestrator = MultiAgentOrchestrator(db_manager.SessionLocal, ai_router)
    facebook_service = FacebookGraphService(resolved_settings)
    resource_guard = ResourceGuard(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db_manager.init_db()
        with db_manager.SessionLocal() as session:
            seed_initial_data(session)
        orchestrator.recover_pending_tasks()
        yield
        db_manager.engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.version,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db_manager = db_manager
    app.state.ai_router = ai_router
    app.state.orchestrator = orchestrator
    app.state.facebook_service = facebook_service
    app.state.resource_guard = resource_guard

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(dashboard.router)
    app.include_router(database_admin.router)
    app.include_router(office.router)
    app.include_router(providers.router)
    app.include_router(campaigns.router)
    app.include_router(brand.router)
    app.include_router(media.router)
    app.include_router(content_studio.router)
    app.include_router(calendar.router)
    app.include_router(video.router)
    app.include_router(facebook.router)
    app.include_router(automation.router)
    app.include_router(analytics.router)

    frontend_dist = BASE_DIR / "frontend" / "dist"
    if frontend_dist.exists() and (frontend_dist / "index.html").exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_index():
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
