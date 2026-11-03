"""API-level fixtures (the per-test database lives in the root conftest.py)."""
from __future__ import annotations

import httpx
import pytest

from app.db import get_session
from app.services.auth_service import create_or_reset_admin
from app.utils.config import get_settings
from tests.helpers import ADMIN_EMAIL, ADMIN_PASSWORD

WEB_ORIGIN = "http://localhost:3000"


@pytest.fixture
def configured_env(monkeypatch):
    """Pretend OpenAI + SendGrid keys exist (the real APIs are always mocked)."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("SENDGRID_API_KEY", "test-key")
    monkeypatch.setenv("SENDGRID_FROM_EMAIL", "broker@example.com")
    monkeypatch.setenv("SENDGRID_INBOUND_DOMAIN", "parse.example.com")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")  # httpx test client talks plain http
    monkeypatch.setenv("WEB_ORIGIN", WEB_ORIGIN)
    monkeypatch.setenv("INTAKE_MIN_FILL_SECONDS", "0")
    get_settings.cache_clear()
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture
async def admin_user():
    async with get_session() as session:
        user, _ = await create_or_reset_admin(session, email=ADMIN_EMAIL, password=ADMIN_PASSWORD)
        await session.commit()
        return user


@pytest.fixture
async def admin_client(client, admin_user):
    response = await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.status_code == 200, response.text
    return client
