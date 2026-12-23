"""Inspiration routes: a collection of example routes per person, and which a plan shows.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTE_TYPE = Geometry("LINESTRINGZ", srid=4326, spatial_index=False)


def moment_column(name: str) -> sa.Column:
    """When the row was made."""
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def create_inspiration_table() -> None:
    """The routes, each in the collection of one person (NULL: the admin from .env)."""
    owner_key = sa.ForeignKey("users.id", ondelete="SET NULL")
    op.create_table(
        "inspiration_routes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_user_id", sa.Integer(), owner_key, nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("source_url", sa.String(500), server_default="", nullable=False),
        sa.Column("source_file", sa.String(255), nullable=False),
        sa.Column("route", ROUTE_TYPE, nullable=False),
        sa.Column("has_elevation", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("ascent_m", sa.Float(), nullable=True),
        moment_column("created_at"),
    )
    op.create_index("ix_inspiration_routes_owner_user_id", "inspiration_routes", ["owner_user_id"])


def linked_column(name: str, target: str) -> sa.Column:
    """Half of the primary key: the row goes when what it points to goes."""
    key = sa.ForeignKey(f"{target}.id", ondelete="CASCADE")
    return sa.Column(name, sa.Integer(), key, primary_key=True)


def create_plan_link_table() -> None:
    """Which inspiration routes a plan shows."""
    op.create_table(
        "plan_inspirations",
        linked_column("plan_id", "plans"),
        linked_column("inspiration_id", "inspiration_routes"),
        moment_column("added_at"),
    )
    op.create_index("ix_plan_inspirations_inspiration_id", "plan_inspirations", ["inspiration_id"])


def upgrade() -> None:
    """The collection and its links to plans."""
    create_inspiration_table()
    create_plan_link_table()


def downgrade() -> None:
    """Remove both: the collected routes are lost."""
    op.drop_table("plan_inspirations")
    op.drop_table("inspiration_routes")
