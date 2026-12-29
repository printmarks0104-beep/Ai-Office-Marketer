"""Hardware detection and configurable Low Resource Mode tests."""

from __future__ import annotations


def test_hardware_detection_endpoint(app_client):
    client, _app = app_client
    resp = client.get("/api/v1/system/hardware?check_ollama=false")
    assert resp.status_code == 200
    data = resp.json()

    assert data["os"]["system"]
    assert data["cpu"]["logical_cores"] >= 1
    assert data["memory"]["total_mb"] > 0
    assert data["memory"]["available_mb"] > 0
    assert data["disk"]["total_gb"] > 0
    assert data["gpu"]["cuda_required"] is False
    assert "low_resource_mode" in data
    assert data["low_resource_mode"]["limits"]["llm_context_limit"] == 4096
    assert data["low_resource_mode"]["limits"]["min_free_ram_mb"] == 3072


def test_update_low_resource_limits_persists(app_client):
    client, _app = app_client
    payload = {
        "low_resource_mode": True,
        "max_active_llm_requests": 1,
        "max_active_video_renders": 1,
        "max_active_transcriptions": 1,
        "llm_context_limit": 2048,
        "min_free_ram_mb": 4096,
        "pause_nonessential_on_memory_pressure": True,
        "default_video_preview_resolution": "720p",
    }
    put_resp = client.put("/api/v1/system/resource-limits", json=payload)
    assert put_resp.status_code == 200
    assert put_resp.json()["limits"]["llm_context_limit"] == 2048

    get_resp = client.get("/api/v1/system/resource-limits")
    assert get_resp.status_code == 200
    assert get_resp.json()["min_free_ram_mb"] == 4096
