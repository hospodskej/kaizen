"""Jinja2 environment shared by every module."""

import hashlib
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import ChoiceLoader, FileSystemLoader

from app.core import clock
from app.web import hud

APP_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = APP_DIR / "static"


def _template_dirs() -> list[str]:
    dirs = [APP_DIR / "web" / "templates"]
    dirs.append(APP_DIR / "security" / "templates")
    dirs.append(APP_DIR / "assistant" / "templates")
    dirs += sorted(p for p in (APP_DIR / "modules").glob("*/templates") if p.is_dir())
    return [str(d) for d in dirs]


@lru_cache(maxsize=256)
def _static_hash(path: str) -> str:
    f = STATIC_DIR / path
    try:
        return hashlib.sha256(f.read_bytes()).hexdigest()[:10]
    except OSError:
        return "0"


def static_url(path: str) -> str:
    """URL for a static file with a content hash for cache busting."""
    return f"/static/{path}?v={_static_hash(path)}"


def _csrf_token(request: Request) -> str:
    return getattr(request.state, "csrf_token", "")


def _fmt_date(d: date | datetime | None, fmt: str = "%a %d %b") -> str:
    if d is None:
        return "—"
    if isinstance(d, datetime):
        d = clock.to_local(d)
    return d.strftime(fmt)


def _fmt_time(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    return clock.to_local(dt).strftime("%H:%M")


def build_templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=_template_dirs())
    env = templates.env
    env.loader = ChoiceLoader([FileSystemLoader(_template_dirs())])
    env.trim_blocks = True
    env.lstrip_blocks = True
    env.globals.update(
        static=static_url,
        csrf_token=_csrf_token,
        today=clock.today,
        now_local=clock.now_local,
        hud=hud,
    )
    env.filters.update(
        num=hud.num,
        signed=hud.signed,
        date=_fmt_date,
        time=_fmt_time,
        pair_title=lambda v: (v, str(v).title()),
    )
    return templates


templates = build_templates()
