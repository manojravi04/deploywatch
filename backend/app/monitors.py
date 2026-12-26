from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.exceptions import RequestValidationError
from psycopg.errors import UniqueViolation
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    ValidationError,
    model_validator,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import SessionDep
from app.errors import ErrorResponse
from app.models import CheckResult, Monitor
from app.paging import POSTGRES_INT_MAX, Limit, Offset

router = APIRouter(
    prefix="/monitors",
    tags=["monitors"],
    dependencies=[Depends(require_admin)],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


def _plain_url(url: HttpUrl) -> HttpUrl:
    if url.username or url.password:
        raise ValueError("Remove the username and password from the URL.")
    if url.fragment is not None:
        raise ValueError("Remove the # part from the URL; it is never sent to the server.")
    return url


# No control characters: they break logs, and PostgreSQL rejects NUL.
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
Url = Annotated[HttpUrl, AfterValidator(_plain_url)]
Interval = Annotated[int, Field(ge=30, le=86_400)]
# The longest timeout is below the shortest interval, so checks of one monitor cannot overlap.
Timeout = Annotated[int, Field(ge=500, le=20_000)]
Status = Annotated[int, Field(ge=100, le=599)]
Threshold = Annotated[int, Field(ge=1, le=10)]


class MonitorInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    url: Url
    enabled: bool = True
    public: bool = False
    interval_seconds: Interval = 60
    timeout_ms: Timeout = 5_000
    expected_status_min: Status = 200
    expected_status_max: Status = 299
    consecutive_failures_to_open: Threshold = 2
    consecutive_successes_to_close: Threshold = 2

    @model_validator(mode="after")
    def _status_range_in_order(self) -> Self:
        if self.expected_status_min > self.expected_status_max:
            raise ValueError("The lowest expected status must not exceed the highest.")
        return self


class MonitorUpdate(BaseModel):
    """Send only the fields to change."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    url: Url | None = None
    enabled: bool | None = None
    public: bool | None = None
    interval_seconds: Interval | None = None
    timeout_ms: Timeout | None = None
    expected_status_min: Status | None = None
    expected_status_max: Status | None = None
    consecutive_failures_to_open: Threshold | None = None
    consecutive_successes_to_close: Threshold | None = None


class CheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    checked_at: datetime
    outcome: Literal["UP", "DOWN", "ERROR"]
    http_status: int | None
    duration_ms: int
    error_code: str | None


class CheckPage(BaseModel):
    items: list[CheckOut]
    total: int


class MonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    enabled: bool
    public: bool
    interval_seconds: int
    timeout_ms: int
    expected_status_min: int
    expected_status_max: int
    consecutive_failures_to_open: int
    consecutive_successes_to_close: int
    created_at: datetime
    updated_at: datetime
    next_check_at: datetime
    last_check: CheckOut | None


class MonitorPage(BaseModel):
    items: list[MonitorOut]
    total: int


def _find(
    monitor_id: Annotated[int, Path(ge=1, le=POSTGRES_INT_MAX)],
    request: Request,
    session: SessionDep,
) -> Monitor:
    # Writes lock the row, so two simultaneous edits cannot combine into an invalid monitor.
    monitor = session.get(Monitor, monitor_id, with_for_update=request.method != "GET")
    if monitor is None:
        raise HTTPException(404, {"code": "monitor_not_found", "message": "No such monitor."})
    return monitor


MonitorDep = Annotated[Monitor, Depends(_find)]
# After changing these, earlier results say nothing about the monitor as it is now.
RESTARTS_EVIDENCE = ("url", "enabled", "expected_status_min", "expected_status_max")


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        if isinstance(exc.orig, UniqueViolation):
            raise HTTPException(
                409, {"code": "duplicate_url", "message": "Another monitor already uses this URL."}
            ) from exc
        raise


@router.get("", response_model=MonitorPage)
def list_monitors(session: SessionDep, limit: Limit = 50, offset: Offset = 0) -> dict[str, Any]:
    items = session.scalars(select(Monitor).order_by(Monitor.id).limit(limit).offset(offset))
    total = session.scalar(select(func.count()).select_from(Monitor))
    return {"items": items.all(), "total": total}


@router.post(
    "", status_code=201, response_model=MonitorOut, responses={409: {"model": ErrorResponse}}
)
def create_monitor(body: MonitorInput, session: SessionDep) -> Monitor:
    monitor = Monitor(**body.model_dump(mode="json"))
    session.add(monitor)
    _commit(session)
    return monitor


@router.get("/{monitor_id}", response_model=MonitorOut, responses={404: {"model": ErrorResponse}})
def get_monitor(monitor: MonitorDep) -> Monitor:
    return monitor


@router.get(
    "/{monitor_id}/checks", response_model=CheckPage, responses={404: {"model": ErrorResponse}}
)
def list_checks(
    monitor: MonitorDep, session: SessionDep, limit: Limit = 50, offset: Offset = 0
) -> dict[str, Any]:
    """Newest first."""
    checks = select(CheckResult).where(CheckResult.monitor_id == monitor.id)
    items = session.scalars(
        checks.order_by(CheckResult.checked_at.desc()).limit(limit).offset(offset)
    )
    total = session.scalar(select(func.count()).select_from(checks.subquery()))
    return {"items": items.all(), "total": total}


@router.patch(
    "/{monitor_id}",
    response_model=MonitorOut,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def update_monitor(body: MonitorUpdate, monitor: MonitorDep, session: SessionDep) -> Monitor:
    current = {field: getattr(monitor, field) for field in MonitorInput.model_fields}
    try:
        # Validate the result, not just the change: a new minimum may exceed the old maximum.
        merged = MonitorInput.model_validate(
            current | body.model_dump(mode="json", exclude_unset=True)
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    # Apply a new interval to the check already scheduled. Counting from the previous check, rather
    # than from now, keeps repeated edits from causing overlapping checks.
    monitor.next_check_at += timedelta(seconds=merged.interval_seconds - monitor.interval_seconds)
    monitor.updated_at = func.now()
    values = merged.model_dump(mode="json")
    if any(getattr(monitor, field) != values[field] for field in RESTARTS_EVIDENCE):
        monitor.evidence_from = func.now()
    for field, value in values.items():
        setattr(monitor, field, value)
    _commit(session)
    return monitor


@router.delete("/{monitor_id}", status_code=204, responses={404: {"model": ErrorResponse}})
def delete_monitor(monitor: MonitorDep, session: SessionDep) -> None:
    """Deletes the monitor and its history permanently. Pause it instead to keep them."""
    session.delete(monitor)
    session.commit()
