"""Import every table so SQLModel.metadata is complete (used by Alembic and tests)."""

from app.modules.health import models as health_models  # noqa: F401
from app.modules.planner import models as planner_models  # noqa: F401
from app.security import models as security_models  # noqa: F401
