"""Индикаторы: EMA/RSI в Python и SMA, посчитанная оконной функцией Postgres."""

from __future__ import annotations

from decimal import Decimal

from httpx import AsyncClient

from app.services.indicator_service import compute_ema, compute_rsi


def test_ema_seeds_with_sma_of_first_window() -> None:
    closes = [Decimal(i) for i in range(1, 11)]

    values = compute_ema(closes, period=3)

    assert values[0] is None
    assert values[1] is None
    assert values[2] == Decimal(2)  # (1+2+3)/3
    assert values[3] == Decimal(3)  # (4-2)*0.5+2


def test_rsi_is_100_for_monotonically_rising_series() -> None:
    closes = [Decimal(i) for i in range(1, 31)]

    values = compute_rsi(closes, period=14)

    assert values[13] is None
    assert values[14] == Decimal(100)
    assert values[-1] == Decimal(100)


async def _seed_watchlist(client: AsyncClient, name: str) -> int:
    created = await client.post("/watchlists", json={"name": name})
    watchlist_id: int = created.json()["id"]
    await client.post(f"/watchlists/{watchlist_id}/tickers", json={"symbol": "SBER"})
    return watchlist_id


async def test_sql_sma_matches_mean_of_window(client: AsyncClient) -> None:
    watchlist_id = await _seed_watchlist(client, "Sma")
    await client.post(f"/watchlists/{watchlist_id}/refresh?days=60")

    response = await client.get(
        f"/watchlists/{watchlist_id}/indicators",
        params={"symbol": "SBER", "period": 5},
    )

    assert response.status_code == 200
    points = response.json()["points"]
    assert len(points) > 5

    closes = [Decimal(point["close"]) for point in points]
    expected = sum(closes[-5:], Decimal(0)) / Decimal(5)
    assert abs(Decimal(points[-1]["sma"]) - expected) < Decimal("0.000001")


async def test_sma_is_null_until_window_filled(client: AsyncClient) -> None:
    watchlist_id = await _seed_watchlist(client, "Window")
    await client.post(f"/watchlists/{watchlist_id}/refresh?days=60")

    response = await client.get(
        f"/watchlists/{watchlist_id}/indicators",
        params={"symbol": "SBER", "period": 5},
    )

    points = response.json()["points"]
    assert all(point["sma"] is None for point in points[:4])
    assert points[4]["sma"] is not None


async def test_indicators_empty_without_snapshots(client: AsyncClient) -> None:
    watchlist_id = await _seed_watchlist(client, "Empty")

    response = await client.get(f"/watchlists/{watchlist_id}/indicators", params={"symbol": "SBER"})

    assert response.status_code == 200
    assert response.json()["points"] == []


async def test_indicators_rejects_foreign_symbol(client: AsyncClient) -> None:
    watchlist_id = await _seed_watchlist(client, "Foreign")

    response = await client.get(f"/watchlists/{watchlist_id}/indicators", params={"symbol": "AAPL"})

    assert response.status_code == 404
