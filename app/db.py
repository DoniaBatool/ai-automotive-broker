"""
Async database engine/session management (SQLAlchemy 2.0).

SQLite (aiosqlite) for development and tests; Postgres (Neon, asyncpg)
at deployment (P8). Everything here and in app/models.py must work on
both: no dialect-specific column types. Schema changes go through
Alembic (migrations/), see `run_migrations()`.

Engines/session factories are cached per database URL (not a single
global), so tests can point at an isolated temp SQLite file without any
manual reset step.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator

from sqlalchemy import DateTime, MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator

from app.utils.config import get_settings

# Named constraints so Alembic migrations are deterministic on SQLite
# (batch mode) and Postgres alike.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UTCDateTime(TypeDecorator):
    """Always timezone-aware UTC in Python, on SQLite (which stores naive
    values) and Postgres (timestamptz) alike."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        if dialect.name == "sqlite":
            return value.replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


_engines: dict[str, AsyncEngine] = {}
_session_factories: dict[str, async_sessionmaker[AsyncSession]] = {}


def _get_engine() -> AsyncEngine:
    url = get_settings().database_url
    if url not in _engines:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engines[url] = create_async_engine(url, echo=False, connect_args=connect_args)
    return _engines[url]


def _get_session_factory() -> async_sessionmaker[AsyncSession]:
    url = get_settings().database_url
    if url not in _session_factories:
        _session_factories[url] = async_sessionmaker(_get_engine(), expire_on_commit=False)
    return _session_factories[url]


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    factory = _get_session_factory()
    async with factory() as session:
        yield session


async def dispose_engines() -> None:
    """Close every cached engine (tests: each test has its own event loop)."""
    for engine in list(_engines.values()):
        await engine.dispose()
    _engines.clear()
    _session_factories.clear()


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency."""
    async with get_session() as session:
        yield session


async def init_db() -> None:
    """Create all tables directly from the models (no Alembic).
    Used by the test suite for speed. Real databases use
    `run_migrations()` / `alembic upgrade head`; a test checks that the
    migrations produce exactly the same schema as the models."""
    from app import models  # noqa: F401  (register tables)

    engine = _get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def _alembic_config():
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    return cfg


def run_migrations_sync() -> None:
    """`alembic upgrade head` for the configured DATABASE_URL."""
    from alembic import command

    command.upgrade(_alembic_config(), "head")


async def run_migrations() -> None:
    # Alembic's async env.py calls asyncio.run(), so run it in a worker
    # thread (its own event loop) instead of inside the app's loop.
    await asyncio.to_thread(run_migrations_sync)
