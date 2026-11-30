from datetime import UTC, date, datetime, timedelta

import pytest

from app.core import clock
from app.core.errors import DomainError
from app.modules.dashboard.briefing import build_briefing
from app.modules.health.models import Activity, Aim, PhaseKind, Sex
from app.modules.health.schemas import BodyWeightIn, ProfileIn, PsmfPlanIn
from app.modules.health.services import body, nutrition, phases
from app.modules.health.services import profile as svc

MON = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)  # Monday 09:00 Prague


@pytest.fixture
def me(session, user):
    clock.freeze(MON)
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
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=130, muscle_kg=80))
    svc.apply_suggested_targets(session, user.id)
    return user


def test_psmf_macros():
    e = svc.compute(Sex.male, 24, 189, 130, Activity.desk_training, Aim.psmf, lean_kg=83.8)
    assert (e.protein_g, e.carbs_g, e.fat_g) == (195, 40, 25)
    assert e.target_kcal == 1160
    assert e.weekly_change_kg == pytest.approx(-1.82, abs=0.02)


def test_psmf_is_not_a_standing_aim():
    with pytest.raises(ValueError):
        ProfileIn(sex=Sex.male, birth_year=2002, height_cm=189, aim=Aim.psmf)


def test_plan_writes_targets_for_each_phase(session, me):
    start = date(2026, 3, 9)
    st = svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=start, weeks=8, break_weeks=2))
    assert st.day is None and st.total_days == 56 and st.next_label == "Diet break"
    brk_start = start + timedelta(weeks=8)
    after = brk_start + timedelta(weeks=2)
    assert nutrition.get_targets(session, me.id, date(2026, 3, 5)).kcal == 2210  # unchanged
    assert nutrition.get_targets(session, me.id, start).kcal == 1160
    assert nutrition.get_targets(session, me.id, brk_start).kcal == 3160  # maintenance
    assert nutrition.get_targets(session, me.id, after).kcal == 2210  # back to the cut
    assert svc.effective_aim(session, me.id, start + timedelta(days=3)) == Aim.psmf
    assert svc.effective_aim(session, me.id, brk_start) == Aim.maintain
    assert svc.effective_aim(session, me.id, after) == Aim.cut_aggressive


def test_plan_validation(session, me):
    with pytest.raises(DomainError):
        svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 3, 1)))  # past
    svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 3, 2)))
    with pytest.raises(DomainError):
        svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 6, 1)))  # overlap
    with pytest.raises(ValueError):
        PsmfPlanIn(start_date=date(2026, 3, 2), weeks=20)


def test_plan_requires_profile(session, user):
    with pytest.raises(DomainError):
        svc.plan_psmf(session, user.id, PsmfPlanIn(start_date=clock.today()))


def test_stop_running_psmf_starts_break_today(session, me):
    svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 3, 2), weeks=8, break_weeks=2))
    clock.freeze(MON + timedelta(days=20))
    msg = svc.stop_psmf(session, me.id)
    assert "Diet break" in msg
    today = clock.today()
    assert svc.effective_aim(session, me.id, today) == Aim.maintain
    assert nutrition.get_targets(session, me.id, today).kcal > 2500
    assert svc.effective_aim(session, me.id, today + timedelta(days=14)) == Aim.cut_aggressive
    psmf = next(p for p in phases.history(session, me.id) if p.kind == PhaseKind.psmf)
    assert psmf.end_date == today - timedelta(days=1)


def test_cancel_planned_psmf(session, me):
    svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 3, 16)))
    assert "cancelled" in svc.stop_psmf(session, me.id)
    assert phases.upcoming_or_active(session, me.id) == []
    assert nutrition.get_targets(session, me.id, date(2026, 3, 20)).kcal == 2210


def test_scale_muscle_drop_after_psmf_start_is_not_called_muscle_loss(session, me):
    svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 3, 3)))
    clock.freeze(MON + timedelta(days=24))
    body.log_weight(session, me.id, BodyWeightIn(weight_kg=124, muscle_kg=77.5))
    c = body.composition(session, me.id)
    assert c.muscle_delta_28d == pytest.approx(-2.5) and not c.muscle_delta_reliable
    texts = [line.text for line in build_briefing(session, me.id, "p").lines]
    assert any("glycogen and water" in t for t in texts)
    assert not any(t.startswith("Muscle mass down") for t in texts)


def test_briefing_phase_lines(session, me):
    svc.plan_psmf(session, me.id, PsmfPlanIn(start_date=date(2026, 3, 4), weeks=2, break_weeks=1))
    lines = lambda: [line.text for line in build_briefing(session, me.id, "p").lines]  # noqa: E731
    assert any(t.startswith("PSMF starts") for t in lines())
    clock.freeze(MON + timedelta(days=4))
    assert any(t.startswith("PSMF day 3 of 14") for t in lines())
    clock.freeze(MON + timedelta(days=16))  # Wed 18 Mar: first break day
    assert any(t.startswith("Diet break day 1 of 7") for t in lines())


def test_profile_page_and_routes(auth_client, csrf, session, user):
    auth_client.post(
        "/nutrition/profile",
        data={
            "csrf_token": csrf,
            "sex": "male",
            "birth_year": "2002",
            "height_cm": "189",
            "activity": "desk_training",
            "aim": "cut_aggressive",
        },
    )
    auth_client.post(
        "/training/weight", data={"csrf_token": csrf, "weight_kg": "130", "muscle_kg": "80"}
    )
    page = auth_client.get("/nutrition/profile")
    assert "PSMF block" in page.text and "Plan PSMF block" in page.text
    assert 'value="psmf"' not in page.text  # not offered as a standing aim
    start = clock.today().isoformat()
    r = auth_client.post(
        "/nutrition/profile/psmf",
        data={"csrf_token": csrf, "start_date": start, "weeks": "8", "break_weeks": "2"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    page = auth_client.get("/nutrition/profile")
    assert "Day 1" in page.text and "End PSMF now" in page.text
    assert "PSMF d1/56" in auth_client.get("/").text
    r = auth_client.post(
        "/nutrition/profile/psmf/stop", data={"csrf_token": csrf}, follow_redirects=False
    )
    assert r.status_code == 303


def test_profile_file_psmf(session, user, tmp_path):
    from app.seed.profile import apply, load_file

    f = tmp_path / "p.toml"
    f.write_text(
        '[account]\nusername = "x"\n'
        '[body]\nsex = "male"\nbirth_year = 2002\nheight_cm = 189\nweight_kg = 130\n'
        'muscle_kg = 80\nactivity = "desk_training"\naim = "cut_aggressive"\n'
        f"[psmf]\nstart = {(clock.today() + timedelta(days=7)).isoformat()}\nweeks = 6\n"
    )
    lines = apply(session, user, load_file(f))
    assert any(line.startswith("PSMF:") for line in lines)
    st = svc.phase_status(session, user.id)
    assert st.total_days == 42
    again = apply(session, user, load_file(f))
    assert any("already planned" in line for line in again)
