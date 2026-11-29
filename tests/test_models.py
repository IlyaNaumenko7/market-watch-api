"""Структурные проверки схемы: таблицы и ограничения целостности."""

from __future__ import annotations

from sqlalchemy import Numeric, UniqueConstraint

from app.db import models  # noqa: F401  регистрация моделей в Base.metadata
from app.db.base import Base


def test_metadata_contains_expected_tables() -> None:
    assert set(Base.metadata.tables) == {
        "watchlists",
        "tickers",
        "watchlist_tickers",
        "price_snapshots",
    }


def test_snapshot_forbids_duplicate_ticker_and_date() -> None:
    table = Base.metadata.tables["price_snapshots"]
    names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert "uq_snapshot_ticker_date" in names


def test_snapshot_prices_use_exact_numeric() -> None:
    table = Base.metadata.tables["price_snapshots"]
    for column_name in ("open", "high", "low", "close"):
        price_type = table.columns[column_name].type
        assert isinstance(price_type, Numeric), f"{column_name} должен быть Numeric"
        assert price_type.precision == 18
        assert price_type.scale == 6
