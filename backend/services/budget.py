"""API Budget Manager enforcing PHP 400 monthly ceiling, 70%/90%/10% policy, and pre-flight blocking."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.tables import Agent, ApiProvider, ApplicationLog, BudgetSetting, UsageRecord


class BudgetExceededError(Exception):
    """Raised before sending a paid API request when budget limits would be breached."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.details = details or {}


class BudgetManager:
    """Tracks token costs, estimates pre-flight charges, and enforces local spending ceilings."""

    def __init__(self, session_factory):
        self.session_factory = session_factory

    @staticmethod
    def _month_start_utc(now: datetime | None = None) -> datetime:
        ref = now or datetime.now(timezone.utc)
        return ref.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    @staticmethod
    def _day_start_utc(now: datetime | None = None) -> datetime:
        ref = now or datetime.now(timezone.utc)
        return ref.replace(hour=0, minute=0, second=0, microsecond=0)

    def get_budget_settings(self, session: Session) -> BudgetSetting:
        budget = session.scalars(select(BudgetSetting)).first()
        if not budget:
            budget = BudgetSetting()
            session.add(budget)
            session.commit()
        return budget

    def estimate_cost(
        self,
        provider_key: str,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
    ) -> dict[str, Any]:
        """Calculate estimated USD and PHP cost from configurable DB pricing records."""
        if provider_key == "ollama":
            return {
                "provider_key": provider_key,
                "model_id": model_id,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": 0.0,
                "estimated_cost_php": 0.0,
                "pricing_found": True,
            }

        with self.session_factory() as session:
            budget = self.get_budget_settings(session)
            provider = session.scalars(
                select(ApiProvider).where(ApiProvider.provider_key == provider_key)
            ).first()
            pricing_map = (provider.pricing_config or {}) if provider else {}
            model_price = pricing_map.get(model_id)

            if not model_price:
                # Conservative fallback estimate if custom model ID has no explicit pricing yet
                in_rate = 1.0
                out_rate = 4.0
                pricing_found = False
            else:
                in_rate = float(model_price.get("input_per_1m_usd", 0.0))
                out_rate = float(model_price.get("output_per_1m_usd", 0.0))
                pricing_found = True

            cost_usd = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
            cost_php = cost_usd * float(budget.usd_to_php_rate or 58.0)

            return {
                "provider_key": provider_key,
                "model_id": model_id,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": round(cost_usd, 6),
                "estimated_cost_php": round(cost_php, 4),
                "usd_to_php_rate": float(budget.usd_to_php_rate or 58.0),
                "pricing_found": pricing_found,
            }

    def check_preflight_budget(
        self,
        provider_key: str,
        model_id: str,
        estimated_input_tokens: int,
        estimated_output_tokens: int,
        agent_slug: str = "",
    ) -> dict[str, Any]:
        """Reject paid requests before sending if they would breach monthly/daily/provider/agent caps."""
        if provider_key == "ollama":
            return {"allowed": True, "warning": False, "estimated_cost_php": 0.0, "reason": "local_free"}

        estimate = self.estimate_cost(provider_key, model_id, estimated_input_tokens, estimated_output_tokens)
        est_php = estimate["estimated_cost_php"]

        with self.session_factory() as session:
            budget = self.get_budget_settings(session)

            # Claude requires explicit budget approval
            if provider_key == "claude" and not budget.claude_budget_approved:
                self._log_block(session, provider_key, "Claude budget is not explicitly approved.")
                raise BudgetExceededError(
                    "Claude API requests are blocked until Claude credentials and budget allocation are explicitly approved.",
                    {"provider_key": provider_key},
                )

            month_start = self._month_start_utc()
            day_start = self._day_start_utc()

            monthly_spent = float(
                session.scalar(
                    select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                        UsageRecord.created_at >= month_start
                    )
                )
                or 0.0
            )
            daily_spent = float(
                session.scalar(
                    select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                        UsageRecord.created_at >= day_start
                    )
                )
                or 0.0
            )
            provider_spent = float(
                session.scalar(
                    select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                        UsageRecord.created_at >= month_start,
                        UsageRecord.provider_key == provider_key,
                    )
                )
                or 0.0
            )

            # Effective stop ceiling = monthly_limit * (stop_threshold_pct / 100) [default 90% = PHP 360 of 400]
            stop_ceiling_php = float(budget.monthly_limit_php) * (float(budget.stop_threshold_pct) / 100.0)
            warn_ceiling_php = float(budget.monthly_limit_php) * (float(budget.warn_threshold_pct) / 100.0)

            if monthly_spent + est_php > stop_ceiling_php:
                msg = (
                    f"Paid request blocked before sending: projected monthly spend "
                    f"PHP {monthly_spent + est_php:.2f} exceeds {budget.stop_threshold_pct:.0f}% stop ceiling "
                    f"(PHP {stop_ceiling_php:.2f} of PHP {budget.monthly_limit_php:.2f}; {budget.reserve_pct:.0f}% variance reserve protected)."
                )
                self._log_block(session, provider_key, msg)
                raise BudgetExceededError(msg, {"monthly_spent_php": monthly_spent, "stop_ceiling_php": stop_ceiling_php})

            if daily_spent + est_php > float(budget.daily_limit_php):
                msg = (
                    f"Paid request blocked before sending: projected daily spend "
                    f"PHP {daily_spent + est_php:.2f} exceeds daily ceiling PHP {budget.daily_limit_php:.2f}."
                )
                self._log_block(session, provider_key, msg)
                raise BudgetExceededError(msg, {"daily_spent_php": daily_spent, "daily_limit_php": budget.daily_limit_php})

            provider_cap = (
                float(budget.openai_allocation_php)
                if provider_key == "openai"
                else float(budget.claude_allocation_php)
                if provider_key == "claude"
                else 0.0
            )
            if provider_spent + est_php > provider_cap:
                msg = (
                    f"Paid request blocked before sending: projected {provider_key} spend "
                    f"PHP {provider_spent + est_php:.2f} exceeds provider allocation PHP {provider_cap:.2f}."
                )
                self._log_block(session, provider_key, msg)
                raise BudgetExceededError(msg, {"provider_spent_php": provider_spent, "provider_cap_php": provider_cap})

            if agent_slug:
                agent = session.scalars(select(Agent).where(Agent.slug == agent_slug)).first()
                if agent and agent.monthly_budget_php > 0:
                    agent_spent = float(
                        session.scalar(
                            select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                                UsageRecord.created_at >= month_start,
                                UsageRecord.agent_slug == agent_slug,
                            )
                        )
                        or 0.0
                    )
                    if agent_spent + est_php > float(agent.monthly_budget_php):
                        msg = (
                            f"Paid request blocked: agent '{agent_slug}' projected spend "
                            f"PHP {agent_spent + est_php:.2f} exceeds agent limit PHP {agent.monthly_budget_php:.2f}."
                        )
                        self._log_block(session, provider_key, msg)
                        raise BudgetExceededError(msg, {"agent_slug": agent_slug, "agent_spent_php": agent_spent})

            warning = (monthly_spent + est_php) >= warn_ceiling_php
            if warning:
                session.add(
                    ApplicationLog(
                        level="WARNING",
                        category="budget_alert",
                        message=f"Monthly API spend crossed {budget.warn_threshold_pct:.0f}% warning threshold (PHP {monthly_spent + est_php:.2f} / PHP {budget.monthly_limit_php:.2f}).",
                        details={"provider_key": provider_key, "projected_php": round(monthly_spent + est_php, 2)},
                    )
                )
                session.commit()

            return {
                "allowed": True,
                "warning": warning,
                "estimated_cost_php": est_php,
                "monthly_spent_php": round(monthly_spent, 4),
                "stop_ceiling_php": round(stop_ceiling_php, 2),
            }

    @staticmethod
    def _log_block(session: Session, provider_key: str, message: str) -> None:
        session.add(
            ApplicationLog(
                level="WARNING",
                category="budget_block",
                message=message,
                details={"provider_key": provider_key},
            )
        )
        session.commit()

    def record_usage(
        self,
        provider_key: str,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
        agent_slug: str = "",
        task_id: str = "",
    ) -> dict[str, Any]:
        estimate = self.estimate_cost(provider_key, model_id, input_tokens, output_tokens)
        with self.session_factory() as session:
            rec = UsageRecord(
                provider_key=provider_key,
                model_id=model_id,
                agent_slug=agent_slug,
                task_id=task_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=estimate["estimated_cost_usd"],
                estimated_cost_php=estimate["estimated_cost_php"],
                reconciled=(provider_key == "ollama"),
            )
            session.add(rec)
            session.commit()
            return {
                "id": rec.id,
                "provider_key": rec.provider_key,
                "model_id": rec.model_id,
                "input_tokens": rec.input_tokens,
                "output_tokens": rec.output_tokens,
                "estimated_cost_usd": rec.estimated_cost_usd,
                "estimated_cost_php": rec.estimated_cost_php,
            }

    def get_usage_summary(self, period_days: int = 30) -> dict[str, Any]:
        since = datetime.now(timezone.utc) - timedelta(days=max(1, period_days))
        month_start = self._month_start_utc()
        day_start = self._day_start_utc()

        with self.session_factory() as session:
            budget = self.get_budget_settings(session)
            monthly_spent = float(
                session.scalar(
                    select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                        UsageRecord.created_at >= month_start
                    )
                )
                or 0.0
            )
            daily_spent = float(
                session.scalar(
                    select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                        UsageRecord.created_at >= day_start
                    )
                )
                or 0.0
            )

            by_provider = {}
            for pkey in ("openai", "claude", "ollama"):
                pspent = float(
                    session.scalar(
                        select(func.coalesce(func.sum(UsageRecord.estimated_cost_php), 0.0)).where(
                            UsageRecord.created_at >= month_start,
                            UsageRecord.provider_key == pkey,
                        )
                    )
                    or 0.0
                )
                by_provider[pkey] = round(pspent, 4)

            records = session.scalars(
                select(UsageRecord)
                .where(UsageRecord.created_at >= since)
                .order_by(UsageRecord.created_at.desc())
                .limit(50)
            ).all()

            monthly_limit = float(budget.monthly_limit_php or 400.0)
            used_pct = round((monthly_spent / monthly_limit) * 100.0, 2) if monthly_limit > 0 else 0.0
            stop_ceiling_php = round(monthly_limit * (float(budget.stop_threshold_pct) / 100.0), 2)

            return {
                "currency_code": budget.currency_code,
                "usd_to_php_rate": budget.usd_to_php_rate,
                "monthly_limit_php": monthly_limit,
                "daily_limit_php": budget.daily_limit_php,
                "monthly_spent_php": round(monthly_spent, 4),
                "daily_spent_php": round(daily_spent, 4),
                "remaining_php": round(max(0.0, monthly_limit - monthly_spent), 4),
                "stop_ceiling_php": stop_ceiling_php,
                "used_percent": used_pct,
                "warn_threshold_pct": budget.warn_threshold_pct,
                "stop_threshold_pct": budget.stop_threshold_pct,
                "reserve_pct": budget.reserve_pct,
                "warning_active": used_pct >= float(budget.warn_threshold_pct),
                "paid_requests_blocked": used_pct >= float(budget.stop_threshold_pct),
                "claude_budget_approved": budget.claude_budget_approved,
                "allocations_php": {
                    "openai": budget.openai_allocation_php,
                    "claude": budget.claude_allocation_php,
                    "ollama": budget.ollama_allocation_php,
                },
                "spent_by_provider_php": by_provider,
                "note": "Local cost estimates are tracked before and after requests; reconcile against official provider billing reports.",
                "recent_records": [
                    {
                        "id": r.id,
                        "provider_key": r.provider_key,
                        "model_id": r.model_id,
                        "agent_slug": r.agent_slug,
                        "input_tokens": r.input_tokens,
                        "output_tokens": r.output_tokens,
                        "estimated_cost_usd": r.estimated_cost_usd,
                        "estimated_cost_php": r.estimated_cost_php,
                        "reconciled": r.reconciled,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in records
                ],
            }

    def update_budget_settings(self, updates: dict[str, Any], confirm_increase: bool = False) -> dict[str, Any]:
        with self.session_factory() as session:
            budget = self.get_budget_settings(session)
            new_monthly = updates.get("monthly_limit_php")
            if new_monthly is not None and float(new_monthly) > float(budget.monthly_limit_php) and not confirm_increase:
                raise ValueError(
                    "Confirmation required before increasing the monthly spending limit. Set confirm_increase=true."
                )

            allowed_fields = {
                "usd_to_php_rate",
                "monthly_limit_php",
                "daily_limit_php",
                "openai_allocation_php",
                "claude_allocation_php",
                "warn_threshold_pct",
                "stop_threshold_pct",
                "reserve_pct",
                "claude_budget_approved",
            }
            for field, val in updates.items():
                if field in allowed_fields and val is not None:
                    setattr(budget, field, val)

            session.add(
                ApplicationLog(
                    level="INFO",
                    category="budget_update",
                    message=f"Budget settings updated (monthly ceiling: PHP {budget.monthly_limit_php:.2f}).",
                    details={"confirm_increase": confirm_increase},
                )
            )
            session.commit()
            return self.get_usage_summary()

    def reconcile_provider_billing(self, provider_key: str, billed_usd: float, note: str = "") -> dict[str, Any]:
        """Record a reconciliation entry comparing local estimates against official provider billing."""
        month_start = self._month_start_utc()
        with self.session_factory() as session:
            budget = self.get_budget_settings(session)
            records = session.scalars(
                select(UsageRecord).where(
                    UsageRecord.created_at >= month_start,
                    UsageRecord.provider_key == provider_key,
                )
            ).all()
            local_usd = sum(float(r.estimated_cost_usd) for r in records)
            for r in records:
                r.reconciled = True
            variance_usd = round(billed_usd - local_usd, 6)
            variance_php = round(variance_usd * float(budget.usd_to_php_rate or 58.0), 4)
            session.add(
                ApplicationLog(
                    level="INFO",
                    category="budget_reconciliation",
                    message=f"Reconciled {provider_key}: local ${local_usd:.4f} vs billed ${billed_usd:.4f} (variance PHP {variance_php:.2f}).",
                    details={"provider_key": provider_key, "local_usd": local_usd, "billed_usd": billed_usd, "note": note},
                )
            )
            session.commit()
            return {
                "provider_key": provider_key,
                "local_estimated_usd": round(local_usd, 6),
                "provider_billed_usd": round(billed_usd, 6),
                "variance_usd": variance_usd,
                "variance_php": variance_php,
                "reconciled_records": len(records),
            }
