"""Apply a personal profile file (TOML) to an account.

Sets up body stats, targets, routines, baseline lifts, goals and tasks in one go, through
the same services as the UI. Safe to re-run: existing routines, goals, tasks and today's
weigh-in are left alone; profile and targets are updated.

See profile.example.toml for the format.
"""

import datetime as dt
import tomllib
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlmodel import Session, col, select

from app.core import clock
from app.core.errors import DomainError
from app.modules.health.models import (
    Activity,
    Aim,
    BodyWeight,
    MuscleGroup,
    Sex,
    WorkoutSession,
)
from app.modules.health.schemas import (
    BodyWeightIn,
    ExerciseIn,
    ProfileIn,
    PsmfPlanIn,
    RoutineIn,
    RoutineItemIn,
    SetIn,
    TargetsIn,
)
from app.modules.health.services import body, nutrition, training
from app.modules.health.services import profile as profile_svc
from app.modules.planner import services as planner
from app.modules.planner.models import Category, Goal, Task
from app.modules.planner.schemas import GoalIn, TaskIn
from app.security.models import User

BASELINE_TITLE = "Baseline"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AccountSpec(_M):
    username: str = Field(min_length=1, max_length=64)
    timezone: str | None = None


class BodySpec(_M):
    sex: Sex
    birth_year: int = Field(ge=1900, le=2100)
    height_cm: float = Field(ge=100, le=250)
    weight_kg: float | None = Field(default=None, ge=20, le=400)
    muscle_kg: float | None = Field(default=None, ge=10, le=200)
    fat_pct: float | None = Field(default=None, ge=2, le=75)
    activity: Activity = Activity.desk_training
    aim: Aim = Aim.maintain


class TargetsSpec(_M):
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float


class ExerciseSpec(_M):
    name: str
    sets: int = Field(default=3, ge=1, le=20)
    reps: str = Field(default="8-12", pattern=r"^\d{1,3}(-\d{1,3})?$")
    muscle_group: MuscleGroup | None = None

    def rep_range(self) -> tuple[int, int]:
        lo, _, hi = self.reps.partition("-")
        return int(lo), int(hi or lo)


class RoutineSpec(_M):
    name: str
    exercises: list[ExerciseSpec] = Field(default_factory=list)


class BaselineSpec(_M):
    exercise: str
    weight_kg: float = Field(ge=0, le=1000)
    reps: int = Field(ge=1, le=200)


class TrainingSpec(_M):
    key_lifts: list[str] = Field(default_factory=list)
    routines: list[RoutineSpec] = Field(default_factory=list)
    baseline: list[BaselineSpec] = Field(default_factory=list)


class GoalSpec(_M):
    title: str
    target: float
    tracks: Literal[
        "manual",
        "body_weight",
        "lift_e1rm",
        "lift_top_set",
        "protein_avg7",
        "kcal_avg7",
        "workouts_7d",
    ] = "manual"
    exercise: str | None = None
    start: float | None = None
    current: float | None = None
    unit: str = ""
    deadline: date | None = None


class TaskSpec(_M):
    title: str
    due: date | None = None
    time: dt.time | None = None
    category: Category = Category.personal


class PsmfSpec(_M):
    start: date
    weeks: int = Field(default=8, ge=2, le=12)
    break_weeks: int = Field(default=2, ge=1, le=4)


class ProfileFile(_M):
    account: AccountSpec
    psmf: PsmfSpec | None = None
    body: BodySpec | None = None
    targets: TargetsSpec | None = None
    training: TrainingSpec = Field(default_factory=TrainingSpec)
    goals: list[GoalSpec] = Field(default_factory=list)
    tasks: list[TaskSpec] = Field(default_factory=list)


def load_file(path: Path) -> ProfileFile:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise DomainError(f"{path}: not valid TOML ({exc})") from exc
    try:
        return ProfileFile.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise DomainError(f"{path}: {where}: {first['msg']}") from exc


def read_timezone(path: Path) -> str | None:
    """Time zone from a profile file, without validating the rest (used when creating .env)."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8")).get("account", {}).get("timezone")
    except (OSError, tomllib.TOMLDecodeError):
        return None


def _exercise(session: Session, uid: int, name: str, group: MuscleGroup | None = None):
    ex = training.find_exercise(session, uid, name)
    if ex is not None and ex.name.lower() == name.strip().lower():
        return ex
    return training.create_exercise(
        session, uid, ExerciseIn(name=name, muscle_group=group or MuscleGroup.full_body)
    )


def apply(session: Session, user: User, spec: ProfileFile) -> list[str]:
    """Apply the profile; returns human-readable lines describing what changed."""
    uid: int = user.id  # type: ignore[assignment]
    out: list[str] = []

    if spec.body:
        b = spec.body
        profile_svc.save_profile(
            session,
            uid,
            ProfileIn(
                sex=b.sex,
                birth_year=b.birth_year,
                height_cm=b.height_cm,
                activity=b.activity,
                aim=b.aim,
            ),
        )
        out.append(
            f"Profile: {b.sex.value}, born {b.birth_year}, {b.height_cm:g} cm, "
            f"{b.activity.value}, aim {b.aim.value}."
        )
        if b.weight_kg is not None:
            start, end = clock.day_bounds(clock.today())
            logged_today = session.exec(
                select(BodyWeight.id).where(
                    BodyWeight.user_id == uid,
                    BodyWeight.measured_at >= start,
                    BodyWeight.measured_at < end,
                )
            ).first()
            if not logged_today:
                body.log_weight(
                    session,
                    uid,
                    BodyWeightIn(weight_kg=b.weight_kg, muscle_kg=b.muscle_kg, fat_pct=b.fat_pct),
                )
                extra = f", muscle {b.muscle_kg:g} kg" if b.muscle_kg else ""
                extra += f", fat {b.fat_pct:g}%" if b.fat_pct else ""
                out.append(f"Weigh-in: {b.weight_kg:g} kg{extra}.")

    if spec.targets:
        t = spec.targets
        nutrition.set_targets(
            session,
            uid,
            TargetsIn(kcal=t.kcal, protein_g=t.protein_g, carbs_g=t.carbs_g, fat_g=t.fat_g),
        )
        out.append(
            f"Targets (from file): {t.kcal:g} kcal · P {t.protein_g:g} · "
            f"C {t.carbs_g:g} · F {t.fat_g:g}."
        )
    elif spec.body:
        try:
            est = profile_svc.apply_suggested_targets(session, uid)
            out.append(
                f"Targets (suggested): {est.target_kcal:,.0f} kcal · P {est.protein_g:.0f} · "
                f"C {est.carbs_g:.0f} · F {est.fat_g:.0f}  "
                f"[{est.formula} BMR {est.bmr:,.0f}, maintenance {est.tdee:,.0f}, "
                f"≈ {est.weekly_change_kg:+.1f} kg/week]"
            )
        except DomainError as exc:
            out.append(f"Targets: skipped ({exc.message})")

    if spec.psmf:
        from app.modules.health.services import phases

        if phases.upcoming_or_active(session, uid):
            out.append("PSMF: a block is already planned or running, left as is.")
        else:
            try:
                st = profile_svc.plan_psmf(
                    session,
                    uid,
                    PsmfPlanIn(
                        start_date=spec.psmf.start,
                        weeks=spec.psmf.weeks,
                        break_weeks=spec.psmf.break_weeks,
                    ),
                )
                out.append(
                    f"PSMF: {st.start_date.isoformat()} → {st.end_date.isoformat()}, "
                    f"diet break until {(st.next_date).isoformat()}+."
                )
            except DomainError as exc:
                out.append(f"PSMF: skipped ({exc.message})")

    # Training
    tr = spec.training
    training.ensure_starter_exercises(session, uid)
    if tr.key_lifts:
        # The listed lifts become exactly the HUD's key lifts.
        wanted = {_exercise(session, uid, name).id for name in tr.key_lifts}
        for ex in training.list_exercises(session, uid):
            if ex.is_key_lift != (ex.id in wanted):
                training.update_exercise(
                    session,
                    uid,
                    ex.id,
                    ExerciseIn(
                        name=ex.name,
                        muscle_group=ex.muscle_group,
                        is_key_lift=ex.id in wanted,
                        notes=ex.notes,
                    ),
                )
        out.append(f"Key lifts: {', '.join(tr.key_lifts)}.")
    existing = {r.name.lower() for r in training.list_routines(session, uid)}
    for r in tr.routines:
        if r.name.lower() in existing:
            out.append(f"Routine {r.name!r}: already there, left as is.")
            continue
        items = []
        for e in r.exercises:
            lo, hi = e.rep_range()
            ex = _exercise(session, uid, e.name, e.muscle_group)
            items.append(
                RoutineItemIn(exercise_id=ex.id, target_sets=e.sets, rep_min=lo, rep_max=hi)
            )
        training.create_routine(session, uid, RoutineIn(name=r.name), items)
        out.append(f"Routine {r.name!r}: {len(items)} exercises.")
    if tr.baseline:
        has_baseline = session.exec(
            select(WorkoutSession.id).where(
                WorkoutSession.user_id == uid, WorkoutSession.title == BASELINE_TITLE
            )
        ).first()
        if has_baseline:
            out.append("Baseline lifts: already recorded.")
        else:
            with clock.preserved() as now:
                clock.freeze(now)
                ws = training.start_session(session, uid)
                ws.title = BASELINE_TITLE
                ws.notes = "Recent best sets, entered from the profile file."
                session.add(ws)
                session.commit()
                for s in tr.baseline:
                    ex = _exercise(session, uid, s.exercise)
                    training.log_set(
                        session,
                        uid,
                        ws.id,
                        SetIn(exercise_id=ex.id, weight_kg=s.weight_kg, reps=s.reps),
                    )
                training.finish_session(session, uid, ws.id)
            out.append(f"Baseline lifts: {len(tr.baseline)} sets recorded.")

    # Goals
    have = {g.lower() for g in session.exec(select(Goal.title).where(Goal.user_id == uid))}
    for g in spec.goals:
        if g.title.lower() in have:
            out.append(f"Goal {g.title!r}: already there.")
            continue
        ref = None
        if g.tracks in ("lift_e1rm", "lift_top_set"):
            if not g.exercise:
                raise DomainError(f'Goal {g.title!r} tracks a lift: add exercise = "..."')
            ref = _exercise(session, uid, g.exercise).id
        source = "manual" if g.tracks == "manual" else f"health.{g.tracks}"
        try:
            planner.create_goal(
                session,
                uid,
                GoalIn(
                    title=g.title,
                    unit=g.unit,
                    target_value=g.target,
                    start_value=g.start,
                    current_value=g.current,
                    deadline=g.deadline,
                    source=source,
                    source_ref=ref,
                ),
            )
            out.append(
                f"Goal {g.title!r}: target {g.target:g}"
                + (f" by {g.deadline.isoformat()}." if g.deadline else ".")
            )
        except DomainError as exc:
            out.append(f"Goal {g.title!r}: skipped ({exc.message})")

    # Tasks
    open_titles = {
        t.lower()
        for t in session.exec(
            select(Task.title).where(Task.user_id == uid, col(Task.done).is_(False))
        )
    }
    added = 0
    for t in spec.tasks:
        if t.title.lower() in open_titles:
            continue
        planner.create_task(
            session,
            uid,
            TaskIn(title=t.title, due_date=t.due, due_time=t.time, category=t.category),
        )
        added += 1
    if spec.tasks:
        out.append(f"Tasks: {added} added.")
    return out
