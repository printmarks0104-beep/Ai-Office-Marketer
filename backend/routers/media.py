"""Local Graphic Designer & Media Library endpoints with safe file validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import Agent, ApplicationLog, BrandSetting, Business, MediaAsset
from backend.services.graphics_engine import AVAILABLE_TEMPLATES, PRESET_DIMENSIONS, render_poster

router = APIRouter(prefix="/api/v1", tags=["graphics-and-media"])


class RenderPosterRequest(BaseModel):
    asset_id: str | None = None  # If provided, updates & re-renders an existing editable poster project
    business_id: str | None = None
    campaign_id: str | None = None
    template: str = "promo_bold"
    preset: str = "1080x1080"
    width: int = Field(default=1080, ge=320, le=4096)
    height: int = Field(default=1080, ge=320, le=4096)
    export_format: str = Field(default="PNG", pattern="^(PNG|JPEG|png|jpeg)$")
    business_name: str | None = None
    headline: str = Field(min_length=2, max_length=160)
    subheadline: str = Field(default="", max_length=260)
    promo_badge: str = Field(default="PROMO", max_length=48)
    price_text: str = Field(default="", max_length=60)
    cta_text: str = Field(default="Message us to order", max_length=90)
    contact_info: str | None = None
    primary_color: str | None = None
    secondary_color: str | None = None
    accent_color: str | None = None


def _safe_media_path(media_root: Path, relative_path: str) -> Path:
    resolved = (media_root / relative_path).resolve()
    root_resolved = media_root.resolve()
    if root_resolved not in resolved.parents and resolved != root_resolved:
        raise ValueError("Path traversal detected.")
    return resolved


@router.get("/graphics/templates")
def list_templates() -> dict:
    return {
        "templates": AVAILABLE_TEMPLATES,
        "presets": list(PRESET_DIMENSIONS.keys()),
    }


@router.post("/graphics/render")
def render_promotional_poster(payload: RenderPosterRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings

    with db_manager.SessionLocal() as session:
        biz = None
        if payload.business_id:
            biz = session.scalars(select(Business).where(Business.id == payload.business_id)).first()
        if not biz:
            biz = session.scalars(select(Business).where(Business.is_active == True)).first()  # noqa: E712

        brand = (
            session.scalars(select(BrandSetting).where(BrandSetting.business_id == biz.id)).first()
            if biz
            else None
        )

        # Pull saved brand colors & contact details automatically unless overridden
        colors = (brand.brand_colors if brand and brand.brand_colors else {}) or {}
        auto_contact = " · ".join(p for p in [biz.contact_phone if biz else "", biz.address if biz else ""] if p)

        render_cfg: dict[str, Any] = {
            "template": payload.template,
            "preset": payload.preset,
            "width": payload.width,
            "height": payload.height,
            "export_format": payload.export_format.upper(),
            "business_name": payload.business_name if payload.business_name is not None else (biz.name if biz else ""),
            "headline": payload.headline,
            "subheadline": payload.subheadline,
            "promo_badge": payload.promo_badge,
            "price_text": payload.price_text,
            "cta_text": payload.cta_text,
            "contact_info": payload.contact_info if payload.contact_info is not None else auto_contact,
            "primary_color": payload.primary_color or colors.get("primary", "#1E3A8A"),
            "secondary_color": payload.secondary_color or colors.get("secondary", "#F59E0B"),
            "accent_color": payload.accent_color or colors.get("accent", "#10B981"),
        }

        # Update 3D Office Graphic Designer status
        designer = session.scalars(select(Agent).where(Agent.slug == "graphic_designer")).first()
        if designer:
            designer.status = "working"
            session.commit()

        logo_path = None
        if brand and brand.logo_path:
            try:
                candidate = _safe_media_path(settings.media_dir, brand.logo_path)
                if candidate.exists():
                    logo_path = candidate
            except ValueError:
                logo_path = None

        result = render_poster(
            render_cfg,
            output_dir=settings.media_dir / "posters",
            logo_file_path=logo_path,
        )

        # Update existing editable poster project or create new MediaAsset
        asset = None
        if payload.asset_id:
            asset = session.scalars(select(MediaAsset).where(MediaAsset.id == payload.asset_id)).first()

        if asset:
            asset.filename = result["filename"]
            asset.relative_path = result["relative_path"]
            asset.mime_type = result["mime_type"]
            asset.width = result["width"]
            asset.height = result["height"]
            asset.file_size_bytes = result["file_size_bytes"]
            asset.project_config = result["project_config"]
        else:
            asset = MediaAsset(
                business_id=biz.id if biz else None,
                campaign_id=payload.campaign_id,
                filename=result["filename"],
                relative_path=result["relative_path"],
                media_type="poster",
                mime_type=result["mime_type"],
                width=result["width"],
                height=result["height"],
                file_size_bytes=result["file_size_bytes"],
                project_config=result["project_config"],
            )
            session.add(asset)

        if designer:
            designer.status = "completed"
        session.add(
            ApplicationLog(
                level="INFO",
                category="graphic_designer",
                message=f"Rendered {result['width']}x{result['height']} {render_cfg['export_format']} poster '{payload.headline[:50]}'.",
                details={"filename": result["filename"], "template": render_cfg["template"]},
            )
        )
        session.commit()

        return {
            "id": asset.id,
            "filename": asset.filename,
            "media_type": asset.media_type,
            "mime_type": asset.mime_type,
            "width": asset.width,
            "height": asset.height,
            "file_size_bytes": asset.file_size_bytes,
            "file_url": f"/api/v1/media/{asset.id}/file",
            "project_config": asset.project_config,
        }


@router.get("/media")
def list_media_assets(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        assets = session.scalars(select(MediaAsset).order_by(MediaAsset.created_at.desc()).limit(100)).all()
        return {
            "assets": [
                {
                    "id": a.id,
                    "filename": a.filename,
                    "media_type": a.media_type,
                    "mime_type": a.mime_type,
                    "width": a.width,
                    "height": a.height,
                    "file_size_bytes": a.file_size_bytes,
                    "file_url": f"/api/v1/media/{a.id}/file",
                    "project_config": a.project_config or {},
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in assets
            ]
        }


@router.get("/media/{asset_id}")
def get_media_asset(asset_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        a = session.scalars(select(MediaAsset).where(MediaAsset.id == asset_id)).first()
        if not a:
            raise HTTPException(status_code=404, detail=f"Media asset '{asset_id}' not found.")
        return {
            "id": a.id,
            "filename": a.filename,
            "media_type": a.media_type,
            "mime_type": a.mime_type,
            "width": a.width,
            "height": a.height,
            "file_size_bytes": a.file_size_bytes,
            "file_url": f"/api/v1/media/{a.id}/file",
            "project_config": a.project_config or {},
        }


@router.get("/media/{asset_id}/file")
def download_media_file(asset_id: str, request: Request):
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings
    with db_manager.SessionLocal() as session:
        a = session.scalars(select(MediaAsset).where(MediaAsset.id == asset_id)).first()
        if not a:
            raise HTTPException(status_code=404, detail="Media asset not found.")
        try:
            file_path = _safe_media_path(settings.media_dir, a.relative_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid media path.") from exc

        if not file_path.exists():
            raise HTTPException(status_code=404, detail="Media file missing on disk.")
        return FileResponse(str(file_path), media_type=a.mime_type, filename=a.filename)
