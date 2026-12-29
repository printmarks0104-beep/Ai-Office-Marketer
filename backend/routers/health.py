"""Health, hardware detection, Low Resource Mode configuration, and Emergency Stop endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request
from pydantic import BaseModel

from backend.config import ResourceLimitsConfig, load_resource_limits, save_resource_limits
from backend.services.hardware import detect_hardware
from backend.services.resource_guard import ResourceGuard

router = APIRouter(prefix="/api/v1", tags=["system"])


def _get_guard(request: Request) -> ResourceGuard:
    guard = getattr(request.app.state, "resource_guard", None)
    if guard is None:
        guard = ResourceGuard(request.app.state.settings)
        request.app.state.resource_guard = guard
    return guard


class PauseToggleRequest(BaseModel):
    paused: bool


@router.get("/health")
def health_check(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
        "timezone": settings.default_timezone,
        "database_integrity": db_manager.check_integrity(),
        "cloud_credentials_required": False,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/system/hardware")
def get_hardware_status(request: Request, check_ollama: bool = True) -> dict:
    settings = request.app.state.settings
    return detect_hardware(settings, check_ollama_service=check_ollama)


@router.get("/system/resource-limits")
def get_resource_limits(request: Request) -> dict:
    settings = request.app.state.settings
    return load_resource_limits(settings).model_dump()


@router.put("/system/resource-limits")
def update_resource_limits(payload: ResourceLimitsConfig, request: Request) -> dict:
    settings = request.app.state.settings
    saved = save_resource_limits(settings, payload)
    return {"status": "updated", "limits": saved.model_dump()}


@router.get("/system/resources/status")
def get_resource_guard_status(request: Request, check_ollama: bool = False) -> dict:
    return _get_guard(request).get_status(check_ollama=check_ollama)


@router.post("/system/resources/pause-nonessential")
def toggle_pause_nonessential(payload: PauseToggleRequest, request: Request) -> dict:
    return _get_guard(request).set_pause_nonessential(payload.paused)


@router.post("/system/resources/emergency-stop")
def emergency_stop_heavy_tasks(request: Request) -> dict:
    guard = _get_guard(request)
    with request.app.state.db_manager.SessionLocal() as session:
        return guard.emergency_stop_all(session)


@router.post("/system/resources/resume")
def resume_heavy_tasks(request: Request) -> dict:
    guard = _get_guard(request)
    with request.app.state.db_manager.SessionLocal() as session:
        return guard.resume_operations(session)
