"""Give some activities their own MET value.

Running, swimming and trekking belong to the sport 'other' (4.0 MET). Without heart rate
they were counted as moderate activity of 4 MET, far below what they cost. Values from the
Compendium of Physical Activities: Ainsworth et al. (2011), Med Sci Sports Exerc
43(8):1575-1581.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (Sports Tracker activityId, MET, Compendium description)
ACTIVITY_METS = [
    (1, 8.0, "running, general"),
    (21, 5.8, "swimming laps, freestyle, slow, moderate or light effort"),
    (85, 6.0, "swimming, leisurely, not lap swimming, general"),
    (70, 6.0, "hiking, cross country"),
]


def upgrade() -> None:
    """Add activity_types.default_met and fill it for the activities above."""
    op.add_column("activity_types", sa.Column("default_met", sa.Float(), nullable=True))
    for activity_id, met, _description in ACTIVITY_METS:
        op.execute(
            sa.text(
                "UPDATE activity_types SET default_met = :met WHERE activity_id = :id"
            ).bindparams(met=met, id=activity_id)
        )


def downgrade() -> None:
    """Drop the column."""
    op.drop_column("activity_types", "default_met")
