"""Наполняет БД синтетическими снимками для замера плана запроса."""

from __future__ import annotations

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

SEED_TICKERS = text("""
    INSERT INTO tickers (symbol, title)
    SELECT 'SEED' || g, 'Perf seed ' || g
    FROM generate_series(1, :count) AS g
    ON CONFLICT (symbol) DO NOTHING
    """)

SEED_SNAPSHOTS = text("""
    INSERT INTO price_snapshots (ticker_id, trade_date, open, high, low, close, volume)
    SELECT t.id,
           d::date,
           o.price,
           GREATEST(o.price, c.price) * 1.01,
           LEAST(o.price, c.price) * 0.99,
           c.price,
           1000000
    FROM tickers AS t
    CROSS JOIN generate_series(
        CAST(:start AS date), CAST(:end AS date), INTERVAL '1 day'
    ) AS d
    CROSS JOIN LATERAL (SELECT (100 + random() * 100)::numeric(18, 6) AS price) AS o
    CROSS JOIN LATERAL (SELECT (100 + random() * 100)::numeric(18, 6) AS price) AS c
    WHERE t.symbol LIKE 'SEED%'
    ON CONFLICT ON CONSTRAINT uq_snapshot_ticker_date DO NOTHING
    """)


async def main() -> None:
    """Создаёт 40 инструментов и порядка 146 тысяч снимков котировок."""
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(SEED_TICKERS, {"count": 40})
        await connection.execute(SEED_SNAPSHOTS, {"start": "2015-01-01", "end": "2025-01-01"})
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
