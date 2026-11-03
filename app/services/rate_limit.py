"""
In-house rate limiter (CRM_SPEC.md §8.3, Q-2 approved 2026-10-26: no
slowapi). Counts attempts per key in the `rate_limit_hits` table, so it
works across workers once the app runs on Postgres.

Rules look like "5/minute;30/day" (period: second, minute, hour, day).
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.models import RateLimitHit

_PERIODS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def parse_rules(spec: str) -> list[tuple[int, int]]:
    """'5/minute;30/day' -> [(5, 60), (30, 86400)]"""
    rules = []
    for part in spec.split(";"):
        part = part.strip()
        if not part:
            continue
        count, _, period = part.partition("/")
        period = period.strip().lower().rstrip("s")
        if period not in _PERIODS:
            raise ValueError(f"Unknown rate-limit period in {part!r}")
        rules.append((int(count), _PERIODS[period]))
    return rules


async def hit(session: AsyncSession, key: str, spec: str) -> bool:
    """Record one attempt for `key`. Returns False (and records nothing)
    if any rule is already at its limit. Caller commits."""
    rules = parse_rules(spec)
    if not rules:
        return True
    now = utcnow()
    longest = max(seconds for _, seconds in rules)
    await session.execute(
        delete(RateLimitHit).where(
            RateLimitHit.key == key, RateLimitHit.created_at < now - timedelta(seconds=longest)
        )
    )
    for limit, seconds in rules:
        count = await session.scalar(
            select(func.count()).select_from(RateLimitHit).where(
                RateLimitHit.key == key, RateLimitHit.created_at >= now - timedelta(seconds=seconds)
            )
        )
        if (count or 0) >= limit:
            return False
    session.add(RateLimitHit(key=key, created_at=now))
    return True
