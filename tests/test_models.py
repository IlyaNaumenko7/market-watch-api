"""Структурные проверки схемы: таблицы и ограничения целостности."""
from __future__ import annotations

from sqlalchemy import UniqueConstraint

from app.db.base import Base
from app.db.models import PriceSnapshot


def test_metadata_contains_expected_tables() -> None:
    assert set(Base.metadata.tables) == {
        "watchlists",
        "tickers",
        "watchlist_tickers",
        "price_snapshots",
    }


def test_snapshot_forbids_duplicate_ticker_and_date() -> None:
    names = {
        constraint.name
        for constraint in PriceSnapshot.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert "uq_snapshot_ticker_date" in names


def test_snapshot_prices_use_exact_numeric() -> None:
    column = PriceSnapshot.__table__.columns["close"]
    assert column.type.precision == 18
    assert column.type.scale == 6