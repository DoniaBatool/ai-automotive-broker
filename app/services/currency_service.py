"""
Currency normalization (guide Stage 17). Only needed if dealers can
quote in different currencies --- confirm with the client (Section 58,
Q6) before assuming this is in scope.

Recommended Implementation Decision (this update): wired to Frankfurter
(frankfurter.dev), a free, no-API-key exchange-rate API backed by the
European Central Bank's daily reference rates --- confirmed active as
of August 2026. Rates update once per weekday (ECB publishes around
16:00 CET) --- fine for this use case since quotes are compared once
after a 24-hour window, not for real-time trading.

IMPORTANT --- disclose this to whoever deploys the project: the actual
live HTTP call to Frankfurter could NOT be verified from the sandboxed
environment this scaffold was built in (outbound network there is
allowlisted and blocked this specific host). The parsing/error-handling
logic below is unit-tested against Frankfurter's documented response
shape (tests/test_currency_service.py), but smoke-test one real call
once this runs somewhere with normal internet access, e.g.:
    curl "https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD"
Do not hard-code exchange rates unless the client explicitly wants
fixed rates (guide Stage 17, "Important").
"""
from __future__ import annotations

import httpx

from app.utils.config import get_settings

BASE_CURRENCY = "USD"
FRANKFURTER_BASE_URL = "https://api.frankfurter.dev/v1"


class CurrencyConversionError(Exception):
    pass


async def get_exchange_rate(from_currency: str, to_currency: str = BASE_CURRENCY) -> float:
    from_currency = from_currency.upper()
    to_currency = to_currency.upper()

    if from_currency == to_currency:
        return 1.0

    settings = get_settings()
    base_url = settings.exchange_rate_api_base_url or FRANKFURTER_BASE_URL

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{base_url}/latest",
                params={"base": from_currency, "symbols": to_currency},
            )
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        raise CurrencyConversionError(
            f"Exchange-rate API request failed for {from_currency} -> {to_currency}: {exc}"
        ) from exc

    try:
        return float(data["rates"][to_currency])
    except (KeyError, TypeError, ValueError) as exc:
        raise CurrencyConversionError(
            f"Exchange-rate API did not return a usable rate for "
            f"{from_currency} -> {to_currency}: {data}"
        ) from exc


async def normalize_price(price: float, currency: str) -> float:
    rate = await get_exchange_rate(currency)
    return round(price * rate, 2)
