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

def downgrade() -> None:
    op.drop_table("jobs")
    with op.batch_alter_table("pools") as batch:
        batch.drop_column("status")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("settings_email_summaries")
