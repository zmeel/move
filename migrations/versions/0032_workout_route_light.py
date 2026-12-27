"""Store each workout's route simplified to about 2 m, for the map and the plan queries.

PostgreSQL keeps the column up to date itself (a generated column). Adding it rewrites the
workouts table once.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTE_LIGHT = "ST_Simplify(route, 0.0000179662, true)"  # 2 m / 111 320 m per degree


def upgrade() -> None:
    """Add the simplified route."""
    column = sa.Column(
        "route_light",
        Geometry("LINESTRING", srid=4326, spatial_index=False),
        sa.Computed(ROUTE_LIGHT, persisted=True),
    )
    op.add_column("workouts", column)


def downgrade() -> None:
    """Drop the simplified route."""
    op.drop_column("workouts", "route_light")
