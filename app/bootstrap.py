"""One place that wires modules together. Used by the web app, the CLI and (later) the AI.

Adding a module that publishes metrics? Register it here.
"""

from app.config import Settings
from app.core import clock


def setup(settings: Settings) -> None:
    from app.security import service as auth

    clock.configure(settings.tz)
    auth.configure(settings.secret_key.get_secret_value())
    register_integrations()


def register_integrations() -> None:
    from app.modules.health import metrics as health_metrics

    health_metrics.register()
