from datetime import UTC, date, datetime, timedelta

import pytest

from app.core import clock
from app.core.errors import DomainError, NotFound
from app.modules.health.models import MealType
from app.modules.health.schemas import FoodIn, MealEntryIn, MealEntryUpdate, TargetsIn
from app.modules.health.seed import load_library, seed_food_library
from app.modules.health.services import nutrition as svc

NOON = datetime(2026, 3, 10, 11, 0, tzinfo=UTC)  # 12:00 in Prague (CET)


@pytest.fixture
def food(session, user):
    return svc.create_food(
        session,
        user.id,
        FoodIn(
            name="Test oats",
            kcal_100g=380,
            protein_100g=13,
            carbs_100g=67,
            fat_100g=7,
            default_serving_g=60,
        ),
    )


def test_food_schema_rejects_impossible_macros():
    with pytest.raises(ValueError):
        FoodIn(name="x", kcal_100g=100, protein_100g=60, carbs_100g=40, fat_100g=10)


def test_library_csv_is_valid_and_seed_is_idempotent(session):
    items = load_library()
    assert len(items) >= 150
    assert len({i.name for i in items}) == len(items), "duplicate food names"
    first = seed_food_library(session)
    assert first == len(items)
    assert seed_food_library(session) == 0


def test_library_food_is_read_only_but_copyable(session, user):
    seed_food_library(session)
    lib = svc.search_foods(session, user.id, "banana")[0]
    assert lib.is_library
    with pytest.raises(DomainError):
        svc.update_food(
            session,
            user.id,
            lib.id,
            FoodIn(name="x", kcal_100g=1, protein_100g=0, carbs_100g=0, fat_100g=0),
        )
    mine = svc.copy_food(session, user.id, lib.id)
    assert mine.user_id == user.id and mine.name == "Banana"


def test_other_users_foods_are_invisible(session, user, food):
    from app.security.service import create_user

    other = create_user(session, "someone", "another long password")
    with pytest.raises(NotFound):
        svc.get_food(session, other.id, food.id)
    assert svc.search_foods(session, other.id, "oats") == []


def test_log_meal_snapshots_macros(session, user, food):
    clock.freeze(NOON)
    entry = svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=80))
    assert entry.kcal == pytest.approx(304)
    assert entry.protein == pytest.approx(10.4)
    assert entry.meal_type == MealType.lunch
    # Editing the food later must not rewrite history.
    svc.update_food(
        session,
        user.id,
        food.id,
        FoodIn(name="Test oats", kcal_100g=999 / 2, protein_100g=1, carbs_100g=1, fat_100g=1),
    )
    session.refresh(entry)
    assert entry.kcal == pytest.approx(304)


def test_update_entry_rescales(session, user, food):
    clock.freeze(NOON)
    entry = svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=50))
    entry = svc.update_entry(
        session, user.id, entry.id, MealEntryUpdate(grams=100, meal_type=MealType.breakfast)
    )
    assert entry.kcal == pytest.approx(380)
    assert entry.meal_type == MealType.breakfast


def test_future_meal_rejected(session, user, food):
    clock.freeze(NOON)
    with pytest.raises(DomainError):
        svc.log_meal(
            session,
            user.id,
            MealEntryIn(food_id=food.id, grams=10, eaten_at=NOON + timedelta(days=1)),
        )


@pytest.mark.parametrize(
    ("local_hour", "expected"),
    [
        (7, MealType.breakfast),
        (12, MealType.lunch),
        (16, MealType.snack),
        (19, MealType.dinner),
        (23, MealType.snack),
    ],
)
def test_default_meal_type(local_hour, expected):
    clock.configure("Europe/Prague")
    at = clock.local_to_utc(date(2026, 3, 10), datetime.min.time().replace(hour=local_hour))
    assert svc.default_meal_type(at) == expected


def test_day_summary_uses_local_day_boundaries(session, user, food):
    clock.freeze(NOON)
    # 00:30 local on Mar 10 is 23:30 UTC on Mar 9 → belongs to Mar 10.
    early = datetime(2026, 3, 9, 23, 30, tzinfo=UTC)
    svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=100, eaten_at=early))
    svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=100))
    s = svc.day_summary(session, user.id, date(2026, 3, 10))
    assert s.entry_count == 2
    assert s.totals.kcal == pytest.approx(760)
    assert svc.day_summary(session, user.id, date(2026, 3, 9)).entry_count == 0


def test_targets_are_dated(session, user):
    clock.freeze(NOON)
    svc.set_targets(
        session,
        user.id,
        TargetsIn(kcal=2500, protein_g=170, carbs_g=280, fat_g=80, effective_from=date(2026, 3, 1)),
    )
    svc.set_targets(
        session,
        user.id,
        TargetsIn(kcal=2200, protein_g=180, carbs_g=220, fat_g=70, effective_from=date(2026, 3, 8)),
    )
    assert svc.get_targets(session, user.id, date(2026, 3, 5)).kcal == 2500
    assert svc.get_targets(session, user.id, date(2026, 3, 10)).kcal == 2200
    assert svc.get_targets(session, user.id, date(2026, 2, 1)) is None
    # Same day overwrites instead of duplicating.
    svc.set_targets(
        session,
        user.id,
        TargetsIn(kcal=2300, protein_g=180, carbs_g=240, fat_g=70, effective_from=date(2026, 3, 8)),
    )
    assert len(svc.target_history(session, user.id)) == 2


def test_average_daily_ignores_empty_days(session, user, food):
    clock.freeze(NOON)
    for days_ago in (1, 3):
        at = NOON - timedelta(days=days_ago)
        svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=100, eaten_at=at))
    avg, n = svc.average_daily(session, user.id, date(2026, 3, 9), 7)
    assert n == 2
    assert avg.kcal == pytest.approx(380)


def test_search_ranks_frequent_foods_first_and_escapes_wildcards(session, user, food):
    seed_food_library(session)
    clock.freeze(NOON)
    for _ in range(3):
        svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=50))
    assert svc.search_foods(session, user.id, "")[0].id == food.id
    # "%" and "_" are literals, not wildcards.
    assert all("%" in f.name for f in svc.search_foods(session, user.id, "%"))
    assert svc.search_foods(session, user.id, "_") == []
    assert svc.search_foods(session, user.id, "chicken breast")[0].name.startswith("Chicken breast")


def test_suggested_grams_prefers_last_portion(session, user, food):
    clock.freeze(NOON)
    assert svc.suggested_grams(session, user.id, food) == 60
    svc.log_meal(session, user.id, MealEntryIn(food_id=food.id, grams=85))
    assert svc.suggested_grams(session, user.id, food) == 85


# --------------------------------------------------------------------------- routes


def test_log_meal_via_form(auth_client, csrf, session, user, food):
    r = auth_client.post(
        "/nutrition/entries",
        data={
            "csrf_token": csrf,
            "food_id": food.id,
            "grams": "120",
            "meal_type": "dinner",
            "return_to": "/log",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/log"
    page = auth_client.get("/nutrition")
    assert "Test oats" in page.text


def test_log_meal_bad_grams_flashes_error(auth_client, csrf, food):
    r = auth_client.post(
        "/nutrition/entries",
        data={"csrf_token": csrf, "food_id": food.id, "grams": "-5", "return_to": "/log"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "kaizen_flash" in r.headers["set-cookie"]


def test_return_to_cannot_leave_site(auth_client, csrf, food):
    r = auth_client.post(
        "/nutrition/entries",
        data={
            "csrf_token": csrf,
            "food_id": food.id,
            "grams": "10",
            "return_to": "https://evil.example.com",
        },
        follow_redirects=False,
    )
    assert r.headers["location"] == "/"


def test_food_form_validation_rerenders(auth_client, csrf):
    r = auth_client.post(
        "/nutrition/foods",
        data={
            "csrf_token": csrf,
            "name": "",
            "kcal_100g": "abc",
            "protein_100g": "1",
            "carbs_100g": "1",
            "fat_100g": "1",
        },
    )
    assert r.status_code == 422
    assert "field__error" in r.text


def test_food_search_partial_and_portion(auth_client, food):
    r = auth_client.get("/nutrition/foods/search?q=oats", headers={"HX-Request": "true"})
    assert r.status_code == 200 and "Test oats" in r.text
    r = auth_client.get(f"/nutrition/foods/{food.id}/portion")
    assert r.status_code == 200 and 'name="grams"' in r.text


def test_missing_entry_is_404(auth_client):
    assert auth_client.get("/nutrition/entries/99999").status_code == 404


def test_pages_render(auth_client, food):
    for url in (
        "/nutrition",
        "/nutrition/foods",
        "/nutrition/foods/new",
        f"/nutrition/foods/{food.id}",
        "/nutrition/targets",
        "/log",
        "/nutrition?day=2020-01-01",
        "/nutrition?day=garbage",
    ):
        assert auth_client.get(url).status_code == 200, url
