"""Central configuration – all settings loaded from environment / .env file."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── AI ──────────────────────────────────────────────────────────────────
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    claude_model: str = "claude-opus-4-6"

    # ── Platform credentials ────────────────────────────────────────────────
    upwork_username: str = Field(default="", alias="UPWORK_USERNAME")
    upwork_password: str = Field(default="", alias="UPWORK_PASSWORD")
    linkedin_username: str = Field(default="", alias="LINKEDIN_USERNAME")
    linkedin_password: str = Field(default="", alias="LINKEDIN_PASSWORD")
    fiverr_username: str = Field(default="", alias="FIVERR_USERNAME")
    fiverr_password: str = Field(default="", alias="FIVERR_PASSWORD")

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str = Field(
        default=f"sqlite:///{BASE_DIR}/job_agent.db", alias="DATABASE_URL"
    )

    # ── Scraping ──────────────────────────────────────────────────────────────
    request_delay_min: float = Field(default=3.0, alias="REQUEST_DELAY_MIN")
    request_delay_max: float = Field(default=8.0, alias="REQUEST_DELAY_MAX")

    # ── Job filters ───────────────────────────────────────────────────────────
    min_budget_usd: float = Field(default=300.0, alias="MIN_BUDGET_USD")
    min_client_rating: float = Field(default=4.0, alias="MIN_CLIENT_RATING")
    max_job_age_hours: int = Field(default=48, alias="MAX_JOB_AGE_HOURS")
    max_daily_applications: int = Field(default=20, alias="MAX_DAILY_APPLICATIONS")

    # ── Proposal ──────────────────────────────────────────────────────────────
    proposal_tone: Literal["conservative", "balanced", "aggressive"] = Field(
        default="balanced", alias="PROPOSAL_TONE"
    )

    # ── Feature flags ─────────────────────────────────────────────────────────
    auto_submit_enabled: bool = Field(default=False, alias="AUTO_SUBMIT_ENABLED")
    human_review_required: bool = Field(default=True, alias="HUMAN_REVIEW_REQUIRED")

    # ── Notifications ─────────────────────────────────────────────────────────
    webhook_url: str = Field(default="", alias="WEBHOOK_URL")

    # ── Job search keywords ────────────────────────────────────────────────────
    target_keywords: list[str] = [
        "website development",
        "web design",
        "web developer",
        "wordpress",
        "shopify",
        "landing page",
        "AI automation",
        "chatbot",
        "workflow automation",
        "no-code automation",
        "make.com",
        "zapier",
        "n8n",
        "business automation",
        "lead generation automation",
        "customer support automation",
    ]

    exclude_keywords: list[str] = [
        "react native",
        "mobile app",
        "ios",
        "android",
        "blockchain",
        "crypto",
        "nft",
        "game development",
    ]


settings = Settings()
