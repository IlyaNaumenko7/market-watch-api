"""Провайдеры котировок и конкуррентная загрузка в БД."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
from httpx import AsyncClient

from app.clients.quotes import FakeQuoteProvider, YahooQuoteProvider

START = date(2024, 1, 1)
END = date(2024, 1, 31)


async def test_fake_provider_is_deterministic() -> None:
    provider = FakeQuoteProvider()

    first = await provider.fetch("SBER", START, END)
    second = await provider.fetch("SBER", START, END)

    assert first == second
    assert first


async def test_fake_provider_respects_ohlc_invariants() -> None:
    quotes = await FakeQuoteProvider().fetch("SBER", START, END)

    for quote in quotes:
        assert quote.high >= max(quote.open, quote.close)
        assert quote.low <= min(quote.open, quote.close)
        assert quote.volume > 0


async def test_fake_provider_skips_weekends() -> None:
    quotes = await FakeQuoteProvider().fetch("SBER", START, END)

    assert all(quote.trade_date.weekday() < 5 for quote in quotes)


async def test_yahoo_provider_parses_payload_and_skips_gaps() -> None:
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [1704067200, 1704153600, 1704240000],
                    "indicators": {
                        "quote": [
                            {
                                "open": [1.0, None, 3.0],
                                "high": [2.0, None, 4.0],
                                "low": [0.5, None, 2.5],
                                "close": [1.5, None, 3.5],
                                "volume": [10, None, 30],
                            }
                        ]
                    },
                }
            ]
        }
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        quotes = await YahooQuoteProvider(client).fetch("SBER", START, END)

    assert len(quotes) == 2
    assert quotes[0].close == pytest.approx(1.5)


async def test_yahoo_provider_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await YahooQuoteProvider(client).fetch("SBER", START, END)


async def test_refresh_stores_quotes_and_is_idempotent(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Tech"})
    watchlist_id = created.json()["id"]
    for symbol in ("SBER", "GAZP"):
        await client.post(f"/watchlists/{watchlist_id}/tickers", json={"symbol": symbol})

    first = await client.post(f"/watchlists/{watchlist_id}/refresh?days=30")
    second = await client.post(f"/watchlists/{watchlist_id}/refresh?days=30")

    assert first.status_code == 200
    assert first.json()["tickers"] == 2
    assert first.json()["rows"] > 0
    assert second.json()["rows"] == first.json()["rows"]


async def test_refresh_empty_watchlist_returns_zero(client: AsyncClient) -> None:
    created = await client.post("/watchlists", json={"name": "Empty"})

    response = await client.post(f"/watchlists/{created.json()['id']}/refresh")

    assert response.status_code == 200
    assert response.json() == {"tickers": 0, "rows": 0}
