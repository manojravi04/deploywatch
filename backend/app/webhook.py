"""Sends alerts to WEBHOOK_URL, if one is set.

Every alert is sent at least once. After a crash or a lost reply it may be sent twice, so
receivers can use the Idempotency-Key header to drop repeats.
"""

import asyncio
import json
import logging
import ssl
from datetime import UTC, datetime, timedelta
from typing import Any

import httpcore2
from sqlalchemy import Engine, exists, select
from sqlalchemy.orm import Session, aliased

from app.config import settings
from app.models import Alert
from app.probe import GuardedBackend

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 6
FIRST_RETRY = timedelta(seconds=30)  # Doubles each time: the last attempt is after 15 minutes.
TIMEOUT_SECONDS = 10


def claim_deliveries(engine: Engine, now: datetime, limit: int = 10) -> list[Alert]:
    """Take alerts that are due and schedule their retry first, so a crash cannot lose them."""
    earlier = aliased(Alert)
    with Session(engine, expire_on_commit=False) as session:
        alerts = session.scalars(
            select(Alert)
            .where(
                Alert.webhook_status == "PENDING",
                Alert.webhook_next_at <= now,
                # "Recovered" waits for "down" of the same incident.
                ~exists().where(
                    earlier.incident_id == Alert.incident_id,
                    earlier.id < Alert.id,
                    earlier.webhook_status == "PENDING",
                ),
            )
            .order_by(Alert.id)
            .limit(limit)
            .with_for_update(skip_locked=True, of=Alert)
        ).all()
        for alert in alerts:
            alert.webhook_next_at = now + FIRST_RETRY * 2**alert.webhook_attempts
            alert.webhook_attempts += 1
        session.commit()
        return list(alerts)


def finish(engine: Engine, alert_id: int, delivered: bool) -> None:
    with Session(engine) as session:
        alert = session.get(Alert, alert_id)
        if alert is None:
            return  # The monitor was deleted meanwhile.
        if delivered:
            alert.webhook_status = "SENT"
        elif alert.webhook_attempts >= MAX_ATTEMPTS:
            alert.webhook_status = "FAILED"
        session.commit()


def payload(alert: Alert) -> dict[str, Any]:
    incident = alert.incident
    name = incident.monitor.name
    down = alert.kind == "OPENED"
    return {
        "text": f"{name} is down" if down else f"{name} has recovered",
        "event": "incident.opened" if down else "incident.resolved",
        "incident_id": incident.id,
        "monitor": name,
        "opened_at": incident.opened_at.isoformat(),
        "resolved_at": incident.resolved_at and incident.resolved_at.isoformat(),
        "http_status": incident.trigger_check.http_status,
        "error_code": incident.trigger_check.error_code,
    }


async def send(url: str, alert_id: int, body: dict[str, Any]) -> bool:
    try:
        async with (
            asyncio.timeout(TIMEOUT_SECONDS),
            httpcore2.AsyncConnectionPool(
                ssl_context=ssl.create_default_context(),
                network_backend=GuardedBackend(settings.allowed_private_hosts),
            ) as pool,
            pool.stream(
                "POST",
                url,
                headers={
                    "Content-Type": "application/json",
                    "Idempotency-Key": f"deploywatch-alert-{alert_id}",
                    "User-Agent": "DeployWatch",
                },
                content=json.dumps(body).encode(),
            ) as response,
        ):
            delivered = 200 <= response.status < 300
            logger.info("alert=%s webhook_status=%s", alert_id, response.status)
            return delivered
    except Exception as exc:
        # Only the type: the message could contain the URL, which is often a secret.
        logger.warning("alert=%s webhook failed: %s", alert_id, type(exc).__name__)
        return False


async def deliver_due(engine: Engine) -> None:
    if not settings.webhook_url:
        return
    url = settings.webhook_url

    async def deliver(alert: Alert) -> None:
        delivered = await send(url, alert.id, payload(alert))
        await asyncio.to_thread(finish, engine, alert.id, delivered)

    try:
        alerts = await asyncio.to_thread(claim_deliveries, engine, datetime.now(UTC))
        await asyncio.gather(*map(deliver, alerts))
    except Exception:
        logger.exception("Webhook delivery interrupted, retrying later")
