"""Phase 3 tests: Taglish captions (Test 3), 7-day campaign orchestration (Test 4), and restart recovery (Test 14)."""

from __future__ import annotations

import json

from sqlalchemy import select

from backend.models.tables import Agent, AgentTask, Business, GeneratedContent, ScheduledPost
from backend.services.providers import ProviderResponse


class _Phase3StubAdapter:
    def __init__(self, payload_fn):
        self.payload_fn = payload_fn

    def check_health(self, base_url: str, api_key: str | None = None, timeout: int = 5):
        return {"available": True, "status": "healthy", "detail": "ok"}

    def generate(self, *, model_id: str, prompt: str, json_mode: bool = False, **kwargs) -> ProviderResponse:
        text = self.payload_fn(prompt, json_mode)
        return ProviderResponse(
            text=text,
            provider_key="ollama",
            model_id=model_id,
            input_tokens=150,
            output_tokens=100,
            latency_ms=10,
        )


def test_generate_natural_taglish_caption_and_duplicate_detection(app_client):
    """Acceptance Test 3: Generate a natural Taglish caption grounded in saved business data."""
    client, app = app_client

    with app.state.db_manager.SessionLocal() as session:
        session.add(Business(name="Bacoor Print Hub", industry="Printing Services", address="Bacoor, Cavite"))
        session.commit()

    taglish_json = json.dumps(
        {
            "headline": "Sulit na Tarpaulin Printing sa Bacoor!",
            "caption": "Kailangan ng malinaw na tarp o stickers para sa event o negosyo mo? Tara na sa Bacoor Print Hub!",
            "hashtags": ["#BacoorPrintHub", "#PrintingPH", "#CaviteBusiness"],
            "call_to_action": "Message us today para sa quote!",
        }
    )
    app.state.ai_router.adapters["ollama"] = _Phase3StubAdapter(lambda _p, _j: taglish_json)

    res1 = client.post(
        "/api/v1/captions/generate",
        json={"topic": "Tarpaulin printing promo", "language": "Taglish"},
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["language"] == "Taglish"
    assert "Bacoor Print Hub" in body1["caption"]
    assert body1["qa_status"] == "pending"

    # Generating exact same caption again flags duplicate automatically
    res2 = client.post(
        "/api/v1/captions/generate",
        json={"topic": "Tarpaulin printing promo", "language": "Taglish"},
    )
    assert res2.status_code == 200
    assert res2.json()["qa_status"] == "flagged_duplicate"


def test_seven_day_campaign_orchestration_and_3d_office_updates(app_client):
    """Acceptance Test 4: Create and run a 7-day campaign across all 8 AI employees."""
    client, app = app_client
    app.state.ai_router.adapters["ollama"] = _Phase3StubAdapter(
        lambda prompt, _j: "Completed local campaign step grounded in saved business facts."
    )

    plan_res = client.post(
        "/api/v1/campaigns/plan-7day",
        json={
            "name": "Printing Shop 7-Day Push",
            "objective": "Create a seven-day promotional campaign for our printing business.",
            "language": "Taglish",
        },
    )
    assert plan_res.status_code == 200
    plan = plan_res.json()
    assert plan["task_count"] == 8
    campaign_id = plan["campaign_id"]

    run_res = client.post(f"/api/v1/campaigns/{campaign_id}/run", json={})
    assert run_res.status_code == 200
    result = run_res.json()
    assert result["status"] == "completed_awaiting_approval"
    assert result["completed_tasks"] == 8
    assert result["total_tasks"] == 8

    # Verify 7 content drafts and 7 scheduled Asia/Manila slots were generated
    with app.state.db_manager.SessionLocal() as session:
        drafts = session.scalars(select(GeneratedContent).where(GeneratedContent.campaign_id == campaign_id)).all()
        slots = session.scalars(select(ScheduledPost).where(ScheduledPost.campaign_id == campaign_id)).all()
        agents = session.scalars(select(Agent)).all()
        assert len(drafts) == 7
        assert len(slots) == 7
        assert all(s.timezone_name == "Asia/Manila" for s in slots)
        assert all(s.approval_status == "pending_approval" for s in slots)
        # All 8 employees should reflect completed status in the 3D Virtual Office
        assert all(a.status == "completed" for a in agents)


def test_restart_recovery_resets_interrupted_tasks(app_client):
    """Acceptance Test 14: Recover pending/interrupted tasks after application restart."""
    client, app = app_client

    with app.state.db_manager.SessionLocal() as session:
        interrupted = AgentTask(
            agent_slug="video_editor",
            title="Render 9:16 promo Reel",
            status="in_progress",
            input_payload={"preset": "720p"},
        )
        session.add(interrupted)
        session.commit()
        task_id = interrupted.id

    rec_res = client.post("/api/v1/tasks/recover")
    assert rec_res.status_code == 200
    body = rec_res.json()
    assert body["recovered_count"] >= 1
    assert task_id in body["recovered_task_ids"]

    with app.state.db_manager.SessionLocal() as session:
        t = session.scalars(select(AgentTask).where(AgentTask.id == task_id)).first()
        assert t is not None
        assert t.status == "pending"
        assert "restart" in t.error_message.lower()


def test_task_cancel_and_retry(app_client):
    client, app = app_client
    with app.state.db_manager.SessionLocal() as session:
        t = AgentTask(agent_slug="copywriter", title="Retryable caption", status="pending", max_retries=2)
        session.add(t)
        session.commit()
        task_id = t.id

    c_res = client.post(f"/api/v1/tasks/{task_id}/cancel")
    assert c_res.status_code == 200
    assert c_res.json()["status"] == "cancelled"

    r_res = client.post(f"/api/v1/tasks/{task_id}/retry")
    assert r_res.status_code == 200
    assert r_res.json()["status"] == "pending"
    assert r_res.json()["retry_count"] == 1
