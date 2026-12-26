from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text

from alembic import command
from app import login_limit, status
from app.config import settings
from app.db import get_engine
from app.main import app

TEST_URL = make_url(settings.database_url).set(database="deploywatch_test")


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    config = Config(Path(__file__).parent.parent / "alembic.ini")
    config.attributes["url"] = TEST_URL
    return config


@pytest.fixture(scope="session")
def engine(alembic_config: Config) -> Iterator[Engine]:
    """A migrated, throwaway database. The development database is never touched."""
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS deploywatch_test WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE deploywatch_test"))
    command.upgrade(alembic_config, "head")
    engine = create_engine(TEST_URL)
    yield engine
    engine.dispose()
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE deploywatch_test WITH (FORCE)"))


@pytest.fixture
def anonymous(engine: Engine) -> Iterator[TestClient]:
    app.dependency_overrides[get_engine] = lambda: engine
    yield TestClient(app)
    login_limit.forget("testclient")
    status.clear_cache()
    app.dependency_overrides.clear()
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE monitors, worker_heartbeats RESTART IDENTITY CASCADE"))


@pytest.fixture
def client(anonymous: TestClient) -> TestClient:
    """Logged in as the administrator."""
    response = anonymous.post("/api/v1/session", json={"password": settings.admin_password})
    assert response.status_code == 204
    return anonymous
