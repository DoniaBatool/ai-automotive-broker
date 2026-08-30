from app import repository
from app.schemas.dealer_quote import DealerQuote


def _quote():
    return DealerQuote(
        dealer_name="ABC Motors", dealer_email="sales@abc.com",
        vehicle="Toyota Corolla GLI 2023", price=21500, currency="USD",
    )


async def test_duplicate_message_id_is_rejected():
    await repository.create_request(
        request_id="REQ-TEST", customer_name="John Doe", customer_email="john@example.com",
        vehicle="Toyota Corolla GLI 2023", window_hours=24,
    )
    first = await repository.add_quote("REQ-TEST", _quote(), message_id="<msg-1@abc.com>")
    second = await repository.add_quote("REQ-TEST", _quote(), message_id="<msg-1@abc.com>")

    assert first is True
    assert second is False

    record = await repository.get_request("REQ-TEST")
    assert len(record.quotes) == 1


async def test_legitimate_second_message_from_same_dealer_is_kept():
    await repository.create_request(
        request_id="REQ-TEST2", customer_name="John Doe", customer_email="john@example.com",
        vehicle="Toyota Corolla GLI 2023", window_hours=24,
    )
    await repository.add_quote("REQ-TEST2", _quote(), message_id="<msg-1@abc.com>")
    await repository.add_quote("REQ-TEST2", _quote(), message_id="<msg-2@abc.com>")

    record = await repository.get_request("REQ-TEST2")
    assert len(record.quotes) == 2
