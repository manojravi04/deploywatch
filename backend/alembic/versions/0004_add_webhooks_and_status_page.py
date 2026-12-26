"""Add webhook delivery, public monitors and indexes for cleanup"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "monitors",
        sa.Column("public", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("alerts", sa.Column("webhook_status", sa.Text()))
    op.add_column(
        "alerts",
        sa.Column("webhook_attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("alerts", sa.Column("webhook_next_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        "ck_alerts_webhook_status", "alerts", "webhook_status IN ('PENDING', 'SENT', 'FAILED')"
    )
    op.create_index("ix_incidents_trigger_check", "incidents", ["trigger_check_id"])
    op.create_index("ix_incidents_resolution_check", "incidents", ["resolution_check_id"])


def downgrade() -> None:
    op.drop_index("ix_incidents_resolution_check", "incidents")
    op.drop_index("ix_incidents_trigger_check", "incidents")
    op.drop_constraint("ck_alerts_webhook_status", "alerts")
    op.drop_column("alerts", "webhook_next_at")
    op.drop_column("alerts", "webhook_attempts")
    op.drop_column("alerts", "webhook_status")
    op.drop_column("monitors", "public")
