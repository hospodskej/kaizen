"""HUD routes."""

from types import SimpleNamespace
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from sqlmodel import Session

from app.core import clock
from app.db import get_session
from app.modules.dashboard import read
from app.modules.dashboard.sample import sample_hud
from app.modules.health import api as health
from app.security.deps import current_user_id
from app.web.responses import render
from app.web.templates import templates

router = APIRouter()

DB = Annotated[Session, Depends(get_session)]
UID = Annotated[int, Depends(current_user_id)]


@router.get("/")
def home(request: Request, db: DB, uid: UID) -> Response:
    """Minimal home: the neural core, four readouts, briefing and the command bar."""
    return render(
        request,
        "dashboard/home.html",
        {"vm": read.home(db, uid), "active_nav": "hud", "page_title": "", "live": True},
    )


@router.get("/overview")
def overview(request: Request, db: DB, uid: UID) -> Response:
    """Every panel at once (the detailed HUD)."""
    return render(
        request,
        "dashboard/hud.html",
        {"vm": read.hud(db, uid), "active_nav": "hud", "page_title": "Overview", "live": True},
    )


@router.get("/hud/panel/{name}")
def hud_panel(request: Request, db: DB, uid: UID, name: str) -> Response:
    """One HUD panel, freshly computed (used for live refresh)."""
    if name not in read.PANELS:
        return Response(status_code=404)
    template, build = read.PANELS[name]
    return render(request, template, {"vm": SimpleNamespace(**build(db, uid)), "live": True})


@router.get("/design", response_class=HTMLResponse, include_in_schema=False)
def design_preview(request: Request) -> HTMLResponse:
    """Style preview of the HUD with static sample data."""
    return templates.TemplateResponse(
        request,
        "dashboard/hud.html",
        {"vm": sample_hud(), "active_nav": "hud", "page_title": "Design preview"},
    )


@router.get("/log")
def quick_log(request: Request, db: DB, uid: UID) -> Response:
    """Fast entry for everything: meals, sets, weight, tasks."""
    return render(
        request,
        "dashboard/log.html",
        {
            "active_nav": "log",
            "page_title": "Quick log",
            "logger_day": clock.today(),
            "logger_return": "/log",
            "active": health.get_active_session(db, uid),
            "routines": health.list_routines(db, uid),
            "trend": health.weight_trend(db, uid, days=7),
            "weight_return": "/log",
        },
    )
