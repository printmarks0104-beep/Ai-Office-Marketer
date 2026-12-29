"""Phase 2 tests: Central AI Router, OpenAI/Claude/Ollama switching, offline fallback, and PHP 400 budget guard."""

from __future__ import annotations

from sqlalchemy import select

from backend.models.tables import AgentTask, UsageRecord
from backend.services.providers import ProviderError, ProviderResponse


class _StubAdapter:
    """Deterministic adapter for testing router behavior without external network calls."""

    def __init__(self, provider_key: str, response_text: str = "OK", fail_with: str | None = None):
        self.provider_key = provider_key
        self.response_text = response_text
        self.fail_with = fail_with
        self.call_count = 0

    def check_health(self, base_url: str, api_key: str | None = None, timeout: int = 5):
        if self.fail_with:
            return {"available": False, "status": "unreachable", "detail": self.fail_with}
        return {"available": True, "status": "healthy", "detail": f"{self.provider_key} stub healthy"}

    def generate(self, *, model_id: str, prompt: str, **kwargs) -> ProviderResponse:
        self.call_count += 1
        if self.fail_with:
            raise ProviderError(self.provider_key, self.fail_with, retryable=True)
        return ProviderResponse(
            text=self.response_text,
            provider_key=self.provider_key,
            model_id=model_id,
            input_tokens=120,
            output_tokens=60,
            latency_ms=15,
        )


def test_credentials_never_exposed_and_claude_requires_explicit_approval(app_client):
    client, _app = app_client

    # Store OpenAI key
    res = client.post("/api/v1/providers/openai/credentials", json={"api_key": "sk-test-secret-987654321"})
    assert res.status_code == 200
    assert "987654321" not in str(res.json())

    # List providers must never expose plaintext key
    providers = client.get("/api/v1/providers").json()["providers"]
    openai_p = next(p for p in providers if p["provider_key"] == "openai")
    assert openai_p["has_credentials"] is True
    assert "sk-test-secret-987654321" not in str(openai_p)

    # Claude cannot be enabled until key AND explicit budget approval are set
    assert client.put("/api/v1/providers/claude", json={"enabled": True}).status_code == 400
    assert client.post("/api/v1/providers/claude/credentials", json={"api_key": "sk-ant-test-123456"}).status_code == 200
    assert client.put("/api/v1/providers/claude", json={"enabled": True}).status_code == 400  # still unapproved

    assert client.put("/api/v1/budget", json={"claude_budget_approved": True}).status_code == 200
    assert client.put("/api/v1/providers/claude", json={"enabled": True}).status_code == 200


def test_switch_between_all_providers_blocks_silent_paid_switch(app_client):
    """Acceptance Test 11: Switch between Ollama, OpenAI, and Claude while preserving context."""
    client, _app = app_client

    # Enable OpenAI and Claude properly
    client.post("/api/v1/providers/openai/credentials", json={"api_key": "sk-openai-12345"})
    client.put("/api/v1/providers/openai", json={"enabled": True})
    client.post("/api/v1/providers/claude/credentials", json={"api_key": "sk-claude-12345"})
    client.put("/api/v1/budget", json={"claude_budget_approved": True})
    client.put("/api/v1/providers/claude", json={"enabled": True})

    # Silent switch to paid provider must be blocked (403)
    blocked = client.post(
        "/api/v1/providers/switch",
        json={"target_provider": "openai", "confirm_paid_switch": False},
    )
    assert blocked.status_code == 403

    # Confirmed switch to OpenAI preserves task context
    ctx = {"campaign": "7-day printing promo", "step": 2}
    ok_openai = client.post(
        "/api/v1/providers/switch",
        json={"target_provider": "openai", "task_context": ctx, "confirm_paid_switch": True},
    )
    assert ok_openai.status_code == 200
    assert ok_openai.json()["preserved_context"] == ctx

    # Switch to Claude
    ok_claude = client.post(
        "/api/v1/providers/switch",
        json={"target_provider": "claude", "task_context": ctx, "confirm_paid_switch": True},
    )
    assert ok_claude.status_code == 200
    assert ok_claude.json()["provider_key"] == "claude"

    # Switch back to free local Ollama without needing paid confirmation
    ok_ollama = client.post(
        "/api/v1/providers/switch",
        json={"target_provider": "ollama", "task_context": ctx},
    )
    assert ok_ollama.status_code == 200
    assert ok_ollama.json()["provider_key"] == "ollama"


def test_offline_local_fallback_and_pending_task_preservation(app_client):
    """Acceptance Test 12: Disconnect internet -> fallback to Ollama; if all fail -> save pending task."""
    client, app = app_client
    router = app.state.ai_router

    client.post("/api/v1/providers/openai/credentials", json={"api_key": "sk-openai-offline-test"})
    client.put("/api/v1/providers/openai", json={"enabled": True})

    # Simulate internet disconnected (OpenAI network failure) while Ollama is alive locally
    router.adapters["openai"] = _StubAdapter("openai", fail_with="Network unreachable")
    router.adapters["ollama"] = _StubAdapter("ollama", response_text="Sulit printing promo sa Bacoor!")

    res = client.post(
        "/api/v1/ai/test-generate",
        json={"prompt": "Write a Taglish printing promo", "provider": "openai", "allow_local_fallback": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["provider_key"] == "ollama"
    assert body["used_local_fallback"] is True
    assert body["estimated_cost_php"] == 0.0

    # Now simulate BOTH cloud and Ollama unavailable -> task must be saved as pending in SQLite
    router.adapters["ollama"] = _StubAdapter("ollama", fail_with="Ollama service stopped")
    fail_res = client.post(
        "/api/v1/ai/test-generate",
        json={"prompt": "Save this prompt when offline", "provider": "openai", "allow_local_fallback": True},
    )
    assert fail_res.status_code == 503
    saved_task_id = fail_res.json()["detail"]["saved_task_id"]
    assert saved_task_id

    with app.state.db_manager.SessionLocal() as session:
        task = session.scalars(select(AgentTask).where(AgentTask.id == saved_task_id)).first()
        assert task is not None
        assert task.status == "pending"
        assert task.input_payload["prompt"] == "Save this prompt when offline"


def test_budget_blocking_before_paid_request_and_increase_confirmation(app_client):
    """Acceptance Test 13: Reject paid API request BEFORE sending when 90% ceiling would be breached."""
    client, app = app_client
    router = app.state.ai_router

    client.post("/api/v1/providers/openai/credentials", json={"api_key": "sk-openai-budget-test"})
    client.put("/api/v1/providers/openai", json={"enabled": True})

    openai_stub = _StubAdapter("openai", response_text="Should never be called when over 90%")
    router.adapters["openai"] = openai_stub

    # Seed monthly usage at PHP 360.00 (exact 90% hard-stop ceiling of PHP 400.00)
    with app.state.db_manager.SessionLocal() as session:
        session.add(
            UsageRecord(
                provider_key="openai",
                model_id="gpt-4o-mini",
                agent_slug="copywriter",
                input_tokens=100000,
                output_tokens=50000,
                estimated_cost_usd=6.2069,
                estimated_cost_php=360.0,
            )
        )
        session.commit()

    # Attempt paid OpenAI request -> MUST be rejected BEFORE calling OpenAI adapter
    blocked = client.post(
        "/api/v1/ai/test-generate",
        json={"prompt": "Generate ad copy", "provider": "openai"},
    )
    assert blocked.status_code == 402
    assert openai_stub.call_count == 0  # Strictly zero paid requests sent!

    # Increasing monthly spending limit requires explicit confirmation
    no_confirm = client.put("/api/v1/budget", json={"monthly_limit_php": 500.0, "confirm_increase": False})
    assert no_confirm.status_code == 400

    with_confirm = client.put("/api/v1/budget", json={"monthly_limit_php": 500.0, "confirm_increase": True})
    assert with_confirm.status_code == 200
    assert with_confirm.json()["monthly_limit_php"] == 500.0


def test_router_structured_review_classify_and_reconciliation(app_client):
    client, app = app_client
    router = app.state.ai_router

    router.adapters["ollama"] = _StubAdapter(
        "ollama",
        response_text='{"approved": true, "issues": [], "suggestions": ["Add store hours"]}',
    )
    review = router.review_content("Tarpaulin printing PHP 25/sq ft!", provider="ollama")
    assert review["valid_json"] is True
    assert review["structured"]["approved"] is True

    router.adapters["ollama"] = _StubAdapter(
        "ollama",
        response_text='{"category": "copywriting", "confidence": 0.95, "recommended_agent": "copywriter"}',
    )
    cls = router.classify_task("Write 7 Taglish captions for our printing shop", provider="ollama")
    assert cls["valid_json"] is True
    assert cls["structured"]["recommended_agent"] == "copywriter"

    reconcile = client.post(
        "/api/v1/budget/reconcile",
        json={"provider_key": "openai", "billed_usd": 1.25, "note": "Monthly invoice check"},
    )
    assert reconcile.status_code == 200
    assert reconcile.json()["provider_billed_usd"] == 1.25
