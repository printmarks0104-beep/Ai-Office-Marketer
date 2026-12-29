"""Dashboard summary endpoint aggregating live database state, budget, agents, and hardware."""

from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from backend.models.tables import (
    Agent,
    AgentTask,
    ApiProvider,
    BudgetSetting,
    Business,
    Campaign,
    GeneratedContent,
    MediaAsset,
    PublicationRecord,
    ScheduledPost,
    UsageRecord,
    VideoProject,
)
from backend.services.hardware import detect_hardware

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary(request: Request, check_ollama: bool = False) -> dict:
    db_manager = request.app.state.db_manager
    settings = request.app.state.settings

    with db_manager.SessionLocal() as session:
        counts = {
            "businesses": session.scalar(select(func.count()).select_from(Business)) or 0,
            "campaigns": session.scalar(select(func.count()).select_from(Campaign)) or 0,
            "agent_tasks": session.scalar(select(func.count()).select_from(AgentTask)) or 0,
            "generated_content": session.scalar(select(func.count()).select_from(GeneratedContent)) or 0,
            "media_assets": session.scalar(select(func.count()).select_from(MediaAsset)) or 0,
            "video_projects": session.scalar(select(func.count()).select_from(VideoProject)) or 0,
            "scheduled_posts": session.scalar(select(func.count()).select_from(ScheduledPost)) or 0,
            "published_posts": session.scalar(select(func.count()).select_from(PublicationRecord)) or 0,
        }

        agents = session.scalars(select(Agent).order_by(Agent.name)).all()
        providers = session.scalars(select(ApiProvider).order_by(ApiProvider.provider_key)).all()
        budget = session.scalars(select(BudgetSetting)).first()
        total_spent_php = session.scalar(select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0))) or 0.0

        agent_list = [
            {
                "slug": a.slug,
                "name": a.name,
                "role_title": a.role_title,
                "assigned_provider": a.assigned_provider,
                "assigned_model": a.assigned_model,
                "status": a.status,
                "monthly_budget_php": a.monthly_budget_php,
            }
            for a in agents
        ]

        provider_list = [
            {
                "provider_key": p.provider_key,
                "display_name": p.display_name,
                "provider_type": p.provider_type,
                "enabled": p.enabled,
                "default_model": p.default_model,
                "health_status": p.health_status,
            }
            for p in providers
        ]

        budget_summary = None
        if budget:
            monthly_limit = budget.monthly_limit_php or 400.0
            used_pct = round((total_spent_php / monthly_limit) * 100, 2) if monthly_limit > 0 else 0.0
            budget_summary = {
                "currency_code": budget.currency_code,
                "monthly_limit_php": budget.monthly_limit_php,
                "daily_limit_php": budget.daily_limit_php,
                "spent_php": round(float(total_spent_php), 2),
                "remaining_php": round(max(0.0, monthly_limit - float(total_spent_php)), 2),
                "used_percent": used_pct,
                "warn_threshold_pct": budget.warn_threshold_pct,
                "stop_threshold_pct": budget.stop_threshold_pct,
                "reserve_pct": budget.reserve_pct,
                "allocations": {
                    "openai": budget.openai_allocation_php,
                    "claude": budget.claude_allocation_php,
                    "ollama": budget.ollama_allocation_php,
                },
                "claude_budget_approved": budget.claude_budget_approved,
            }

    hardware = detect_hardware(settings, check_ollama_service=check_ollama)

    return {
        "phase": "Phase 1 — Foundation, Database, Dashboard & Hardware Detection",
        "counts": counts,
        "agents": agent_list,
        "providers": provider_list,
        "budget": budget_summary,
        "hardware": hardware,
    }
