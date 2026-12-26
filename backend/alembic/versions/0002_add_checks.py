"""Add check scheduling, results and worker heartbeats"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "monitors",
        sa.Column(
            "next_check_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.add_column("monitors", sa.Column("last_check_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_monitors_due", "monitors", ["next_check_at"], postgresql_where=sa.text("enabled")
    )
    op.create_table(
        "check_results",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("http_status", sa.Integer()),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.CheckConstraint("outcome IN ('UP', 'DOWN', 'ERROR')", name="ck_check_results_outcome"),
    )
    op.create_index(
        "ix_check_results_history", "check_results", ["monitor_id", sa.text("checked_at DESC")]
    )
    op.create_table(
        "worker_heartbeats",
        sa.Column("worker_id", sa.Text(), primary_key=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("worker_heartbeats")
    op.drop_table("check_results")
    op.drop_index("ix_monitors_due", "monitors")
    op.drop_column("monitors", "last_check_at")
    op.drop_column("monitors", "next_check_at")
