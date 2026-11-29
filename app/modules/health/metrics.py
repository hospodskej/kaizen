"""Metrics the health module offers to other modules (e.g. linked goals)."""

from datetime import timedelta

from sqlmodel import Session

from app.core import clock, metrics
from app.modules.health.services import body, nutrition, training


def _exercise_options(session: Session, user_id: int) -> list[tuple[int, str]]:
    return [(e.id, e.name) for e in training.list_exercises(session, user_id)]  # type: ignore[misc]


def _lift_e1rm(session: Session, user_id: int, ref: int | None) -> float | None:
    if ref is None:
        return None
    since = clock.now_utc() - timedelta(days=90)
    v = training.best_e1rm(session, user_id, ref, since=since)
    return round(v, 1) if v is not None else None


def _lift_top(session: Session, user_id: int, ref: int | None) -> float | None:
    if ref is None:
        return None
    since = clock.now_utc() - timedelta(days=90)
    tops = [
        s.weight_kg
        for ws in training.list_sessions(session, user_id, limit=200)
        if ws.started_at >= since
        for s in ws.sets
        if s.exercise_id == ref and not s.is_warmup
    ]
    return max(tops, default=None)


def _body_weight(session: Session, user_id: int, _ref: int | None) -> float | None:
    return body.trend(session, user_id, days=7).avg7


def _avg(attr: str):
    def read(session: Session, user_id: int, _ref: int | None) -> float | None:
        res = nutrition.average_daily(session, user_id, clock.today(), 7)
        return round(getattr(res[0], attr), 1) if res else None

    return read


def _workouts_7d(session: Session, user_id: int, _ref: int | None) -> float | None:
    return float(training.sessions_between(session, user_id, clock.now_utc() - timedelta(days=7)))


def register() -> None:
    metrics.register(
        metrics.MetricProvider(
            "health.lift_e1rm",
            "Lift e1RM (90 d best)",
            "kg",
            _lift_e1rm,
            ref_label="Exercise",
            ref_options=_exercise_options,
            description="Best estimated one-rep max of an exercise in the last 90 days",
        )
    )
    metrics.register(
        metrics.MetricProvider(
            "health.lift_top_set",
            "Lift top weight (90 d)",
            "kg",
            _lift_top,
            ref_label="Exercise",
            ref_options=_exercise_options,
        )
    )
    metrics.register(
        metrics.MetricProvider(
            "health.body_weight",
            "Body weight (7 d avg)",
            "kg",
            _body_weight,
            higher_is_better=False,
        )
    )
    metrics.register(
        metrics.MetricProvider("health.protein_avg7", "Protein (7 d avg)", "g/day", _avg("protein"))
    )
    metrics.register(
        metrics.MetricProvider("health.kcal_avg7", "Calories (7 d avg)", "kcal/day", _avg("kcal"))
    )
    metrics.register(
        metrics.MetricProvider(
            "health.workouts_7d", "Workouts (last 7 d)", "sessions", _workouts_7d
        )
    )


register()
