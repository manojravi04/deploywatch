from typing import Any

import pytest
from fastapi.testclient import TestClient

URL = "/api/v1/monitors"


def create(client: TestClient, **fields: Any) -> dict[str, Any]:
    response = client.post(URL, json={"name": "Demo", "url": "https://example.com/"} | fields)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def test_create_applies_defaults_and_can_be_read_back(client: TestClient) -> None:
    monitor = create(client, name="  Demo  ", url="HTTPS://Example.com")
    assert monitor["name"] == "Demo"
    assert monitor["url"] == "https://example.com/"
    assert monitor["enabled"] is True
    assert monitor["interval_seconds"] == 60
    assert monitor["timeout_ms"] == 5000
    assert (monitor["expected_status_min"], monitor["expected_status_max"]) == (200, 299)
    assert monitor["consecutive_failures_to_open"] == 2
    assert monitor["consecutive_successes_to_close"] == 2
    assert client.get(f"{URL}/{monitor['id']}").json() == monitor


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("url", "ftp://example.com"),
        ("url", "file:///etc/passwd"),
        ("url", "example.com"),
        ("url", "https://user:secret@example.com"),
        ("url", "https://example.com/#part"),
        ("url", "https://example.com/" + "a" * 2100),
        ("name", "   "),
        ("name", "a\u0000b"),
        ("name", "a" * 101),
        ("interval_seconds", 29),
        ("interval_seconds", 86_401),
        ("timeout_ms", 499),
        ("timeout_ms", 20_001),
        ("expected_status_min", 99),
        ("expected_status_max", 600),
        ("consecutive_failures_to_open", 0),
        ("consecutive_successes_to_close", 11),
        ("surprise", 1),
    ],
)
def test_invalid_values_are_rejected(client: TestClient, field: str, value: object) -> None:
    body = {"name": "Demo", "url": "https://example.com"} | {field: value}
    response = client.post(URL, json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [item["field"] for item in error["fields"]] == [field]
    assert "secret" not in response.text
    assert client.get(URL).json()["total"] == 0


def test_same_url_twice_conflicts_on_create_and_update(client: TestClient) -> None:
    create(client)
    other = create(client, url="https://example.org")
    # Written differently, but the same address.
    body = {"name": "Copy", "url": "https://EXAMPLE.com"}
    for response in (
        client.post(URL, json=body),
        client.patch(f"{URL}/{other['id']}", json=body),
    ):
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "duplicate_url"


def test_pause_changes_only_the_enabled_flag(client: TestClient) -> None:
    before = create(client, interval_seconds=120)
    response = client.patch(f"{URL}/{before['id']}", json={"enabled": False})
    assert response.status_code == 200
    after = response.json()
    assert after["updated_at"] > before["updated_at"]
    assert after == before | {"enabled": False, "updated_at": after["updated_at"]}


@pytest.mark.parametrize("change", [{"expected_status_min": 300}, {"name": None}])
def test_update_validates_the_resulting_monitor(
    client: TestClient, change: dict[str, object]
) -> None:
    before = create(client)
    response = client.patch(f"{URL}/{before['id']}", json=change)
    assert response.status_code == 422
    assert client.get(f"{URL}/{before['id']}").json() == before


def test_list_is_paginated_in_creation_order(client: TestClient) -> None:
    ids = [create(client, url=f"https://example.com/{n}")["id"] for n in range(3)]
    page = client.get(URL, params={"limit": 2, "offset": 1}).json()
    assert [item["id"] for item in page["items"]] == ids[1:]
    assert page["total"] == 3


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_pagination_limits(client: TestClient, query: str) -> None:
    assert client.get(f"{URL}?{query}").status_code == 422


def test_delete_then_missing(client: TestClient) -> None:
    path = f"{URL}/{create(client)['id']}"
    assert client.delete(path).status_code == 204
    for method in ("GET", "PATCH", "DELETE"):
        response = client.request(method, path, json={} if method == "PATCH" else None)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "monitor_not_found"


def test_id_too_large_for_the_database_is_a_client_error(client: TestClient) -> None:
    assert client.get(f"{URL}/{2**31}").status_code == 422
