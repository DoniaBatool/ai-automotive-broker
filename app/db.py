"""
Async database engine/session management (SQLAlchemy 2.0 + aiosqlite).

Recommended Implementation Decision (this update): replaces the
in-memory store (guide Section 31 --- "you should decide whether
persistent storage is required") with a real, file-backed SQLite
database by default. SQLite needs no separate server, which keeps this
runnable locally with zero extra setup; swap DATABASE_URL to a
Postgres DSN (e.g. postgresql+asyncpg://...) for a real multi-worker
deployment --- the ORM models and queries in app/repository.py do not
need to change, only the connection string and driver.

Engines/session factories are cached per database URL (not a single
global), so tests can point at an isolated temp SQLite file without any
manual reset step.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.utils.config import get_settings


class Base(DeclarativeBase):
    pass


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


async def init_db() -> None:
    """Create tables if they don't exist yet. For a real production
    deployment with evolving schema, replace this with Alembic
    migrations instead of create_all."""
    # Import models so they're registered on Base.metadata before create_all.
    from app import models  # noqa: F401

    engine = _get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
