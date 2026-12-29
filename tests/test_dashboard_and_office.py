"""Dashboard, zero-cloud-credentials startup (Test 1), and 3D AI Office tests."""

from __future__ import annotations


def test_app_runs_without_cloud_credentials(app_client):
    """Acceptance Test 1: Run the application without any cloud API credentials."""
    client, _app = app_client
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_integrity"] is True
    assert body["cloud_credentials_required"] is False
    assert body["timezone"] == "Asia/Manila"


def test_dashboard_summary_live_data(app_client):
    client, _app = app_client
    resp = client.get("/api/v1/dashboard/summary?check_ollama=false")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["agents"]) == 8
    assert len(body["providers"]) == 3
    assert body["budget"]["monthly_limit_php"] == 400.0
    assert body["hardware"]["memory"]["total_gb"] > 0


def test_3d_office_state_and_zero_token_status_update(app_client):
    client, _app = app_client
    state_resp = client.get("/api/v1/office/state")
    assert state_resp.status_code == 200
    state = state_resp.json()
    assert state["token_cost"] == 0
    assert len(state["agents"]) == 8
    assert all("desk" in a and "x" in a["desk"] and "z" in a["desk"] for a in state["agents"])

    update_resp = client.post(
        "/api/v1/office/agents/copywriter/status",
        json={"status": "working", "current_activity": "Drafting 7-day Taglish printing promo"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["status"] == "working"

    refreshed = client.get("/api/v1/office/state").json()
    copywriter = next(a for a in refreshed["agents"] if a["slug"] == "copywriter")
    assert copywriter["status"] == "working"
    assert any("Drafting 7-day Taglish printing promo" in ev["message"] for ev in refreshed["recent_events"])
