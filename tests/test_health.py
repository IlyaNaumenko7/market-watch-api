"""Проверка liveness-пробы, OpenAPI-схемы и редиректа с корня."""

from __future__ import annotations

from httpx import AsyncClient


async def test_health_returns_ok(plain_client: AsyncClient) -> None:
    response = await plain_client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"]
    assert payload["version"]


async def test_openapi_schema_exposes_health(plain_client: AsyncClient) -> None:
    response = await plain_client.get("/openapi.json")

    assert response.status_code == 200
    assert "/health" in response.json()["paths"]


async def test_root_redirects_to_docs(plain_client: AsyncClient) -> None:
    response = await plain_client.get("/", follow_redirects=False)

    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/docs"
