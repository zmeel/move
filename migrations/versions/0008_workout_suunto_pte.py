"""Store Suunto's Peak Training Effect (PTE) per workout.

- workouts.suunto_pte: Firstbeat scale 1.0-5.0, taken from the list item (raw_summary).
  Existing workouts are filled from raw_summary: the first number between 0 and 5 under a
  key 'pte', at any depth, like move.importer.summary.pte_of.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PTE_PATH = 'lax $.**.pte ? (@.type() == "number" && @ > 0 && @ <= 5)'
FILL_PTE_FROM_SUMMARY = f"""
UPDATE workouts
SET suunto_pte = (jsonb_path_query_first(raw_summary, '{PTE_PATH}'))::double precision
WHERE jsonb_path_exists(raw_summary, '{PTE_PATH}')
"""


def upgrade() -> None:
    """Add workouts.suunto_pte and fill it from the stored list items."""
    op.add_column("workouts", sa.Column("suunto_pte", sa.Float(), nullable=True))
    op.execute(FILL_PTE_FROM_SUMMARY)


def downgrade() -> None:
    """Remove workouts.suunto_pte; the value stays available in raw_summary."""
    op.drop_column("workouts", "suunto_pte")
