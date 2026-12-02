"""Pydantic-схемы для списков наблюдения."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.ticker import TickerRead


class WatchlistCreate(BaseModel):
    """Входные данные для создания списка."""

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class WatchlistUpdate(BaseModel):
    """Входные данные для обновления списка. Все поля опциональны."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None


class WatchlistRead(BaseModel):
    """Список с вложенными тикерами."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    created_at: datetime
    tickers: list[TickerRead] = []


class RefreshResult(BaseModel):
    """Итог обновления котировок."""

    tickers: int
    rows: int
