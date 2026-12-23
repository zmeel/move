"""An inspiration route can have several parts (stages), with open gaps between them.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TO_PARTS = (
    "ALTER TABLE inspiration_routes ALTER COLUMN route "
    "TYPE geometry(MULTILINESTRINGZ, 4326) USING ST_Multi(route)"
)
# One line through all points: the gaps between the parts become straight lines.
TO_ONE_LINE = (
    "ALTER TABLE inspiration_routes ALTER COLUMN route "
    "TYPE geometry(LINESTRINGZ, 4326) USING ST_LineFromMultiPoint(ST_Points(route))"
)


def upgrade() -> None:
    """Every route becomes a route of one part; nothing else changes."""
    op.execute(TO_PARTS)


def downgrade() -> None:
    """Every route one line again; joined routes stay one route, with their gaps closed."""
    op.execute(TO_ONE_LINE)
