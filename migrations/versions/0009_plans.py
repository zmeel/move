"""Add plans: trips still to be made, with routes per day, waypoints and shared notes.

- plans: name, owner (NULL: the admin), whether the admin may see it, and the shared notes
  with a version number, so two people cannot silently overwrite each other's text.
- plan_members: the users the owner shares the plan with.
- plan_days: one route per day, from a track in an uploaded GPX file.
- plan_waypoints: places on the map (campsite, hotel, bakery, supermarket, ...).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
WAYPOINT_CATEGORIES = (
    "camping",
    "lodging",
    "bakery",
    "supermarket",
    "food",
    "water",
    "bike_shop",
    "other",
)


def plan_reference() -> sa.Column:
    """plan_id: deleting a plan deletes everything in it."""
    return sa.Column(
        "plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False
    )


def create_plans() -> None:
    """The plans table; a deleted owner hands the plan to the admin."""
    op.create_table(
        "plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("owner_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("shared_with_admin", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        sa.Column("notes_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("notes_updated_by", sa.String(50)),
        sa.Column("notes_updated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_plans_owner_user_id", "plans", ["owner_user_id"])


def create_plan_members() -> None:
    """The users a plan is shared with."""
    op.create_table(
        "plan_members",
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.PrimaryKeyConstraint("plan_id", "user_id"),
    )
    op.create_index("ix_plan_members_user_id", "plan_members", ["user_id"])


def create_plan_days() -> None:
    """One route per day of a plan."""
    op.create_table(
        "plan_days",
        sa.Column("id", sa.Integer(), primary_key=True),
        plan_reference(),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("source_file", sa.String(255), nullable=False),
        sa.Column("route", Geometry("LINESTRING", srid=4326, spatial_index=False), nullable=False),
        sa.Column("ascent_m", sa.Float()),
        sa.Column("descent_m", sa.Float()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_plan_days_plan_id", "plan_days", ["plan_id"])


def create_plan_waypoints() -> None:
    """Places on the map of a plan."""
    categories = ", ".join(f"'{category}'" for category in WAYPOINT_CATEGORIES)
    op.create_table(
        "plan_waypoints",
        sa.Column("id", sa.Integer(), primary_key=True),
        plan_reference(),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("position", Geometry("POINT", srid=4326, spatial_index=False), nullable=False),
        sa.Column("created_by", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint(f"category IN ({categories})", name="category"),
    )
    op.create_index("ix_plan_waypoints_plan_id", "plan_waypoints", ["plan_id"])


def upgrade() -> None:
    """Create the four plan tables."""
    create_plans()
    create_plan_members()
    create_plan_days()
    create_plan_waypoints()


def downgrade() -> None:
    """Remove the plan tables."""
    for table in ("plan_waypoints", "plan_days", "plan_members", "plans"):
        op.drop_table(table)
