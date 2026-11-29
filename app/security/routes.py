"""Login, logout and device-session management."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.config import Settings
from app.db import get_session
from app.security import service
from app.security.deps import (
    LOGIN_CSRF_COOKIE,
    current_user_id,
    new_login_csrf,
    safe_next,
    session_cookie_name,
)
from app.security.throttle import LoginThrottle
from app.web.responses import redirect, render

router = APIRouter()
throttle = LoginThrottle()


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _login_page(
    request: Request, next_url: str, error: str | None = None, status: int = 200
) -> Response:
    settings: Settings = request.app.state.settings
    token = new_login_csrf()
    request.state.csrf_token = token
    response = render(
        request,
        "security/login.html",
        {"next": safe_next(next_url), "error": error},
        status_code=status,
    )
    response.set_cookie(
        LOGIN_CSRF_COOKIE,
        token,
        max_age=3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/login",
    )
    return response


@router.get("/login")
def login_form(request: Request, next: str = "/") -> Response:
    if request.state.user_id is not None:
        return redirect(request, safe_next(next))
    return _login_page(request, next)


@router.post("/login")
def login_submit(
    request: Request,
    username: Annotated[str, Form(max_length=64)],
    password: Annotated[str, Form(max_length=256)],
    db: Annotated[Session, Depends(get_session)],
    next: Annotated[str, Form(max_length=512)] = "/",
) -> Response:
    settings: Settings = request.app.state.settings
    client = _client_key(request)
    wait = throttle.retry_after(client)
    if wait:
        minutes = max(1, round(wait / 60))
        return _login_page(request, next, f"Too many attempts. Try again in ~{minutes} min.", 429)

    user = service.authenticate(db, username, password)
    if user is None:
        throttle.failure(client)
        return _login_page(request, next, "Wrong username or password.", 401)

    throttle.success(client)
    token, _row = service.create_session(
        db,
        user,
        user_agent=request.headers.get("user-agent", ""),
        idle_days=settings.session_idle_days,
        absolute_days=settings.session_absolute_days,
    )
    response = redirect(request, safe_next(next))
    response.set_cookie(
        session_cookie_name(settings),
        token,
        max_age=settings.session_absolute_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.delete_cookie(LOGIN_CSRF_COOKIE, path="/login")
    return response


@router.post("/logout")
def logout(request: Request, db: Annotated[Session, Depends(get_session)]) -> Response:
    settings: Settings = request.app.state.settings
    cookie = session_cookie_name(settings)
    service.revoke_session(db, request.cookies.get(cookie))
    response = redirect(request, "/login")
    response.delete_cookie(cookie, path="/", secure=settings.cookie_secure, httponly=True)
    return response


@router.get("/account")
def account(
    request: Request,
    db: Annotated[Session, Depends(get_session)],
    user_id: Annotated[int, Depends(current_user_id)],
) -> Response:
    sessions = service.list_sessions(db, user_id)
    return render(
        request,
        "security/account.html",
        {
            "sessions": sessions,
            "current_id": request.state.auth_session_id,
            "page_title": "Account",
        },
    )


@router.post("/account/sessions/{session_id}/revoke")
def revoke(
    request: Request,
    session_id: int,
    db: Annotated[Session, Depends(get_session)],
    user_id: Annotated[int, Depends(current_user_id)],
) -> Response:
    service.revoke_session_by_id(db, user_id, session_id)
    if session_id == request.state.auth_session_id:
        return redirect(request, "/login")
    return redirect(request, "/account", flash=("ok", "Device signed out."))
