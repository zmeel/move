"""Add the legs of plan routes (support points with routed, straight or fixed parts between
them), for the day and for each version in the route editor.

Existing days and versions get no legs: each is one fixed leg, its route as imported.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DAY_KEY = sa.ForeignKey("plan_days.id", ondelete="CASCADE")
FRACTIONS = "0 <= start_fraction AND start_fraction < end_fraction AND end_fraction <= 1"


def create_leg_table() -> None:
    """The legs of a day's route, as fractions of the route."""
    op.create_table(
        "plan_day_legs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day_id", sa.Integer(), DAY_KEY, nullable=False),
        sa.Column("start_fraction", sa.Float(), nullable=False),
        sa.Column("end_fraction", sa.Float(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("profile", sa.String(50), nullable=True),
        sa.CheckConstraint("kind IN ('fixed', 'routed', 'straight')", name="kind"),
        sa.CheckConstraint(FRACTIONS, name="fractions"),
        sa.CheckConstraint("(kind = 'routed') = (profile IS NOT NULL)", name="profile"),
    )
    op.create_index("ix_plan_day_legs_day_id", "plan_day_legs", ["day_id"])


def upgrade() -> None:
    """The table for the day, a column for the versions."""
    create_leg_table()
    op.add_column("plan_route_versions", sa.Column("legs", JSONB(), nullable=True))


def downgrade() -> None:
    """Remove both again: every route becomes one fixed line, as it is."""
    op.drop_column("plan_route_versions", "legs")
    op.drop_index("ix_plan_day_legs_day_id", table_name="plan_day_legs")
    op.drop_table("plan_day_legs")
