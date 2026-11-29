"""Planner tables (prefix planner_)."""

from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.core.models import created_at_field, updated_at_field, utc_field


class Category(StrEnum):
    work = "work"
    uni = "uni"
    personal = "personal"


class GoalStatus(StrEnum):
    active = "active"
    achieved = "achieved"
    paused = "paused"
    abandoned = "abandoned"


class Task(SQLModel, table=True):
    """A to-do with an optional deadline. external_* identify synced items (Phase 2)."""

    __tablename__ = "planner_tasks"
    __table_args__ = (
        UniqueConstraint("user_id", "external_source", "external_id", name="uq_task_external"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    title: str = Field(max_length=200)
    due_date: date | None = Field(default=None, index=True)
    due_time: time | None = None
    category: Category = Field(default=Category.personal, max_length=16)
    done: bool = Field(default=False, index=True)
    done_at: datetime | None = utc_field(nullable=True)
    notes: str | None = Field(default=None, max_length=1000)
    external_source: str | None = Field(default=None, max_length=32)
    external_id: str | None = Field(default=None, max_length=255)
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()


class Goal(SQLModel, table=True):
    """A measurable goal. source='manual' uses current_value; otherwise a metric key."""

    __tablename__ = "planner_goals"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    title: str = Field(max_length=120)
    unit: str = Field(default="", max_length=20)
    start_value: float
    target_value: float
    current_value: float | None = None
    deadline: date | None = None
    status: GoalStatus = Field(default=GoalStatus.active, max_length=16, index=True)
    source: str = Field(default="manual", max_length=64)
    source_ref: int | None = None
    notes: str | None = Field(default=None, max_length=500)
    achieved_at: datetime | None = utc_field(nullable=True)
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()
