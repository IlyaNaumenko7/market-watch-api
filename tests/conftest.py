"""Фикстуры: ASGI-клиент без БД и клиент с Postgres в откатываемой транзакции."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.session import get_session
from app.main import create_app

# psycopg async требует loop с add_reader/add_writer, а на Windows pytest-asyncio
# создаёт ProactorEventLoop. Loop создаёт сам плагин, поэтому подменяем политику
# здесь — в отличие от alembic и uvicorn, где мы задавали loop_factory напрямую.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture
async def plain_client() -> AsyncIterator[AsyncClient]:
    """Клиент без обращения к БД: для unit-тестов liveness и OpenAPI."""
    application = create_app()
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Клиент с реальной Postgres: тест в транзакции, откатываемой в конце."""
    application = create_app()

    # Свой движок на тест с NullPool: pytest-asyncio даёт новый event loop каждому
    # тесту, а переиспользование пула соединений между loop'ами ломается.
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)

    async with engine.connect() as connection:
        transaction = await connection.begin()

        async def override_session() -> AsyncIterator[AsyncSession]:
            session = AsyncSession(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield session
            finally:
                await session.close()

        application.dependency_overrides[get_session] = override_session
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac

        application.dependency_overrides.clear()
        await transaction.rollback()

    await engine.dispose()
