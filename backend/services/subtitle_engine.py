"""Independent Subtitle Engine (Faster-Whisper CPU INT8 ready + SRT generation & export)."""

from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any

TRANSCRIPTION_LOCK = threading.Lock()


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours = ms_total // 3_600_000
    minutes = (ms_total % 3_600_000) // 60_000
    secs = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def build_srt_content(segments: list[dict[str, Any]]) -> str:
    """Serialize timed subtitle segments into standard SRT format."""
    blocks = []
    for idx, seg in enumerate(segments, start=1):
        start = _format_srt_ts(float(seg.get("start", 0.0)))
        end = _format_srt_ts(float(seg.get("end", 2.0)))
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        blocks.append(f"{idx}\n{start} --> {end}\n{text}\n")
    return "\n".join(blocks).strip() + ("\n" if blocks else "")


def generate_subtitles_srt(
    *,
    output_dir: Path,
    source_video_path: Path | None = None,
    script_lines: list[str] | None = None,
    language: str = "tl",
    model_size: str = "tiny",
    seconds_per_line: float = 2.5,
) -> dict[str, Any]:
    """Generate an SRT subtitle file independently from video rendering.

    Uses Faster-Whisper (tiny/base, CPU INT8) when installed and a source video with audio is provided;
    otherwise generates timed SRT cues from provided script lines for immediate CutFlow/FFmpeg burn-in.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    segments: list[dict[str, Any]] = []
    engine_used = "timed_script"

    with TRANSCRIPTION_LOCK:
        if source_video_path and source_video_path.exists() and not script_lines:
            try:
                from faster_whisper import WhisperModel  # type: ignore

                chosen_model = "base" if model_size == "base" else "tiny"
                model = WhisperModel(chosen_model, device="cpu", compute_type="int8")
                raw_segments, _info = model.transcribe(
                    str(source_video_path),
                    language=language if language in ("en", "tl") else None,
                    vad_filter=True,
                )
                for seg in raw_segments:
                    segments.append({"start": seg.start, "end": seg.end, "text": seg.text.strip()})
                engine_used = f"faster-whisper-{chosen_model}-int8"
            except Exception:
                # Graceful fallback when faster-whisper isn't installed or clip has silent audio
                segments = []

        if not segments:
            lines = [l.strip() for l in (script_lines or []) if l.strip()]
            if not lines:
                lines = ["Promo Reel — Edit captions in CutFlow or Subtitle Studio."]
            cursor = 0.0
            for line in lines:
                segments.append({"start": cursor, "end": round(cursor + seconds_per_line, 2), "text": line})
                cursor = round(cursor + seconds_per_line, 2)

    srt_text = build_srt_content(segments)
    filename = f"subtitles_{uuid.uuid4().hex[:10]}.srt"
    srt_path = (output_dir / filename).resolve()
    srt_path.write_text(srt_text, encoding="utf-8")

    return {
        "filename": filename,
        "relative_path": f"subtitles/{filename}",
        "srt_path": str(srt_path),
        "engine_used": engine_used,
        "language": language,
        "segment_count": len(segments),
        "segments": segments,
        "srt_preview": srt_text,
    }
