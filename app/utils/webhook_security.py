"""
Webhook signature verification for SendGrid (guide Section
37, Recommended Implementation Decision --- 2026 update).

Verify BEFORE parsing the payload or doing anything with it. Always
verify over the raw request bytes, captured before any JSON
parsing/middleware transforms the body --- re-serializing JSON before
verifying breaks the signature.

SendGrid signs both its Event Webhook and its Inbound Parse webhook
(when signing is enabled in the SendGrid dashboard) the same way: ECDSA
over `timestamp + raw_body`, verified against a public key SendGrid
gives you (NOT a shared HMAC secret like Mailgun used). The signature
and timestamp travel in the `X-Twilio-Email-Event-Webhook-Signature` /
`X-Twilio-Email-Event-Webhook-Timestamp` headers, not in the form body
--- so for the multipart Inbound Parse webhook, read them from headers
and verify against the *raw* body bytes, not the parsed form fields.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from sendgrid.helpers.eventwebhook import EventWebhook


def verify_sendgrid_signature(
    *, payload: bytes, timestamp: str, signature: str, public_key: str, max_age_seconds: int = 300
) -> bool:
    if not signature or not timestamp or not public_key:
        return False

    try:
        if abs(time.time() - int(timestamp)) > max_age_seconds:
            return False
    except (TypeError, ValueError):
        return False

    payload_text = payload.decode("utf-8") if isinstance(payload, (bytes, bytearray)) else payload

    try:
        verifier = EventWebhook()
        ec_public_key = verifier.convert_public_key_to_ecdsa(public_key)
        return bool(verifier.verify_signature(payload_text, signature, timestamp, ec_public_key))
    except Exception:
        # A malformed key/signature is a verification failure, not a
        # crash --- treat it the same as "invalid signature".
        return False


class ReplayGuard:
    """Simple in-memory dedupe with a TTL, to reject replayed (but
    validly-signed) webhook deliveries. Single-process only --- for a
    multi-worker deployment, back this with Redis or the database
    instead."""

    def __init__(self, ttl_seconds: int = 600) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._seen: dict[str, datetime] = {}

    def seen_before(self, key: str) -> bool:
        now = datetime.now(timezone.utc)
        self._prune(now)
        if key in self._seen:
            return True
        self._seen[key] = now
        return False

    def _prune(self, now: datetime) -> None:
        expired = [k for k, seen_at in self._seen.items() if now - seen_at > self._ttl]
        for k in expired:
            del self._seen[k]


webhook_replay_guard = ReplayGuard()
