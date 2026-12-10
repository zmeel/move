"""Keep the elevation of every point of a plan day, so a split day gets its own climbing.

- plan_days.route becomes a LINESTRING Z: the elevation from the GPX per point. Existing
  days get elevation 0, because their elevations were not kept.
- plan_days.has_elevation: whether the Z values are real elevations. False for existing
  days, so splitting them does not invent climbing.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TO_3D = "ALTER TABLE plan_days ALTER COLUMN route TYPE geometry(LINESTRINGZ, 4326) "
TO_3D += "USING ST_Force3D(route)"
TO_2D = "ALTER TABLE plan_days ALTER COLUMN route TYPE geometry(LINESTRING, 4326) "
TO_2D += "USING ST_Force2D(route)"


def upgrade() -> None:
    """Add has_elevation and store routes with a Z value per point."""
    op.add_column(
        "plan_days",
        sa.Column("has_elevation", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute(TO_3D)


def downgrade() -> None:
    """Drop the elevations again."""
    op.execute(TO_2D)
    op.drop_column("plan_days", "has_elevation")
