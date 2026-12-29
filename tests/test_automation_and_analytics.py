"""Phase 8 Tests: Asia/Manila Automation Scheduler & Real-Data Marketing Analytics (Acceptance Test 18)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

from backend.services.facebook_service import FacebookGraphService


def _make_insights_transport():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "POST" and "/102938475612345/feed" in url:
            return httpx.Response(
                200,
                json={
                    "id": "102938475612345_44556677",
                    "permalink_url": "https://www.facebook.com/102938475612345/posts/44556677",
                },
            )
        if request.method == "GET" and "/102938475612345_44556677/insights" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": "post_impressions", "values": [{"value": 1250}]},
                        {"name": "post_impressions_unique", "values": [{"value": 1000}]},
                        {"name": "post_clicks", "values": [{"value": 45}]},
                    ]
                },
            )
        if request.method == "GET" and "/102938475612345_44556677" in url:
            return httpx.Response(
                200,
                json={
                    "id": "102938475612345_44556677",
                    "reactions": {"summary": {"total_count": 35}},
                    "comments": {"summary": {"total_count": 12}},
                    "shares": {"count": 8},
                },
            )
        return httpx.Response(400, json={"error": {"message": f"Unexpected call: {request.method} {url}"}})

    return httpx.MockTransport(handler)


def test_automation_scheduler_and_real_data_analytics_report(app_client):
    """Verifies Asia/Manila automation schedules + Acceptance Test 18 (zero fabricated analytics)."""
    client, app = app_client
    mock_http = httpx.Client(transport=_make_insights_transport())
    app.state.facebook_service = FacebookGraphService(app.state.settings, http_client=mock_http)

    try:
        # 1. Empty analytics state must NEVER fabricate numbers
        empty_report = client.get("/api/v1/analytics/report?period_type=weekly").json()
        assert empty_report["has_real_data"] is False
        assert empty_report["totals"]["reach"] is None
        assert empty_report["totals"]["impressions"] is None
        assert empty_report["overall_engagement_rate"] is None
        assert "reach" in empty_report["unavailable_metrics"]

        # 2. Connect Facebook Page (no live call) & schedule two due posts: 1 unapproved, 1 approved
        acc = client.post(
            "/api/v1/facebook/accounts/connect",
            json={
                "page_id": "102938475612345",
                "page_name": "PrintMarks Cavite",
                "access_token": "EAAG_PHASE8_TEST_TOKEN_8888",
                "verify_live": False,
            },
        ).json()["account"]

        draft_unapproved = client.post(
            "/api/v1/content",
            json={"headline": "Unapproved Draft", "caption": "Should not auto-publish"},
        ).json()
        draft_approved = client.post(
            "/api/v1/content",
            json={"headline": "Approved Promo", "caption": "Ready for automated Manila publish!"},
        ).json()

        past_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        client.post(
            "/api/v1/calendar/schedule",
            json={"content_id": draft_unapproved["id"], "scheduled_for_iso": past_iso, "timezone_name": "Asia/Manila"},
        )
        sched_ok = client.post(
            "/api/v1/calendar/schedule",
            json={"content_id": draft_approved["id"], "scheduled_for_iso": past_iso, "timezone_name": "Asia/Manila"},
        ).json()
        client.post(f"/api/v1/calendar/{sched_ok['id']}/approve")

        # 3. Create Asia/Manila automation schedule with Approval Mode ON and run it now
        sched_res = client.post(
            "/api/v1/automation/schedules",
            json={
                "name": "Manila Morning Publisher",
                "cadence": "daily",
                "timezone_name": "Asia/Manila",
                "hour": 9,
                "minute": 0,
                "require_approval": True,
                "enabled": True,
            },
        )
        assert sched_res.status_code == 200
        auto_sched = sched_res.json()["schedule"]
        assert "PST" in auto_sched["next_run_local"] or "+08" in auto_sched["next_run_local"]

        run_res = client.post(f"/api/v1/automation/schedules/{auto_sched['id']}/run-now")
        assert run_res.status_code == 200
        run_data = run_res.json()["result"]
        assert run_data["published_count"] == 1
        assert run_data["skipped_unapproved"] == 1
        pub_id = run_data["published_record_ids"][0]

        # 4. Acceptance Test 18: Sync real Facebook insights & generate real-data weekly report
        sync_res = client.post(f"/api/v1/analytics/sync/facebook/{pub_id}")
        assert sync_res.status_code == 200
        synced = sync_res.json()["record"]
        assert synced["reach"] == 1000
        assert synced["impressions"] == 1250
        assert synced["reactions"] == 35
        assert synced["comments"] == 12
        assert synced["shares"] == 8
        assert synced["clicks"] == 45
        # video_views was not returned -> must be None and explicitly listed in unavailable_metrics
        assert synced["video_views"] is None
        assert "video_views" in synced["unavailable_metrics"]
        # Engagement rate = (35+12+8+45) / 1000 * 100 = 10.0%
        assert synced["engagement_rate"] == 10.0

        report_res = client.get("/api/v1/analytics/report?period_type=weekly&export=true")
        assert report_res.status_code == 200
        report = report_res.json()
        assert report["has_real_data"] is True
        assert report["totals"]["reach"] == 1000
        assert report["totals"]["video_views"] is None
        assert report["overall_engagement_rate"] == 10.0
        assert "video_views" in report["unavailable_metrics"]
        assert (app.state.settings.data_dir / report["exported_relative_path"]).exists()
    finally:
        mock_http.close()
