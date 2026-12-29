"""Automatic cross-platform hardware detection and Low Resource Mode assessment."""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx
import psutil

from backend.config import AppSettings, ResourceLimitsConfig, load_resource_limits


def _detect_cpu_name() -> str:
    cpu = platform.processor()
    if cpu and cpu.strip():
        return cpu.strip()
    if platform.system() == "Linux":
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.machine() or "Unknown CPU"


def _detect_gpus() -> list[dict[str, Any]]:
    """Detect GPU(s) and VRAM where available without requiring CUDA."""
    gpus: list[dict[str, Any]] = []

    # 1. Try nvidia-smi (works on Windows & Linux with NVIDIA drivers, e.g. GTX 750 Ti)
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            proc = subprocess.run(
                [nvidia_smi, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                for line in proc.stdout.strip().splitlines():
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 3:
                        gpus.append(
                            {
                                "name": parts[0],
                                "vram_total_mb": _safe_int(parts[1]),
                                "vram_free_mb": _safe_int(parts[2]),
                                "source": "nvidia-smi",
                            }
                        )
        except Exception:
            pass

    # 2. Windows fallback via PowerShell CIM (non-NVIDIA or driver without nvidia-smi)
    if not gpus and platform.system() == "Windows":
        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Csv -NoTypeInformation",
                ],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                lines = [l.strip() for l in proc.stdout.strip().splitlines()][1:]
                for line in lines:
                    parts = [p.strip().strip('"') for p in line.split(",")]
                    if parts and parts[0]:
                        vram_bytes = _safe_int(parts[1]) if len(parts) > 1 else None
                        gpus.append(
                            {
                                "name": parts[0],
                                "vram_total_mb": int(vram_bytes / (1024 * 1024)) if vram_bytes else None,
                                "vram_free_mb": None,
                                "source": "windows-cim",
                            }
                        )
        except Exception:
            pass

    return gpus


def _safe_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return None


def _detect_ffmpeg() -> dict[str, Any]:
    binary = shutil.which("ffmpeg")
    if not binary:
        return {"available": False, "path": None, "version": None}
    version_line = None
    try:
        proc = subprocess.run([binary, "-version"], capture_output=True, text=True, timeout=3, check=False)
        if proc.returncode == 0 and proc.stdout:
            version_line = proc.stdout.splitlines()[0].strip()
    except Exception:
        pass
    return {"available": True, "path": binary, "version": version_line}


def _check_ollama(base_url: str) -> dict[str, Any]:
    """Non-blocking reachability check for local Ollama service."""
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                return {
                    "running": True,
                    "base_url": base_url,
                    "installed_models": models,
                }
    except Exception:
        pass
    return {
        "running": False,
        "base_url": base_url,
        "installed_models": [],
    }


def detect_hardware(settings: AppSettings, check_ollama_service: bool = True) -> dict[str, Any]:
    """Inspect real system hardware, storage, OS, and Low Resource Mode status."""
    limits: ResourceLimitsConfig = load_resource_limits(settings)

    vm = psutil.virtual_memory()
    total_ram_mb = round(vm.total / (1024 * 1024))
    available_ram_mb = round(vm.available / (1024 * 1024))
    ram_percent_used = round(vm.percent, 1)

    cpu_freq = psutil.cpu_freq()
    cpu_percent = psutil.cpu_percent(interval=0.1)

    disk_target = settings.data_dir if settings.data_dir.exists() else Path.cwd()
    disk = psutil.disk_usage(str(disk_target))

    gpus = _detect_gpus()
    max_vram_mb = max((g.get("vram_total_mb") or 0 for g in gpus), default=0)

    # Recommend Low Resource Mode on <= 16GB RAM or <= 4GB VRAM / CPU-only machines
    recommend_low_resource = total_ram_mb <= 16896 or max_vram_mb <= 4096
    memory_pressure = available_ram_mb < limits.min_free_ram_mb

    return {
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "architecture": platform.machine(),
            "is_windows": platform.system() == "Windows",
            "python_version": platform.python_version(),
        },
        "cpu": {
            "model": _detect_cpu_name(),
            "physical_cores": psutil.cpu_count(logical=False) or 1,
            "logical_cores": psutil.cpu_count(logical=True) or 1,
            "current_freq_mhz": round(cpu_freq.current, 1) if cpu_freq else None,
            "utilization_percent": round(cpu_percent, 1),
        },
        "memory": {
            "total_mb": total_ram_mb,
            "total_gb": round(total_ram_mb / 1024, 2),
            "available_mb": available_ram_mb,
            "available_gb": round(available_ram_mb / 1024, 2),
            "used_percent": ram_percent_used,
            "min_free_ram_target_mb": limits.min_free_ram_mb,
            "memory_pressure": memory_pressure,
        },
        "gpu": {
            "detected": len(gpus) > 0,
            "cuda_required": False,
            "devices": gpus,
        },
        "disk": {
            "path": str(disk_target),
            "total_gb": round(disk.total / (1024 ** 3), 2),
            "used_gb": round(disk.used / (1024 ** 3), 2),
            "free_gb": round(disk.free / (1024 ** 3), 2),
            "used_percent": round(disk.percent, 1),
        },
        "dependencies": {
            "ffmpeg": _detect_ffmpeg(),
            "ollama": _check_ollama(settings.ollama_base_url) if check_ollama_service else {
                "running": False,
                "base_url": settings.ollama_base_url,
                "installed_models": [],
            },
        },
        "low_resource_mode": {
            "recommended": recommend_low_resource,
            "active": limits.low_resource_mode,
            "limits": limits.model_dump(),
        },
    }
