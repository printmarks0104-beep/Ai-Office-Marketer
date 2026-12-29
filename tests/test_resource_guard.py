"""Phase 9 Tests: Centralized ResourceGuard concurrency limits, memory-pressure pause, and Emergency Stop."""

from __future__ import annotations

import pytest

from backend.models.tables import Agent, AgentTask
from backend.services.resource_guard import ResourceGuard, ResourceLimitExceededError


def test_resource_guard_concurrency_memory_pressure_and_emergency_stop(app_client):
    client, app = app_client
    guard = ResourceGuard(app.state.settings)
    app.state.resource_guard = guard

    # 1. Concurrency cap enforcement (default max_active_video_renders = 1)
    job1 = guard.acquire("video_render", "Render Reel #1")
    with pytest.raises(ResourceLimitExceededError) as exc_info:
        guard.acquire("video_render", "Render Reel #2")
    assert exc_info.value.reason == "concurrency_limit"

    # Releasing slot allows next sequential render
    guard.release(job1)
    job2 = guard.acquire("video_render", "Render Reel #2")
    guard.release(job2)

    # 2. Memory pressure pauses nonessential tasks (< 3072 MB default reserve)
    with pytest.raises(ResourceLimitExceededError) as mem_exc:
        guard.acquire("llm", "Background trend scan", nonessential=True, simulated_available_ram_mb=1024)
    assert mem_exc.value.reason == "memory_pressure"

    # 3. Emergency Stop halts active jobs, preserves in_progress tasks as pending, resets agents to idle
    active_job = guard.acquire("llm", "Campaign Generation")
    with app.state.db_manager.SessionLocal() as session:
        session.add(
            AgentTask(
                agent_slug="copywriter",
                title="Write promo copy",
                status="in_progress",
            )
        )
        agent = session.query(Agent).filter(Agent.slug == "copywriter").first()
        agent.status = "working"
        session.commit()

    stop_res = client.post("/api/v1/system/resources/emergency-stop")
    assert stop_res.status_code == 200
    body = stop_res.json()
    assert body["status"] == "stopped"
    assert body["cleared_jobs_count"] == 1
    assert body["tasks_preserved_as_pending"] >= 1
    assert body["agents_reset_to_idle"] >= 1
    assert body["guard"]["emergency_stop_active"] is True

    # New tasks blocked while emergency stop is active
    with pytest.raises(ResourceLimitExceededError) as stop_exc:
        guard.acquire("llm", "Blocked request")
    assert stop_exc.value.reason == "emergency_stop"

    # 4. Resume restores normal sequential operation
    resume_res = client.post("/api/v1/system/resources/resume")
    assert resume_res.status_code == 200
    assert resume_res.json()["guard"]["emergency_stop_active"] is False

    job3 = guard.acquire("llm", "Resumed request")
    guard.release(job3)
    assert active_job != job3
