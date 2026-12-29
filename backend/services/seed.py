"""Idempotent database seeding for the 8 AI employees, 3 AI providers, and PHP 400 budget."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.tables import Agent, ApiProvider, ApplicationLog, BudgetSetting

EIGHT_AI_EMPLOYEES = [
    {
        "slug": "marketing_director",
        "name": "Marketing Director",
        "role_title": "Campaign Strategy & Coordination Lead",
        "responsibilities": [
            "Create marketing strategies",
            "Plan campaigns",
            "Understand business objectives",
            "Assign work and coordinate other agents",
            "Monitor campaign progress and review deliverables",
            "Recommend improvements",
        ],
        "instructions": "Lead campaign strategy grounded strictly in saved business profile facts. Coordinate specialist agents without fabricating services or prices.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 80.0,
    },
    {
        "slug": "social_media_manager",
        "name": "Social Media Manager",
        "role_title": "Calendar, Scheduling & Publication Lead",
        "responsibilities": [
            "Manage the content calendar",
            "Plan Facebook posts",
            "Organize campaigns and scheduled posts",
            "Generate posting schedules in Asia/Manila",
            "Track publication status and prevent duplicates",
        ],
        "instructions": "Maintain the content calendar, enforce Asia/Manila schedules, and prevent duplicate or expired posts.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 40.0,
    },
    {
        "slug": "copywriter",
        "name": "Copywriter",
        "role_title": "Taglish, Filipino & English Copy Specialist",
        "responsibilities": [
            "Create natural Taglish, Filipino, and English captions",
            "Write promotional announcements and advertising headlines",
            "Generate calls to action and hashtags",
            "Produce caption variations avoiding generic AI clichés",
        ],
        "instructions": "Write natural, authentic Taglish, Filipino, and English marketing copy grounded strictly in saved business prices and promotions.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 80.0,
    },
    {
        "slug": "graphic_designer",
        "name": "Graphic Designer",
        "role_title": "Local Branded Visuals & Poster Specialist",
        "responsibilities": [
            "Generate promotional posters and advertising graphics",
            "Create service announcements and seasonal banners",
            "Produce Facebook graphics (1080x1080, 1080x1350, 1200x630, 1080x1920)",
            "Maintain consistent brand colors, typography, and logos",
        ],
        "instructions": "Design branded visual assets via local Pillow/OpenCV templates with editable project configurations.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 30.0,
    },
    {
        "slug": "video_editor",
        "name": "Video Editor",
        "role_title": "Reels, FFmpeg & Subtitle Production Specialist",
        "responsibilities": [
            "Import, trim, and merge video footage",
            "Detect scenes and reframe to 9:16 vertical Reels",
            "Generate subtitles and animated captions via Faster-Whisper",
            "Add logo overlays, transitions, and background music",
        ],
        "instructions": "Execute sequential CPU-first FFmpeg and Faster-Whisper video pipelines and validate output MP4 files before completion.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 20.0,
    },
    {
        "slug": "marketing_researcher",
        "name": "Marketing Researcher",
        "role_title": "Trends, Opportunities & Seasonal Insights",
        "responsibilities": [
            "Identify campaign opportunities and relevant trends",
            "Suggest seasonal promotions",
            "Analyze publicly accessible competitor information",
            "Recommend new marketing topics without fabricating research",
        ],
        "instructions": "Surface grounded campaign ideas and seasonal opportunities using only permitted sources; never fabricate market data.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 50.0,
    },
    {
        "slug": "marketing_analyst",
        "name": "Marketing Analyst",
        "role_title": "Real Performance & Engagement Reporting",
        "responsibilities": [
            "Analyze real publishing data from authorized APIs",
            "Measure reach, impressions, and engagement rates",
            "Compare campaign performance and generate reports",
            "Recommend improvements while labeling unavailable metrics",
        ],
        "instructions": "Report only verified metrics from authorized platform APIs and clearly label unavailable fields; never invent analytics.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 50.0,
    },
    {
        "slug": "qa_manager",
        "name": "Quality Assurance Manager",
        "role_title": "Brand, Price, Media & Publication Compliance",
        "responsibilities": [
            "Verify spelling and brand consistency",
            "Check promotional prices against saved business catalog",
            "Validate image and video dimensions",
            "Detect duplicate content and flag unsupported claims",
        ],
        "instructions": "Audit every deliverable for accuracy, brand consistency, media validity, duplicate risk, and publication readiness.",
        "assigned_provider": "ollama",
        "assigned_model": "qwen2.5:1.5b",
        "monthly_budget_php": 50.0,
    },
]

DEFAULT_PROVIDERS = [
    {
        "provider_key": "openai",
        "display_name": "OpenAI API",
        "provider_type": "cloud",
        "enabled": False,
        "is_default_cloud": True,
        "is_default_offline": False,
        "default_model": "gpt-4o-mini",
        "available_models": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1-nano"],
        "pricing_config": {
            "gpt-4o-mini": {"input_per_1m_usd": 0.15, "output_per_1m_usd": 0.60},
            "gpt-4.1-mini": {"input_per_1m_usd": 0.40, "output_per_1m_usd": 1.60},
            "gpt-4.1-nano": {"input_per_1m_usd": 0.10, "output_per_1m_usd": 0.40},
        },
        "base_url": "https://api.openai.com/v1",
        "health_status": "unconfigured",
    },
    {
        "provider_key": "claude",
        "display_name": "Anthropic Claude API",
        "provider_type": "cloud",
        "enabled": False,
        "is_default_cloud": False,
        "is_default_offline": False,
        "default_model": "claude-3-5-haiku-latest",
        "available_models": ["claude-3-5-haiku-latest", "claude-3-7-sonnet-latest"],
        "pricing_config": {
            "claude-3-5-haiku-latest": {"input_per_1m_usd": 0.80, "output_per_1m_usd": 4.00},
            "claude-3-7-sonnet-latest": {"input_per_1m_usd": 3.00, "output_per_1m_usd": 15.00},
        },
        "base_url": "https://api.anthropic.com/v1",
        "health_status": "disabled",
    },
    {
        "provider_key": "ollama",
        "display_name": "Ollama Local AI",
        "provider_type": "local",
        "enabled": True,
        "is_default_cloud": False,
        "is_default_offline": True,
        "default_model": "qwen2.5:1.5b",
        "available_models": ["qwen2.5:1.5b", "qwen2.5:0.5b", "qwen2.5:3b"],
        "pricing_config": {
            "qwen2.5:1.5b": {"input_per_1m_usd": 0.0, "output_per_1m_usd": 0.0},
            "qwen2.5:0.5b": {"input_per_1m_usd": 0.0, "output_per_1m_usd": 0.0},
            "qwen2.5:3b": {"input_per_1m_usd": 0.0, "output_per_1m_usd": 0.0},
        },
        "base_url": "http://127.0.0.1:11434",
        "health_status": "local_default",
    },
]


def seed_initial_data(session: Session) -> dict:
    """Idempotently seed the 8 AI employees, 3 providers, and default PHP 400 budget."""
    created_agents = 0
    for emp in EIGHT_AI_EMPLOYEES:
        exists = session.execute(select(Agent).where(Agent.slug == emp["slug"])).scalar_one_or_none()
        if not exists:
            session.add(Agent(**emp))
            created_agents += 1

    created_providers = 0
    for prov in DEFAULT_PROVIDERS:
        exists = session.execute(
            select(ApiProvider).where(ApiProvider.provider_key == prov["provider_key"])
        ).scalar_one_or_none()
        if not exists:
            session.add(ApiProvider(**prov))
            created_providers += 1

    created_budget = 0
    budget_exists = session.execute(select(BudgetSetting)).scalars().first()
    if not budget_exists:
        session.add(
            BudgetSetting(
                currency_code="PHP",
                usd_to_php_rate=58.0,
                monthly_limit_php=400.0,
                daily_limit_php=25.0,
                openai_allocation_php=300.0,
                claude_allocation_php=100.0,
                ollama_allocation_php=0.0,
                warn_threshold_pct=70.0,
                stop_threshold_pct=90.0,
                reserve_pct=10.0,
                claude_budget_approved=False,
            )
        )
        created_budget = 1

    if created_agents or created_providers or created_budget:
        session.add(
            ApplicationLog(
                level="INFO",
                category="startup",
                message="Initialized default Local AI Marketing Agency database records.",
                details={
                    "created_agents": created_agents,
                    "created_providers": created_providers,
                    "created_budget": created_budget,
                },
            )
        )

    session.commit()
    return {
        "created_agents": created_agents,
        "created_providers": created_providers,
        "created_budget": created_budget,
    }
