"""Index sync_runs on account and start time.

The account page shows the newest runs of an account and the worker checks every minute
whether an account's last run is older than the interval; both read by account and time.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX_NAME = "ix_sync_runs_account_id_started_at"


def upgrade() -> None:
    """Create the index on (account_id, started_at)."""
    op.create_index(INDEX_NAME, "sync_runs", ["account_id", "started_at"])


def downgrade() -> None:
    """Drop the index."""
    op.drop_index(INDEX_NAME, table_name="sync_runs")
