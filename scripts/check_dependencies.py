"""First-run dependency & hardware preflight checker for Local AI Marketing Agency (Windows 10/11 & Linux)."""

from __future__ import annotations

import importlib.util
import json
import platform
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def _check_python_module(mod_name: str) -> bool:
    return importlib.util.find_spec(mod_name) is not None


def run_preflight() -> dict:
    py_ok = sys.version_info >= (3, 10)
    required_modules = [
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "pydantic",
        "PIL",
        "cv2",
        "httpx",
        "psutil",
        "cryptography",
    ]
    missing_modules = [m for m in required_modules if not _check_python_module(m)]

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    ollama_bin = shutil.which("ollama")
    frontend_dist = (ROOT_DIR / "frontend" / "dist" / "index.html").exists()
    faster_whisper_installed = _check_python_module("faster_whisper")
    keyring_installed = _check_python_module("keyring")

    ram_gb = None
    try:
        import psutil  # type: ignore

        ram_gb = round(psutil.virtual_memory().total / (1024**3), 2)
    except Exception:
        pass

    mandatory_ok = py_ok and not missing_modules and bool(ffmpeg_path) and bool(ffprobe_path)

    return {
        "status": "ok" if mandatory_ok else "missing_dependencies",
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "python_ok": py_ok,
        "ram_total_gb": ram_gb,
        "low_resource_mode_recommended": True if (ram_gb is None or ram_gb <= 16.5) else False,
        "mandatory": {
            "python_packages_ok": len(missing_modules) == 0,
            "missing_python_packages": missing_modules,
            "ffmpeg": ffmpeg_path or "MISSING",
            "ffprobe": ffprobe_path or "MISSING",
        },
        "optional": {
            "frontend_production_build": frontend_dist,
            "ollama_cli": ollama_bin or "not_found_on_path",
            "faster_whisper": faster_whisper_installed,
            "os_keyring": keyring_installed,
        },
        "docker_required": False,
        "cuda_required": False,
        "cloud_api_keys_required": False,
    }


if __name__ == "__main__":
    result = run_preflight()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["status"] == "ok" else 1)
