"""Availability and response times of one monitor over a time window."""

import math
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import SessionDep
from app.errors import ErrorResponse
from app.models import CheckResult, Monitor
from app.monitors import MonitorDep

router = APIRouter(
    tags=["monitors"],
    dependencies=[Depends(require_admin)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)

Window = Literal["1h", "24h", "7d"]

# Window length and shortest bucket, in seconds.
WINDOWS: dict[Window, tuple[int, int]] = {
    "1h": (3_600, 60),
    "24h": (86_400, 900),
    "7d": (604_800, 7_200),
}


class Bucket(BaseModel):
    start: datetime
    up: int = 0
    down: int = 0
    not_checked: int = 0
    median_ms: int | None = None  # Of the checks that got a response.


class History(BaseModel):
    start: datetime
    end: datetime
    bucket_seconds: int
    up: int
    down: int
    not_checked: int
    availability: float | None  # up / (up + down), or null without any such check.
    buckets: list[Bucket]


def summarize(session: Session, monitor: Monitor, window: Window, now: datetime) -> History:
    length, shortest = WINDOWS[window]
    # At least two intervals per bucket. Otherwise a check that starts slightly late could leave
    # a bucket empty and look like a gap in monitoring.
    size = max(shortest, 2 * monitor.interval_seconds)
    count = math.ceil(length / size)
    end = (math.floor(now.timestamp() / size) + 1) * size
    start = end - count * size
    starts = [datetime.fromtimestamp(start + size * n, UTC) for n in range(count)]

    number = func.floor((func.extract("epoch", CheckResult.checked_at) - start) / size)
    outcome = CheckResult.outcome
    rows = session.execute(
        select(
            number,
            func.count().filter(outcome == "UP"),
            func.count().filter(outcome == "DOWN"),
            func.count().filter(outcome == "ERROR"),
            func.percentile_cont(0.5)
            .within_group(CheckResult.duration_ms)
            .filter(CheckResult.http_status.is_not(None)),
        )
        .where(
            CheckResult.monitor_id == monitor.id,
            CheckResult.checked_at >= starts[0],
            CheckResult.checked_at < datetime.fromtimestamp(end, UTC),
        )
        .group_by(number)
    )
    buckets = [Bucket(start=bucket_start) for bucket_start in starts]
    for index, up, down, not_checked, median in rows:
        buckets[int(index)] = Bucket(
            start=starts[int(index)],
            up=up,
            down=down,
            not_checked=not_checked,
            median_ms=None if median is None else round(median),
        )
    up, down = sum(b.up for b in buckets), sum(b.down for b in buckets)
    return History(
        start=starts[0],
        end=starts[-1] + timedelta(seconds=size),
        bucket_seconds=size,
        up=up,
        down=down,
        not_checked=sum(b.not_checked for b in buckets),
        availability=up / (up + down) if up + down else None,
        buckets=buckets,
    )


@router.get("/monitors/{monitor_id}/history")
def get_history(monitor: MonitorDep, session: SessionDep, window: Window = "24h") -> History:
    """Buckets without checks are included, so gaps in monitoring stay visible."""
    return summarize(session, monitor, window, datetime.now(UTC))
