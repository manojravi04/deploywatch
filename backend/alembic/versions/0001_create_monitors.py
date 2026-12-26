"""Create monitors"""

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monitors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("timeout_ms", sa.Integer(), nullable=False),
        sa.Column("expected_status_min", sa.Integer(), nullable=False),
        sa.Column("expected_status_max", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures_to_open", sa.Integer(), nullable=False),
        sa.Column("consecutive_successes_to_close", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("url", name="uq_monitors_url"),
        sa.CheckConstraint(
            "expected_status_min <= expected_status_max", name="ck_monitors_status_range"
        ),
    )


def downgrade() -> None:
    op.drop_table("monitors")
