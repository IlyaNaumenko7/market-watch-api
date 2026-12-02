"""Загрузка котировок: конкуррентно по тикерам, идемпотентно по дате."""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.quotes import QuoteProvider
from app.db.models import PriceSnapshot, Watchlist


async def refresh_watchlist(
    session: AsyncSession,
    watchlist: Watchlist,
    provider: QuoteProvider,
    start: date,
    end: date,
) -> int:
    """Тянет котировки всех тикеров параллельно и сохраняет их.

    Повторный вызов не создаёт дублей: INSERT ... ON CONFLICT DO UPDATE
    по именованному констрейнту (ticker_id, trade_date).
    """
    tickers = list(watchlist.tickers)
    if not tickers:
        return 0

    # gather запускает запросы конкуррентно: ожидание I/O overlapped
    results = await asyncio.gather(
        *(provider.fetch(ticker.symbol, start, end) for ticker in tickers)
    )

    rows = [
        {
            "ticker_id": ticker.id,
            "trade_date": quote.trade_date,
            "open": quote.open,
            "high": quote.high,
            "low": quote.low,
            "close": quote.close,
            "volume": quote.volume,
        }
        for ticker, quotes in zip(tickers, results, strict=True)
        for quote in quotes
    ]
    if not rows:
        return 0

    stmt = insert(PriceSnapshot).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_snapshot_ticker_date",
        set_={
            "open": stmt.excluded.open,
            "high": stmt.excluded.high,
            "low": stmt.excluded.low,
            "close": stmt.excluded.close,
            "volume": stmt.excluded.volume,
        },
    )
    await session.execute(stmt)
    await session.commit()
    return len(rows)
