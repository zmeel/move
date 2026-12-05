"""Let the web app queue a synchronisation, and record what the import cleaned per workout.

- sync_runs.status gets 'queued': the web app asks, the worker carries it out.
- At most one queued or running synchronisation per account (partial unique index).
- workouts.cleaning_report: how many GPS points and heart rate values were removed or
  filled in (SPEC section 8.8), so the UI can show that data was cleaned.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS_CHECK = "status"  # the naming convention turns this into ck_sync_runs_status
ACTIVE_RUN_INDEX = "uq_sync_runs_account_id_active"
STATUSES_BEFORE = "status IN ('running', 'succeeded', 'failed')"
STATUSES_AFTER = "status IN ('queued', 'running', 'succeeded', 'failed')"


def replace_status_check(condition: str) -> None:
    """Replace the check constraint on sync_runs.status."""
    op.drop_constraint(STATUS_CHECK, "sync_runs", type_="check")
    op.create_check_constraint(STATUS_CHECK, "sync_runs", condition)


def create_active_run_index() -> None:
    """Allow one queued or running synchronisation per account at most."""
    op.create_index(
        ACTIVE_RUN_INDEX,
        "sync_runs",
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def upgrade() -> None:
    """Add the sync queue and the cleaning report."""
    replace_status_check(STATUSES_AFTER)
    create_active_run_index()
    op.add_column("workouts", sa.Column("cleaning_report", postgresql.JSONB()))


def downgrade() -> None:
    """Remove the cleaning report and the sync queue (queued runs are deleted)."""
    op.drop_column("workouts", "cleaning_report")
    op.drop_index(ACTIVE_RUN_INDEX, table_name="sync_runs")
    op.execute("DELETE FROM sync_runs WHERE status = 'queued'")
    replace_status_check(STATUSES_BEFORE)
