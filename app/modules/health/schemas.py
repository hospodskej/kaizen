"""Validated inputs and plain outputs for health services.

These schemas double as tool definitions for the future AI assistant, so every field has a
description and tight bounds.
"""

from dataclasses import dataclass, field
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.health.models import MealType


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
