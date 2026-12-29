"""Shared pytest fixtures using an isolated temporary SQLite workspace."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import AppSettings
from backend.main import create_app


@pytest.fixture()
def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Ensure zero cloud API credentials are present (Acceptance Test 1)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)

    settings = AppSettings(data_dir=tmp_path / "lama_test_data")
    app = create_app(settings=settings)
    with TestClient(app) as client:
        yield client, app
