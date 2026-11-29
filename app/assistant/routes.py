"""Command bar endpoint."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.assistant.commands import run
from app.db import get_session
from app.security.deps import current_user_id
from app.web.responses import is_htmx, redirect, render

router = APIRouter()


@router.post("/assistant")
async def command(
    request: Request,
    db: Annotated[Session, Depends(get_session)],
    uid: Annotated[int, Depends(current_user_id)],
) -> Response:
    text = str((await request.form()).get("q") or "")
    reply = run(db, uid, text)
    if not is_htmx(request):
        tone = "error" if reply.tone in ("warn", "alert") else "ok"
        return redirect(request, "/", flash=(tone, reply.text))  # type: ignore[arg-type]
    response = render(request, "assistant/_reply.html", {"r": reply, "q": text})
    if reply.changed:
        response.headers["HX-Trigger"] = json.dumps({"kaizen:data-changed": True})
    return response
