"""Map cache, daily usage counts and favourite areas.

Revision ID: 0008_map
Revises: 0007_engagement
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_map"
down_revision = "0007_engagement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "map_cache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cache_key", sa.String(200), nullable=False, unique=True),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "map_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("day", "provider", name="uq_map_usage_day_provider"),
    )
    op.create_table(
        "favourite_areas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("west", sa.Float(), nullable=False),
        sa.Column("south", sa.Float(), nullable=False),
        sa.Column("east", sa.Float(), nullable=False),
        sa.Column("north", sa.Float(), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_favourite_areas_user_id", "favourite_areas", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_favourite_areas_user_id", table_name="favourite_areas")
    op.drop_table("favourite_areas")
    op.drop_table("map_usage")
    op.drop_table("map_cache")
