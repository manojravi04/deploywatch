import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_engine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    """The process is up. Deliberately says nothing about the database."""
    return {"status": "ok"}


@router.get("/ready", responses={503: {"description": "Database unavailable"}})
def ready(engine: Annotated[Engine, Depends(get_engine)]) -> dict[str, str]:
    """The API can reach PostgreSQL. Says nothing about the monitoring worker."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("Readiness check failed", exc_info=True)
        raise HTTPException(
            503, {"code": "database_unavailable", "message": "The database is not reachable."}
        ) from exc
    return {"status": "ok"}
