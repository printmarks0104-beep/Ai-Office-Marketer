"""Campaign Manager, 8 AI Agents, Task Queue Recovery, and Caption Generator API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import Agent, AgentTask, Campaign, GeneratedContent
from backend.services.ai_router import AllProvidersUnavailableError
from backend.services.budget import BudgetExceededError

router = APIRouter(prefix="/api/v1", tags=["campaigns-and-agents"])


class PlanSevenDayRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    objective: str = Field(min_length=5, max_length=1000)
    language: str = Field(default="Taglish", pattern="^(Taglish|Filipino|English)$")
    business_id: str | None = None
    require_approval: bool = True


class RunCampaignRequest(BaseModel):
    provider: str | None = None
    model: str | None = None


class GenerateCaptionRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    language: str = Field(default="Taglish", pattern="^(Taglish|Filipino|English)$")
    content_type: str = "facebook_post"
    business_id: str | None = None
    campaign_id: str | None = None
    provider: str | None = None
    model: str | None = None


class AgentUpdateRequest(BaseModel):
    assigned_provider: str | None = None
    assigned_model: str | None = None
    instructions: str | None = None
    monthly_budget_php: float | None = Field(default=None, ge=0.0)


@router.get("/agents")
def list_agents(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        agents = session.scalars(select(Agent).order_by(Agent.name)).all()
        return {
            "agents": [
                {
                    "slug": a.slug,
                    "name": a.name,
                    "role_title": a.role_title,
                    "responsibilities": a.responsibilities or [],
                    "instructions": a.instructions,
                    "assigned_provider": a.assigned_provider,
                    "assigned_model": a.assigned_model,
                    "monthly_budget_php": a.monthly_budget_php,
                    "status": a.status,
                    "last_error": a.last_error,
                }
                for a in agents
            ]
        }


@router.put("/agents/{slug}")
def update_agent(slug: str, payload: AgentUpdateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        agent = session.scalars(select(Agent).where(Agent.slug == slug)).first()
        if not agent:
            raise HTTPException(status_code=404, detail=f"Agent '{slug}' not found.")
        for field, val in payload.model_dump(exclude_none=True).items():
            setattr(agent, field, val)
        session.commit()
        return {"status": "updated", "slug": agent.slug, "assigned_provider": agent.assigned_provider}


@router.get("/campaigns")
def list_campaigns(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        campaigns = session.scalars(select(Campaign).order_by(Campaign.created_at.desc())).all()
        items = []
        for c in campaigns:
            tasks = session.scalars(select(AgentTask).where(AgentTask.campaign_id == c.id)).all()
            items.append(
                {
                    "id": c.id,
                    "name": c.name,
                    "objective": c.objective,
                    "status": c.status,
                    "require_approval": c.require_approval,
                    "total_tasks": len(tasks),
                    "completed_tasks": sum(1 for t in tasks if t.status == "completed"),
                    "pending_tasks": sum(1 for t in tasks if t.status == "pending"),
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                }
            )
        return {"campaigns": items}


@router.post("/campaigns/plan-7day")
def plan_seven_day_campaign(payload: PlanSevenDayRequest, request: Request) -> dict:
    orchestrator = request.app.state.orchestrator
    return orchestrator.plan_seven_day_campaign(
        name=payload.name,
        objective=payload.objective,
        language=payload.language,
        business_id=payload.business_id,
        require_approval=payload.require_approval,
    )


@router.get("/campaigns/{campaign_id}")
def get_campaign_detail(campaign_id: str, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        c = session.scalars(select(Campaign).where(Campaign.id == campaign_id)).first()
        if not c:
            raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found.")
        tasks = session.scalars(
            select(AgentTask)
            .where(AgentTask.campaign_id == campaign_id)
            .order_by(AgentTask.priority.asc(), AgentTask.created_at.asc())
        ).all()
        return {
            "id": c.id,
            "name": c.name,
            "objective": c.objective,
            "status": c.status,
            "shared_context": c.shared_context,
            "tasks": [
                {
                    "id": t.id,
                    "agent_slug": t.agent_slug,
                    "title": t.title,
                    "status": t.status,
                    "priority": t.priority,
                    "depends_on_task_id": t.depends_on_task_id,
                    "retry_count": t.retry_count,
                    "error_message": t.error_message,
                    "output_preview": (t.output_payload or {}).get("text", "")[:300],
                }
                for t in tasks
            ],
        }


@router.post("/campaigns/{campaign_id}/run")
def run_campaign(campaign_id: str, payload: RunCampaignRequest, request: Request) -> dict:
    orchestrator = request.app.state.orchestrator
    try:
        return orchestrator.run_campaign(
            campaign_id,
            provider=payload.provider,
            model=payload.model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/tasks")
def list_tasks(request: Request, status: str | None = None) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        stmt = select(AgentTask).order_by(AgentTask.updated_at.desc()).limit(100)
        if status:
            stmt = select(AgentTask).where(AgentTask.status == status).order_by(AgentTask.updated_at.desc()).limit(100)
        tasks = session.scalars(stmt).all()
        return {
            "tasks": [
                {
                    "id": t.id,
                    "campaign_id": t.campaign_id,
                    "agent_slug": t.agent_slug,
                    "title": t.title,
                    "status": t.status,
                    "retry_count": t.retry_count,
                    "error_message": t.error_message,
                }
                for t in tasks
            ]
        }


@router.post("/tasks/recover")
def recover_tasks(request: Request) -> dict:
    return request.app.state.orchestrator.recover_pending_tasks()


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, request: Request) -> dict:
    try:
        return request.app.state.orchestrator.cancel_task(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/tasks/{task_id}/retry")
def retry_task(task_id: str, request: Request) -> dict:
    try:
        return request.app.state.orchestrator.retry_task(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/captions")
def list_captions(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        rows = session.scalars(
            select(GeneratedContent).order_by(GeneratedContent.created_at.desc()).limit(50)
        ).all()
        return {
            "captions": [
                {
                    "id": r.id,
                    "campaign_id": r.campaign_id,
                    "content_type": r.content_type,
                    "language": r.language,
                    "headline": r.headline,
                    "caption": r.caption,
                    "hashtags": r.hashtags or [],
                    "call_to_action": r.call_to_action,
                    "qa_status": r.qa_status,
                    "approval_status": r.approval_status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.post("/captions/generate")
def generate_caption(payload: GenerateCaptionRequest, request: Request) -> dict:
    orchestrator = request.app.state.orchestrator
    try:
        return orchestrator.generate_caption(
            topic=payload.topic,
            language=payload.language,
            business_id=payload.business_id,
            campaign_id=payload.campaign_id,
            content_type=payload.content_type,
            provider=payload.provider,
            model=payload.model,
        )
    except BudgetExceededError as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    except AllProvidersUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={"message": str(exc), "saved_task_id": exc.saved_task_id},
        ) from exc
