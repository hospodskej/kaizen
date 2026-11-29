"""Training services: exercises, routines, workout sessions, sets and progress."""

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core import clock
from app.core.errors import DomainError, NotFound
from app.modules.health.models import (
    Exercise,
    MuscleGroup,
    Routine,
    RoutineItem,
    WorkoutSession,
    WorkoutSet,
)
from app.modules.health.schemas import (
    ExerciseBlock,
    ExerciseIn,
    LiftProgress,
    PersonalRecord,
    RoutineIn,
    RoutineItemIn,
    SetIn,
    SetUpdate,
    WorkoutSummary,
)

MAX_E1RM_REPS = 12

STARTER_EXERCISES: list[tuple[str, MuscleGroup, bool]] = [
    ("Bench press", MuscleGroup.chest, True),
    ("Incline dumbbell press", MuscleGroup.chest, False),
    ("Dips", MuscleGroup.chest, False),
    ("Back squat", MuscleGroup.legs, True),
    ("Romanian deadlift", MuscleGroup.legs, False),
    ("Leg press", MuscleGroup.legs, False),
    ("Walking lunge", MuscleGroup.legs, False),
    ("Leg curl", MuscleGroup.legs, False),
    ("Calf raise", MuscleGroup.legs, False),
    ("Deadlift", MuscleGroup.back, True),
    ("Pull-up", MuscleGroup.back, False),
    ("Barbell row", MuscleGroup.back, False),
    ("Lat pulldown", MuscleGroup.back, False),
    ("Seated cable row", MuscleGroup.back, False),
    ("Overhead press", MuscleGroup.shoulders, True),
    ("Lateral raise", MuscleGroup.shoulders, False),
    ("Face pull", MuscleGroup.shoulders, False),
    ("Barbell curl", MuscleGroup.arms, False),
    ("Triceps pushdown", MuscleGroup.arms, False),
    ("Hanging leg raise", MuscleGroup.core, False),
    ("Plank", MuscleGroup.core, False),
]


def e1rm(weight_kg: float, reps: int) -> float | None:
    """Estimated one-rep max (Epley). None when not meaningful (no load or > 12 reps)."""
    if weight_kg <= 0 or reps < 1 or reps > MAX_E1RM_REPS:
        return None
    if reps == 1:
        return weight_kg
    return weight_kg * (1 + reps / 30)


# --------------------------------------------------------------------------- exercises


def ensure_starter_exercises(session: Session, user_id: int) -> int:
    """Give a new user a sensible exercise list. No-op once they have any exercise."""
    if session.exec(select(Exercise.id).where(Exercise.user_id == user_id).limit(1)).first():
        return 0
    for name, group, key in STARTER_EXERCISES:
        session.add(Exercise(user_id=user_id, name=name, muscle_group=group, is_key_lift=key))
    session.commit()
    return len(STARTER_EXERCISES)


def list_exercises(
    session: Session, user_id: int, include_archived: bool = False
) -> list[Exercise]:
    stmt = select(Exercise).where(Exercise.user_id == user_id)
    if not include_archived:
        stmt = stmt.where(col(Exercise.archived).is_(False))
    return list(
        session.exec(stmt.order_by(col(Exercise.is_key_lift).desc(), func.lower(Exercise.name)))
    )


def get_exercise(session: Session, user_id: int, exercise_id: int) -> Exercise:
    ex = session.exec(
        select(Exercise).where(Exercise.id == exercise_id, Exercise.user_id == user_id)
    ).first()
    if ex is None:
        raise NotFound("Exercise", exercise_id)
    return ex


def find_exercise(session: Session, user_id: int, name: str) -> Exercise | None:
    """Case-insensitive lookup by exact name, then by prefix."""
    name = name.strip().lower()
    exercises = list_exercises(session, user_id)
    for ex in exercises:
        if ex.name.lower() == name:
            return ex
    matches = [ex for ex in exercises if ex.name.lower().startswith(name)]
    return matches[0] if len(matches) == 1 else None


def _check_unique_name(
    session: Session, user_id: int, name: str, exclude_id: int | None = None
) -> None:
    stmt = select(Exercise.id).where(
        Exercise.user_id == user_id, func.lower(Exercise.name) == name.strip().lower()
    )
    if exclude_id:
        stmt = stmt.where(Exercise.id != exclude_id)
    if session.exec(stmt).first():
        raise DomainError(f"You already have an exercise called {name!r}")


def create_exercise(session: Session, user_id: int, data: ExerciseIn) -> Exercise:
    _check_unique_name(session, user_id, data.name)
    ex = Exercise(user_id=user_id, **data.model_dump())
    session.add(ex)
    session.commit()
    session.refresh(ex)
    return ex


def update_exercise(session: Session, user_id: int, exercise_id: int, data: ExerciseIn) -> Exercise:
    ex = get_exercise(session, user_id, exercise_id)
    _check_unique_name(session, user_id, data.name, exclude_id=exercise_id)
    for key, value in data.model_dump().items():
        setattr(ex, key, value)
    session.add(ex)
    session.commit()
    session.refresh(ex)
    return ex


def set_exercise_archived(
    session: Session, user_id: int, exercise_id: int, archived: bool
) -> Exercise:
    ex = get_exercise(session, user_id, exercise_id)
    ex.archived = archived
    session.add(ex)
    session.commit()
    session.refresh(ex)
    return ex


# --------------------------------------------------------------------------- routines


def list_routines(session: Session, user_id: int) -> list[Routine]:
    return list(
        session.exec(
            select(Routine)
            .where(Routine.user_id == user_id, col(Routine.archived).is_(False))
            .order_by(col(Routine.position), col(Routine.id))
        )
    )


def get_routine(session: Session, user_id: int, routine_id: int) -> Routine:
    r = session.exec(
        select(Routine).where(Routine.id == routine_id, Routine.user_id == user_id)
    ).first()
    if r is None:
        raise NotFound("Routine", routine_id)
    return r


def create_routine(
    session: Session, user_id: int, data: RoutineIn, items: list[RoutineItemIn] | None = None
) -> Routine:
    position = len(list_routines(session, user_id))
    routine = Routine(user_id=user_id, position=position, **data.model_dump())
    session.add(routine)
    session.flush()
    for item in items or []:
        _add_item(session, user_id, routine, item)
    session.commit()
    session.refresh(routine)
    return routine


def update_routine(session: Session, user_id: int, routine_id: int, data: RoutineIn) -> Routine:
    routine = get_routine(session, user_id, routine_id)
    routine.name, routine.notes = data.name, data.notes
    session.add(routine)
    session.commit()
    session.refresh(routine)
    return routine


def archive_routine(session: Session, user_id: int, routine_id: int) -> None:
    routine = get_routine(session, user_id, routine_id)
    routine.archived = True
    session.add(routine)
    session.commit()


def _add_item(session: Session, user_id: int, routine: Routine, data: RoutineItemIn) -> RoutineItem:
    get_exercise(session, user_id, data.exercise_id)
    item = RoutineItem(routine_id=routine.id, position=len(routine.items), **data.model_dump())
    routine.items.append(item)
    session.add(item)
    return item


def add_routine_item(
    session: Session, user_id: int, routine_id: int, data: RoutineItemIn
) -> Routine:
    routine = get_routine(session, user_id, routine_id)
    _add_item(session, user_id, routine, data)
    session.commit()
    session.refresh(routine)
    return routine


def get_routine_item(session: Session, user_id: int, item_id: int) -> RoutineItem:
    item = session.get(RoutineItem, item_id)
    if item is None or item.routine.user_id != user_id:
        raise NotFound("Routine item", item_id)
    return item


def update_routine_item(
    session: Session, user_id: int, item_id: int, data: RoutineItemIn
) -> RoutineItem:
    item = get_routine_item(session, user_id, item_id)
    get_exercise(session, user_id, data.exercise_id)
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def remove_routine_item(session: Session, user_id: int, item_id: int) -> None:
    item = get_routine_item(session, user_id, item_id)
    routine = item.routine
    routine.items.remove(item)
    for i, it in enumerate(routine.items):
        it.position = i
    session.commit()


def move_routine_item(session: Session, user_id: int, item_id: int, delta: int) -> None:
    item = get_routine_item(session, user_id, item_id)
    items = list(item.routine.items)
    i = items.index(item)
    j = max(0, min(len(items) - 1, i + delta))
    items.insert(j, items.pop(i))
    for pos, it in enumerate(items):
        it.position = pos
        session.add(it)
    session.commit()


# --------------------------------------------------------------------------- sessions


def get_active_session(session: Session, user_id: int) -> WorkoutSession | None:
    return session.exec(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user_id, col(WorkoutSession.ended_at).is_(None))
        .order_by(col(WorkoutSession.started_at).desc())
    ).first()


def start_session(
    session: Session,
    user_id: int,
    routine_id: int | None = None,
    started_at: datetime | None = None,
) -> WorkoutSession:
    """Start a workout (from a routine or empty). Returns the running one if any."""
    active = get_active_session(session, user_id)
    if active is not None:
        return active
    title = "Workout"
    if routine_id:
        title = get_routine(session, user_id, routine_id).name
    ws = WorkoutSession(
        user_id=user_id,
        routine_id=routine_id,
        title=title,
        started_at=started_at or clock.now_utc(),
    )
    session.add(ws)
    session.commit()
    session.refresh(ws)
    return ws


def get_session_(session: Session, user_id: int, session_id: int) -> WorkoutSession:
    ws = session.exec(
        select(WorkoutSession).where(
            WorkoutSession.id == session_id, WorkoutSession.user_id == user_id
        )
    ).first()
    if ws is None:
        raise NotFound("Workout", session_id)
    return ws


def finish_session(
    session: Session, user_id: int, session_id: int, notes: str | None = None
) -> WorkoutSession:
    ws = get_session_(session, user_id, session_id)
    if ws.ended_at is None:
        now = clock.now_utc()
        last_set = max((s.created_at for s in ws.sets), default=None)
        # A session left open for hours ends at its last set, not when you remembered it.
        if last_set is not None and now - last_set > timedelta(minutes=30):
            ws.ended_at = max(last_set, ws.started_at)
        else:
            ws.ended_at = now
    if notes is not None:
        ws.notes = notes or None
    session.add(ws)
    session.commit()
    session.refresh(ws)
    return ws


def delete_session(session: Session, user_id: int, session_id: int) -> None:
    session.delete(get_session_(session, user_id, session_id))
    session.commit()


def list_sessions(session: Session, user_id: int, limit: int = 30) -> list[WorkoutSession]:
    return list(
        session.exec(
            select(WorkoutSession)
            .where(WorkoutSession.user_id == user_id)
            .order_by(col(WorkoutSession.started_at).desc())
            .limit(limit)
        )
    )


def log_set(session: Session, user_id: int, session_id: int, data: SetIn) -> WorkoutSet:
    ws = get_session_(session, user_id, session_id)
    get_exercise(session, user_id, data.exercise_id)
    index = max((s.set_index for s in ws.sets), default=-1) + 1
    s = WorkoutSet(user_id=user_id, session_id=ws.id, set_index=index, **data.model_dump())
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def get_set(session: Session, user_id: int, set_id: int) -> WorkoutSet:
    s = session.exec(
        select(WorkoutSet).where(WorkoutSet.id == set_id, WorkoutSet.user_id == user_id)
    ).first()
    if s is None:
        raise NotFound("Set", set_id)
    return s


def update_set(session: Session, user_id: int, set_id: int, data: SetUpdate) -> WorkoutSet:
    s = get_set(session, user_id, set_id)
    for key, value in data.model_dump().items():
        setattr(s, key, value)
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def delete_set(session: Session, user_id: int, set_id: int) -> WorkoutSet:
    s = get_set(session, user_id, set_id)
    session.delete(s)
    session.commit()
    return s


def _previous_sets(
    session: Session, user_id: int, exercise_id: int, before: datetime
) -> list[WorkoutSet]:
    """Work sets of the most recent earlier session that included this exercise."""
    prev_session_id = session.exec(
        select(WorkoutSet.session_id)
        .join(WorkoutSession)
        .where(
            WorkoutSet.user_id == user_id,
            WorkoutSet.exercise_id == exercise_id,
            WorkoutSession.started_at < before,
        )
        .order_by(col(WorkoutSession.started_at).desc())
        .limit(1)
    ).first()
    if prev_session_id is None:
        return []
    return list(
        session.exec(
            select(WorkoutSet)
            .where(
                WorkoutSet.session_id == prev_session_id,
                WorkoutSet.exercise_id == exercise_id,
                col(WorkoutSet.is_warmup).is_(False),
            )
            .order_by(col(WorkoutSet.set_index))
        ).unique()
    )


def best_e1rm(
    session: Session, user_id: int, exercise_id: int, since: datetime | None = None
) -> float | None:
    stmt = select(WorkoutSet.weight_kg, WorkoutSet.reps).where(
        WorkoutSet.user_id == user_id,
        WorkoutSet.exercise_id == exercise_id,
        col(WorkoutSet.is_warmup).is_(False),
    )
    if since:
        stmt = stmt.join(WorkoutSession).where(WorkoutSession.started_at >= since)
    values = [v for w, r in session.exec(stmt) if (v := e1rm(w, r)) is not None]
    return max(values, default=None)


def session_blocks(session: Session, user_id: int, ws: WorkoutSession) -> list[ExerciseBlock]:
    """Exercises of a session in order: routine plan first, then ad-hoc additions."""
    blocks: dict[int, ExerciseBlock] = {}
    if ws.routine_id:
        try:
            routine = get_routine(session, user_id, ws.routine_id)
        except NotFound:
            routine = None
        for item in routine.items if routine else []:
            blocks[item.exercise_id] = ExerciseBlock(
                exercise=item.exercise,
                target_sets=item.target_sets,
                rep_min=item.rep_min,
                rep_max=item.rep_max,
            )
    for s in ws.sets:
        block = blocks.setdefault(s.exercise_id, ExerciseBlock(exercise=s.exercise))
        block.sets.append(s)
    for ex_id, block in blocks.items():
        block.last_time = _previous_sets(session, user_id, ex_id, ws.started_at)
        block.best_e1rm = best_e1rm(session, user_id, ex_id)
        block.suggestion = _suggest(block)
    return list(blocks.values())


def exercise_block(
    session: Session, user_id: int, ws: WorkoutSession, exercise_id: int
) -> ExerciseBlock:
    """The block for one exercise in a session (an empty one if nothing is planned/logged)."""
    for block in session_blocks(session, user_id, ws):
        if block.exercise.id == exercise_id:
            return block
    block = ExerciseBlock(exercise=get_exercise(session, user_id, exercise_id))
    block.last_time = _previous_sets(session, user_id, exercise_id, ws.started_at)
    block.best_e1rm = best_e1rm(session, user_id, exercise_id)
    block.suggestion = _suggest(block)
    return block


def _suggest(block: ExerciseBlock) -> tuple[float, int] | None:
    """Prefill: repeat the last set done now, else the matching set from last time."""
    if block.sets:
        last = block.sets[-1]
        return last.weight_kg, last.reps
    if block.last_time:
        first = block.last_time[0]
        reps = first.reps
        # Hit the top of the range last time? Suggest a small load increase.
        if block.rep_max and all(s.reps >= block.rep_max for s in block.last_time):
            return first.weight_kg + 2.5, block.rep_min or reps
        return first.weight_kg, reps
    if block.rep_min:
        return 0.0, block.rep_min
    return None


def is_pr(session: Session, user_id: int, s: WorkoutSet) -> bool:
    """True when this set's e1RM beats every set of the exercise from earlier sessions.

    The first time an exercise is ever logged is not a record (there is nothing to beat).
    """
    value = e1rm(s.weight_kg, s.reps)
    if value is None or s.is_warmup:
        return False
    started = s.session.started_at
    earlier = session.exec(
        select(WorkoutSet.weight_kg, WorkoutSet.reps)
        .join(WorkoutSession)
        .where(
            WorkoutSet.user_id == user_id,
            WorkoutSet.exercise_id == s.exercise_id,
            WorkoutSession.started_at < started,
            col(WorkoutSet.is_warmup).is_(False),
        )
    ).all()
    previous = [v for w, r in earlier if (v := e1rm(w, r)) is not None]
    if not previous or value <= max(previous):
        return False
    # Only the best set of this session counts, so one PR session flags once per weight.
    same_session = [
        e1rm(o.weight_kg, o.reps) or 0
        for o in s.session.sets
        if o.exercise_id == s.exercise_id and o.id != s.id and not o.is_warmup
    ]
    return value > max(same_session, default=0)


# --------------------------------------------------------------------------- progress


def summarize(session: Session, user_id: int, ws: WorkoutSession) -> WorkoutSummary:
    work = [s for s in ws.sets if not s.is_warmup]
    volume = sum(s.volume for s in work)
    duration = None
    end = ws.ended_at or (max((s.created_at for s in ws.sets), default=None))
    if end:
        duration = max(0.0, (end - ws.started_at).total_seconds() / 60)
    prev_stmt = select(WorkoutSession).where(
        WorkoutSession.user_id == user_id,
        WorkoutSession.started_at < ws.started_at,
        WorkoutSession.id != ws.id,
    )
    if ws.routine_id:
        prev_stmt = prev_stmt.where(WorkoutSession.routine_id == ws.routine_id)
    prev = session.exec(prev_stmt.order_by(col(WorkoutSession.started_at).desc())).first()
    delta = None
    if prev is not None:
        prev_volume = sum(s.volume for s in prev.sets if not s.is_warmup)
        if prev_volume > 0:
            delta = (volume - prev_volume) / prev_volume * 100
    return WorkoutSummary(ws, ws.title, duration, len(work), volume, delta)


def last_workout(session: Session, user_id: int) -> WorkoutSummary | None:
    ws = session.exec(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user_id)
        .order_by(col(WorkoutSession.started_at).desc())
    ).first()
    return summarize(session, user_id, ws) if ws else None


def key_lift_progress(session: Session, user_id: int, weeks: int = 8) -> list[LiftProgress]:
    """Per key lift: best e1RM per session over the window, latest value and change."""
    since = clock.now_utc() - timedelta(weeks=weeks)
    out: list[LiftProgress] = []
    for ex in list_exercises(session, user_id):
        if not ex.is_key_lift:
            continue
        rows = session.exec(
            select(WorkoutSession.started_at, WorkoutSet.weight_kg, WorkoutSet.reps)
            .join(WorkoutSession)
            .where(
                WorkoutSet.user_id == user_id,
                WorkoutSet.exercise_id == ex.id,
                col(WorkoutSet.is_warmup).is_(False),
                WorkoutSession.started_at >= since,
            )
            .order_by(col(WorkoutSession.started_at))
        ).all()
        per_session: dict[datetime, tuple[float, float, int]] = {}
        for started, w, r in rows:
            v = e1rm(w, r)
            if v is not None and (started not in per_session or v > per_session[started][0]):
                per_session[started] = (v, w, r)
        if not per_session:
            continue
        series = [round(v[0], 1) for v in per_session.values()]
        best = max(per_session.values(), key=lambda v: v[0])
        latest = series[-1]
        delta = round(latest - series[0], 1) if len(series) > 1 else None
        out.append(
            LiftProgress(ex.id, ex.name, latest, delta, series, f"{best[1]:g} × {best[2]}")  # type: ignore[arg-type]
        )
    return out


def recent_prs(session: Session, user_id: int, days: int = 7) -> list[PersonalRecord]:
    """Sets in the last `days` that set a new all-time e1RM for their exercise."""
    since = clock.now_utc() - timedelta(days=days)
    recent = (
        session.exec(
            select(WorkoutSet)
            .where(
                WorkoutSet.user_id == user_id,
                WorkoutSet.created_at >= since,
                col(WorkoutSet.is_warmup).is_(False),
            )
            .order_by(col(WorkoutSet.created_at))
        )
        .unique()
        .all()
    )
    best: dict[int, PersonalRecord] = {}
    for s in recent:
        if is_pr(session, user_id, s):
            value = e1rm(s.weight_kg, s.reps) or 0
            if s.exercise_id not in best or value > best[s.exercise_id].e1rm:
                best[s.exercise_id] = PersonalRecord(
                    s.exercise.name, round(value, 1), s.weight_kg, s.reps, s.created_at
                )
    return sorted(best.values(), key=lambda p: p.at, reverse=True)


def sessions_between(session: Session, user_id: int, since: datetime) -> int:
    return len(
        session.exec(
            select(WorkoutSession.id).where(
                WorkoutSession.user_id == user_id, WorkoutSession.started_at >= since
            )
        ).all()
    )


def exercise_history(
    session: Session, user_id: int, exercise_id: int, limit: int = 20
) -> list[tuple[WorkoutSession, list[WorkoutSet], float | None]]:
    """Recent sessions containing the exercise: (session, work sets, best e1RM)."""
    get_exercise(session, user_id, exercise_id)
    rows = (
        session.exec(
            select(WorkoutSet)
            .join(WorkoutSession)
            .where(WorkoutSet.user_id == user_id, WorkoutSet.exercise_id == exercise_id)
            .order_by(col(WorkoutSession.started_at).desc(), col(WorkoutSet.set_index))
        )
        .unique()
        .all()
    )
    grouped: dict[int, list[WorkoutSet]] = defaultdict(list)
    order: list[int] = []
    for s in rows:
        if s.session_id not in grouped:
            order.append(s.session_id)
        grouped[s.session_id].append(s)
    out = []
    for sid in order[:limit]:
        sets = grouped[sid]
        values = [v for s in sets if not s.is_warmup and (v := e1rm(s.weight_kg, s.reps))]
        out.append((sets[0].session, sets, max(values, default=None)))
    return out
