"""FastAPI router for persistent Asia/Manila Automation Center schedules and job execution."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from backend.models.tables import AutomationSchedule
from backend.services.automation_service import (
    compute_next_run,
    execute_schedule_run,
    list_recent_automation_logs,
    serialize_schedule,
)

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])


class CreateScheduleRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    business_id: str | None = None
    cadence: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")
    timezone_name: str = Field(default="Asia/Manila")
    hour: int = Field(default=9, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    require_approval: bool = True
    enabled: bool = True


class UpdateScheduleRequest(BaseModel):
    name: str | None = None
    cadence: str | None = Field(default=None, pattern="^(daily|weekly|monthly)$")
    hour: int | None = Field(default=None, ge=0, le=23)
    minute: int | None = Field(default=None, ge=0, le=59)
    require_approval: bool | None = None
    enabled: bool | None = None


@router.get("/schedules")
def list_schedules(request: Request):
    with request.app.state.db_manager.SessionLocal() as session:
        rows = session.scalars(
            select(AutomationSchedule).order_by(desc(AutomationSchedule.created_at))
        ).all()
        logs = list_recent_automation_logs(session)
        return {"schedules": [serialize_schedule(s) for s in rows], "logs": logs}


@router.post("/schedules")
def create_schedule(payload: CreateScheduleRequest, request: Request):
    with request.app.state.db_manager.SessionLocal() as session:
        next_run = compute_next_run(payload.cadence, payload.timezone_name, payload.hour, payload.minute)
        sched = AutomationSchedule(
            business_id=payload.business_id,
            name=payload.name.strip(),
            cadence=payload.cadence,
            timezone_name=payload.timezone_name,
            schedule_config={"hour": payload.hour, "minute": payload.minute},
            require_approval=payload.require_approval,
            enabled=payload.enabled,
            next_run_at=next_run,
        )
        session.add(sched)
        session.commit()
        session.refresh(sched)
        return {"schedule": serialize_schedule(sched)}


@router.put("/schedules/{schedule_id}")
def update_schedule(schedule_id: str, payload: UpdateScheduleRequest, request: Request):
    with request.app.state.db_manager.SessionLocal() as session:
        sched = session.get(AutomationSchedule, schedule_id)
        if sched is None:
            raise HTTPException(status_code=404, detail="Automation schedule not found.")
        cfg = dict(sched.schedule_config or {"hour": 9, "minute": 0})
        if payload.name is not None:
            sched.name = payload.name.strip()
        if payload.cadence is not None:
            sched.cadence = payload.cadence
        if payload.hour is not None:
            cfg["hour"] = payload.hour
        if payload.minute is not None:
            cfg["minute"] = payload.minute
        if payload.require_approval is not None:
            sched.require_approval = payload.require_approval
        if payload.enabled is not None:
            sched.enabled = payload.enabled
        sched.schedule_config = cfg
        sched.next_run_at = compute_next_run(
            sched.cadence,
            sched.timezone_name or "Asia/Manila",
            int(cfg.get("hour", 9)),
            int(cfg.get("minute", 0)),
        )
        session.commit()
        session.refresh(sched)
        return {"schedule": serialize_schedule(sched)}


@router.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: str, request: Request):
    with request.app.state.db_manager.SessionLocal() as session:
        sched = session.get(AutomationSchedule, schedule_id)
        if sched is None:
            raise HTTPException(status_code=404, detail="Automation schedule not found.")
        session.delete(sched)
        session.commit()
        return {"status": "deleted", "schedule_id": schedule_id}


@router.post("/schedules/{schedule_id}/run-now")
def run_schedule_now(schedule_id: str, request: Request):
    fb_service = getattr(request.app.state, "facebook_service", None)
    with request.app.state.db_manager.SessionLocal() as session:
        sched = session.get(AutomationSchedule, schedule_id)
        if sched is None:
            raise HTTPException(status_code=404, detail="Automation schedule not found.")
        result = execute_schedule_run(session, sched, settings=request.app.state.settings, facebook_service=fb_service)
        return {"result": result, "schedule": serialize_schedule(sched)}


@router.post("/tick")
def tick_due_schedules(request: Request):
    """Evaluates all enabled schedules whose next_run_at <= now and runs them sequentially."""
    fb_service = getattr(request.app.state, "facebook_service", None)
    now = datetime.now(timezone.utc)
    results = []
    with request.app.state.db_manager.SessionLocal() as session:
        enabled = session.scalars(
            select(AutomationSchedule).where(AutomationSchedule.enabled == True)  # noqa: E712
        ).all()
        for sched in enabled:
            if sched.next_run_at is None:
                continue
            due_dt = sched.next_run_at if sched.next_run_at.tzinfo else sched.next_run_at.replace(tzinfo=timezone.utc)
            if due_dt <= now:
                results.append(execute_schedule_run(session, sched, settings=request.app.state.settings, facebook_service=fb_service))
        return {"checked_enabled": len(enabled), "executed_count": len(results), "results": results}
