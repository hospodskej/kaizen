from datetime import UTC, datetime, timedelta

import pytest

from app.core import clock, metrics
from app.core.errors import DomainError, NotFound
from app.modules.health.schemas import (
    BodyWeightIn,
    ExerciseIn,
    RoutineIn,
    RoutineItemIn,
    SetIn,
)
from app.modules.health.services import body
from app.modules.health.services import training as svc

T0 = datetime(2026, 3, 2, 17, 0, tzinfo=UTC)


@pytest.fixture
def ex(session, user):
    svc.ensure_starter_exercises(session, user.id)
    return svc.find_exercise(session, user.id, "Bench press")


def _workout(session, user, ex, at, sets, routine_id=None):
    clock.freeze(at)
    ws = svc.start_session(session, user.id, routine_id)
    for i, (w, r) in enumerate(sets):
        clock.freeze(at + timedelta(minutes=3 * (i + 1)))
        svc.log_set(session, user.id, ws.id, SetIn(exercise_id=ex.id, weight_kg=w, reps=r))
    clock.freeze(at + timedelta(minutes=3 * len(sets) + 1))
    return svc.finish_session(session, user.id, ws.id)


def test_e1rm():
    assert svc.e1rm(100, 1) == 100
    assert svc.e1rm(100, 5) == pytest.approx(116.67, abs=0.01)
    assert svc.e1rm(100, 15) is None
    assert svc.e1rm(0, 5) is None


def test_starter_exercises_once(session, user):
    assert svc.ensure_starter_exercises(session, user.id) > 0
    assert svc.ensure_starter_exercises(session, user.id) == 0
    keys = [e.name for e in svc.list_exercises(session, user.id) if e.is_key_lift]
    assert "Bench press" in keys and "Deadlift" in keys


def test_duplicate_exercise_name_rejected(session, user, ex):
    with pytest.raises(DomainError):
        svc.create_exercise(session, user.id, ExerciseIn(name="bench PRESS"))


def test_rpe_half_steps():
    SetIn(exercise_id=1, weight_kg=50, reps=5, rpe=8.5)
    with pytest.raises(ValueError):
        SetIn(exercise_id=1, weight_kg=50, reps=5, rpe=8.3)


def test_routine_items_order_and_validation(session, user, ex):
    ohp = svc.find_exercise(session, user.id, "Overhead press")
    r = svc.create_routine(
        session,
        user.id,
        RoutineIn(name="Push A"),
        [
            RoutineItemIn(exercise_id=ex.id),
            RoutineItemIn(exercise_id=ohp.id, rep_min=5, rep_max=8),
        ],
    )
    assert [i.exercise.name for i in r.items] == ["Bench press", "Overhead press"]
    svc.move_routine_item(session, user.id, r.items[1].id, -1)
    session.refresh(r)
    assert [i.exercise.name for i in r.items] == ["Overhead press", "Bench press"]
    with pytest.raises(ValueError):
        RoutineItemIn(exercise_id=ex.id, rep_min=10, rep_max=5)


def test_only_one_active_session(session, user, ex):
    a = svc.start_session(session, user.id)
    b = svc.start_session(session, user.id)
    assert a.id == b.id


def test_session_blocks_show_last_time_and_suggest_progression(session, user, ex):
    r = svc.create_routine(
        session,
        user.id,
        RoutineIn(name="Push"),
        [RoutineItemIn(exercise_id=ex.id, target_sets=3, rep_min=8, rep_max=10)],
    )
    _workout(session, user, ex, T0, [(80, 10), (80, 10), (80, 10)], r.id)
    clock.freeze(T0 + timedelta(days=3))
    ws = svc.start_session(session, user.id, r.id)
    [block] = svc.session_blocks(session, user.id, ws)
    assert [(s.weight_kg, s.reps) for s in block.last_time] == [(80, 10)] * 3
    assert block.suggestion == (82.5, 8)  # hit top of range → add load, back to rep_min


def test_volume_delta_vs_previous_same_routine(session, user, ex):
    r = svc.create_routine(session, user.id, RoutineIn(name="Push"))
    _workout(session, user, ex, T0, [(100, 5)] * 2, r.id)
    second = _workout(session, user, ex, T0 + timedelta(days=2), [(100, 5)] * 3, r.id)
    s = svc.summarize(session, user.id, second)
    assert s.sets == 3 and s.volume_kg == 1500
    assert s.volume_delta_pct == pytest.approx(50)


def test_finish_long_forgotten_session_ends_at_last_set(session, user, ex):
    clock.freeze(T0)
    ws = svc.start_session(session, user.id)
    clock.freeze(T0 + timedelta(minutes=10))
    svc.log_set(session, user.id, ws.id, SetIn(exercise_id=ex.id, weight_kg=50, reps=5))
    clock.freeze(T0 + timedelta(hours=5))
    ws = svc.finish_session(session, user.id, ws.id)
    assert ws.ended_at == T0 + timedelta(minutes=10)


def test_pr_only_against_earlier_sessions(session, user, ex):
    first = _workout(session, user, ex, T0, [(80, 5), (85, 5)])
    assert not any(svc.is_pr(session, user.id, s) for s in first.sets)  # nothing to beat yet
    second = _workout(session, user, ex, T0 + timedelta(days=2), [(90, 5)])
    assert svc.is_pr(session, user.id, second.sets[0])
    prs = svc.recent_prs(session, user.id, days=7)
    assert prs and prs[0].exercise == "Bench press" and prs[0].weight_kg == 90


def test_key_lift_progress(session, user, ex):
    for i, w in enumerate((80, 82.5, 85)):
        _workout(session, user, ex, T0 + timedelta(days=3 * i), [(w, 5)])
    clock.freeze(T0 + timedelta(days=7))
    [lift] = [p for p in svc.key_lift_progress(session, user.id) if p.name == "Bench press"]
    assert lift.series == [round(svc.e1rm(w, 5), 1) for w in (80, 82.5, 85)]
    assert lift.delta == pytest.approx(lift.series[-1] - lift.series[0], abs=0.1)


def test_cannot_touch_other_users_sets(session, user, ex):
    from app.security.service import create_user

    ws = _workout(session, user, ex, T0, [(50, 5)])
    other = create_user(session, "intruder", "another long password")
    with pytest.raises(NotFound):
        svc.delete_set(session, other.id, ws.sets[0].id)
    with pytest.raises(NotFound):
        svc.log_set(session, other.id, ws.id, SetIn(exercise_id=ex.id, weight_kg=1, reps=1))


def test_weight_trend_averages_and_deltas(session, user):
    today = datetime(2026, 3, 30, 7, 0, tzinfo=UTC)
    for d in range(40):
        clock.freeze(today - timedelta(days=d))
        body.log_weight(session, user.id, BodyWeightIn(weight_kg=80 + d * 0.1))
    clock.freeze(today)
    t = body.trend(session, user.id, days=28)
    assert t.latest == 80
    assert t.avg7 == pytest.approx(80.3)
    assert t.delta_7d == pytest.approx(-0.7)
    assert t.delta_28d == pytest.approx(-2.8)
    assert len(t.labels) == len(t.values) == len(t.avg_series) == 28


def test_future_weigh_in_rejected(session, user):
    clock.freeze(T0)
    with pytest.raises(DomainError):
        body.log_weight(
            session, user.id, BodyWeightIn(weight_kg=80, measured_at=T0 + timedelta(days=1))
        )


def test_metric_providers(session, user, ex):
    _workout(session, user, ex, T0, [(100, 5)])
    body.log_weight(session, user.id, BodyWeightIn(weight_kg=81.5))
    p = metrics.get("health.lift_e1rm")
    assert p.needs_ref
    assert p.read(session, user.id, ex.id) == pytest.approx(116.7)
    assert metrics.get("health.lift_top_set").read(session, user.id, ex.id) == 100
    assert metrics.get("health.body_weight").read(session, user.id, None) == pytest.approx(81.5)
    assert metrics.get("health.workouts_7d").read(session, user.id, None) == 1


# --------------------------------------------------------------------------- routes


def test_full_workout_via_http(auth_client, csrf, session, user):
    r = auth_client.get("/training")
    assert r.status_code == 200
    ex = svc.find_exercise(session, user.id, "Back squat")
    r = auth_client.post("/training/sessions", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    url = r.headers["location"]
    sid = int(url.rsplit("/", 1)[1])
    r = auth_client.post(
        f"/training/sessions/{sid}/sets",
        data={
            "csrf_token": csrf,
            "exercise_id": ex.id,
            "weight_kg": "100",
            "reps": "5",
            "rpe": "8",
        },
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert "Back squat".upper() in r.text.upper() and 'hx-swap-oob="true"' in r.text
    bad = auth_client.post(
        f"/training/sessions/{sid}/sets",
        data={"csrf_token": csrf, "exercise_id": ex.id, "weight_kg": "100", "reps": "0"},
        headers={"HX-Request": "true"},
    )
    assert bad.status_code == 200 and "flash--error" in bad.text
    r = auth_client.post(
        f"/training/sessions/{sid}/finish", data={"csrf_token": csrf}, follow_redirects=False
    )
    assert r.status_code == 303


def test_training_pages_render(auth_client, csrf, session, user):
    auth_client.get("/training")
    ex = svc.find_exercise(session, user.id, "Deadlift")
    r = svc.create_routine(
        session, user.id, RoutineIn(name="Pull"), [RoutineItemIn(exercise_id=ex.id)]
    )
    for url in (
        "/training",
        "/training/exercises",
        "/training/exercises/new",
        f"/training/exercises/{ex.id}",
        "/training/routines",
        f"/training/routines/{r.id}",
        "/training/weight",
        "/log",
    ):
        assert auth_client.get(url).status_code == 200, url


def test_weight_form(auth_client, csrf):
    r = auth_client.post(
        "/training/weight",
        data={"csrf_token": csrf, "weight_kg": "82.4", "return_to": "/log"},
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"] == "/log"
    assert "82.4" in auth_client.get("/training/weight").text
