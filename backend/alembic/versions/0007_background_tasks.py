"""Job queue, notifications and saved alerts.

Revision ID: 0007_background_tasks
Revises: 0006_merge_heads
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_background_tasks"
down_revision = "0006_merge_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("settings_email_summaries", sa.Boolean(), nullable=False,
                                     server_default=sa.false()))
    # NULL for existing pools: their first status run records the value without notifying.
    op.add_column("pools", sa.Column("status", sa.String(20), nullable=True))
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("run_at", sa.BigInteger(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("locked_at", sa.BigInteger(), nullable=True),
        sa.Column("finished_at", sa.BigInteger(), nullable=True),
        sa.Column("dedupe_key", sa.String(120), nullable=True, unique=True),
        sa.Column("last_error", sa.String(500), nullable=True),
    )
    op.create_index("ix_jobs_due", "jobs", ["status", "run_at"])
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("detail", sa.String(255), nullable=False),
        sa.Column("pool_id", sa.Integer(), nullable=True),
        sa.Column("dedupe_key", sa.String(120), nullable=False, unique=True),
        sa.Column("read", sa.Boolean(), nullable=False),
        sa.Column("summarized", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_table(
        "saved_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("keyword", sa.String(80), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_saved_alerts_user_id", "saved_alerts", ["user_id"])


def downgrade() -> None:
    op.drop_table("saved_alerts")
    op.drop_table("notifications")
    op.drop_table("jobs")
    with op.batch_alter_table("pools") as batch:
        batch.drop_column("status")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("settings_email_summaries")
