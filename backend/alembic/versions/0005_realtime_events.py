"""Phase 5: durable event log for real-time messaging and pool updates.

Revision ID: 0005_realtime_events
Revises: 0004_auth_security
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_realtime_events"
down_revision = "0004_auth_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "realtime_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("channel", sa.String(length=80), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_realtime_events_channel", "realtime_events", ["channel"])


def downgrade() -> None:
    op.drop_table("realtime_events")
