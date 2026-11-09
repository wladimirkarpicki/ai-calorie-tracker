"""Настройки бота из переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    bot_token: str
    openrouter_api_key: str
    google_ai_studio_key: str = ""
    vision_provider: str = "google"
    google_vision_model: str = "gemini-3.5-flash-lite"
    nvidia_api_key: str = ""
    database_url: str = ""
    redis_url: str = ""
    default_lang: str = "ru"
    free_daily_limit: int = 5
    pro_month_price_rub: int = 199
    pro_year_price_rub: int = 1490
    pro_month_price_usd: str = "2.99"
    pro_year_price_usd: str = "19.99"
    use_webhook: bool = False
    webhook_base_url: str = ""
    vision_chain: tuple[str, ...] = ("stealth/crouton-alpha",)
    # 152-ФЗ: полная политика /privacy публикуется только после
    # утверждения текста заказчиком (BLK-9) и заполнения полей
    # оператора. До этого /privacy отдаёт короткую заметку.
    privacy_published: bool = False
    privacy_operator: str = ""
    privacy_contact: str = ""
    privacy_location: str = ""
    privacy_providers: str = ""
    privacy_transborder: str = ""


def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise RuntimeError("BOT_TOKEN is required")
    api_key = os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required")
    return Settings(
        bot_token=token,
        openrouter_api_key=api_key,
        google_ai_studio_key=os.getenv("GOOGLE_AI_STUDIO_KEY", ""),
        nvidia_api_key=os.getenv("NVIDIA_API_KEY", ""),
        vision_provider=os.getenv("VISION_PROVIDER", "google"),
        google_vision_model=os.getenv("GOOGLE_MODEL", "gemini-3.5-flash-lite"),
        database_url=os.getenv("DATABASE_URL", "postgresql+asyncpg://calsnap:calsnap@db:5432/calsnap"),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        default_lang=os.getenv("DEFAULT_LANG", "ru"),
        free_daily_limit=int(os.getenv("FREE_DAILY_LIMIT", "5")),
        use_webhook=_bool("USE_WEBHOOK"),
        webhook_base_url=os.getenv("WEBHOOK_BASE_URL", ""),
        privacy_published=_bool("PRIVACY_PUBLISHED"),
        privacy_operator=os.getenv("PRIVACY_OPERATOR", ""),
        privacy_contact=os.getenv("PRIVACY_CONTACT", ""),
        privacy_location=os.getenv("PRIVACY_LOCATION", ""),
        privacy_providers=os.getenv("PRIVACY_PROVIDERS", ""),
        privacy_transborder=os.getenv("PRIVACY_TRANSBORDER", ""),
    )
