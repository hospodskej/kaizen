"""Tiny natural-language parser for quick task entry: 'Call mum fri 18:00 #personal'.

Deterministic and dependency-free. The Phase 3 AI assistant can replace or complement it.
"""

import re
from dataclasses import dataclass
from datetime import date, time, timedelta

from app.modules.planner.models import Category

WEEKDAYS = {
    "mon": 0,
    "monday": 0,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "wed": 2,
    "wednesday": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "fri": 4,
    "friday": 4,
    "sat": 5,
    "saturday": 5,
    "sun": 6,
    "sunday": 6,
}
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
CATEGORY_WORDS = {
    "work": Category.work,
    "job": Category.work,
    "uni": Category.uni,
    "school": Category.uni,
    "study": Category.uni,
    "personal": Category.personal,
    "home": Category.personal,
}


@dataclass
class ParsedTask:
    title: str
    due_date: date | None = None
    due_time: time | None = None
    category: Category | None = None


def _next_weekday(today: date, weekday: int, force_next: bool = False) -> date:
    days = (weekday - today.weekday()) % 7
    if days == 0 and force_next:
        days = 7
    return today + timedelta(days=days)


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _future(today: date, m: int, d: int, y: int | None) -> date | None:
    if y is not None:
        return _safe_date(y if y > 99 else 2000 + y, m, d)
    candidate = _safe_date(today.year, m, d)
    # A date up to a month back is a missed deadline (overdue); further back means next year.
    if candidate and candidate < today - timedelta(days=30):
        candidate = _safe_date(today.year + 1, m, d)
    return candidate


def parse_task(text: str, today: date) -> ParsedTask:
    """Pull a date, time and category out of free text; the rest is the title."""
    words = text.strip().split()
    out = ParsedTask(title="")
    keep: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        lw = w.lower().strip(",.")
        nxt = words[i + 1].lower().strip(",.") if i + 1 < len(words) else ""
        consumed = 1
        if lw.startswith(("#", "@")) and lw[1:] in CATEGORY_WORDS:
            out.category = CATEGORY_WORDS[lw[1:]]
        elif out.due_date is None and lw in ("today", "tonight", "tod"):
            out.due_date = today
        elif out.due_date is None and lw in ("tomorrow", "tmr", "tmrw", "tom"):
            out.due_date = today + timedelta(days=1)
        elif out.due_date is None and lw == "next" and nxt == "week":
            out.due_date = _next_weekday(today, 0, force_next=True)
            consumed = 2
        elif out.due_date is None and lw == "next" and nxt in WEEKDAYS:
            out.due_date = _next_weekday(today, WEEKDAYS[nxt], force_next=True)
            consumed = 2
        elif out.due_date is None and lw in ("on", "by", "due") and nxt in WEEKDAYS:
            out.due_date = _next_weekday(today, WEEKDAYS[nxt])
            consumed = 2
        elif out.due_date is None and lw in WEEKDAYS:
            out.due_date = _next_weekday(today, WEEKDAYS[lw])
        elif (
            out.due_date is None
            and lw == "in"
            and re.fullmatch(r"\d{1,3}", nxt)
            and i + 2 < len(words)
        ):
            unit = words[i + 2].lower().strip(",.")
            n = int(nxt)
            if unit.startswith("day"):
                out.due_date, consumed = today + timedelta(days=n), 3
            elif unit.startswith("week"):
                out.due_date, consumed = today + timedelta(weeks=n), 3
            else:
                keep.append(w)
        elif out.due_date is None and (m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", lw)):
            out.due_date = _safe_date(int(m[1]), int(m[2]), int(m[3]))
            if out.due_date is None:
                keep.append(w)
        elif out.due_date is None and (
            # European d.m. or d.m.yyyy: the trailing dot/year tells it apart from "2.5 kg".
            m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", w.lower().rstrip(","))
        ):
            out.due_date = _future(today, int(m[2]), int(m[1]), int(m[3]) if m[3] else None)
            if out.due_date is None:
                keep.append(w)
        elif out.due_date is None and (m := re.fullmatch(r"(\d{1,2})/(\d{1,2})", lw)):
            out.due_date = _future(today, int(m[2]), int(m[1]), None)  # day/month
            if out.due_date is None:
                keep.append(w)
        elif out.due_date is None and lw[:3] in MONTHS and re.fullmatch(r"\d{1,2}", nxt):
            out.due_date, consumed = _future(today, MONTHS[lw[:3]], int(nxt), None), 2
        elif out.due_date is None and re.fullmatch(r"\d{1,2}", lw) and nxt[:3] in MONTHS:
            out.due_date, consumed = _future(today, MONTHS[nxt[:3]], int(lw), None), 2
        elif out.due_time is None and (m := re.fullmatch(r"(?:at\s)?(\d{1,2}):(\d{2})", lw)):
            if int(m[1]) < 24 and int(m[2]) < 60:
                out.due_time = time(int(m[1]), int(m[2]))
            else:
                keep.append(w)
        elif out.due_time is None and lw == "at" and re.fullmatch(r"\d{1,2}(:\d{2})?", nxt):
            h, _, mm = nxt.partition(":")
            if int(h) < 24 and (not mm or int(mm) < 60):
                out.due_time, consumed = time(int(h), int(mm or 0)), 2
            else:
                keep.append(w)
        else:
            keep.append(w)
        i += consumed
    out.title = " ".join(keep).strip(" ,-") or text.strip()
    return out
