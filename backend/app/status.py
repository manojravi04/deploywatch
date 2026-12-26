"""The public status page. Needs no login, so it must never expose URLs or error details."""

import time
from datetime import datetime, timedelta
from threading import Lock
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import SessionDep
from app.models import CheckResult, Incident, Monitor
from app.overview import OUTCOME_GROUPS, worker_status

router = APIRouter(prefix="/status", tags=["status"])

PERIOD = timedelta(days=7)
CACHE_SECONDS = 10


class PublicMonitor(BaseModel):
    name: str
    state: Literal["up", "down", "not_checked", "waiting", "paused"]
    up: int  # Checks in the last 7 days.
    down: int


class PublicIncident(BaseModel):
    monitor_name: str
    opened_at: datetime
    resolved_at: datetime | None


class PublicStatus(BaseModel):
    worker_healthy: bool
    monitors: list[PublicMonitor]
    incidents: list[PublicIncident]


# Anyone can request this page, so visitors must not each cause database work.
_cache: tuple[float, PublicStatus] | None = None
_lock = Lock()


def clear_cache() -> None:
    global _cache
    _cache = None


@router.get("")
def get_status(session: SessionDep) -> PublicStatus:
    """Only monitors marked as public, over the last 7 days. Up to 10 seconds old."""
    global _cache
    with _lock:
        if _cache is None or time.monotonic() - _cache[0] > CACHE_SECONDS:
            _cache = (time.monotonic(), load_status(session))
        return _cache[1]


def load_status(session: Session) -> PublicStatus:
    healthy, _, now = worker_status(session)
    outcome = CheckResult.outcome
    counts = {
        monitor_id: (up, down)
        for monitor_id, up, down in session.execute(
            select(
                CheckResult.monitor_id,
                func.count().filter(outcome == "UP"),
                func.count().filter(outcome == "DOWN"),
            )
            .join(Monitor, Monitor.id == CheckResult.monitor_id)
            .where(Monitor.public, CheckResult.checked_at >= now - PERIOD)
            .group_by(CheckResult.monitor_id)
        )
    }
    monitors = []
    for monitor in session.scalars(select(Monitor).where(Monitor.public).order_by(Monitor.name)):
        up, down = counts.get(monitor.id, (0, 0))
        group = OUTCOME_GROUPS[monitor.last_check.outcome if monitor.last_check else None]
        state = group if monitor.enabled else "paused"
        monitors.append(
            PublicMonitor.model_validate(
                {"name": monitor.name, "state": state, "up": up, "down": down}
            )
        )
    incidents = session.scalars(
        select(Incident)
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(
            Monitor.public,
            func.coalesce(Incident.resolved_at, now) >= now - PERIOD,
        )
        .order_by(Incident.id.desc())
        .limit(20)
    )
    return PublicStatus(
        worker_healthy=healthy,
        monitors=monitors,
        incidents=[
            PublicIncident(
                monitor_name=incident.monitor.name,
                opened_at=incident.opened_at,
                resolved_at=incident.resolved_at,
            )
            for incident in incidents
        ],
    )
