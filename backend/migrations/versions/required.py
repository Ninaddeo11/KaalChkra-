"""Require event ownership and authenticated principals on existing v1 databases."""

from alembic import op
from sqlalchemy import String

revision = "002"
down_revision = "001"


def migrate(nullable):
    for table, col in (
        ("events", "run"),
        ("incidents", "run"),
        ("users", "role"),
        ("users", "password"),
    ):
        with op.batch_alter_table(table) as batch:
            batch.alter_column(col, existing_type=String(), nullable=nullable)


def upgrade():
    migrate(False)


def downgrade():
    migrate(True)
