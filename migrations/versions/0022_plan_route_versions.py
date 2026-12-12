"""Keep the routes of a plan day as versions, for the route editor's concept and its history.

plan_days.previous_route goes: a day that has one gets two saved versions, the previous route
and the route it has now (with its surface, if that is known).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DAY_KEY = sa.ForeignKey("plan_days.id", ondelete="CASCADE")
ROUTE_TYPE = Geometry("LINESTRINGZ", srid=4326, spatial_index=False)
SAVE_PREVIOUS = sa.text("""
    INSERT INTO plan_route_versions (day_id, kind, label, route, surfaces)
    SELECT id, 'saved', 'Route vóór de laatste wijziging', previous_route, NULL
    FROM plan_days WHERE previous_route IS NOT NULL ORDER BY id
""")
SAVE_CURRENT = sa.text("""
    INSERT INTO plan_route_versions (day_id, kind, label, route, surfaces)
    SELECT day.id, 'saved', 'Opgeslagen route', day.route,
           CASE WHEN day.surface_status = 'done' THEN (
               SELECT COALESCE(jsonb_agg(jsonb_build_array(
                   stretch.start_fraction, stretch.end_fraction, stretch.surface,
                   stretch.osm_surface) ORDER BY stretch.start_fraction), '[]'::jsonb)
               FROM plan_day_surfaces AS stretch WHERE stretch.day_id = day.id)
           END
    FROM plan_days AS day WHERE day.previous_route IS NOT NULL ORDER BY day.id
""")
RESTORE_PREVIOUS = sa.text("""
    UPDATE plan_days AS day SET previous_route = version.route
    FROM (
        SELECT day_id, route,
               ROW_NUMBER() OVER (PARTITION BY day_id ORDER BY id DESC) AS newest
        FROM plan_route_versions WHERE kind = 'saved'
    ) AS version
    WHERE version.day_id = day.id AND version.newest = 2
""")


def create_version_table() -> None:
    """One row per route of a day: saved, or a step of the concept (draft, undone)."""
    op.create_table(
        "plan_route_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day_id", sa.Integer(), DAY_KEY, nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("route", ROUTE_TYPE, nullable=False),
        sa.Column("surfaces", JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('saved', 'draft', 'undone')", name="kind"),
    )
    op.create_index("ix_plan_route_versions_day_id", "plan_route_versions", ["day_id"])


def upgrade() -> None:
    """Create the table, keep each previous route as a version, and drop the column."""
    create_version_table()
    op.execute(SAVE_PREVIOUS)
    op.execute(SAVE_CURRENT)
    op.drop_column("plan_days", "previous_route")


def downgrade() -> None:
    """The saved version before the newest becomes the previous route again."""
    op.add_column("plan_days", sa.Column("previous_route", ROUTE_TYPE, nullable=True))
    op.execute(RESTORE_PREVIOUS)
    op.drop_index("ix_plan_route_versions_day_id", table_name="plan_route_versions")
    op.drop_table("plan_route_versions")
