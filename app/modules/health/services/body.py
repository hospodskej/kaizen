"""Body-weight log and trend."""

from datetime import date, timedelta

from sqlmodel import Session, col, select

from app.core import clock
from app.core.errors import DomainError, NotFound
from app.modules.health.models import BodyWeight
from app.modules.health.schemas import BodyWeightIn, Composition, WeightTrend
from app.modules.health.services import phases

# Smart scales report "muscle mass" without bone; bone is roughly 4.5% of fat-free mass.
BONE_SHARE_OF_LEAN = 0.045
COMPOSITION_MAX_AGE_DAYS = 90


def log_weight(session: Session, user_id: int, data: BodyWeightIn) -> BodyWeight:
    at = data.measured_at or clock.now_utc()
    if at.tzinfo is None:
        raise DomainError("measured_at must include a time zone")
    if at > clock.now_utc() + timedelta(hours=1):
        raise DomainError("Can't log a weigh-in in the future")
    row = BodyWeight(
        user_id=user_id,
        measured_at=at,
        weight_kg=data.weight_kg,
        muscle_kg=data.muscle_kg,
        fat_pct=data.fat_pct,
        note=data.note,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def list_weights(session: Session, user_id: int, limit: int = 60) -> list[BodyWeight]:
    return list(
        session.exec(
            select(BodyWeight)
            .where(BodyWeight.user_id == user_id)
            .order_by(col(BodyWeight.measured_at).desc())
            .limit(limit)
        )
    )


def delete_weight(session: Session, user_id: int, weight_id: int) -> None:
    row = session.exec(
        select(BodyWeight).where(BodyWeight.id == weight_id, BodyWeight.user_id == user_id)
    ).first()
    if row is None:
        raise NotFound("Weigh-in", weight_id)
    session.delete(row)
    session.commit()


def daily_weights(session: Session, user_id: int, first: date, last: date) -> dict[date, float]:
    """Last weigh-in of each local day in [first, last]."""
    start, end = clock.range_bounds(first, last)
    rows = session.exec(
        select(BodyWeight)
        .where(
            BodyWeight.user_id == user_id,
            BodyWeight.measured_at >= start,
            BodyWeight.measured_at < end,
        )
        .order_by(col(BodyWeight.measured_at))
    ).all()
    return {clock.to_local(r.measured_at).date(): r.weight_kg for r in rows}


def _avg_ending(days: dict[date, float], end: date, window: int = 7) -> float | None:
    vals = [days[d] for d in (end - timedelta(days=i) for i in range(window)) if d in days]
    return sum(vals) / len(vals) if vals else None


def trend(session: Session, user_id: int, days: int = 56) -> WeightTrend:
    """Daily series with a trailing 7-day average; deltas compare those averages."""
    today = clock.today()
    first = today - timedelta(days=days - 1)
    # Load an extra 28+7 days so early averages and 28-day deltas have history.
    daily = daily_weights(session, user_id, first - timedelta(days=35), today)
    latest_row = session.exec(
        select(BodyWeight)
        .where(BodyWeight.user_id == user_id)
        .order_by(col(BodyWeight.measured_at).desc())
    ).first()
    labels, values, avg_series = [], [], []
    for i in range(days):
        d = first + timedelta(days=i)
        labels.append(d.strftime("%d.%m"))
        values.append(daily.get(d))
        a = _avg_ending(daily, d)
        avg_series.append(round(a, 2) if a is not None else None)
    avg_now = _avg_ending(daily, today)

    def delta(back: int) -> float | None:
        then = _avg_ending(daily, today - timedelta(days=back))
        return round(avg_now - then, 2) if avg_now is not None and then is not None else None

    return WeightTrend(
        latest=latest_row.weight_kg if latest_row else None,
        latest_at=latest_row.measured_at if latest_row else None,
        avg7=round(avg_now, 2) if avg_now is not None else None,
        delta_7d=delta(7),
        delta_28d=delta(28),
        labels=labels,
        values=values,
        avg_series=avg_series,
    )


def lean_mass(weight_kg: float, muscle_kg: float | None, fat_pct: float | None) -> float | None:
    """Fat-free mass: from body fat % if known, else from scale muscle mass plus bone."""
    if fat_pct is not None:
        return weight_kg * (1 - fat_pct / 100)
    if muscle_kg is not None:
        return muscle_kg / (1 - BONE_SHARE_OF_LEAN)
    return None


def composition(session: Session, user_id: int) -> Composition | None:
    """Most recent weigh-in with composition data (within 90 days)."""
    since = clock.now_utc() - timedelta(days=COMPOSITION_MAX_AGE_DAYS)
    rows = session.exec(
        select(BodyWeight)
        .where(
            BodyWeight.user_id == user_id,
            BodyWeight.measured_at >= since,
            (col(BodyWeight.muscle_kg).is_not(None)) | (col(BodyWeight.fat_pct).is_not(None)),
        )
        .order_by(col(BodyWeight.measured_at).desc())
    ).all()
    if not rows:
        return None
    r = rows[0]
    lean = lean_mass(r.weight_kg, r.muscle_kg, r.fat_pct)
    assert lean is not None
    delta = None
    reliable = True
    if r.muscle_kg is not None:
        cutoff = r.measured_at - timedelta(days=21)
        older = [o for o in rows if o.muscle_kg is not None and o.measured_at <= cutoff]
        if older:
            delta = round(r.muscle_kg - older[0].muscle_kg, 1)
            # A PSMF start between the readings means the scale is comparing glycogen-full
            # and glycogen-depleted states: that drop is water, not muscle.
            reliable = (
                phases.psmf_start_between(
                    session,
                    user_id,
                    clock.to_local(older[0].measured_at).date(),
                    clock.to_local(r.measured_at).date(),
                )
                is None
            )
    return Composition(
        at=r.measured_at,
        weight_kg=r.weight_kg,
        muscle_kg=r.muscle_kg,
        fat_pct=r.fat_pct if r.fat_pct is not None else round((1 - lean / r.weight_kg) * 100, 1),
        lean_kg=round(lean, 1),
        fat_kg=round(r.weight_kg - lean, 1),
        muscle_delta_28d=delta,
        muscle_delta_reliable=reliable,
    )
