"""Content Studio API: drafts, caption/hashtag editing, variations, revisions, and approval workflow."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import ApplicationLog, GeneratedContent

router = APIRouter(prefix="/api/v1/content", tags=["content-studio"])


class ContentCreateRequest(BaseModel):
    campaign_id: str | None = None
    business_id: str | None = None
    content_type: str = "facebook_post"
    language: str = "Taglish"
    headline: str = Field(min_length=2, max_length=255)
    caption: str = Field(min_length=2)
    hashtags: list[str] = Field(default_factory=list)
    call_to_action: str = "Message us to inquire."
    variation_group: str = ""


class ContentUpdateRequest(BaseModel):
    content_type: str | None = None
    language: str | None = None
    headline: str | None = None
    caption: str | None = None
    hashtags: list[str] | None = None
    call_to_action: str | None = None


class RevisionRequest(BaseModel):
    notes: str = Field(min_length=2, max_length=500)


def _serialize(c: GeneratedContent) -> dict:
    return {
        "id": c.id,
        "campaign_id": c.campaign_id,
        "business_id": c.business_id,
        "content_type": c.content_type,
        "language": c.language,
        "headline": c.headline,
        "caption": c.caption,
        "hashtags": c.hashtags or [],
        "call_to_action": c.call_to_action,
        "variation_group": c.variation_group,
        "qa_status": c.qa_status,
        "qa_notes": c.qa_notes,
        "approval_status": c.approval_status,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("")
def list_content(request: Request, approval_status: str | None = None, campaign_id: str | None = None) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        stmt = select(GeneratedContent).order_by(GeneratedContent.updated_at.desc()).limit(100)
        if approval_status:
            stmt = stmt.where(GeneratedContent.approval_status == approval_status)
        if campaign_id:
            stmt = stmt.where(GeneratedContent.campaign_id == campaign_id)
        rows = session.scalars(stmt).all()
        return {"items": [_serialize(r) for r in rows]}


@router.post("")
def create_content_draft(payload: ContentCreateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        dup = session.scalars(
            select(GeneratedContent).where(GeneratedContent.caption == payload.caption.strip())
        ).first()
        item = GeneratedContent(
            campaign_id=payload.campaign_id,
            business_id=payload.business_id,
            content_type=payload.content_type,
            language=payload.language,
            headline=payload.headline.strip(),
            caption=payload.caption.strip(),
            hashtags=[h.strip() for h in payload.hashtags if h.strip()],
            call_to_action=payload.call_to_action.strip(),
            variation_group=payload.variation_group or f"var_{uuid.uuid4().hex[:6]}",
            qa_status="flagged_duplicate" if dup else "passed",
            qa_notes="Exact duplicate caption detected." if dup else "Draft saved.",
            approval_status="draft",
        )
        session.add(item)
        session.commit()
        return _serialize(item)


@router.put("/{content_id}")
def update_content_draft(content_id: str, payload: ContentUpdateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        item = session.scalars(select(GeneratedContent).where(GeneratedContent.id == content_id)).first()
        if not item:
            raise HTTPException(status_code=404, detail=f"Content '{content_id}' not found.")
        for key, val in payload.model_dump(exclude_none=True).items():
            setattr(item, key, val)
        session.commit()
        return _serialize(item)


@router.post("/{content_id}/duplicate")
def duplicate_content_draft(content_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        orig = session.scalars(select(GeneratedContent).where(GeneratedContent.id == content_id)).first()
        if not orig:
            raise HTTPException(status_code=404, detail=f"Content '{content_id}' not found.")
        copy_item = GeneratedContent(
            campaign_id=orig.campaign_id,
            business_id=orig.business_id,
            content_type=orig.content_type,
            language=orig.language,
            headline=f"{orig.headline} (Variation)",
            caption=orig.caption,
            hashtags=list(orig.hashtags or []),
            call_to_action=orig.call_to_action,
            variation_group=orig.variation_group or f"var_{uuid.uuid4().hex[:6]}",
            qa_status="pending",
            qa_notes="Duplicated variation — edit caption before scheduling to avoid duplicate posting.",
            approval_status="draft",
        )
        session.add(copy_item)
        session.commit()
        return _serialize(copy_item)


@router.post("/{content_id}/request-revision")
def request_content_revision(content_id: str, payload: RevisionRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        item = session.scalars(select(GeneratedContent).where(GeneratedContent.id == content_id)).first()
        if not item:
            raise HTTPException(status_code=404, detail=f"Content '{content_id}' not found.")
        item.approval_status = "revision_requested"
        item.qa_notes = f"Revision requested: {payload.notes}"
        session.add(
            ApplicationLog(
                level="INFO",
                category="content_studio",
                message=f"Revision requested for '{item.headline}': {payload.notes}",
                details={"content_id": item.id},
            )
        )
        session.commit()
        return _serialize(item)


@router.post("/{content_id}/submit-approval")
def submit_for_approval(content_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        item = session.scalars(select(GeneratedContent).where(GeneratedContent.id == content_id)).first()
        if not item:
            raise HTTPException(status_code=404, detail=f"Content '{content_id}' not found.")
        item.approval_status = "pending_approval"
        session.commit()
        return _serialize(item)


@router.post("/{content_id}/approve")
def approve_content(content_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        item = session.scalars(select(GeneratedContent).where(GeneratedContent.id == content_id)).first()
        if not item:
            raise HTTPException(status_code=404, detail=f"Content '{content_id}' not found.")
        item.approval_status = "approved"
        item.qa_status = "passed"
        session.commit()
        return _serialize(item)
