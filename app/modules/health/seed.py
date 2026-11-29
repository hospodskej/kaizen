"""Shared food library seeding (idempotent)."""

import csv
from pathlib import Path

from sqlmodel import Session, col, select

from app.modules.health.models import Food
from app.modules.health.schemas import FoodIn

LIBRARY_CSV = Path(__file__).parent / "data" / "foods.csv"


def load_library() -> list[FoodIn]:
    with LIBRARY_CSV.open(newline="", encoding="utf-8") as fh:
        return [
            FoodIn(
                name=row["name"],
                kcal_100g=float(row["kcal_100g"]),
                protein_100g=float(row["protein_100g"]),
                carbs_100g=float(row["carbs_100g"]),
                fat_100g=float(row["fat_100g"]),
                default_serving_g=float(row["default_serving_g"]) or None,
            )
            for row in csv.DictReader(fh)
        ]


def seed_food_library(session: Session) -> int:
    """Insert library foods that are not present yet. Returns the number added."""
    existing = set(session.exec(select(Food.name).where(col(Food.user_id).is_(None))).all())
    added = 0
    for item in load_library():
        if item.name in existing:
            continue
        session.add(Food(user_id=None, **item.model_dump()))
        added += 1
    session.commit()
    return added
