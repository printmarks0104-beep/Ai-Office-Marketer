"""Centralized application configuration and persisted resource limits."""

from __future__ import annotations

import json
import os
from pathlib import Path
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path(os.environ.get("LAMA_DATA_DIR", str(BASE_DIR / "data")))


class ResourceLimitsConfig(BaseModel):
    """Configurable Low Resource Mode and concurrency limits."""

    low_resource_mode: bool = True
    max_active_llm_requests: int = Field(default=1, ge=1, le=4)
    max_active_video_renders: int = Field(default=1, ge=1, le=2)
    max_active_transcriptions: int = Field(default=1, ge=1, le=2)
    llm_context_limit: int = Field(default=4096, ge=1024, le=32768)
    min_free_ram_mb: int = Field(default=3072, ge=512, le=16384)
    pause_nonessential_on_memory_pressure: bool = True
    default_video_preview_resolution: str = Field(default="720p", pattern="^(720p|1080p)$")


class AppSettings(BaseModel):
    """Runtime settings for Local AI Marketing Agency."""

    app_name: str = "Local AI Marketing Agency"
    version: str = "1.0.0-phase1"
    default_timezone: str = "Asia/Manila"
    data_dir: Path = DEFAULT_DATA_DIR
    ollama_base_url: str = os.environ.get("LAMA_OLLAMA_URL", "http://127.0.0.1:11434")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "agency.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path}"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def resource_limits_path(self) -> Path:
        return self.data_dir / "resource_limits.json"

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)


def get_settings(data_dir: Path | None = None) -> AppSettings:
    resolved_dir = data_dir or Path(os.environ.get("LAMA_DATA_DIR", str(DEFAULT_DATA_DIR)))
    settings = AppSettings(data_dir=resolved_dir)
    settings.ensure_directories()
    return settings


def load_resource_limits(settings: AppSettings) -> ResourceLimitsConfig:
    path = settings.resource_limits_path
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return ResourceLimitsConfig.model_validate(raw)
        except Exception:
            pass
    default_cfg = ResourceLimitsConfig()
    save_resource_limits(settings, default_cfg)
    return default_cfg


def save_resource_limits(settings: AppSettings, config: ResourceLimitsConfig) -> ResourceLimitsConfig:
    settings.ensure_directories()
    settings.resource_limits_path.write_text(
        json.dumps(config.model_dump(), indent=2),
        encoding="utf-8",
    )
    return config
