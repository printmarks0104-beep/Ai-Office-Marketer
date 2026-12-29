"""FastAPI router for real-data Marketing Analytics, Facebook insights sync, and reports."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.analytics_service import (
    generate_analytics_report,
    record_verified_metrics,
    sync_facebook_post_insights,
)
from backend.services.facebook_service import FacebookAPIError, FacebookGraphService

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


class RecordMetricsRequest(BaseModel):
    publication_record_id: str | None = None
    campaign_id: str | None = None
    period_type: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")
    reach: int | None = Field(default=None, ge=0)
    impressions: int | None = Field(default=None, ge=0)
    reactions: int | None = Field(default=None, ge=0)
    comments: int | None = Field(default=None, ge=0)
    shares: int | None = Field(default=None, ge=0)
    clicks: int | None = Field(default=None, ge=0)
    video_views: int | None = Field(default=None, ge=0)


@router.get("/report")
def get_analytics_report(
    request: Request,
    period_type: str = "weekly",
    campaign_id: str | None = None,
    export: bool = False,
):
    with request.app.state.db_manager.SessionLocal() as session:
        report = generate_analytics_report(
            session,
            request.app.state.settings,
            period_type=period_type,
            campaign_id=campaign_id,
            export_to_disk=export,
        )
        return report


@router.post("/sync/facebook/{publication_id}")
def sync_facebook_insights_endpoint(publication_id: str, request: Request, period_type: str = "daily"):
    fb_service = getattr(request.app.state, "facebook_service", None) or FacebookGraphService(request.app.state.settings)
    with request.app.state.db_manager.SessionLocal() as session:
        try:
            rec = sync_facebook_post_insights(session, fb_service, publication_id, period_type=period_type)
            return {"status": "synced", "record": rec}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FacebookAPIError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/records")
def record_verified_metrics_endpoint(payload: RecordMetricsRequest, request: Request):
    with request.app.state.db_manager.SessionLocal() as session:
        rec = record_verified_metrics(
            session,
            publication_record_id=payload.publication_record_id,
            campaign_id=payload.campaign_id,
            period_type=payload.period_type,
            reach=payload.reach,
            impressions=payload.impressions,
            reactions=payload.reactions,
            comments=payload.comments,
            shares=payload.shares,
            clicks=payload.clicks,
            video_views=payload.video_views,
        )
        return {"status": "recorded", "record": rec}
