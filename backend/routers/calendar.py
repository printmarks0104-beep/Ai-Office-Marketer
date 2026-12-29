"""Content Calendar & Social Media Manager endpoints (Asia/Manila default, duplicate & expiry guards)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import Agent, ApplicationLog, GeneratedContent, MediaAsset, ScheduledPost

router = APIRouter(prefix="/api/v1/calendar", tags=["content-calendar"])
MANILA_TZ = ZoneInfo("Asia/Manila")


class SchedulePostRequest(BaseModel):
    content_id: str
    media_asset_id: str | None = None
    campaign_id: str | None = None
    social_account_id: str | None = None
    scheduled_for_iso: str = Field(description="ISO-8601 timestamp (defaults to Asia/Manila if naive)")
    expires_in_hours: int = Field(default=48, ge=1, le=720)
    timezone_name: str = "Asia/Manila"


def _parse_iso_dt(raw: str, tz_name: str = "Asia/Manila") -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz_name))
    return dt.astimezone(timezone.utc)


def _format_manila(dt: datetime | None) -> str | None:
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(MANILA_TZ).strftime("%Y-%m-%d %H:%M %Z")


@router.get("")
def list_scheduled_posts(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        posts = session.scalars(
            select(ScheduledPost).order_by(ScheduledPost.scheduled_for.asc()).limit(150)
        ).all()
        items = []
        for p in posts:
            content = (
                session.scalars(select(GeneratedContent).where(GeneratedContent.id == p.content_id)).first()
                if p.content_id
                else None
            )
            media = (
                session.scalars(select(MediaAsset).where(MediaAsset.id == p.media_asset_id)).first()
                if p.media_asset_id
                else None
            )
            items.append(
                {
                    "id": p.id,
                    "campaign_id": p.campaign_id,
                    "content_id": p.content_id,
                    "media_asset_id": p.media_asset_id,
                    "headline": content.headline if content else "(Unlinked campaign slot)",
                    "caption_preview": (content.caption[:140] if content else ""),
                    "media_url": f"/api/v1/media/{media.id}/file" if media else None,
                    "scheduled_for_utc": p.scheduled_for.isoformat() if p.scheduled_for else None,
                    "scheduled_for_manila": _format_manila(p.scheduled_for),
                    "expires_at_manila": _format_manila(p.expires_at),
                    "timezone_name": p.timezone_name,
                    "approval_status": p.approval_status,
                    "publish_status": p.publish_status,
                }
            )
        return {"timezone": "Asia/Manila", "posts": items}


@router.post("/schedule")
def schedule_post(payload: SchedulePostRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    try:
        sched_utc = _parse_iso_dt(payload.scheduled_for_iso, payload.timezone_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid scheduled_for_iso: {exc}") from exc

    with db_manager.SessionLocal() as session:
        content = session.scalars(select(GeneratedContent).where(GeneratedContent.id == payload.content_id)).first()
        if not content:
            raise HTTPException(status_code=404, detail=f"Content '{payload.content_id}' not found.")

        # Duplicate prevention: block scheduling the same content item twice while active/published
        existing_active = session.scalars(
            select(ScheduledPost).where(
                ScheduledPost.content_id == payload.content_id,
                ScheduledPost.publish_status.in_(["scheduled", "published"]),
            )
        ).first()
        if existing_active:
            raise HTTPException(
                status_code=409,
                detail="Duplicate post prevented: this content item is already scheduled or published.",
            )

        idem_key = hashlib.sha256(
            f"{payload.content_id}|{sched_utc.isoformat()}|{payload.social_account_id or 'default'}".encode("utf-8")
        ).hexdigest()[:32]

        post = ScheduledPost(
            idempotency_key=idem_key,
            campaign_id=payload.campaign_id or content.campaign_id,
            content_id=content.id,
            media_asset_id=payload.media_asset_id,
            social_account_id=payload.social_account_id,
            scheduled_for=sched_utc,
            expires_at=sched_utc + timedelta(hours=payload.expires_in_hours),
            timezone_name=payload.timezone_name,
            approval_status="approved" if content.approval_status == "approved" else "pending_approval",
            publish_status="scheduled",
        )
        session.add(post)

        smm = session.scalars(select(Agent).where(Agent.slug == "social_media_manager")).first()
        if smm:
            smm.status = "completed"
        session.add(
            ApplicationLog(
                level="INFO",
                category="content_calendar",
                message=f"Scheduled '{content.headline}' for {_format_manila(sched_utc)}.",
                details={"content_id": content.id},
            )
        )
        session.commit()

        return {
            "id": post.id,
            "content_id": post.content_id,
            "scheduled_for_manila": _format_manila(post.scheduled_for),
            "approval_status": post.approval_status,
            "publish_status": post.publish_status,
        }


@router.post("/{post_id}/approve")
def approve_scheduled_post(post_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        post = session.scalars(select(ScheduledPost).where(ScheduledPost.id == post_id)).first()
        if not post:
            raise HTTPException(status_code=404, detail="Scheduled post not found.")
        post.approval_status = "approved"
        session.commit()
        return {"id": post.id, "approval_status": post.approval_status}


@router.post("/{post_id}/cancel")
def cancel_scheduled_post(post_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        post = session.scalars(select(ScheduledPost).where(ScheduledPost.id == post_id)).first()
        if not post:
            raise HTTPException(status_code=404, detail="Scheduled post not found.")
        post.publish_status = "cancelled"
        session.commit()
        return {"id": post.id, "publish_status": post.publish_status}


@router.post("/sweep-expired")
def sweep_expired_posts(request: Request) -> dict:
    """Prevent expired/obsolete posts from ever being published automatically."""
    db_manager = request.app.state.db_manager
    now = datetime.now(timezone.utc)
    expired_ids = []
    with db_manager.SessionLocal() as session:
        posts = session.scalars(
            select(ScheduledPost).where(ScheduledPost.publish_status == "scheduled")
        ).all()
        for p in posts:
            exp = p.expires_at
            if exp:
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp < now:
                    p.publish_status = "expired"
                    expired_ids.append(p.id)
        if expired_ids:
            session.add(
                ApplicationLog(
                    level="WARNING",
                    category="content_calendar",
                    message=f"Marked {len(expired_ids)} expired scheduled post(s) so they will not auto-publish.",
                    details={"expired_ids": expired_ids},
                )
            )
            session.commit()
    return {"expired_count": len(expired_ids), "expired_ids": expired_ids}
