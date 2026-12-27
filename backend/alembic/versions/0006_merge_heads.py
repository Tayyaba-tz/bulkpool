"""Join the two migration branches (platform and uploads; security and realtime).

Keeping both sets of revision ids means databases made from either branch can upgrade.

Revision ID: 0006_merge_heads
Revises: 0005_uploads, 0005_realtime_events
"""

revision = "0006_merge_heads"
down_revision = ("0005_uploads", "0005_realtime_events")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
