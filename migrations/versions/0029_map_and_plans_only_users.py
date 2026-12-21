"""Users who see only the map and the plans (users.map_and_plans_only).

Such a user has no Sports Tracker accounts of their own, so they never take part in the
competition or an analysis; on the map they see the workouts of everyone. Existing users keep
seeing everything they saw (false).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column; every existing user is an ordinary user."""
    column = sa.Column(
        "map_and_plans_only", sa.Boolean(), server_default=sa.false(), nullable=False
    )
    op.add_column("users", column)


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("users", "map_and_plans_only")
