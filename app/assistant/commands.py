"""Deterministic command grammar for the command bar.

Examples:
    200g chicken breast        log a meal (best-matching food, your most-logged first)
    chicken 150                same, grams last
    weight 82.4                log body weight
    task essay draft fri #uni  add a task (dates parsed like the quick-add field)
    help                       list what I understand

Every command returns a Reply. Phase 3 will route anything unmatched to the AI assistant.
"""

import re
from dataclasses import dataclass, field

from pydantic import ValidationError
from sqlmodel import Session

from app.core import clock
from app.core.errors import DomainError
from app.modules.health import api as health
from app.modules.health.schemas import BodyWeightIn, MealEntryIn
from app.modules.planner import api as planner

NUM = r"(\d+(?:[.,]\d+)?)"
HELP_EXAMPLES = [
    "200g chicken breast",
    "oats 80",
    "weight 82.4",
    "weight 130 muscle 80",
    "task essay draft fri #uni",
    "today",
]


@dataclass
class Reply:
    text: str
    tone: str = "ok"  # ok | info | warn | alert
    changed: bool = False  # data was written → refresh the HUD panels
    link: tuple[str, str] | None = None  # (label, href)
    hints: list[str] = field(default_factory=list)


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def _log_food(db: Session, uid: int, query: str, grams: float) -> Reply:
    query = query.strip().removeprefix("of ").strip()
    foods = health.search_foods(db, uid, query, limit=5)
    if not foods:
        return Reply(
            f"I couldn't find a food matching “{query}”.",
            "warn",
            link=("Create it", "/nutrition/foods/new"),
        )
    food = foods[0]
    try:
        entry = health.log_meal(db, uid, MealEntryIn(food_id=food.id, grams=grams))
    except (DomainError, ValueError) as exc:
        return Reply(str(getattr(exc, "message", exc)), "warn")
    left = ""
    s = health.day_summary(db, uid)
    if s.target:
        kcal_left = s.target.kcal - s.totals.kcal
        left = (
            f" {kcal_left:,.0f} kcal left today."
            if kcal_left >= 0
            else f" {-kcal_left:,.0f} kcal over today."
        )
    alt = f" (other matches: {', '.join(f.name for f in foods[1:3])})" if len(foods) > 1 else ""
    return Reply(
        f"Logged {grams:g} g {food.name} as {entry.meal_type.value}: "
        f"{entry.kcal:.0f} kcal, {entry.protein:.0f} g protein.{left}{alt}",
        changed=True,
        link=("Edit", f"/nutrition/entries/{entry.id}"),
    )


MUSCLE_RE = re.compile(
    rf"(?:muscle|mm|svaly)\s*[:=]?\s*{NUM}|{NUM}\s*(?:kg)?\s*(?:muscle|mm)", re.I
)
FAT_RE = re.compile(rf"(?:fat|bf|tuk)\s*[:=]?\s*{NUM}\s*%?|{NUM}\s*%\s*(?:fat|bf)?", re.I)


def _composition(rest: str) -> tuple[float | None, float | None]:
    muscle = fat = None
    if m := MUSCLE_RE.search(rest):
        muscle = _num(m[1] or m[2])
    if m := FAT_RE.search(rest):
        fat = _num(m[1] or m[2])
    return muscle, fat


def _log_weight(db: Session, uid: int, kg: float, rest: str = "") -> Reply:
    muscle, fat = _composition(rest)
    try:
        health.log_weight(db, uid, BodyWeightIn(weight_kg=kg, muscle_kg=muscle, fat_pct=fat))
    except ValidationError as exc:
        return Reply(exc.errors()[0]["msg"].removeprefix("Value error, "), "warn")
    except DomainError as exc:
        return Reply(exc.message, "warn")
    t = health.weight_trend(db, uid, days=14)
    trend = ""
    if t.delta_7d is not None:
        trend = f" 7-day average {t.avg7:.1f} kg ({t.delta_7d:+.1f} this week)."
    comp = ""
    if muscle is not None or fat is not None:
        c = health.composition(db, uid)
        parts = []
        if muscle is not None:
            parts.append(f"muscle {muscle:g} kg")
        if fat is not None:
            parts.append(f"fat {fat:g}%")
        comp = f" ({', '.join(parts)}"
        comp += f"; lean mass ≈ {c.lean_kg:.1f} kg)" if c else ")"
    return Reply(f"Logged {kg:g} kg{comp}.{trend}", changed=True)


def _add_task(db: Session, uid: int, text: str) -> Reply:
    p = planner.parse_task(text, clock.today())
    data = planner.TaskIn(
        title=p.title[:200],
        due_date=p.due_date,
        due_time=p.due_time,
        **({"category": p.category} if p.category else {}),
    )
    t = planner.create_task(db, uid, data)
    when = ""
    if t.due_date:
        when = f", due {t.due_date.strftime('%a %d %b')}"
        if t.due_time:
            when += f" {t.due_time.strftime('%H:%M')}"
    return Reply(
        f"Task added: “{t.title}”{when} [{t.category.value}].",
        changed=True,
        link=("Edit", f"/plan/tasks/{t.id}"),
    )


def _today(db: Session, uid: int) -> Reply:
    s = health.day_summary(db, uid)
    d = planner.deadlines(db, uid, days=0)
    parts = [f"{s.totals.kcal:,.0f} kcal and {s.totals.protein:.0f} g protein so far"]
    if s.target:
        parts[0] += f" of {s.target.kcal:,.0f} / {s.target.protein:.0f}"
    due = len(d.today) + len(d.overdue)
    parts.append(f"{due} task{'s' if due != 1 else ''} due or overdue")
    return Reply("Today: " + "; ".join(parts) + ".", "info")


PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(?:help|\?|commands)$", re.I), "help"),
    (re.compile(r"^(?:today|status|summary)$", re.I), "today"),
    (re.compile(rf"^(?:weight|weigh(?:ed)?|bw|w)\s*[:=]?\s*{NUM}\s*(?:kg)?(.*)$", re.I), "weight"),
    (re.compile(rf"^{NUM}\s*kg((?:\s+.*)?)$", re.I), "weight"),
    (re.compile(r"^(?:task|todo|to-do|remind me to|t)\s*[:]?\s+(.+)$", re.I), "task"),
    (re.compile(rf"^(?:log|ate|eat|had)?\s*{NUM}\s*(?:g|gr|grams?)\s+(.+)$", re.I), "food_gq"),
    (re.compile(rf"^(?:log|ate|eat|had)?\s*(.+?)\s+{NUM}\s*(?:g|gr|grams?)?$", re.I), "food_qg"),
]


def run(db: Session, uid: int, text: str) -> Reply:
    text = " ".join(text.split())[:200].lstrip("/").strip()
    if not text:
        return Reply("Type a command, or “help”.", "info", hints=HELP_EXAMPLES)
    for pattern, kind in PATTERNS:
        m = pattern.match(text)
        if not m:
            continue
        if kind == "help":
            return Reply("Here's what I understand so far:", "info", hints=HELP_EXAMPLES)
        if kind == "today":
            return _today(db, uid)
        if kind == "weight":
            return _log_weight(db, uid, _num(m[1]), m[2] or "")
        if kind == "task":
            return _add_task(db, uid, m[1])
        if kind == "food_gq":
            return _log_food(db, uid, m[2], _num(m[1]))
        if kind == "food_qg":
            return _log_food(db, uid, m[1], _num(m[2]))
    return Reply(
        "I don't understand that yet. Full conversation arrives with the AI assistant. "
        "For now, try one of these:",
        "info",
        hints=HELP_EXAMPLES,
    )
