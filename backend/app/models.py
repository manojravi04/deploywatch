from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, datetime: DateTime(timezone=True)}


class Monitor(Base):
    __tablename__ = "monitors"
    __table_args__ = (
        UniqueConstraint("url", name="uq_monitors_url"),
        CheckConstraint(
            "expected_status_min <= expected_status_max", name="ck_monitors_status_range"
        ),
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
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
