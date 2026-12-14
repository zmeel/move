"""Add an owner to the route of a plan day, alternatives of a day's route, and the archive of
a plan; versions can belong to an alternative.

Existing routes become the routes of the plan's owner (NULL: the admin from .env).

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTE_TYPE = Geometry("LINESTRINGZ", srid=4326, spatial_index=False)
OWNED_BY_PLAN_OWNER = sa.text("""
    UPDATE plan_days AS day SET route_owner_id = plan.owner_user_id
    FROM plans AS plan WHERE plan.id = day.plan_id
""")
REASONS = "reason IN ('replaced', 'removed', 'deleted', 'split', 'joined')"


def user_key() -> sa.ForeignKey:
    """A person who owns a route: the admin from .env (NULL) when the user is removed."""
    return sa.ForeignKey("users.id", ondelete="SET NULL")


def key_column(name: str, target: str, on_delete: str, *, nullable: bool) -> sa.Column:
    """A column pointing to the id of another table."""
    key = sa.ForeignKey(f"{target}.id", ondelete=on_delete)
    return sa.Column(name, sa.Integer(), key, nullable=nullable)


def moment_column(name: str) -> sa.Column:
    """When the row was made."""
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def route_columns() -> list[sa.Column]:
    """A route with its climbing, surface and legs, as kept apart from a day."""
    return [
        sa.Column("route", ROUTE_TYPE, nullable=False),
        sa.Column("has_elevation", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("ascent_m", sa.Float(), nullable=True),
        sa.Column("descent_m", sa.Float(), nullable=True),
        sa.Column("surfaces", JSONB(), nullable=True),
        sa.Column("legs", JSONB(), nullable=True),
    ]


def add_route_owner() -> None:
    """Whose route a day has; for now the plan's owner."""
    op.add_column("plan_days", sa.Column("route_owner_id", sa.Integer(), user_key()))
    op.create_index("ix_plan_days_route_owner_id", "plan_days", ["route_owner_id"])
    op.execute(OWNED_BY_PLAN_OWNER)


def create_alternative_table() -> None:
    """Other routes for a day, each made by one person."""
    op.create_table(
        "plan_day_alternatives",
        sa.Column("id", sa.Integer(), primary_key=True),
        key_column("day_id", "plan_days", "CASCADE", nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        key_column("owner_user_id", "users", "SET NULL", nullable=True),
        *route_columns(),
        moment_column("created_at"),
    )
    for column in ("day_id", "owner_user_id"):
        op.create_index(f"ix_plan_day_alternatives_{column}", "plan_day_alternatives", [column])


def create_archive_table() -> None:
    """Routes of a plan kept after they stopped being a day's route or an alternative."""
    op.create_table(
        "plan_archived_routes",
        sa.Column("id", sa.Integer(), primary_key=True),
        key_column("plan_id", "plans", "CASCADE", nullable=False),
        key_column("source_day_id", "plan_days", "SET NULL", nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("reason", sa.String(10), nullable=False),
        key_column("owner_user_id", "users", "SET NULL", nullable=True),
        sa.Column("archived_by", sa.String(50), nullable=False),
        *route_columns(),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        moment_column("archived_at"),
        sa.CheckConstraint(REASONS, name="reason"),
    )
    for column in ("plan_id", "source_day_id", "owner_user_id"):
        op.create_index(f"ix_plan_archived_routes_{column}", "plan_archived_routes", [column])


def add_version_alternative() -> None:
    """A version can belong to an alternative of the day instead of to its own route."""
    column = key_column("alternative_id", "plan_day_alternatives", "CASCADE", nullable=True)
    op.add_column("plan_route_versions", column)
    op.create_index(
        "ix_plan_route_versions_alternative_id", "plan_route_versions", ["alternative_id"]
    )


def upgrade() -> None:
    """Owner, alternatives, archive and versions of alternatives."""
    add_route_owner()
    create_alternative_table()
    create_archive_table()
    add_version_alternative()


def downgrade() -> None:
    """Remove all of it: alternatives, their versions and the archive are lost."""
    op.drop_index("ix_plan_route_versions_alternative_id", table_name="plan_route_versions")
    op.execute("DELETE FROM plan_route_versions WHERE alternative_id IS NOT NULL")
    op.drop_column("plan_route_versions", "alternative_id")
    op.drop_table("plan_archived_routes")
    op.drop_table("plan_day_alternatives")
    op.drop_index("ix_plan_days_route_owner_id", table_name="plan_days")
    op.drop_column("plan_days", "route_owner_id")
