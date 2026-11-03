"""P2: admin auth owned by FastAPI (CRM_SPEC §7)."""
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.cli import main as cli_main
from app.db import get_session, utcnow
from app.models import AdminSession, AdminUser
from app.services import rate_limit
from app.services.auth_service import create_or_reset_admin, hash_password, verify_password
from app.utils.config import get_settings
from tests.helpers import ADMIN_EMAIL, ADMIN_PASSWORD


def test_password_hash_is_argon2_and_verifies():
    hashed = hash_password("a-long-enough-password")
    assert hashed.startswith("$argon2id$")
    assert verify_password("a-long-enough-password", hashed)
    assert not verify_password("wrong", hashed)


async def test_login_sets_secure_httponly_cookie(client, admin_user, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    get_settings.cache_clear()
    response = await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.status_code == 200
    assert response.json()["email"] == ADMIN_EMAIL
    cookie = response.headers["set-cookie"].lower()
    assert "ab_admin_session=" in cookie
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    async with get_session() as s:
        stored = (await s.execute(select(AdminSession))).scalars().one()
    raw = response.cookies.get("ab_admin_session") or cookie.split("ab_admin_session=")[1].split(";")[0]
    assert stored.token_hash != raw  # only the hash is stored


async def test_login_wrong_password_and_unknown_email_get_same_error(client, admin_user):
    a = await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "nope"})
    b = await client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "nope"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


async def test_inactive_admin_cannot_log_in(client, admin_user):
    async with get_session() as s:
        await s.execute(update(AdminUser).values(is_active=False))
        await s.commit()
    r = await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 401


async def test_admin_routes_require_login(client):
    for path in ("/api/auth/me", "/api/admin/dealers", "/api/admin/pipeline", "/api/admin/stats"):
        assert (await client.get(path)).status_code == 401, path


async def test_me_and_logout_revokes_session(admin_client):
    assert (await admin_client.get("/api/auth/me")).status_code == 200
    token = admin_client.cookies.get("ab_admin_session")
    r = await admin_client.post("/api/auth/logout")
    assert r.status_code == 204
    admin_client.cookies.set("ab_admin_session", token)  # replay the old cookie
    assert (await admin_client.get("/api/auth/me")).status_code == 401


async def test_expired_session_is_rejected(admin_client):
    async with get_session() as s:
        await s.execute(update(AdminSession).values(expires_at=utcnow() - timedelta(seconds=1)))
        await s.commit()
    assert (await admin_client.get("/api/auth/me")).status_code == 401


async def test_admin_write_from_foreign_origin_is_blocked(admin_client):
    r = await admin_client.post("/api/admin/dealers", json={"name": "X", "sales_email": "x@example.com"},
                                headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403
    ok = await admin_client.post("/api/admin/dealers", json={"name": "X", "sales_email": "x@example.com"},
                                 headers={"Origin": "http://localhost:3000"})
    assert ok.status_code == 201


async def test_login_is_rate_limited(client, admin_user, monkeypatch):
    monkeypatch.setenv("LOGIN_RATE_LIMIT", "3/minute")
    get_settings.cache_clear()
    codes = [(await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "bad"})).status_code
             for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_rate_limit_rule_parsing():
    assert rate_limit.parse_rules("5/minute;30/day") == [(5, 60), (30, 86400)]
    assert rate_limit.parse_rules("10/hours") == [(10, 3600)]
    assert rate_limit.parse_rules("") == []
    with pytest.raises(ValueError):
        rate_limit.parse_rules("5/fortnight")


async def test_rate_limiter_counts_per_key():
    async with get_session() as s:
        assert await rate_limit.hit(s, "k1", "2/minute")
        assert await rate_limit.hit(s, "k1", "2/minute")
        assert not await rate_limit.hit(s, "k1", "2/minute")
        assert await rate_limit.hit(s, "k2", "2/minute")


async def test_create_or_reset_admin_is_idempotent():
    async with get_session() as s:
        _, first = await create_or_reset_admin(s, email="a@example.com", password="x" * 12)
        await s.commit()
        _, second = await create_or_reset_admin(s, email="A@example.com", password="y" * 12)
        _, third = await create_or_reset_admin(s, email="a@example.com", password="z" * 12, reset_password=True)
        await s.commit()
    assert (first, second, third) == ("created", "exists", "password_reset")
    with pytest.raises(ValueError):
        async with get_session() as s:
            await create_or_reset_admin(s, email="b@example.com", password="short")


def test_cli_create_admin_from_env(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}")
    monkeypatch.setenv("ADMIN_EMAIL", "owner@example.com")
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "a-very-long-password")
    get_settings.cache_clear()
    assert cli_main(["create-admin"]) == 0
    assert cli_main(["create-admin"]) == 0
    out = capsys.readouterr().out
    assert "Admin created: owner@example.com" in out and "already exists" in out
    assert "a-very-long-password" not in out


def test_cli_create_admin_needs_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}")
    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "")
    get_settings.cache_clear()
    assert cli_main(["create-admin"]) == 1


async def test_health_reports_configuration(client):
    body = (await client.get("/health")).json()
    assert body["database"] is True
    assert set(body) >= {"openai_configured", "sendgrid_configured"}
