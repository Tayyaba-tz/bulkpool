"""Join every branch into one schema: saved searches replace saved alerts; moderation,
verification records and order completion.

Revision ID: 0009_unify
Revises: 0007_background_tasks, 0008_map
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_unify"
down_revision = ("0007_background_tasks", "0008_map")
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "saved_alerts" in inspector.get_table_names():
        op.execute(
            "INSERT INTO saved_searches (user_id, name, keywords, category, city, min_score, active, created_at) "
            "SELECT user_id, 'Saved alert', keyword, NULLIF(category, ''), NULLIF(city, ''), 50, active_flag, created_at "
            "FROM (SELECT *, (1 = 1) AS active_flag FROM saved_alerts) AS old")
        op.drop_table("saved_alerts")
    if "settings_email_summaries" in {c["name"] for c in inspector.get_columns("users")}:
        with op.batch_alter_table("users") as batch:
            batch.drop_column("settings_email_summaries")
    op.add_column("pools", sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("pools", sa.Column("completed_at", sa.BigInteger(), nullable=True))
    op.create_table(
        "content_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("pool_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(40), nullable=False),
        sa.Column("details", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "verification_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("target", sa.String(80), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_records_user_id", "verification_records", ["user_id"])


def downgrade() -> None:
    op.add_column("users", sa.Column("settings_email_summaries", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.drop_table("verification_records")
    op.drop_table("content_reports")
    with op.batch_alter_table("pools") as batch:
        batch.drop_column("completed_at")
        batch.drop_column("hidden")
