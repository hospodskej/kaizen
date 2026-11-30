"""Validated inputs and plain outputs for health services.

These schemas double as tool definitions for the future AI assistant, so every field has a
description and tight bounds.
"""

from dataclasses import dataclass, field
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.health.models import Activity, Aim, MealType, MuscleGroup, PhaseKind, Sex


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


# --------------------------------------------------------------------------- nutrition


class FoodIn(_In):
    name: str = Field(min_length=1, max_length=120, description="Food name, e.g. 'Chicken breast'")
    brand: str | None = Field(default=None, max_length=80, description="Optional brand")
    kcal_100g: float = Field(ge=0, le=900, description="Kilocalories per 100 g")
    protein_100g: float = Field(ge=0, le=100, description="Protein grams per 100 g")
    carbs_100g: float = Field(ge=0, le=100, description="Carbohydrate grams per 100 g")
    fat_100g: float = Field(ge=0, le=100, description="Fat grams per 100 g")
    default_serving_g: float | None = Field(
        default=None, gt=0, le=2000, description="Typical portion in grams (optional)"
    )

    @field_validator("brand")
    @classmethod
    def _blank_brand(cls, v: str | None) -> str | None:
        return v or None

    @model_validator(mode="after")
    def _macros_fit(self) -> "FoodIn":
        if self.protein_100g + self.carbs_100g + self.fat_100g > 101:
            raise ValueError("protein + carbs + fat cannot exceed 100 g per 100 g")
        return self


class MealEntryIn(_In):
    food_id: int = Field(gt=0, description="Id of the food eaten")
    grams: float = Field(gt=0, le=5000, description="Portion size in grams")
    meal_type: MealType | None = Field(
        default=None, description="breakfast/lunch/dinner/snack; inferred from time if omitted"
    )
    eaten_at: datetime | None = Field(
        default=None, description="When it was eaten (timezone-aware); defaults to now"
    )
    note: str | None = Field(default=None, max_length=200)


class MealEntryUpdate(_In):
    grams: float = Field(gt=0, le=5000)
    meal_type: MealType
    eaten_at: datetime | None = None
    note: str | None = Field(default=None, max_length=200)


class TargetsIn(_In):
    kcal: float = Field(ge=500, le=10000, description="Daily kilocalorie target")
    protein_g: float = Field(ge=0, le=600, description="Daily protein target in grams")
    carbs_g: float = Field(ge=0, le=1500, description="Daily carbohydrate target in grams")
    fat_g: float = Field(ge=0, le=500, description="Daily fat target in grams")
    effective_from: date | None = Field(
        default=None, description="First day these targets apply; defaults to today"
    )


@dataclass
class Macros:
    kcal: float = 0.0
    protein: float = 0.0
    carbs: float = 0.0
    fat: float = 0.0

    def __add__(self, other: "Macros") -> "Macros":
        return Macros(
            self.kcal + other.kcal,
            self.protein + other.protein,
            self.carbs + other.carbs,
            self.fat + other.fat,
        )


@dataclass
class MealGroup:
    meal_type: MealType
    entries: list = field(default_factory=list)
    totals: Macros = field(default_factory=Macros)


@dataclass
class DaySummary:
    day: date
    totals: Macros
    target: Macros | None
    meals: list[MealGroup]
    entry_count: int


# --------------------------------------------------------------------------- training


class ExerciseIn(_In):
    name: str = Field(min_length=1, max_length=80, description="Exercise name, e.g. 'Bench press'")
    muscle_group: MuscleGroup = Field(default=MuscleGroup.full_body)
    is_key_lift: bool = Field(default=False, description="Show progress on the HUD")
    notes: str | None = Field(default=None, max_length=300)


class RoutineIn(_In):
    name: str = Field(min_length=1, max_length=60, description="Routine name, e.g. 'Push A'")
    notes: str | None = Field(default=None, max_length=300)


class RoutineItemIn(_In):
    exercise_id: int = Field(gt=0)
    target_sets: int = Field(default=3, ge=1, le=20)
    rep_min: int = Field(default=8, ge=1, le=100)
    rep_max: int = Field(default=12, ge=1, le=100)

    @model_validator(mode="after")
    def _range(self) -> "RoutineItemIn":
        if self.rep_max < self.rep_min:
            raise ValueError("rep max must be ≥ rep min")
        return self


class SetIn(_In):
    exercise_id: int = Field(gt=0, description="Id of the exercise")
    weight_kg: float = Field(ge=0, le=1000, description="Load in kg (0 for bodyweight)")
    reps: int = Field(ge=1, le=200, description="Repetitions")
    rpe: float | None = Field(default=None, ge=1, le=10, description="Rate of perceived exertion")
    is_warmup: bool = False

    @field_validator("rpe")
    @classmethod
    def _half_steps(cls, v: float | None) -> float | None:
        if v is not None and (v * 2) % 1:
            raise ValueError("RPE goes in steps of 0.5")
        return v


class SetUpdate(_In):
    weight_kg: float = Field(ge=0, le=1000)
    reps: int = Field(ge=1, le=200)
    rpe: float | None = Field(default=None, ge=1, le=10)
    is_warmup: bool = False


class BodyWeightIn(_In):
    weight_kg: float = Field(ge=20, le=400, description="Body weight in kg")
    muscle_kg: float | None = Field(
        default=None, ge=10, le=200, description="Smart-scale muscle mass in kg (optional)"
    )
    fat_pct: float | None = Field(
        default=None, ge=2, le=75, description="Smart-scale body fat in % (optional)"
    )
    measured_at: datetime | None = Field(default=None, description="Defaults to now")
    note: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _plausible(self) -> "BodyWeightIn":
        if self.muscle_kg is not None and self.muscle_kg >= self.weight_kg:
            raise ValueError("muscle mass must be less than body weight")
        return self


@dataclass
class ExerciseBlock:
    """An exercise inside a workout session: plan, what was done, what was done last time."""

    exercise: object
    sets: list = field(default_factory=list)
    target_sets: int | None = None
    rep_min: int | None = None
    rep_max: int | None = None
    last_time: list = field(default_factory=list)
    suggestion: tuple[float, int] | None = None  # (weight, reps) to prefill
    best_e1rm: float | None = None

    @property
    def work_sets(self) -> list:
        return [s for s in self.sets if not s.is_warmup]

    @property
    def done(self) -> bool:
        return self.target_sets is not None and len(self.work_sets) >= self.target_sets


@dataclass
class WorkoutSummary:
    session: object
    title: str
    duration_min: float | None
    sets: int
    volume_kg: float
    volume_delta_pct: float | None


@dataclass
class LiftProgress:
    exercise_id: int
    name: str
    e1rm: float
    delta: float | None
    series: list[float]
    best_set: str


@dataclass
class WeightTrend:
    latest: float | None
    latest_at: datetime | None
    avg7: float | None
    delta_7d: float | None
    delta_28d: float | None
    labels: list[str] = field(default_factory=list)
    values: list[float | None] = field(default_factory=list)
    avg_series: list[float | None] = field(default_factory=list)


@dataclass
class Composition:
    """Latest smart-scale reading, with derived lean and fat mass."""

    at: datetime
    weight_kg: float
    muscle_kg: float | None
    fat_pct: float | None
    lean_kg: float  # fat-free mass (muscle + bone, or weight minus fat)
    fat_kg: float
    muscle_delta_28d: float | None = None
    # False when a carb-cutting phase began between the two readings: smart scales read
    # the water/glycogen drop as lost muscle for the first ~2 weeks.
    muscle_delta_reliable: bool = True


@dataclass
class PersonalRecord:
    exercise: str
    e1rm: float
    weight_kg: float
    reps: int
    at: datetime


# --------------------------------------------------------------------------- body profile


class ProfileIn(_In):
    sex: Sex = Field(description="Used by the BMR formula")
    birth_year: int = Field(ge=1900, le=2100, description="Year of birth")
    height_cm: float = Field(ge=100, le=250, description="Height in cm")
    activity: Activity = Field(
        default=Activity.desk_training, description="Daily activity including training"
    )
    aim: Aim = Field(default=Aim.maintain, description="cut_aggressive, cut, maintain or bulk")

    @field_validator("aim")
    @classmethod
    def _no_open_ended_psmf(cls, v: Aim) -> Aim:
        if v == Aim.psmf:
            raise ValueError("PSMF is planned as a time-boxed block, not a standing aim")
        return v


class PsmfPlanIn(_In):
    start_date: date = Field(description="First PSMF day")
    weeks: int = Field(default=8, ge=2, le=12, description="Length of the PSMF block")
    break_weeks: int = Field(default=2, ge=1, le=4, description="Diet break at maintenance after")


@dataclass
class PhaseStatus:
    kind: PhaseKind
    start_date: date
    end_date: date
    day: int | None  # 1-based day today, None when upcoming
    total_days: int
    next_label: str  # what comes after, e.g. "Diet break" / "Aggressive cut"
    next_date: date


@dataclass
class EnergyEstimate:
    weight_kg: float
    weight_source: str  # "7-day average", "latest weigh-in"
    age: int
    bmr: float
    tdee: float
    target_kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    reference_weight_kg: float
    weekly_change_kg: float  # expected, negative = loss
    formula: str = "Mifflin-St Jeor"
    aim: Aim = Aim.maintain
    lean_kg: float | None = None
    bmr_mifflin: float | None = None
