"""Planner services: tasks with deadlines and goals (manual or linked to a metric)."""

from datetime import timedelta

from sqlalchemy import case, func
from sqlmodel import Session, col, select

from app.core import clock, metrics
from app.core.errors import DomainError, NotFound
from app.modules.planner.models import Category, Goal, GoalStatus, Task
from app.modules.planner.schemas import Deadlines, GoalIn, GoalView, TaskGroup, TaskIn

# --------------------------------------------------------------------------- tasks


def get_task(session: Session, user_id: int, task_id: int) -> Task:
    task = session.exec(select(Task).where(Task.id == task_id, Task.user_id == user_id)).first()
    if task is None:
        raise NotFound("Task", task_id)
    return task


def create_task(session: Session, user_id: int, data: TaskIn) -> Task:
    task = Task(user_id=user_id, **data.model_dump())
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def update_task(session: Session, user_id: int, task_id: int, data: TaskIn) -> Task:
    task = get_task(session, user_id, task_id)
    for key, value in data.model_dump().items():
        setattr(task, key, value)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def set_done(session: Session, user_id: int, task_id: int, done: bool | None = None) -> Task:
    """Mark done/undone; `None` toggles."""
    task = get_task(session, user_id, task_id)
    task.done = (not task.done) if done is None else done
    task.done_at = clock.now_utc() if task.done else None
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def delete_task(session: Session, user_id: int, task_id: int) -> None:
    session.delete(get_task(session, user_id, task_id))
    session.commit()


def open_tasks(session: Session, user_id: int, category: Category | None = None) -> list[Task]:
    stmt = select(Task).where(Task.user_id == user_id, col(Task.done).is_(False))
    if category:
        stmt = stmt.where(Task.category == category)
    # Dated tasks first by date/time, undated last.
    stmt = stmt.order_by(
        case((col(Task.due_date).is_(None), 1), else_=0),
        col(Task.due_date),
        case((col(Task.due_time).is_(None), 1), else_=0),
        col(Task.due_time),
        col(Task.id),
    )
    return list(session.exec(stmt))


def recently_done(session: Session, user_id: int, limit: int = 15) -> list[Task]:
    return list(
        session.exec(
            select(Task)
            .where(Task.user_id == user_id, col(Task.done).is_(True))
            .order_by(col(Task.done_at).desc())
            .limit(limit)
        )
    )


def grouped_tasks(
    session: Session, user_id: int, category: Category | None = None
) -> list[TaskGroup]:
    """Open tasks bucketed: overdue, today, tomorrow, this week, later, someday."""
    today = clock.today()
    buckets: dict[str, list[Task]] = {
        k: [] for k in ("overdue", "today", "tomorrow", "week", "later", "someday")
    }
    for t in open_tasks(session, user_id, category):
        if t.due_date is None:
            buckets["someday"].append(t)
        elif t.due_date < today:
            buckets["overdue"].append(t)
        elif t.due_date == today:
            buckets["today"].append(t)
        elif t.due_date == today + timedelta(days=1):
            buckets["tomorrow"].append(t)
        elif t.due_date <= today + timedelta(days=7):
            buckets["week"].append(t)
        else:
            buckets["later"].append(t)
    labels = {
        "overdue": "Overdue",
        "today": "Today",
        "tomorrow": "Tomorrow",
        "week": "Next 7 days",
        "later": "Later",
        "someday": "No date",
    }
    return [TaskGroup(k, labels[k], v) for k, v in buckets.items() if v]


def deadlines(session: Session, user_id: int, days: int = 7) -> Deadlines:
    """Open dated tasks: all overdue, due today, and due within `days`."""
    today = clock.today()
    out = Deadlines()
    for t in open_tasks(session, user_id):
        if t.due_date is None:
            continue
        if t.due_date < today:
            out.overdue.append(t)
        elif t.due_date == today:
            out.today.append(t)
        elif t.due_date <= today + timedelta(days=days):
            out.upcoming.append(t)
    return out


def completion_stats(session: Session, user_id: int, days: int = 7) -> tuple[int, int]:
    """(tasks completed in the last `days`, open overdue tasks)."""
    since = clock.now_utc() - timedelta(days=days)
    done = session.exec(
        select(func.count()).where(
            Task.user_id == user_id, col(Task.done).is_(True), Task.done_at >= since
        )
    ).one()
    overdue = session.exec(
        select(func.count()).where(
            Task.user_id == user_id, col(Task.done).is_(False), Task.due_date < clock.today()
        )
    ).one()
    return int(done), int(overdue)


def upsert_external_task(
    session: Session, user_id: int, source: str, external_id: str, data: TaskIn
) -> Task:
    """Create or update a task mirrored from an external system (e.g. Google Calendar).

    Phase 2 hook: the sync job calls this for every event it imports.
    """
    if not source or not external_id:
        raise DomainError("external source and id are required")
    task = session.exec(
        select(Task).where(
            Task.user_id == user_id,
            Task.external_source == source,
            Task.external_id == external_id,
        )
    ).first()
    if task is None:
        task = Task(
            user_id=user_id, external_source=source, external_id=external_id, **data.model_dump()
        )
    else:
        for key, value in data.model_dump().items():
            setattr(task, key, value)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


# --------------------------------------------------------------------------- goals


def get_goal(session: Session, user_id: int, goal_id: int) -> Goal:
    goal = session.exec(select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)).first()
    if goal is None:
        raise NotFound("Goal", goal_id)
    return goal


def _read_linked(session: Session, user_id: int, source: str, ref: int | None) -> float | None:
    provider = metrics.get(source)
    if provider is None:
        return None
    return provider.read(session, user_id, ref)


def _validate_source(data: GoalIn) -> None:
    if data.source == "manual":
        return
    provider = metrics.get(data.source)
    if provider is None:
        raise DomainError(f"Unknown data source {data.source!r}")
    if provider.needs_ref and data.source_ref is None:
        raise DomainError(f"Pick a {provider.ref_label or 'reference'} for {provider.label}")


def create_goal(session: Session, user_id: int, data: GoalIn) -> Goal:
    _validate_source(data)
    current = data.current_value
    if data.source != "manual":
        current = _read_linked(session, user_id, data.source, data.source_ref)
    start = data.start_value if data.start_value is not None else (current or 0.0)
    if start == data.target_value:
        raise DomainError("You're already at the target. Pick a further one or set a start value.")
    goal = Goal(
        user_id=user_id,
        title=data.title,
        unit=data.unit or (metrics.get(data.source).unit if data.source != "manual" else ""),  # type: ignore[union-attr]
        start_value=start,
        target_value=data.target_value,
        current_value=data.current_value if data.source == "manual" else None,
        deadline=data.deadline,
        source=data.source,
        source_ref=data.source_ref if data.source != "manual" else None,
        notes=data.notes,
    )
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal


def update_goal(session: Session, user_id: int, goal_id: int, data: GoalIn) -> Goal:
    goal = get_goal(session, user_id, goal_id)
    _validate_source(data)
    goal.title, goal.unit, goal.target_value = data.title, data.unit, data.target_value
    goal.deadline, goal.notes = data.deadline, data.notes
    goal.source = data.source
    goal.source_ref = data.source_ref if data.source != "manual" else None
    if data.start_value is not None:
        goal.start_value = data.start_value
    if data.source == "manual":
        goal.current_value = data.current_value
    if goal.start_value == goal.target_value:
        raise DomainError("start and target can't be the same")
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal


def set_goal_progress(session: Session, user_id: int, goal_id: int, value: float) -> Goal:
    goal = get_goal(session, user_id, goal_id)
    if goal.source != "manual":
        raise DomainError("This goal updates itself from your data")
    goal.current_value = value
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal


def set_goal_status(session: Session, user_id: int, goal_id: int, status: GoalStatus) -> Goal:
    goal = get_goal(session, user_id, goal_id)
    goal.status = status
    goal.achieved_at = clock.now_utc() if status == GoalStatus.achieved else None
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal


def delete_goal(session: Session, user_id: int, goal_id: int) -> None:
    session.delete(get_goal(session, user_id, goal_id))
    session.commit()


def goal_view(session: Session, user_id: int, goal: Goal) -> GoalView:
    linked = goal.source != "manual"
    provider = metrics.get(goal.source) if linked else None
    if linked:
        current = provider.read(session, user_id, goal.source_ref) if provider else None
        label = provider.label if provider else "source unavailable"
        if provider and provider.ref_options and goal.source_ref is not None:
            names = dict(provider.ref_options(session, user_id))
            if goal.source_ref in names:
                short = provider.label.removeprefix("Lift ").split(" (")[0]
                label = f"{names[goal.source_ref]} {short}"
    else:
        current, label = goal.current_value, "manual"
    span = goal.target_value - goal.start_value
    frac = 0.0 if current is None or span == 0 else (current - goal.start_value) / span
    reached = current is not None and (
        current >= goal.target_value if span > 0 else current <= goal.target_value
    )
    today = clock.today()
    days_left = (goal.deadline - today).days if goal.deadline else None
    expected = None
    if goal.deadline:
        start_day = clock.to_local(goal.created_at).date()
        total = (goal.deadline - start_day).days
        if total > 0:
            expected = max(0.0, min(1.0, (today - start_day).days / total))
    return GoalView(goal, current, max(0.0, frac), days_left, linked, label, expected, reached)


def list_goals(
    session: Session, user_id: int, statuses: tuple[GoalStatus, ...] = (GoalStatus.active,)
) -> list[GoalView]:
    goals = session.exec(
        select(Goal)
        .where(Goal.user_id == user_id, col(Goal.status).in_(statuses))
        .order_by(
            case((col(Goal.deadline).is_(None), 1), else_=0), col(Goal.deadline), col(Goal.id)
        )
    ).all()
    return [goal_view(session, user_id, g) for g in goals]


def source_options() -> list[tuple[str, str, bool, str]]:
    """(key, label, needs_ref, unit) for goal forms."""
    return [("manual", "Manual (I update it)", False, "")] + [
        (p.key, p.label, p.needs_ref, p.unit) for p in metrics.all_providers()
    ]


def ref_options(session: Session, user_id: int) -> list[tuple[int, str]]:
    """Reference choices offered by metric providers (e.g. your exercises)."""
    for p in metrics.all_providers():
        if p.ref_options:
            return p.ref_options(session, user_id)
    return []
