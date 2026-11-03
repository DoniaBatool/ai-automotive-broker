"""Shared FastAPI dependencies: DB session, admin session check, client IP."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import AdminUser
from app.services import auth_service
from app.utils.config import get_settings


def client_ip(request: Request) -> str:
    """Behind the Next.js rewrite / a platform proxy the real IP is the
    first X-Forwarded-For entry; fall back to the socket peer."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


async def require_admin(request: Request, session: AsyncSession = Depends(get_db)) -> AdminUser:
    """The real access check for every admin route (CRM_SPEC §7.4)."""
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    user = await auth_service.get_user_for_token(session, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")
    # Extra CSRF guard on top of SameSite=Lax: state-changing requests
    # sent by a browser must come from the web/ origin.
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != settings.web_origin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Origin not allowed")
    return user
