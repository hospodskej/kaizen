"""Training pages: sessions (live logging), routines, exercises, body weight."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.core import clock
from app.core.errors import DomainError
from app.db import get_session
from app.modules.health.models import MuscleGroup
from app.modules.health.schemas import (
    BodyWeightIn,
    ExerciseIn,
    RoutineIn,
    RoutineItemIn,
    SetIn,
)
from app.modules.health.services import body
from app.modules.health.services import training as svc
from app.security.deps import current_user_id, safe_next
from app.web.forms import form_values, local_datetime, local_input_value, parse
from app.web.responses import is_htmx, redirect, render

router = APIRouter(prefix="/training")

DB = Annotated[Session, Depends(get_session)]
UID = Annotated[int, Depends(current_user_id)]
MUSCLE_OPTIONS = [(m.value, m.value.replace("_", " ").title()) for m in MuscleGroup]


def _ctx(tab: str, **kw: object) -> dict[str, object]:
    return {"active_nav": "train", "tab": tab, **kw}


def _checkbox(values: dict, name: str) -> None:
    values[name] = values.get(name) in ("on", "true", "1")


# --------------------------------------------------------------------------- overview


@router.get("")
def overview(request: Request, db: DB, uid: UID) -> Response:
    svc.ensure_starter_exercises(db, uid)
    recent = [svc.summarize(db, uid, ws) for ws in svc.list_sessions(db, uid, limit=12)]
    return render(
        request,
        "health/training/overview.html",
        _ctx(
            "sessions",
            page_title="Train",
            active=svc.get_active_session(db, uid),
            routines=svc.list_routines(db, uid),
            recent=recent,
            lifts=svc.key_lift_progress(db, uid),
        ),
    )


# --------------------------------------------------------------------------- sessions


@router.post("/sessions")
async def session_start(request: Request, db: DB, uid: UID) -> Response:
    form = await request.form()
    raw = form.get("routine_id")
    routine_id = int(raw) if isinstance(raw, str) and raw.isdigit() else None
    ws = svc.start_session(db, uid, routine_id)
    return redirect(request, f"/training/sessions/{ws.id}")


def _session_page(request: Request, db: Session, uid: int, session_id: int, extra: int | None):
    ws = svc.get_session_(db, uid, session_id)
    blocks = svc.session_blocks(db, uid, ws)
    if extra and all(b.exercise.id != extra for b in blocks):
        blocks.append(svc.exercise_block(db, uid, ws, extra))
    used = {b.exercise.id for b in blocks}
    return render(
        request,
        "health/training/session.html",
        _ctx(
            "sessions",
            page_title=ws.title,
            ws=ws,
            blocks=blocks,
            summary=svc.summarize(db, uid, ws),
            addable=[e for e in svc.list_exercises(db, uid) if e.id not in used],
        ),
    )


@router.get("/sessions/{session_id}")
def session_view(
    request: Request, db: DB, uid: UID, session_id: int, extra: int | None = None
) -> Response:
    return _session_page(request, db, uid, session_id, extra)


def _block_response(
    request: Request, db: Session, uid: int, session_id: int, exercise_id: int, **extra: object
) -> Response:
    ws = svc.get_session_(db, uid, session_id)
    db.refresh(ws)
    block = svc.exercise_block(db, uid, ws, exercise_id)
    return render(
        request,
        "health/training/_block.html",
        {"ws": ws, "b": block, "summary": svc.summarize(db, uid, ws), "oob": True, **extra},
    )


@router.post("/sessions/{session_id}/sets")
async def set_create(request: Request, db: DB, uid: UID, session_id: int) -> Response:
    values = form_values(await request.form())
    _checkbox(values, "is_warmup")
    data, errors = parse(SetIn, values)
    if errors:
        msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
        if is_htmx(request) and values.get("exercise_id"):
            return _block_response(
                request, db, uid, session_id, int(values["exercise_id"]), error=msg
            )
        return redirect(request, f"/training/sessions/{session_id}", flash=("error", msg))
    s = svc.log_set(db, uid, session_id, data)  # type: ignore[arg-type]
    pr = svc.is_pr(db, uid, s)
    if is_htmx(request):
        return _block_response(request, db, uid, session_id, s.exercise_id, pr=pr, new_id=s.id)
    flash = ("ok", f"New best on {s.exercise.name}!") if pr else None
    return redirect(request, f"/training/sessions/{session_id}#ex-{s.exercise_id}", flash=flash)


@router.post("/sets/{set_id}/delete")
def set_delete(request: Request, db: DB, uid: UID, set_id: int) -> Response:
    s = svc.delete_set(db, uid, set_id)
    if is_htmx(request):
        return _block_response(request, db, uid, s.session_id, s.exercise_id)
    return redirect(request, f"/training/sessions/{s.session_id}#ex-{s.exercise_id}")


@router.post("/sessions/{session_id}/add-exercise")
async def session_add_exercise(request: Request, db: DB, uid: UID, session_id: int) -> Response:
    raw = (await request.form()).get("exercise_id")
    if not (isinstance(raw, str) and raw.isdigit()):
        return redirect(request, f"/training/sessions/{session_id}")
    ex = svc.get_exercise(db, uid, int(raw))
    return redirect(request, f"/training/sessions/{session_id}?extra={ex.id}#ex-{ex.id}")


@router.post("/sessions/{session_id}/finish")
async def session_finish(request: Request, db: DB, uid: UID, session_id: int) -> Response:
    notes = (await request.form()).get("notes")
    ws = svc.finish_session(db, uid, session_id, notes if isinstance(notes, str) else None)
    s = svc.summarize(db, uid, ws)
    msg = f"{ws.title} done · {s.sets} sets · {s.volume_kg / 1000:.1f} t moved."
    if s.volume_delta_pct is not None:
        msg += f" {s.volume_delta_pct:+.0f}% volume vs last time."
    return redirect(request, "/training", flash=("ok", msg))


@router.post("/sessions/{session_id}/delete")
def session_delete(request: Request, db: DB, uid: UID, session_id: int) -> Response:
    svc.delete_session(db, uid, session_id)
    return redirect(request, "/training", flash=("ok", "Workout deleted."))


# --------------------------------------------------------------------------- exercises


@router.get("/exercises")
def exercises(request: Request, db: DB, uid: UID, archived: bool = False) -> Response:
    svc.ensure_starter_exercises(db, uid)
    return render(
        request,
        "health/training/exercises.html",
        _ctx(
            "exercises",
            page_title="Exercises",
            exercises=svc.list_exercises(db, uid, include_archived=archived),
            archived=archived,
        ),
    )


def _exercise_form(request: Request, ex, values, errors, history=None, status=200) -> Response:
    return render(
        request,
        "health/training/exercise_form.html",
        _ctx(
            "exercises",
            page_title=ex.name if ex else "New exercise",
            ex=ex,
            values=values,
            errors=errors,
            muscles=MUSCLE_OPTIONS,
            history=history or [],
        ),
        status_code=status,
    )


@router.get("/exercises/new")
def exercise_new(request: Request) -> Response:
    return _exercise_form(request, None, {"muscle_group": "full_body"}, {})


@router.post("/exercises")
async def exercise_create(request: Request, db: DB, uid: UID) -> Response:
    values = form_values(await request.form())
    _checkbox(values, "is_key_lift")
    data, errors = parse(ExerciseIn, values)
    if not errors:
        try:
            ex = svc.create_exercise(db, uid, data)  # type: ignore[arg-type]
            return redirect(request, "/training/exercises", flash=("ok", f"Added {ex.name}."))
        except DomainError as exc:
            errors = {"name": exc.message}
    return _exercise_form(request, None, values, errors, status=422)


@router.get("/exercises/{exercise_id}")
def exercise_edit(request: Request, db: DB, uid: UID, exercise_id: int) -> Response:
    ex = svc.get_exercise(db, uid, exercise_id)
    return _exercise_form(
        request, ex, ex.model_dump(), {}, history=svc.exercise_history(db, uid, exercise_id)
    )


@router.post("/exercises/{exercise_id}")
async def exercise_update(request: Request, db: DB, uid: UID, exercise_id: int) -> Response:
    ex = svc.get_exercise(db, uid, exercise_id)
    values = form_values(await request.form())
    _checkbox(values, "is_key_lift")
    data, errors = parse(ExerciseIn, values)
    if not errors:
        try:
            svc.update_exercise(db, uid, exercise_id, data)  # type: ignore[arg-type]
            return redirect(request, "/training/exercises", flash=("ok", "Exercise saved."))
        except DomainError as exc:
            errors = {"name": exc.message}
    return _exercise_form(request, ex, values, errors, status=422)


@router.post("/exercises/{exercise_id}/archive")
def exercise_archive(request: Request, db: DB, uid: UID, exercise_id: int) -> Response:
    ex = svc.get_exercise(db, uid, exercise_id)
    svc.set_exercise_archived(db, uid, exercise_id, not ex.archived)
    return redirect(request, "/training/exercises", flash=("ok", "Exercise updated."))


# --------------------------------------------------------------------------- routines


@router.get("/routines")
def routines(request: Request, db: DB, uid: UID) -> Response:
    return render(
        request,
        "health/training/routines.html",
        _ctx("routines", page_title="Routines", routines=svc.list_routines(db, uid)),
    )


@router.post("/routines")
async def routine_create(request: Request, db: DB, uid: UID) -> Response:
    values = form_values(await request.form())
    data, errors = parse(RoutineIn, values)
    if errors:
        return redirect(request, "/training/routines", flash=("error", "Give the routine a name."))
    r = svc.create_routine(db, uid, data)  # type: ignore[arg-type]
    return redirect(request, f"/training/routines/{r.id}")


@router.get("/routines/{routine_id}")
def routine_edit(request: Request, db: DB, uid: UID, routine_id: int) -> Response:
    svc.ensure_starter_exercises(db, uid)
    r = svc.get_routine(db, uid, routine_id)
    return render(
        request,
        "health/training/routine_form.html",
        _ctx(
            "routines",
            page_title=r.name,
            r=r,
            exercises=svc.list_exercises(db, uid),
        ),
    )


@router.post("/routines/{routine_id}")
async def routine_update(request: Request, db: DB, uid: UID, routine_id: int) -> Response:
    data, errors = parse(RoutineIn, form_values(await request.form()))
    if errors:
        return redirect(request, f"/training/routines/{routine_id}", flash=("error", "Name it."))
    svc.update_routine(db, uid, routine_id, data)  # type: ignore[arg-type]
    return redirect(request, f"/training/routines/{routine_id}", flash=("ok", "Saved."))


@router.post("/routines/{routine_id}/archive")
def routine_archive(request: Request, db: DB, uid: UID, routine_id: int) -> Response:
    svc.archive_routine(db, uid, routine_id)
    return redirect(request, "/training/routines", flash=("ok", "Routine removed."))


@router.post("/routines/{routine_id}/items")
async def routine_item_add(request: Request, db: DB, uid: UID, routine_id: int) -> Response:
    data, errors = parse(RoutineItemIn, form_values(await request.form()))
    if errors:
        msg = "; ".join(errors.values())
        return redirect(request, f"/training/routines/{routine_id}", flash=("error", msg))
    svc.add_routine_item(db, uid, routine_id, data)  # type: ignore[arg-type]
    return redirect(request, f"/training/routines/{routine_id}")


@router.post("/routine-items/{item_id}")
async def routine_item_update(request: Request, db: DB, uid: UID, item_id: int) -> Response:
    data, errors = parse(RoutineItemIn, form_values(await request.form()))
    item = svc.get_routine_item(db, uid, item_id)
    if errors:
        msg = "; ".join(errors.values())
        return redirect(request, f"/training/routines/{item.routine_id}", flash=("error", msg))
    svc.update_routine_item(db, uid, item_id, data)  # type: ignore[arg-type]
    return redirect(request, f"/training/routines/{item.routine_id}", flash=("ok", "Saved."))


@router.post("/routine-items/{item_id}/{action}")
def routine_item_action(request: Request, db: DB, uid: UID, item_id: int, action: str) -> Response:
    routine_id = svc.get_routine_item(db, uid, item_id).routine_id
    if action == "delete":
        svc.remove_routine_item(db, uid, item_id)
    elif action in ("up", "down"):
        svc.move_routine_item(db, uid, item_id, -1 if action == "up" else 1)
    return redirect(request, f"/training/routines/{routine_id}")


# --------------------------------------------------------------------------- body weight


@router.get("/weight")
def weight(request: Request, db: DB, uid: UID) -> Response:
    return render(
        request,
        "health/training/weight.html",
        _ctx(
            "weight",
            page_title="Body weight",
            trend=body.trend(db, uid, days=90),
            comp=body.composition(db, uid),
            rows=body.list_weights(db, uid, limit=60),
            now_value=local_input_value(clock.now_utc()),
        ),
    )


@router.post("/weight")
async def weight_log(request: Request, db: DB, uid: UID) -> Response:
    form = await request.form()
    values = form_values(form)
    return_to = safe_next(str(form.get("return_to") or "/training/weight"))
    values["measured_at"] = local_datetime(values.get("measured_at"))
    data, errors = parse(BodyWeightIn, values)
    if errors:
        return redirect(request, return_to, flash=("error", "; ".join(errors.values())))
    try:
        row = body.log_weight(db, uid, data)  # type: ignore[arg-type]
    except DomainError as exc:
        return redirect(request, return_to, flash=("error", exc.message))
    t = body.trend(db, uid, days=7)
    msg = f"Logged {row.weight_kg:g} kg"
    if row.muscle_kg:
        msg += f", muscle {row.muscle_kg:g} kg"
    if row.fat_pct:
        msg += f", fat {row.fat_pct:g}%"
    msg += "."
    if t.avg7 is not None:
        msg += f" 7-day average {t.avg7:.1f} kg."
    return redirect(request, return_to, flash=("ok", msg))


@router.post("/weight/{weight_id}/delete")
def weight_delete(request: Request, db: DB, uid: UID, weight_id: int) -> Response:
    body.delete_weight(db, uid, weight_id)
    return redirect(request, "/training/weight", flash=("ok", "Weigh-in deleted."))
