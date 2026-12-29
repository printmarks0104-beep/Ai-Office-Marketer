"""AI Provider Manager, Credential Setup, Budget Guard, and AI Router endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import ApiProvider, BudgetSetting
from backend.services.ai_router import AllProvidersUnavailableError
from backend.services.budget import BudgetExceededError

router = APIRouter(prefix="/api/v1", tags=["ai-providers"])


class ProviderUpdateRequest(BaseModel):
    enabled: bool | None = None
    default_model: str | None = None
    available_models: list[str] | None = None
    pricing_config: dict[str, Any] | None = None
    base_url: str | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=300)
    max_retries: int | None = Field(default=None, ge=0, le=5)


class CredentialSetRequest(BaseModel):
    api_key: str = Field(min_length=4)


class SwitchProviderRequest(BaseModel):
    target_provider: str
    model: str | None = None
    agent_slug: str | None = None
    task_context: dict[str, Any] | None = None
    confirm_paid_switch: bool = False


class BudgetUpdateRequest(BaseModel):
    usd_to_php_rate: float | None = Field(default=None, gt=1.0)
    monthly_limit_php: float | None = Field(default=None, ge=0.0)
    daily_limit_php: float | None = Field(default=None, ge=0.0)
    openai_allocation_php: float | None = Field(default=None, ge=0.0)
    claude_allocation_php: float | None = Field(default=None, ge=0.0)
    warn_threshold_pct: float | None = Field(default=None, ge=10.0, le=95.0)
    stop_threshold_pct: float | None = Field(default=None, ge=20.0, le=100.0)
    reserve_pct: float | None = Field(default=None, ge=0.0, le=50.0)
    claude_budget_approved: bool | None = None
    confirm_increase: bool = False


class ReconcileRequest(BaseModel):
    provider_key: str
    billed_usd: float = Field(ge=0.0)
    note: str = ""


class TestGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    provider: str | None = None
    model: str | None = None
    agent_slug: str = "copywriter"
    allow_local_fallback: bool = True


@router.get("/providers")
def list_providers(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    ai_router = request.app.state.ai_router

    with db_manager.SessionLocal() as session:
        providers = session.scalars(select(ApiProvider).order_by(ApiProvider.provider_key)).all()
        items = []
        for p in providers:
            key_name = f"api_key:{p.provider_key}"
            has_key = True if p.provider_key == "ollama" else ai_router.credentials.has_secret(key_name)
            hint = None if p.provider_key == "ollama" else ai_router.credentials.get_masked_hint(key_name)
            items.append(
                {
                    "provider_key": p.provider_key,
                    "display_name": p.display_name,
                    "provider_type": p.provider_type,
                    "enabled": p.enabled,
                    "is_default_cloud": p.is_default_cloud,
                    "is_default_offline": p.is_default_offline,
                    "default_model": p.default_model,
                    "available_models": p.available_models or [],
                    "pricing_config": p.pricing_config or {},
                    "base_url": p.base_url,
                    "timeout_seconds": p.timeout_seconds,
                    "max_retries": p.max_retries,
                    "health_status": p.health_status,
                    "has_credentials": has_key,
                    "credential_hint": hint,
                }
            )
    return {"providers": items}


@router.put("/providers/{provider_key}")
def update_provider(provider_key: str, payload: ProviderUpdateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    ai_router = request.app.state.ai_router

    with db_manager.SessionLocal() as session:
        prov = session.scalars(
            select(ApiProvider).where(ApiProvider.provider_key == provider_key)
        ).first()
        if not prov:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_key}' not found.")

        if provider_key == "claude" and payload.enabled is True:
            budget = session.scalars(select(BudgetSetting)).first()
            has_key = ai_router.credentials.has_secret("api_key:claude")
            if not has_key:
                raise HTTPException(
                    status_code=400,
                    detail="Configure an Anthropic Claude API key before enabling Claude.",
                )
            if not budget or not budget.claude_budget_approved:
                raise HTTPException(
                    status_code=400,
                    detail="Approve Claude budget allocation in Budget Settings before enabling Claude.",
                )

        if provider_key == "openai" and payload.enabled is True:
            if not ai_router.credentials.has_secret("api_key:openai"):
                raise HTTPException(
                    status_code=400,
                    detail="Configure an OpenAI API key before enabling OpenAI.",
                )

        for field, value in payload.model_dump(exclude_none=True).items():
            setattr(prov, field, value)
        session.commit()

        return {
            "status": "updated",
            "provider_key": prov.provider_key,
            "enabled": prov.enabled,
            "default_model": prov.default_model,
        }


@router.post("/providers/{provider_key}/credentials")
def save_provider_credentials(provider_key: str, payload: CredentialSetRequest, request: Request) -> dict:
    if provider_key not in ("openai", "claude"):
        raise HTTPException(status_code=400, detail="Only 'openai' and 'claude' accept API keys.")
    ai_router = request.app.state.ai_router
    storage_backend = ai_router.credentials.set_secret(f"api_key:{provider_key}", payload.api_key)
    hint = ai_router.credentials.get_masked_hint(f"api_key:{provider_key}")
    return {
        "status": "stored",
        "provider_key": provider_key,
        "storage_backend": storage_backend,
        "credential_hint": hint,
    }


@router.delete("/providers/{provider_key}/credentials")
def delete_provider_credentials(provider_key: str, request: Request) -> dict:
    if provider_key not in ("openai", "claude"):
        raise HTTPException(status_code=400, detail="Only 'openai' and 'claude' store API keys.")
    ai_router = request.app.state.ai_router
    db_manager = request.app.state.db_manager
    removed = ai_router.credentials.delete_secret(f"api_key:{provider_key}")

    with db_manager.SessionLocal() as session:
        prov = session.scalars(select(ApiProvider).where(ApiProvider.provider_key == provider_key)).first()
        if prov:
            prov.enabled = False
            prov.health_status = "disabled" if provider_key == "claude" else "unconfigured"
            session.commit()

    return {"status": "deleted", "provider_key": provider_key, "removed": removed}


@router.post("/providers/{provider_key}/check")
def check_provider_health(provider_key: str, request: Request) -> dict:
    ai_router = request.app.state.ai_router
    try:
        return ai_router.check_provider(provider_key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/providers/switch")
def switch_active_provider(payload: SwitchProviderRequest, request: Request) -> dict:
    ai_router = request.app.state.ai_router
    try:
        return ai_router.switch_provider(
            target_provider=payload.target_provider,
            model=payload.model,
            agent_slug=payload.agent_slug,
            task_context=payload.task_context,
            confirm_paid_switch=payload.confirm_paid_switch,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/budget")
def get_budget_dashboard(request: Request, period_days: int = 30) -> dict:
    return request.app.state.ai_router.get_usage(period_days=period_days)


@router.put("/budget")
def update_budget(payload: BudgetUpdateRequest, request: Request) -> dict:
    ai_router = request.app.state.ai_router
    try:
        updates = payload.model_dump(exclude={"confirm_increase"}, exclude_none=True)
        return ai_router.budget.update_budget_settings(updates, confirm_increase=payload.confirm_increase)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/budget/reconcile")
def reconcile_budget(payload: ReconcileRequest, request: Request) -> dict:
    return request.app.state.ai_router.budget.reconcile_provider_billing(
        provider_key=payload.provider_key,
        billed_usd=payload.billed_usd,
        note=payload.note,
    )


@router.post("/ai/test-generate")
def test_generate(payload: TestGenerateRequest, request: Request) -> dict:
    ai_router = request.app.state.ai_router
    try:
        return ai_router.generate_text(
            payload.prompt,
            agent_slug=payload.agent_slug,
            provider=payload.provider,
            model=payload.model,
            allow_local_fallback=payload.allow_local_fallback,
        )
    except BudgetExceededError as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    except AllProvidersUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={"message": str(exc), "saved_task_id": exc.saved_task_id},
        ) from exc
