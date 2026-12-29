"""Centralized Low Resource Mode concurrency, memory-pressure, and emergency-stop guard."""

from __future__ import annotations

import os
import signal
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import AppSettings, load_resource_limits
from backend.models.tables import Agent, AgentTask, ApplicationLog
from backend.services.hardware import detect_hardware


class ResourceLimitExceededError(RuntimeError):
    """Raised when a workload is blocked by concurrency caps, memory pressure, or emergency stop."""

    def __init__(self, message: str, reason: str = "limit_exceeded"):
        super().__init__(message)
        self.reason = reason


class ResourceGuard:
    """Thread-safe coordinator for sequential LLM, video render, and transcription workloads."""

    def __init__(self, settings: AppSettings):
        self.settings = settings
        self._lock = threading.Lock()
        self._active_jobs: dict[str, dict[str, Any]] = {}
        self.emergency_stop_active: bool = False
        self.paused_nonessential: bool = False

    def _slot_limit(self, slot_type: str) -> int:
        limits = load_resource_limits(self.settings)
        mapping = {
            "llm": limits.max_active_llm_requests,
            "video_render": limits.max_active_video_renders,
            "transcription": limits.max_active_transcriptions,
        }
        return max(1, int(mapping.get(slot_type, 1)))

    def _active_count_unlocked(self, slot_type: str) -> int:
        return sum(1 for j in self._active_jobs.values() if j["slot_type"] == slot_type)

    def acquire(
        self,
        slot_type: str,
        label: str,
        *,
        nonessential: bool = False,
        pid: int | None = None,
        simulated_available_ram_mb: int | None = None,
    ) -> str:
        limits = load_resource_limits(self.settings)

        with self._lock:
            if self.emergency_stop_active:
                raise ResourceLimitExceededError(
                    "Heavy tasks are currently halted by Emergency Stop. Click Resume Operations first.",
                    reason="emergency_stop",
                )
            if nonessential and self.paused_nonessential:
                raise ResourceLimitExceededError(
                    "Nonessential tasks are paused to conserve system resources.",
                    reason="paused_nonessential",
                )

            if nonessential and limits.low_resource_mode:
                if simulated_available_ram_mb is not None:
                    avail_mb = simulated_available_ram_mb
                else:
                    avail_mb = detect_hardware(self.settings, check_ollama_service=False)["memory"]["available_mb"]
                if avail_mb < limits.min_free_ram_mb:
                    raise ResourceLimitExceededError(
                        f"Memory pressure detected ({avail_mb} MB free < {limits.min_free_ram_mb} MB reserve). "
                        f"Nonessential task '{label}' paused automatically.",
                        reason="memory_pressure",
                    )

            max_slots = self._slot_limit(slot_type)
            active = self._active_count_unlocked(slot_type)
            if active >= max_slots:
                raise ResourceLimitExceededError(
                    f"Concurrency limit reached for '{slot_type}' ({active}/{max_slots} active). "
                    "Wait for the current task to finish.",
                    reason="concurrency_limit",
                )

            job_id = str(uuid.uuid4())
            self._active_jobs[job_id] = {
                "id": job_id,
                "slot_type": slot_type,
                "label": label,
                "nonessential": nonessential,
                "pid": pid,
                "started_at": datetime.now(timezone.utc).isoformat(),
            }
            return job_id

    def release(self, job_id: str) -> None:
        with self._lock:
            self._active_jobs.pop(job_id, None)

    @contextmanager
    def track(self, slot_type: str, label: str, *, nonessential: bool = False, pid: int | None = None):
        job_id = self.acquire(slot_type, label, nonessential=nonessential, pid=pid)
        try:
            yield job_id
        finally:
            self.release(job_id)

    def set_pause_nonessential(self, paused: bool) -> dict[str, Any]:
        with self._lock:
            self.paused_nonessential = bool(paused)
        return self.get_status(check_ollama=False)

    def emergency_stop_all(self, session: Session) -> dict[str, Any]:
        terminated_pids: list[int] = []
        cleared_jobs: list[dict[str, Any]] = []

        with self._lock:
            self.emergency_stop_active = True
            self.paused_nonessential = True
            for job in list(self._active_jobs.values()):
                cleared_jobs.append(job)
                pid = job.get("pid")
                if isinstance(pid, int) and pid > 0 and pid != os.getpid():
                    try:
                        os.kill(pid, signal.SIGTERM)
                        terminated_pids.append(pid)
                    except OSError:
                        pass
            self._active_jobs.clear()

        # Preserve in-progress agent tasks by returning them cleanly to pending
        reset_tasks = 0
        running_tasks = session.scalars(select(AgentTask).where(AgentTask.status == "in_progress")).all()
        for task in running_tasks:
            task.status = "pending"
            task.error_message = "Paused cleanly by Emergency Stop; ready to resume."
            reset_tasks += 1

        # Reset active 3D Office agents back to idle
        reset_agents = 0
        busy_agents = session.scalars(select(Agent).where(Agent.status == "working")).all()
        for agent in busy_agents:
            agent.status = "idle"
            reset_agents += 1

        session.add(
            ApplicationLog(
                level="WARNING",
                category="resource_guard",
                message=f"Emergency Stop triggered: cleared {len(cleared_jobs)} active jobs, preserved {reset_tasks} tasks as pending.",
                details={"terminated_pids": terminated_pids, "reset_tasks": reset_tasks, "reset_agents": reset_agents},
            )
        )
        session.commit()
        return {
            "status": "stopped",
            "cleared_jobs_count": len(cleared_jobs),
            "terminated_pids": terminated_pids,
            "tasks_preserved_as_pending": reset_tasks,
            "agents_reset_to_idle": reset_agents,
            "guard": self.get_status(check_ollama=False),
        }

    def resume_operations(self, session: Session) -> dict[str, Any]:
        with self._lock:
            self.emergency_stop_active = False
            self.paused_nonessential = False
        session.add(
            ApplicationLog(
                level="INFO",
                category="resource_guard",
                message="Normal operations resumed after pause / emergency stop.",
                details={},
            )
        )
        session.commit()
        return {"status": "resumed", "guard": self.get_status(check_ollama=False)}

    def get_status(self, check_ollama: bool = False) -> dict[str, Any]:
        limits = load_resource_limits(self.settings)
        hw = detect_hardware(self.settings, check_ollama_service=check_ollama)
        with self._lock:
            jobs = list(self._active_jobs.values())
            slots = {
                "llm": {"active": self._active_count_unlocked("llm"), "max": limits.max_active_llm_requests},
                "video_render": {"active": self._active_count_unlocked("video_render"), "max": limits.max_active_video_renders},
                "transcription": {"active": self._active_count_unlocked("transcription"), "max": limits.max_active_transcriptions},
            }
            emergency = self.emergency_stop_active
            paused = self.paused_nonessential

        return {
            "emergency_stop_active": emergency,
            "paused_nonessential": paused,
            "low_resource_mode": limits.low_resource_mode,
            "slots": slots,
            "active_jobs": jobs,
            "hardware": hw,
        }
