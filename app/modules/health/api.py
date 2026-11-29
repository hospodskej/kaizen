"""Public facade of the health module. Other modules import only from here."""

from app.modules.health.schemas import DaySummary, Macros
from app.modules.health.services.nutrition import (
    average_daily,
    day_summary,
    get_targets,
    target_macros,
)

__all__ = [
    "DaySummary",
    "Macros",
    "average_daily",
    "day_summary",
    "get_targets",
    "target_macros",
]
