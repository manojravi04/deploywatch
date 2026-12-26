import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import login_limit
from app.config import Settings, settings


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


def log_in(client: TestClient, password: str) -> int:
    return client.post("/api/v1/session", json={"password": password}).status_code


def test_repeated_wrong_passwords_are_blocked_for_a_while(
    anonymous: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    assert [log_in(anonymous, "wrong") for _ in range(6)] == [401] * 5 + [429]
    # Even the right password has to wait, or the block would reveal it.
    response = anonymous.post("/api/v1/session", json={"password": settings.admin_password})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "too_many_attempts"
    assert response.headers["retry-after"] == "301"
    now += 301
    assert log_in(anonymous, settings.admin_password) == 204


def test_successful_login_clears_earlier_mistakes(anonymous: TestClient) -> None:
    for _ in range(3):
        assert [log_in(anonymous, "wrong") for _ in range(4)] == [401] * 4
        assert log_in(anonymous, settings.admin_password) == 204


def test_one_client_does_not_block_another() -> None:
    try:
        assert [login_limit.seconds_until_allowed("a") > 0 for _ in range(6)] == [False] * 5 + [
            True
        ]
        assert login_limit.seconds_until_allowed("b") == 0
    finally:
        login_limit.forget("a")
        login_limit.forget("b")


def test_parallel_guesses_cannot_slip_through(anonymous: TestClient) -> None:
    with ThreadPoolExecutor(10) as pool:
        statuses = list(pool.map(lambda _: log_in(anonymous, "wrong"), range(20)))
    assert sorted(statuses) == [401] * 5 + [429] * 15


def test_example_secrets_are_refused_in_public() -> None:
    values = {"database_url": "x", "admin_password": "p" * 12, "session_secret": "s" * 32}
    assert Settings.model_validate(values | {"cookie_secure": True}).cookie_secure
    for name in ("admin_password", "session_secret"):
        example = values | {name: "local-dev-only-" + "x" * 32}
        assert not Settings.model_validate(example).cookie_secure
        with pytest.raises(ValidationError, match="Replace the example") as error:
            Settings.model_validate(example | {"cookie_secure": True})
        assert "xxx" not in str(error.value)
