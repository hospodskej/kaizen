from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.core import clock, metrics
from app.core.errors import DomainError, NotFound
from app.modules.planner import services as svc
from app.modules.planner.models import Category, GoalStatus
from app.modules.planner.parsing import parse_task
from app.modules.planner.schemas import GoalIn, TaskIn

TODAY = date(2026, 3, 11)  # Wednesday
NOW = datetime(2026, 3, 11, 9, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "title", "due", "at", "cat"),
    [
        ("Call mum tomorrow 18:00", "Call mum", date(2026, 3, 12), time(18), None),
        ("Essay draft fri #uni", "Essay draft", date(2026, 3, 13), None, Category.uni),
        ("Standup wed", "Standup", TODAY, None, None),
        ("Report next wed @work", "Report", date(2026, 3, 18), None, Category.work),
        ("Plan sprint next week", "Plan sprint", date(2026, 3, 16), None, None),
        ("Dentist in 3 days at 9", "Dentist", date(2026, 3, 14), time(9), None),
        ("Pay rent 1.4.", "Pay rent", date(2026, 4, 1), None, None),
        ("Tax return 2026-04-30", "Tax return", date(2026, 4, 30), None, None),
        ("Birthday gift dec 5", "Birthday gift", date(2026, 12, 5), None, None),
        ("Old thing 1.1.", "Old thing", date(2027, 1, 1), None, None),  # long past → next year
        ("Missed 5.3.", "Missed", date(2026, 3, 5), None, None),  # recent past → overdue
        ("Buy 2 kg rice", "Buy 2 kg rice", None, None, None),
        ("Fix bug 31.2.", "Fix bug 31.2.", None, None, None),  # invalid date stays text
        ("Buy 2.5 kg flour", "Buy 2.5 kg flour", None, None, None),  # decimal ≠ date
        ("Meet at 25:00", "Meet at 25:00", None, None, None),
    ],
)
def test_parse_task(text, title, due, at, cat):
    p = parse_task(text, TODAY)
    assert (p.title, p.due_date, p.due_time, p.category) == (title, due, at, cat)


def test_deadline_buckets(session, user):
    clock.configure("Europe/Prague")
    clock.freeze(NOW)
    for title, offset in [("late", -2), ("now", 0), ("soon", 3), ("far", 20)]:
        svc.create_task(session, user.id, TaskIn(title=title, due_date=TODAY + timedelta(offset)))
    svc.create_task(session, user.id, TaskIn(title="someday"))
    d = svc.deadlines(session, user.id, days=7)
    assert [t.title for t in d.overdue] == ["late"]
    assert [t.title for t in d.today] == ["now"]
    assert [t.title for t in d.upcoming] == ["soon"]
    groups = {g.key: [t.title for t in g.tasks] for g in svc.grouped_tasks(session, user.id)}
    assert groups == {
        "overdue": ["late"],
        "today": ["now"],
        "week": ["soon"],
        "later": ["far"],
        "someday": ["someday"],
    }


def test_toggle_done_and_stats(session, user):
    clock.freeze(NOW)
    t = svc.create_task(session, user.id, TaskIn(title="x", due_date=TODAY - timedelta(1)))
    assert svc.completion_stats(session, user.id) == (0, 1)
    t = svc.set_done(session, user.id, t.id)
    assert t.done and t.done_at == NOW
    assert svc.completion_stats(session, user.id) == (1, 0)
    t = svc.set_done(session, user.id, t.id)
    assert not t.done and t.done_at is None


def test_external_upsert_is_idempotent(session, user):
    a = svc.upsert_external_task(session, user.id, "gcal", "evt-1", TaskIn(title="Exam"))
    b = svc.upsert_external_task(
        session, user.id, "gcal", "evt-1", TaskIn(title="Exam (moved)", due_date=TODAY)
    )
    assert a.id == b.id and b.title == "Exam (moved)"


def test_tasks_are_private(session, user):
    from app.security.service import create_user

    t = svc.create_task(session, user.id, TaskIn(title="mine"))
    other = create_user(session, "other", "another long password")
    with pytest.raises(NotFound):
        svc.set_done(session, other.id, t.id)


def test_manual_goal_progress_and_pace(session, user):
    clock.freeze(NOW)
    g = svc.create_goal(
        session,
        user.id,
        GoalIn(
            title="Read books",
            unit="books",
            start_value=0,
            target_value=20,
            current_value=5,
            deadline=TODAY + timedelta(days=100),
        ),
    )
    clock.freeze(NOW + timedelta(days=50))
    v = svc.goal_view(session, user.id, g)
    assert v.frac == pytest.approx(0.25)
    assert v.expected_frac == pytest.approx(0.5)
    assert v.pace == "behind"
    g = svc.set_goal_progress(session, user.id, g.id, 20)
    v = svc.goal_view(session, user.id, g)
    assert v.reached and v.pace == "done"


def test_decreasing_goal(session, user):
    g = svc.create_goal(
        session,
        user.id,
        GoalIn(title="Cut", unit="kg", start_value=85, target_value=80, current_value=82),
    )
    v = svc.goal_view(session, user.id, g)
    assert v.frac == pytest.approx(0.6)
    assert not v.reached


def test_linked_goal_reads_registry(session, user):
    metrics.register(metrics.MetricProvider("test.fixed", "Fixed", "u", lambda s, u, r: 42.0))
    g = svc.create_goal(
        session, user.id, GoalIn(title="To 50", target_value=50, source="test.fixed")
    )
    assert g.start_value == 42  # baseline defaults to the current reading
    v = svc.goal_view(session, user.id, g)
    assert v.linked and v.current == 42 and v.frac == 0
    with pytest.raises(DomainError):
        svc.set_goal_progress(session, user.id, g.id, 45)


def test_linked_goal_needs_ref(session, user):
    with pytest.raises(DomainError):
        svc.create_goal(
            session, user.id, GoalIn(title="Bench", target_value=110, source="health.lift_e1rm")
        )
    with pytest.raises(DomainError):
        svc.create_goal(session, user.id, GoalIn(title="?", target_value=1, source="nope"))


def test_goal_with_missing_provider_degrades(session, user):
    from app.modules.planner.models import Goal

    g = Goal(user_id=user.id, title="ghost", start_value=0, target_value=1, source="gone.metric")
    session.add(g)
    session.commit()
    v = svc.goal_view(session, user.id, g)
    assert v.current is None and v.source_label == "source unavailable"


def test_goal_status(session, user):
    g = svc.create_goal(session, user.id, GoalIn(title="x", start_value=0, target_value=1))
    g = svc.set_goal_status(session, user.id, g.id, GoalStatus.achieved)
    assert g.achieved_at is not None
    assert svc.list_goals(session, user.id) == []


# --------------------------------------------------------------------------- routes


def test_quick_add_parses_text(auth_client, csrf, session, user):
    r = auth_client.post(
        "/plan/tasks",
        data={"csrf_token": csrf, "title": "Lab report tomorrow #uni"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    [t] = svc.open_tasks(session, user.id)
    assert t.title == "Lab report" and t.category == Category.uni
    assert t.due_date == clock.today() + timedelta(days=1)


def test_toggle_via_htmx(auth_client, csrf, session, user):
    t = svc.create_task(session, user.id, TaskIn(title="ping"))
    r = auth_client.post(
        f"/plan/tasks/{t.id}/toggle", data={"csrf_token": csrf}, headers={"HX-Request": "true"}
    )
    assert r.status_code == 200 and "is-done" in r.text


def test_goal_form_roundtrip(auth_client, csrf, session, user):
    r = auth_client.post(
        "/plan/goals",
        data={
            "csrf_token": csrf,
            "title": "Cut to 80",
            "source": "manual",
            "start_value": "85",
            "target_value": "80",
            "current_value": "83",
            "unit": "kg",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    page = auth_client.get("/plan/goals")
    assert "Cut to 80" in page.text and "40" in page.text


def test_planner_pages_render(auth_client, session, user):
    t = svc.create_task(session, user.id, TaskIn(title="a", due_date=clock.today()))
    g = svc.create_goal(session, user.id, GoalIn(title="g", start_value=0, target_value=1))
    for url in (
        "/plan",
        "/plan?category=uni",
        "/plan?category=bogus",
        "/plan/goals",
        "/plan/goals/new",
        f"/plan/tasks/{t.id}",
        f"/plan/goals/{g.id}",
    ):
        assert auth_client.get(url).status_code == 200, url
