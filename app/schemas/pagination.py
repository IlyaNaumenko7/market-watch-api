"""Общие параметры и ответ пагинации."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


class PaginationParams(BaseModel):
    """Query-параметры списка. Лимит ограничен сверху, чтобы не убить БД."""

    model_config = ConfigDict(frozen=True)

    offset: int = Field(ge=0, description="Сдвиг от начала коллекции")
    limit: int = Field(ge=1, le=MAX_LIMIT, default=DEFAULT_LIMIT, description="Размер страницы")


class Page(BaseModel, Generic[T]):
    """Страница результатов с общим количеством."""

    items: list[T]
    total: int
    offset: int
    limit: int
