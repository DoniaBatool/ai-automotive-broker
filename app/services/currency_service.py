"""
Currency normalization (guide Stage 17). Only needed if dealers can
quote in different currencies --- confirm with the client (Section 58,
Q6) before assuming this is in scope.

Do not hard-code exchange rates unless the client explicitly wants fixed
rates (guide Stage 17, "Important"). This stub calls a placeholder
exchange-rate API function --- wire up a real provider before production.
"""
from __future__ import annotations

import httpx

BASE_CURRENCY = "USD"


async def get_exchange_rate(from_currency: str, to_currency: str = BASE_CURRENCY) -> float:
    """TODO: replace with a real exchange-rate API call. Placeholder
    returns 1.0 for same-currency and raises otherwise so callers don't
    silently get a wrong rate."""
    if from_currency.upper() == to_currency.upper():
        return 1.0

    raise NotImplementedError(
        f"No exchange-rate provider configured for {from_currency} -> {to_currency}. "
        "Confirm currency-conversion scope with the client (guide Section 58, Q6) "
        "and wire up a real exchange-rate API here."
    )


async def normalize_price(price: float, currency: str) -> float:
    rate = await get_exchange_rate(currency)
    return round(price * rate, 2)
