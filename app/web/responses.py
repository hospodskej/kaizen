"""Response helpers: rendering with flash messages, redirects that also work for HTMX."""

from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote, unquote

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.web.templates import templates

FLASH_COOKIE = "kaizen_flash"
FlashKind = Literal["ok", "error", "info"]


@dataclass
class Flash:
    kind: str
    message: str


def is_htmx(request: Request) -> bool:
    return request.headers.get("hx-request") == "true"


def _read_flash(request: Request) -> Flash | None:
    raw = request.cookies.get(FLASH_COOKIE)
    if not raw:
        return None
    kind, _, message = unquote(raw).partition(":")
    if kind not in ("ok", "error", "info") or not message:
        return None
    return Flash(kind, message[:300])


def render(
    request: Request,
    template: str,
    context: dict[str, Any] | None = None,
    *,
    status_code: int = 200,
    flash: tuple[FlashKind, str] | None = None,
) -> HTMLResponse:
    ctx = dict(context or {})
    pending = _read_flash(request)
    if flash:
        ctx["flash"] = Flash(*flash)
    elif pending:
        ctx["flash"] = pending
    response = templates.TemplateResponse(request, template, ctx, status_code=status_code)
    if pending:
        response.delete_cookie(FLASH_COOKIE, path="/")
    return response


def set_flash(response: Response, kind: FlashKind, message: str) -> None:
    response.set_cookie(
        FLASH_COOKIE,
        quote(f"{kind}:{message}"[:300]),
        max_age=60,
        httponly=True,
        samesite="lax",
        path="/",
    )


def redirect(request: Request, url: str, *, flash: tuple[FlashKind, str] | None = None) -> Response:
    """303 redirect; for HTMX requests use HX-Location so the swap becomes a navigation."""
    response: Response
    if is_htmx(request):
        response = Response(status_code=204, headers={"HX-Location": url})
    else:
        response = RedirectResponse(url, status_code=303)
    if flash:
        set_flash(response, *flash)
    return response
