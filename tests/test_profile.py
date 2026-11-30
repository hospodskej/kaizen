from pathlib import Path

import pytest

from app.core.errors import DomainError
from app.modules.health.models import Activity, Aim, Sex
from app.modules.health.schemas import BodyWeightIn, ProfileIn
from app.modules.health.services import body, nutrition, training
from app.modules.health.services import profile as svc
from app.modules.planner import services as planner
from app.seed.profile import apply, load_file

ROOT = Path(__file__).resolve().parent.parent


def test_mifflin_st_jeor():
    assert svc.bmr(Sex.male, 130, 189, 24) == pytest.approx(2366.25)
    assert svc.bmr(Sex.female, 60, 165, 30) == pytest.approx(1320.25)


def test_aggressive_cut_targets():
    e = svc.compute(Sex.male, 24, 189, 130, Activity.desk_training, Aim.cut_aggressive)
    assert e.tdee == 3431
    assert e.target_kcal == 2430  # -1000, within the 30% cap
    assert e.reference_weight_kg == pytest.approx(89.3)
    assert (e.protein_g, e.fat_g, e.carbs_g) == (195, 65, 265)
    assert e.weekly_change_kg == pytest.approx(-0.91, abs=0.01)


def test_deficit_is_capped_at_30_percent_and_floored():
    e = svc.compute(Sex.female, 30, 160, 55, Activity.sedentary, Aim.cut_aggressive)
    assert e.target_kcal >= 1200
    assert e.target_kcal >= round(e.tdee * 0.70 / 10) * 10 - 10


def test_macros_add_up_to_target():
    for aim in Aim:
        e = svc.compute(Sex.male, 35, 178, 82, Activity.active, aim)
        kcal = e.protein_g * 4 + e.carbs_g * 4 + e.fat_g * 9
        assert abs(kcal - e.target_kcal) <= 30, aim


def test_estimate_follows_weight_and_flags_drift(session, user):
    svc.save_profile(
        session,
        user.id,
        ProfileIn(
            sex=Sex.male,
            birth_year=2002,
            height_cm=189,
            activity=Activity.desk_training,
            aim=Aim.cut_aggressive,
        ),
    )
    assert svc.estimate(session, user.id) is None  # no weight yet
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=130))
    est = svc.apply_suggested_targets(session, user.id)
    assert nutrition.get_targets(session, user.id).kcal == est.target_kcal
    assert svc.target_drift(session, user.id) is None
    for _ in range(7):  # 7-day average drops well below
        body.log_weight(session, user.id, BodyWeightIn(weight_kg=110))
    assert svc.target_drift(session, user.id) < 0


def test_apply_without_profile_errors(session, user):
    with pytest.raises(DomainError):
        svc.apply_suggested_targets(session, user.id)


def test_example_profile_file_applies_and_is_idempotent(session, user):
    spec = load_file(ROOT / "profile.example.toml")
    lines = apply(session, user, spec)
    assert any(line.startswith("Targets (suggested)") for line in lines)
    assert len(training.list_routines(session, user.id)) == 1
    keys = {e.name for e in training.list_exercises(session, user.id) if e.is_key_lift}
    assert keys == {"Bench press", "Back squat"}
    goals = planner.list_goals(session, user.id)
    assert {g.goal.title for g in goals} == {"Reach 80 kg", "Bench press 100 kg e1RM"}
    bench = next(g for g in goals if g.linked and "Bench" in g.goal.title)
    assert bench.current == pytest.approx(80 * (1 + 5 / 30), abs=0.1)  # from the baseline set
    again = apply(session, user, spec)
    assert len(training.list_routines(session, user.id)) == 1
    assert len(planner.list_goals(session, user.id)) == 2
    assert len(planner.open_tasks(session, user.id)) == 1
    assert "Baseline lifts: already recorded." in again


def test_bad_profile_file_is_reported(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text('[account]\nusername = "x"\n[body]\nsex = "robot"\n')
    with pytest.raises(DomainError, match=r"body\.sex"):
        load_file(f)
    f.write_text("not = [valid")
    with pytest.raises(DomainError, match="not valid TOML"):
        load_file(f)


def test_profile_pages(auth_client, csrf, session, user):
    assert auth_client.get("/nutrition/profile").status_code == 200
    r = auth_client.post(
        "/nutrition/profile",
        data={
            "csrf_token": csrf,
            "sex": "male",
            "birth_year": "2002",
            "height_cm": "189",
            "activity": "desk_training",
            "aim": "cut_aggressive",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    auth_client.post("/training/weight", data={"csrf_token": csrf, "weight_kg": "130"})
    page = auth_client.get("/nutrition/profile")
    assert "2 430" in page.text
    r = auth_client.post(
        "/nutrition/profile/apply-targets", data={"csrf_token": csrf}, follow_redirects=False
    )
    assert r.status_code == 303
    assert nutrition.get_targets(session, user.id).kcal == 2430


# --------------------------------------------------------------------------- body composition


def test_lean_mass_from_scale():
    assert body.lean_mass(130, 80, None) == pytest.approx(83.77, abs=0.01)  # muscle + bone
    assert body.lean_mass(100, 70, 30) == pytest.approx(70)  # body fat % wins when given
    assert body.lean_mass(100, None, None) is None


def test_weigh_in_rejects_impossible_muscle():
    with pytest.raises(ValueError):
        BodyWeightIn(weight_kg=80, muscle_kg=85)


def test_katch_mcardle_used_when_composition_known(session, user):
    svc.save_profile(
        session,
        user.id,
        ProfileIn(
            sex=Sex.male,
            birth_year=2002,
            height_cm=189,
            activity=Activity.desk_training,
            aim=Aim.cut_aggressive,
        ),
    )
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=130))
    assert svc.estimate(session, user.id).formula == "Mifflin-St Jeor"
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=130, muscle_kg=80))
    e = svc.estimate(session, user.id)
    assert e.formula == "Katch-McArdle" and e.lean_kg == pytest.approx(83.8)
    assert e.bmr == pytest.approx(2179, abs=2) and e.bmr_mifflin == 2366
    assert e.target_kcal == 2210  # 30% deficit cap
    assert e.protein_g == 195  # 2.3 g per kg lean mass
    c = body.composition(session, user.id)
    assert c.fat_pct == pytest.approx(35.6) and c.fat_kg == pytest.approx(46.2)


def test_muscle_trend_and_briefing_warning(session, user):
    from datetime import UTC, datetime, timedelta

    from app.core import clock
    from app.modules.dashboard.briefing import build_briefing

    t0 = datetime(2026, 3, 1, 7, 0, tzinfo=UTC)
    clock.freeze(t0)
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=130, muscle_kg=80))
    clock.freeze(t0 + timedelta(days=28))
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=126, muscle_kg=78))
    assert body.composition(session, user.id).muscle_delta_28d == pytest.approx(-2.0)
    lines = [line.text for line in build_briefing(session, user.id, "x").lines]
    assert any(line.startswith("Muscle mass down 2.0 kg") for line in lines)


@pytest.mark.parametrize(
    ("text", "muscle", "fat"),
    [
        ("weight 130 muscle 80", 80, None),
        ("130 kg 80 muscle", 80, None),
        ("w 130 mm 80 fat 35.5", 80, 35.5),
        ("weight 130 35%", None, 35),
        ("weight 130", None, None),
    ],
)
def test_weight_command_with_composition(session, user, text, muscle, fat):
    from app.assistant.commands import run

    r = run(session, user.id, text)
    assert r.changed, r.text
    [row] = body.list_weights(session, user.id)
    assert (row.weight_kg, row.muscle_kg, row.fat_pct) == (130, muscle, fat)


def test_weight_command_impossible_muscle(session, user):
    from app.assistant.commands import run

    r = run(session, user.id, "weight 80 muscle 90")
    assert not r.changed and "less than body weight" in r.text


def test_weight_page_shows_composition(auth_client, csrf):
    auth_client.post(
        "/training/weight", data={"csrf_token": csrf, "weight_kg": "130", "muscle_kg": "80"}
    )
    page = auth_client.get("/training/weight")
    assert "muscle 80.0 kg" in page.text and "Lean mass" in page.text
    assert "MUSCLE" in auth_client.get("/hud/panel/mass").text
