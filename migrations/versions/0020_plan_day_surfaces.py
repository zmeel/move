"""Add the surface of plan routes: stretches per day, and whether it was looked up.

Existing days start as 'pending', so the worker looks up their surface too.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS_CHECK = "surface_status"  # the naming convention makes this ck_plan_days_surface_status
SURFACE_CLASSES = "surface IN ('paved', 'sett', 'gravel', 'unpaved', 'unknown')"
DAY_KEY = sa.ForeignKey("plan_days.id", ondelete="CASCADE")
FRACTIONS = "0 <= start_fraction AND start_fraction < end_fraction AND end_fraction <= 1"


def add_day_columns() -> None:
    """Every day gets a surface status ('pending' to start with) and a count of failures."""
    op.add_column(
        "plan_days",
        sa.Column("surface_status", sa.String(10), server_default="pending", nullable=False),
    )
    op.add_column(
        "plan_days",
        sa.Column("surface_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        STATUS_CHECK, "plan_days", "surface_status IN ('pending', 'done', 'failed')"
    )


def create_surface_table() -> None:
    """The stretches of one surface along a day's route, as fractions of the route."""
    op.create_table(
        "plan_day_surfaces",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day_id", sa.Integer(), DAY_KEY, nullable=False),
        sa.Column("start_fraction", sa.Float(), nullable=False),
        sa.Column("end_fraction", sa.Float(), nullable=False),
        sa.Column("surface", sa.String(10), nullable=False),
        sa.Column("osm_surface", sa.String(50), nullable=True),
        sa.CheckConstraint(SURFACE_CLASSES, name="surface"),
        sa.CheckConstraint(FRACTIONS, name="fractions"),
    )
    op.create_index("ix_plan_day_surfaces_day_id", "plan_day_surfaces", ["day_id"])


def upgrade() -> None:
    """Add the columns and the table."""
    add_day_columns()
    create_surface_table()


def downgrade() -> None:
    """Remove the table and the columns."""
    op.drop_table("plan_day_surfaces")
    op.drop_constraint(STATUS_CHECK, "plan_days", type_="check")
    op.drop_column("plan_days", "surface_attempts")
    op.drop_column("plan_days", "surface_status")
