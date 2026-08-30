"""
Deterministic winner selection (guide Stage 18 / Section 50 /
Section 42 "Extraction vs Selection").

This is the guide's single most important architectural decision:
AI only extracts ("what did the dealer say?"); Python selects
("which valid quote is cheapest?") because that is a numeric,
deterministic decision --- faster, cheaper, testable, and not subject to
LLM hallucination. This intentionally differs from the client's original
methodology, which had AI itself pick the winner (guide Section 57) ---
confirm this refinement with the client (guide Section 58, Q10) before
relying on it for a real financial decision.

Tie-breaking (guide Stage 54 / Test Case 13): the safe default is to
raise rather than silently pick one, until the client confirms a rule.
`tie_break_rule="earliest_reply"` is available once the client HAS
confirmed that rule --- see app/utils/config.py.
"""
from __future__ import annotations

from app.schemas.dealer_quote import Dealer, DealerQuote


class TieError(Exception):
    """Raised when two or more valid quotes tie on normalized price and
    the configured tie-break rule did not resolve it."""


class NoValidQuotesError(Exception):
    pass


def filter_valid_quotes(
    quotes: list[DealerQuote],
    *,
    supported_currencies: set[str],
    allowed_dealers: list[Dealer],
) -> list[DealerQuote]:
    from app.business.validation import (
        is_allowed_dealer,
        is_structurally_valid,
        is_supported_currency,
    )

    valid = []
    for quote in quotes:
        if not is_structurally_valid(quote):
            continue
        if not is_supported_currency(quote, supported_currencies):
            continue
        if not is_allowed_dealer(quote, allowed_dealers):
            continue
        valid.append(quote)
    return valid


def select_winner(
    quotes_with_normalized_price: list[tuple[DealerQuote, float]],
    *,
    tie_break_rule: str = "manual_review",
) -> DealerQuote:
    """`quotes_with_normalized_price` pairs each valid quote with its
    price already converted to the comparison currency (Stage 17)."""
    if not quotes_with_normalized_price:
        raise NoValidQuotesError("No valid quotes to select a winner from (guide Test Case 12).")

    lowest_price = min(price for _, price in quotes_with_normalized_price)
    tied = [quote for quote, price in quotes_with_normalized_price if price == lowest_price]

    if len(tied) == 1:
        return tied[0]

    if tie_break_rule == "earliest_reply":
        timestamped = [q for q in tied if q.received_at is not None]
        if len(timestamped) == len(tied):
            return min(timestamped, key=lambda q: q.received_at)
        # Missing timestamps for some tied quotes --- fall through to
        # manual review rather than silently picking among partial data.

    raise TieError(
        f"{len(tied)} dealers tied at the lowest price. tie_break_rule="
        f"'{tie_break_rule}' did not resolve it (guide Stage 54 / "
        "Section 58, Q12 --- confirm a rule with the client, e.g. set "
        "TIE_BREAK_RULE=earliest_reply once agreed)."
    )
