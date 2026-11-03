"""
Admin authentication (CRM_SPEC.md §7, Q-1 approved 2026-10-26).

- Passwords: Argon2id via pwdlib (`PasswordHash.recommended()`).
- Sessions: opaque random token in an httpOnly cookie; only its SHA-256
  hash is stored in `admin_sessions`. Logout revokes it immediately.
- FastAPI is the only place a session is checked.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from pwdlib import PasswordHash
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.models import AdminSession, AdminUser
from app.utils.config import get_settings

password_hash = PasswordHash.recommended()
# Verified when the email is unknown, so a missing user takes as long as
# a wrong password (no user-enumeration by timing).
_DUMMY_HASH = password_hash.hash("not-a-real-password")

MIN_PASSWORD_LENGTH = 12


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def get_admin_by_email(session: AsyncSession, email: str) -> AdminUser | None:
    result = await session.execute(
        select(AdminUser).where(func.lower(AdminUser.email) == email.strip().lower())
    )
    return result.scalars().first()


async def authenticate(session: AsyncSession, email: str, password: str) -> AdminUser | None:
    user = await get_admin_by_email(session, email)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        return None
    return user


async def create_session(
    session: AsyncSession, user: AdminUser, *, user_agent: str | None = None
) -> str:
    """Returns the raw token (goes only into the cookie)."""
    token = secrets.token_urlsafe(32)
    now = utcnow()
    session.add(
        AdminSession(
            admin_user_id=user.id,
            token_hash=_token_hash(token),
            created_at=now,
            expires_at=now + timedelta(hours=get_settings().admin_session_hours),
            user_agent=(user_agent or "")[:300] or None,
        )
    )
    user.last_login_at = now
    return token


async def get_user_for_token(session: AsyncSession, token: str | None) -> AdminUser | None:
    if not token:
        return None
    result = await session.execute(
        select(AdminSession, AdminUser)
        .join(AdminUser, AdminUser.id == AdminSession.admin_user_id)
        .where(AdminSession.token_hash == _token_hash(token))
    )
    row = result.first()
    if row is None:
        return None
    admin_session, user = row
    if admin_session.revoked_at is not None or admin_session.expires_at <= utcnow():
        return None
    if not user.is_active:
        return None
    return user


async def revoke_session(session: AsyncSession, token: str | None) -> None:
    if not token:
        return
    await session.execute(
        update(AdminSession)
        .where(AdminSession.token_hash == _token_hash(token), AdminSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def revoke_all_sessions(session: AsyncSession, user_id: str) -> None:
    await session.execute(
        update(AdminSession)
        .where(AdminSession.admin_user_id == user_id, AdminSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def create_or_reset_admin(
    session: AsyncSession, *, email: str, password: str, full_name: str = "", reset_password: bool = False
) -> tuple[AdminUser, str]:
    """Idempotent seed used by `python -m app.cli create-admin`.
    Returns (user, outcome) where outcome is created | exists | password_reset."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    existing = await get_admin_by_email(session, email)
    if existing is not None:
        if reset_password:
            existing.password_hash = hash_password(password)
            existing.is_active = True
            await revoke_all_sessions(session, existing.id)
            return existing, "password_reset"
        return existing, "exists"
    user = AdminUser(
        email=email.strip().lower(), full_name=full_name, password_hash=hash_password(password)
    )
    session.add(user)
    return user, "created"
