from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, datetime: DateTime(timezone=True)}


class Monitor(Base):
    __tablename__ = "monitors"
    __table_args__ = (
        UniqueConstraint("url", name="uq_monitors_url"),
        CheckConstraint(
            "expected_status_min <= expected_status_max", name="ck_monitors_status_range"
        ),
        Index("ix_monitors_due", "next_check_at", postgresql_where=text("enabled")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    url: Mapped[str]
    enabled: Mapped[bool]
    # Shown on the status page, which needs no login.
    public: Mapped[bool] = mapped_column(server_default=text("false"))
    interval_seconds: Mapped[int]
    timeout_ms: Mapped[int]
    expected_status_min: Mapped[int]
    expected_status_max: Mapped[int]
    consecutive_failures_to_open: Mapped[int]
    consecutive_successes_to_close: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Set by the API on edits. Not automatic, because the worker also writes to this row.
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    next_check_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_check_at: Mapped[datetime | None]
    # Only checks from this moment on count towards opening or resolving an incident.
    evidence_from: Mapped[datetime] = mapped_column(server_default=func.now())

    last_check: Mapped[CheckResult | None] = relationship(
        primaryjoin="and_(CheckResult.monitor_id == Monitor.id, "
        "CheckResult.checked_at == Monitor.last_check_at)",
        viewonly=True,
        uselist=False,
        # A separate query: PostgreSQL cannot lock a row through an outer join.
        lazy="selectin",
    )


class CheckResult(Base):
    """One finished check. Rows are only ever added."""

    __tablename__ = "check_results"
    __table_args__ = (
        CheckConstraint("outcome IN ('UP', 'DOWN', 'ERROR')", name="ck_check_results_outcome"),
        Index("ix_check_results_history", "monitor_id", text("checked_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"))
    checked_at: Mapped[datetime]
    duration_ms: Mapped[int]
    http_status: Mapped[int | None]
    outcome: Mapped[str]
    error_code: Mapped[str | None]


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index(
            "uq_incidents_one_open_per_monitor",
            "monitor_id",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
        Index("ix_incidents_history", "monitor_id", text("opened_at DESC")),
        # Without these, deleting old check results would scan this table once per row.
        Index("ix_incidents_trigger_check", "trigger_check_id"),
        Index("ix_incidents_resolution_check", "resolution_check_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"))
    # Times of the first failed and first successful check, not of the ones that confirmed it.
    opened_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]
    # The checks that reached the thresholds.
    trigger_check_id: Mapped[int] = mapped_column(ForeignKey("check_results.id"))
    resolution_check_id: Mapped[int | None] = mapped_column(ForeignKey("check_results.id"))

    monitor: Mapped[Monitor] = relationship(lazy="joined", innerjoin=True)
    trigger_check: Mapped[CheckResult] = relationship(
        foreign_keys=[trigger_check_id], lazy="joined", innerjoin=True
    )


class Alert(Base):
    """One per incident transition, saved in the same transaction as the transition."""

    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("incident_id", "kind", name="uq_alerts_once_per_transition"),
        CheckConstraint("kind IN ('OPENED', 'RESOLVED')", name="ck_alerts_kind"),
        CheckConstraint(
            "webhook_status IN ('PENDING', 'SENT', 'FAILED')", name="ck_alerts_webhook_status"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    kind: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    read_at: Mapped[datetime | None]
    # Null if no webhook was set up when the alert was created.
    webhook_status: Mapped[str | None]
    webhook_attempts: Mapped[int] = mapped_column(server_default=text("0"))
    webhook_next_at: Mapped[datetime | None]

    incident: Mapped[Incident] = relationship(lazy="joined", innerjoin=True)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(primary_key=True)
    last_seen_at: Mapped[datetime]
