"""Add users who log in besides the admin, and the owner of each Sports Tracker account.

- users: login name (lower case), password hash (scrypt), whether the user may see all
  workouts, and whether the temporary password must still be changed.
- accounts.user_id: the user the account belongs to; NULL means the admin from .env, so
  all existing accounts stay with the admin.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
FOREIGN_KEY = "fk_accounts_user_id_users"  # the name the naming convention gives


def create_users() -> None:
    """The users table."""
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(50), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("can_see_all", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )


def add_account_owner() -> None:
    """accounts.user_id with an index; a user with accounts cannot be deleted."""
    op.add_column("accounts", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        FOREIGN_KEY, "accounts", "users", ["user_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_accounts_user_id", "accounts", ["user_id"])


def upgrade() -> None:
    """Create users and give accounts an owner."""
    create_users()
    add_account_owner()


def downgrade() -> None:
    """Remove the owner of accounts and the users table."""
    op.drop_index("ix_accounts_user_id", table_name="accounts")
    op.drop_constraint(FOREIGN_KEY, "accounts", type_="foreignkey")
    op.drop_column("accounts", "user_id")
    op.drop_table("users")
