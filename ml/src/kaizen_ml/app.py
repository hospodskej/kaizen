"""The HTTP app. Each function decorated with @app.get/@app.post is an endpoint.

The response shapes here must match the contract in api/http/ml.yaml.
"""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from kaizen_ml import __version__

# docs_url=None etc. hide the interactive API docs: this is an internal service.
app = FastAPI(title="Kaizen ML", version=__version__, docs_url=None, redoc_url=None)


class Health(BaseModel):
    """Pydantic models declare the shape of data. FastAPI validates and serialises them.

    Literal["ok"] means the field can only ever be the string "ok".
    """

    status: Literal["ok"]
    service: str
    version: str


@app.get("/health")
def health() -> Health:
    """Liveness check the backend calls (see backend/internal/mlclient)."""
    return Health(status="ok", service="ml", version=__version__)
