"""Бизнес-логика списков наблюдения."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Watchlist
from app.schemas.pagination import Page, PaginationParams
from app.schemas.watchlist import WatchlistCreate, WatchlistUpdate


async def _get_or_404(session: AsyncSession, watchlist_id: int) -> Watchlist:
    """Возвращает список по id или бросает 404."""
    result = await session.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    watchlist = result.scalars().first()
    if watchlist is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Watchlist {watchlist_id} not found",
        )
    return watchlist


async def create_watchlist(session: AsyncSession, payload: WatchlistCreate) -> Watchlist:
    """Создаёт список. Дубликат имени превращается в 409 Conflict.

    Коллекция tickers инициализируется явно: у нового ORM-объекта она не загружена,
    а синхронное чтение атрибута при сериализации вызвало бы lazy load вне greenlet.
    """
    watchlist = Watchlist(
        name=payload.name,
        description=payload.description,
        tickers=[],
    )
    session.add(watchlist)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Watchlist with name '{payload.name}' already exists",
        ) from exc
    return watchlist


async def list_watchlists(session: AsyncSession, params: PaginationParams) -> Page[Watchlist]:
    """Возвращает страницу списков и общее количество."""
    total_result = await session.execute(select(func.count(Watchlist.id)))
    total = total_result.scalar_one()

    items_result = await session.execute(
        select(Watchlist).order_by(Watchlist.id).offset(params.offset).limit(params.limit)
    )
    items = list(items_result.scalars().all())

    return Page(items=items, total=total, offset=params.offset, limit=params.limit)


async def get_watchlist(session: AsyncSession, watchlist_id: int) -> Watchlist:
    return await _get_or_404(session, watchlist_id)


async def update_watchlist(
    session: AsyncSession,
    watchlist_id: int,
    payload: WatchlistUpdate,
) -> Watchlist:
    """Частичное обновление: меняются только переданные поля."""
    watchlist = await _get_or_404(session, watchlist_id)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(watchlist, field, value)
    await session.commit()
    return watchlist


async def delete_watchlist(session: AsyncSession, watchlist_id: int) -> None:
    watchlist = await _get_or_404(session, watchlist_id)
    await session.delete(watchlist)
    await session.commit()
