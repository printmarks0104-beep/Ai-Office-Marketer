"""Official Facebook Graph API v21.0 service for Page auth, publishing, verification, and manual export."""

from __future__ import annotations

import hashlib
import json
import mimetypes
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import AppSettings
from backend.models.tables import (
    Agent,
    ApplicationLog,
    GeneratedContent,
    MediaAsset,
    PublicationRecord,
    ScheduledPost,
    SocialAccount,
)
from backend.services.credentials import CredentialStore

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"
RUPLOAD_API_BASE = "https://rupload.facebook.com/video-upload/v21.0"


class FacebookAPIError(RuntimeError):
    """Raised when the Facebook Graph API returns an error or network failure."""

    def __init__(self, message: str, status_code: int = 502, payload: dict[str, Any] | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload or {}


class FacebookGraphService:
    """Handles official Facebook Graph API calls, token vaulting, duplicate guards, and manual export."""

    def __init__(
        self,
        settings: AppSettings,
        credential_store: CredentialStore | None = None,
        http_client: httpx.Client | None = None,
    ):
        self.settings = settings
        self.credentials = credential_store or CredentialStore(settings)
        self._injected_client = http_client

    def _client(self) -> httpx.Client:
        if self._injected_client is not None:
            return self._injected_client
        return httpx.Client(timeout=30.0)

    def _close_if_owned(self, client: httpx.Client) -> None:
        if self._injected_client is None:
            client.close()

    @staticmethod
    def _token_key(page_id: str) -> str:
        return f"fb_page_token_{page_id.strip()}"

    @staticmethod
    def compute_token_health(expires_at: datetime | None, has_token: bool) -> dict[str, Any]:
        if not has_token:
            return {"status": "missing", "days_remaining": None, "warning": "Access token not found in vault."}
        if expires_at is None:
            return {"status": "valid", "days_remaining": None, "warning": None}
        now = datetime.now(timezone.utc)
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        delta_days = (exp - now).total_seconds() / 86400.0
        if delta_days <= 0:
            return {"status": "expired", "days_remaining": 0, "warning": "Page access token has expired. Re-authorize before publishing."}
        if delta_days <= 7:
            return {
                "status": "expiring_soon",
                "days_remaining": round(delta_days, 1),
                "warning": f"Token expires in {round(delta_days, 1)} days. Renew soon.",
            }
        return {"status": "valid", "days_remaining": round(delta_days, 1), "warning": None}

    def _parse_graph_response(self, response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError:
            data = {"raw": response.text[:500]}
        if response.status_code >= 400 or "error" in data:
            err = data.get("error", {}) if isinstance(data, dict) else {}
            msg = err.get("message") if isinstance(err, dict) else str(data)
            raise FacebookAPIError(
                f"Facebook Graph API error ({response.status_code}): {msg}",
                status_code=response.status_code if response.status_code >= 400 else 502,
                payload=data if isinstance(data, dict) else {},
            )
        return data if isinstance(data, dict) else {"data": data}

    def verify_page_token_live(self, page_id: str, access_token: str) -> dict[str, Any]:
        """Calls official Graph API /{page_id}?fields=id,name,tasks to verify Page authorization."""
        client = self._client()
        try:
            resp = client.get(
                f"{GRAPH_API_BASE}/{page_id.strip()}",
                params={"fields": "id,name,tasks", "access_token": access_token.strip()},
            )
            data = self._parse_graph_response(resp)
            return {
                "verified": True,
                "page_id": str(data.get("id", page_id.strip())),
                "page_name": str(data.get("name", "")),
                "tasks": list(data.get("tasks", [])),
            }
        except httpx.RequestError as exc:
            raise FacebookAPIError(f"Network error contacting Facebook Graph API: {exc}", status_code=503) from exc
        finally:
            self._close_if_owned(client)

    def connect_page(
        self,
        session: Session,
        *,
        page_id: str,
        access_token: str,
        page_name: str = "",
        business_id: str | None = None,
        granted_permissions: list[str] | None = None,
        token_expires_at: datetime | None = None,
        verify_live: bool = True,
    ) -> dict[str, Any]:
        clean_page_id = page_id.strip()
        clean_token = access_token.strip()
        if not clean_page_id or not clean_token:
            raise ValueError("Both page_id and access_token are required.")

        live_info: dict[str, Any] = {"verified": False}
        resolved_name = page_name.strip()
        resolved_perms = list(granted_permissions or [])

        if verify_live:
            live_info = self.verify_page_token_live(clean_page_id, clean_token)
            if live_info.get("page_name"):
                resolved_name = live_info["page_name"]
            if live_info.get("tasks") and not resolved_perms:
                resolved_perms = list(live_info["tasks"])

        if not resolved_name:
            resolved_name = f"Facebook Page {clean_page_id}"

        cred_key = self._token_key(clean_page_id)
        storage_backend = self.credentials.set_secret(cred_key, clean_token)

        existing = session.scalar(
            select(SocialAccount).where(
                SocialAccount.platform == "facebook_page",
                SocialAccount.page_id == clean_page_id,
            )
        )
        if existing is None:
            account = SocialAccount(
                business_id=business_id,
                platform="facebook_page",
                page_id=clean_page_id,
                page_name=resolved_name,
                credential_ref=cred_key,
                granted_permissions=resolved_perms or ["pages_manage_posts", "pages_read_engagement"],
                token_expires_at=token_expires_at,
                is_active=True,
            )
            session.add(account)
        else:
            existing.business_id = business_id or existing.business_id
            existing.page_name = resolved_name
            existing.credential_ref = cred_key
            existing.granted_permissions = resolved_perms or existing.granted_permissions
            existing.token_expires_at = token_expires_at
            existing.is_active = True
            account = existing

        session.add(
            ApplicationLog(
                level="INFO",
                category="facebook",
                message=f"Connected Facebook Page '{resolved_name}' ({clean_page_id})",
                details={"verified_live": verify_live, "storage_backend": storage_backend},
            )
        )
        session.commit()
        session.refresh(account)
        return self.serialize_account(account, storage_backend=storage_backend, verified_live=live_info.get("verified", False))

    def serialize_account(
        self,
        account: SocialAccount,
        *,
        storage_backend: str | None = None,
        verified_live: bool | None = None,
    ) -> dict[str, Any]:
        has_token = self.credentials.has_secret(account.credential_ref) if account.credential_ref else False
        health = self.compute_token_health(account.token_expires_at, has_token)
        result: dict[str, Any] = {
            "id": account.id,
            "business_id": account.business_id,
            "platform": account.platform,
            "page_id": account.page_id,
            "page_name": account.page_name,
            "has_token": has_token,
            "token_hint": self.credentials.get_masked_hint(account.credential_ref) if has_token else None,
            "granted_permissions": account.granted_permissions or [],
            "token_expires_at": account.token_expires_at.isoformat() if account.token_expires_at else None,
            "token_health": health,
            "is_active": account.is_active,
            "created_at": account.created_at.isoformat() if account.created_at else None,
        }
        if storage_backend is not None:
            result["storage_backend"] = storage_backend
        if verified_live is not None:
            result["verified_live"] = verified_live
        return result

    @staticmethod
    def _compose_message(content: GeneratedContent | None, message_override: str | None) -> str:
        if message_override and message_override.strip():
            return message_override.strip()
        if content is None:
            return ""
        parts = []
        if content.caption:
            parts.append(content.caption.strip())
        if content.call_to_action and content.call_to_action.strip() not in (content.caption or ""):
            parts.append(content.call_to_action.strip())
        if content.hashtags:
            tags = " ".join(tag if tag.startswith("#") else f"#{tag}" for tag in content.hashtags)
            if tags and tags not in (content.caption or ""):
                parts.append(tags)
        return "\n\n".join(p for p in parts if p)

    @staticmethod
    def _content_fingerprint(page_id: str, post_type: str, message: str, media_path: str | None) -> str:
        raw = f"{page_id}|{post_type}|{message.strip().lower()}|{media_path or ''}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def _resolve_media_file(self, asset: MediaAsset | None) -> Path | None:
        if asset is None:
            return None
        for base in (self.settings.media_dir, self.settings.data_dir):
            root = base.resolve()
            candidate = (root / asset.relative_path).resolve()
            if root in candidate.parents and candidate.exists():
                return candidate
        # Verify no path traversal was attempted
        for base in (self.settings.media_dir, self.settings.data_dir):
            root = base.resolve()
            candidate = (root / asset.relative_path).resolve()
            if root not in candidate.parents and candidate != root:
                raise ValueError("Media asset path escapes allowed directories.")
        raise FileNotFoundError(f"Media file not found on disk: {asset.relative_path}")

    def _set_social_agent_status(self, session: Session, status: str, error: str = "") -> None:
        agent = session.scalar(select(Agent).where(Agent.slug == "social_media_manager"))
        if agent is not None:
            agent.status = status
            if error:
                agent.last_error = error[:500]
            session.commit()

    def publish_post(
        self,
        session: Session,
        *,
        social_account_id: str,
        post_type: str = "text",
        scheduled_post_id: str | None = None,
        content_id: str | None = None,
        media_asset_id: str | None = None,
        message: str | None = None,
        user_approved: bool = False,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        account = session.get(SocialAccount, social_account_id)
        if account is None or not account.is_active:
            raise LookupError("Connected Facebook Page not found or inactive.")

        token = self.credentials.get_secret(account.credential_ref) if account.credential_ref else None
        health = self.compute_token_health(account.token_expires_at, bool(token))
        if health["status"] in ("missing", "expired") or not token:
            raise PermissionError(health["warning"] or "Facebook Page access token is missing or expired.")

        scheduled_post = session.get(ScheduledPost, scheduled_post_id) if scheduled_post_id else None
        if scheduled_post_id and scheduled_post is None:
            raise LookupError("Scheduled post not found.")

        if scheduled_post is not None:
            # Explicit approval check
            if scheduled_post.approval_status != "approved" and not user_approved:
                raise PermissionError("Scheduled post must be approved by the user before publishing.")
            # Expiry check
            if scheduled_post.expires_at is not None:
                exp = scheduled_post.expires_at
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp < datetime.now(timezone.utc):
                    scheduled_post.publish_status = "expired"
                    session.commit()
                    raise ValueError("Scheduled post has expired and cannot be published.")
            # Duplicate check on scheduled_post_id
            already_pub = session.scalar(
                select(PublicationRecord).where(
                    PublicationRecord.scheduled_post_id == scheduled_post.id,
                    PublicationRecord.status == "published",
                )
            )
            if already_pub is not None or scheduled_post.publish_status == "published":
                raise FileExistsError(
                    f"Duplicate publication blocked: scheduled post {scheduled_post.id} was already published "
                    f"(platform_post_id={already_pub.platform_post_id if already_pub else 'existing'})."
                )
            content_id = content_id or scheduled_post.content_id
            media_asset_id = media_asset_id or scheduled_post.media_asset_id
        else:
            if not user_approved:
                raise PermissionError("Explicit user approval (user_approved=true) is required to publish directly.")

        content = session.get(GeneratedContent, content_id) if content_id else None
        asset = session.get(MediaAsset, media_asset_id) if media_asset_id else None
        final_message = self._compose_message(content, message)
        media_file = self._resolve_media_file(asset)

        normalized_type = post_type.strip().lower()
        if normalized_type not in ("text", "photo", "video", "reel"):
            raise ValueError("post_type must be one of: text, photo, video, reel.")
        if normalized_type == "text" and not final_message:
            raise ValueError("Text post requires a caption or message.")
        if normalized_type in ("photo", "video", "reel") and media_file is None:
            raise ValueError(f"{normalized_type} post requires a valid media_asset_id.")

        fingerprint = idempotency_key or self._content_fingerprint(
            account.page_id, normalized_type, final_message, asset.relative_path if asset else None
        )

        # Duplicate publication guard by fingerprint on the same Page
        prior_records = session.scalars(
            select(PublicationRecord).where(
                PublicationRecord.social_account_id == account.id,
                PublicationRecord.status == "published",
            )
        ).all()
        for rec in prior_records:
            if isinstance(rec.response_payload, dict) and rec.response_payload.get("fingerprint") == fingerprint:
                raise FileExistsError(
                    f"Duplicate publication blocked: identical content was already published to {account.page_name} "
                    f"(platform_post_id={rec.platform_post_id})."
                )

        self._set_social_agent_status(session, "working")
        client = self._client()
        try:
            platform_post_id, permalink_url, raw_payload = self._dispatch_graph_publish(
                client=client,
                page_id=account.page_id,
                access_token=token,
                post_type=normalized_type,
                message=final_message,
                media_file=media_file,
            )
            now = datetime.now(timezone.utc)
            record = PublicationRecord(
                scheduled_post_id=scheduled_post.id if scheduled_post else None,
                social_account_id=account.id,
                platform="facebook_page",
                platform_post_id=platform_post_id,
                permalink_url=permalink_url,
                status="published",
                response_payload={
                    "post_type": normalized_type,
                    "fingerprint": fingerprint,
                    "graph_response": raw_payload,
                },
                published_at=now,
            )
            session.add(record)
            if scheduled_post is not None:
                scheduled_post.publish_status = "published"
                scheduled_post.social_account_id = account.id
            session.add(
                ApplicationLog(
                    level="INFO",
                    category="facebook_publish",
                    message=f"Published {normalized_type} to '{account.page_name}' (post_id={platform_post_id})",
                    details={"post_type": normalized_type, "platform_post_id": platform_post_id},
                )
            )
            session.commit()
            session.refresh(record)
            self._set_social_agent_status(session, "idle")
            return self.serialize_publication(record)
        except Exception as exc:
            err_msg = str(exc)
            failed_record = PublicationRecord(
                scheduled_post_id=scheduled_post.id if scheduled_post else None,
                social_account_id=account.id,
                platform="facebook_page",
                status="failed",
                response_payload={"post_type": normalized_type, "fingerprint": fingerprint},
                error_message=err_msg[:1000],
            )
            session.add(failed_record)
            if scheduled_post is not None:
                scheduled_post.publish_status = "failed"
            session.add(
                ApplicationLog(
                    level="ERROR",
                    category="facebook_publish",
                    message=f"Facebook publish failed for '{account.page_name}': {err_msg[:300]}",
                    details={"post_type": normalized_type},
                )
            )
            session.commit()
            self._set_social_agent_status(session, "error", error=err_msg)
            raise
        finally:
            self._close_if_owned(client)

    def _dispatch_graph_publish(
        self,
        *,
        client: httpx.Client,
        page_id: str,
        access_token: str,
        post_type: str,
        message: str,
        media_file: Path | None,
    ) -> tuple[str, str, dict[str, Any]]:
        try:
            if post_type == "text":
                resp = client.post(
                    f"{GRAPH_API_BASE}/{page_id}/feed",
                    data={"message": message, "access_token": access_token},
                )
                data = self._parse_graph_response(resp)
                post_id = str(data.get("id", ""))
                permalink = str(data.get("permalink_url", f"https://www.facebook.com/{post_id}"))
                return post_id, permalink, data

            assert media_file is not None
            mime = mimetypes.guess_type(media_file.name)[0] or "application/octet-stream"

            if post_type == "photo":
                with media_file.open("rb") as fh:
                    resp = client.post(
                        f"{GRAPH_API_BASE}/{page_id}/photos",
                        data={"caption": message, "published": "true", "access_token": access_token},
                        files={"source": (media_file.name, fh, mime)},
                    )
                data = self._parse_graph_response(resp)
                post_id = str(data.get("post_id") or data.get("id", ""))
                permalink = str(data.get("permalink_url", f"https://www.facebook.com/{post_id}"))
                return post_id, permalink, data

            if post_type == "video":
                with media_file.open("rb") as fh:
                    resp = client.post(
                        f"{GRAPH_API_BASE}/{page_id}/videos",
                        data={"description": message, "access_token": access_token},
                        files={"source": (media_file.name, fh, mime)},
                    )
                data = self._parse_graph_response(resp)
                video_id = str(data.get("id", ""))
                permalink = str(data.get("permalink_url", f"https://www.facebook.com/{page_id}/videos/{video_id}"))
                return video_id, permalink, data

            # post_type == "reel" (Official 3-step Facebook Reels Publishing API)
            start_resp = client.post(
                f"{GRAPH_API_BASE}/{page_id}/video_reels",
                data={"upload_phase": "start", "access_token": access_token},
            )
            start_data = self._parse_graph_response(start_resp)
            video_id = str(start_data.get("video_id", ""))
            upload_url = str(start_data.get("upload_url") or f"{RUPLOAD_API_BASE}/{video_id}")
            if not video_id:
                raise FacebookAPIError("Facebook Reels start phase did not return video_id.", payload=start_data)

            video_bytes = media_file.read_bytes()
            upload_resp = client.post(
                upload_url,
                headers={
                    "Authorization": f"OAuth {access_token}",
                    "offset": "0",
                    "file_size": str(len(video_bytes)),
                    "Content-Type": "application/octet-stream",
                },
                content=video_bytes,
            )
            self._parse_graph_response(upload_resp)

            finish_resp = client.post(
                f"{GRAPH_API_BASE}/{page_id}/video_reels",
                data={
                    "upload_phase": "finish",
                    "video_id": video_id,
                    "video_state": "PUBLISHED",
                    "description": message,
                    "access_token": access_token,
                },
            )
            finish_data = self._parse_graph_response(finish_resp)
            post_id = str(finish_data.get("post_id") or video_id)
            permalink = str(finish_data.get("permalink_url", f"https://www.facebook.com/reel/{video_id}"))
            return post_id, permalink, {"start": start_data, "finish": finish_data}
        except httpx.RequestError as exc:
            raise FacebookAPIError(f"Network error publishing to Facebook Graph API: {exc}", status_code=503) from exc

    def verify_publication_status(self, session: Session, publication_id: str) -> dict[str, Any]:
        """Queries Facebook Graph API to verify a published post's live status and permalink."""
        record = session.get(PublicationRecord, publication_id)
        if record is None:
            raise LookupError("Publication record not found.")
        if not record.platform_post_id:
            raise ValueError("Publication record has no platform_post_id to verify.")

        account = session.get(SocialAccount, record.social_account_id) if record.social_account_id else None
        if account is None:
            raise LookupError("Associated Facebook Page account not found.")
        token = self.credentials.get_secret(account.credential_ref) if account.credential_ref else None
        if not token:
            raise PermissionError("Facebook Page access token is missing from credential vault.")

        client = self._client()
        try:
            resp = client.get(
                f"{GRAPH_API_BASE}/{record.platform_post_id}",
                params={"fields": "id,permalink_url,created_time,is_published", "access_token": token},
            )
            data = self._parse_graph_response(resp)
            if data.get("permalink_url"):
                record.permalink_url = str(data["permalink_url"])
            is_pub = data.get("is_published", True)
            record.status = "published" if is_pub else "unpublished"
            payload = dict(record.response_payload or {})
            payload["verified_at"] = datetime.now(timezone.utc).isoformat()
            payload["verification_response"] = data
            record.response_payload = payload
            session.commit()
            session.refresh(record)
            return self.serialize_publication(record)
        except httpx.RequestError as exc:
            raise FacebookAPIError(f"Network error verifying Facebook post: {exc}", status_code=503) from exc
        finally:
            self._close_if_owned(client)

    def create_manual_export_bundle(
        self,
        session: Session,
        *,
        content_id: str | None = None,
        scheduled_post_id: str | None = None,
        media_asset_id: str | None = None,
        message: str | None = None,
        post_type: str = "text",
    ) -> dict[str, Any]:
        """Fallback manual export package when user prefers manual posting or API is offline."""
        scheduled_post = session.get(ScheduledPost, scheduled_post_id) if scheduled_post_id else None
        if scheduled_post is not None:
            content_id = content_id or scheduled_post.content_id
            media_asset_id = media_asset_id or scheduled_post.media_asset_id

        content = session.get(GeneratedContent, content_id) if content_id else None
        asset = session.get(MediaAsset, media_asset_id) if media_asset_id else None
        final_message = self._compose_message(content, message)
        if not final_message and asset is None:
            raise ValueError("Provide a caption/message, content_id, or media_asset_id to build a manual export bundle.")

        export_dir = self.settings.data_dir / "exports" / "facebook_manual"
        export_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        base_name = f"fb_manual_{stamp}_{hashlib.md5(final_message.encode('utf-8')).hexdigest()[:6]}"

        bundle = {
            "export_type": "facebook_manual_publish_bundle",
            "post_type": post_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "caption_to_copy": final_message,
            "media_relative_path": asset.relative_path if asset else None,
            "media_filename": asset.filename if asset else None,
            "scheduled_for": scheduled_post.scheduled_for.isoformat() if scheduled_post else None,
            "steps": [
                "1. Open Meta Business Suite or your Facebook Page.",
                f"2. Choose '{post_type.title()}' post.",
                "3. Paste the exact caption from caption_to_copy.",
                "4. Attach the exported media file if included, review brand pricing/contact info, and publish.",
            ],
        }
        json_path = export_dir / f"{base_name}.json"
        txt_path = export_dir / f"{base_name}.txt"
        json_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8")
        txt_path.write_text(
            f"POST TYPE: {post_type}\n"
            f"MEDIA FILE: {asset.relative_path if asset else 'None'}\n"
            f"---\n{final_message}\n",
            encoding="utf-8",
        )
        return {
            **bundle,
            "bundle_json_relative_path": str(json_path.relative_to(self.settings.data_dir)),
            "caption_txt_relative_path": str(txt_path.relative_to(self.settings.data_dir)),
        }

    @staticmethod
    def serialize_publication(record: PublicationRecord) -> dict[str, Any]:
        return {
            "id": record.id,
            "scheduled_post_id": record.scheduled_post_id,
            "social_account_id": record.social_account_id,
            "platform": record.platform,
            "platform_post_id": record.platform_post_id,
            "permalink_url": record.permalink_url,
            "status": record.status,
            "error_message": record.error_message,
            "response_payload": record.response_payload or {},
            "published_at": record.published_at.isoformat() if record.published_at else None,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }
