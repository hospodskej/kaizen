"""Pure helpers that turn numbers into SVG geometry / display strings for HUD templates."""

import math
from collections.abc import Sequence
from datetime import date

ARC_START = 135.0  # degrees, measured clockwise from 3 o'clock
ARC_SWEEP = 270.0


def pct(value: float | None, target: float | None) -> float:
    """Fraction value/target, not clamped (1.0 = on target). 0 when target missing."""
    if not value or not target:
        return 0.0
    return value / target


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def arc_ticks(
    n: int, cx: float, cy: float, r1: float, r2: float, major_every: int = 5
) -> list[dict[str, float | bool]]:
    """Tick marks along the 270° gauge arc."""
    ticks = []
    for i in range(n + 1):
        a = math.radians(ARC_START + ARC_SWEEP * i / n)
        major = i % major_every == 0
        inner = r1 - (2 if major else 0)
        ticks.append(
            {
                "x1": round(cx + inner * math.cos(a), 2),
                "y1": round(cy + inner * math.sin(a), 2),
                "x2": round(cx + r2 * math.cos(a), 2),
                "y2": round(cy + r2 * math.sin(a), 2),
                "major": major,
            }
        )
    return ticks


def arc_point(cx: float, cy: float, r: float, frac: float) -> dict[str, float]:
    a = math.radians(ARC_START + ARC_SWEEP * clamp01(frac))
    return {"x": round(cx + r * math.cos(a), 2), "y": round(cy + r * math.sin(a), 2)}


def sparkline(values: Sequence[float], w: float = 120, h: float = 32, pad: float = 3) -> str:
    """SVG polyline `points` attribute for a series (empty string if < 2 points)."""
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    step = (w - 2 * pad) / (len(values) - 1)
    pts = [
        f"{pad + i * step:.1f},{h - pad - (v - lo) / span * (h - 2 * pad):.1f}"
        for i, v in enumerate(values)
    ]
    return " ".join(pts)


def num(value: float | None, digits: int = 0) -> str:
    """Thin-space grouped number, e.g. 2 140 or 82.4. Em dash for None."""
    if value is None:
        return "—"
    s = f"{value:,.{digits}f}"
    return s.replace(",", " ")


def signed(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    if abs(value) < 0.5 * 10**-digits:
        return "±0"
    sign = "+" if value > 0 else "−"
    return f"{sign}{num(abs(value), digits)}"


def days_until(d: date, today: date) -> int:
    return (d - today).days


def t_minus(d: date, today: date) -> str:
    n = (d - today).days
    if n < 0:
        return f"T+{-n}d"
    if n == 0:
        return "T−0"
    return f"T−{n}d"
