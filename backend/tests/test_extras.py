import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app import status, webhook
from app.cleanup import delete_old_checks
from app.config import settings
from app.probe import ProbeResult
from app.webhook import claim_deliveries, deliver_due
from app.worker import record_heartbeat, save_result

UP = ProbeResult("UP", 10, http_status=200)
DOWN = ProbeResult("DOWN", 20, http_status=503, error_code="unexpected_status")
NOW = datetime.now(UTC)


def create(client: TestClient, **fields: Any) -> int:
    body = {"name": "Demo", "url": "https://secret.example.com/?token=abc"} | fields
    response = client.post("/api/v1/monitors", json=body)
    assert response.status_code == 201, response.text
    result: int = response.json()["id"]
    return result


def checks(engine: Engine, monitor_id: int, results: list[ProbeResult]) -> None:
    start = datetime.now(UTC)
    for second, result in enumerate(results):
        save_result(engine, monitor_id, start + timedelta(seconds=second), result)


def count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        result: int = connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0  # noqa: S608
        return result


def webhook_states(engine: Engine) -> list[tuple[str, str | None, int]]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT kind, webhook_status, webhook_attempts FROM alerts ORDER BY id")
        )
        return [(row[0], row[1], row[2]) for row in rows]


@pytest.fixture
def webhook_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "webhook_url", "http://127.0.0.1:1/")
    monkeypatch.setattr(settings, "allowed_private_hosts", {"127.0.0.1"})


def make_due(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("UPDATE alerts SET webhook_next_at = now() - interval '1 second'"))


def test_nothing_is_sent_without_a_webhook(client: TestClient, engine: Engine) -> None:
    checks(engine, create(client), [DOWN, DOWN])
    assert webhook_states(engine) == [("OPENED", None, 0)]
    assert claim_deliveries(engine, NOW + timedelta(days=1)) == []


@pytest.mark.usefixtures("webhook_on")
def test_alerts_arrive_in_order_with_a_stable_key(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks(engine, create(client), [DOWN, DOWN, UP, UP])
    received: list[tuple[str, dict[str, Any]]] = []
    replies = iter([b"500 Oops", b"200 OK", b"204 No Content"])

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = (await reader.readuntil(b"\r\n\r\n")).decode()
        headers = dict(line.split(": ", 1) for line in head.split("\r\n")[1:] if line)
        body = await reader.readexactly(int(headers["Content-Length"]))
        received.append((headers["Idempotency-Key"], json.loads(body)))
        writer.write(b"HTTP/1.1 " + next(replies) + b"\r\n\r\n")
        writer.close()

    async def scenario() -> None:
        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(settings, "webhook_url", f"http://127.0.0.1:{port}/hook")
        await deliver_due(engine)
        assert webhook_states(engine) == [("OPENED", "PENDING", 1), ("RESOLVED", "PENDING", 0)]
        await deliver_due(engine)  # Too early for a retry, and "recovered" must wait.
        assert len(received) == 1
        for _ in range(2):
            make_due(engine)
            await deliver_due(engine)
        server.close()

    asyncio.run(scenario())
    assert webhook_states(engine) == [("OPENED", "SENT", 2), ("RESOLVED", "SENT", 1)]
    assert [body["event"] for _, body in received] == [
        "incident.opened",
        "incident.opened",
        "incident.resolved",
    ]
    assert received[0][0] == received[1][0] != received[2][0]
    assert received[0][1]["text"] == "Demo is down"
    assert received[2][1]["resolved_at"] is not None
    assert "secret.example.com" not in json.dumps(received)


@pytest.mark.usefixtures("webhook_on")
def test_retries_back_off_and_end_as_a_visible_failure(client: TestClient, engine: Engine) -> None:
    checks(engine, create(client), [DOWN, DOWN])
    now = datetime.now(UTC) + timedelta(seconds=1)
    waits = []
    for _ in range(webhook.MAX_ATTEMPTS):
        [alert] = claim_deliveries(engine, now)
        assert alert.webhook_next_at is not None
        waits.append((alert.webhook_next_at - now).total_seconds())
        webhook.finish(engine, alert.id, delivered=False)
        now = alert.webhook_next_at
    assert waits == [30, 60, 120, 240, 480, 960]
    assert webhook_states(engine) == [("OPENED", "FAILED", webhook.MAX_ATTEMPTS)]
    assert claim_deliveries(engine, now + timedelta(days=1)) == []
    assert client.get("/api/v1/alerts").json()["items"][0]["webhook_status"] == "FAILED"


@pytest.mark.usefixtures("webhook_on")
def test_webhook_cannot_reach_private_addresses(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    monkeypatch.setattr(settings, "allowed_private_hosts", set())
    monkeypatch.setattr(settings, "webhook_url", "http://127.0.0.1:1/secret-path")
    checks(engine, create(client), [DOWN, DOWN])
    asyncio.run(deliver_due(engine))
    assert "BlockedTarget" in caplog.text
    assert "secret-path" not in caplog.text


def test_cleanup_keeps_recent_checks_evidence_and_current_state(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.cleanup.BATCH", 2)
    active, paused = create(client), create(client, url="https://example.org/")
    with engine.begin() as connection:
        connection.execute(text("UPDATE monitors SET evidence_from = now() - interval '1 year'"))
    old = NOW - timedelta(days=40)
    # Kept: the checks that confirmed opening (minute 2) and resolving (minute 4).
    for minute, result in enumerate([UP, DOWN, DOWN, UP, UP, UP, UP]):
        save_result(engine, active, old + timedelta(minutes=minute), result)
    save_result(engine, active, NOW, UP)
    save_result(engine, paused, old, UP)
    save_result(engine, paused, old + timedelta(minutes=1), UP)

    assert delete_old_checks(engine, NOW, 30) == 6
    assert delete_old_checks(engine, NOW, 30) == 0
    assert client.get(f"/api/v1/monitors/{active}/checks").json()["total"] == 3
    assert client.get(f"/api/v1/monitors/{paused}").json()["last_check"]["outcome"] == "UP"
    assert count(engine, "incidents") == 1


def test_status_page_shows_only_public_monitors_without_details(
    client: TestClient, engine: Engine
) -> None:
    shown = create(client, name="Shop", public=True)
    hidden = create(client, name="Internal", url="https://internal.example.com/")
    for monitor_id in (shown, hidden):
        checks(engine, monitor_id, [UP, DOWN, DOWN])
    record_heartbeat(engine)
    client.cookies.clear()

    response = client.get("/api/v1/status")
    assert response.status_code == 200
    body = response.json()
    assert body["worker_healthy"] is True
    assert body["monitors"] == [{"name": "Shop", "state": "down", "up": 1, "down": 2}]
    assert [set(incident) for incident in body["incidents"]] == [
        {"monitor_name", "opened_at", "resolved_at"}
    ]
    for private in ("Internal", "example.com", "token", "503"):
        assert private not in response.text


def test_status_page_is_cached_briefly(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1000.0
    monkeypatch.setattr("app.status.time.monotonic", lambda: now)
    assert client.get("/api/v1/status").json()["monitors"] == []
    monitor_id = create(client, public=True)
    assert client.get("/api/v1/status").json()["monitors"] == []
    now += status.CACHE_SECONDS + 1
    assert client.get("/api/v1/status").json()["monitors"][0]["state"] == "waiting"
    client.patch(f"/api/v1/monitors/{monitor_id}", json={"enabled": False, "public": True})
    now += status.CACHE_SECONDS + 1
    assert client.get("/api/v1/status").json()["monitors"][0]["state"] == "paused"
