from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.history import History, Window, summarize
from app.models import Monitor
from app.probe import ProbeResult
from app.seed_demo import seed
from app.worker import save_result

NOW = datetime(2026, 12, 25, 12, 0, 30, tzinfo=UTC)


def create(client: TestClient, **fields: Any) -> int:
    body = {"name": "Demo", "url": "https://example.com/", "interval_seconds": 30} | fields
    response = client.post("/api/v1/monitors", json=body)
    assert response.status_code == 201, response.text
    result: int = response.json()["id"]
    return result


def up(ms: int) -> ProbeResult:
    return ProbeResult("UP", ms, http_status=200)


def failed(ms: int) -> ProbeResult:
    return ProbeResult("DOWN", ms, http_status=500, error_code="unexpected_status")


TIMEOUT = ProbeResult("DOWN", 5000, error_code="timeout")
BLOCKED = ProbeResult("ERROR", 1, error_code="blocked_target")


def history(engine: Engine, monitor_id: int, window: Window = "1h") -> History:
    with Session(engine) as session:
        return summarize(session, session.get_one(Monitor, monitor_id), window, NOW)


def test_history_counts_medians_and_gaps(client: TestClient, engine: Engine) -> None:
    monitor_id = create(client)
    for seconds_ago, result in [
        (3600, up(1)),  # Just outside the window.
        (150, up(10)),
        (140, up(20)),
        (135, up(90)),
        (30, failed(40)),
        (20, TIMEOUT),  # Its 5000 ms is not a response time.
        (10, BLOCKED),
        (0, up(60)),
    ]:
        save_result(engine, monitor_id, NOW - timedelta(seconds=seconds_ago), result)

    report = history(engine, monitor_id)
    assert (report.up, report.down, report.not_checked) == (4, 2, 1)
    assert report.availability == pytest.approx(4 / 6)
    assert report.end - report.start == timedelta(hours=1)
    assert len(report.buckets) == 60
    summary = [(b.up, b.down, b.not_checked, b.median_ms) for b in report.buckets[-3:]]
    assert summary == [(3, 0, 0, 20), (0, 0, 0, None), (1, 2, 1, 50)]
    assert all(b.median_ms is None for b in report.buckets[:-3])


def test_no_availability_without_real_checks(client: TestClient, engine: Engine) -> None:
    monitor_id = create(client)
    assert history(engine, monitor_id).availability is None
    save_result(engine, monitor_id, NOW, BLOCKED)
    assert history(engine, monitor_id).availability is None


@pytest.mark.parametrize(
    ("window", "interval", "bucket_seconds", "buckets"),
    [
        ("1h", 30, 60, 60),
        ("1h", 300, 600, 6),
        ("24h", 30, 900, 96),
        ("7d", 30, 7200, 84),
        ("1h", 86_400, 172_800, 1),
    ],
)
def test_steady_monitoring_never_looks_like_a_gap(
    client: TestClient,
    engine: Engine,
    window: Window,
    interval: int,
    bucket_seconds: int,
    buckets: int,
) -> None:
    monitor_id = create(client, interval_seconds=interval)
    empty = history(engine, monitor_id, window)
    assert (empty.bucket_seconds, len(empty.buckets)) == (bucket_seconds, buckets)
    # Every bucket fits at least one check, even when each one runs a second late.
    assert bucket_seconds >= interval + 1


def test_history_endpoint(client: TestClient, engine: Engine) -> None:
    monitor_id = create(client)
    save_result(engine, monitor_id, datetime.now(UTC), up(12))
    body = client.get(f"/api/v1/monitors/{monitor_id}/history?window=1h").json()
    assert (body["up"], body["availability"]) == (1, 1.0)
    assert body["buckets"][-1]["median_ms"] == 12
    assert client.get(f"/api/v1/monitors/{monitor_id}/history?window=1y").status_code == 422
    assert client.get("/api/v1/monitors/999/history").status_code == 404


def test_overview_puts_each_monitor_in_one_group(client: TestClient, engine: Engine) -> None:
    results = {"a": up(1), "b": up(1), "c": TIMEOUT, "d": BLOCKED, "e": None}
    for name, result in results.items():
        monitor_id = create(client, url=f"https://example.com/{name}")
        if result:
            save_result(engine, monitor_id, datetime.now(UTC), TIMEOUT)
            save_result(engine, monitor_id, datetime.now(UTC), TIMEOUT)
            save_result(engine, monitor_id, datetime.now(UTC), result)
        if name == "b":
            client.patch(f"/api/v1/monitors/{monitor_id}", json={"enabled": False})
    body = client.get("/api/v1/overview").json()
    assert body["monitors"] == {"up": 1, "down": 1, "not_checked": 1, "waiting": 1, "paused": 1}
    assert body["open_incidents"] == 4


def test_demo_monitors_are_added_only_to_an_empty_database(
    client: TestClient, engine: Engine
) -> None:
    for _ in range(2):
        with Session(engine) as session:
            seed(session)
    items = client.get("/api/v1/monitors").json()["items"]
    assert [item["name"] for item in items] == ["Demo service", "Flaky demo service"]
