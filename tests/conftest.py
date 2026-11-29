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
