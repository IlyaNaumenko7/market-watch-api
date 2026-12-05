"""Расчёт индикаторов: SMA оконной функцией SQL, EMA и RSI в Python."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PriceSnapshot


async def fetch_closes_with_sma(
    session: AsyncSession, ticker_id: int, period: int
) -> list[tuple[date, Decimal, Decimal | None]]:
    """Выбирает даты, цены закрытия и SMA, посчитанную в Postgres.

    Пока окно не заполнено, SMA равна NULL — то же поведение, что min_periods
    в pandas. Без этой проверки первые строки получили бы среднее по обрезанному
    окну, что не является SMA.
    """
    frame = (-(period - 1), 0)
    sma_avg = func.avg(PriceSnapshot.close).over(
        partition_by=PriceSnapshot.ticker_id,
        order_by=PriceSnapshot.trade_date,
        rows=frame,
    )
    window_size = func.count().over(
        partition_by=PriceSnapshot.ticker_id,
        order_by=PriceSnapshot.trade_date,
        rows=frame,
    )
    stmt = (
        select(
            PriceSnapshot.trade_date,
            PriceSnapshot.close,
            case((window_size == period, sma_avg), else_=None).label("sma"),
        )
        .where(PriceSnapshot.ticker_id == ticker_id)
        .order_by(PriceSnapshot.trade_date)
    )
    result = await session.execute(stmt)
    return [(row.trade_date, row.close, row.sma) for row in result]


def compute_ema(closes: list[Decimal], period: int) -> list[Decimal | None]:
    """EMA с затравкой из SMA первого окна; до заполнения окна — None."""
    if period <= 0:
        raise ValueError("period must be positive")

    multiplier = Decimal(2) / Decimal(period + 1)
    values: list[Decimal | None] = []
    previous: Decimal | None = None

    for index, close in enumerate(closes):
        if index + 1 < period:
            values.append(None)
            continue
        if previous is None:
            previous = sum(closes[:period], Decimal(0)) / Decimal(period)
        else:
            previous = (close - previous) * multiplier + previous
        values.append(previous)

    return values


def compute_rsi(closes: list[Decimal], period: int) -> list[Decimal | None]:
    """RSI по Уайлдеру: сглаженные средние приростов и потерь."""
    values: list[Decimal | None] = [None] * len(closes)
    if len(closes) <= period:
        return values

    gains: list[Decimal] = []
    losses: list[Decimal] = []
    for index in range(1, period + 1):
        change = closes[index] - closes[index - 1]
        gains.append(max(change, Decimal(0)))
        losses.append(max(-change, Decimal(0)))

    avg_gain = sum(gains, Decimal(0)) / Decimal(period)
    avg_loss = sum(losses, Decimal(0)) / Decimal(period)
    values[period] = _rsi_value(avg_gain, avg_loss)

    for index in range(period + 1, len(closes)):
        change = closes[index] - closes[index - 1]
        avg_gain = (avg_gain * Decimal(period - 1) + max(change, Decimal(0))) / Decimal(period)
        avg_loss = (avg_loss * Decimal(period - 1) + max(-change, Decimal(0))) / Decimal(period)
        values[index] = _rsi_value(avg_gain, avg_loss)

    return values


def _rsi_value(avg_gain: Decimal, avg_loss: Decimal) -> Decimal:
    """При нулевых потерях RSI = 100, деление на ноль не нужно."""
    if avg_loss == 0:
        return Decimal(100)
    relative_strength = avg_gain / avg_loss
    return Decimal(100) - Decimal(100) / (Decimal(1) + relative_strength)
