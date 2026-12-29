"""All 17 required SQLite/SQLAlchemy tables for Local AI Marketing Agency."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


# 1. Businesses
class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="")
    contact_email: Mapped[str] = mapped_column(String(200), default="")
    contact_phone: Mapped[str] = mapped_column(String(80), default="")
    website: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    target_customers: Mapped[str] = mapped_column(Text, default="")
    preferred_languages: Mapped[list] = mapped_column(JSON, default=lambda: ["Taglish", "English", "Filipino"])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 2. Brand settings
class BrandSetting(Base):
    __tablename__ = "brand_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, unique=True)
    logo_path: Mapped[str] = mapped_column(String(500), default="")
    brand_colors: Mapped[dict] = mapped_column(JSON, default=lambda: {"primary": "#1E3A8A", "secondary": "#F59E0B", "accent": "#10B981"})
    typography: Mapped[dict] = mapped_column(JSON, default=lambda: {"heading": "Inter", "body": "Inter"})
    brand_voice: Mapped[str] = mapped_column(Text, default="Friendly, clear, trustworthy, and locally relevant")
    marketing_guidelines: Mapped[str] = mapped_column(Text, default="")
    services_catalog: Mapped[list] = mapped_column(JSON, default=list)
    product_catalog: Mapped[list] = mapped_column(JSON, default=list)
    active_promotions: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 3. Campaigns
class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="draft")
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shared_context: Mapped[dict] = mapped_column(JSON, default=dict)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 4. Agents (The 8 AI Employees)
class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_title: Mapped[str] = mapped_column(String(120), nullable=False)
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    instructions: Mapped[str] = mapped_column(Text, default="")
    assigned_provider: Mapped[str] = mapped_column(String(40), default="ollama")
    assigned_model: Mapped[str] = mapped_column(String(120), default="qwen2.5:1.5b")
    monthly_budget_php: Mapped[float] = mapped_column(Float, default=50.0)
    status: Mapped[str] = mapped_column(String(40), default="idle")
    last_error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 5. Agent tasks
class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, default=new_uuid)
    campaign_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    agent_slug: Mapped[str] = mapped_column(String(64), ForeignKey("agents.slug", ondelete="CASCADE"), nullable=False)
    depends_on_task_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="pending")
    priority: Mapped[int] = mapped_column(Integer, default=5)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    input_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    output_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 6. Generated content
class GeneratedContent(Base):
    __tablename__ = "generated_content"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    campaign_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    business_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    content_type: Mapped[str] = mapped_column(String(60), default="facebook_post")
    language: Mapped[str] = mapped_column(String(40), default="Taglish")
    headline: Mapped[str] = mapped_column(String(255), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    call_to_action: Mapped[str] = mapped_column(String(255), default="")
    variation_group: Mapped[str] = mapped_column(String(64), default="")
    qa_status: Mapped[str] = mapped_column(String(40), default="pending")
    qa_notes: Mapped[str] = mapped_column(Text, default="")
    approval_status: Mapped[str] = mapped_column(String(40), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 7. Media assets
class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    media_type: Mapped[str] = mapped_column(String(40), default="image")
    mime_type: Mapped[str] = mapped_column(String(100), default="image/png")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    project_config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 8. Video projects
class VideoProject(Base):
    __tablename__ = "video_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    campaign_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16")
    resolution: Mapped[str] = mapped_column(String(16), default="720p")
    fps: Mapped[int] = mapped_column(Integer, default=30)
    timeline_config: Mapped[dict] = mapped_column(JSON, default=dict)
    subtitle_srt_path: Mapped[str] = mapped_column(String(500), default="")
    output_video_path: Mapped[str] = mapped_column(String(500), default="")
    render_status: Mapped[str] = mapped_column(String(40), default="draft")
    output_validated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 9. Social accounts
class SocialAccount(Base):
    __tablename__ = "social_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    platform: Mapped[str] = mapped_column(String(40), default="facebook_page")
    page_id: Mapped[str] = mapped_column(String(128), nullable=False)
    page_name: Mapped[str] = mapped_column(String(200), nullable=False)
    credential_ref: Mapped[str] = mapped_column(String(200), default="")
    granted_permissions: Mapped[list] = mapped_column(JSON, default=list)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 10. Scheduled posts
class ScheduledPost(Base):
    __tablename__ = "scheduled_posts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, default=new_uuid)
    campaign_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    content_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("generated_content.id", ondelete="SET NULL"), nullable=True)
    media_asset_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)
    social_account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("social_accounts.id", ondelete="SET NULL"), nullable=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    timezone_name: Mapped[str] = mapped_column(String(64), default="Asia/Manila")
    approval_status: Mapped[str] = mapped_column(String(40), default="pending_approval")
    publish_status: Mapped[str] = mapped_column(String(40), default="scheduled")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 11. Publication records
class PublicationRecord(Base):
    __tablename__ = "publication_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    scheduled_post_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("scheduled_posts.id", ondelete="SET NULL"), nullable=True)
    social_account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("social_accounts.id", ondelete="SET NULL"), nullable=True)
    platform: Mapped[str] = mapped_column(String(40), default="facebook_page")
    platform_post_id: Mapped[str] = mapped_column(String(128), default="")
    permalink_url: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(40), default="queued")
    response_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 12. API providers
class ApiProvider(Base):
    __tablename__ = "api_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(40), nullable=False)  # cloud | local
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default_cloud: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default_offline: Mapped[bool] = mapped_column(Boolean, default=False)
    default_model: Mapped[str] = mapped_column(String(120), default="")
    available_models: Mapped[list] = mapped_column(JSON, default=list)
    pricing_config: Mapped[dict] = mapped_column(JSON, default=dict)
    base_url: Mapped[str] = mapped_column(String(255), default="")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=60)
    max_retries: Mapped[int] = mapped_column(Integer, default=2)
    health_status: Mapped[str] = mapped_column(String(40), default="unconfigured")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 13. Usage records
class UsageRecord(Base):
    __tablename__ = "usage_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    agent_slug: Mapped[str] = mapped_column(String(64), default="")
    task_id: Mapped[str] = mapped_column(String(36), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost_php: Mapped[float] = mapped_column(Float, default=0.0)
    reconciled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 14. Budget settings
class BudgetSetting(Base):
    __tablename__ = "budget_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    currency_code: Mapped[str] = mapped_column(String(10), default="PHP")
    usd_to_php_rate: Mapped[float] = mapped_column(Float, default=58.0)
    monthly_limit_php: Mapped[float] = mapped_column(Float, default=400.0)
    daily_limit_php: Mapped[float] = mapped_column(Float, default=25.0)
    openai_allocation_php: Mapped[float] = mapped_column(Float, default=300.0)
    claude_allocation_php: Mapped[float] = mapped_column(Float, default=100.0)
    ollama_allocation_php: Mapped[float] = mapped_column(Float, default=0.0)
    warn_threshold_pct: Mapped[float] = mapped_column(Float, default=70.0)
    stop_threshold_pct: Mapped[float] = mapped_column(Float, default=90.0)
    reserve_pct: Mapped[float] = mapped_column(Float, default=10.0)
    claude_budget_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# 15. Automation schedules
class AutomationSchedule(Base):
    __tablename__ = "automation_schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    cadence: Mapped[str] = mapped_column(String(40), default="daily")  # daily | weekly | monthly
    timezone_name: Mapped[str] = mapped_column(String(64), default="Asia/Manila")
    schedule_config: Mapped[dict] = mapped_column(JSON, default=dict)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 16. Analytics
class AnalyticsRecord(Base):
    __tablename__ = "analytics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    publication_record_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("publication_records.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    period_type: Mapped[str] = mapped_column(String(20), default="daily")  # daily | weekly | monthly
    reach: Mapped[int | None] = mapped_column(Integer, nullable=True)
    impressions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reactions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clicks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    video_views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    engagement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    unavailable_metrics: Mapped[list] = mapped_column(JSON, default=list)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# 17. Application logs
class ApplicationLog(Base):
    __tablename__ = "application_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    level: Mapped[str] = mapped_column(String(20), default="INFO")
    category: Mapped[str] = mapped_column(String(60), default="system")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
