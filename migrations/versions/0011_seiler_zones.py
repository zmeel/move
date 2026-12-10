"""Store the time in Seiler's three zones and the zone model really used, per workout.

- workout_metrics.seiler_zones_s: seconds below 82 %, between 82 and 87 %, and from 87 % HRmax.
- workout_metrics.zone_method: 'hr_max' or 'karvonen'; Karvonen falls back to HRmax when the
  profile has no resting heart rate.

The worker fills both when it recalculates (ALGORITHM_VERSION 2).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ZONE_METHOD_CHECK = "zone_method"  # the naming convention makes this ck_workout_metrics_zone_method


def upgrade() -> None:
    """Add the two columns and the allowed zone methods."""
    op.add_column(
        "workout_metrics",
        sa.Column("seiler_zones_s", postgresql.ARRAY(sa.Integer()), nullable=True),
    )
    op.add_column("workout_metrics", sa.Column("zone_method", sa.String(10), nullable=True))
    op.create_check_constraint(
        ZONE_METHOD_CHECK, "workout_metrics", "zone_method IN ('hr_max', 'karvonen')"
    )


def downgrade() -> None:
    """Drop the columns again."""
    op.drop_constraint(ZONE_METHOD_CHECK, "workout_metrics", type_="check")
    op.drop_column("workout_metrics", "zone_method")
    op.drop_column("workout_metrics", "seiler_zones_s")
