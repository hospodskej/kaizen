"""Single source of 'now' and of local-day boundaries.

All datetimes are stored in UTC. "Today" and day boundaries are computed in the configured
time zone. Tests freeze time with `freeze(dt)`.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

_tz: ZoneInfo = ZoneInfo("UTC")
_now: Callable[[], datetime] = lambda: datetime.now(UTC)  # noqa: E731


def configure(tz_name: str) -> None:
    global _tz
    _tz = ZoneInfo(tz_name)


def freeze(dt: datetime | None) -> None:
    """Freeze the clock at `dt` (aware) or restore the real clock with None."""
    global _now
    if dt is None:
        _now = lambda: datetime.now(UTC)  # noqa: E731
    else:
        fixed = dt.astimezone(UTC)
        _now = lambda: fixed  # noqa: E731


@contextmanager
def preserved() -> Iterator[datetime]:
    """Run a block that may freeze the clock; restore the previous clock afterwards.

    Yields the 'now' at entry so the block can return to it between freezes.
    """
    global _now
    previous = _now
    try:
        yield previous()
    finally:
        _now = previous


def tz() -> ZoneInfo:
    return _tz


def now_utc() -> datetime:
    return _now()


def now_local() -> datetime:
    return _now().astimezone(_tz)


def today() -> date:
    return now_local().date()


def to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(_tz)


def local_to_utc(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=_tz).astimezone(UTC)


def day_bounds(d: date) -> tuple[datetime, datetime]:
    """UTC [start, end) of the local calendar day `d`."""
    start = datetime.combine(d, time.min, tzinfo=_tz)
    end = datetime.combine(d + timedelta(days=1), time.min, tzinfo=_tz)
    return start.astimezone(UTC), end.astimezone(UTC)


def range_bounds(first: date, last: date) -> tuple[datetime, datetime]:
    """UTC [start, end) covering local days first..last inclusive."""
    return day_bounds(first)[0], day_bounds(last)[1]
