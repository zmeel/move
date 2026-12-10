"""Drop the unused GiST index on workout_samples.position.

Every query reads samples by workout_id (the primary key); none searches them by place. The
index only made each import slower and took disk space next to the largest table.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX_NAME = "ix_workout_samples_position"


def upgrade() -> None:
    """Drop the spatial index on the sample positions."""
    op.drop_index(INDEX_NAME, table_name="workout_samples", postgresql_using="gist")


def downgrade() -> None:
    """Create the spatial index again."""
    op.create_index(INDEX_NAME, "workout_samples", ["position"], postgresql_using="gist")
