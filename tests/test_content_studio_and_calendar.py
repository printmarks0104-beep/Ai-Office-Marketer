"""Phase 5 tests: Content Studio lifecycle, Asia/Manila Content Calendar, duplicate prevention, and expiry sweep."""

from __future__ import annotations


def test_content_studio_draft_duplicate_revision_and_approval(app_client):
    client, _app = app_client

    create = client.post(
        "/api/v1/content",
        json={
            "content_type": "facebook_post",
            "language": "Taglish",
            "headline": "Weekend Tarpaulin Sale",
            "caption": "May event ka this weekend? Same-day tarpaulin printing sa Bacoor!",
            "hashtags": ["#BacoorPrint", "#TarpPH"],
            "call_to_action": "DM us now!",
        },
    )
    assert create.status_code == 200
    draft = create.json()
    assert draft["approval_status"] == "draft"

    # Duplicate as variation
    dup = client.post(f"/api/v1/content/{draft['id']}/duplicate")
    assert dup.status_code == 200
    assert "(Variation)" in dup.json()["headline"]

    # Request revision -> edit -> submit -> approve
    rev = client.post(
        f"/api/v1/content/{draft['id']}/request-revision",
        json={"notes": "Add exact turnaround hours."},
    )
    assert rev.status_code == 200
    assert rev.json()["approval_status"] == "revision_requested"

    sub = client.post(f"/api/v1/content/{draft['id']}/submit-approval")
    assert sub.status_code == 200
    assert sub.json()["approval_status"] == "pending_approval"

    appr = client.post(f"/api/v1/content/{draft['id']}/approve")
    assert appr.status_code == 200
    assert appr.json()["approval_status"] == "approved"


def test_calendar_scheduling_duplicate_prevention_and_expired_sweep(app_client):
    client, _app = app_client

    draft = client.post(
        "/api/v1/content",
        json={
            "headline": "Monday Printing Promo",
            "caption": "Fresh Monday printing deals for Cavite SMEs!",
        },
    ).json()

    # Schedule in Asia/Manila
    sched1 = client.post(
        "/api/v1/calendar/schedule",
        json={
            "content_id": draft["id"],
            "scheduled_for_iso": "2026-12-30T09:00:00+08:00",
            "timezone_name": "Asia/Manila",
        },
    )
    assert sched1.status_code == 200
    post_id = sched1.json()["id"]
    assert "2026-12-30 09:00" in sched1.json()["scheduled_for_manila"]

    # Duplicate scheduling of same active content must be blocked (409)
    sched_dup = client.post(
        "/api/v1/calendar/schedule",
        json={
            "content_id": draft["id"],
            "scheduled_for_iso": "2026-12-31T09:00:00+08:00",
            "timezone_name": "Asia/Manila",
        },
    )
    assert sched_dup.status_code == 409

    # Approve and cancel
    assert client.post(f"/api/v1/calendar/{post_id}/approve").json()["approval_status"] == "approved"
    assert client.post(f"/api/v1/calendar/{post_id}/cancel").json()["publish_status"] == "cancelled"

    # Expired post sweep marks past-expiration scheduled posts as expired
    old_draft = client.post(
        "/api/v1/content",
        json={"headline": "Past Holiday Promo", "caption": "Expired holiday discount!"},
    ).json()
    client.post(
        "/api/v1/calendar/schedule",
        json={
            "content_id": old_draft["id"],
            "scheduled_for_iso": "2020-01-01T09:00:00+08:00",
            "expires_in_hours": 1,
        },
    )
    sweep = client.post("/api/v1/calendar/sweep-expired")
    assert sweep.status_code == 200
    assert sweep.json()["expired_count"] >= 1
