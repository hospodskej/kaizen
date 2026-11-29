from datetime import UTC, date, datetime

from app.core import clock
from app.web import hud


def test_day_bounds_respect_timezone():
    clock.configure("Europe/Prague")
    start, end = clock.day_bounds(date(2026, 7, 1))  # CEST, UTC+2
    assert start == datetime(2026, 6, 30, 22, 0, tzinfo=UTC)
    assert end == datetime(2026, 7, 1, 22, 0, tzinfo=UTC)


def test_frozen_clock_today_is_local():
    clock.configure("Europe/Prague")
    clock.freeze(datetime(2026, 1, 1, 23, 30, tzinfo=UTC))  # 00:30 local on Jan 2
    try:
        assert clock.today() == date(2026, 1, 2)
    finally:
        clock.freeze(None)


def test_number_formatting():
    assert hud.num(2140) == "2 140"
    assert hud.num(82.44, 1) == "82.4"
    assert hud.num(None) == "—"
    assert hud.signed(2.5) == "+2.5"
    assert hud.signed(-1) == "−1.0"
    assert hud.signed(0.01) == "±0"


def test_sparkline_points():
    assert hud.sparkline([1]) == ""
    pts = hud.sparkline([0, 10], w=100, h=20, pad=0).split()
    assert pts == ["0.0,20.0", "100.0,0.0"]


def test_pct_handles_missing_target():
    assert hud.pct(50, 0) == 0
    assert hud.pct(50, 100) == 0.5
