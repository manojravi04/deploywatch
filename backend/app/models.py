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


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(primary_key=True)
    last_seen_at: Mapped[datetime]
