from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.business.winner import (
    NoValidQuotesError,
    TieError,
    filter_valid_quotes,
    select_winner,
)
from app.schemas.dealer_quote import Dealer, DealerQuote

DEALERS = [
    Dealer(id="1", hubspot_id="1", name="ABC Motors", email="sales@abc.com", status="active"),
    Dealer(id="2", hubspot_id="2", name="XYZ Cars", email="quotes@xyz.com", status="active"),
    Dealer(id="3", hubspot_id="3", name="Car World", email="info@carworld.com", status="active"),
]


def _quote(**overrides):
    base = dict(
        dealer_name="ABC Motors", dealer_email="sales@abc.com",
        vehicle="Toyota Corolla GLI 2023", price=21500, currency="USD",
    )
    base.update(overrides)
    return DealerQuote(**base)


def test_lowest_valid_quote_wins():
    quotes = [
        _quote(price=21500, dealer_email="sales@abc.com"),
        _quote(price=21200, dealer_email="quotes@xyz.com", dealer_name="XYZ Cars"),
        _quote(price=22000, dealer_email="info@carworld.com", dealer_name="Car World"),
    ]
    valid = filter_valid_quotes(quotes, supported_currencies={"USD"}, allowed_dealers=DEALERS)
    winner = select_winner([(q, q.price) for q in valid])
    assert winner.dealer_name == "XYZ Cars"


def test_tie_raises_by_default_instead_of_guessing():
    """Default tie_break_rule is 'manual_review' --- the guide is explicit
    that this rule must not be invented without the client's sign-off."""
    quotes_with_price = [
        (_quote(price=21500, dealer_email="sales@abc.com"), 21500.0),
        (_quote(price=21500, dealer_email="quotes@xyz.com", dealer_name="XYZ Cars"), 21500.0),
    ]
    with pytest.raises(TieError):
        select_winner(quotes_with_price)


def test_earliest_reply_tie_break_resolves_when_enabled():
    now = datetime.now(timezone.utc)
    earlier = _quote(
        price=21500, dealer_email="sales@abc.com", received_at=now - timedelta(minutes=30)
    )
    later = _quote(
        price=21500, dealer_email="quotes@xyz.com", dealer_name="XYZ Cars", received_at=now,
    )
    winner = select_winner(
        [(earlier, 21500.0), (later, 21500.0)], tie_break_rule="earliest_reply"
    )
    assert winner.dealer_email == "sales@abc.com"


def test_earliest_reply_falls_back_to_manual_review_if_timestamp_missing():
    quotes_with_price = [
        (_quote(price=21500, dealer_email="sales@abc.com", received_at=None), 21500.0),
        (_quote(price=21500, dealer_email="quotes@xyz.com", dealer_name="XYZ Cars"), 21500.0),
    ]
    with pytest.raises(TieError):
        select_winner(quotes_with_price, tie_break_rule="earliest_reply")


def test_no_valid_quotes_raises():
    with pytest.raises(NoValidQuotesError):
        select_winner([])


def test_needs_review_quote_excluded_from_comparison():
    quotes = [
        _quote(price=None, currency=None, needs_review=True, review_reason="no price found"),
        _quote(price=21200, dealer_email="quotes@xyz.com", dealer_name="XYZ Cars"),
    ]
    valid = filter_valid_quotes(quotes, supported_currencies={"USD"}, allowed_dealers=DEALERS)
    assert len(valid) == 1
    assert valid[0].dealer_name == "XYZ Cars"


def test_missing_price_excluded_from_comparison():
    """Stage 16.1/16.2: a quote with no price at all (e.g. the model left
    it null without setting needs_review) must never win by default."""
    quotes = [
        _quote(price=None, currency="USD"),
        _quote(price=21200, dealer_email="quotes@xyz.com", dealer_name="XYZ Cars"),
    ]
    valid = filter_valid_quotes(quotes, supported_currencies={"USD"}, allowed_dealers=DEALERS)
    assert len(valid) == 1
    assert valid[0].dealer_name == "XYZ Cars"


def test_pydantic_itself_rejects_non_positive_price():
    """Stage 16.2: `price: float = Field(gt=0)` must reject 0/negative at
    construction time --- this is enforced before business rules even
    run, so a quote with an invalid price can never exist in memory."""
    with pytest.raises(ValidationError):
        _quote(price=0, currency="USD")

    with pytest.raises(ValidationError):
        _quote(price=-100, currency="USD")


def test_unsupported_currency_excluded():
    quotes = [_quote(price=19000, currency="JPY")]
    valid = filter_valid_quotes(quotes, supported_currencies={"USD", "EUR", "GBP"}, allowed_dealers=DEALERS)
    assert valid == []


def test_unknown_dealer_excluded():
    quotes = [_quote(price=19000, currency="USD", dealer_email="unknown@notadealer.com")]
    valid = filter_valid_quotes(quotes, supported_currencies={"USD"}, allowed_dealers=DEALERS)
    assert valid == []
