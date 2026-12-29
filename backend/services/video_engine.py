"""Local CPU-first FFmpeg Video & Reels Production Engine with CutFlow-AI-Studio Bridge.

Enhancements over browser-only editing for Ryzen 3 / GTX 750 Ti / 16 GB RAM:
  - Strictly sequential FFmpeg rendering (1 active render lock)
  - 720p low-resource preview & 1080p final H.264 30 FPS export
  - Automatic 9:16 vertical Reel reframing, 16:9 landscape, and 1:1 square
  - Clip trimming, scene/duration probing via ffprobe, optional burned-in SRT subtitles
  - Mandatory output MP4 validation before marking any render complete
  - CutFlow-AI-Studio project JSON export & local server bridge detection
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any

import httpx

RENDER_LOCK = threading.Lock()

RESOLUTION_MAP: dict[tuple[str, str], tuple[int, int]] = {
    ("9:16", "720p"): (720, 1280),
    ("9:16", "1080p"): (1080, 1920),
    ("16:9", "720p"): (1280, 720),
    ("16:9", "1080p"): (1920, 1080),
    ("1:1", "720p"): (720, 720),
    ("1:1", "1080p"): (1080, 1080),
}


def probe_video(video_path: Path) -> dict[str, Any]:
    """Validate a video file via ffprobe and return dimensions, codec, and duration."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not video_path.exists():
        return {"valid": False, "error": "ffprobe unavailable or file missing"}

    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,codec_name,r_frame_rate",
            "-show_entries",
            "format=duration,size",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        return {"valid": False, "error": proc.stderr.strip() or "ffprobe failed"}

    try:
        data = json.loads(proc.stdout)
        streams = data.get("streams", [])
        fmt = data.get("format", {})
        if not streams:
            return {"valid": False, "error": "No video stream found"}
        v0 = streams[0]
        size_bytes = int(fmt.get("size") or video_path.stat().st_size)
        return {
            "valid": size_bytes > 0 and int(v0.get("width", 0)) > 0 and int(v0.get("height", 0)) > 0,
            "width": int(v0.get("width", 0)),
            "height": int(v0.get("height", 0)),
            "codec": v0.get("codec_name", ""),
            "duration_sec": round(float(fmt.get("duration") or 0.0), 2),
            "size_bytes": size_bytes,
        }
    except Exception as exc:
        return {"valid": False, "error": str(exc)}


def render_vertical_or_format_video(
    *,
    source_path: Path,
    output_dir: Path,
    aspect_ratio: str = "9:16",
    resolution: str = "720p",
    fps: int = 30,
    trim_start: float = 0.0,
    trim_end: float | None = None,
    subtitle_srt_path: Path | None = None,
    logo_path: Path | None = None,
    low_resource_mode: bool = True,
) -> dict[str, Any]:
    """Execute a sequential, CPU-first H.264 FFmpeg render and validate the output MP4."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed or not on PATH.")
    if not source_path.exists():
        raise FileNotFoundError(f"Source video not found: {source_path}")

    target_w, target_h = RESOLUTION_MAP.get((aspect_ratio, resolution), (720, 1280))
    output_dir.mkdir(parents=True, exist_ok=True)
    out_filename = f"reel_{uuid.uuid4().hex[:10]}_{resolution}.mp4"
    out_path = (output_dir / out_filename).resolve()

    # Scale-and-crop center reframing filter for crisp 9:16 / 16:9 / 1:1 output
    vf_parts = [
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase",
        f"crop={target_w}:{target_h}",
        f"fps={fps}",
    ]

    if subtitle_srt_path and subtitle_srt_path.exists():
        # Escape colons/backslashes for FFmpeg subtitles filter
        escaped_srt = str(subtitle_srt_path).replace("\\", "/").replace(":", "\\:")
        vf_parts.append(
            f"subtitles='{escaped_srt}':force_style='FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2'"
        )

    cmd = [ffmpeg, "-y"]
    if trim_start > 0:
        cmd.extend(["-ss", str(trim_start)])
    cmd.extend(["-i", str(source_path)])
    if trim_end is not None and trim_end > trim_start:
        cmd.extend(["-t", str(round(trim_end - trim_start, 3))])

    if logo_path and logo_path.exists():
        cmd.extend(["-i", str(logo_path)])
        filter_complex = (
            f"[0:v]{','.join(vf_parts)}[base];"
            f"[1:v]scale={max(64, target_w // 6)}:-1[lg];"
            f"[base][lg]overlay=W-w-24:24[vout]"
        )
        cmd.extend(["-filter_complex", filter_complex, "-map", "[vout]", "-map", "0:a?"])
    else:
        cmd.extend(["-vf", ",".join(vf_parts)])

    preset = "veryfast" if low_resource_mode else "medium"
    threads = "2" if low_resource_mode else "0"
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            preset,
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            threads,
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )

    with RENDER_LOCK:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)

    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {proc.stderr[-400:]}")

    validation = probe_video(out_path)
    if not validation.get("valid"):
        raise RuntimeError(f"Rendered video failed validation: {validation.get('error')}")

    return {
        "filename": out_filename,
        "relative_path": f"videos/{out_filename}",
        "output_path": str(out_path),
        "validated": True,
        "probe": validation,
    }


def check_cutflow_bridge(cutflow_url: str = "http://127.0.0.1:3000") -> dict[str, Any]:
    """Check if the user's local CutFlow-AI-Studio web app is running."""
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(cutflow_url)
            if resp.status_code < 500:
                return {
                    "connected": True,
                    "url": cutflow_url,
                    "repo": "printmarks0104-beep/CutFlow-AI-Studio",
                    "detail": "CutFlow AI Studio local instance detected.",
                }
    except Exception:
        pass
    return {
        "connected": False,
        "url": cutflow_url,
        "repo": "printmarks0104-beep/CutFlow-AI-Studio",
        "detail": "CutFlow AI Studio not running on port 3000; built-in FFmpeg + SRT pipeline is active.",
    }


def export_cutflow_project_manifest(project_name: str, aspect_ratio: str, resolution: str, fps: int, timeline_config: dict[str, Any], srt_path: str = "") -> dict[str, Any]:
    """Generate a CutFlow-AI-Studio compatible project manifest for seamless handoff."""
    w, h = RESOLUTION_MAP.get((aspect_ratio, resolution), (720, 1280))
    return {
        "schema": "cutflow-ai-studio/v1",
        "projectName": project_name,
        "canvas": {"width": w, "height": h, "fps": fps, "aspectRatio": aspect_ratio},
        "tracks": {
            "video": timeline_config.get("clips", []),
            "subtitles": {"srtPath": srt_path, "style": timeline_config.get("subtitle_style", "bold_center")},
            "audio": timeline_config.get("audio_tracks", []),
        },
        "aiEditReferenceStyle": timeline_config.get("reference_style", "marketing_reel_fast_cut"),
    }
