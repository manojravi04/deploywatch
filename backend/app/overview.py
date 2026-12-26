from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select

from app.auth import require_admin
from app.db import SessionDep
from app.errors import ErrorResponse
from app.models import WorkerHeartbeat

router = APIRouter(prefix="/overview", tags=["overview"], dependencies=[Depends(require_admin)])

# The worker reports about once a second, so this allows for several missed reports.
WORKER_STALE_AFTER = timedelta(seconds=15)


class Overview(BaseModel):
    worker_healthy: bool
    worker_last_seen_at: datetime | None


@router.get("", responses={401: {"model": ErrorResponse}})
def get_overview(session: SessionDep) -> Overview:
    """Whether checks are running. While they are not, monitor states are out of date."""
    last_seen, now = session.execute(
        select(func.max(WorkerHeartbeat.last_seen_at), func.now())
    ).one()
    return Overview(
        worker_healthy=last_seen is not None and now - last_seen < WORKER_STALE_AFTER,
        worker_last_seen_at=last_seen,
    )
