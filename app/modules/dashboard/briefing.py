"""The assistant's spoken summary: a handful of plain-language status lines.

Rule-based today; in Phase 3 the AI assistant can write (or rewrite) these lines.
"""

from datetime import timedelta

from sqlmodel import Session

from app.core import clock
from app.modules.dashboard.viewmodels import BriefingVM, BriefLine
from app.modules.health import api as health
from app.modules.planner import api as planner

MAX_LINES = 5


def greeting(name: str) -> str:
    h = clock.now_local().hour
    part = (
        "Good morning"
        if 5 <= h < 12
        else "Good afternoon"
        if 12 <= h < 18
        else "Good evening"
        if 18 <= h < 23
        else "Burning the midnight oil"
    )
    return f"{part}, {name.title()}." if name else f"{part}."


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def build_briefing(db: Session, uid: int, name: str) -> BriefingVM:
    lines: list[BriefLine] = []
    today = clock.today()
    now = clock.now_local()

    # Deadlines first: they are the things that can actually go wrong.
    d = planner.deadlines(db, uid, days=1)
    if d.overdue:
        first = d.overdue[0]
        if len(d.overdue) == 1:
            lines.append(BriefLine("One deadline is overdue: ", "alert", first.title))
        else:
            lines.append(
                BriefLine(
                    f"{_plural(len(d.overdue), 'deadline')} overdue, oldest: ", "alert", first.title
                )
            )
    if d.today:
        extra = f" (+{len(d.today) - 1} more)" if len(d.today) > 1 else ""
        lines.append(BriefLine(f"Due today{extra}: ", "warn", d.today[0].title))
    tomorrow = [t for t in d.upcoming if t.due_date == today + timedelta(days=1)]
    if tomorrow and len(lines) < 2:
        lines.append(BriefLine("Tomorrow: ", "info", tomorrow[0].title))

    # Diet phase (PSMF / diet break)
    ph = health.phase_status(db, uid)
    if ph is not None:
        days_left = (ph.end_date - today).days
        nxt = ph.next_date.strftime("%a %d %b")
        if ph.day is None:
            if (ph.start_date - today).days <= 3:
                lines.append(
                    BriefLine(
                        f"PSMF starts {ph.start_date.strftime('%a %d %b')}: stock lean protein, "
                        "vegetables and electrolytes.",
                        "info",
                    )
                )
        elif ph.kind.value == "psmf":
            tail = (
                f" Diet break from {nxt}."
                if days_left <= 3
                else " Electrolytes: sodium, potassium, magnesium."
            )
            lines.append(BriefLine(f"PSMF day {ph.day} of {ph.total_days}.{tail}", "info"))
        else:
            lines.append(
                BriefLine(
                    f"Diet break day {ph.day} of {ph.total_days}: eat at maintenance. "
                    f"{ph.next_label} resumes {nxt}.",
                    "info",
                )
            )

    # Training
    active = health.get_active_session(db, uid)
    if active is not None:
        lines.append(BriefLine("Workout in progress: ", "info", active.title))
    prs = [p for p in health.recent_prs(db, uid, days=2)]
    if prs:
        p = prs[0]
        lines.append(
            BriefLine(
                f"New best on {p.exercise}: {p.weight_kg:g} × {p.reps}, e1RM {p.e1rm:.1f} kg.", "ok"
            )
        )
    last = health.last_workout(db, uid)
    if last is not None and active is None:
        gap = (today - clock.to_local(last.session.started_at).date()).days
        if gap >= 4:
            lines.append(BriefLine(f"Last workout was {gap} days ago.", "warn"))

    # Fuel
    s = health.day_summary(db, uid, today)
    if s.target:
        left_kcal = s.target.kcal - s.totals.kcal
        left_p = s.target.protein - s.totals.protein
        if s.entry_count == 0 and now.hour >= 11:
            lines.append(BriefLine("Nothing logged to eat yet today.", "warn"))
        elif left_kcal < -100:
            lines.append(BriefLine(f"{-left_kcal:,.0f} kcal over today's target.", "warn"))
        elif s.entry_count:
            kcal = f"{left_kcal:,.0f} kcal left" if left_kcal > 0 else "Kcal target reached"
            protein = f"{left_p:.0f} g protein to go" if left_p > 5 else "protein target hit"
            lines.append(BriefLine(f"{kcal}, {protein}.", "ok" if left_p <= 5 else "info"))

    drift = health.target_drift(db, uid)
    if drift is not None:
        lines.append(
            BriefLine(
                f"Your targets are {abs(drift):,.0f} kcal {'above' if drift < 0 else 'below'} "
                "your current estimate. Refresh them in Fuel → Profile.",
                "info",
            )
        )

    comp = health.composition(db, uid)
    if comp and comp.muscle_delta_28d is not None:
        if not comp.muscle_delta_reliable and comp.muscle_delta_28d <= -1:
            lines.append(
                BriefLine(
                    f"Scale muscle down {-comp.muscle_delta_28d:.1f} kg since before the PSMF: "
                    "that's glycogen and water, not muscle. Judge the trend from week 3 on.",
                    "info",
                )
            )
        elif comp.muscle_delta_28d <= -1.5:
            lines.append(
                BriefLine(
                    f"Muscle mass down {-comp.muscle_delta_28d:.1f} kg in 4 weeks. "
                    "Keep protein high and keep the heavy sets heavy.",
                    "warn",
                )
            )

    # Body weight trend
    w = health.weight_trend(db, uid, days=14)
    if w.delta_7d is not None and abs(w.delta_7d) >= 0.2:
        direction = "down" if w.delta_7d < 0 else "up"
        lines.append(
            BriefLine(
                f"Weight trending {direction} {abs(w.delta_7d):.1f} kg this week "
                f"(7-day avg {w.avg7:.1f}).",
                "info",
            )
        )

    # Goals: celebrate reached ones, flag the one falling behind.
    for v in planner.list_goals(db, uid):
        if v.reached:
            lines.append(BriefLine("Target reached: ", "ok", v.goal.title))
            break
    else:
        behind = [v for v in planner.list_goals(db, uid) if v.pace == "behind"]
        if behind:
            lines.append(BriefLine("Behind pace on ", "warn", behind[0].goal.title))

    if not lines:
        lines.append(BriefLine("All quiet. Nothing needs you right now.", "ok"))
    return BriefingVM(
        greeting=greeting(name),
        lines=lines[:MAX_LINES],
        alert=bool(d.overdue),
    )
