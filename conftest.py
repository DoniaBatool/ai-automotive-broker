import os
import sys
from pathlib import Path

# Ensure the project root (containing the `app` package) is importable
# regardless of how pytest is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.utils.config import get_settings

# Keys that might be in a developer's real .env must never leak into tests.
_ISOLATED_ENV = (
    "OPENAI_API_KEY", "SENDGRID_API_KEY", "SENDGRID_FROM_EMAIL", "SENDGRID_INBOUND_DOMAIN",
    "SENDGRID_WEBHOOK_PUBLIC_KEY", "ADMIN_EMAIL", "ADMIN_INITIAL_PASSWORD", "TIE_BREAK_RULE",
    "EMAIL_PROVIDER", "RESEND_API_KEY", "RESEND_FROM_EMAIL", "RESEND_INBOUND_DOMAIN",
    "RESEND_WEBHOOK_SECRET", "OUTREACH_SENDER_EMAIL",
    "INTAKE_RATE_LIMIT", "LOGIN_RATE_LIMIT", "COOKIE_SECURE", "WEB_ORIGIN",
)


@pytest.fixture(autouse=True)
async def _fresh_test_database(monkeypatch, tmp_path):
    """Every test gets its own empty database, so tests never see another
    test's data and never touch the real automotive_broker.db.

    Default: a throwaway SQLite file per test. Set TEST_DATABASE_URL (e.g.
    postgresql+asyncpg://postgres@localhost:5433/ab_test) to run the whole
    suite against Postgres instead --- tables are dropped/recreated per test."""
    for name in _ISOLATED_ENV:
        monkeypatch.delenv(name, raising=False)
    postgres_url = os.getenv("TEST_DATABASE_URL")
    url = postgres_url or f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()

    from app.db import Base, _get_engine, init_db

    if postgres_url:
        from app import models  # noqa: F401

        async with _get_engine().begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    await init_db()

    yield

    from app.db import dispose_engines

    await dispose_engines()
    get_settings.cache_clear()
