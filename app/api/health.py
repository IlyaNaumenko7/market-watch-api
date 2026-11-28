"""Liveness-проба: процесс жив и отвечает."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Ответ liveness-пробы."""

    status: str
    service: str
    version: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Проверка живости процесса. ready-проба с БД появится на этапе 2."""
    settings = get_settings()
    return HealthResponse(status="ok", service=settings.app_name, version=settings.app_version)
