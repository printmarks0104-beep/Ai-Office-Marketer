"""Phase 6 tests: Vertical 9:16 Reel editing (Test 6), SRT Subtitles (Test 7), and Save/Reopen Video Project (Test 8)."""

from __future__ import annotations

import shutil
import subprocess


def test_video_project_save_reopen_subtitles_and_vertical_reel_render(app_client):
    """Acceptance Tests 6, 7, and 8: Create & reopen project, generate SRT subtitles, and render validated 9:16 Reel."""
    client, app = app_client
    settings = app.state.settings

    # 1. Synthesize a real 2-second 1280x720 landscape source clip via FFmpeg
    src_dir = settings.media_dir / "source_clips"
    src_dir.mkdir(parents=True, exist_ok=True)
    src_video = src_dir / "sample_landscape.mp4"
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "FFmpeg must be installed for Phase 6 tests"

    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=1280x720:d=2",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            "2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(src_video),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Failed to create sample clip: {proc.stderr}"

    # 2. Acceptance Test 8: Save and reopen a video project (with CutFlow manifest)
    create_res = client.post(
        "/api/v1/video/projects",
        json={
            "name": "PrintMarks Vertical Promo Reel",
            "aspect_ratio": "9:16",
            "resolution": "720p",
            "fps": 30,
            "timeline_config": {"reference_style": "marketing_reel_fast_cut"},
        },
    )
    assert create_res.status_code == 200
    proj_id = create_res.json()["id"]

    reopen_res = client.get(f"/api/v1/video/projects/{proj_id}")
    assert reopen_res.status_code == 200
    reopened = reopen_res.json()
    assert reopened["name"] == "PrintMarks Vertical Promo Reel"
    assert reopened["cutflow_manifest"]["schema"] == "cutflow-ai-studio/v1"
    assert reopened["cutflow_manifest"]["canvas"]["width"] == 720
    assert reopened["cutflow_manifest"]["canvas"]["height"] == 1280

    # 3. Acceptance Test 7: Generate independent SRT subtitles
    sub_res = client.post(
        f"/api/v1/video/projects/{proj_id}/subtitles",
        json={
            "script_lines": [
                "Sulit printing promo sa PrintMarks!",
                "Message us today para sa fast delivery!",
            ],
            "language": "tl",
            "model_size": "tiny",
        },
    )
    assert sub_res.status_code == 200
    sub_data = sub_res.json()
    assert sub_data["segment_count"] == 2
    assert "00:00:00,000 -->" in sub_data["srt_preview"]
    assert "PrintMarks" in sub_data["srt_preview"]

    # 4. Acceptance Test 6: Edit landscape source clip into validated 9:16 vertical Reel with burned-in subtitles
    render_res = client.post(
        f"/api/v1/video/projects/{proj_id}/render",
        json={
            "source_relative_path": "source_clips/sample_landscape.mp4",
            "trim_start": 0.0,
            "trim_end": 1.5,
            "burn_subtitles": True,
        },
    )
    assert render_res.status_code == 200, f"Render failed: {render_res.text}"
    body = render_res.json()
    assert body["project"]["render_status"] == "completed"
    assert body["project"]["output_validated"] is True
    probe = body["render"]["probe"]
    assert probe["width"] == 720
    assert probe["height"] == 1280
    assert probe["codec"] == "h264"

    # Verify downloadable MP4 endpoint returns real bytes
    dl_res = client.get(body["project"]["download_url"])
    assert dl_res.status_code == 200
    assert len(dl_res.content) > 1000
