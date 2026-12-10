"""Add plan_day_workouts: workouts added to a plan day by hand, or hidden from it.

A workout that strayed too far from the planned route is not found automatically; a person
can add it to the day. A workout that was found but does not belong to the day can be hidden.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")


def upgrade() -> None:
    """Create the table, with an index for deleting a workout."""
    op.create_table(
        "plan_day_workouts",
        sa.Column("plan_day_id", sa.Integer(), sa.ForeignKey("plan_days.id", ondelete="CASCADE")),
        sa.Column("workout_id", sa.Integer(), sa.ForeignKey("workouts.id", ondelete="CASCADE")),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("created_by", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("plan_day_id", "workout_id"),
        sa.CheckConstraint("kind IN ('added', 'hidden')", name="kind"),
    )
    op.create_index("ix_plan_day_workouts_workout_id", "plan_day_workouts", ["workout_id"])


def downgrade() -> None:
    """Remove the table."""
    op.drop_table("plan_day_workouts")
