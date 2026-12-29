"""Live 3D AI Office state & zero-token event stream endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import Agent, AgentTask, ApplicationLog

router = APIRouter(prefix="/api/v1/office", tags=["3d-office"])

DESK_LAYOUT = {
    "marketing_director": {"x": 0.0, "z": -4.2, "zone": "Executive Corner", "color": "#f59e0b"},
    "social_media_manager": {"x": -4.2, "z": -1.2, "zone": "Social Command", "color": "#3b82f6"},
    "copywriter": {"x": -1.4, "z": -1.2, "zone": "Copy Studio", "color": "#8b5cf6"},
    "graphic_designer": {"x": 1.4, "z": -1.2, "zone": "Design Bay", "color": "#ec4899"},
    "video_editor": {"x": 4.2, "z": -1.2, "zone": "Reels Edit Suite", "color": "#ef4444"},
    "marketing_researcher": {"x": -3.2, "z": 2.4, "zone": "Research Desk", "color": "#14b8a6"},
    "marketing_analyst": {"x": 0.0, "z": 2.4, "zone": "Analytics Hub", "color": "#06b6d4"},
    "qa_manager": {"x": 3.2, "z": 2.4, "zone": "QA Checkpoint", "color": "#10b981"},
}


class AgentStatusUpdate(BaseModel):
    status: str = Field(pattern="^(idle|working|waiting|error|completed)$")
    current_activity: str = Field(default="", max_length=240)


@router.get("/state")
def get_office_state(request: Request) -> dict:
    """Return all 8 AI employees with 3D desk coordinates, live status, and recent activity.

    Uses zero LLM tokens: reads strictly from local SQLite state.
    """
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        agents = session.scalars(select(Agent).order_by(Agent.name)).all()
        recent_logs = session.scalars(
            select(ApplicationLog).order_by(ApplicationLog.created_at.desc()).limit(12)
        ).all()

        office_agents = []
        for agent in agents:
            latest_task = session.scalars(
                select(AgentTask)
                .where(AgentTask.agent_slug == agent.slug)
                .order_by(AgentTask.updated_at.desc())
                .limit(1)
            ).first()
            desk = DESK_LAYOUT.get(
                agent.slug,
                {"x": 0.0, "z": 0.0, "zone": "Workspace", "color": "#64748b"},
            )
            office_agents.append(
                {
                    "slug": agent.slug,
                    "name": agent.name,
                    "role_title": agent.role_title,
                    "status": agent.status,
                    "assigned_provider": agent.assigned_provider,
                    "assigned_model": agent.assigned_model,
                    "responsibilities": agent.responsibilities or [],
                    "last_error": agent.last_error,
                    "current_task": latest_task.title if latest_task else "Standing by for campaign assignment",
                    "desk": desk,
                }
            )

        events = [
            {
                "id": log.id,
                "level": log.level,
                "category": log.category,
                "message": log.message,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in recent_logs
        ]

    return {
        "token_cost": 0,
        "agents": office_agents,
        "recent_events": events,
    }


@router.post("/agents/{slug}/status")
def update_agent_office_status(slug: str, payload: AgentStatusUpdate, request: Request) -> dict:
    """Update an agent's live office status and append an audit event (zero LLM tokens)."""
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        agent = session.scalars(select(Agent).where(Agent.slug == slug)).first()
        if not agent:
            raise HTTPException(status_code=404, detail=f"Agent '{slug}' not found.")

        agent.status = payload.status
        if payload.status == "error" and payload.current_activity:
            agent.last_error = payload.current_activity
        elif payload.status != "error":
            agent.last_error = ""

        session.add(
            ApplicationLog(
                level="ERROR" if payload.status == "error" else "INFO",
                category="office_event",
                message=f"{agent.name} -> {payload.status}: {payload.current_activity or 'status updated'}",
                details={"agent_slug": slug, "status": payload.status},
            )
        )
        session.commit()

        return {
            "slug": agent.slug,
            "name": agent.name,
            "status": agent.status,
            "current_activity": payload.current_activity,
        }
