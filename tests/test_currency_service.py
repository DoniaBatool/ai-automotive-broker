from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.currency_service import (
    CurrencyConversionError,
    get_exchange_rate,
    normalize_price,
)

# NOTE: these tests mock the HTTP call rather than hitting the real
# Frankfurter API --- the sandbox this project was scaffolded in has no
# outbound access to that host. Smoke-test the real endpoint once this
# runs somewhere with normal internet access (see currency_service.py's
# module docstring).

FRANKFURTER_STYLE_RESPONSE = {
    "amount": 1.0,
    "base": "EUR",
    "date": "2026-08-29",
    "rates": {"USD": 1.08},
}


def _mock_response(json_data, status_code=200):
    response = MagicMock(spec=httpx.Response)
    response.json.return_value = json_data
    response.status_code = status_code
    response.raise_for_status = MagicMock()
    return response


async def test_same_currency_short_circuits_without_a_network_call():
    rate = await get_exchange_rate("USD", "USD")
    assert rate == 1.0


async def test_parses_frankfurter_style_response():
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(
        return_value=_mock_response(FRANKFURTER_STYLE_RESPONSE)
    )
    with patch("httpx.AsyncClient", return_value=mock_client):
        rate = await get_exchange_rate("EUR", "USD")
    assert rate == 1.08


async def test_normalize_price_applies_the_rate():
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(
        return_value=_mock_response(FRANKFURTER_STYLE_RESPONSE)
    )
    with patch("httpx.AsyncClient", return_value=mock_client):
        normalized = await normalize_price(19000, "EUR")
    assert normalized == pytest.approx(20520.0)


async def test_missing_rate_in_response_raises_conversion_error():
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(
        return_value=_mock_response({"amount": 1.0, "base": "EUR", "rates": {}})
    )
    with patch("httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(CurrencyConversionError):
            await get_exchange_rate("EUR", "USD")


async def test_http_error_raises_conversion_error():
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(
        side_effect=httpx.ConnectError("connection refused")
    )
    with patch("httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(CurrencyConversionError):
            await get_exchange_rate("EUR", "USD")
