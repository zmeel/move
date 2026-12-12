"""Add the route of a plan day before its last change, so that change can be undone.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """plan_days.previous_route: empty until a stretch of the route is changed."""
    previous = Geometry("LINESTRINGZ", srid=4326, spatial_index=False)
    op.add_column("plan_days", sa.Column("previous_route", previous, nullable=True))


def downgrade() -> None:
    """Remove the column again."""
    op.drop_column("plan_days", "previous_route")
