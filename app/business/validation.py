"""
Deterministic quote validation (guide Stage 16). Never trust an
AI-extracted value just because the LLM returned it (guide Section 37)
--- always re-check here.
"""
from __future__ import annotations

from app.schemas.dealer_quote import Dealer, DealerQuote


def is_structurally_valid(quote: DealerQuote) -> bool:
    """Stage 16.1 / 16.2: required fields present, price > 0."""
    if quote.needs_review:
        return False
    if quote.price is None or quote.price <= 0:
        return False
    if not quote.currency:
        return False
    if not quote.vehicle:
        return False
    return True


def is_supported_currency(quote: DealerQuote, supported_currencies: set[str]) -> bool:
    """Stage 16.6."""
    return bool(quote.currency) and quote.currency.upper() in supported_currencies


def is_allowed_dealer(quote: DealerQuote, allowed_dealers: list[Dealer]) -> bool:
    """Stage 16.5 / Stage 29: match on email, not name --- more reliable."""
    allowed_emails = {d.email.lower() for d in allowed_dealers}
    return quote.dealer_email.lower() in allowed_emails


# Unambiguous spellings only. "$" and plain "dollar(s)" are read as USD
# because the product serves the UK and US; any other dollar currency
# (CAD, AUD, ...) must be written as its code. Anything not listed here is
# returned upper-cased and, if unsupported, the quote goes to review.
_CURRENCY_ALIASES = {
    "£": "GBP", "POUND": "GBP", "POUNDS": "GBP", "STERLING": "GBP",
    "POUND STERLING": "GBP", "POUNDS STERLING": "GBP", "GB POUNDS": "GBP",
    "$": "USD", "DOLLAR": "USD", "DOLLARS": "USD", "US DOLLAR": "USD", "US DOLLARS": "USD",
    "€": "EUR", "EURO": "EUR", "EUROS": "EUR",
}


def normalize_currency_code(raw: str | None) -> str | None:
    """Turn a currency written as a symbol or word into its ISO code.

    Python (not the AI) owns currency handling. Returns None for empty input.
    """
    if raw is None:
        return None
    cleaned = " ".join(raw.strip().upper().split())
    if not cleaned:
        return None
    return _CURRENCY_ALIASES.get(cleaned, cleaned)
