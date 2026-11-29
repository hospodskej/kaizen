from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

import app.models
from app.config import Settings
from app.core import clock
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        env="test",
        secret_key="test-secret-key-" + "x" * 32,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        tz="Europe/Prague",
        allowed_hosts=["testserver", "localhost"],
        cookie_secure=True,
    )


@pytest.fixture
def app(settings: Settings) -> Iterator[FastAPI]:
    application = create_app(settings)
    SQLModel.metadata.create_all(application.state.engine)
    yield application
    application.state.engine.dispose()
    clock.freeze(None)


@pytest.fixture
def session(app: FastAPI) -> Iterator[Session]:
    with Session(app.state.engine) as s:
        yield s


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="https://testserver") as c:
        yield c


TEST_USER = "operator"
TEST_PASSWORD = "correct horse battery"


@pytest.fixture
def user(session: Session):
    from app.security.service import create_user

    return create_user(session, TEST_USER, TEST_PASSWORD)


def csrf_from(html: str) -> str:
    import re

    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m, "no csrf token in page"
    return m.group(1)


def login(client: TestClient, username: str = TEST_USER, password: str = TEST_PASSWORD):
    page = client.get("/login")
    return client.post(
        "/login",
        data={
            "username": username,
            "password": password,
            "csrf_token": csrf_from(page.text),
            "next": "/",
        },
        follow_redirects=False,
    )


@pytest.fixture
def auth_client(client: TestClient, user) -> TestClient:
    r = login(client)
    assert r.status_code == 303, r.text
    return client


@pytest.fixture
def csrf(auth_client: TestClient) -> str:
    """CSRF token of the logged-in session (read from any authenticated page)."""
    return csrf_from(auth_client.get("/account").text)
