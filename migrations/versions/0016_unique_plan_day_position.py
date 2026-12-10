"""Make the position of a day unique within its plan.

Existing days are first numbered 1, 2, ... in their current order, so two days that shared a
position keep their order (by id). The constraint is deferred: moving days shifts positions
one row at a time, and only the end of the transaction has to be unique.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT_NAME = "uq_plan_days_plan_id_position"
RENUMBER_DAYS = """
UPDATE plan_days
SET position = numbered.new_position
FROM (
    SELECT id, row_number() OVER (PARTITION BY plan_id ORDER BY position, id) AS new_position
    FROM plan_days
) AS numbered
WHERE plan_days.id = numbered.id AND plan_days.position <> numbered.new_position
"""


def upgrade() -> None:
    """Number the days of each plan without gaps or doubles, then add the constraint."""
    op.execute(RENUMBER_DAYS)
    op.create_unique_constraint(
        CONSTRAINT_NAME,
        "plan_days",
        ["plan_id", "position"],
        deferrable=True,
        initially="DEFERRED",
    )


def downgrade() -> None:
    """Drop the constraint; the numbering stays."""
    op.drop_constraint(CONSTRAINT_NAME, "plan_days", type_="unique")
