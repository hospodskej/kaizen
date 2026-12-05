"""Tests use FastAPI's TestClient: it calls the app in-process, no server needed.

Run with: uv run pytest
"""

from fastapi.testclient import TestClient

from kaizen_ml.app import app

client = TestClient(app)


def test_health_matches_contract() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    # Same required fields as the Health schema in api/http/ml.yaml.
    assert body["status"] == "ok"
    assert body["service"] == "ml"
    assert set(body) == {"status", "service", "version"}


def test_interactive_docs_are_disabled() -> None:
    assert client.get("/docs").status_code == 404
