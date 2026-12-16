"""Keep the heart rate and alpha1 of every window with alpha1 in workout_dfa.

The profile form estimates personal alpha1 levels from these windows across many workouts,
without reading the RR intervals again. Existing rows get empty arrays; the worker fills them
when it recalculates every row (DFA algorithm version 3).

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WINDOW_COLUMNS = ("window_hr_bpm", "window_alpha1")


def upgrade() -> None:
    """Add both arrays; the default only fills the existing rows."""
    for name in WINDOW_COLUMNS:
        array = postgresql.ARRAY(sa.REAL())
        op.add_column("workout_dfa", sa.Column(name, array, server_default="{}", nullable=False))
        op.alter_column("workout_dfa", name, server_default=None)


def downgrade() -> None:
    """Remove both arrays."""
    for name in WINDOW_COLUMNS:
        op.drop_column("workout_dfa", name)
