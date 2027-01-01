"""Store per-account offline command receipts for safe retries."""

import sqlalchemy as sa

from alembic import op

revision = "f49aec152ba8"
down_revision = "d24b5a81e736"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sync_receipts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "owner_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("command_id", sa.String(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("resource_id", sa.String(), nullable=False),
        sa.Column("revision", sa.String(), nullable=False),
        sa.UniqueConstraint("owner_id", "command_id"),
    )
    op.create_index("ix_sync_receipts_owner_id", "sync_receipts", ["owner_id"])


def downgrade():
    op.drop_table("sync_receipts")
