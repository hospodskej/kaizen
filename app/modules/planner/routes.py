"""Plan pages: tasks/deadlines and goals."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.core import clock
from app.core.errors import DomainError
from app.db import get_session
from app.modules.planner import services as svc
from app.modules.planner.models import Category, GoalStatus
from app.modules.planner.parsing import parse_task
from app.modules.planner.schemas import GoalIn, TaskIn
from app.security.deps import current_user_id, safe_next
from app.web.forms import form_values, parse, parse_date
from app.web.responses import is_htmx, redirect, render

router = APIRouter(prefix="/plan")

DB = Annotated[Session, Depends(get_session)]
UID = Annotated[int, Depends(current_user_id)]
CATEGORIES = [(c.value, c.value.title()) for c in Category]


def _ctx(tab: str, **kw: object) -> dict[str, object]:
    return {"active_nav": "plan", "tab": tab, **kw}


# --------------------------------------------------------------------------- tasks


@router.get("")
def tasks(request: Request, db: DB, uid: UID, category: str | None = None) -> Response:
    cat = Category(category) if category in Category.__members__ else None
    done, overdue = svc.completion_stats(db, uid)
    return render(
        request,
        "planner/tasks.html",
        _ctx(
            "tasks",
            page_title="Plan",
            groups=svc.grouped_tasks(db, uid, cat),
            done_recent=svc.recently_done(db, uid),
            category=cat,
            categories=CATEGORIES,
            done_7d=done,
            overdue=overdue,
            today=clock.today(),
        ),
    )


@router.post("/tasks")
async def task_create(request: Request, db: DB, uid: UID) -> Response:
    form = await request.form()
    values = form_values(form)
    return_to = safe_next(str(form.get("return_to") or "/plan"))
    parsed = parse_task(values.get("title") or "", clock.today())
    explicit_date = parse_date(values.get("due_date"))
    data, errors = parse(
        TaskIn,
        {
            "title": parsed.title,
            "due_date": explicit_date or parsed.due_date,
            "due_time": values.get("due_time") or parsed.due_time,
            "category": (parsed.category.value if parsed.category else None)
            or values.get("category")
            or "personal",
            "notes": values.get("notes"),
        },
    )
    if errors:
        return redirect(request, return_to, flash=("error", "Give the task a title."))
    task = svc.create_task(db, uid, data)  # type: ignore[arg-type]
    when = f" · due {task.due_date.strftime('%a %d %b')}" if task.due_date else ""
    return redirect(request, return_to, flash=("ok", f"Added “{task.title}”{when}."))


@router.post("/tasks/{task_id}/toggle")
def task_toggle(request: Request, db: DB, uid: UID, task_id: int) -> Response:
    task = svc.set_done(db, uid, task_id)
    if is_htmx(request):
        return render(request, "planner/_task_row.html", {"t": task, "today": clock.today()})
    return redirect(request, "/plan")


@router.get("/tasks/{task_id}")
def task_edit(request: Request, db: DB, uid: UID, task_id: int) -> Response:
    task = svc.get_task(db, uid, task_id)
    return render(
        request,
        "planner/task_form.html",
        _ctx(
            "tasks",
            page_title="Edit task",
            t=task,
            values=task.model_dump(),
            errors={},
            categories=CATEGORIES,
        ),
    )


@router.post("/tasks/{task_id}")
async def task_update(request: Request, db: DB, uid: UID, task_id: int) -> Response:
    task = svc.get_task(db, uid, task_id)
    values = form_values(await request.form())
    data, errors = parse(TaskIn, values)
    if errors:
        return render(
            request,
            "planner/task_form.html",
            _ctx(
                "tasks",
                page_title="Edit task",
                t=task,
                values=values,
                errors=errors,
                categories=CATEGORIES,
            ),
            status_code=422,
        )
    svc.update_task(db, uid, task_id, data)  # type: ignore[arg-type]
    return redirect(request, "/plan", flash=("ok", "Task saved."))


@router.post("/tasks/{task_id}/delete")
def task_delete(request: Request, db: DB, uid: UID, task_id: int) -> Response:
    svc.delete_task(db, uid, task_id)
    return redirect(request, "/plan", flash=("ok", "Task deleted."))


# --------------------------------------------------------------------------- goals


@router.get("/goals")
def goals(request: Request, db: DB, uid: UID) -> Response:
    return render(
        request,
        "planner/goals.html",
        _ctx(
            "goals",
            page_title="Goals",
            active=svc.list_goals(db, uid),
            others=svc.list_goals(
                db, uid, (GoalStatus.achieved, GoalStatus.paused, GoalStatus.abandoned)
            ),
        ),
    )


def _goal_form(request: Request, db: Session, uid: int, goal, values, errors, status=200):
    return render(
        request,
        "planner/goal_form.html",
        _ctx(
            "goals",
            page_title=goal.title if goal else "New goal",
            goal=goal,
            view=svc.goal_view(db, uid, goal) if goal else None,
            values=values,
            errors=errors,
            sources=svc.source_options(),
            refs=svc.ref_options(db, uid),
            statuses=[(s.value, s.value.title()) for s in GoalStatus],
        ),
        status_code=status,
    )


@router.get("/goals/new")
def goal_new(request: Request, db: DB, uid: UID) -> Response:
    return _goal_form(request, db, uid, None, {"source": "manual"}, {})


def _goal_values(values: dict) -> dict:
    if values.get("source") == "manual":
        values.pop("source_ref", None)
    else:
        values.pop("current_value", None)
    return values


@router.post("/goals")
async def goal_create(request: Request, db: DB, uid: UID) -> Response:
    values = _goal_values(form_values(await request.form()))
    data, errors = parse(GoalIn, values)
    if not errors:
        try:
            g = svc.create_goal(db, uid, data)  # type: ignore[arg-type]
            return redirect(request, "/plan/goals", flash=("ok", f"Goal set: {g.title}."))
        except DomainError as exc:
            errors = {"__all__": exc.message}
    return _goal_form(request, db, uid, None, values, errors, 422)


@router.get("/goals/{goal_id}")
def goal_edit(request: Request, db: DB, uid: UID, goal_id: int) -> Response:
    g = svc.get_goal(db, uid, goal_id)
    return _goal_form(request, db, uid, g, g.model_dump(), {})


@router.post("/goals/{goal_id}")
async def goal_update(request: Request, db: DB, uid: UID, goal_id: int) -> Response:
    g = svc.get_goal(db, uid, goal_id)
    values = _goal_values(form_values(await request.form()))
    data, errors = parse(GoalIn, values)
    if not errors:
        try:
            svc.update_goal(db, uid, goal_id, data)  # type: ignore[arg-type]
            return redirect(request, "/plan/goals", flash=("ok", "Goal saved."))
        except DomainError as exc:
            errors = {"__all__": exc.message}
    return _goal_form(request, db, uid, g, values, errors, 422)


@router.post("/goals/{goal_id}/progress")
async def goal_progress(request: Request, db: DB, uid: UID, goal_id: int) -> Response:
    raw = (await request.form()).get("current_value")
    try:
        value = float(str(raw))
    except ValueError:
        return redirect(request, "/plan/goals", flash=("error", "Enter a number."))
    g = svc.set_goal_progress(db, uid, goal_id, value)
    return redirect(request, "/plan/goals", flash=("ok", f"{g.title}: {value:g} {g.unit}"))


@router.post("/goals/{goal_id}/status")
async def goal_status(request: Request, db: DB, uid: UID, goal_id: int) -> Response:
    raw = str((await request.form()).get("status") or "")
    if raw not in GoalStatus.__members__:
        return redirect(request, "/plan/goals", flash=("error", "Unknown status."))
    g = svc.set_goal_status(db, uid, goal_id, GoalStatus(raw))
    msg = "Goal achieved. Well done." if g.status == GoalStatus.achieved else "Goal updated."
    return redirect(request, "/plan/goals", flash=("ok", msg))


@router.post("/goals/{goal_id}/delete")
def goal_delete(request: Request, db: DB, uid: UID, goal_id: int) -> Response:
    svc.delete_goal(db, uid, goal_id)
    return redirect(request, "/plan/goals", flash=("ok", "Goal deleted."))
