"""Phase 6 Video & Reels Production API with CutFlow-AI-Studio Bridge and Subtitle Studio."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.config import load_resource_limits
from backend.models.tables import Agent, ApplicationLog, VideoProject
from backend.services.subtitle_engine import generate_subtitles_srt
from backend.services.video_engine import (
    check_cutflow_bridge,
    export_cutflow_project_manifest,
    render_vertical_or_format_video,
)

router = APIRouter(prefix="/api/v1/video", tags=["video-and-reels"])


class VideoProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    campaign_id: str | None = None
    aspect_ratio: str = Field(default="9:16", pattern="^(9:16|16:9|1:1)$")
    resolution: str = Field(default="720p", pattern="^(720p|1080p)$")
    fps: int = Field(default=30, ge=24, le=60)
    timeline_config: dict[str, Any] = Field(default_factory=dict)


class VideoProjectUpdateRequest(BaseModel):
    name: str | None = None
    aspect_ratio: str | None = Field(default=None, pattern="^(9:16|16:9|1:1)$")
    resolution: str | None = Field(default=None, pattern="^(720p|1080p)$")
    fps: int | None = Field(default=None, ge=24, le=60)
    timeline_config: dict[str, Any] | None = None


class GenerateSubtitlesRequest(BaseModel):
    script_lines: list[str] = Field(default_factory=list)
    language: str = Field(default="tl", pattern="^(tl|en|auto)$")
    model_size: str = Field(default="tiny", pattern="^(tiny|base)$")


class RenderVideoRequest(BaseModel):
    source_relative_path: str
    trim_start: float = Field(default=0.0, ge=0.0)
    trim_end: float | None = Field(default=None, gt=0.0)
    burn_subtitles: bool = True


def _safe_path(root: Path, rel: str) -> Path:
    resolved = (root / rel).resolve()
    root_res = root.resolve()
    if root_res not in resolved.parents and resolved != root_res:
        raise ValueError("Path traversal detected.")
    return resolved


def _serialize_project(p: VideoProject) -> dict[str, Any]:
    return {
        "id": p.id,
        "campaign_id": p.campaign_id,
        "name": p.name,
        "aspect_ratio": p.aspect_ratio,
        "resolution": p.resolution,
        "fps": p.fps,
        "timeline_config": p.timeline_config or {},
        "subtitle_srt_path": p.subtitle_srt_path,
        "output_video_path": p.output_video_path,
        "render_status": p.render_status,
        "output_validated": p.output_validated,
        "download_url": f"/api/v1/video/projects/{p.id}/output" if p.output_video_path and p.output_validated else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("/cutflow/status")
def get_cutflow_status(cutflow_url: str = "http://127.0.0.1:3000") -> dict:
    return check_cutflow_bridge(cutflow_url)


@router.get("/projects")
def list_video_projects(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        rows = session.scalars(select(VideoProject).order_by(VideoProject.updated_at.desc()).limit(50)).all()
        return {"projects": [_serialize_project(r) for r in rows]}


@router.post("/projects")
def create_video_project(payload: VideoProjectCreateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        proj = VideoProject(
            campaign_id=payload.campaign_id,
            name=payload.name.strip(),
            aspect_ratio=payload.aspect_ratio,
            resolution=payload.resolution,
            fps=payload.fps,
            timeline_config=payload.timeline_config,
            render_status="draft",
            output_validated=False,
        )
        session.add(proj)
        session.commit()
        return _serialize_project(proj)


@router.get("/projects/{project_id}")
def get_video_project(project_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        proj = session.scalars(select(VideoProject).where(VideoProject.id == project_id)).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Video project not found.")
        data = _serialize_project(proj)
        data["cutflow_manifest"] = export_cutflow_project_manifest(
            proj.name,
            proj.aspect_ratio,
            proj.resolution,
            proj.fps,
            proj.timeline_config or {},
            proj.subtitle_srt_path,
        )
        return data


@router.put("/projects/{project_id}")
def update_video_project(project_id: str, payload: VideoProjectUpdateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        proj = session.scalars(select(VideoProject).where(VideoProject.id == project_id)).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Video project not found.")
        for key, val in payload.model_dump(exclude_none=True).items():
            setattr(proj, key, val)
        session.commit()
        return _serialize_project(proj)


@router.post("/projects/{project_id}/subtitles")
def generate_project_subtitles(project_id: str, payload: GenerateSubtitlesRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings
    with db_manager.SessionLocal() as session:
        proj = session.scalars(select(VideoProject).where(VideoProject.id == project_id)).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Video project not found.")

        res = generate_subtitles_srt(
            output_dir=settings.media_dir / "subtitles",
            script_lines=payload.script_lines,
            language=payload.language,
            model_size=payload.model_size,
        )
        proj.subtitle_srt_path = res["relative_path"]
        session.commit()
        return {"project_id": proj.id, **res}


@router.post("/projects/{project_id}/render")
def render_project_video(project_id: str, payload: RenderVideoRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings
    limits = load_resource_limits(settings)

    with db_manager.SessionLocal() as session:
        proj = session.scalars(select(VideoProject).where(VideoProject.id == project_id)).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Video project not found.")

        try:
            src_path = _safe_path(settings.media_dir, payload.source_relative_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid source path.") from exc

        if not src_path.exists():
            raise HTTPException(status_code=404, detail="Source video file not found in media directory.")

        srt_path = None
        if payload.burn_subtitles and proj.subtitle_srt_path:
            try:
                candidate = _safe_path(settings.media_dir, proj.subtitle_srt_path)
                if candidate.exists():
                    srt_path = candidate
            except ValueError:
                srt_path = None

        editor = session.scalars(select(Agent).where(Agent.slug == "video_editor")).first()
        if editor:
            editor.status = "working"
        proj.render_status = "rendering"
        session.commit()

        try:
            rendered = render_vertical_or_format_video(
                source_path=src_path,
                output_dir=settings.media_dir / "videos",
                aspect_ratio=proj.aspect_ratio,
                resolution=proj.resolution,
                fps=proj.fps,
                trim_start=payload.trim_start,
                trim_end=payload.trim_end,
                subtitle_srt_path=srt_path,
                low_resource_mode=limits.low_resource_mode,
            )
            proj.output_video_path = rendered["relative_path"]
            proj.output_validated = bool(rendered["validated"])
            proj.render_status = "completed" if proj.output_validated else "failed"
            if editor:
                editor.status = "completed"
            session.add(
                ApplicationLog(
                    level="INFO",
                    category="video_editor",
                    message=f"Rendered and validated {proj.aspect_ratio} {proj.resolution} MP4 for '{proj.name}'.",
                    details={"project_id": proj.id, "probe": rendered["probe"]},
                )
            )
            session.commit()
            return {"project": _serialize_project(proj), "render": rendered}
        except Exception as exc:
            proj.render_status = "failed"
            proj.output_validated = False
            if editor:
                editor.status = "error"
                editor.last_error = str(exc)
            session.commit()
            raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/projects/{project_id}/output")
def download_rendered_video(project_id: str, request: Request):
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings
    with db_manager.SessionLocal() as session:
        proj = session.scalars(select(VideoProject).where(VideoProject.id == project_id)).first()
        if not proj or not proj.output_video_path or not proj.output_validated:
            raise HTTPException(status_code=404, detail="Validated rendered video not available.")
        try:
            path = _safe_path(settings.media_dir, proj.output_video_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid output path.") from exc
        if not path.exists():
            raise HTTPException(status_code=404, detail="Output MP4 file missing.")
        return FileResponse(str(path), media_type="video/mp4", filename=path.name)
