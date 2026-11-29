"""Pydantic-схемы для тикеров."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

SYMBOL_PATTERN = r"^[A-Z0-9.\-]{1,32}$"


class TickerAdd(BaseModel):
    """Тикер для привязки к списку. Symbol нормализуется до проверки pattern."""

    symbol: str = Field(min_length=1, max_length=32, pattern=SYMBOL_PATTERN)
    title: str | None = Field(default=None, max_length=200)

    @field_validator("symbol", mode="before")
    @classmethod
    def normalize_symbol(cls, value: Any) -> Any:
        """Обрезает пробелы и приводит к верхнему регистру до валидации.

        Нестроковые значения пропускаем как есть — Pydantic сам выдаст
        корректную ошибку типа.
        """
        if isinstance(value, str):
            return value.strip().upper()
        return value


class TickerRead(BaseModel):
    """Публичное представление тикера."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    title: str | None
