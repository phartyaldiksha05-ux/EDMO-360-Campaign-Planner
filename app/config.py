"""Environment-driven application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


@dataclass(frozen=True)
class Settings:
    """Immutable settings loaded from environment variables."""

    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development").strip().lower())
    app_name: str = field(default_factory=lambda: os.getenv("APP_NAME", "EDMO 360 - Campaign Planner"))
    institution_name: str = field(default_factory=lambda: os.getenv("INSTITUTION_NAME", "Connected University"))

    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'data' / 'edmo360.db').as_posix()}")
    )

    session_ttl_hours: int = field(default_factory=lambda: _get_int("SESSION_TTL_HOURS", 24))
    cookie_secure: bool = field(
        default_factory=lambda: _get_bool(
            "COOKIE_SECURE",
            os.getenv("APP_ENV", "development").strip().lower() == "production",
        )
    )
    session_cookie_name: str = "edmo360_session"
    csrf_header_name: str = "X-CSRF-Token"

    # Configurable Cost Per Registration (USD) for paid channels
    cpr_google_search: float = field(default_factory=lambda: _get_float("CPR_GOOGLE_SEARCH", 45.0))
    cpr_linkedin_ads: float = field(default_factory=lambda: _get_float("CPR_LINKEDIN_ADS", 60.0))
    cpr_meta_ads: float = field(default_factory=lambda: _get_float("CPR_META_ADS", 30.0))
    cpr_retargeting: float = field(default_factory=lambda: _get_float("CPR_RETARGETING", 20.0))

    # Zero-paid-budget organic baseline estimates
    organic_social_baseline_regs: int = field(default_factory=lambda: _get_int("ORGANIC_SOCIAL_BASELINE_REGS", 12))
    email_marketing_baseline_regs: int = field(default_factory=lambda: _get_int("EMAIL_MARKETING_BASELINE_REGS", 18))

    # Optional LLM provider (used starting in Phase 3; defaults to offline template generator)
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "template").strip().lower())
    llm_api_url: str = field(
        default_factory=lambda: os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions").strip()
    )
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "").strip())
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini").strip())
    llm_timeout_seconds: float = field(default_factory=lambda: _get_float("LLM_TIMEOUT_SECONDS", 20.0))

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def channel_cpr_map(self) -> dict[str, float]:
        return {
            "Google Search": self.cpr_google_search,
            "LinkedIn Ads": self.cpr_linkedin_ads,
            "Meta Ads": self.cpr_meta_ads,
            "Retargeting": self.cpr_retargeting,
            "Organic Social Media": 0.0,
            "Email Marketing": 0.0,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
