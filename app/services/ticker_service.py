"""Работа с тикерами: поиск, создание, привязка к спискам."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Ticker, Watchlist


async def get_or_create_ticker(session: AsyncSession, symbol: str, title: str | None) -> Ticker:
    """Возвращает существующий тикер или создаёт новый.

    Реализует upsert по символу: два запроса в одной транзакции без
    блокировок, что достаточно для справочника с низкой частотой вставок.
    """
    normalized = symbol.upper()
    result = await session.execute(select(Ticker).where(Ticker.symbol == normalized))
    ticker = result.scalars().first()

    if ticker is not None:
        return ticker

    ticker = Ticker(symbol=normalized, title=title)
    session.add(ticker)
    await session.flush()
    return ticker


async def attach_ticker_to_watchlist(
    session: AsyncSession, watchlist: Watchlist, ticker: Ticker
) -> bool:
    """Добавляет тикер в список, если его там ещё нет. Возвращает, был ли он новым."""
    if ticker in watchlist.tickers:
        return False
    watchlist.tickers.append(ticker)
    await session.flush()
    return True


async def detach_ticker_from_watchlist(
    session: AsyncSession, watchlist: Watchlist, symbol: str
) -> bool:
    """Убирает тикер из списка по символу. Возвращает, был ли он там."""
    before = len(watchlist.tickers)
    watchlist.tickers = [t for t in watchlist.tickers if t.symbol != symbol]
    return len(watchlist.tickers) < before
