import base64
import time

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.utils.webhook_security import ReplayGuard, verify_sendgrid_signature


@pytest.fixture(scope="module")
def keypair():
    """A throwaway EC (P-256) keypair, standing in for the real
    public/private key SendGrid generates for signed webhooks --- we
    hold the private half here just to produce valid test signatures."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    # SendGrid gives you just the base64 body (no PEM header/footer) in
    # the dashboard --- that's the format verify_sendgrid_signature
    # expects too.
    public_key_b64 = "".join(
        line for line in public_pem.splitlines() if "BEGIN" not in line and "END" not in line
    )
    return private_key, public_key_b64


def _sign(private_key, timestamp: str, payload: bytes) -> str:
    message = timestamp.encode("utf-8") + payload
    der_signature = private_key.sign(message, ec.ECDSA(hashes.SHA256()))
    return base64.b64encode(der_signature).decode()


def test_valid_sendgrid_signature_accepted(keypair):
    private_key, public_key_b64 = keypair
    timestamp = str(int(time.time()))
    payload = b'{"to":"reply+REQ-abc123@parse.example.com"}'
    signature = _sign(private_key, timestamp, payload)

    assert verify_sendgrid_signature(
        payload=payload, timestamp=timestamp, signature=signature, public_key=public_key_b64
    )


def test_tampered_sendgrid_payload_rejected(keypair):
    private_key, public_key_b64 = keypair
    timestamp = str(int(time.time()))
    signature = _sign(private_key, timestamp, b"original body")

    assert not verify_sendgrid_signature(
        payload=b"tampered body", timestamp=timestamp, signature=signature, public_key=public_key_b64
    )


def test_wrong_key_rejected(keypair):
    _, public_key_b64 = keypair
    other_private_key = ec.generate_private_key(ec.SECP256R1())
    timestamp = str(int(time.time()))
    payload = b"some payload"
    # Signed by a DIFFERENT private key than the one behind public_key_b64.
    signature = _sign(other_private_key, timestamp, payload)

    assert not verify_sendgrid_signature(
        payload=payload, timestamp=timestamp, signature=signature, public_key=public_key_b64
    )


def test_stale_timestamp_rejected(keypair):
    private_key, public_key_b64 = keypair
    old_timestamp = str(int(time.time()) - 3600)
    payload = b"some payload"
    signature = _sign(private_key, old_timestamp, payload)

    assert not verify_sendgrid_signature(
        payload=payload, timestamp=old_timestamp, signature=signature, public_key=public_key_b64
    )


def test_missing_signature_rejected(keypair):
    _, public_key_b64 = keypair
    assert not verify_sendgrid_signature(
        payload=b"x", timestamp=str(int(time.time())), signature="", public_key=public_key_b64
    )


def test_replay_guard_rejects_second_use():
    guard = ReplayGuard(ttl_seconds=60)
    assert guard.seen_before("key-1") is False
    assert guard.seen_before("key-1") is True
