"""Give every user a session version, so a new password logs out the other sessions.

The session cookie keeps the number from the login; when the password changes the number goes
up and older cookies no longer count.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add users.session_version, 0 for existing users."""
    op.add_column(
        "users",
        sa.Column("session_version", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    """Drop the column again."""
    op.drop_column("users", "session_version")
