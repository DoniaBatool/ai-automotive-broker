"""Admin login / logout / me (CRM_SPEC.md §6.1, §7)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, require_admin
from app.db import get_db
from app.models import AdminUser
from app.schemas.crm import AdminOut, LoginIn
from app.services import auth_service, rate_limit
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = get_logger(__name__)


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.admin_session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/login", response_model=AdminOut)
async def login(body: LoginIn, request: Request, response: Response,
                session: AsyncSession = Depends(get_db)):
    settings = get_settings()
    ip = client_ip(request)
    allowed_ip = await rate_limit.hit(session, f"login:ip:{ip}", settings.login_rate_limit)
    allowed_email = await rate_limit.hit(session, f"login:email:{body.email.lower()}", settings.login_rate_limit)
    await session.commit()
    if not (allowed_ip and allowed_email):
        log_event(logger, stage="ADMIN_LOGIN", status="RATE_LIMITED")
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Try again later.")

    user = await auth_service.authenticate(session, body.email, body.password)
    if user is None:
        log_event(logger, stage="ADMIN_LOGIN", status="FAILED")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    token = await auth_service.create_session(session, user, user_agent=request.headers.get("user-agent"))
    await session.commit()
    _set_cookie(response, token)
    log_event(logger, stage="ADMIN_LOGIN", status="SUCCESS")
    return user


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, _: AdminUser = Depends(require_admin),
                 session: AsyncSession = Depends(get_db)):
    settings = get_settings()
    await auth_service.revoke_session(session, request.cookies.get(settings.session_cookie_name))
    await session.commit()
    response.delete_cookie(settings.session_cookie_name, path="/",
                           secure=settings.cookie_secure, httponly=True, samesite="lax")
    response.status_code = 204
    return response


@router.get("/me", response_model=AdminOut)
async def me(user: AdminUser = Depends(require_admin)):
    return user
