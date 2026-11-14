"""Outreach signature (Python, not AI) and currency normalisation (Python owns currency)."""
from types import SimpleNamespace

import pytest

from app.business.validation import normalize_currency_code
from app.services import openai_service as openai_module
from app.services.openai_service import OpenAIService, personalise_outreach
from app.services.outreach_service import add_signature, strip_trailing_signoff
from app.utils.config import get_settings


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("pounds", "GBP"), ("Pounds", "GBP"), ("£", "GBP"), ("pound sterling", "GBP"),
        ("GBP", "GBP"), ("gbp", "GBP"), ("  pounds  sterling ", "GBP"),
        ("$", "USD"), ("dollars", "USD"), ("US dollars", "USD"), ("USD", "USD"),
        ("€", "EUR"), ("euros", "EUR"), ("EUR", "EUR"),
        ("rupees", "RUPEES"),  # unknown stays unknown -> unsupported -> review
        ("CAD", "CAD"),
        ("", None), ("   ", None), (None, None),
    ],
)
def test_normalize_currency_code(raw, expected):
    assert normalize_currency_code(raw) == expected


def test_unknown_currency_is_still_unsupported():
    assert normalize_currency_code("rupees") not in get_settings().supported_currencies


@pytest.fixture
def sender(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "outreach_sender_name", "Example Sender")
    monkeypatch.setattr(settings, "outreach_sender_business", "Example Brand")
    monkeypatch.setattr(settings, "outreach_sender_email", "quotes@example.com")


def test_strip_trailing_signoff_only_removes_closing_line():
    body = "Dear X,\n\nPlease quote.\n\nBest regards."
    assert strip_trailing_signoff(body) == "Dear X,\n\nPlease quote."
    assert strip_trailing_signoff("Hello,\n\nThank you for the quote you sent.") == (
        "Hello,\n\nThank you for the quote you sent."
    )


def test_signature_added_once_after_personalisation(sender):
    template = "Dear {{dealer_name}},\n\nPlease quote a car.\n\nBest regards."
    body = add_signature(personalise_outreach(template, "Example Motors"))
    assert body.startswith("Dear Example Motors,")
    assert "{{dealer_name}}" not in body
    assert body.count("Regards,") == 1
    assert "Best regards" not in body
    assert body.endswith("Regards,\nExample Sender\nExample Brand\nquotes@example.com")
    assert "Please reply to this email with your quote." in body


def test_signature_skips_empty_parts(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "outreach_sender_name", "")
    monkeypatch.setattr(settings, "outreach_sender_business", "Example Brand")
    monkeypatch.setattr(settings, "outreach_sender_email", "")
    assert add_signature("Hi").endswith("Regards,\nExample Brand")


class _FakeResponses:
    def __init__(self, output_text):
        self._text = output_text

    async def create(self, **kwargs):
        return SimpleNamespace(output_text=self._text)


async def test_extract_quote_maps_pounds_to_gbp(monkeypatch):
    payload = (
        '{"dealer_name":"Sample Autos","dealer_email":"priya@sampleautos.example.com",'
        '"vehicle":"Corolla","price":18200,"currency":"pounds","delivery_time":null,'
        '"availability":null,"additional_fees":250,"needs_review":false,"review_reason":null,'
        '"received_at":null}'
    )
    monkeypatch.setattr(get_settings(), "openai_api_key", "test-key")
    service = OpenAIService()
    service._client = SimpleNamespace(responses=_FakeResponses(payload))
    quote = await service.extract_quote("any text")
    assert quote.currency == "GBP"
    assert quote.price == 18200


def test_prompts_ask_for_iso_currency_and_no_signature():
    assert "ISO 4217" in openai_module.EXTRACTION_SYSTEM_PROMPT
    assert "signature" in openai_module.OUTREACH_SYSTEM_PROMPT


class _SeqResponses:
    def __init__(self, texts):
        self._texts = list(texts)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(output_text=self._texts.pop(0))


_GOOD = (
    '{"dealer_name":"Sample Autos","dealer_email":"a@sampleautos.example.com",'
    '"vehicle":"Corolla","price":17400,"currency":"GBP","delivery_time":null,'
    '"availability":null,"additional_fees":null,"needs_review":false,'
    '"review_reason":null,"received_at":null}'
)


async def test_extract_quote_retries_after_broken_json(monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "test-key")
    service = OpenAIService()
    fake = _SeqResponses(['{"dealer_name":"Sam', _GOOD])
    service._client = SimpleNamespace(responses=fake)
    quote = await service.extract_quote("x" * 50000)
    assert quote.price == 17400
    assert len(fake.calls) == 2
    assert fake.calls[0]["max_output_tokens"] == openai_module.EXTRACTION_MAX_OUTPUT_TOKENS
    assert len(fake.calls[0]["input"][1]["content"]) == openai_module.EXTRACTION_MAX_INPUT_CHARS


async def test_extract_quote_raises_after_all_attempts_fail(monkeypatch):
    import pytest
    monkeypatch.setattr(get_settings(), "openai_api_key", "test-key")
    service = OpenAIService()
    fake = _SeqResponses(["{broken"] * openai_module.EXTRACTION_MAX_ATTEMPTS)
    service._client = SimpleNamespace(responses=fake)
    with pytest.raises(openai_module.QuoteExtractionError):
        await service.extract_quote("hello")
    assert len(fake.calls) == openai_module.EXTRACTION_MAX_ATTEMPTS


def test_winner_notification_uses_sender_signature(monkeypatch):
    from app.services.sendgrid_service import SendGridService
    settings = get_settings()
    monkeypatch.setattr(settings, "outreach_sender_name", "Example Sender")
    monkeypatch.setattr(settings, "outreach_sender_business", "Example Brand")
    monkeypatch.setattr(settings, "outreach_sender_email", "quotes@example.com")
    _, body = SendGridService.winner_notification(
        dealer_name="Example Motors", customer_name="Jane Example",
        customer_email="jane@example.com", vehicle="Corolla")
    assert body.endswith("Regards,\nExample Sender\nExample Brand\nquotes@example.com")
    assert "Automotive Broker" not in body


def test_winner_notification_falls_back_when_no_sender_set(monkeypatch):
    from app.services.sendgrid_service import SendGridService
    settings = get_settings()
    for key in ("outreach_sender_name", "outreach_sender_business", "outreach_sender_email"):
        monkeypatch.setattr(settings, key, "")
    _, body = SendGridService.winner_notification(
        dealer_name="Example Motors", customer_name="Jane Example",
        customer_email="jane@example.com", vehicle="Corolla")
    assert body.endswith("Regards,\nAutomotive Broker")
