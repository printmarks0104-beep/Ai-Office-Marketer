"""Phase 10 Tests: Windows launchers, docs, dependency preflight, and production SPA serving."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_packaging_artifacts_preflight_and_production_spa(app_client):
    client, _app = app_client

    # 1. Verify Windows launchers, docs, and license inventory exist
    for rel in (
        "Start-Agency.bat",
        "Start-Agency.ps1",
        "README.md",
        "docs/OPEN_SOURCE_LICENSES.md",
        "scripts/check_dependencies.py",
        "frontend/dist/index.html",
    ):
        assert (ROOT_DIR / rel).exists(), f"Missing required Phase 10 deliverable: {rel}"

    # 2. Verify dependency preflight script exits 0 and reports ok
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "check_dependencies.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads(proc.stdout)
    assert report["status"] == "ok"
    assert report["docker_required"] is False
    assert report["cuda_required"] is False
    assert report["cloud_api_keys_required"] is False

    # 3. Verify FastAPI serves the built production React SPA at "/"
    home = client.get("/")
    assert home.status_code == 200
    assert "text/html" in home.headers.get("content-type", "")
    assert "root" in home.text
