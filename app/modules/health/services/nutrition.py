"""Nutrition services: foods, meal log, daily targets and summaries."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from app.core import clock
from app.core.errors import DomainError, NotFound
from app.modules.health.models import Food, MealEntry, MealType, NutritionTarget
from app.modules.health.schemas import (
    DaySummary,
    FoodIn,
    Macros,
    MealEntryIn,
    MealEntryUpdate,
    MealGroup,
    TargetsIn,
)

MEAL_ORDER = [MealType.breakfast, MealType.lunch, MealType.dinner, MealType.snack]
USAGE_WINDOW_DAYS = 120


# --------------------------------------------------------------------------- foods


def _visible_foods(user_id: int):
    return select(Food).where(or_(col(Food.user_id).is_(None), Food.user_id == user_id))


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_food(session: Session, user_id: int, food_id: int) -> Food:
    food = session.exec(_visible_foods(user_id).where(Food.id == food_id)).first()
    if food is None:
        raise NotFound("Food", food_id)
    return food


def search_foods(
    session: Session,
    user_id: int,
    query: str = "",
    limit: int = 20,
    include_archived: bool = False,
) -> list[Food]:
    """Foods matching every word of `query`, most-logged first (then alphabetical)."""
    usage = (
        select(MealEntry.food_id, func.count().label("n"))
        .where(
            MealEntry.user_id == user_id,
            MealEntry.eaten_at >= clock.now_utc() - timedelta(days=USAGE_WINDOW_DAYS),
        )
        .group_by(col(MealEntry.food_id))
        .subquery()
    )
    stmt = (
        _visible_foods(user_id)
        .outerjoin(usage, usage.c.food_id == Food.id)
        .order_by(func.coalesce(usage.c.n, 0).desc(), func.lower(Food.name))
        .limit(max(1, min(limit, 200)))
    )
    if not include_archived:
        stmt = stmt.where(col(Food.archived).is_(False))
    for word in query.strip().split()[:6]:
        pattern = f"%{_escape_like(word.lower())}%"
        stmt = stmt.where(
            or_(
                func.lower(Food.name).like(pattern, escape="\\"),
                func.lower(func.coalesce(Food.brand, "")).like(pattern, escape="\\"),
            )
        )
    return list(session.exec(stmt).all())


def create_food(session: Session, user_id: int, data: FoodIn) -> Food:
    food = Food(user_id=user_id, **data.model_dump())
    session.add(food)
    session.commit()
    session.refresh(food)
    return food


def _own_food(session: Session, user_id: int, food_id: int) -> Food:
    food = get_food(session, user_id, food_id)
    if food.is_library:
        raise DomainError("Library foods are read-only. Make a copy to change it.")
    return food


def update_food(session: Session, user_id: int, food_id: int, data: FoodIn) -> Food:
    food = _own_food(session, user_id, food_id)
    for key, value in data.model_dump().items():
        setattr(food, key, value)
    session.add(food)
    session.commit()
    session.refresh(food)
    return food


def copy_food(session: Session, user_id: int, food_id: int) -> Food:
    src = get_food(session, user_id, food_id)
    data = FoodIn(
        name=src.name if src.is_library else f"{src.name} (copy)",
        brand=src.brand,
        kcal_100g=src.kcal_100g,
        protein_100g=src.protein_100g,
        carbs_100g=src.carbs_100g,
        fat_100g=src.fat_100g,
        default_serving_g=src.default_serving_g,
    )
    return create_food(session, user_id, data)


def set_food_archived(session: Session, user_id: int, food_id: int, archived: bool) -> Food:
    food = _own_food(session, user_id, food_id)
    food.archived = archived
    session.add(food)
    session.commit()
    session.refresh(food)
    return food


def last_portion(session: Session, user_id: int, food_id: int) -> float | None:
    """Grams used the last time this food was logged."""
    return session.exec(
        select(MealEntry.grams)
        .where(MealEntry.user_id == user_id, MealEntry.food_id == food_id)
        .order_by(col(MealEntry.eaten_at).desc())
        .limit(1)
    ).first()


def suggested_grams(session: Session, user_id: int, food: Food) -> float:
    return last_portion(session, user_id, food.id) or food.default_serving_g or 100.0  # type: ignore[arg-type]


# --------------------------------------------------------------------------- meal log


def default_meal_type(at: datetime | None = None) -> MealType:
    """Best guess of the meal from local time of day."""
    t = clock.to_local(at or clock.now_utc()).time()
    if t < time(10, 30):
        return MealType.breakfast
    if t < time(15, 0):
        return MealType.lunch
    if t < time(17, 30):
        return MealType.snack
    if t < time(21, 30):
        return MealType.dinner
    return MealType.snack


def _check_time(at: datetime) -> datetime:
    if at.tzinfo is None:
        raise DomainError("eaten_at must include a time zone")
    if at > clock.now_utc() + timedelta(hours=12):
        raise DomainError("Can't log meals more than 12 hours in the future")
    return at


def log_meal(session: Session, user_id: int, data: MealEntryIn) -> MealEntry:
    food = get_food(session, user_id, data.food_id)
    eaten_at = _check_time(data.eaten_at) if data.eaten_at else clock.now_utc()
    entry = MealEntry(
        user_id=user_id,
        food_id=food.id,  # type: ignore[arg-type]
        grams=data.grams,
        meal_type=data.meal_type or default_meal_type(eaten_at),
        eaten_at=eaten_at,
        note=data.note or None,
        kcal_100g=food.kcal_100g,
        protein_100g=food.protein_100g,
        carbs_100g=food.carbs_100g,
        fat_100g=food.fat_100g,
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def get_entry(session: Session, user_id: int, entry_id: int) -> MealEntry:
    entry = session.exec(
        select(MealEntry).where(MealEntry.id == entry_id, MealEntry.user_id == user_id)
    ).first()
    if entry is None:
        raise NotFound("Meal entry", entry_id)
    return entry


def update_entry(session: Session, user_id: int, entry_id: int, data: MealEntryUpdate) -> MealEntry:
    entry = get_entry(session, user_id, entry_id)
    entry.grams = data.grams
    entry.meal_type = data.meal_type
    entry.note = data.note or None
    if data.eaten_at:
        entry.eaten_at = _check_time(data.eaten_at)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def delete_entry(session: Session, user_id: int, entry_id: int) -> None:
    session.delete(get_entry(session, user_id, entry_id))
    session.commit()


def entries_between(session: Session, user_id: int, first: date, last: date) -> list[MealEntry]:
    start, end = clock.range_bounds(first, last)
    return list(
        session.exec(
            select(MealEntry)
            .where(
                MealEntry.user_id == user_id,
                MealEntry.eaten_at >= start,
                MealEntry.eaten_at < end,
            )
            .order_by(col(MealEntry.eaten_at))
        )
        .unique()
        .all()
    )


def _macros(e: MealEntry) -> Macros:
    return Macros(e.kcal, e.protein, e.carbs, e.fat)


def daily_totals(session: Session, user_id: int, first: date, last: date) -> dict[date, Macros]:
    """Macro totals per local day in [first, last]; days without entries are omitted."""
    totals: dict[date, Macros] = defaultdict(Macros)
    for e in entries_between(session, user_id, first, last):
        d = clock.to_local(e.eaten_at).date()
        totals[d] = totals[d] + _macros(e)
    return dict(totals)


def average_daily(
    session: Session, user_id: int, last: date, days: int = 7
) -> tuple[Macros, int] | None:
    """Average over logged days among the `days` days ending at `last`. Returns (avg, n)."""
    totals = daily_totals(session, user_id, last - timedelta(days=days - 1), last)
    if not totals:
        return None
    n = len(totals)
    s = sum(totals.values(), Macros())
    return Macros(s.kcal / n, s.protein / n, s.carbs / n, s.fat / n), n


# --------------------------------------------------------------------------- targets


def get_targets(session: Session, user_id: int, day: date | None = None) -> NutritionTarget | None:
    day = day or clock.today()
    return session.exec(
        select(NutritionTarget)
        .where(NutritionTarget.user_id == user_id, NutritionTarget.effective_from <= day)
        .order_by(col(NutritionTarget.effective_from).desc(), col(NutritionTarget.id).desc())
        .limit(1)
    ).first()


def set_targets(session: Session, user_id: int, data: TargetsIn) -> NutritionTarget:
    """Set targets from `effective_from` (default today). Same day = overwrite."""
    start = data.effective_from or clock.today()
    row = session.exec(
        select(NutritionTarget).where(
            NutritionTarget.user_id == user_id, NutritionTarget.effective_from == start
        )
    ).first() or NutritionTarget(
        user_id=user_id, effective_from=start, kcal=0, protein_g=0, carbs_g=0, fat_g=0
    )
    row.kcal, row.protein_g, row.carbs_g, row.fat_g = (
        data.kcal,
        data.protein_g,
        data.carbs_g,
        data.fat_g,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def delete_targets_from(session: Session, user_id: int, day: date) -> int:
    """Remove target rows effective on or after `day` (used when re-planning phases)."""
    rows = session.exec(
        select(NutritionTarget).where(
            NutritionTarget.user_id == user_id, NutritionTarget.effective_from >= day
        )
    ).all()
    for row in rows:
        session.delete(row)
    session.commit()
    return len(rows)


def target_history(session: Session, user_id: int) -> list[NutritionTarget]:
    return list(
        session.exec(
            select(NutritionTarget)
            .where(NutritionTarget.user_id == user_id)
            .order_by(col(NutritionTarget.effective_from).desc())
        ).all()
    )


def target_macros(t: NutritionTarget | None) -> Macros | None:
    return Macros(t.kcal, t.protein_g, t.carbs_g, t.fat_g) if t else None


# --------------------------------------------------------------------------- summaries


def day_summary(session: Session, user_id: int, day: date | None = None) -> DaySummary:
    day = day or clock.today()
    entries = entries_between(session, user_id, day, day)
    groups = {m: MealGroup(m) for m in MEAL_ORDER}
    for e in entries:
        g = groups[MealType(e.meal_type)]
        g.entries.append(e)
        g.totals = g.totals + _macros(e)
    totals = sum((g.totals for g in groups.values()), Macros())
    return DaySummary(
        day=day,
        totals=totals,
        target=target_macros(get_targets(session, user_id, day)),
        meals=list(groups.values()),
        entry_count=len(entries),
    )
