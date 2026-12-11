"""Add notes to plan days: the same shared Markdown text as a plan has, per day.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTES_COLUMNS = ("notes", "notes_version", "notes_updated_by", "notes_updated_at")


def upgrade() -> None:
    """Every day starts with empty notes at version 0."""
    op.add_column("plan_days", sa.Column("notes", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "plan_days", sa.Column("notes_version", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("plan_days", sa.Column("notes_updated_by", sa.String(50), nullable=True))
    op.add_column(
        "plan_days", sa.Column("notes_updated_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Remove the notes of the days."""
    for column in NOTES_COLUMNS:
        op.drop_column("plan_days", column)
