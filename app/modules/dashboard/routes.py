"""HUD routes."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.modules.dashboard.sample import sample_hud
from app.web.templates import templates

router = APIRouter()


@router.get("/design", response_class=HTMLResponse, include_in_schema=False)
def design_preview(request: Request) -> HTMLResponse:
    """Style preview of the HUD with static sample data."""
    return templates.TemplateResponse(
        request,
        "dashboard/hud.html",
        {"vm": sample_hud(), "active_nav": "hud", "page_title": "Design preview"},
    )
