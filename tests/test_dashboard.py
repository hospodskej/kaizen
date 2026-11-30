from datetime import UTC, datetime, timedelta

import pytest

from app.assistant.commands import run
from app.core import clock
from app.modules.dashboard import read
from app.modules.dashboard.briefing import build_briefing, greeting
from app.modules.health.seed import seed_food_library
from app.modules.health.services import nutrition
from app.modules.planner import services as planner
from app.seed.demo import load_demo, load_demo_if_empty

EVENING = datetime(2026, 3, 11, 19, 30, tzinfo=UTC)  # 20:30 Prague


@pytest.fixture
def library(session):
    seed_food_library(session)


# --------------------------------------------------------------------------- assistant grammar


@pytest.mark.parametrize(
    "text",
    [
        "200g chicken breast",
        "200 g of chicken breast",
        "log 200 grams chicken breast",
        "chicken breast 200g",
        "chicken breast 200",
        "/200g chicken breast",
    ],
)
def test_food_commands(session, user, library, text):
    clock.freeze(EVENING)
    r = run(session, user.id, text)
    assert r.changed, r.text
    assert "200 g Chicken breast" in r.text
    assert nutrition.day_summary(session, user.id).entry_count == 1


def test_unknown_food(session, user, library):
    r = run(session, user.id, "200g unobtainium")
    assert not r.changed and r.link and r.link[1] == "/nutrition/foods/new"


@pytest.mark.parametrize("text", ["weight 82.4", "w 82,4", "bw: 82.4kg", "82.4 kg"])
def test_weight_commands(session, user, text):
    clock.freeze(EVENING)
    r = run(session, user.id, text)
    assert r.changed and "82.4 kg" in r.text


def test_weight_out_of_range(session, user):
    r = run(session, user.id, "weight 5")
    assert not r.changed and r.tone == "warn"


def test_task_command(session, user):
    clock.freeze(EVENING)
    r = run(session, user.id, "task Essay draft fri #uni")
    assert r.changed
    [t] = planner.open_tasks(session, user.id)
    assert t.title == "Essay draft" and t.category.value == "uni"


def test_help_and_unknown(session, user):
    assert run(session, user.id, "help").hints
    r = run(session, user.id, "what's the weather")
    assert not r.changed and r.hints
    assert not run(session, user.id, "   ").changed


def test_assistant_endpoint_htmx(auth_client, csrf, session, user, library):
    r = auth_client.post(
        "/assistant", data={"csrf_token": csrf, "q": "100g banana"}, headers={"HX-Request": "true"}
    )
    assert r.status_code == 200
    assert "kaizen:data-changed" in r.headers["hx-trigger"]
    assert "Banana" in r.text


def test_assistant_endpoint_requires_csrf(auth_client):
    assert auth_client.post("/assistant", data={"q": "weight 80"}).status_code == 403


# --------------------------------------------------------------------------- briefing & HUD


def test_greeting_by_time():
    clock.configure("Europe/Prague")
    clock.freeze(datetime(2026, 3, 11, 6, 0, tzinfo=UTC))
    assert greeting("pavel") == "Good morning, Pavel."
    clock.freeze(EVENING)
    assert greeting("") == "Good evening."


def test_briefing_empty_account_is_calm(session, user):
    clock.freeze(EVENING)
    b = build_briefing(session, user.id, "op")
    assert not b.alert
    assert [line.text for line in b.lines] == ["All quiet. Nothing needs you right now."]


def test_briefing_flags_overdue_first(session, user):
    from app.modules.planner.schemas import TaskIn

    clock.freeze(EVENING)
    planner.create_task(
        session, user.id, TaskIn(title="Late thing", due_date=clock.today() - timedelta(days=2))
    )
    b = build_briefing(session, user.id, "op")
    assert b.alert and b.lines[0].tone == "alert" and b.lines[0].strong == "Late thing"


def test_home_is_minimal_for_new_user(auth_client):
    r = auth_client.get("/")
    assert r.status_code == 200
    assert 'data-mode="hero"' in r.text  # the neural core is the page
    assert "All quiet" in r.text and "No workouts yet" in r.text and "Clear horizon" in r.text
    assert "panel__head" not in r.text  # no panels on the home page
    assert 'href="/overview"' in r.text


def test_overview_has_every_panel(auth_client):
    r = auth_client.get("/overview")
    assert r.status_code == 200
    for title in ("Fuel", "Training", "Deadlines", "Goals", "Mass"):
        assert title in r.text


@pytest.mark.parametrize("name", list(read.PANELS))
def test_panel_endpoints(auth_client, name):
    r = auth_client.get(f"/hud/panel/{name}", headers={"HX-Request": "true"})
    assert r.status_code == 200 and "<html" not in r.text


def test_unknown_panel(auth_client):
    assert auth_client.get("/hud/panel/nope").status_code == 404


# --------------------------------------------------------------------------- demo


def test_demo_dataset(session, user):
    clock.freeze(EVENING)
    msg = load_demo(session, user)
    assert "workouts" in msg
    assert load_demo_if_empty(session) is None  # never twice
    vm = read.hud(session, user.id)
    assert vm.workout is not None and vm.workout.ago == "yesterday"
    assert vm.deadlines.overdue and vm.goals and len(vm.lifts) >= 3
    assert vm.weight.latest is not None and vm.weight.delta_28d < 0
    assert 1800 < vm.fuel.avg7_kcal < 3000
    assert len(vm.briefing.lines) >= 3


def test_demo_hud_page(auth_client, session, user):
    load_demo(session, user)
    clock.freeze(None)
    r = auth_client.get("/overview")
    assert r.status_code == 200 and "Bench press" in r.text and "data-mass-chart" in r.text
    home = auth_client.get("/")
    assert "overdue" in home.text and "kcal" in home.text and "yesterday" in home.text
