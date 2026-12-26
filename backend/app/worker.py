"""The monitoring worker: python -m app.worker"""

import asyncio
import logging
import signal
import socket
import time
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.cleanup import delete_old_checks
from app.config import settings
from app.db import engine as default_engine
from app.incident_engine import update_incident
from app.models import CheckResult, Monitor, WorkerHeartbeat
from app.probe import ProbeResult, probe
from app.webhook import deliver_due

logger = logging.getLogger(__name__)

POLL_SECONDS = 1
CLEANUP_SECONDS = 3600
# shortcut: at most 10 checks at a time in one worker, raise it when checks start running late.
MAX_CONCURRENT_CHECKS = 10


def record_heartbeat(engine: Engine) -> None:
    beat = insert(WorkerHeartbeat).values(worker_id=socket.gethostname(), last_seen_at=func.now())
    with Session(engine) as session:
        session.execute(
            beat.on_conflict_do_update(
                index_elements=["worker_id"], set_={"last_seen_at": func.now()}
            )
        )
        session.commit()


def claim_due(engine: Engine, now: datetime, limit: int) -> list[Monitor]:
    """Take due monitors and schedule their next check, in one transaction.

    Another worker skips rows locked here, and after the commit they are no longer due. Counting
    from now means downtime leads to one check per monitor, not a burst of missed ones.
    """
    with Session(engine, expire_on_commit=False) as session:
        monitors = session.scalars(
            select(Monitor)
            .where(Monitor.enabled, Monitor.next_check_at <= now)
            .order_by(Monitor.next_check_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for monitor in monitors:
            monitor.next_check_at = now + timedelta(seconds=monitor.interval_seconds)
        session.commit()
        return list(monitors)


def save_result(engine: Engine, monitor_id: int, checked_at: datetime, result: ProbeResult) -> None:
    with Session(engine) as session:
        # The lock makes results of one monitor take turns, so an incident opens only once.
        monitor = session.get(Monitor, monitor_id, with_for_update=True)
        if monitor is None:
            return  # Deleted while the check was running.
        if monitor.last_check_at is None or checked_at > monitor.last_check_at:
            monitor.last_check_at = checked_at
        session.add(
            CheckResult(
                monitor_id=monitor_id,
                checked_at=checked_at,
                duration_ms=result.duration_ms,
                http_status=result.http_status,
                outcome=result.outcome,
                error_code=result.error_code,
            )
        )
        update_incident(session, monitor)
        session.commit()


async def check(engine: Engine, monitor: Monitor) -> None:
    checked_at = datetime.now(UTC)
    try:
        result = await probe(
            monitor.url,
            timeout_ms=monitor.timeout_ms,
            expected_status_min=monitor.expected_status_min,
            expected_status_max=monitor.expected_status_max,
            private_hosts=settings.allowed_private_hosts,
        )
        await asyncio.to_thread(save_result, engine, monitor.id, checked_at, result)
        # The URL is left out of the logs: its query string may contain a token.
        logger.info(
            "monitor=%s outcome=%s status=%s error=%s duration_ms=%s",
            monitor.id,
            result.outcome,
            result.http_status,
            result.error_code,
            result.duration_ms,
        )
    except Exception:
        # Leaves a gap in the history, which is the truth: this check produced no result.
        logger.exception("monitor=%s check lost", monitor.id)


async def clean_up(engine: Engine) -> None:
    try:
        await asyncio.to_thread(
            delete_old_checks, engine, datetime.now(UTC), settings.retention_days
        )
    except SQLAlchemyError:
        logger.exception("Cleanup failed, retrying in an hour")


async def run(engine: Engine, stop: asyncio.Event) -> None:
    running: set[asyncio.Task[None]] = set()
    delivery = asyncio.create_task(deliver_due(engine))
    cleanup = asyncio.create_task(clean_up(engine))
    last_cleanup = time.monotonic()
    while not stop.is_set():
        try:
            await asyncio.to_thread(record_heartbeat, engine)
            # Only claim what can start immediately, so a claimed check never waits in a queue.
            free = MAX_CONCURRENT_CHECKS - len(running)
            for monitor in await asyncio.to_thread(claim_due, engine, datetime.now(UTC), free):
                task = asyncio.create_task(check(engine, monitor))
                running.add(task)
                task.add_done_callback(running.discard)
        except SQLAlchemyError:
            logger.exception("Database unavailable, retrying")
        if delivery.done():
            delivery = asyncio.create_task(deliver_due(engine))
        if cleanup.done() and time.monotonic() - last_cleanup > CLEANUP_SECONDS:
            cleanup = asyncio.create_task(clean_up(engine))
            last_cleanup = time.monotonic()
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), POLL_SECONDS)
    await asyncio.wait({*running, delivery, cleanup})


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = asyncio.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(name, stop.set)
    logger.info("Worker started")
    await run(default_engine, stop)
    logger.info("Worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
