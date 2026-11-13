"""EMAIL_PROVIDER=resend: config switch, sending, Svix signature, inbound
webhook and the outreach flow. Resend itself is always mocked; all data is
fake (example.com). SendGrid behaviour is covered by the older tests and
must stay unchanged."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import select

from app.db import get_session
from app.models import OutboundEmail
from app.services.email_provider import get_email_service
from app.services.resend_service import ResendNotConfiguredError, ResendService
from app.services.sendgrid_service import SendGridService
from app.utils.config import get_settings
from app.utils.webhook_security import verify_svix_signature, webhook_replay_guard
from tests.helpers import add_dealer, add_request

SECRET_BYTES = b"super-secret-signing-key-for-tests"
SECRET = "whsec_" + base64.b64encode(SECRET_BYTES).decode()


def sign(body: bytes, *, msg_id="msg_1", ts: int | None = None, key: bytes = SECRET_BYTES) -> dict:
    ts = int(time.time()) if ts is None else ts
    digest = hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()
    return {
        "svix-id": msg_id, "svix-timestamp": str(ts),
        "svix-signature": "v1," + base64.b64encode(digest).decode(),
    }


@pytest.fixture
def resend_env(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "Broker <broker@example.com>")
    monkeypatch.setenv("RESEND_INBOUND_DOMAIN", "parse.example.com")
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", SECRET)
    get_settings.cache_clear()
    webhook_replay_guard._seen.clear()
    yield
    get_settings.cache_clear()


# ---- config / factory -----------------------------------------------------

def test_default_provider_is_sendgrid():
    assert get_settings().email_provider == "sendgrid"
    assert isinstance(get_email_service(), SendGridService)


def test_unknown_provider_falls_back_to_sendgrid(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "mailchimp")
    get_settings.cache_clear()
    assert get_settings().email_provider == "sendgrid"


def test_resend_provider_selected(resend_env):
    settings = get_settings()
    assert settings.email_provider == "resend"
    assert settings.resend_configured and settings.email_configured
    assert isinstance(get_email_service(), ResendService)


def test_email_configured_follows_active_provider(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("SENDGRID_API_KEY", "k")
    monkeypatch.setenv("SENDGRID_FROM_EMAIL", "a@example.com")
    monkeypatch.setenv("SENDGRID_INBOUND_DOMAIN", "parse.example.com")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.sendgrid_configured and not settings.email_configured


def test_outreach_sender_email_defaults_to_active_provider(resend_env):
    assert get_settings().outreach_sender_email == "Broker <broker@example.com>"


# ---- sending ---------------------------------------------------------------

async def test_send_email_posts_expected_payload(resend_env):
    response = httpx.Response(200, json={"id": "re-123"}, request=httpx.Request("POST", "https://x"))
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=response)) as post:
        message_id = await ResendService().send_email(
            to="sales@example.com", subject="Quote", text="Hello",
            request_id="REQ-1", reply_to="reply+REQ-1@parse.example.com",
        )
    assert message_id == "re-123"
    url = post.await_args.args[0]
    kwargs = post.await_args.kwargs
    assert url == "https://api.resend.com/emails"
    assert kwargs["headers"]["Authorization"] == "Bearer re_test"
    assert kwargs["json"] == {
        "from": "Broker <broker@example.com>", "to": ["sales@example.com"],
        "subject": "Quote", "text": "Hello",
        "reply_to": "reply+REQ-1@parse.example.com",
        "headers": {"X-Broker-Request-Id": "REQ-1"},
    }


async def test_send_email_without_key_raises_clear_error():
    with pytest.raises(ResendNotConfiguredError):
        await ResendService().send_email(to="a@example.com", subject="s", text="t")


def test_reply_to_address_uses_resend_inbound_domain(resend_env):
    assert ResendService().reply_to_address("REQ-9") == "reply+REQ-9@parse.example.com"


def test_winner_notification_text_is_identical_for_both_providers():
    args = dict(dealer_name="Example Motors", customer_name="John Doe",
                customer_email="john@example.com", vehicle="Toyota Corolla 2023")
    assert ResendService.winner_notification(**args) == SendGridService.winner_notification(**args)


# ---- Svix signature --------------------------------------------------------

def test_valid_svix_signature_accepted():
    body = b'{"type":"email.received"}'
    h = sign(body)
    assert verify_svix_signature(payload=body, svix_id=h["svix-id"], timestamp=h["svix-timestamp"],
                                 signature_header=h["svix-signature"], secret=SECRET)


def test_svix_tampered_body_rejected():
    h = sign(b'{"a":1}')
    assert not verify_svix_signature(payload=b'{"a":2}', svix_id=h["svix-id"],
                                     timestamp=h["svix-timestamp"],
                                     signature_header=h["svix-signature"], secret=SECRET)


def test_svix_wrong_secret_rejected():
    body = b"{}"
    h = sign(body, key=b"another-key")
    assert not verify_svix_signature(payload=body, svix_id=h["svix-id"], timestamp=h["svix-timestamp"],
                                     signature_header=h["svix-signature"], secret=SECRET)


def test_svix_stale_timestamp_rejected():
    body = b"{}"
    h = sign(body, ts=int(time.time()) - 3600)
    assert not verify_svix_signature(payload=body, svix_id=h["svix-id"], timestamp=h["svix-timestamp"],
                                     signature_header=h["svix-signature"], secret=SECRET)


def test_svix_accepts_one_valid_signature_among_several():
    body = b"{}"
    h = sign(body)
    header = "v1,AAAA " + h["svix-signature"]
    assert verify_svix_signature(payload=body, svix_id=h["svix-id"], timestamp=h["svix-timestamp"],
                                 signature_header=header, secret=SECRET)


@pytest.mark.parametrize("missing", ["svix_id", "timestamp", "signature_header", "secret"])
def test_svix_missing_parts_rejected(missing):
    body = b"{}"
    h = sign(body)
    args = dict(payload=body, svix_id=h["svix-id"], timestamp=h["svix-timestamp"],
                signature_header=h["svix-signature"], secret=SECRET)
    args[missing] = ""
    assert not verify_svix_signature(**args)


# ---- inbound webhook -------------------------------------------------------

def event(email_id="em-1", to=("reply+REQ-ABC@parse.example.com",), type_="email.received") -> bytes:
    return json.dumps({"type": type_, "data": {
        "email_id": email_id, "from": "sales@dealer.example.com", "to": list(to),
        "subject": "Re: quote",
    }}).encode()


async def post_event(client, body: bytes, **sign_kwargs):
    return await client.post("/webhooks/resend/inbound", content=body,
                             headers={**sign(body, **sign_kwargs), "content-type": "application/json"})


async def test_webhook_rejects_bad_signature(client, resend_env):
    body = event()
    response = await client.post("/webhooks/resend/inbound", content=body,
                                 headers={**sign(body, key=b"wrong"), "content-type": "application/json"})
    assert response.status_code == 401


async def test_webhook_rejects_missing_headers(client, resend_env):
    response = await client.post("/webhooks/resend/inbound", content=event())
    assert response.status_code == 401


async def test_webhook_ignores_other_event_types(client, resend_env):
    response = await post_event(client, event(type_="email.delivered"))
    assert response.status_code == 200 and response.json() == {"status": "ignored"}


async def test_webhook_without_correlation_is_acknowledged_not_retried(client, resend_env):
    response = await post_event(client, event(to=("someone@parse.example.com",)))
    assert response.status_code == 200 and response.json() == {"status": "no_correlation"}


async def test_webhook_hands_reply_to_pipeline(client, resend_env):
    meta = {"from": "Sam <sales@dealer.example.com>", "subject": "Re: quote",
            "html": None, "text": "Price is GBP 17,950", "raw": {"download_url": "https://files.example.com/raw/1"}}
    raw = b"From: sales@dealer.example.com\r\nSubject: Re: quote\r\n\r\nPrice is GBP 17,950"
    with patch("app.api.webhooks.ResendService.fetch_received_email", new=AsyncMock(return_value=meta)), \
         patch("app.api.webhooks.ResendService.download_raw_email", new=AsyncMock(return_value=raw)), \
         patch("app.api.webhooks.handle_dealer_reply", new=AsyncMock()) as handle:
        response = await post_event(client, event())
    assert response.status_code == 200 and response.json() == {"status": "received"}
    handle.assert_awaited_once()
    assert handle.await_args.args == (raw, "REQ-ABC")
    assert handle.await_args.kwargs["recipient"] == "reply+REQ-ABC@parse.example.com"


async def test_webhook_duplicate_delivery_processed_once(client, resend_env):
    with patch("app.api.webhooks.ResendService.fetch_received_email",
               new=AsyncMock(return_value={"from": "a@example.com", "subject": "s", "text": "t"})), \
         patch("app.api.webhooks.handle_dealer_reply", new=AsyncMock()) as handle:
        first = await post_event(client, event(), msg_id="msg_a")
        second = await post_event(client, event(), msg_id="msg_b")  # Resend retry, same email id
    assert first.json() == {"status": "received"}
    assert second.status_code == 200 and second.json() == {"status": "duplicate"}
    handle.assert_awaited_once()


async def test_webhook_finds_request_id_in_received_for(client, resend_env):
    body = json.dumps({"type": "email.received", "data": {
        "email_id": "em-9", "to": ["forwarded@example.com"],
        "received_for": ["reply+REQ-XYZ@parse.example.com"]}}).encode()
    with patch("app.api.webhooks.ResendService.fetch_received_email",
               new=AsyncMock(return_value={"from": "a@example.com", "subject": "s", "text": "t"})), \
         patch("app.api.webhooks.handle_dealer_reply", new=AsyncMock()) as handle:
        response = await post_event(client, body)
    assert response.json() == {"status": "received"}
    assert handle.await_args.args[1] == "REQ-XYZ"


# ---- background processing fallbacks (a reply is never dropped) ------------

async def test_raw_download_failure_falls_back_to_parsed_fields(resend_env):
    from app.api.webhooks import process_resend_email

    meta = {"from": "sales@dealer.example.com", "subject": "Re: quote", "html": "<p>GBP 17,950</p>",
            "text": None, "raw": {"download_url": "https://files.example.com/raw/1"}}
    with patch("app.api.webhooks.ResendService.fetch_received_email", new=AsyncMock(return_value=meta)), \
         patch("app.api.webhooks.ResendService.download_raw_email", new=AsyncMock(side_effect=RuntimeError("expired"))), \
         patch("app.api.webhooks.handle_dealer_reply", new=AsyncMock()) as handle:
        await process_resend_email("em-1", "REQ-1", "reply+REQ-1@parse.example.com")
    raw = handle.await_args.args[0]
    assert b"From: sales@dealer.example.com" in raw and b"GBP 17,950" in raw


async def test_fetch_failure_still_reaches_pipeline_as_placeholder(resend_env):
    from app.api.webhooks import process_resend_email

    with patch("app.api.webhooks.ResendService.fetch_received_email", new=AsyncMock(side_effect=RuntimeError("boom"))), \
         patch("app.api.webhooks.handle_dealer_reply", new=AsyncMock()) as handle:
        await process_resend_email("em-77", "REQ-1", "reply+REQ-1@parse.example.com")
    handle.assert_awaited_once()
    assert b"em-77" in handle.await_args.args[0]


# ---- outreach uses the active provider ------------------------------------

async def test_outreach_sends_through_resend_not_sendgrid(resend_env):
    from app.services.outreach_service import run_outreach

    await add_dealer("Example Motors", "sales@example.com")
    request_id = await add_request()
    with patch("app.services.outreach_service.OpenAIService.generate_dealer_email",
               new=AsyncMock(return_value="Hello {{dealer_name}}")), \
         patch("app.services.resend_service.ResendService.send_email",
               new=AsyncMock(return_value="re-1")) as resend_send, \
         patch("app.services.sendgrid_service.SendGridService.send_email",
               new=AsyncMock(return_value="sg-1")) as sendgrid_send:
        await run_outreach(request_id)
    resend_send.assert_awaited_once()
    sendgrid_send.assert_not_awaited()
    assert resend_send.await_args.kwargs["reply_to"].endswith(f"{request_id}@parse.example.com") or \
        resend_send.await_args.kwargs["reply_to"] == f"reply+{request_id}@parse.example.com"
    async with get_session() as session:
        rows = (await session.execute(select(OutboundEmail))).scalars().all()
    assert [(r.status, r.provider_message_id) for r in rows] == [("SENT", "re-1")]


async def test_health_reports_active_provider(client, resend_env):
    body = (await client.get("/health")).json()
    assert body["email_provider"] == "resend" and body["email_configured"] is True
