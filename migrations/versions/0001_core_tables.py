"""Create the PostGIS extension and the tables for sports, accounts, profiles and sync runs.

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")


def create_sport_tables() -> None:
    """Create sport_types (Move's sports) and activity_types (Sports Tracker activityIds)."""
    op.create_table(
        "sport_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(30), nullable=False, unique=True),
        sa.Column("name_nl", sa.String(50), nullable=False),
        sa.Column("has_gps", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("counts_as_strength", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("default_met", sa.Double(), nullable=False),
    )
    op.create_table(
        "activity_types",
        sa.Column("activity_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("fit_sport", sa.String(50)),
        sa.Column("fit_sub_sport", sa.String(50)),
        sa.Column("sport_type_id", sa.Integer(), sa.ForeignKey("sport_types.id"), nullable=False),
    )


def create_accounts_table() -> None:
    """Create accounts: one row per Sports Tracker account, with encrypted secrets."""
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("display_name", sa.String(100), nullable=False, unique=True),
        sa.Column("auth_method", sa.String(20), server_default="session_key", nullable=False),
        sa.Column("username", sa.String(255)),
        sa.Column("encrypted_session_key", sa.LargeBinary()),
        sa.Column("encrypted_password", sa.LargeBinary()),
        sa.Column("needs_new_key", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("privacy_zone_center", Geometry("POINT", srid=4326, spatial_index=False)),
        sa.Column("privacy_zone_radius_m", sa.Integer()),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("auth_method IN ('session_key', 'password')", name="auth_method"),
    )


def account_id_column() -> sa.Column:
    """Return the account_id column that child tables use; rows go when the account goes."""
    foreign_key = sa.ForeignKey("accounts.id", ondelete="CASCADE")
    return sa.Column("account_id", sa.Integer(), foreign_key, nullable=False)


def create_athlete_profiles_table() -> None:
    """Create athlete_profiles: physiological values per account, valid from a date."""
    op.create_table(
        "athlete_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        account_id_column(),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("sex", sa.String(6), nullable=False),
        sa.Column("birth_year", sa.SmallInteger(), nullable=False),
        sa.Column("weight_kg", sa.Double()),
        sa.Column("hr_max", sa.SmallInteger()),
        sa.Column("hr_rest", sa.SmallInteger()),
        sa.Column("vo2max", sa.Double()),
        sa.Column("ftp_w", sa.SmallInteger()),
        sa.UniqueConstraint("account_id", "valid_from"),
        sa.CheckConstraint("sex IN ('male', 'female')", name="sex"),
    )


def create_sync_runs_table() -> None:
    """Create sync_runs: a log of every synchronisation with Sports Tracker."""
    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        account_id_column(),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(10), server_default="running", nullable=False),
        sa.Column("new_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.CheckConstraint("status IN ('running', 'succeeded', 'failed')", name="status"),
    )


def create_app_settings_table() -> None:
    """Create app_settings: settings that can be changed in the UI."""
    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )


def upgrade() -> None:
    """Create PostGIS and the core tables."""
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    create_sport_tables()
    create_accounts_table()
    create_athlete_profiles_table()
    create_sync_runs_table()
    create_app_settings_table()


def downgrade() -> None:
    """Drop the core tables (the PostGIS extension stays, other databases may use it)."""
    for table in ("app_settings", "sync_runs", "athlete_profiles", "accounts"):
        op.drop_table(table)
    op.drop_table("activity_types")
    op.drop_table("sport_types")
