"""Realistic demo dataset so the HUD looks alive on a fresh install.

Eight weeks of meals, a push/pull/legs programme with progressive overload, a body-weight
cut, tasks around today and a few goals. Deterministic (seeded) and only loaded into a user
who has no data yet. Uses the same services as the UI, so the data obeys every rule.
"""

import random
from datetime import date, datetime, time, timedelta

from sqlmodel import Session, col, select

from app.core import clock
from app.modules.health.models import Food, MealEntry, MealType, WorkoutSession
from app.modules.health.schemas import (
    BodyWeightIn,
    MealEntryIn,
    RoutineIn,
    RoutineItemIn,
    SetIn,
    TargetsIn,
)
from app.modules.health.seed import seed_food_library
from app.modules.health.services import body, nutrition, training
from app.modules.planner import services as planner
from app.modules.planner.models import Category, Task
from app.modules.planner.schemas import GoalIn, TaskIn
from app.security.models import User

DAYS = 56

MEALS: dict[MealType, list[list[tuple[str, float]]]] = {
    MealType.breakfast: [
        [("Oats rolled", 70), ("Whey protein powder", 30), ("Milk 1.5%", 250), ("Banana", 120)],
        [("Egg (whole)", 180), ("Bread wholegrain", 80), ("Avocado", 50), ("Skyr natural", 150)],
        [
            ("Greek yogurt 2%", 250),
            ("Granola", 45),
            ("Blueberries", 100),
            ("Whey protein powder", 25),
        ],
    ],
    MealType.lunch: [
        [
            ("Chicken breast (raw)", 190),
            ("Basmati rice (raw)", 95),
            ("Broccoli", 150),
            ("Olive oil", 10),
        ],
        [
            ("Beef mince 5% fat (raw)", 180),
            ("Pasta (dry)", 105),
            ("Tomato pasta sauce", 125),
            ("Parmesan", 10),
        ],
        [("Salmon (raw)", 160), ("Potato (raw)", 280), ("Green beans", 150)],
        [
            ("Tuna canned in water (drained)", 130),
            ("Couscous (dry)", 75),
            ("Bell pepper", 100),
            ("Feta", 40),
        ],
    ],
    MealType.dinner: [
        [
            ("Turkey breast (raw)", 180),
            ("Sweet potato (raw)", 250),
            ("Spinach", 80),
            ("Olive oil", 10),
        ],
        [("Tofu firm", 200), ("White rice (raw)", 75), ("Mushrooms", 100), ("Soy sauce", 15)],
        [("Pork tenderloin (raw)", 180), ("Gnocchi", 180), ("Zucchini", 150)],
        [
            ("Egg (whole)", 120),
            ("Tortilla wrap wheat", 120),
            ("Black beans (cooked)", 130),
            ("Cheddar", 30),
        ],
    ],
    MealType.snack: [
        [("Quark low-fat", 250), ("Honey", 15)],
        [("Apple", 180), ("Almonds", 30)],
        [("Protein bar", 60)],
        [("Rice cakes", 27), ("Peanut butter", 20)],
        [("Skyr natural", 200), ("Banana", 120)],
        [("Dark chocolate 70%", 20), ("Cottage cheese", 150)],
    ],
}
MEAL_TIMES = {
    MealType.breakfast: time(7, 30),
    MealType.lunch: time(12, 45),
    MealType.snack: time(16, 0),
    MealType.dinner: time(19, 0),
}

# name, sets, rep_min, rep_max, start load (kg), weekly progression (kg), key lift
ROUTINES: dict[str, list[tuple[str, int, int, int, float, float]]] = {
    "Push A": [
        ("Bench press", 4, 5, 8, 77.5, 0.7),
        ("Overhead press", 3, 6, 10, 50.0, 0.35),
        ("Incline dumbbell press", 3, 8, 12, 26.0, 0.5),
        ("Lateral raise", 3, 12, 15, 10.0, 0.15),
        ("Triceps pushdown", 3, 10, 15, 30.0, 0.5),
    ],
    "Pull A": [
        ("Deadlift", 3, 3, 5, 140.0, 1.6),
        ("Pull-up", 4, 6, 10, 0.0, 0.0),
        ("Barbell row", 3, 8, 10, 70.0, 1.0),
        ("Face pull", 3, 12, 15, 22.5, 0.3),
        ("Barbell curl", 3, 10, 12, 32.5, 0.3),
    ],
    "Legs A": [
        ("Back squat", 4, 5, 8, 110.0, 1.0),
        ("Romanian deadlift", 3, 8, 10, 90.0, 1.5),
        ("Leg press", 3, 10, 12, 160.0, 3.0),
        ("Leg curl", 3, 10, 15, 40.0, 0.5),
        ("Calf raise", 4, 10, 15, 60.0, 0.5),
    ],
}
SCHEDULE = {0: "Push A", 1: "Pull A", 3: "Legs A", 5: "Push A", 6: "Pull A"}  # weekday → routine


def _has_data(session: Session, user_id: int) -> bool:
    for model in (MealEntry, WorkoutSession, Task):
        if session.exec(select(model.id).where(model.user_id == user_id).limit(1)).first():
            return True
    return False


_food_cache: dict[str, int] = {}


def _food(session: Session, name: str) -> int:
    if name not in _food_cache:
        food_id = session.exec(
            select(Food.id).where(Food.name == name, col(Food.user_id).is_(None))
        ).first()
        if food_id is None:
            raise LookupError(f"demo food {name!r} missing from library")
        _food_cache[name] = food_id
    return _food_cache[name]


def _at(d: date, t: time, rng: random.Random, jitter_min: int = 25) -> datetime:
    base = clock.local_to_utc(d, t)
    return base + timedelta(minutes=rng.randint(-jitter_min, jitter_min))


def _seed_nutrition(session: Session, uid: int, rng: random.Random, today: date) -> int:
    start = today - timedelta(days=DAYS - 1)
    nutrition.set_targets(
        session,
        uid,
        TargetsIn(kcal=2600, protein_g=170, carbs_g=300, fat_g=80, effective_from=start),
    )
    nutrition.set_targets(
        session,
        uid,
        TargetsIn(
            kcal=2450, protein_g=180, carbs_g=260, fat_g=75, effective_from=today - timedelta(28)
        ),
    )
    now = clock.now_utc()
    n = 0
    for i in range(DAYS):
        d = start + timedelta(days=i)
        plan = [MealType.breakfast, MealType.lunch, MealType.snack, MealType.dinner]
        if rng.random() < 0.4:
            plan.append(MealType.snack)
        snack_times = iter([time(16, 0), time(21, 15)])
        for meal in plan:
            t = next(snack_times) if meal == MealType.snack else MEAL_TIMES[meal]
            at = _at(d, t, rng)
            if at > now:
                continue
            scale = rng.uniform(0.92, 1.12)
            for name, grams in rng.choice(MEALS[meal]):
                g = round(grams * scale / 5) * 5 or grams
                nutrition.log_meal(
                    session,
                    uid,
                    MealEntryIn(food_id=_food(session, name), grams=g, meal_type=meal, eaten_at=at),
                )
                n += 1
    return n


def _seed_training(session: Session, uid: int, rng: random.Random, today: date) -> int:
    training.ensure_starter_exercises(session, uid)
    routines = {}
    for name, items in ROUTINES.items():
        routine_items = []
        for ex_name, sets, rmin, rmax, *_ in items:
            ex = training.find_exercise(session, uid, ex_name)
            assert ex is not None, ex_name
            routine_items.append(
                RoutineItemIn(exercise_id=ex.id, target_sets=sets, rep_min=rmin, rep_max=rmax)
            )
        routines[name] = training.create_routine(session, uid, RoutineIn(name=name), routine_items)
    start = today - timedelta(days=DAYS - 1)
    now = clock.now_utc()
    count = 0
    for i in range(DAYS - 1):  # up to yesterday
        d = start + timedelta(days=i)
        name = SCHEDULE.get(d.weekday())
        if d == today - timedelta(days=1):
            name = name or "Push A"  # always a workout yesterday, so the HUD has a recent one
        elif name is None or rng.random() < 0.12:
            continue
        week = i / 7
        t = _at(d, time(17, 30), rng, 40)
        clock.freeze(t)
        ws = training.start_session(session, uid, routines[name].id)
        minute = 0
        for ex_name, sets, rmin, rmax, load0, step in ROUTINES[name]:
            ex = training.find_exercise(session, uid, ex_name)
            load = round((load0 + step * week) / 1.25) * 1.25
            is_key = ex.is_key_lift
            warmups = [0.5, 0.7] if is_key else []
            for frac in warmups:
                minute += 2
                clock.freeze(t + timedelta(minutes=minute))
                training.log_set(
                    session,
                    uid,
                    ws.id,
                    SetIn(
                        exercise_id=ex.id,
                        weight_kg=round(load * frac / 2.5) * 2.5,
                        reps=5,
                        is_warmup=True,
                    ),
                )
            # Top set at rmax-1 (a good day gives +1), back-off sets lose a rep each.
            reps = rmax - 1 + (1 if rng.random() < 0.15 else 0)
            for s in range(sets):
                minute += rng.randint(2, 4)
                clock.freeze(t + timedelta(minutes=minute))
                r = max(rmin, reps - s)
                rpe = None if s < sets - 1 else rng.choice([8.0, 8.5, 9.0])
                training.log_set(
                    session, uid, ws.id, SetIn(exercise_id=ex.id, weight_kg=load, reps=r, rpe=rpe)
                )
        clock.freeze(t + timedelta(minutes=minute + 3))
        training.finish_session(session, uid, ws.id)
        count += 1
    clock.freeze(now)
    return count


def _seed_body(session: Session, uid: int, rng: random.Random, today: date) -> int:
    start = today - timedelta(days=DAYS - 1)
    n = 0
    for i in range(DAYS):
        if rng.random() < 0.12:
            continue
        d = start + timedelta(days=i)
        at = _at(d, time(7, 5), rng, 15)
        if at > clock.now_utc():
            continue
        kg = 84.6 - i * 0.045 + rng.uniform(-0.35, 0.35)
        body.log_weight(session, uid, BodyWeightIn(weight_kg=round(kg, 1), measured_at=at))
        n += 1
    return n


TASKS: list[tuple[str, int | None, str, bool, time | None]] = [
    ("Submit lab report 3", -6, "uni", True, None),
    ("Book dentist appointment", -4, "personal", True, None),
    ("Code review for auth service", -2, "work", True, None),
    ("Pay electricity bill", -1, "personal", True, None),
    ("Expense report Q3", -2, "work", False, None),
    ("Linear algebra problem set 6", 0, "uni", False, time(23, 59)),
    ("Call landlord about heating", 0, "personal", False, time(18, 0)),
    ("Renew gym membership", 1, "personal", False, None),
    ("Sprint review deck", 3, "work", False, time(10, 0)),
    ("Thesis outline to supervisor", 5, "uni", False, None),
    ("Signals & systems midterm", 9, "uni", False, time(9, 0)),
    ("Car service", 14, "personal", False, None),
    ("Quarterly OKR draft", 18, "work", False, None),
    ("Read 'Designing Data-Intensive Applications'", None, "personal", False, None),
    ("Set up home lab VLANs", None, "personal", False, None),
]


def _seed_planner(session: Session, uid: int, today: date) -> tuple[int, int]:
    for title, offset, cat, done, at in TASKS:
        due = today + timedelta(days=offset) if offset is not None else None
        task = planner.create_task(
            session, uid, TaskIn(title=title, due_date=due, due_time=at, category=Category(cat))
        )
        if done:
            now = clock.now_utc()
            clock.freeze(clock.local_to_utc(due or today, time(15, 0)))
            planner.set_done(session, uid, task.id, True)
            clock.freeze(now)

    bench = training.find_exercise(session, uid, "Bench press")
    goals = [
        (
            GoalIn(
                title="Bench press 110 kg e1RM",
                target_value=110,
                start_value=100,
                deadline=today + timedelta(days=47),
                source="health.lift_e1rm",
                source_ref=bench.id if bench else None,
            ),
            40,
        ),
        (
            GoalIn(
                title="Cut to 80 kg",
                unit="kg",
                target_value=80,
                start_value=84.5,
                deadline=today + timedelta(days=63),
                source="health.body_weight",
            ),
            50,
        ),
        (
            GoalIn(
                title="Average 180 g protein",
                target_value=180,
                start_value=150,
                source="health.protein_avg7",
            ),
            30,
        ),
        (
            GoalIn(
                title="Read 24 books this year",
                unit="books",
                start_value=0,
                target_value=24,
                current_value=21,
                deadline=date(today.year, 12, 31),
            ),
            (today - date(today.year, 1, 1)).days,
        ),
    ]
    for data, age_days in goals:
        g = planner.create_goal(session, uid, data)
        g.created_at = clock.now_utc() - timedelta(days=age_days)
        session.add(g)
    session.commit()
    return len(TASKS), len(goals)


def load_demo(session: Session, user: User, seed: int = 42) -> str:
    rng = random.Random(seed)
    today = clock.today()
    _food_cache.clear()
    seed_food_library(session)
    with clock.preserved() as now:
        clock.freeze(now)  # one consistent 'now' for the whole dataset
        meals = _seed_nutrition(session, user.id, rng, today)  # type: ignore[arg-type]
        workouts = _seed_training(session, user.id, rng, today)  # type: ignore[arg-type]
        weighins = _seed_body(session, user.id, rng, today)  # type: ignore[arg-type]
        tasks, goals = _seed_planner(session, user.id, today)  # type: ignore[arg-type]
    return (
        f"Demo data for {user.username!r}: {meals} meal entries, {workouts} workouts, "
        f"{weighins} weigh-ins, {tasks} tasks, {goals} goals."
    )


def load_demo_if_empty(session: Session) -> str | None:
    user = session.exec(select(User).order_by(col(User.id))).first()
    if user is None or _has_data(session, user.id):  # type: ignore[arg-type]
        return None
    return load_demo(session, user)
