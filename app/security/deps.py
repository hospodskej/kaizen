"""Request guards applied to every route: authentication first, then CSRF.

Security is on by default: a new route is protected unless its path is listed in
PUBLIC_PATHS. Static files are served by a mount and never reach these guards.
"""

import hmac
import secrets
from urllib.parse import quote, urlsplit

from fastapi import Request
from sqlmodel import Session

from app.config import Settings
from app.security import service

PUBLIC_PATHS = frozenset({"/login", "/healthz", "/manifest.webmanifest", "/sw.js", "/offline"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LOGIN_CSRF_COOKIE = "kaizen_login_csrf"


class LoginRequiredError(Exception):
    def __init__(self, next_url: str) -> None:
        self.next_url = next_url


class CsrfError(Exception):
    pass


def session_cookie_name(settings: Settings) -> str:
    # The __Host- prefix pins the cookie to this exact host, path=/ and HTTPS.
    return "__Host-kaizen_session" if settings.cookie_secure else "kaizen_session"


def authenticate_request(request: Request) -> None:
    settings: Settings = request.app.state.settings
    token = request.cookies.get(session_cookie_name(settings))
    request.state.user_id = None
    request.state.auth_session_id = None
    request.state.csrf_token = ""
    if token:
        with Session(request.app.state.engine) as db:
            row = service.resolve_session(
                db,
                token,
                idle_days=settings.session_idle_days,
                absolute_days=settings.session_absolute_days,
            )
            if row is not None:
                request.state.user_id = row.user_id
                request.state.auth_session_id = row.id
                request.state.csrf_token = row.csrf_token

    if request.state.user_id is None and request.url.path not in PUBLIC_PATHS:
        target = request.url.path
        if request.url.query:
            target += "?" + request.url.query
        raise LoginRequiredError(target)


async def verify_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    _check_origin(request)
    expected = request.state.csrf_token or request.cookies.get(LOGIN_CSRF_COOKIE, "")
    supplied = request.headers.get("x-csrf-token", "")
    if not supplied:
        ctype = request.headers.get("content-type", "")
        if ctype.startswith(("application/x-www-form-urlencoded", "multipart/form-data")):
            form = await request.form()  # cached by Starlette; endpoints can still read it
            value = form.get("csrf_token", "")
            supplied = value if isinstance(value, str) else ""
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        raise CsrfError


def _check_origin(request: Request) -> None:
    """Reject cross-site requests when the browser tells us where they came from."""
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin or origin == "null":
        if origin == "null":
            raise CsrfError
        return
    netloc = urlsplit(origin).netloc
    if netloc == request.headers.get("host", ""):
        return
    # A reverse proxy (e.g. tailscale serve) may rewrite Host; accept allow-listed origins.
    origin_host = netloc.rsplit(":", 1)[0] if not netloc.endswith("]") else netloc
    for pattern in request.app.state.settings.allowed_hosts:
        if origin_host == pattern or (
            pattern.startswith("*.") and origin_host.endswith(pattern[1:])
        ):
            return
    raise CsrfError


def new_login_csrf() -> str:
    return secrets.token_urlsafe(32)


def current_user_id(request: Request) -> int:
    user_id = request.state.user_id
    if user_id is None:  # pragma: no cover - guarded by authenticate_request
        raise LoginRequiredError("/")
    return user_id


def safe_next(url: str | None) -> str:
    """Only allow local absolute paths as post-login redirect targets."""
    if not url or not url.startswith("/") or url.startswith("//") or "\\" in url:
        return "/"
    return url


def login_url(next_url: str) -> str:
    return "/login?next=" + quote(safe_next(next_url), safe="/")
