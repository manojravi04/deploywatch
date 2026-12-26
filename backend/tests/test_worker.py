import asyncio
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app import worker
from app.config import settings
from app.probe import ProbeResult
from app.worker import claim_due, record_heartbeat, run, save_result

URL = "/api/v1/monitors"
UP = ProbeResult("UP", 12, http_status=200)
DOWN = ProbeResult("DOWN", 34, http_status=500, error_code="unexpected_status")


def create(client: TestClient, **fields: Any) -> int:
    response = client.post(URL, json={"name": "Demo", "url": "https://example.com/"} | fields)
    assert response.status_code == 201, response.text
    result: int = response.json()["id"]
    return result


def later(seconds: float) -> datetime:
    return datetime.now(UTC) + timedelta(seconds=seconds)


def test_claims_only_enabled_monitors_and_only_when_due(
    client: TestClient, engine: Engine
) -> None:
    monitor_id = create(client, interval_seconds=60)
    create(client, url="https://example.com/paused", enabled=False)
    now = later(1)
    assert [m.id for m in claim_due(engine, now, 10)] == [monitor_id]
    assert claim_due(engine, now + timedelta(seconds=59), 10) == []
    assert len(claim_due(engine, now + timedelta(seconds=60), 10)) == 1


def test_long_downtime_leads_to_one_check_not_a_burst(client: TestClient, engine: Engine) -> None:
    create(client, interval_seconds=30)
    assert len(claim_due(engine, later(86_400), 10)) == 1
    assert claim_due(engine, later(86_400), 10) == []


def test_simultaneous_workers_never_claim_the_same_check(
    client: TestClient, engine: Engine
) -> None:
    ids = [create(client, url=f"https://example.com/{n}") for n in range(20)]
    now = later(1)
    with ThreadPoolExecutor(5) as pool:
        batches = list(pool.map(lambda _: claim_due(engine, now, 5), range(20)))
    claimed = Counter(monitor.id for batch in batches for monitor in batch)
    assert claimed == Counter(ids)


def test_interval_change_reschedules_from_the_last_check(
    client: TestClient, engine: Engine
) -> None:
    monitor_id = create(client, interval_seconds=86_400)
    now = later(1)
    claim_due(engine, now, 10)
    for _ in range(2):  # Editing repeatedly must not bring the check closer than the interval.
        client.patch(f"{URL}/{monitor_id}", json={"interval_seconds": 30})
    assert claim_due(engine, now + timedelta(seconds=29), 10) == []
    assert len(claim_due(engine, now + timedelta(seconds=30), 10)) == 1


def test_results_appear_in_history_and_as_last_check(client: TestClient, engine: Engine) -> None:
    monitor_id = create(client)
    before = client.get(f"{URL}/{monitor_id}").json()
    assert before["last_check"] is None
    first, second = later(0), later(60)
    save_result(engine, monitor_id, first, UP)
    save_result(engine, monitor_id, second, DOWN)

    after = client.get(URL).json()["items"][0]
    assert after["last_check"] == {
        "checked_at": second.isoformat().replace("+00:00", "Z"),
        "outcome": "DOWN",
        "http_status": 500,
        "duration_ms": 34,
        "error_code": "unexpected_status",
    }
    assert after["updated_at"] == before["updated_at"], "a check is not an edit"
    page = client.get(f"{URL}/{monitor_id}/checks", params={"limit": 1}).json()
    assert page == {"items": [after["last_check"]], "total": 2}


def test_deleting_a_monitor_removes_its_results(client: TestClient, engine: Engine) -> None:
    monitor_id = create(client)
    save_result(engine, monitor_id, later(0), UP)
    assert client.delete(f"{URL}/{monitor_id}").status_code == 204
    save_result(engine, monitor_id, later(1), UP)  # A check that was still running.
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM check_results")) == 0


def test_overview_reports_a_missing_fresh_and_stale_worker(
    client: TestClient, engine: Engine
) -> None:
    assert client.get("/api/v1/overview").json() == {
        "worker_healthy": False,
        "worker_last_seen_at": None,
    }
    record_heartbeat(engine)
    record_heartbeat(engine)
    assert client.get("/api/v1/overview").json()["worker_healthy"] is True
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE worker_heartbeats SET last_seen_at = now() - interval '16 seconds'")
        )
    assert client.get("/api/v1/overview").json()["worker_healthy"] is False


def test_worker_loop_checks_a_real_server_and_finishes_running_checks_on_stop(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "allowed_private_hosts", {"127.0.0.1"})

    async def scenario() -> int:
        stop = asyncio.Event()

        async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await reader.read(4096)
            stop.set()  # Ask the worker to stop while its check is still waiting for us.
            await asyncio.sleep(0.2)
            writer.write(b"HTTP/1.1 204 No Content\r\n\r\n")
            writer.close()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        monitor_id = await asyncio.to_thread(create, client, url=f"http://127.0.0.1:{port}/")
        await asyncio.wait_for(run(engine, stop), 10)
        server.close()
        return monitor_id

    monitor_id = asyncio.run(scenario())
    checks = client.get(f"{URL}/{monitor_id}/checks").json()
    assert [(c["outcome"], c["http_status"]) for c in checks["items"]] == [("UP", 204)]


def test_worker_survives_a_database_outage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "POLL_SECONDS", 0.05)
    broken = create_engine("postgresql+psycopg://nobody@127.0.0.1:1/none")

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(run(broken, stop))
        await asyncio.sleep(0.5)
        assert not task.done()
        stop.set()
        await asyncio.wait_for(task, 5)

    asyncio.run(scenario())
