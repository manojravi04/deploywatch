from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.db import get_engine
from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def database_down() -> Iterator[None]:
    # Port 1 refuses connections immediately, so this is a real driver failure, not a mock.
    app.dependency_overrides[get_engine] = lambda: create_engine(
        "postgresql+psycopg://nobody@127.0.0.1:1/none"
    )
    yield
    app.dependency_overrides.clear()


def test_ready_when_postgres_answers(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.usefixtures("database_down")
def test_not_ready_when_database_is_down(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "error": {"code": "database_unavailable", "message": "The database is not reachable."}
    }


@pytest.mark.usefixtures("database_down")
def test_still_live_when_database_is_down(client: TestClient) -> None:
    assert client.get("/api/v1/health/live").status_code == 200


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}
