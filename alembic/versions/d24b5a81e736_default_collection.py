"""Add one default collection per account, keeping any existing trophies."""

from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa

from alembic import op

revision = "d24b5a81e736"
down_revision = "ed7a4c6f4a56"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "collections",
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "uq_default_per_owner",
        "collections",
        ["owner_id"],
        unique=True,
        sqlite_where=sa.text("is_default"),
        postgresql_where=sa.text("is_default"),
    )
    db = op.get_bind()
    name = "Non categorizzati"
    for owner in db.scalars(sa.text("SELECT id FROM users")):
        existing = db.scalar(
            sa.text("""
            SELECT id FROM collections
            WHERE owner_id=:owner AND name=:name AND season IS NULL AND archived_at IS NULL
            ORDER BY created_at, id LIMIT 1
        """),
            {"owner": owner, "name": name},
        )
        if existing:
            db.execute(
                sa.text("UPDATE collections SET is_default=true WHERE id=:id"), {"id": existing}
            )
        else:
            db.execute(
                sa.text("""
                INSERT INTO collections (id, owner_id, created_at, name, icon, description, is_default)
                VALUES (:id, :owner, :created, :name, 'star', '', true)
            """).bindparams(sa.bindparam("created", type_=sa.DateTime())),
                {
                    "id": str(uuid4()),
                    "owner": owner,
                    "name": name,
                    "created": datetime.now(UTC).replace(tzinfo=None),
                },
            )


def downgrade():
    # Keep the collections as ordinary groups: they may already contain trophies.
    op.drop_index("uq_default_per_owner", table_name="collections")
    op.drop_column("collections", "is_default")
