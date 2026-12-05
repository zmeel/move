"""Store the speed-model and performance results per workout, and the version of the calculation.

- workout_metrics.algorithm_version: rows with an older version are calculated again.
- workout_metrics.flat_speed_ms: grade-corrected walking speed (SPEC 8.5).
- workout_metrics.estimated_power_w: modelled cycling power, an indication (SPEC 8.0.1).
- workout_metrics.best_power_*_w: best measured power over 5, 20 and 60 minutes (SPEC 8.6).

workout_metrics holds derived data only, so the upgrade empties it: the worker fills it again.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "workout_metrics"
RESULT_COLUMNS = (
    "flat_speed_ms",
    "estimated_power_w",
    "best_power_5min_w",
    "best_power_20min_w",
    "best_power_60min_w",
)


def upgrade() -> None:
    """Empty the derived metrics and add the new columns."""
    op.execute(f"DELETE FROM {TABLE}")
    op.add_column(TABLE, sa.Column("algorithm_version", sa.SmallInteger(), nullable=False))
    for name in RESULT_COLUMNS:
        op.add_column(TABLE, sa.Column(name, sa.Double()))


def downgrade() -> None:
    """Remove the new columns; the remaining metrics stay valid."""
    for name in reversed(RESULT_COLUMNS):
        op.drop_column(TABLE, name)
    op.drop_column(TABLE, "algorithm_version")
