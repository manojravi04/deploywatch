from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, func, select

from app.auth import require_admin
from app.db import SessionDep
from app.errors import ErrorResponse
from app.models import CheckResult, Incident, Monitor, WorkerHeartbeat

router = APIRouter(prefix="/overview", tags=["overview"], dependencies=[Depends(require_admin)])

# The worker reports about once a second, so this allows for several missed reports.
WORKER_STALE_AFTER = timedelta(seconds=15)


class MonitorCounts(BaseModel):
    """Every monitor is in exactly one group."""

    up: int = 0
    down: int = 0
    not_checked: int = 0  # The last check was refused, for example a private address.
    waiting: int = 0  # Never checked so far.
    paused: int = 0


class Overview(BaseModel):
    worker_healthy: bool
    worker_last_seen_at: datetime | None
    monitors: MonitorCounts
    open_incidents: int


@router.get("", responses={401: {"model": ErrorResponse}})
def get_overview(session: SessionDep) -> Overview:
    """While the worker is not healthy, the monitor counts are out of date."""
    last_seen, now = session.execute(
        select(func.max(WorkerHeartbeat.last_seen_at), func.now())
    ).one()
    groups = {"UP": "up", "DOWN": "down", "ERROR": "not_checked", None: "waiting"}
    counts = dict.fromkeys(MonitorCounts.model_fields, 0)
    for enabled, outcome, count in session.execute(
        select(Monitor.enabled, CheckResult.outcome, func.count())
        .outerjoin(
            CheckResult,
            and_(
                CheckResult.monitor_id == Monitor.id,
                CheckResult.checked_at == Monitor.last_check_at,
            ),
        )
        .group_by(Monitor.enabled, CheckResult.outcome)
    ):
        counts[groups[outcome] if enabled else "paused"] += count
    return Overview(
        worker_healthy=last_seen is not None and now - last_seen < WORKER_STALE_AFTER,
        worker_last_seen_at=last_seen,
        monitors=MonitorCounts(**counts),
        open_incidents=session.scalar(
            select(func.count()).select_from(Incident).where(Incident.resolved_at.is_(None))
        )
        or 0,
    )
