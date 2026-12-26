from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import AliasPath, BaseModel, ConfigDict, Field
from sqlalchemy import Select, func, select, update

from app.auth import require_admin
from app.db import SessionDep
from app.errors import ErrorResponse
from app.models import Alert, Incident
from app.monitors import MonitorDep
from app.paging import POSTGRES_INT_MAX, Limit, Offset

router = APIRouter(
    tags=["incidents"],
    dependencies=[Depends(require_admin)],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


class IncidentOut(BaseModel):
    """`resolved_at` is null while the incident is open. The cause is from the confirming check."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    monitor_id: int
    monitor_name: str = Field(validation_alias=AliasPath("monitor", "name"))
    opened_at: datetime
    resolved_at: datetime | None
    http_status: int | None = Field(validation_alias=AliasPath("trigger_check", "http_status"))
    error_code: str | None = Field(validation_alias=AliasPath("trigger_check", "error_code"))


class IncidentPage(BaseModel):
    items: list[IncidentOut]
    total: int


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: Literal["OPENED", "RESOLVED"]
    created_at: datetime
    webhook_status: Literal["PENDING", "SENT", "FAILED"] | None
    incident: IncidentOut


class AlertPage(BaseModel):
    items: list[AlertOut]
    total: int


class ReadUpTo(BaseModel):
    up_to_id: Annotated[int, Field(ge=1, le=POSTGRES_INT_MAX)]


def _page(
    session: SessionDep, query: Select[Any], newest: Any, limit: int, offset: int
) -> dict[str, Any]:
    items = session.scalars(query.order_by(newest.desc()).limit(limit).offset(offset)).all()
    total = session.scalar(query.with_only_columns(func.count(), maintain_column_froms=True))
    return {"items": items, "total": total}


@router.get("/incidents", response_model=IncidentPage)
def list_incidents(
    session: SessionDep,
    status: Literal["open", "resolved"] | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> dict[str, Any]:
    """Newest first."""
    query = select(Incident)
    if status == "open":
        query = query.where(Incident.resolved_at.is_(None))
    elif status == "resolved":
        query = query.where(Incident.resolved_at.is_not(None))
    return _page(session, query, Incident.id, limit, offset)


@router.get(
    "/monitors/{monitor_id}/incidents",
    response_model=IncidentPage,
    responses={404: {"model": ErrorResponse}},
)
def list_monitor_incidents(
    monitor: MonitorDep, session: SessionDep, limit: Limit = 50, offset: Offset = 0
) -> dict[str, Any]:
    """Newest first."""
    query = select(Incident).where(Incident.monitor_id == monitor.id)
    return _page(session, query, Incident.id, limit, offset)


@router.get("/alerts", response_model=AlertPage)
def list_unread_alerts(
    session: SessionDep, limit: Limit = 50, offset: Offset = 0
) -> dict[str, Any]:
    """Unread alerts, newest first. Read ones remain visible as incidents."""
    return _page(session, select(Alert).where(Alert.read_at.is_(None)), Alert.id, limit, offset)


@router.post("/alerts/read", status_code=204)
def mark_alerts_read(body: ReadUpTo, session: SessionDep) -> None:
    """Send the newest ID you have seen, so alerts that arrived since then stay unread."""
    session.execute(
        update(Alert)
        .where(Alert.id <= body.up_to_id, Alert.read_at.is_(None))
        .values(read_at=func.now())
    )
    session.commit()
