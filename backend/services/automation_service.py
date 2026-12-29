"""Persistent Asia/Manila Automation Scheduler service with approval & low-resource guards."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.models.tables import (
    ApplicationLog,
    AutomationSchedule,
    ScheduledPost,
    SocialAccount,
)
from backend.config import AppSettings
from backend.services.facebook_service import FacebookGraphService
from backend.services.hardware import detect_hardware

MANILA_TZ = ZoneInfo("Asia/Manila")


def compute_next_run(cadence: str, timezone_name: str = "Asia/Manila", run_hour: int = 9, run_minute: int = 0, now_utc: datetime | None = None) -> datetime:
    """Computes the next scheduled UTC datetime aligned to the configured local timezone."""
    try:
        tz = ZoneInfo(timezone_name)
    except Exception:
        tz = MANILA_TZ

    base_utc = now_utc or datetime.now(timezone.utc)
    local_now = base_utc.astimezone(tz)
    candidate = local_now.replace(hour=max(0, min(23, run_hour)), minute=max(0, min(59, run_minute)), second=0, microsecond=0)

    c = cadence.strip().lower()
    if c == "weekly":
        if candidate <= local_now:
            candidate += timedelta(days=7)
    elif c == "monthly":
        if candidate <= local_now:
            candidate += timedelta(days=30)
    else:  # daily
        if candidate <= local_now:
            candidate += timedelta(days=1)

    return candidate.astimezone(timezone.utc)


def serialize_schedule(s: AutomationSchedule) -> dict[str, Any]:
    try:
        tz = ZoneInfo(s.timezone_name or "Asia/Manila")
    except Exception:
        tz = MANILA_TZ
    next_local = s.next_run_at.astimezone(tz).strftime("%Y-%m-%d %H:%M %Z") if s.next_run_at else None
    last_local = s.last_run_at.astimezone(tz).strftime("%Y-%m-%d %H:%M %Z") if s.last_run_at else None
    return {
        "id": s.id,
        "business_id": s.business_id,
        "name": s.name,
        "cadence": s.cadence,
        "timezone_name": s.timezone_name,
        "schedule_config": s.schedule_config or {},
        "require_approval": s.require_approval,
        "enabled": s.enabled,
        "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
        "last_run_local": last_local,
        "next_run_at": s.next_run_at.isoformat() if s.next_run_at else None,
        "next_run_local": next_local,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


def execute_schedule_run(
    session: Session,
    schedule: AutomationSchedule,
    settings: AppSettings | None = None,
    facebook_service: FacebookGraphService | None = None,
    check_memory_pressure: bool = True,
) -> dict[str, Any]:
    """Runs a single automation schedule safely (sweeps expired posts, respects approval mode & RAM limits)."""
    now = datetime.now(timezone.utc)

    if check_memory_pressure and settings is not None:
        hw = detect_hardware(settings, check_ollama_service=False)
        if hw["memory"]["memory_pressure"]:
            msg = f"Paused automation '{schedule.name}' due to high memory pressure ({hw['memory']['available_gb']} GB free)."
            session.add(ApplicationLog(level="WARNING", category="automation", message=msg, details={"schedule_id": schedule.id}))
            session.commit()
            return {"status": "paused_memory_pressure", "message": msg, "published_count": 0, "expired_swept": 0}

    # 1. Sweep expired scheduled posts first so obsolete promos never publish
    expired_swept = 0
    active_scheduled = session.scalars(
        select(ScheduledPost).where(ScheduledPost.publish_status == "scheduled")
    ).all()
    for post in active_scheduled:
        if post.expires_at is not None:
            exp = post.expires_at if post.expires_at.tzinfo else post.expires_at.replace(tzinfo=timezone.utc)
            if exp < now:
                post.publish_status = "expired"
                expired_swept += 1

    # 2. Check due scheduled posts
    due_posts = []
    for post in active_scheduled:
        if post.publish_status != "scheduled":
            continue
        sched_dt = post.scheduled_for if post.scheduled_for.tzinfo else post.scheduled_for.replace(tzinfo=timezone.utc)
        if sched_dt <= now:
            due_posts.append(post)

    published_ids: list[str] = []
    skipped_unapproved = 0
    errors: list[str] = []

    active_page = session.scalar(
        select(SocialAccount).where(
            SocialAccount.platform == "facebook_page",
            SocialAccount.is_active == True,  # noqa: E712
        )
    )

    for post in due_posts:
        if schedule.require_approval and post.approval_status != "approved":
            skipped_unapproved += 1
            continue
        if facebook_service is None or active_page is None:
            errors.append(f"Post {post.id}: No active connected Facebook Page available.")
            continue
        try:
            target_account_id = post.social_account_id or active_page.id
            post_type = "photo" if post.media_asset_id else "text"
            res = facebook_service.publish_post(
                session,
                social_account_id=target_account_id,
                post_type=post_type,
                scheduled_post_id=post.id,
                user_approved=(post.approval_status == "approved"),
            )
            published_ids.append(res["id"])
        except Exception as exc:
            errors.append(f"Post {post.id}: {exc}")

    cfg = schedule.schedule_config or {}
    schedule.last_run_at = now
    schedule.next_run_at = compute_next_run(
        schedule.cadence,
        schedule.timezone_name or "Asia/Manila",
        run_hour=int(cfg.get("hour", 9)),
        run_minute=int(cfg.get("minute", 0)),
        now_utc=now,
    )

    summary = {
        "status": "completed",
        "schedule_id": schedule.id,
        "schedule_name": schedule.name,
        "ran_at": now.isoformat(),
        "expired_swept": expired_swept,
        "due_found": len(due_posts),
        "published_count": len(published_ids),
        "published_record_ids": published_ids,
        "skipped_unapproved": skipped_unapproved,
        "errors": errors,
        "next_run_at": schedule.next_run_at.isoformat(),
    }
    session.add(
        ApplicationLog(
            level="INFO" if not errors else "WARNING",
            category="automation",
            message=f"Automation '{schedule.name}' completed: published={len(published_ids)}, skipped_unapproved={skipped_unapproved}, expired_swept={expired_swept}",
            details=summary,
        )
    )
    session.commit()
    return summary


def list_recent_automation_logs(session: Session, limit: int = 25) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(ApplicationLog)
        .where(ApplicationLog.category == "automation")
        .order_by(desc(ApplicationLog.created_at))
        .limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "level": r.level,
            "message": r.message,
            "details": r.details or {},
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
