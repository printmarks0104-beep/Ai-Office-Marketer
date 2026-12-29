"""Database schema, seeding, and backup/restore tests (Acceptance Test 20)."""

from __future__ import annotations

from sqlalchemy import inspect, select

from backend.models.tables import Agent, ApiProvider, BudgetSetting, Business
from backend.services.seed import seed_initial_data

EXPECTED_TABLES = {
    "businesses",
    "brand_settings",
    "campaigns",
    "agents",
    "agent_tasks",
    "generated_content",
    "media_assets",
    "video_projects",
    "social_accounts",
    "scheduled_posts",
    "publication_records",
    "api_providers",
    "usage_records",
    "budget_settings",
    "automation_schedules",
    "analytics",
    "application_logs",
}


def test_all_17_tables_created(app_client):
    _client, app = app_client
    inspector = inspect(app.state.db_manager.engine)
    existing = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(existing), f"Missing tables: {EXPECTED_TABLES - existing}"


def test_seed_defaults_and_idempotency(app_client):
    _client, app = app_client
    db_manager = app.state.db_manager

    with db_manager.SessionLocal() as session:
        agents = session.scalars(select(Agent)).all()
        assert len(agents) == 8

        providers = {p.provider_key: p for p in session.scalars(select(ApiProvider)).all()}
        assert set(providers.keys()) == {"openai", "claude", "ollama"}
        assert providers["ollama"].enabled is True
        assert providers["ollama"].is_default_offline is True
        assert providers["openai"].is_default_cloud is True
        assert providers["claude"].enabled is False

        budget = session.scalars(select(BudgetSetting)).first()
        assert budget is not None
        assert budget.monthly_limit_php == 400.0
        assert budget.openai_allocation_php == 300.0
        assert budget.claude_allocation_php == 100.0
        assert budget.ollama_allocation_php == 0.0
        assert budget.warn_threshold_pct == 70.0
        assert budget.stop_threshold_pct == 90.0
        assert budget.reserve_pct == 10.0

        # Calling seed again must be idempotent
        second_pass = seed_initial_data(session)
        assert second_pass == {"created_agents": 0, "created_providers": 0, "created_budget": 0}


def test_database_backup_and_restore_roundtrip(app_client):
    """Acceptance Test 20: Backup and restore the SQLite database safely."""
    client, app = app_client
    db_manager = app.state.db_manager

    # 1. Insert a real business record
    with db_manager.SessionLocal() as session:
        biz = Business(name="Bacoor Print Hub", industry="Printing Services")
        session.add(biz)
        session.commit()

    # 2. Trigger backup via API
    backup_resp = client.post("/api/v1/system/database/backup", json={"label": "test_roundtrip"})
    assert backup_resp.status_code == 200
    backup_filename = backup_resp.json()["backup"]["filename"]

    # 3. Delete the business record to simulate accidental data loss
    with db_manager.SessionLocal() as session:
        biz = session.scalars(select(Business).where(Business.name == "Bacoor Print Hub")).first()
        assert biz is not None
        session.delete(biz)
        session.commit()

    with db_manager.SessionLocal() as session:
        assert session.scalars(select(Business).where(Business.name == "Bacoor Print Hub")).first() is None

    # 4. Path traversal attempt must be rejected
    bad_resp = client.post("/api/v1/system/database/restore", json={"filename": "../agency.db"})
    assert bad_resp.status_code == 400

    # 5. Restore from verified backup
    restore_resp = client.post("/api/v1/system/database/restore", json={"filename": backup_filename})
    assert restore_resp.status_code == 200
    assert restore_resp.json()["restore"]["integrity"] == "ok"

    # 6. Verify deleted business record is restored
    with db_manager.SessionLocal() as session:
        restored = session.scalars(select(Business).where(Business.name == "Bacoor Print Hub")).first()
        assert restored is not None
        assert restored.industry == "Printing Services"
