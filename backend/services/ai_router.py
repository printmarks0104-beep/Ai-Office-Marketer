"""Centralized Provider-Independent AI Router shared by all 8 AI employees."""

from __future__ import annotations

import json
import threading
from typing import Any

from sqlalchemy import select

from backend.config import AppSettings, load_resource_limits
from backend.models.tables import Agent, AgentTask, ApiProvider, ApplicationLog
from backend.services.budget import BudgetExceededError, BudgetManager
from backend.services.credentials import CredentialStore
from backend.services.providers import ADAPTER_REGISTRY, ProviderError, ProviderResponse, estimate_tokens


class AllProvidersUnavailableError(Exception):
    """Raised when both selected cloud provider and local Ollama fallback fail; task is preserved as pending."""

    def __init__(self, message: str, saved_task_id: str | None = None):
        super().__init__(message)
        self.saved_task_id = saved_task_id


class AIRouter:
    """Single centralized AI abstraction required by Section 4 of the specification.

    Required methods:
      - generate_text()
      - generate_structured()
      - review_content()
      - classify_task()
      - check_provider()
      - estimate_cost()
      - get_usage()
      - switch_provider()
    """

    def __init__(self, settings: AppSettings, session_factory):
        self.settings = settings
        self.session_factory = session_factory
        self.credentials = CredentialStore(settings)
        self.budget = BudgetManager(session_factory)
        self._llm_lock = threading.Lock()  # Sequential LLM execution (Low Resource Mode)
        self.adapters = dict(ADAPTER_REGISTRY)

    def _get_provider_record(self, provider_key: str) -> ApiProvider | None:
        with self.session_factory() as session:
            return session.scalars(
                select(ApiProvider).where(ApiProvider.provider_key == provider_key)
            ).first()

    def _resolve_provider_and_model(
        self,
        provider_key: str | None,
        model_id: str | None,
        agent_slug: str = "",
    ) -> tuple[str, str]:
        with self.session_factory() as session:
            chosen_provider = provider_key
            chosen_model = model_id

            if not chosen_provider and agent_slug:
                agent = session.scalars(select(Agent).where(Agent.slug == agent_slug)).first()
                if agent:
                    chosen_provider = agent.assigned_provider
                    chosen_model = chosen_model or agent.assigned_model

            if not chosen_provider:
                chosen_provider = "ollama"

            prov = session.scalars(
                select(ApiProvider).where(ApiProvider.provider_key == chosen_provider)
            ).first()
            if prov and not chosen_model:
                chosen_model = prov.default_model

            return chosen_provider, chosen_model or "qwen2.5:1.5b"

    def _preserve_pending_task(
        self,
        *,
        task_id: str | None,
        agent_slug: str,
        prompt: str,
        system_prompt: str,
        context: dict[str, Any] | None,
        error_message: str,
    ) -> str:
        """Save or update a pending AgentTask when all AI providers fail so no data is lost."""
        with self.session_factory() as session:
            target_agent = agent_slug or "marketing_director"
            existing = (
                session.scalars(select(AgentTask).where(AgentTask.id == task_id)).first()
                if task_id
                else None
            )
            if existing:
                existing.status = "pending"
                existing.error_message = error_message
                existing.input_payload = {
                    **(existing.input_payload or {}),
                    "prompt": prompt,
                    "system_prompt": system_prompt,
                    "context": context or {},
                }
                session.commit()
                return existing.id

            task = AgentTask(
                agent_slug=target_agent,
                title=(prompt[:120] + "...") if len(prompt) > 120 else prompt,
                status="pending",
                input_payload={
                    "prompt": prompt,
                    "system_prompt": system_prompt,
                    "context": context or {},
                },
                error_message=error_message,
            )
            session.add(task)
            session.add(
                ApplicationLog(
                    level="WARNING",
                    category="ai_router",
                    message=f"All AI providers unavailable; preserved task as pending ({error_message[:140]}).",
                    details={"agent_slug": target_agent},
                )
            )
            session.commit()
            return task.id

    def _execute_single(
        self,
        *,
        provider_key: str,
        model_id: str,
        prompt: str,
        system_prompt: str,
        json_mode: bool,
        agent_slug: str,
        task_id: str,
    ) -> ProviderResponse:
        prov = self._get_provider_record(provider_key)
        if not prov:
            raise ProviderError(provider_key, f"Unknown provider '{provider_key}'.")

        if not prov.enabled:
            raise ProviderError(provider_key, f"Provider '{provider_key}' is currently disabled.")

        api_key = None if provider_key == "ollama" else self.credentials.get_secret(f"api_key:{provider_key}")
        if provider_key != "ollama" and not api_key:
            raise ProviderError(provider_key, f"API key for '{provider_key}' is not configured.")

        limits = load_resource_limits(self.settings)
        est_in = estimate_tokens(prompt + system_prompt)
        est_out = min(512, max(128, limits.llm_context_limit // 8))

        # Pre-flight budget guard BEFORE sending any paid request
        self.budget.check_preflight_budget(
            provider_key=provider_key,
            model_id=model_id,
            estimated_input_tokens=est_in,
            estimated_output_tokens=est_out,
            agent_slug=agent_slug,
        )

        adapter = self.adapters[provider_key]
        with self._llm_lock:
            resp = adapter.generate(
                base_url=prov.base_url,
                api_key=api_key,
                model_id=model_id,
                prompt=prompt,
                system_prompt=system_prompt,
                json_mode=json_mode,
                timeout=prov.timeout_seconds,
                max_retries=prov.max_retries,
                context_limit=limits.llm_context_limit,
            )

        self.budget.record_usage(
            provider_key=resp.provider_key,
            model_id=resp.model_id,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            agent_slug=agent_slug,
            task_id=task_id,
        )
        return resp

    def generate_text(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        agent_slug: str = "",
        provider: str | None = None,
        model: str | None = None,
        task_id: str = "",
        context: dict[str, Any] | None = None,
        allow_local_fallback: bool = True,
    ) -> dict[str, Any]:
        chosen_provider, chosen_model = self._resolve_provider_and_model(provider, model, agent_slug)
        used_fallback = False
        fallback_reason = ""

        try:
            resp = self._execute_single(
                provider_key=chosen_provider,
                model_id=chosen_model,
                prompt=prompt,
                system_prompt=system_prompt,
                json_mode=False,
                agent_slug=agent_slug,
                task_id=task_id,
            )
        except BudgetExceededError:
            # Budget blocks are explicit user guardrails; re-raise unless local fallback is explicitly requested
            raise
        except ProviderError as primary_err:
            # Never silently switch to a paid provider! Only fall back from cloud -> local Ollama.
            if allow_local_fallback and chosen_provider != "ollama":
                ollama_rec = self._get_provider_record("ollama")
                fallback_model = (ollama_rec.default_model if ollama_rec else "qwen2.5:1.5b") or "qwen2.5:1.5b"
                try:
                    resp = self._execute_single(
                        provider_key="ollama",
                        model_id=fallback_model,
                        prompt=prompt,
                        system_prompt=system_prompt,
                        json_mode=False,
                        agent_slug=agent_slug,
                        task_id=task_id,
                    )
                    used_fallback = True
                    fallback_reason = str(primary_err)
                except Exception as fallback_err:
                    saved_id = self._preserve_pending_task(
                        task_id=task_id or None,
                        agent_slug=agent_slug,
                        prompt=prompt,
                        system_prompt=system_prompt,
                        context=context,
                        error_message=f"Primary ({chosen_provider}): {primary_err} | Ollama fallback: {fallback_err}",
                    )
                    raise AllProvidersUnavailableError(
                        f"All AI providers failed. Task preserved as pending (id={saved_id}).",
                        saved_task_id=saved_id,
                    ) from fallback_err
            else:
                saved_id = self._preserve_pending_task(
                    task_id=task_id or None,
                    agent_slug=agent_slug,
                    prompt=prompt,
                    system_prompt=system_prompt,
                    context=context,
                    error_message=str(primary_err),
                )
                raise AllProvidersUnavailableError(
                    f"AI provider '{chosen_provider}' failed and no fallback was available. Task preserved as pending (id={saved_id}).",
                    saved_task_id=saved_id,
                ) from primary_err

        cost_info = self.budget.estimate_cost(resp.provider_key, resp.model_id, resp.input_tokens, resp.output_tokens)
        return {
            "text": resp.text,
            "provider_key": resp.provider_key,
            "model_id": resp.model_id,
            "input_tokens": resp.input_tokens,
            "output_tokens": resp.output_tokens,
            "estimated_cost_php": cost_info["estimated_cost_php"],
            "latency_ms": resp.latency_ms,
            "used_local_fallback": used_fallback,
            "fallback_reason": fallback_reason,
            "context_preserved": context or {},
        }

    def generate_structured(
        self,
        prompt: str,
        *,
        schema_hint: str = "JSON object",
        system_prompt: str = "",
        agent_slug: str = "",
        provider: str | None = None,
        model: str | None = None,
        task_id: str = "",
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        structured_system = (
            f"{system_prompt}\nReturn ONLY valid JSON matching: {schema_hint}. Do not include markdown fences."
        ).strip()
        result = self.generate_text(
            prompt,
            system_prompt=structured_system,
            agent_slug=agent_slug,
            provider=provider,
            model=model,
            task_id=task_id,
            context=context,
        )
        raw_text = result["text"].strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").replace("json\n", "", 1).strip()
        try:
            parsed = json.loads(raw_text)
            result["structured"] = parsed
            result["valid_json"] = True
        except json.JSONDecodeError:
            result["structured"] = None
            result["valid_json"] = False
        return result

    def review_content(
        self,
        content: str,
        *,
        criteria: list[str] | None = None,
        agent_slug: str = "qa_manager",
        provider: str | None = None,
        model: str | None = None,
        task_id: str = "",
    ) -> dict[str, Any]:
        checks = criteria or ["spelling", "brand_consistency", "accurate_pricing", "no_unsupported_claims"]
        prompt = (
            f"Review the following marketing content against these criteria: {', '.join(checks)}.\n"
            f"Return JSON with keys: approved (bool), issues (list of strings), suggestions (list of strings).\n\n"
            f"CONTENT:\n{content}"
        )
        return self.generate_structured(
            prompt,
            schema_hint='{"approved": bool, "issues": [str], "suggestions": [str]}',
            agent_slug=agent_slug,
            provider=provider,
            model=model,
            task_id=task_id,
        )

    def classify_task(
        self,
        task_description: str,
        *,
        categories: list[str] | None = None,
        agent_slug: str = "marketing_director",
        provider: str | None = None,
        model: str | None = None,
        task_id: str = "",
    ) -> dict[str, Any]:
        cats = categories or ["strategy", "copywriting", "graphic_design", "video_editing", "research", "analytics", "qa"]
        prompt = (
            f"Classify this marketing task into one of {cats}.\n"
            f"Return JSON with keys: category (string), confidence (0-1 float), recommended_agent (string).\n\n"
            f"TASK:\n{task_description}"
        )
        return self.generate_structured(
            prompt,
            schema_hint='{"category": str, "confidence": float, "recommended_agent": str}',
            agent_slug=agent_slug,
            provider=provider,
            model=model,
            task_id=task_id,
        )

    def check_provider(self, provider_key: str) -> dict[str, Any]:
        prov = self._get_provider_record(provider_key)
        if not prov:
            raise ValueError(f"Unknown provider '{provider_key}'.")

        adapter = self.adapters[provider_key]
        api_key = None if provider_key == "ollama" else self.credentials.get_secret(f"api_key:{provider_key}")
        health = adapter.check_health(base_url=prov.base_url, api_key=api_key)

        with self.session_factory() as session:
            db_prov = session.scalars(
                select(ApiProvider).where(ApiProvider.provider_key == provider_key)
            ).first()
            if db_prov:
                db_prov.health_status = health.get("status", "unknown")
                session.commit()

        return {
            "provider_key": provider_key,
            "enabled": prov.enabled,
            "has_credentials": True if provider_key == "ollama" else bool(api_key),
            **health,
        }

    def estimate_cost(
        self,
        provider_key: str,
        model_id: str,
        estimated_input_tokens: int,
        estimated_output_tokens: int,
    ) -> dict[str, Any]:
        return self.budget.estimate_cost(provider_key, model_id, estimated_input_tokens, estimated_output_tokens)

    def get_usage(self, period_days: int = 30) -> dict[str, Any]:
        return self.budget.get_usage_summary(period_days=period_days)

    def switch_provider(
        self,
        target_provider: str,
        *,
        model: str | None = None,
        agent_slug: str | None = None,
        task_context: dict[str, Any] | None = None,
        confirm_paid_switch: bool = False,
    ) -> dict[str, Any]:
        """Switch provider globally or per-agent while preserving task context and blocking silent paid switches."""
        if target_provider not in self.adapters:
            raise ValueError(f"Unsupported provider '{target_provider}'.")

        if target_provider in ("openai", "claude") and not confirm_paid_switch:
            raise PermissionError(
                f"Explicit confirmation (confirm_paid_switch=true) is required to switch to paid provider '{target_provider}'."
            )

        with self.session_factory() as session:
            prov = session.scalars(
                select(ApiProvider).where(ApiProvider.provider_key == target_provider)
            ).first()
            if not prov or not prov.enabled:
                raise ValueError(f"Provider '{target_provider}' must be enabled before switching to it.")

            chosen_model = model or prov.default_model
            updated_agents = []
            if agent_slug:
                agent = session.scalars(select(Agent).where(Agent.slug == agent_slug)).first()
                if not agent:
                    raise ValueError(f"Agent '{agent_slug}' not found.")
                agent.assigned_provider = target_provider
                agent.assigned_model = chosen_model
                updated_agents.append(agent.slug)
            else:
                agents = session.scalars(select(Agent)).all()
                for agent in agents:
                    agent.assigned_provider = target_provider
                    agent.assigned_model = chosen_model
                    updated_agents.append(agent.slug)

            session.add(
                ApplicationLog(
                    level="INFO",
                    category="provider_switch",
                    message=f"Switched {len(updated_agents)} agent(s) to {target_provider} ({chosen_model}).",
                    details={"target_provider": target_provider, "model": chosen_model, "agents": updated_agents},
                )
            )
            session.commit()

        return {
            "provider_key": target_provider,
            "model_id": chosen_model,
            "updated_agents": updated_agents,
            "preserved_context": task_context or {},
        }
