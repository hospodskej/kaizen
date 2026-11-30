"""Public facade of the health module. Other modules import only from here."""

from app.modules.health.schemas import (
    DaySummary,
    LiftProgress,
    Macros,
    PersonalRecord,
    WeightTrend,
    WorkoutSummary,
)
from app.modules.health.services.body import composition, log_weight
from app.modules.health.services.body import trend as weight_trend
from app.modules.health.services.nutrition import (
    average_daily,
    day_summary,
    get_targets,
    log_meal,
    search_foods,
    suggested_grams,
    target_macros,
)
from app.modules.health.services.profile import estimate as energy_estimate
from app.modules.health.services.profile import phase_status, target_drift
from app.modules.health.services.training import (
    get_active_session,
    key_lift_progress,
    last_workout,
    list_routines,
    recent_prs,
)

__all__ = [
    "DaySummary",
    "LiftProgress",
    "Macros",
    "PersonalRecord",
    "WeightTrend",
    "WorkoutSummary",
    "average_daily",
    "composition",
    "day_summary",
    "energy_estimate",
    "get_active_session",
    "get_targets",
    "key_lift_progress",
    "last_workout",
    "list_routines",
    "log_meal",
    "log_weight",
    "phase_status",
    "recent_prs",
    "search_foods",
    "suggested_grams",
    "target_drift",
    "target_macros",
    "weight_trend",
]
