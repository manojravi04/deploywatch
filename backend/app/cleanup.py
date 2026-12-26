"""Deletes check results older than RETENTION_DAYS. Incidents are kept."""

import logging
from datetime import datetime, timedelta

from sqlalchemy import Engine, delete, exists, or_, select
from sqlalchemy.orm import Session

from app.models import CheckResult, Incident, Monitor

logger = logging.getLogger(__name__)

BATCH = 10_000


def delete_old_checks(engine: Engine, now: datetime, days: int) -> int:
    """Works in batches, so that no transaction holds its locks for long."""
    old = (
        select(CheckResult.id)
        .where(
            CheckResult.checked_at < now - timedelta(days=days),
            # The evidence for an incident.
            ~exists().where(
                or_(
                    Incident.trigger_check_id == CheckResult.id,
                    Incident.resolution_check_id == CheckResult.id,
                )
            ),
            # The current state of a monitor, which can be old if it is paused.
            ~exists().where(
                Monitor.id == CheckResult.monitor_id,
                Monitor.last_check_at == CheckResult.checked_at,
            ),
        )
        .limit(BATCH)
    )
    total = 0
    while True:
        with Session(engine) as session:
            ids = session.scalars(
                delete(CheckResult).where(CheckResult.id.in_(old)).returning(CheckResult.id)
            ).all()
            session.commit()
        total += len(ids)
        if len(ids) < BATCH:
            logger.info("Deleted %s check results older than %s days", total, days)
            return total
