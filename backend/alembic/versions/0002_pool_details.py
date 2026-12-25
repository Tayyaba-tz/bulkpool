"""Pool product details: link, MOQ range, tracking, thumbnail, price tiers, attachments.

Revision ID: 0002_pool_details
Revises: 0001_initial
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_pool_details"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pools") as batch:
        batch.add_column(sa.Column("link", sa.String(length=500), nullable=False, server_default=""))
        batch.add_column(sa.Column("moq_range", sa.String(length=20), nullable=False, server_default="ask"))
        batch.add_column(
            sa.Column("tracking", sa.String(length=80), nullable=False, server_default="Community updates")
        )
        batch.add_column(sa.Column("thumb", sa.Text(), nullable=True))

    op.create_table(
        "pool_tiers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_id", sa.Integer(), sa.ForeignKey("pools.id"), nullable=False),
        sa.Column("min_qty", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.UniqueConstraint("pool_id", "min_qty", name="uq_pool_tier"),
    )

    op.create_table(
        "pool_attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_id", sa.Integer(), sa.ForeignKey("pools.id"), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("storage_name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("pool_attachments")
    op.drop_table("pool_tiers")
    with op.batch_alter_table("pools") as batch:
        batch.drop_column("thumb")
        batch.drop_column("tracking")
        batch.drop_column("moq_range")
        batch.drop_column("link")
