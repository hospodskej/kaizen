"""Health tables (prefix health_)."""

from datetime import date, datetime
from enum import StrEnum

from sqlmodel import Field, Relationship, SQLModel

from app.core.models import created_at_field, updated_at_field, utc_field


class MealType(StrEnum):
    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"
    snack = "snack"


# --------------------------------------------------------------------------- nutrition


class Food(SQLModel, table=True):
    """A food with macros per 100 g. user_id NULL = shared library item (read-only)."""

    __tablename__ = "health_foods"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="users.id", index=True)
    name: str = Field(max_length=120, index=True)
    brand: str | None = Field(default=None, max_length=80)
    kcal_100g: float
    protein_100g: float
    carbs_100g: float
    fat_100g: float
    default_serving_g: float | None = None
    archived: bool = Field(default=False)
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()

    @property
    def is_library(self) -> bool:
        return self.user_id is None

    @property
    def label(self) -> str:
        return f"{self.name} ({self.brand})" if self.brand else self.name


class MealEntry(SQLModel, table=True):
    """A logged portion. Macros per 100 g are snapshotted so editing a food never
    rewrites history."""

    __tablename__ = "health_meal_entries"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    food_id: int = Field(foreign_key="health_foods.id", index=True)
    grams: float
    meal_type: MealType = Field(max_length=16)
    eaten_at: datetime = utc_field(index=True)
    note: str | None = Field(default=None, max_length=200)
    kcal_100g: float
    protein_100g: float
    carbs_100g: float
    fat_100g: float
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()

    food: Food = Relationship(sa_relationship_kwargs={"lazy": "joined"})

    @property
    def kcal(self) -> float:
        return self.grams * self.kcal_100g / 100

    @property
    def protein(self) -> float:
        return self.grams * self.protein_100g / 100

    @property
    def carbs(self) -> float:
        return self.grams * self.carbs_100g / 100

    @property
    def fat(self) -> float:
        return self.grams * self.fat_100g / 100


class NutritionTarget(SQLModel, table=True):
    """Daily targets. The target for day D is the latest row with effective_from <= D."""

    __tablename__ = "health_nutrition_targets"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    effective_from: date = Field(index=True)
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    created_at: datetime = created_at_field()


# --------------------------------------------------------------------------- training


class MuscleGroup(StrEnum):
    chest = "chest"
    back = "back"
    legs = "legs"
    shoulders = "shoulders"
    arms = "arms"
    core = "core"
    full_body = "full_body"
    cardio = "cardio"


class Exercise(SQLModel, table=True):
    __tablename__ = "health_exercises"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    name: str = Field(max_length=80)
    muscle_group: MuscleGroup = Field(default=MuscleGroup.full_body, max_length=16)
    is_key_lift: bool = Field(default=False)
    archived: bool = Field(default=False)
    notes: str | None = Field(default=None, max_length=300)
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()


class Routine(SQLModel, table=True):
    """A workout template, e.g. 'Push A'."""

    __tablename__ = "health_routines"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    name: str = Field(max_length=60)
    notes: str | None = Field(default=None, max_length=300)
    position: int = Field(default=0)
    archived: bool = Field(default=False)
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()

    items: list["RoutineItem"] = Relationship(
        back_populates="routine",
        sa_relationship_kwargs={
            "order_by": "RoutineItem.position",
            "cascade": "all, delete-orphan",
            "lazy": "selectin",
        },
    )


class RoutineItem(SQLModel, table=True):
    __tablename__ = "health_routine_items"

    id: int | None = Field(default=None, primary_key=True)
    routine_id: int = Field(foreign_key="health_routines.id", index=True, ondelete="CASCADE")
    exercise_id: int = Field(foreign_key="health_exercises.id", index=True)
    position: int = Field(default=0)
    target_sets: int = Field(default=3)
    rep_min: int = Field(default=8)
    rep_max: int = Field(default=12)

    routine: Routine = Relationship(back_populates="items")
    exercise: Exercise = Relationship(sa_relationship_kwargs={"lazy": "joined"})


class WorkoutSession(SQLModel, table=True):
    __tablename__ = "health_workout_sessions"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    routine_id: int | None = Field(
        default=None, foreign_key="health_routines.id", index=True, ondelete="SET NULL"
    )
    title: str = Field(max_length=60)
    started_at: datetime = utc_field(index=True)
    ended_at: datetime | None = utc_field(nullable=True)
    notes: str | None = Field(default=None, max_length=500)
    created_at: datetime = created_at_field()

    sets: list["WorkoutSet"] = Relationship(
        back_populates="session",
        sa_relationship_kwargs={
            "order_by": "WorkoutSet.set_index",
            "cascade": "all, delete-orphan",
            "lazy": "selectin",
        },
    )

    @property
    def is_active(self) -> bool:
        return self.ended_at is None


class WorkoutSet(SQLModel, table=True):
    __tablename__ = "health_sets"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    session_id: int = Field(
        foreign_key="health_workout_sessions.id", index=True, ondelete="CASCADE"
    )
    exercise_id: int = Field(foreign_key="health_exercises.id", index=True)
    set_index: int = Field(default=0)
    weight_kg: float
    reps: int
    rpe: float | None = None
    is_warmup: bool = Field(default=False)
    created_at: datetime = created_at_field()

    session: WorkoutSession = Relationship(back_populates="sets")
    exercise: Exercise = Relationship(sa_relationship_kwargs={"lazy": "joined"})

    @property
    def volume(self) -> float:
        return self.weight_kg * self.reps


class BodyWeight(SQLModel, table=True):
    __tablename__ = "health_body_weights"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    measured_at: datetime = utc_field(index=True)
    weight_kg: float
    # Optional body composition from a smart scale (bioimpedance).
    muscle_kg: float | None = None  # scale "muscle mass": lean soft tissue, excl. bone
    fat_pct: float | None = None
    note: str | None = Field(default=None, max_length=200)
    created_at: datetime = created_at_field()


# --------------------------------------------------------------------------- body profile


class Sex(StrEnum):
    male = "male"
    female = "female"


class Activity(StrEnum):
    """Daily activity including training (Mifflin-St Jeor multipliers)."""

    sedentary = "sedentary"  # desk job, no training
    desk_training = "desk_training"  # desk job + training 3-5x/week
    active = "active"  # on your feet + training
    very_active = "very_active"  # physical job or high training volume


class Aim(StrEnum):
    cut_aggressive = "cut_aggressive"
    cut = "cut"
    maintain = "maintain"
    bulk = "bulk"
    psmf = "psmf"  # protein-sparing modified fast: only inside a planned, time-boxed phase


class PhaseKind(StrEnum):
    psmf = "psmf"
    diet_break = "diet_break"


class BodyProfile(SQLModel, table=True):
    """Stats used to estimate energy needs and suggest daily targets (one row per user)."""

    __tablename__ = "health_profiles"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", unique=True, index=True)
    sex: Sex = Field(max_length=8)
    birth_year: int
    height_cm: float
    activity: Activity = Field(default=Activity.desk_training, max_length=16)
    aim: Aim = Field(default=Aim.maintain, max_length=16)
    created_at: datetime = created_at_field()
    updated_at: datetime = updated_at_field()


class DietPhase(SQLModel, table=True):
    """A time-boxed diet phase (dates inclusive) that overrides the profile's aim.

    A PSMF block is followed by a diet break at maintenance (parent_id = the PSMF phase).
    """

    __tablename__ = "health_diet_phases"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    kind: PhaseKind = Field(max_length=16)
    start_date: date = Field(index=True)
    end_date: date
    parent_id: int | None = Field(default=None, foreign_key="health_diet_phases.id")
    created_at: datetime = created_at_field()

    @property
    def days(self) -> int:
        return (self.end_date - self.start_date).days + 1
