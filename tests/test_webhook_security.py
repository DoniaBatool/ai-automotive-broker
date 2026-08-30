import hashlib
import hmac
import time

from app.utils.webhook_security import ReplayGuard, verify_mailgun_signature


def test_valid_mailgun_signature_accepted():
    signing_key = "test-signing-key"
    timestamp = str(int(time.time()))
    token = "abc123"
    signature = hmac.new(
        key=signing_key.encode(), msg=f"{timestamp}{token}".encode(), digestmod=hashlib.sha256
    ).hexdigest()

    assert verify_mailgun_signature(
        timestamp=timestamp, token=token, signature=signature, signing_key=signing_key
    )


def test_tampered_mailgun_signature_rejected():
    signing_key = "test-signing-key"
    timestamp = str(int(time.time()))
    token = "abc123"

    assert not verify_mailgun_signature(
        timestamp=timestamp, token=token, signature="0" * 64, signing_key=signing_key
    )


def test_stale_timestamp_rejected():
    signing_key = "test-signing-key"
    old_timestamp = str(int(time.time()) - 3600)
    token = "abc123"
    signature = hmac.new(
        key=signing_key.encode(), msg=f"{old_timestamp}{token}".encode(), digestmod=hashlib.sha256
    ).hexdigest()

    assert not verify_mailgun_signature(
        timestamp=old_timestamp, token=token, signature=signature, signing_key=signing_key
    )


def test_replay_guard_rejects_second_use():
    guard = ReplayGuard(ttl_seconds=60)
    assert guard.seen_before("key-1") is False
    assert guard.seen_before("key-1") is True
