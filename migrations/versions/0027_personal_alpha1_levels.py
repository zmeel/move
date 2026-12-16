"""Personal DFA alpha1 levels per athlete profile, and the levels each DFA row used.

- athlete_profiles.alpha1_aerobic / alpha1_anaerobic: alpha1 at the thresholds from a test;
  empty means the usual 0.75 and 0.5.
- workout_dfa.alpha1_aerobic / alpha1_anaerobic: the levels the row was calculated with. The
  existing rows used 0.75 and 0.5, so they get those values and need no recalculation.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEVEL_COLUMNS = ("alpha1_aerobic", "alpha1_anaerobic")
DEFAULT_LEVELS = {"alpha1_aerobic": "0.75", "alpha1_anaerobic": "0.5"}


def add_profile_levels() -> None:
    """Optional levels on the profile."""
    for name in LEVEL_COLUMNS:
        op.add_column("athlete_profiles", sa.Column(name, sa.Double(), nullable=True))


def add_used_levels() -> None:
    """Required levels on the DFA row; the default only fills the existing rows."""
    for name, default in DEFAULT_LEVELS.items():
        column = sa.Column(name, sa.REAL(), server_default=default, nullable=False)
        op.add_column("workout_dfa", column)
        op.alter_column("workout_dfa", name, server_default=None)


def upgrade() -> None:
    """Add the four columns."""
    add_profile_levels()
    add_used_levels()


def downgrade() -> None:
    """Remove the four columns."""
    for name in LEVEL_COLUMNS:
        op.drop_column("workout_dfa", name)
        op.drop_column("athlete_profiles", name)
