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
