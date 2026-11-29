"""Интеграционные тесты CRUD для списков наблюдения."""

from __future__ import annotations

from httpx import AsyncClient


async def test_create_watchlist(client: AsyncClient) -> None:
    response = await client.post("/watchlists", json={"name": "Tech", "description": "Big tech"})

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Tech"
    assert body["description"] == "Big tech"
    assert body["tickers"] == []
    assert "id" in body


async def test_create_watchlist_rejects_duplicate_name(client: AsyncClient) -> None:
    await client.post("/watchlists", json={"name": "Tech"})

    response = await client.post("/watchlists", json={"name": "Tech"})

    assert response.status_code == 409


async def test_list_watchlists_paginates(client: AsyncClient) -> None:
    for i in range(5):
        await client.post("/watchlists", json={"name": f"List {i}"})

    page = await client.get("/watchlists", params={"offset": 0, "limit": 2})
    assert page.status_code == 200
    body = page.json()

    assert body["total"] == 5
    assert len(body["items"]) == 2
    assert body["offset"] == 0
    assert body["limit"] == 2


async def test_get_watchlist_returns_404(client: AsyncClient) -> None:
    response = await client.get("/watchlists/99999")

    assert response.status_code == 404


async def test_update_watchlist_partial(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Old", "description": "D"})
    watchlist_id = created.json()["id"]

    response = await client.patch(f"/watchlists/{watchlist_id}", json={"description": "New D"})

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Old"
    assert body["description"] == "New D"


async def test_delete_watchlist(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "ToDelete"})
    watchlist_id = created.json()["id"]

    delete_response = await client.delete(f"/watchlists/{watchlist_id}")
    assert delete_response.status_code == 204

    get_response = await client.get(f"/watchlists/{watchlist_id}")
    assert get_response.status_code == 404


async def test_add_ticker_creates_and_attaches(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Tech"})
    watchlist_id = created.json()["id"]

    response = await client.post(
        f"/watchlists/{watchlist_id}/tickers",
        json={"symbol": "sber", "title": "Сбербанк"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["symbol"] == "SBER"

    watchlist_response = await client.get(f"/watchlists/{watchlist_id}")
    tickers = watchlist_response.json()["tickers"]
    assert len(tickers) == 1
    assert tickers[0]["symbol"] == "SBER"


async def test_add_same_ticker_twice_is_idempotent(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Tech"})
    watchlist_id = created.json()["id"]

    await client.post(f"/watchlists/{watchlist_id}/tickers", json={"symbol": "SBER"})
    await client.post(f"/watchlists/{watchlist_id}/tickers", json={"symbol": "SBER"})

    watchlist_response = await client.get(f"/watchlists/{watchlist_id}")
    assert len(watchlist_response.json()["tickers"]) == 1


async def test_remove_ticker_from_watchlist(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Tech"})
    watchlist_id = created.json()["id"]
    await client.post(f"/watchlists/{watchlist_id}/tickers", json={"symbol": "SBER"})

    response = await client.delete(f"/watchlists/{watchlist_id}/tickers/SBER")
    assert response.status_code == 204

    watchlist_response = await client.get(f"/watchlists/{watchlist_id}")
    assert watchlist_response.json()["tickers"] == []


async def test_remove_missing_ticker_returns_404(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Tech"})
    watchlist_id = created.json()["id"]

    response = await client.delete(f"/watchlists/{watchlist_id}/tickers/AAPL")
    assert response.status_code == 404


async def test_ticker_symbol_is_stripped_and_uppercased(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Tech"})
    watchlist_id = created.json()["id"]

    response = await client.post(f"/watchlists/{watchlist_id}/tickers", json={"symbol": "  gazp  "})

    assert response.status_code == 201
    assert response.json()["symbol"] == "GAZP"
