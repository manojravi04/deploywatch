from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Alert
from app.probe import ProbeResult
from app.worker import save_result

RESULTS = {
    "U": ProbeResult("UP", 10, http_status=200),
    "D": ProbeResult("DOWN", 20, http_status=503, error_code="unexpected_status"),
    "E": ProbeResult("ERROR", 1, error_code="blocked_target"),
}


class Scenario:
    """One monitor whose checks happen a minute apart, on a clock the test controls."""

    def __init__(self, client: TestClient, engine: Engine, **fields: Any) -> None:
        body = {"name": "Demo", "url": "https://example.com/"} | fields
        response = client.post("/api/v1/monitors", json=body)
        assert response.status_code == 201, response.text
        self.client, self.engine = client, engine
        self.id: int = response.json()["id"]
        self.start = datetime.now(UTC)
        self.minute = 0

    def save(self, outcome: str, minute: int) -> None:
        at = self.start + timedelta(minutes=minute)
        save_result(self.engine, self.id, at, RESULTS[outcome])

    def checks(self, outcomes: str) -> None:
        for outcome in outcomes:
            self.save(outcome, self.minute)
            self.minute += 1

    def incidents(self) -> list[tuple[int, int | None]]:
        """Oldest first, as (opened, resolved) minutes."""
        items = self.client.get(f"/api/v1/monitors/{self.id}/incidents").json()["items"]
        return [(self._minute(i["opened_at"]) or 0, self._minute(i["resolved_at"])) for i in items][
            ::-1
        ]

    def alerts(self) -> list[str]:
        """Oldest first."""
        return [a["kind"] for a in self.client.get("/api/v1/alerts").json()["items"]][::-1]

    def _minute(self, value: str | None) -> int | None:
        if value is None:
            return None
        return round((datetime.fromisoformat(value) - self.start).total_seconds() / 60)


@pytest.mark.parametrize(
    ("outcomes", "expected"),
    [
        ("U", []),
        ("D", []),
        ("UDUDUD", []),
        ("DD", [(0, None)]),
        ("UDDDDD", [(1, None)]),
        ("DDU", [(0, None)]),
        ("DDUDU", [(0, None)]),
        ("DDUU", [(0, 2)]),
        ("DDUUUU", [(0, 2)]),
        ("DDUUD", [(0, 2)]),
        ("DDUUDDUU", [(0, 2), (4, 6)]),
        ("DUDDUDUU", [(2, 6)]),
        ("EEEE", []),
        ("DED", [(0, None)]),
        ("DDEE", [(0, None)]),
        ("DDUEU", [(0, 2)]),
    ],
)
def test_transitions_with_default_thresholds(
    client: TestClient, engine: Engine, outcomes: str, expected: list[tuple[int, int | None]]
) -> None:
    scenario = Scenario(client, engine)
    scenario.checks(outcomes)
    assert scenario.incidents() == expected
    kinds = [["OPENED"] if resolved is None else ["OPENED", "RESOLVED"] for _, resolved in expected]
    assert scenario.alerts() == sum(kinds, [])


def test_thresholds_are_configurable(client: TestClient, engine: Engine) -> None:
    scenario = Scenario(
        client, engine, consecutive_failures_to_open=3, consecutive_successes_to_close=1
    )
    scenario.checks("DD")
    assert scenario.incidents() == []
    scenario.checks("DU")
    assert scenario.incidents() == [(0, 3)]


def test_late_results_are_judged_by_check_time(client: TestClient, engine: Engine) -> None:
    scenario = Scenario(client, engine)
    scenario.save("D", 0)
    scenario.save("U", 2)
    scenario.save("D", 1)  # Arrives last, but the service had already recovered.
    assert scenario.incidents() == []
    monitor = client.get(f"/api/v1/monitors/{scenario.id}").json()
    assert monitor["last_check"]["outcome"] == "UP"


def test_simultaneous_results_open_one_incident(client: TestClient, engine: Engine) -> None:
    scenario = Scenario(client, engine)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda minute: scenario.save("D", minute), range(20)))
    assert len(scenario.incidents()) == 1
    assert scenario.alerts() == ["OPENED"]


def test_database_itself_refuses_a_second_open_incident(client: TestClient, engine: Engine) -> None:
    Scenario(client, engine).checks("DD")
    with pytest.raises(IntegrityError, match="uq_incidents_one_open_per_monitor"):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO incidents (monitor_id, opened_at, trigger_check_id) "
                    "SELECT monitor_id, now(), trigger_check_id FROM incidents"
                )
            )


def test_result_incident_and_alert_are_saved_together_or_not_at_all(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = Scenario(client, engine)
    scenario.checks("D")
    commit = Session.commit

    def crash(session: Session) -> None:
        # Everything has been sent to the database by now, but nothing is committed.
        assert session.scalar(select(func.count()).select_from(Alert)) == 1
        raise RuntimeError("crash")

    monkeypatch.setattr(Session, "commit", crash)
    with pytest.raises(RuntimeError):
        scenario.checks("D")
    monkeypatch.setattr(Session, "commit", commit)
    assert scenario.incidents() == []
    assert client.get(f"/api/v1/monitors/{scenario.id}/checks").json()["total"] == 1

    scenario.checks("D")
    assert scenario.incidents() == [(0, None)]
    assert scenario.alerts() == ["OPENED"]


@pytest.mark.parametrize(
    ("change", "counts_from_zero"),
    [
        ({"enabled": False}, True),
        ({"url": "https://example.com/other"}, True),
        ({"expected_status_max": 399}, True),
        ({"name": "Renamed"}, False),
        ({"interval_seconds": 120}, False),
        ({"url": "https://example.com/", "enabled": True}, False),
    ],
)
def test_changing_what_is_checked_restarts_the_count(
    client: TestClient, engine: Engine, change: dict[str, object], counts_from_zero: bool
) -> None:
    scenario = Scenario(client, engine)
    scenario.save("D", 0)
    assert client.patch(f"/api/v1/monitors/{scenario.id}", json=change).status_code == 200
    scenario.save("D", 1)
    assert len(scenario.incidents()) == (0 if counts_from_zero else 1)
    scenario.save("D", 2)
    assert len(scenario.incidents()) == 1


def test_incident_filters_and_cause(client: TestClient, engine: Engine) -> None:
    Scenario(client, engine, name="Fixed").checks("DDUU")
    Scenario(client, engine, name="Broken", url="https://example.org/").checks("DD")

    def names(query: str) -> list[str]:
        page = client.get(f"/api/v1/incidents{query}").json()
        assert page["total"] == len(page["items"])
        return [item["monitor_name"] for item in page["items"]]

    assert names("") == ["Broken", "Fixed"]
    assert names("?status=open") == ["Broken"]
    assert names("?status=resolved") == ["Fixed"]
    assert client.get("/api/v1/incidents?status=other").status_code == 422
    page = client.get("/api/v1/incidents?limit=1&offset=1").json()
    assert [item["monitor_name"] for item in page["items"]] == ["Fixed"]
    assert page["total"] == 2
    assert page["items"][0]["http_status"] == 503
    assert page["items"][0]["error_code"] == "unexpected_status"


def test_reading_alerts_leaves_newer_ones_unread(client: TestClient, engine: Engine) -> None:
    scenario = Scenario(client, engine)
    scenario.checks("DD")
    seen = client.get("/api/v1/alerts").json()["items"][0]
    assert seen["incident"]["monitor_name"] == "Demo"
    scenario.checks("UU")  # Resolves while the user is still looking at the first alert.
    response = client.post("/api/v1/alerts/read", json={"up_to_id": seen["id"]})
    assert response.status_code == 204
    assert scenario.alerts() == ["RESOLVED"]


def test_deleting_a_monitor_removes_incidents_and_alerts(
    client: TestClient, engine: Engine
) -> None:
    scenario = Scenario(client, engine)
    scenario.checks("DDUU")
    assert client.delete(f"/api/v1/monitors/{scenario.id}").status_code == 204
    assert client.get("/api/v1/incidents").json() == {"items": [], "total": 0}
    assert client.get("/api/v1/alerts").json() == {"items": [], "total": 0}
