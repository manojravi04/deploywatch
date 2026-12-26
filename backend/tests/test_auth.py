import pytest
from fastapi.testclient import TestClient

from app.config import settings


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/session"),
        ("GET", "/monitors"),
        ("POST", "/monitors"),
        ("GET", "/monitors/1"),
        ("PATCH", "/monitors/1"),
        ("DELETE", "/monitors/1"),
        ("GET", "/monitors/1/checks"),
        ("GET", "/monitors/1/incidents"),
        ("GET", "/monitors/1/history"),
        ("GET", "/incidents"),
        ("GET", "/alerts"),
        ("POST", "/alerts/read"),
        ("GET", "/overview"),
    ],
)
def test_login_required(anonymous: TestClient, method: str, path: str) -> None:
    response = anonymous.request(method, f"/api/v1{path}")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_wrong_password_does_not_log_in(anonymous: TestClient) -> None:
    response = anonymous.post("/api/v1/session", json={"password": "wrong-é"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "wrong_password"
    assert anonymous.get("/api/v1/session").status_code == 401


def test_forged_cookie_is_rejected(anonymous: TestClient) -> None:
    anonymous.cookies.set("session", "eyJhZG1pbiI6IHRydWV9.fake.signature")
    assert anonymous.get("/api/v1/session").status_code == 401


def test_cookie_is_protected_and_logout_ends_the_session(client: TestClient) -> None:
    response = client.post("/api/v1/session", json={"password": settings.admin_password})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert client.get("/api/v1/session").status_code == 204
    assert client.delete("/api/v1/session").status_code == 204
    assert client.get("/api/v1/session").status_code == 401


def test_validation_errors_never_echo_the_input(anonymous: TestClient) -> None:
    response = anonymous.post("/api/v1/session", json={"password": ["hunter2"]})
    assert response.status_code == 422
    assert "hunter2" not in response.text
