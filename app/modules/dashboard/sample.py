"""Static sample HUD used by the /design style preview."""

import math
from datetime import timedelta

from app.core import clock
from app.modules.dashboard.viewmodels import (
    BriefingVM,
    BriefLine,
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


def sample_hud() -> HudVM:
    today = clock.today()

    def dl(title: str, days: int, cat: str) -> DeadlineVM:
        return DeadlineVM(title, today + timedelta(days=days), cat, days)

    labels, values, avg = [], [], []
    window: list[float] = []
    for i in range(56):
        d = today - timedelta(days=55 - i)
        w = 84.6 - i * 0.045 + 0.35 * math.sin(i * 1.7) + 0.2 * math.cos(i * 0.6)
        labels.append(d.strftime("%d.%m"))
        skip = i % 5 == 3
        values.append(None if skip else round(w, 1))
        if not skip:
            window = [*window[-6:], w]
        avg.append(round(sum(window) / len(window), 2) if window else None)

    return HudVM(
        briefing=BriefingVM(
            greeting="Good evening, Pavel.",
            alert=True,
            lines=[
                BriefLine("One deadline is overdue: ", "alert", "Expense report Q3"),
                BriefLine("Due today: ", "warn", "Linear algebra problem set 6"),
                BriefLine("766 kcal and 39 g protein left for today.", "info"),
                BriefLine("Bench press e1RM is up 2.5 kg. New best.", "ok"),
            ],
        ),
        fuel=FuelVM(
            kcal=1684,
            protein=141,
            carbs=172,
            fat=54,
            target=Targets(2450, 180, 260, 75),
            entries=4,
            avg7_kcal=2390,
            kcal_vs_avg7=-706,
        ),
        workout=WorkoutVM("Push A", "yesterday", 68, 19, 9840, 4.2),
        lifts=[
            LiftVM("Bench press", 104.5, 2.5, [96, 97.5, 97, 99, 100.5, 101, 102, 104.5]),
            LiftVM("Back squat", 138.0, 0.0, [126, 129, 131, 133, 136, 138, 137, 138]),
            LiftVM("Deadlift", 171.0, 5.0, [158, 160, 161, 163, 166, 166, 168, 171]),
            LiftVM("Overhead press", 63.0, -1.0, [58, 59, 60, 61, 62, 64, 64, 63]),
        ],
        deadlines=DeadlinesVM(
            overdue=[dl("Expense report Q3", -2, "work")],
            upcoming=[
                dl("Linear algebra problem set 6", 0, "uni"),
                dl("Renew gym membership", 1, "personal"),
                dl("Sprint review deck", 3, "work"),
                dl("Thesis outline to supervisor", 5, "uni"),
            ],
        ),
        goals=[
            GoalVM("Bench press 110 kg e1RM", 104.5, 110, "kg", 0.72, 47, True, "Bench e1RM"),
            GoalVM("Cut to 80 kg", 82.1, 80, "kg", 0.56, 63, True, "Body weight"),
            GoalVM("Read 24 books this year", 21, 24, "books", 0.875, 32, False),
            GoalVM("Average 180 g protein", 168, 180, "g/day", 0.93, None, True, "Protein 7d"),
        ],
        weight=WeightVM(
            latest=82.1,
            delta_7d=-0.4,
            delta_28d=-1.3,
            avg7=82.3,
            labels=labels,
            values=values,
            avg_series=avg,
        ),
    )
