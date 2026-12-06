"""Give each account its own heart rate zone model.

- accounts.zone_model: JSON with method ('hr_max' or 'karvonen') and six limits in percent,
  like the setting 'zone_model'. NULL means the account uses the default from the settings
  screen, so existing accounts keep their zones.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add accounts.zone_model."""
    op.add_column("accounts", sa.Column("zone_model", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    """Remove accounts.zone_model: every account uses the default zones again."""
    op.drop_column("accounts", "zone_model")
