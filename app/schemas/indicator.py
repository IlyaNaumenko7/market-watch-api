"""Схемы ответа индикаторов."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class IndicatorPoint(BaseModel):
    """Значения индикаторов на конкретную дату."""

    trade_date: date
    close: Decimal
    sma: Decimal | None
    ema: Decimal | None
    rsi: Decimal | None


class IndicatorSeries(BaseModel):
    """Ряд индикаторов по инструменту."""

    symbol: str
    period: int
    points: list[IndicatorPoint]
