"""Remember workouts whose import keeps failing (import_failures).

After three failures of the same list item the worker skips the workout, instead of
downloading it again on every synchronisation.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create import_failures, one row per account and workoutKey."""
    op.create_table(
        "import_failures",
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("workout_key", sa.String(64), nullable=False),
        sa.Column("list_item_hash", sa.String(64), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "last_failed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "workout_key"),
    )


def downgrade() -> None:
    """Drop the table."""
    op.drop_table("import_failures")
