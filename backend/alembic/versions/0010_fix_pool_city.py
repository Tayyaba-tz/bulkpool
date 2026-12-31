"""Set each pool's city from its address. Older rows stored the neighbourhood as the city.

Revision ID: 0010_fix_pool_city
Revises: 0009_unify
"""
from alembic import op
import sqlalchemy as sa

from app.core.cities import city_from

revision = "0010_fix_pool_city"
down_revision = "0009_unify"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for pool_id, label in bind.execute(sa.text("SELECT id, location_label FROM pools")).fetchall():
        city = city_from(label)
        if city:
            bind.execute(sa.text("UPDATE pools SET city = :city WHERE id = :id"), {"city": city, "id": pool_id})


def downgrade() -> None:
    pass
