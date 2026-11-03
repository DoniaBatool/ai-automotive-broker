"""
Command-line helpers.

    python -m app.cli migrate                    # alembic upgrade head
    python -m app.cli create-admin               # first admin from .env (idempotent)
    python -m app.cli create-admin --reset-password
    python -m app.cli seed-demo                  # clearly fake demo dealers (example.com)

create-admin reads ADMIN_EMAIL and ADMIN_INITIAL_PASSWORD from .env and
never prints the password.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select

from app.db import get_session, run_migrations_sync
from app.models import Dealer
from app.services.auth_service import MIN_PASSWORD_LENGTH, create_or_reset_admin
from app.services.timeline import record_event
from app.utils.config import get_settings

DEMO_DEALERS = [
    ("Example Motors", "quotes@example-motors.example.com"),
    ("Sample Autos", "sales@sample-autos.example.com"),
    ("Demo Car Centre", "offers@demo-car-centre.example.com"),
]


async def _create_admin(reset_password: bool) -> int:
    settings = get_settings()
    if not settings.admin_email or not settings.admin_initial_password:
        print("Set ADMIN_EMAIL and ADMIN_INITIAL_PASSWORD in .env first.", file=sys.stderr)
        return 1
    if len(settings.admin_initial_password) < MIN_PASSWORD_LENGTH:
        print(f"ADMIN_INITIAL_PASSWORD must be at least {MIN_PASSWORD_LENGTH} characters.", file=sys.stderr)
        return 1
    async with get_session() as session:
        user, outcome = await create_or_reset_admin(
            session, email=settings.admin_email, password=settings.admin_initial_password,
            reset_password=reset_password,
        )
        await session.commit()
    messages = {
        "created": f"Admin created: {user.email}",
        "exists": f"Admin already exists: {user.email} (use --reset-password to change the password)",
        "password_reset": f"Password reset for {user.email}; all their sessions were logged out",
    }
    print(messages[outcome])
    return 0


async def _seed_demo() -> int:
    async with get_session() as session:
        added = 0
        for name, email in DEMO_DEALERS:
            exists = await session.scalar(select(Dealer.id).where(Dealer.sales_email == email))
            if exists:
                continue
            dealer = Dealer(name=name, sales_email=email, notes="Demo data — fake dealer")
            session.add(dealer)
            await session.flush()
            record_event(session, "DEALER_CREATED", f"Demo dealer added: {name}", dealer_id=dealer.id)
            added += 1
        await session.commit()
    print(f"Added {added} demo dealer(s).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="apply database migrations (alembic upgrade head)")
    admin = sub.add_parser("create-admin", help="create the first admin from .env")
    admin.add_argument("--reset-password", action="store_true")
    sub.add_parser("seed-demo", help="add fake demo dealers (example.com)")
    args = parser.parse_args(argv)

    if args.command == "migrate":
        run_migrations_sync()
        print("Migrations applied.")
        return 0
    run_migrations_sync()
    if args.command == "create-admin":
        return asyncio.run(_create_admin(args.reset_password))
    if args.command == "seed-demo":
        return asyncio.run(_seed_demo())
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
