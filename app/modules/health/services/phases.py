"""Time-boxed diet phases: a PSMF block followed by a diet break at maintenance."""

from datetime import date, timedelta

from sqlmodel import Session, col, select

from app.core import clock
from app.core.errors import DomainError
from app.modules.health.models import DietPhase, PhaseKind
from app.modules.health.schemas import PsmfPlanIn

GLYCOGEN_SETTLE_DAYS = 14  # scale composition is unreliable this long after carbs drop


def current_phase(session: Session, user_id: int, day: date | None = None) -> DietPhase | None:
    day = day or clock.today()
    return session.exec(
        select(DietPhase).where(
            DietPhase.user_id == user_id, DietPhase.start_date <= day, DietPhase.end_date >= day
        )
    ).first()


def upcoming_or_active(session: Session, user_id: int) -> list[DietPhase]:
    return list(
        session.exec(
            select(DietPhase)
            .where(DietPhase.user_id == user_id, DietPhase.end_date >= clock.today())
            .order_by(col(DietPhase.start_date))
        )
    )


def history(session: Session, user_id: int, limit: int = 20) -> list[DietPhase]:
    return list(
        session.exec(
            select(DietPhase)
            .where(DietPhase.user_id == user_id)
            .order_by(col(DietPhase.start_date).desc())
            .limit(limit)
        )
    )


def plan_psmf(session: Session, user_id: int, data: PsmfPlanIn) -> tuple[DietPhase, DietPhase]:
    today = clock.today()
    if data.start_date < today:
        raise DomainError("A PSMF block can start today at the earliest.")
    if data.start_date > today + timedelta(days=90):
        raise DomainError("Plan at most 90 days ahead.")
    if upcoming_or_active(session, user_id):
        raise DomainError("You already have a planned or running PSMF / diet break.")
    end = data.start_date + timedelta(weeks=data.weeks) - timedelta(days=1)
    psmf = DietPhase(user_id=user_id, kind=PhaseKind.psmf, start_date=data.start_date, end_date=end)
    session.add(psmf)
    session.flush()
    brk = DietPhase(
        user_id=user_id,
        kind=PhaseKind.diet_break,
        start_date=end + timedelta(days=1),
        end_date=end + timedelta(weeks=data.break_weeks),
        parent_id=psmf.id,
    )
    session.add(brk)
    session.commit()
    session.refresh(psmf)
    session.refresh(brk)
    return psmf, brk


def stop_psmf(session: Session, user_id: int) -> DietPhase | None:
    """End a running PSMF today (diet break starts now) or cancel a planned one.

    Returns the diet break that now applies, or None when the plan was cancelled.
    """
    today = clock.today()
    phases = upcoming_or_active(session, user_id)
    psmf = next((p for p in phases if p.kind == PhaseKind.psmf), None)
    if psmf is None:
        raise DomainError("No PSMF block to stop.")
    brk = next((p for p in phases if p.parent_id == psmf.id), None)
    if psmf.start_date > today:  # not started: cancel the whole plan
        if brk:
            session.delete(brk)
            session.flush()  # child first: it references the PSMF row
        session.delete(psmf)
        session.commit()
        return None
    break_days = brk.days if brk else 14
    if psmf.start_date == today:
        if brk:
            session.delete(brk)
            session.flush()
        session.delete(psmf)
        session.commit()
        return None
    psmf.end_date = today - timedelta(days=1)
    session.add(psmf)
    if brk is None:
        brk = DietPhase(
            user_id=user_id,
            kind=PhaseKind.diet_break,
            parent_id=psmf.id,
            start_date=today,
            end_date=today,
        )
    brk.start_date = today
    brk.end_date = today + timedelta(days=break_days - 1)
    session.add(brk)
    session.commit()
    session.refresh(brk)
    return brk


def psmf_start_between(session: Session, user_id: int, after: date, upto: date) -> date | None:
    """Start date of a PSMF block that began in (after, upto], if any."""
    return session.exec(
        select(DietPhase.start_date).where(
            DietPhase.user_id == user_id,
            DietPhase.kind == PhaseKind.psmf,
            DietPhase.start_date > after,
            DietPhase.start_date <= upto,
        )
    ).first()
