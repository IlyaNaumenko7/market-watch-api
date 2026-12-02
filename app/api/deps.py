"""Зависимости уровня HTTP: выбор провайдера котировок."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from app.clients.quotes import FakeQuoteProvider, QuoteProvider, YahooQuoteProvider
from app.core.config import get_settings


async def get_quote_provider() -> AsyncIterator[QuoteProvider]:
    """Провайдер на запрос; для Yahoo клиент закрывается вместе с запросом."""
    settings = get_settings()
    if settings.quote_provider == "fake":
        yield FakeQuoteProvider()
        return

    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        yield YahooQuoteProvider(client)
