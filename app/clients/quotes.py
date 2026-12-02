"""Провайдеры котировок: единый контракт и две реализации."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Protocol

import httpx


@dataclass(frozen=True, slots=True)
class Quote:
    """Дневная котировка, приведённая к внутреннему контракту."""

    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


class QuoteProvider(Protocol):
    """Источник исторических котировок."""

    async def fetch(self, symbol: str, start: date, end: date) -> list[Quote]:
        """Вернуть котировки за период включительно."""
        ...


def _money(value: float) -> Decimal:
    """Через str, чтобы не тащить двоичную погрешность float в Decimal."""
    return Decimal(str(round(value, 6)))


def _epoch(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())


class FakeQuoteProvider:
    """Детерминированный генератор: демо работает без внешних API."""

    def __init__(self, seed: int = 42) -> None:
        self._seed = seed

    async def fetch(self, symbol: str, start: date, end: date) -> list[Quote]:
        rng = random.Random(f"{self._seed}:{symbol}")
        price = 100.0 + rng.random() * 200.0
        quotes: list[Quote] = []
        current = start

        while current <= end:
            if current.weekday() < 5:
                open_ = price * (1 + rng.uniform(-0.005, 0.005))
                close = price * (1 + rng.normalvariate(0.0005, 0.015))
                # Инвариант OHLC: high/low накрывают тело свечи
                high = max(open_, close) * (1 + abs(rng.normalvariate(0.0, 0.01)))
                low = min(open_, close) * (1 - abs(rng.normalvariate(0.0, 0.01)))
                quotes.append(
                    Quote(
                        trade_date=current,
                        open=_money(open_),
                        high=_money(high),
                        low=_money(low),
                        close=_money(close),
                        volume=rng.randint(1_000_000, 50_000_000),
                    )
                )
                price = close
            current += timedelta(days=1)

        return quotes


class YahooQuoteProvider:
    """Реальные котировки через публичный chart-эндпоинт Yahoo Finance."""

    BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def fetch(self, symbol: str, start: date, end: date) -> list[Quote]:
        response = await self._client.get(
            f"{self.BASE_URL}/{symbol}",
            params={
                "period1": _epoch(start),
                "period2": _epoch(end) + 86400,
                "interval": "1d",
            },
        )
        response.raise_for_status()

        results = response.json().get("chart", {}).get("result") or []
        if not results:
            return []

        result = results[0]
        series = (result.get("indicators", {}).get("quote") or [{}])[0]

        quotes: list[Quote] = []
        # strict=False: Yahoo возвращает массивы разной длины при пропусках
        for ts, o, h, low_, c, v in zip(
            result.get("timestamp") or [],
            series.get("open") or [],
            series.get("high") or [],
            series.get("low") or [],
            series.get("close") or [],
            series.get("volume") or [],
            strict=False,
        ):
            if None in (ts, o, h, low_, c):
                continue
            quotes.append(
                Quote(
                    trade_date=datetime.fromtimestamp(ts, tz=timezone.utc).date(),
                    open=_money(o),
                    high=_money(h),
                    low=_money(low_),
                    close=_money(c),
                    volume=int(v or 0),
                )
            )
        return quotes
