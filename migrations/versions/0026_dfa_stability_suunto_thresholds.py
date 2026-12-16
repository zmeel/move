"""Count DFA windows with an unstable heart rate, and store Suunto's ZoneSense thresholds.

- workout_dfa.unstable_count: windows that got no alpha1 because the heart rate changed more
  than 10 bpm. The worker recalculates every row (DFA algorithm version 2).
- workout_suunto_thresholds: aerobic and anaerobic threshold per workout from the FIT session.
  The worker fills it for existing workouts from the stored FIT files.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WORKOUT_KEY = sa.ForeignKey("workouts.id", ondelete="CASCADE")


def create_thresholds_table() -> None:
    """One row per workout whose FIT file was read for the thresholds."""
    op.create_table(
        "workout_suunto_thresholds",
        sa.Column("workout_id", sa.Integer(), WORKOUT_KEY, primary_key=True),
        sa.Column("aerobic_threshold_bpm", sa.REAL(), nullable=True),
        sa.Column("anaerobic_threshold_bpm", sa.REAL(), nullable=True),
    )


def upgrade() -> None:
    """Add the column and the table."""
    op.add_column(
        "workout_dfa",
        sa.Column("unstable_count", sa.Integer(), server_default="0", nullable=False),
    )
    create_thresholds_table()


def downgrade() -> None:
    """Remove the table and the column."""
    op.drop_table("workout_suunto_thresholds")
    op.drop_column("workout_dfa", "unstable_count")
