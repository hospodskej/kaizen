"""Import every table so SQLModel.metadata is complete (used by Alembic and tests)."""

from app.security import models as security_models  # noqa: F401
