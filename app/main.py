"""Точка входа FastAPI-приложения."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.api.health import router as health_router
from app.api.watchlists import router as watchlists_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    """Фабрика приложения: конфигурация и роутеры собираются в одном месте."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
    )
    application.include_router(health_router)
    application.include_router(watchlists_router)

    @application.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        """Корень ведёт в интерактивную документацию."""
        return RedirectResponse(url="/docs")

    return application


app = create_app()
