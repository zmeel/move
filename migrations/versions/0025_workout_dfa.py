"""Add workout_dfa: DFA alpha1 per workout with RR intervals.

The row hangs on workout_hrv, so it is removed with the RR intervals when a workout is
imported again. The worker fills the table for existing workouts.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HRV_KEY = sa.ForeignKey("workout_hrv.workout_id", ondelete="CASCADE")


def upgrade() -> None:
    """Create the table."""
    op.create_table(
        "workout_dfa",
        sa.Column("workout_id", sa.Integer(), HRV_KEY, primary_key=True),
        sa.Column("algorithm_version", sa.SmallInteger(), nullable=False),
        sa.Column("window_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("artefact_share", sa.REAL(), nullable=False),
        sa.Column("alpha1_median", sa.REAL(), nullable=True),
        sa.Column("hrvt1_bpm", sa.REAL(), nullable=True),
        sa.Column("alpha1_zones_s", ARRAY(sa.Integer()), nullable=False),
        sa.Column(
            "calculated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove the table; the worker can fill it again from the RR intervals."""
    op.drop_table("workout_dfa")
