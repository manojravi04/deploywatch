"""Decides when an incident opens and resolves."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Alert, CheckResult, Incident, Monitor


def _alert(incident: Incident, kind: str) -> Alert:
    alert = Alert(incident_id=incident.id, kind=kind)
    if settings.webhook_url:
        alert.webhook_status = "PENDING"
        alert.webhook_next_at = func.now()
    return alert


def update_incident(session: Session, monitor: Monitor) -> None:
    """Open or resolve the monitor's incident if its latest results call for it.

    The caller holds a lock on the monitor and commits. The decision comes from stored results
    rather than counters, so restarts and results that arrive out of order cannot skew it.
    """
    incident = session.scalar(
        select(Incident).where(Incident.monitor_id == monitor.id, Incident.resolved_at.is_(None))
    )
    if incident is None:
        outcome, needed = "DOWN", monitor.consecutive_failures_to_open
    else:
        outcome, needed = "UP", monitor.consecutive_successes_to_close

    latest = session.scalars(
        select(CheckResult)
        .where(
            CheckResult.monitor_id == monitor.id,
            CheckResult.checked_at >= monitor.evidence_from,
            CheckResult.outcome != "ERROR",  # No request was made, so it is not evidence.
        )
        .order_by(CheckResult.checked_at.desc())
        .limit(needed)
    ).all()
    if len(latest) < needed or any(check.outcome != outcome for check in latest):
        return

    confirming, first = latest[0], latest[-1]
    if incident is None:
        incident = Incident(
            monitor_id=monitor.id, opened_at=first.checked_at, trigger_check_id=confirming.id
        )
        session.add(incident)
        session.flush()
        session.add(_alert(incident, "OPENED"))
    else:
        incident.resolved_at = first.checked_at
        incident.resolution_check_id = confirming.id
        session.add(_alert(incident, "RESOLVED"))
