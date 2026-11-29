"""Readiness-проба: изолируем БД через подмену зависимости FastAPI."""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import cast
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.main import create_app


def _client_with_session(session: AsyncSession) -> AsyncClient:
    application = create_app()

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    application.dependency_overrides[get_session] = override_session
    return AsyncClient(
        transport=ASGITransport(app=application), base_url="http://test"
    )


@pytest.fixture
def db_session() -> AsyncSession:
    return cast(AsyncSession, AsyncMock(spec=AsyncSession))


async def test_ready_returns_ok_when_db_responds(db_session: AsyncSession) -> None:
    async with _client_with_session(db_session) as client:
        response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


async def test_ready_returns_503_when_db_fails(db_session: AsyncSession) -> None:
    cast(AsyncMock, db_session).execute.side_effect = SQLAlchemyError("down")

    async with _client_with_session(db_session) as client:
        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "database unavailable"


async def test_liveness_does_not_touch_database(db_session: AsyncSession) -> None:
    async with _client_with_session(db_session) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    cast(AsyncMock, db_session).execute.assert_not_called()