from fastapi import APIRouter
from sqlalchemy import text

from app.db import SessionDep
from app.errors import ErrorResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    """The process is up. Deliberately says nothing about the database."""
    return {"status": "ok"}


@router.get("/ready", responses={503: {"model": ErrorResponse}})
def ready(session: SessionDep) -> dict[str, str]:
    """The API can reach PostgreSQL. Says nothing about the monitoring worker."""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
