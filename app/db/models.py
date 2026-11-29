"""ORM-модели: списки наблюдения, инструменты и снимки котировок."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Table,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

watchlist_tickers = Table(
    "watchlist_tickers",
    Base.metadata,
    Column(
        "watchlist_id",
        ForeignKey("watchlists.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "ticker_id",
        ForeignKey("tickers.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Watchlist(Base):
    """Список наблюдения: именованная подборка инструментов."""

    __tablename__ = "watchlists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tickers: Mapped[list[Ticker]] = relationship(
        secondary=watchlist_tickers,
        back_populates="watchlists",
        lazy="selectin",
    )


class Ticker(Base):
    """Биржевой инструмент."""

    __tablename__ = "tickers"

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    watchlists: Mapped[list[Watchlist]] = relationship(
        secondary=watchlist_tickers,
        back_populates="tickers",
        lazy="selectin",
    )
    snapshots: Mapped[list[PriceSnapshot]] = relationship(
        back_populates="ticker", cascade="all, delete-orphan"
    )


class PriceSnapshot(Base):
    """Дневной снимок котировки инструмента."""

    __tablename__ = "price_snapshots"
    __table_args__ = (UniqueConstraint("ticker_id", "trade_date", name="uq_snapshot_ticker_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Отдельный индекс по ticker_id не нужен: композитный индекс из UNIQUE
    # уже покрывает поиск по левому префиксу (ticker_id).
    ticker_id: Mapped[int] = mapped_column(ForeignKey("tickers.id", ondelete="CASCADE"))
    trade_date: Mapped[date] = mapped_column(Date)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    high: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    low: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    volume: Mapped[int] = mapped_column(BigInteger)

    ticker: Mapped[Ticker] = relationship(back_populates="snapshots")
