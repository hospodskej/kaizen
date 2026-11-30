"""Plain data shapes the HUD templates render. Filled by dashboard.read (or sample data)."""

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Targets:
    kcal: float
    protein: float
    carbs: float
    fat: float


@dataclass
class FuelVM:
    kcal: float
    protein: float
    carbs: float
    fat: float
    target: Targets
    entries: int
    avg7_kcal: float | None
    kcal_vs_avg7: float | None  # 7-day average minus target
    avg7_protein: float | None = None
    has_target: bool = True


@dataclass
class WorkoutVM:
    title: str
    ago: str
    duration_min: float | None
    sets: int
    volume_kg: float
    volume_delta_pct: float | None
    session_id: int | None = None
    live: bool = False


@dataclass
class LiftVM:
    name: str
    e1rm: float
    delta: float | None
    series: list[float]


@dataclass
class DeadlineVM:
    title: str
    due: date
    category: str
    days: int
    task_id: int | None = None

    @property
    def overdue(self) -> bool:
        return self.days < 0


@dataclass
class DeadlinesVM:
    overdue: list[DeadlineVM] = field(default_factory=list)
    upcoming: list[DeadlineVM] = field(default_factory=list)


@dataclass
class GoalVM:
    title: str
    current: float | None
    target: float
    unit: str
    frac: float
    days_left: int | None
    linked: bool
    source_label: str = ""
    pace: str | None = None
    goal_id: int | None = None


@dataclass
class WeightVM:
    latest: float | None
    delta_7d: float | None
    delta_28d: float | None
    avg7: float | None
    labels: list[str] = field(default_factory=list)
    values: list[float | None] = field(default_factory=list)
    avg_series: list[float | None] = field(default_factory=list)
    muscle_kg: float | None = None
    muscle_delta: float | None = None
    fat_pct: float | None = None


@dataclass
class BriefLine:
    text: str
    tone: str = "info"  # info | ok | warn | alert
    strong: str = ""  # emphasised fragment appended after text


@dataclass
class BriefingVM:
    greeting: str
    lines: list[BriefLine]
    alert: bool = False


@dataclass
class HudVM:
    briefing: BriefingVM
    fuel: FuelVM
    workout: WorkoutVM | None
    lifts: list[LiftVM]
    deadlines: DeadlinesVM
    goals: list[GoalVM]
    weight: WeightVM
