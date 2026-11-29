"""Validated inputs and plain outputs for planner services (also AI tool schemas later)."""

from dataclasses import dataclass, field
from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.planner.models import Category, Goal, GoalStatus, Task


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class TaskIn(_In):
    title: str = Field(min_length=1, max_length=200, description="What needs doing")
    due_date: date | None = Field(default=None, description="Deadline (local date), optional")
    due_time: time | None = Field(default=None, description="Optional time on the due date")
    category: Category = Field(default=Category.personal, description="work, uni or personal")
    notes: str | None = Field(default=None, max_length=1000)


class GoalIn(_In):
    title: str = Field(min_length=1, max_length=120, description="e.g. 'Bench 110 kg'")
    unit: str = Field(default="", max_length=20, description="Unit label, e.g. kg")
    target_value: float = Field(ge=-1e9, le=1e9, description="Value that means done")
    start_value: float | None = Field(
        default=None, ge=-1e9, le=1e9, description="Baseline; defaults to the current value"
    )
    current_value: float | None = Field(
        default=None, ge=-1e9, le=1e9, description="Progress for manual goals"
    )
    deadline: date | None = None
    source: str = Field(
        default="manual",
        max_length=64,
        description="'manual' or a metric key such as health.body_weight",
    )
    source_ref: int | None = Field(default=None, description="e.g. exercise id for lift metrics")
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _start_differs(self) -> "GoalIn":
        if self.start_value is not None and self.start_value == self.target_value:
            raise ValueError("start and target can't be the same")
        return self


@dataclass
class Deadlines:
    overdue: list[Task] = field(default_factory=list)
    today: list[Task] = field(default_factory=list)
    upcoming: list[Task] = field(default_factory=list)


@dataclass
class TaskGroup:
    key: str
    label: str
    tasks: list[Task]


@dataclass
class GoalView:
    goal: Goal
    current: float | None
    frac: float
    days_left: int | None
    linked: bool
    source_label: str
    expected_frac: float | None  # where you "should" be by now if progress were linear
    reached: bool

    @property
    def pace(self) -> str | None:
        if self.expected_frac is None or self.goal.status != GoalStatus.active:
            return None
        if self.reached:
            return "done"
        diff = self.frac - self.expected_frac
        if diff >= 0.05:
            return "ahead"
        if diff <= -0.1:
            return "behind"
        return "on track"
