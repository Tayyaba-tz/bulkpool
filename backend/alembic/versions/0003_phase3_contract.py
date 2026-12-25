"""Phase 3 schema: persistent settings, avatar, logical conversation keys, quotes constraint, disputes.

Revision ID: 0003_phase3_contract
Revises: 0002_pool_details
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_phase3_contract"
down_revision = "0002_pool_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("avatar", sa.Text(), nullable=True))
        batch.add_column(sa.Column("phone_verified", sa.Boolean(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("settings_milestones", sa.Boolean(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("settings_buyer_messages", sa.Boolean(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("settings_seller_messages", sa.Boolean(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("settings_public_posts", sa.Boolean(), nullable=False, server_default="1"))

    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("key", sa.String(length=80), nullable=True))
        batch.add_column(
            sa.Column(
                "scope_user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", name="fk_conversations_scope_user"),
                nullable=True,
            )
        )
        batch.create_unique_constraint("uq_conversation_key", ["key"])

    with op.batch_alter_table("quote_tiers") as batch:
        batch.create_unique_constraint("uq_quote_tier", ["quote_id", "min_qty"])

    op.create_table(
        "support_disputes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("pool_id", sa.Integer(), sa.ForeignKey("pools.id"), nullable=True),
        sa.Column("pool_name", sa.String(length=180), nullable=True),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="Submitted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("support_disputes")
    with op.batch_alter_table("quote_tiers") as batch:
        batch.drop_constraint("uq_quote_tier", type_="unique")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_constraint("uq_conversation_key", type_="unique")
        batch.drop_column("scope_user_id")
        batch.drop_column("key")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("settings_public_posts")
        batch.drop_column("settings_seller_messages")
        batch.drop_column("settings_buyer_messages")
        batch.drop_column("settings_milestones")
        batch.drop_column("phone_verified")
        batch.drop_column("avatar")
