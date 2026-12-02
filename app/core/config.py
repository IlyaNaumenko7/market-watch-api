"""Конфигурация сервиса: читается из переменных окружения."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Market Watch API"
    app_version: str = "0.1.0"
    debug: bool = False
    database_url: str = "postgresql+psycopg://market:market@localhost:5432/market_watch"
    quote_provider: str = "fake"
    http_timeout: float = 10.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Возвращает настройки, закэшированные на процесс."""
    return Settings()
