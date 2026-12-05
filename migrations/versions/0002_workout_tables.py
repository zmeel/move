"""Create the workout tables: summaries, samples, laps, RR intervals, metrics and raw files.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
TIMESTAMP = sa.DateTime(timezone=True)


def workout_id_column(primary_key: bool = False) -> sa.Column:
    """Return the workout_id column that child tables use; rows go when the workout goes."""
    foreign_key = sa.ForeignKey("workouts.id", ondelete="CASCADE")
    return sa.Column(
        "workout_id", sa.Integer(), foreign_key, primary_key=primary_key, nullable=False
    )


def workout_identity_columns() -> list[sa.Column]:
    """Columns that identify a workout and place it in time."""
    account_fk = sa.ForeignKey("accounts.id", ondelete="CASCADE")
    activity_fk = sa.ForeignKey("activity_types.activity_id")
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), account_fk, nullable=False),
        sa.Column("workout_key", sa.String(64), nullable=False),
        sa.Column("activity_id", sa.Integer(), activity_fk, nullable=False),
        sa.Column("start_time", TIMESTAMP, nullable=False),
        sa.Column("utc_offset_min", sa.SmallInteger()),
    ]


def workout_summary_columns() -> list[sa.Column]:
    """Columns with the workout totals and averages, in SI units."""
    return [
        sa.Column("duration_s", sa.Double(), nullable=False),
        sa.Column("distance_m", sa.Double()),
        sa.Column("ascent_m", sa.Double()),
        sa.Column("descent_m", sa.Double()),
        sa.Column("avg_hr", sa.SmallInteger()),
        sa.Column("max_hr", sa.SmallInteger()),
        sa.Column("avg_speed_ms", sa.Double()),
        sa.Column("max_speed_ms", sa.Double()),
        sa.Column("avg_cadence", sa.SmallInteger()),
        sa.Column("avg_power_w", sa.SmallInteger()),
        sa.Column("energy_kcal", sa.Integer()),
        sa.Column("steps", sa.Integer()),
    ]


def workout_device_columns() -> list[sa.Column]:
    """Columns with values from the watch and Suunto's own calculations."""
    return [
        sa.Column("device_name", sa.String(100)),
        sa.Column("suunto_tss", sa.Double()),
        sa.Column("suunto_recovery_time_s", sa.Integer()),
        sa.Column("vo2max", sa.Double()),
        sa.Column("hr_coverage", sa.Double()),
        sa.Column("is_manually_added", sa.Boolean(), server_default=sa.false(), nullable=False),
    ]


def workout_import_columns() -> list[sa.Column]:
    """Columns about where the data came from, plus the route."""
    return [
        sa.Column("source", sa.String(10), server_default="summary", nullable=False),
        sa.Column("list_item_hash", sa.String(64), nullable=False),
        sa.Column("raw_summary", postgresql.JSONB(), nullable=False),
        sa.Column("route", Geometry("LINESTRING", srid=4326, spatial_index=False)),
        sa.Column("imported_at", TIMESTAMP, server_default=NOW, nullable=False),
        sa.Column("updated_at", TIMESTAMP, server_default=NOW, nullable=False),
    ]


def create_workouts_table() -> None:
    """Create workouts with an index for 'workouts of an account in a period' and the route."""
    op.create_table(
        "workouts",
        *workout_identity_columns(),
        *workout_summary_columns(),
        *workout_device_columns(),
        *workout_import_columns(),
        sa.UniqueConstraint("account_id", "workout_key"),
        sa.CheckConstraint("source IN ('fit', 'summary')", name="source"),
    )
    op.create_index("ix_workouts_account_id_start_time", "workouts", ["account_id", "start_time"])
    op.create_index("ix_workouts_route", "workouts", ["route"], postgresql_using="gist")


def sample_measurement_columns() -> list[sa.Column]:
    """Columns with the per-second measurements. REAL (4 bytes) keeps this big table small."""
    return [
        sa.Column("elevation_m", sa.REAL()),
        sa.Column("hr", sa.SmallInteger()),
        sa.Column("speed_ms", sa.REAL()),
        sa.Column("cadence", sa.SmallInteger()),
        sa.Column("power_w", sa.SmallInteger()),
        sa.Column("distance_m", sa.Double()),
        sa.Column("vertical_speed_ms", sa.REAL()),
        sa.Column("temperature_c", sa.REAL()),
        sa.Column("ddfa", sa.REAL()),
    ]


def create_workout_samples_table() -> None:
    """Create workout_samples; 'position' is computed by the database from lat and lon."""
    position = sa.Computed("ST_SetSRID(ST_MakePoint(lon, lat), 4326)", persisted=True)
    op.create_table(
        "workout_samples",
        workout_id_column(primary_key=True),
        sa.Column("ts", TIMESTAMP, primary_key=True, nullable=False),
        sa.Column("lat", sa.Double()),
        sa.Column("lon", sa.Double()),
        sa.Column("position", Geometry("POINT", srid=4326, spatial_index=False), position),
        *sample_measurement_columns(),
    )
    op.create_index(
        "ix_workout_samples_position", "workout_samples", ["position"], postgresql_using="gist"
    )


def create_workout_laps_table() -> None:
    """Create workout_laps: laps or intervals from the FIT file."""
    op.create_table(
        "workout_laps",
        sa.Column("id", sa.Integer(), primary_key=True),
        workout_id_column(),
        sa.Column("lap_index", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", TIMESTAMP, nullable=False),
        sa.Column("duration_s", sa.Double(), nullable=False),
        sa.Column("distance_m", sa.Double()),
        sa.Column("avg_hr", sa.SmallInteger()),
        sa.Column("max_hr", sa.SmallInteger()),
        sa.Column("avg_speed_ms", sa.Double()),
        sa.Column("ascent_m", sa.Double()),
        sa.UniqueConstraint("workout_id", "lap_index"),
    )


def create_workout_hrv_table() -> None:
    """Create workout_hrv: all RR intervals of a workout as one array, in milliseconds."""
    op.create_table(
        "workout_hrv",
        workout_id_column(primary_key=True),
        sa.Column("rr_intervals_ms", postgresql.ARRAY(sa.REAL()), nullable=False),
    )


def create_workout_metrics_table() -> None:
    """Create workout_metrics: values Move derives from a workout."""
    profile_fk = sa.ForeignKey("athlete_profiles.id", ondelete="SET NULL")
    allowed_sources = "intensity_source IN ('heart_rate', 'speed_model', 'met_table')"
    op.create_table(
        "workout_metrics",
        workout_id_column(primary_key=True),
        sa.Column("profile_id", sa.Integer(), profile_fk),
        sa.Column("intensity_source", sa.String(20), nullable=False),
        sa.Column("trimp", sa.Double()),
        sa.Column("met_minutes", sa.Double()),
        sa.Column("moderate_min", sa.Double()),
        sa.Column("vigorous_min", sa.Double()),
        sa.Column("time_in_zones_s", postgresql.ARRAY(sa.Integer())),
        sa.Column("efficiency_factor", sa.Double()),
        sa.Column("decoupling_pct", sa.Double()),
        sa.Column("calculated_at", TIMESTAMP, server_default=NOW, nullable=False),
        sa.CheckConstraint(allowed_sources, name="intensity_source"),
    )


def create_raw_files_table() -> None:
    """Create raw_files: the original downloads, kept in the rawdata volume."""
    op.create_table(
        "raw_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        workout_id_column(),
        sa.Column("file_type", sa.String(20), nullable=False),
        sa.Column("path", sa.String(500), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("downloaded_at", TIMESTAMP, server_default=NOW, nullable=False),
        sa.UniqueConstraint("workout_id", "file_type"),
        sa.CheckConstraint("file_type IN ('fit', 'detail_json')", name="file_type"),
    )


def upgrade() -> None:
    """Create all workout tables."""
    create_workouts_table()
    create_workout_samples_table()
    create_workout_laps_table()
    create_workout_hrv_table()
    create_workout_metrics_table()
    create_raw_files_table()


def downgrade() -> None:
    """Drop all workout tables, children first."""
    for table in ("raw_files", "workout_metrics", "workout_hrv", "workout_laps"):
        op.drop_table(table)
    op.drop_table("workout_samples")
    op.drop_table("workouts")
