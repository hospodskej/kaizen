"""Compose the HUD view model from the public facades of other modules (read-only)."""

from datetime import timedelta
from types import SimpleNamespace

from sqlmodel import Session

from app.core import clock
from app.modules.dashboard.briefing import build_briefing
from app.modules.dashboard.viewmodels import (
    BriefingVM,
    DeadlinesVM,
    DeadlineVM,
    FuelVM,
    GoalVM,
    HudVM,
    LiftVM,
    Targets,
    WeightVM,
    WorkoutVM,
)
from app.modules.health import api as health
from app.modules.planner import api as planner
from app.security.models import User


def ago(days: int) -> str:
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{days} days ago"


def fuel(db: Session, uid: int) -> FuelVM:
    today = clock.today()
    s = health.day_summary(db, uid, today)
    t = s.target or health.Macros(2400, 150, 250, 70)
    prior = health.average_daily(db, uid, today - timedelta(days=1), 7)
    avg = prior[0] if prior else None
    return FuelVM(
        kcal=round(s.totals.kcal),
        protein=round(s.totals.protein),
        carbs=round(s.totals.carbs),
        fat=round(s.totals.fat),
        target=Targets(t.kcal, t.protein, t.carbs, t.fat),
        entries=s.entry_count,
        avg7_kcal=round(avg.kcal) if avg else None,
        kcal_vs_avg7=round(avg.kcal - t.kcal) if avg else None,
        avg7_protein=round(avg.protein) if avg else None,
        has_target=s.target is not None,
    )


def workout(db: Session, uid: int) -> WorkoutVM | None:
    w = health.last_workout(db, uid)
    if w is None:
        return None
    days = (clock.today() - clock.to_local(w.session.started_at).date()).days
    label = "in progress" if w.session.ended_at is None else ago(days)
    return WorkoutVM(
        w.title,
        label,
        w.duration_min,
        w.sets,
        w.volume_kg,
        w.volume_delta_pct,
        session_id=w.session.id,
        live=w.session.ended_at is None,
    )


def lifts(db: Session, uid: int) -> list[LiftVM]:
    return [LiftVM(p.name, p.e1rm, p.delta, p.series) for p in health.key_lift_progress(db, uid)][
        :5
    ]


def deadlines(db: Session, uid: int) -> DeadlinesVM:
    today = clock.today()
    d = planner.deadlines(db, uid, days=7)

    def vm(t) -> DeadlineVM:
        return DeadlineVM(
            t.title, t.due_date, t.category.value, (t.due_date - today).days, task_id=t.id
        )

    return DeadlinesVM(
        overdue=[vm(t) for t in d.overdue], upcoming=[vm(t) for t in d.today + d.upcoming]
    )


def goals(db: Session, uid: int) -> list[GoalVM]:
    return [
        GoalVM(
            v.goal.title,
            v.current,
            v.goal.target_value,
            v.goal.unit,
            v.frac,
            v.days_left,
            v.linked,
            v.source_label,
            pace=v.pace,
            goal_id=v.goal.id,
        )
        for v in planner.list_goals(db, uid)
    ][:6]


def weight(db: Session, uid: int) -> WeightVM:
    t = health.weight_trend(db, uid, days=56)
    c = health.composition(db, uid)
    return WeightVM(
        t.latest,
        t.delta_7d,
        t.delta_28d,
        t.avg7,
        t.labels,
        t.values,
        t.avg_series,
        muscle_kg=c.muscle_kg if c else None,
        muscle_delta=c.muscle_delta_28d if c else None,
        fat_pct=c.fat_pct if c else None,
    )


def briefing(db: Session, uid: int) -> BriefingVM:
    user = db.get(User, uid)
    return build_briefing(db, uid, user.username if user else "")


# Panels that can be re-rendered on their own (live refresh, wall display).
PANELS = {
    "fuel": ("dashboard/panels/fuel.html", lambda db, uid: {"fuel": fuel(db, uid)}),
    "train": (
        "dashboard/panels/training.html",
        lambda db, uid: {"workout": workout(db, uid), "lifts": lifts(db, uid)},
    ),
    "deadlines": (
        "dashboard/panels/deadlines.html",
        lambda db, uid: {"deadlines": deadlines(db, uid)},
    ),
    "goals": ("dashboard/panels/goals.html", lambda db, uid: {"goals": goals(db, uid)}),
    "mass": ("dashboard/panels/mass.html", lambda db, uid: {"weight": weight(db, uid)}),
    "briefing": ("dashboard/_brief.html", lambda db, uid: {"briefing": briefing(db, uid)}),
    "readouts": ("dashboard/_readouts.html", lambda db, uid: _readouts(db, uid)),
}


def _readouts(db: Session, uid: int) -> dict[str, object]:
    return {
        "fuel": fuel(db, uid),
        "deadlines": deadlines(db, uid),
        "workout": workout(db, uid),
        "lifts": lifts(db, uid),
        "weight": weight(db, uid),
        "phase": health.phase_status(db, uid),
    }


def home(db: Session, uid: int) -> SimpleNamespace:
    """What the minimal home page needs: briefing plus four compact readouts."""
    return SimpleNamespace(briefing=briefing(db, uid), **_readouts(db, uid))


def hud(db: Session, uid: int) -> HudVM:
    return HudVM(
        briefing=briefing(db, uid),
        fuel=fuel(db, uid),
        workout=workout(db, uid),
        lifts=lifts(db, uid),
        deadlines=deadlines(db, uid),
        goals=goals(db, uid),
        weight=weight(db, uid),
    )
