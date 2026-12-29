"""Real-data Marketing Analytics service (strictly zero fabricated metrics)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.config import AppSettings
from backend.models.tables import (
    Agent,
    AnalyticsRecord,
    ApplicationLog,
    Campaign,
    PublicationRecord,
    ScheduledPost,
    SocialAccount,
)
from backend.services.facebook_service import FacebookAPIError, FacebookGraphService, GRAPH_API_BASE

ALL_METRIC_KEYS = ("reach", "impressions", "reactions", "comments", "shares", "clicks", "video_views")


def _compute_engagement_rate(
    reach: int | None,
    impressions: int | None,
    reactions: int | None,
    comments: int | None,
    shares: int | None,
    clicks: int | None,
) -> float | None:
    denominator = reach if (reach and reach > 0) else (impressions if (impressions and impressions > 0) else None)
    if denominator is None:
        return None
    interactions = sum(v for v in (reactions, comments, shares, clicks) if v is not None)
    return round((interactions / denominator) * 100.0, 2)


def serialize_analytics(rec: AnalyticsRecord) -> dict[str, Any]:
    return {
        "id": rec.id,
        "publication_record_id": rec.publication_record_id,
        "campaign_id": rec.campaign_id,
        "period_type": rec.period_type,
        "reach": rec.reach,
        "impressions": rec.impressions,
        "reactions": rec.reactions,
        "comments": rec.comments,
        "shares": rec.shares,
        "clicks": rec.clicks,
        "video_views": rec.video_views,
        "engagement_rate": rec.engagement_rate,
        "unavailable_metrics": rec.unavailable_metrics or [],
        "captured_at": rec.captured_at.isoformat() if rec.captured_at else None,
    }


def _set_analyst_status(session: Session, status: str) -> None:
    agent = session.scalar(select(Agent).where(Agent.slug == "marketing_analyst"))
    if agent is not None:
        agent.status = status
        session.commit()


def sync_facebook_post_insights(
    session: Session,
    facebook_service: FacebookGraphService,
    publication_record_id: str,
    period_type: str = "daily",
) -> dict[str, Any]:
    """Fetches real Facebook Graph API engagement & insights for a published post; marks unavailable fields explicitly."""
    pub = session.get(PublicationRecord, publication_record_id)
    if pub is None:
        raise LookupError("Publication record not found.")
    if not pub.platform_post_id:
        raise ValueError("Publication record has no platform_post_id to sync.")

    account = session.get(SocialAccount, pub.social_account_id) if pub.social_account_id else None
    if account is None:
        raise LookupError("Associated Facebook Page account not found.")
    token = facebook_service.credentials.get_secret(account.credential_ref) if account.credential_ref else None
    if not token:
        raise PermissionError("Facebook Page access token is missing from credential vault.")

    campaign_id = None
    if pub.scheduled_post_id:
        sp = session.get(ScheduledPost, pub.scheduled_post_id)
        if sp:
            campaign_id = sp.campaign_id

    _set_analyst_status(session, "working")
    client = facebook_service._client()
    metrics: dict[str, int | None] = {k: None for k in ALL_METRIC_KEYS}
    unavailable: list[str] = []

    try:
        # 1. Fetch reactions, comments, shares from post object
        post_resp = client.get(
            f"{GRAPH_API_BASE}/{pub.platform_post_id}",
            params={
                "fields": "reactions.summary(true),comments.summary(true),shares",
                "access_token": token,
            },
        )
        post_data = facebook_service._parse_graph_response(post_resp)
        if isinstance(post_data.get("reactions"), dict) and isinstance(post_data["reactions"].get("summary"), dict):
            val = post_data["reactions"]["summary"].get("total_count")
            if isinstance(val, int):
                metrics["reactions"] = val
        if isinstance(post_data.get("comments"), dict) and isinstance(post_data["comments"].get("summary"), dict):
            val = post_data["comments"]["summary"].get("total_count")
            if isinstance(val, int):
                metrics["comments"] = val
        if isinstance(post_data.get("shares"), dict) and isinstance(post_data["shares"].get("count"), int):
            metrics["shares"] = post_data["shares"]["count"]

        # 2. Fetch post insights (reach, impressions, clicks, video views if available)
        try:
            ins_resp = client.get(
                f"{GRAPH_API_BASE}/{pub.platform_post_id}/insights",
                params={
                    "metric": "post_impressions,post_impressions_unique,post_clicks,post_video_views",
                    "access_token": token,
                },
            )
            ins_data = facebook_service._parse_graph_response(ins_resp)
            for item in ins_data.get("data", []):
                name = item.get("name")
                values = item.get("values") or []
                raw_val = values[0].get("value") if values and isinstance(values[0], dict) else None
                if not isinstance(raw_val, int):
                    continue
                if name == "post_impressions":
                    metrics["impressions"] = raw_val
                elif name == "post_impressions_unique":
                    metrics["reach"] = raw_val
                elif name == "post_clicks":
                    metrics["clicks"] = raw_val
                elif name == "post_video_views":
                    metrics["video_views"] = raw_val
        except FacebookAPIError:
            # Insights endpoint may be unavailable for some Page permissions; never fabricate values
            pass

        for key in ALL_METRIC_KEYS:
            if metrics[key] is None:
                unavailable.append(key)

        eng_rate = _compute_engagement_rate(
            metrics["reach"],
            metrics["impressions"],
            metrics["reactions"],
            metrics["comments"],
            metrics["shares"],
            metrics["clicks"],
        )

        record = AnalyticsRecord(
            publication_record_id=pub.id,
            campaign_id=campaign_id,
            period_type=period_type,
            reach=metrics["reach"],
            impressions=metrics["impressions"],
            reactions=metrics["reactions"],
            comments=metrics["comments"],
            shares=metrics["shares"],
            clicks=metrics["clicks"],
            video_views=metrics["video_views"],
            engagement_rate=eng_rate,
            unavailable_metrics=unavailable,
        )
        session.add(record)
        session.add(
            ApplicationLog(
                level="INFO",
                category="analytics",
                message=f"Synced real Facebook insights for post {pub.platform_post_id} (unavailable: {len(unavailable)} metrics)",
                details={"publication_record_id": pub.id, "unavailable_metrics": unavailable},
            )
        )
        session.commit()
        session.refresh(record)
        _set_analyst_status(session, "idle")
        return serialize_analytics(record)
    except httpx.RequestError as exc:
        _set_analyst_status(session, "error")
        raise FacebookAPIError(f"Network error syncing Facebook insights: {exc}", status_code=503) from exc
    finally:
        facebook_service._close_if_owned(client)


def record_verified_metrics(
    session: Session,
    *,
    publication_record_id: str | None = None,
    campaign_id: str | None = None,
    period_type: str = "daily",
    reach: int | None = None,
    impressions: int | None = None,
    reactions: int | None = None,
    comments: int | None = None,
    shares: int | None = None,
    clicks: int | None = None,
    video_views: int | None = None,
) -> dict[str, Any]:
    """Stores user-imported real metrics (e.g., from Meta Business Suite export) with explicit unavailable tracking."""
    values = {
        "reach": reach,
        "impressions": impressions,
        "reactions": reactions,
        "comments": comments,
        "shares": shares,
        "clicks": clicks,
        "video_views": video_views,
    }
    unavailable = [k for k, v in values.items() if v is None]
    eng_rate = _compute_engagement_rate(reach, impressions, reactions, comments, shares, clicks)

    record = AnalyticsRecord(
        publication_record_id=publication_record_id,
        campaign_id=campaign_id,
        period_type=period_type,
        reach=reach,
        impressions=impressions,
        reactions=reactions,
        comments=comments,
        shares=shares,
        clicks=clicks,
        video_views=video_views,
        engagement_rate=eng_rate,
        unavailable_metrics=unavailable,
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return serialize_analytics(record)


def generate_analytics_report(
    session: Session,
    settings: AppSettings,
    *,
    period_type: str = "weekly",
    campaign_id: str | None = None,
    export_to_disk: bool = False,
) -> dict[str, Any]:
    """Generates a real-data analytics report; never fabricates missing numbers."""
    _set_analyst_status(session, "working")
    try:
        query = select(AnalyticsRecord).order_by(desc(AnalyticsRecord.captured_at))
        if campaign_id:
            query = query.where(AnalyticsRecord.campaign_id == campaign_id)
        records = session.scalars(query).all()

        pubs = session.scalars(select(PublicationRecord).where(PublicationRecord.status == "published")).all()
        campaigns = {c.id: c.name for c in session.scalars(select(Campaign)).all()}

        def _sum_or_none(attr: str) -> int | None:
            vals = [getattr(r, attr) for r in records if getattr(r, attr) is not None]
            return sum(vals) if vals else None

        totals = {k: _sum_or_none(k) for k in ALL_METRIC_KEYS}
        missing_summary_metrics = [k for k, v in totals.items() if v is None]
        overall_eng = _compute_engagement_rate(
            totals["reach"],
            totals["impressions"],
            totals["reactions"],
            totals["comments"],
            totals["shares"],
            totals["clicks"],
        )

        # Campaign breakdown (only campaigns that have real analytics rows)
        by_campaign: dict[str, list[AnalyticsRecord]] = {}
        for r in records:
            key = r.campaign_id or "unassigned"
            by_campaign.setdefault(key, []).append(r)

        campaign_comparison = []
        for cid, rows in by_campaign.items():
            c_reach = sum(r.reach for r in rows if r.reach is not None) if any(r.reach is not None for r in rows) else None
            c_imp = sum(r.impressions for r in rows if r.impressions is not None) if any(r.impressions is not None for r in rows) else None
            c_react = sum(r.reactions for r in rows if r.reactions is not None) if any(r.reactions is not None for r in rows) else None
            c_comm = sum(r.comments for r in rows if r.comments is not None) if any(r.comments is not None for r in rows) else None
            c_share = sum(r.shares for r in rows if r.shares is not None) if any(r.shares is not None for r in rows) else None
            c_click = sum(r.clicks for r in rows if r.clicks is not None) if any(r.clicks is not None for r in rows) else None
            campaign_comparison.append(
                {
                    "campaign_id": None if cid == "unassigned" else cid,
                    "campaign_name": campaigns.get(cid, "Direct / Unassigned Posts"),
                    "records_count": len(rows),
                    "reach": c_reach,
                    "impressions": c_imp,
                    "reactions": c_react,
                    "comments": c_comm,
                    "shares": c_share,
                    "clicks": c_click,
                    "engagement_rate": _compute_engagement_rate(c_reach, c_imp, c_react, c_comm, c_share, c_click),
                }
            )

        recommendations: list[str] = []
        if not records:
            recommendations.append(
                "No real analytics snapshots recorded yet. Publish an approved post via Facebook Integration and click 'Sync Insights' (or import verified metrics from Meta Business Suite)."
            )
        else:
            if overall_eng is not None and overall_eng < 2.0:
                recommendations.append("Engagement rate is below 2%. Test stronger Taglish hooks and clear CTAs in your next campaign.")
            elif overall_eng is not None:
                recommendations.append(f"Healthy real engagement rate ({overall_eng}%). Replicate top-performing content formats.")
            if missing_summary_metrics:
                recommendations.append(
                    f"Unavailable metrics ({', '.join(missing_summary_metrics)}) were intentionally left blank—no estimates were invented."
                )

        report: dict[str, Any] = {
            "period_type": period_type,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "has_real_data": len(records) > 0,
            "published_posts_count": len(pubs),
            "analytics_snapshots_count": len(records),
            "totals": totals,
            "overall_engagement_rate": overall_eng,
            "unavailable_metrics": missing_summary_metrics,
            "campaign_comparison": campaign_comparison,
            "recommendations": recommendations,
            "records": [serialize_analytics(r) for r in records[:50]],
        }

        if export_to_disk:
            export_dir = settings.data_dir / "exports" / "analytics"
            export_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            json_path = export_dir / f"analytics_report_{period_type}_{stamp}.json"
            json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            report["exported_relative_path"] = str(json_path.relative_to(settings.data_dir))

        return report
    finally:
        _set_analyst_status(session, "idle")
