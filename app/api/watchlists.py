"""CRUD для списков наблюдения и загрузка котировок."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_quote_provider
from app.clients.quotes import QuoteProvider
from app.db.session import get_session
from app.schemas.pagination import Page, PaginationParams
from app.schemas.ticker import TickerAdd, TickerRead
from app.schemas.watchlist import (
    RefreshResult,
    WatchlistCreate,
    WatchlistRead,
    WatchlistUpdate,
)
from app.services import indicator_service, quote_service, ticker_service, watchlist_service
from app.schemas.indicator import IndicatorPoint, IndicatorSeries

router = APIRouter(prefix="/watchlists", tags=["watchlists"])


@router.post("", response_model=WatchlistRead, status_code=status.HTTP_201_CREATED)
async def create_watchlist(
    payload: WatchlistCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WatchlistRead:
    """Создаёт новый список наблюдения."""
    watchlist = await watchlist_service.create_watchlist(session, payload)
    return WatchlistRead.model_validate(watchlist)


@router.get("", response_model=Page[WatchlistRead])
async def list_watchlists(
    session: Annotated[AsyncSession, Depends(get_session)],
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> Page[WatchlistRead]:
    """Возвращает страницу списков наблюдения."""
    params = PaginationParams(offset=offset, limit=limit)
    page = await watchlist_service.list_watchlists(session, params)
    return Page(
        items=[WatchlistRead.model_validate(w) for w in page.items],
        total=page.total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get("/{watchlist_id}", response_model=WatchlistRead)
async def get_watchlist(
    watchlist_id: Annotated[int, Path(ge=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WatchlistRead:
    """Возвращает список по id."""
    watchlist = await watchlist_service.get_watchlist(session, watchlist_id)
    return WatchlistRead.model_validate(watchlist)


@router.patch("/{watchlist_id}", response_model=WatchlistRead)
async def update_watchlist(
    payload: WatchlistUpdate,
    watchlist_id: Annotated[int, Path(ge=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WatchlistRead:
    """Частично обновляет список."""
    watchlist = await watchlist_service.update_watchlist(session, watchlist_id, payload)
    return WatchlistRead.model_validate(watchlist)


@router.delete("/{watchlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_watchlist(
    watchlist_id: Annotated[int, Path(ge=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Удаляет список наблюдения и все его привязки к тикерам."""
    await watchlist_service.delete_watchlist(session, watchlist_id)


@router.post(
    "/{watchlist_id}/tickers",
    response_model=TickerRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_ticker(
    payload: TickerAdd,
    watchlist_id: Annotated[int, Path(ge=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TickerRead:
    """Добавляет тикер в список. Создаёт тикер в БД, если его там ещё нет."""
    watchlist = await watchlist_service.get_watchlist(session, watchlist_id)
    ticker = await ticker_service.get_or_create_ticker(session, payload.symbol, payload.title)
    await ticker_service.attach_ticker_to_watchlist(session, watchlist, ticker)
    await session.commit()
    return TickerRead.model_validate(ticker)


@router.delete(
    "/{watchlist_id}/tickers/{symbol}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_ticker(
    watchlist_id: Annotated[int, Path(ge=1)],
    symbol: Annotated[str, Path()],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Убирает тикер из списка по символу."""
    watchlist = await watchlist_service.get_watchlist(session, watchlist_id)
    removed = await ticker_service.detach_ticker_from_watchlist(session, watchlist, symbol.upper())
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker {symbol} is not in watchlist {watchlist_id}",
        )
    await session.commit()


@router.post("/{watchlist_id}/refresh", response_model=RefreshResult)
async def refresh_quotes(
    watchlist_id: Annotated[int, Path(ge=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    days: Annotated[int, Query(ge=1, le=1000)] = 90,
) -> RefreshResult:
    """Загружает котировки тикеров списка за последние days дней."""
    watchlist = await watchlist_service.get_watchlist(session, watchlist_id)
    end = date.today()
    start = end - timedelta(days=days)
    saved = await quote_service.refresh_watchlist(session, watchlist, provider, start, end)
    return RefreshResult(tickers=len(watchlist.tickers), rows=saved)


@router.get("/{watchlist_id}/indicators", response_model=IndicatorSeries)
async def get_indicators(
    watchlist_id: Annotated[int, Path(ge=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
    symbol: Annotated[str, Query(min_length=1, max_length=32)],
    period: Annotated[int, Query(ge=2, le=200)] = 20,
) -> IndicatorSeries:
    """SMA считается в Postgres, EMA и RSI — по выбранному ряду закрытий."""
    watchlist = await watchlist_service.get_watchlist(session, watchlist_id)
    ticker = next((item for item in watchlist.tickers if item.symbol == symbol.upper()), None)
    if ticker is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker {symbol} is not in watchlist {watchlist_id}",
        )

    rows = await indicator_service.fetch_closes_with_sma(session, ticker.id, period)
    closes = [close for _, close, _ in rows]
    ema_values = indicator_service.compute_ema(closes, period)
    rsi_values = indicator_service.compute_rsi(closes, period)

    points = [
        IndicatorPoint(trade_date=trade_date, close=close, sma=sma, ema=ema, rsi=rsi)
        for (trade_date, close, sma), ema, rsi in zip(rows, ema_values, rsi_values, strict=True)
    ]
    return IndicatorSeries(symbol=ticker.symbol, period=period, points=points)
