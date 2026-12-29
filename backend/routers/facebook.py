"""Facebook Graph API authorization, publishing, status verification, and manual export endpoints."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from backend.models.tables import PublicationRecord, SocialAccount
from backend.services.facebook_service import FacebookAPIError, FacebookGraphService

router = APIRouter(prefix="/api/v1/facebook", tags=["facebook"])


def _get_service(request: Request) -> FacebookGraphService:
    svc = getattr(request.app.state, "facebook_service", None)
    if svc is None:
        svc = FacebookGraphService(request.app.state.settings)
        request.app.state.facebook_service = svc
    return svc


class ConnectFacebookPageRequest(BaseModel):
    page_id: str = Field(..., min_length=2, max_length=128)
    access_token: str = Field(..., min_length=8)
    page_name: str = ""
    business_id: str | None = None
    granted_permissions: list[str] = Field(default_factory=list)
    token_expires_at: datetime | None = None
    verify_live: bool = True


class PublishFacebookPostRequest(BaseModel):
    social_account_id: str
    post_type: str = Field(default="text", pattern="^(text|photo|video|reel)$")
    scheduled_post_id: str | None = None
    content_id: str | None = None
    media_asset_id: str | None = None
    message: str | None = None
    user_approved: bool = False
    idempotency_key: str | None = None


class ManualExportRequest(BaseModel):
    scheduled_post_id: str | None = None
    content_id: str | None = None
    media_asset_id: str | None = None
    message: str | None = None
    post_type: str = Field(default="text", pattern="^(text|photo|video|reel)$")


@router.get("/accounts")
def list_facebook_accounts(request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        rows = session.scalars(
            select(SocialAccount)
            .where(SocialAccount.platform == "facebook_page")
            .order_by(desc(SocialAccount.created_at))
        ).all()
        return {"accounts": [svc.serialize_account(a) for a in rows]}


@router.post("/accounts/connect")
def connect_facebook_account(payload: ConnectFacebookPageRequest, request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        try:
            account = svc.connect_page(
                session,
                page_id=payload.page_id,
                access_token=payload.access_token,
                page_name=payload.page_name,
                business_id=payload.business_id,
                granted_permissions=payload.granted_permissions,
                token_expires_at=payload.token_expires_at,
                verify_live=payload.verify_live,
            )
            return {"status": "connected", "account": account}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FacebookAPIError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/accounts/{account_id}/verify")
def verify_facebook_account(account_id: str, request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        account = session.get(SocialAccount, account_id)
        if account is None:
            raise HTTPException(status_code=404, detail="Facebook Page account not found.")
        token = svc.credentials.get_secret(account.credential_ref) if account.credential_ref else None
        if not token:
            raise HTTPException(status_code=401, detail="Page access token not found in credential vault.")
        try:
            live = svc.verify_page_token_live(account.page_id, token)
            if live.get("page_name"):
                account.page_name = live["page_name"]
            if live.get("tasks"):
                account.granted_permissions = live["tasks"]
            session.commit()
            session.refresh(account)
            return {"status": "verified", "live": live, "account": svc.serialize_account(account, verified_live=True)}
        except FacebookAPIError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/accounts/{account_id}")
def disconnect_facebook_account(account_id: str, request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        account = session.get(SocialAccount, account_id)
        if account is None:
            raise HTTPException(status_code=404, detail="Facebook Page account not found.")
        if account.credential_ref:
            svc.credentials.delete_secret(account.credential_ref)
        account.is_active = False
        session.commit()
        return {"status": "disconnected", "account_id": account_id}


@router.post("/publish")
def publish_facebook_post(payload: PublishFacebookPostRequest, request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        try:
            record = svc.publish_post(
                session,
                social_account_id=payload.social_account_id,
                post_type=payload.post_type,
                scheduled_post_id=payload.scheduled_post_id,
                content_id=payload.content_id,
                media_asset_id=payload.media_asset_id,
                message=payload.message,
                user_approved=payload.user_approved,
                idempotency_key=payload.idempotency_key,
            )
            return {"status": "published", "publication": record}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            code = 401 if "token" in str(exc).lower() else 403
            raise HTTPException(status_code=code, detail=str(exc)) from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            code = 409 if "expired" in str(exc).lower() else 400
            raise HTTPException(status_code=code, detail=str(exc)) from exc
        except FacebookAPIError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/publications")
def list_publications(request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        rows = session.scalars(
            select(PublicationRecord).order_by(desc(PublicationRecord.created_at)).limit(100)
        ).all()
        return {"publications": [svc.serialize_publication(r) for r in rows]}


@router.post("/publications/{publication_id}/verify")
def verify_publication(publication_id: str, request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        try:
            record = svc.verify_publication_status(session, publication_id)
            return {"status": "verified", "publication": record}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FacebookAPIError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/manual-export")
def manual_export_bundle(payload: ManualExportRequest, request: Request):
    svc = _get_service(request)
    with request.app.state.db_manager.SessionLocal() as session:
        try:
            bundle = svc.create_manual_export_bundle(
                session,
                content_id=payload.content_id,
                scheduled_post_id=payload.scheduled_post_id,
                media_asset_id=payload.media_asset_id,
                message=payload.message,
                post_type=payload.post_type,
            )
            return {"status": "exported", "bundle": bundle}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
