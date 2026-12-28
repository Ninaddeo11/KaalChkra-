"""Add the cases table for the analyst incident workflow."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "003"
down_revision = "002"


def upgrade():
    # Revision 001 builds every table in the current models, so a fresh
    # database already has cases by the time it reaches this revision.
    if sa.inspect(op.get_bind()).has_table("cases"):
        return
    op.create_table(
        "cases",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "run", sa.String(), sa.ForeignKey("scenario_runs.id"), nullable=False
        ),
        sa.Column(
            "info", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False
        ),
    )
    op.create_index("ix_cases_run", "cases", ["run"])


def downgrade():
    op.drop_index("ix_cases_run", "cases")
    op.drop_table("cases")
