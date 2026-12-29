"""Multi-Agent Campaign Orchestrator for the 8 AI Employees.

Implements:
  - 7-day campaign DAG task planning grounded in real saved business profile data
  - Sequential execution respecting Low Resource Mode
  - Shared campaign context and agent handoffs
  - Idempotency keys to prevent duplicate task creation
  - Strict loop/depth limits so agents never endlessly call one another
  - Task cancellation, retry, and restart recovery (Acceptance Test 14)
  - Zero-token live status updates reflected in the 3D Virtual AI Marketing Office
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.tables import (
    Agent,
    AgentTask,
    ApplicationLog,
    BrandSetting,
    Business,
    Campaign,
    GeneratedContent,
    ScheduledPost,
)
from backend.services.ai_router import AIRouter, AllProvidersUnavailableError
from backend.services.budget import BudgetExceededError

MAX_ORCHESTRATION_STEPS = 16  # Hard loop guard per campaign run


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _make_idempotency_key(*parts: str) -> str:
    raw = "|".join(p.strip().lower() for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _set_agent_status(session: Session, slug: str, status: str, message: str, level: str = "INFO") -> None:
    agent = session.scalars(select(Agent).where(Agent.slug == slug)).first()
    if agent:
        agent.status = status
        agent.last_error = message if status == "error" else ""
    session.add(
        ApplicationLog(
            level=level,
            category="orchestrator",
            message=f"[{slug}] {status}: {message}",
            details={"agent_slug": slug, "status": status},
        )
    )
    session.commit()


class MultiAgentOrchestrator:
    """Coordinates the Marketing Director and 7 specialized agents using the shared AIRouter."""

    def __init__(self, session_factory, ai_router: AIRouter):
        self.session_factory = session_factory
        self.ai_router = ai_router

    def _load_business_context(self, session: Session, business_id: str | None) -> dict[str, Any]:
        business = None
        if business_id:
            business = session.scalars(select(Business).where(Business.id == business_id)).first()
        if not business:
            business = session.scalars(select(Business).where(Business.is_active == True)).first()  # noqa: E712

        if not business:
            return {
                "business_id": None,
                "name": "Unnamed Business (configure Brand Management to personalize)",
                "industry": "",
                "target_customers": "",
                "preferred_languages": ["Taglish", "English", "Filipino"],
                "contact_phone": "",
                "contact_email": "",
                "address": "",
                "brand_voice": "Friendly, clear, trustworthy, locally relevant",
                "services_catalog": [],
                "product_catalog": [],
                "active_promotions": [],
                "grounding_warning": "No saved business profile found; do not invent prices, discounts, or contact details.",
            }

        brand = session.scalars(select(BrandSetting).where(BrandSetting.business_id == business.id)).first()
        return {
            "business_id": business.id,
            "name": business.name,
            "industry": business.industry,
            "target_customers": business.target_customers,
            "preferred_languages": business.preferred_languages or ["Taglish", "English", "Filipino"],
            "contact_phone": business.contact_phone,
            "contact_email": business.contact_email,
            "address": business.address,
            "brand_voice": brand.brand_voice if brand else "Friendly, clear, trustworthy",
            "marketing_guidelines": brand.marketing_guidelines if brand else "",
            "services_catalog": brand.services_catalog if brand else [],
            "product_catalog": brand.product_catalog if brand else [],
            "active_promotions": brand.active_promotions if brand else [],
        }

    def recover_pending_tasks(self) -> dict[str, Any]:
        """Reset any interrupted `in_progress` tasks back to `pending` after an app restart."""
        recovered_ids: list[str] = []
        with self.session_factory() as session:
            interrupted = session.scalars(
                select(AgentTask).where(AgentTask.status == "in_progress")
            ).all()
            for task in interrupted:
                task.status = "pending"
                task.error_message = "Recovered after application restart; ready to resume."
                recovered_ids.append(task.id)
                _set_agent_status(session, task.agent_slug, "idle", f"Recovered pending task '{task.title}'")

            if recovered_ids:
                session.add(
                    ApplicationLog(
                        level="INFO",
                        category="recovery",
                        message=f"Recovered {len(recovered_ids)} interrupted task(s) on startup.",
                        details={"recovered_task_ids": recovered_ids},
                    )
                )
                session.commit()

        return {"recovered_count": len(recovered_ids), "recovered_task_ids": recovered_ids}

    def generate_caption(
        self,
        *,
        topic: str,
        language: str = "Taglish",
        business_id: str | None = None,
        campaign_id: str | None = None,
        content_type: str = "facebook_post",
        variation_group: str = "",
        provider: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Generate a natural Taglish, Filipino, or English caption grounded in saved business data."""
        with self.session_factory() as session:
            biz_ctx = self._load_business_context(session, business_id)
            _set_agent_status(session, "copywriter", "working", f"Writing {language} caption: {topic[:60]}")

        system_prompt = (
            "You are the Copywriter for a local Philippine marketing agency. "
            "Write natural, conversational, high-converting captions without generic AI clichés. "
            "Use ONLY the real business facts provided below; NEVER invent prices, discounts, or contact details."
        )
        prompt = (
            f"Business Context:\n{json.dumps(biz_ctx, indent=2)}\n\n"
            f"Task: Write a {language} {content_type} caption about: {topic}\n"
            "Return valid JSON with keys: headline (str), caption (str), hashtags (list of strings), call_to_action (str)."
        )

        try:
            ai_res = self.ai_router.generate_structured(
                prompt,
                schema_hint='{"headline": str, "caption": str, "hashtags": [str], "call_to_action": str}',
                system_prompt=system_prompt,
                agent_slug="copywriter",
                provider=provider,
                model=model,
                context={"topic": topic, "language": language},
            )
        except (BudgetExceededError, AllProvidersUnavailableError):
            with self.session_factory() as session:
                _set_agent_status(session, "copywriter", "error", f"Caption generation paused for '{topic[:50]}'", "WARNING")
            raise

        parsed = ai_res.get("structured") if ai_res.get("valid_json") and isinstance(ai_res.get("structured"), dict) else {}
        headline = str(parsed.get("headline") or topic[:120])
        caption = str(parsed.get("caption") or ai_res["text"])
        hashtags = parsed.get("hashtags") if isinstance(parsed.get("hashtags"), list) else []
        cta = str(parsed.get("call_to_action") or "Send us a message to inquire.")

        with self.session_factory() as session:
            # Duplicate detection check against recent captions
            dup = session.scalars(
                select(GeneratedContent).where(GeneratedContent.caption == caption)
            ).first()
            qa_status = "flagged_duplicate" if dup else "pending"
            qa_notes = "Exact duplicate caption detected." if dup else "Ready for QA verification."

            record = GeneratedContent(
                campaign_id=campaign_id,
                business_id=biz_ctx.get("business_id"),
                content_type=content_type,
                language=language,
                headline=headline,
                caption=caption,
                hashtags=hashtags,
                call_to_action=cta,
                variation_group=variation_group,
                qa_status=qa_status,
                qa_notes=qa_notes,
                approval_status="draft",
            )
            session.add(record)
            _set_agent_status(session, "copywriter", "completed", f"Saved {language} caption '{headline[:50]}'")
            session.commit()

            return {
                "id": record.id,
                "language": record.language,
                "headline": record.headline,
                "caption": record.caption,
                "hashtags": record.hashtags,
                "call_to_action": record.call_to_action,
                "qa_status": record.qa_status,
                "qa_notes": record.qa_notes,
                "provider_key": ai_res["provider_key"],
                "model_id": ai_res["model_id"],
                "estimated_cost_php": ai_res["estimated_cost_php"],
                "used_local_fallback": ai_res["used_local_fallback"],
            }

    def plan_seven_day_campaign(
        self,
        *,
        name: str,
        objective: str,
        language: str = "Taglish",
        business_id: str | None = None,
        require_approval: bool = True,
    ) -> dict[str, Any]:
        """Create a 7-day campaign and seed an idempotent DAG of tasks across all 8 AI employees."""
        with self.session_factory() as session:
            biz_ctx = self._load_business_context(session, business_id)
            start_dt = _now_utc().replace(hour=1, minute=0, second=0, microsecond=0)  # 09:00 Asia/Manila
            end_dt = start_dt + timedelta(days=7)

            campaign = Campaign(
                business_id=biz_ctx.get("business_id"),
                name=name.strip(),
                objective=objective.strip(),
                status="planned",
                start_date=start_dt,
                end_date=end_dt,
                shared_context={
                    "business": biz_ctx,
                    "language": language,
                    "days": 7,
                    "timezone": "Asia/Manila",
                },
                require_approval=require_approval,
            )
            session.add(campaign)
            session.flush()

            # Ordered DAG workflow spanning all 8 AI employees
            dag_specs = [
                ("marketing_researcher", "Research seasonal angles & local campaign opportunities", None, 1),
                ("marketing_director", "Build 7-day campaign strategy & content pillars", "prev", 2),
                ("copywriter", "Draft 7 natural captions, headlines, CTAs & hashtags", "prev", 3),
                ("graphic_designer", "Plan promotional poster & banner layouts for Days 1-7", "prev", 4),
                ("video_editor", "Plan vertical Reel edit & subtitle cue sheet", "prev", 5),
                ("qa_manager", "Audit captions, prices, brand consistency & duplicates", "prev", 6),
                ("social_media_manager", "Build 7-day Asia/Manila posting schedule", "prev", 7),
                ("marketing_analyst", "Define tracking KPIs & baseline analytics checklist", "prev", 8),
            ]

            created_tasks: list[dict[str, Any]] = []
            prev_task_id: str | None = None
            for slug, title, dep_mode, priority in dag_specs:
                idem_key = _make_idempotency_key(campaign.id, slug, title)
                existing = session.scalars(
                    select(AgentTask).where(AgentTask.idempotency_key == idem_key)
                ).first()
                if existing:
                    prev_task_id = existing.id
                    continue

                task = AgentTask(
                    idempotency_key=idem_key,
                    campaign_id=campaign.id,
                    agent_slug=slug,
                    depends_on_task_id=prev_task_id if dep_mode == "prev" else None,
                    title=title,
                    status="pending",
                    priority=priority,
                    input_payload={"objective": objective, "language": language, "days": 7},
                )
                session.add(task)
                session.flush()
                prev_task_id = task.id
                created_tasks.append(
                    {
                        "id": task.id,
                        "agent_slug": task.agent_slug,
                        "title": task.title,
                        "depends_on_task_id": task.depends_on_task_id,
                        "status": task.status,
                    }
                )

            _set_agent_status(
                session,
                "marketing_director",
                "waiting",
                f"Planned 7-day campaign '{campaign.name}' ({len(created_tasks)} tasks queued).",
            )
            session.commit()

            return {
                "campaign_id": campaign.id,
                "name": campaign.name,
                "status": campaign.status,
                "language": language,
                "task_count": len(created_tasks),
                "tasks": created_tasks,
            }

    def run_campaign(
        self,
        campaign_id: str,
        *,
        provider: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Execute pending DAG tasks sequentially with loop guard and live 3D Office updates."""
        executed = 0
        failed_task_id = None
        last_error = ""

        with self.session_factory() as session:
            campaign = session.scalars(select(Campaign).where(Campaign.id == campaign_id)).first()
            if not campaign:
                raise ValueError(f"Campaign '{campaign_id}' not found.")
            if campaign.status == "cancelled":
                raise ValueError("Cannot run a cancelled campaign.")
            campaign.status = "in_progress"
            shared_ctx = dict(campaign.shared_context or {})
            session.commit()

        for _step in range(MAX_ORCHESTRATION_STEPS):
            with self.session_factory() as session:
                tasks = session.scalars(
                    select(AgentTask)
                    .where(AgentTask.campaign_id == campaign_id)
                    .order_by(AgentTask.priority.asc(), AgentTask.created_at.asc())
                ).all()

                task_map = {t.id: t for t in tasks}
                next_task = None
                for t in tasks:
                    if t.status != "pending":
                        continue
                    dep_ok = (t.depends_on_task_id is None) or (
                        task_map.get(t.depends_on_task_id) is not None
                        and task_map[t.depends_on_task_id].status == "completed"
                    )
                    if dep_ok:
                        next_task = t
                        break

                if not next_task:
                    break

                next_task.status = "in_progress"
                _set_agent_status(session, next_task.agent_slug, "working", next_task.title)
                session.commit()

                task_id = next_task.id
                agent_slug = next_task.agent_slug
                task_title = next_task.title
                biz_ctx = shared_ctx.get("business", {})
                language = shared_ctx.get("language", "Taglish")

            try:
                prompt = (
                    f"Campaign: {campaign.name}\nObjective: {campaign.objective}\n"
                    f"Preferred Language: {language}\n"
                    f"Business Context (use ONLY these real facts): {json.dumps(biz_ctx)}\n\n"
                    f"Your Role: {agent_slug}\nTask: {task_title}\n"
                    "Provide a concise, actionable output grounded strictly in the business facts."
                )
                ai_res = self.ai_router.generate_text(
                    prompt,
                    agent_slug=agent_slug,
                    provider=provider,
                    model=model,
                    task_id=task_id,
                    context={"campaign_id": campaign_id, "task_title": task_title},
                )

                with self.session_factory() as session:
                    t = session.scalars(select(AgentTask).where(AgentTask.id == task_id)).first()
                    if t:
                        t.status = "completed"
                        t.output_payload = {
                            "text": ai_res["text"],
                            "provider_key": ai_res["provider_key"],
                            "model_id": ai_res["model_id"],
                            "estimated_cost_php": ai_res["estimated_cost_php"],
                        }
                        t.error_message = ""

                    # When copywriter completes, store 7 day-by-day draft entries
                    if agent_slug == "copywriter":
                        for day in range(1, 8):
                            session.add(
                                GeneratedContent(
                                    campaign_id=campaign_id,
                                    business_id=biz_ctx.get("business_id"),
                                    content_type="facebook_post",
                                    language=language,
                                    headline=f"Day {day} — {campaign.name}",
                                    caption=ai_res["text"][:600],
                                    hashtags=[],
                                    call_to_action="Message us to order or inquire.",
                                    variation_group=f"day_{day}",
                                    qa_status="pending",
                                    approval_status="draft",
                                )
                            )

                    # When social_media_manager completes, seed 7 pending-approval scheduled slots
                    if agent_slug == "social_media_manager":
                        base_dt = _now_utc().replace(hour=1, minute=0, second=0, microsecond=0)
                        for day in range(1, 8):
                            slot_dt = base_dt + timedelta(days=day)
                            idem = _make_idempotency_key("schedule", campaign_id, f"day_{day}")
                            exists = session.scalars(
                                select(ScheduledPost).where(ScheduledPost.idempotency_key == idem)
                            ).first()
                            if not exists:
                                session.add(
                                    ScheduledPost(
                                        idempotency_key=idem,
                                        campaign_id=campaign_id,
                                        scheduled_for=slot_dt,
                                        expires_at=slot_dt + timedelta(days=2),
                                        timezone_name="Asia/Manila",
                                        approval_status="pending_approval",
                                        publish_status="scheduled",
                                    )
                                )

                    _set_agent_status(session, agent_slug, "completed", f"Completed: {task_title}")
                    session.commit()
                    executed += 1

            except (BudgetExceededError, AllProvidersUnavailableError) as exc:
                failed_task_id = task_id
                last_error = str(exc)
                with self.session_factory() as session:
                    t = session.scalars(select(AgentTask).where(AgentTask.id == task_id)).first()
                    if t:
                        t.status = "pending"  # Preserved for later retry
                        t.error_message = last_error
                    _set_agent_status(session, agent_slug, "error", last_error, "WARNING")
                    session.commit()
                break

        with self.session_factory() as session:
            campaign = session.scalars(select(Campaign).where(Campaign.id == campaign_id)).first()
            tasks = session.scalars(select(AgentTask).where(AgentTask.campaign_id == campaign_id)).all()
            completed_count = sum(1 for t in tasks if t.status == "completed")
            if campaign:
                if completed_count == len(tasks) and len(tasks) > 0:
                    campaign.status = "completed_awaiting_approval"
                elif failed_task_id:
                    campaign.status = "paused"
                session.commit()

            return {
                "campaign_id": campaign_id,
                "status": campaign.status if campaign else "unknown",
                "executed_this_run": executed,
                "completed_tasks": completed_count,
                "total_tasks": len(tasks),
                "failed_task_id": failed_task_id,
                "last_error": last_error,
            }

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            task = session.scalars(select(AgentTask).where(AgentTask.id == task_id)).first()
            if not task:
                raise ValueError(f"Task '{task_id}' not found.")
            task.status = "cancelled"
            _set_agent_status(session, task.agent_slug, "idle", f"Cancelled task '{task.title}'")
            session.commit()
            return {"id": task.id, "status": task.status}

    def retry_task(self, task_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            task = session.scalars(select(AgentTask).where(AgentTask.id == task_id)).first()
            if not task:
                raise ValueError(f"Task '{task_id}' not found.")
            if task.retry_count >= task.max_retries:
                raise ValueError(f"Task '{task_id}' reached max retries ({task.max_retries}).")
            task.retry_count += 1
            task.status = "pending"
            task.error_message = ""
            _set_agent_status(session, task.agent_slug, "waiting", f"Queued retry #{task.retry_count} for '{task.title}'")
            session.commit()
            return {"id": task.id, "status": task.status, "retry_count": task.retry_count}
