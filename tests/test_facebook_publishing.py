"""Phase 7 Tests: Facebook Graph API auth, approved publishing, status verification, duplicate prevention & manual export."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

from backend.services.facebook_service import FacebookGraphService


def _make_mock_graph_transport(call_log: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        call_log.append({"method": request.method, "url": str(request.url)})
        url = str(request.url)

        # Publication verification GET /{post_id} (must come before /{page_id} prefix match)
        if request.method == "GET" and "/102938475612345_99887766" in url:
            return httpx.Response(
                200,
                json={
                    "id": "102938475612345_99887766",
                    "permalink_url": "https://www.facebook.com/PrintMarksStudio/posts/99887766",
                    "is_published": True,
                },
            )

        # Page verification GET /{page_id}
        if request.method == "GET" and "/102938475612345" in url and "fields=id" in url:
            return httpx.Response(
                200,
                json={
                    "id": "102938475612345",
                    "name": "PrintMarks Studio Official",
                    "tasks": ["MANAGE", "CREATE_CONTENT", "MODERATE"],
                },
            )

        # Text post POST /{page_id}/feed
        if request.method == "POST" and "/102938475612345/feed" in url:
            return httpx.Response(
                200,
                json={
                    "id": "102938475612345_99887766",
                    "permalink_url": "https://www.facebook.com/102938475612345/posts/99887766",
                },
            )

        # Photo post POST /{page_id}/photos
        if request.method == "POST" and "/102938475612345/photos" in url:
            return httpx.Response(
                200,
                json={
                    "id": "55443322",
                    "post_id": "102938475612345_55443322",
                    "permalink_url": "https://www.facebook.com/102938475612345/posts/55443322",
                },
            )

        # Reel 3-step upload
        if request.method == "POST" and "/102938475612345/video_reels" in url:
            body_text = request.content.decode("utf-8", errors="ignore")
            if "upload_phase=start" in body_text:
                return httpx.Response(
                    200,
                    json={
                        "video_id": "77889900",
                        "upload_url": "https://rupload.facebook.com/video-upload/v21.0/77889900",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "post_id": "102938475612345_77889900",
                    "permalink_url": "https://www.facebook.com/reel/77889900",
                },
            )

        if request.method == "POST" and "rupload.facebook.com/video-upload" in url:
            return httpx.Response(200, json={"success": True})

        return httpx.Response(400, json={"error": {"message": f"Unexpected Graph call: {request.method} {url}"}})

    return httpx.MockTransport(handler)


def test_facebook_connect_publish_verify_duplicate_guard_and_manual_export(app_client):
    """Covers Acceptance Tests 15, 16, 17, and 19 (publishing duplicate guard) + token expiry & manual export."""
    client, app = app_client
    call_log: list[dict] = []
    mock_http = httpx.Client(transport=_make_mock_graph_transport(call_log))
    app.state.facebook_service = FacebookGraphService(
        app.state.settings,
        http_client=mock_http,
    )

    try:
        # 1. Acceptance Test 15: Connect authorized Facebook Page via Graph API
        secret_token = "EAAG_TEST_SUPER_SECRET_PAGE_TOKEN_9999"
        connect_res = client.post(
            "/api/v1/facebook/accounts/connect",
            json={
                "page_id": "102938475612345",
                "access_token": secret_token,
                "token_expires_at": (datetime.now(timezone.utc) + timedelta(days=45)).isoformat(),
                "verify_live": True,
            },
        )
        assert connect_res.status_code == 200
        account = connect_res.json()["account"]
        assert account["page_name"] == "PrintMarks Studio Official"
        assert account["has_token"] is True
        assert account["token_health"]["status"] == "valid"
        # Ensure raw token is never leaked in API response
        assert secret_token not in connect_res.text

        # 2. Create content draft & schedule it (unapproved initially)
        draft_res = client.post(
            "/api/v1/content",
            json={
                "headline": "Weekend Tarpaulin Promo",
                "caption": "Sulit printing promos this weekend sa PrintMarks!",
                "hashtags": ["#PrintMarks", "#TarpaulinPH"],
                "call_to_action": "Message us now to order!",
                "language": "Taglish",
            },
        )
        assert draft_res.status_code == 200
        content_id = draft_res.json()["id"]

        sched_res = client.post(
            "/api/v1/calendar/schedule",
            json={
                "content_id": content_id,
                "scheduled_for_iso": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
                "expires_at_iso": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
                "timezone_name": "Asia/Manila",
            },
        )
        assert sched_res.status_code == 200
        scheduled_id = sched_res.json()["id"]

        # Unapproved scheduled post must be rejected with 403
        blocked_res = client.post(
            "/api/v1/facebook/publish",
            json={
                "social_account_id": account["id"],
                "post_type": "text",
                "scheduled_post_id": scheduled_id,
                "user_approved": False,
            },
        )
        assert blocked_res.status_code == 403

        # Approve scheduled post, then publish (Acceptance Test 16)
        approve_res = client.post(f"/api/v1/calendar/{scheduled_id}/approve")
        assert approve_res.status_code == 200

        pub_res = client.post(
            "/api/v1/facebook/publish",
            json={
                "social_account_id": account["id"],
                "post_type": "text",
                "scheduled_post_id": scheduled_id,
            },
        )
        assert pub_res.status_code == 200
        pub = pub_res.json()["publication"]
        assert pub["status"] == "published"
        assert pub["platform_post_id"] == "102938475612345_99887766"

        # 3. Acceptance Test 17: Verify publication status live via Graph API
        ver_res = client.post(f"/api/v1/facebook/publications/{pub['id']}/verify")
        assert ver_res.status_code == 200
        verified_pub = ver_res.json()["publication"]
        assert verified_pub["status"] == "published"
        assert verified_pub["permalink_url"] == "https://www.facebook.com/PrintMarksStudio/posts/99887766"

        # 4. Acceptance Test 19: Duplicate publication prevention (must return 409 and send 0 Graph calls)
        calls_before_dup = len(call_log)
        dup_res = client.post(
            "/api/v1/facebook/publish",
            json={
                "social_account_id": account["id"],
                "post_type": "text",
                "scheduled_post_id": scheduled_id,
            },
        )
        assert dup_res.status_code == 409
        assert len(call_log) == calls_before_dup

        # Also block identical direct publish by content fingerprint
        dup_direct = client.post(
            "/api/v1/facebook/publish",
            json={
                "social_account_id": account["id"],
                "post_type": "text",
                "content_id": content_id,
                "user_approved": True,
            },
        )
        assert dup_direct.status_code == 409
        assert len(call_log) == calls_before_dup

        # 5. Photo poster publish (generate real poster then publish via /photos)
        poster_res = client.post(
            "/api/v1/graphics/render",
            json={"headline": "Grand Sale", "template": "bold_promo", "preset": "facebook_square"},
        )
        assert poster_res.status_code == 200
        poster_body = poster_res.json()
        poster_asset_id = poster_body.get("id") or poster_body["asset"]["id"]

        photo_pub = client.post(
            "/api/v1/facebook/publish",
            json={
                "social_account_id": account["id"],
                "post_type": "photo",
                "media_asset_id": poster_asset_id,
                "message": "Check out our new promo poster!",
                "user_approved": True,
            },
        )
        assert photo_pub.status_code == 200
        assert photo_pub.json()["publication"]["platform_post_id"] == "102938475612345_55443322"

        # 6. Manual export fallback bundle
        export_res = client.post(
            "/api/v1/facebook/manual-export",
            json={"content_id": content_id, "media_asset_id": poster_asset_id, "post_type": "photo"},
        )
        assert export_res.status_code == 200
        bundle = export_res.json()["bundle"]
        assert "Sulit printing promos" in bundle["caption_to_copy"]
        assert (app.state.settings.data_dir / bundle["bundle_json_relative_path"]).exists()

        # 7. Expired token blocks publishing with 401
        client.post(
            "/api/v1/facebook/accounts/connect",
            json={
                "page_id": "102938475612345",
                "access_token": secret_token,
                "token_expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
                "verify_live": False,
            },
        )
        expired_res = client.post(
            "/api/v1/facebook/publish",
            json={
                "social_account_id": account["id"],
                "post_type": "text",
                "message": "Should be blocked by expired token",
                "user_approved": True,
            },
        )
        assert expired_res.status_code == 401
    finally:
        mock_http.close()
