"""Everything recorded inside a workout: samples, laps, RR intervals, derived metrics, files."""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    REAL,
    Computed,
    Double,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from move.db.base import Base, allowed_values

INTENSITY_SOURCES = ("heart_rate", "speed_model", "met_table")
ZONE_METHODS = ("hr_max", "karvonen")
RAW_FILE_TYPES = ("fit", "detail_json")
POSITION_FROM_LAT_LON = "ST_SetSRID(ST_MakePoint(lon, lat), 4326)"
WORKOUT_FK = "workouts.id"


class WorkoutSample(Base):
    """One measurement (usually one per second) from the FIT file. REAL keeps the table small."""

    __tablename__ = "workout_samples"
    __table_args__ = (Index("ix_workout_samples_position", "position", postgresql_using="gist"),)

    workout_id: Mapped[int] = mapped_column(
        ForeignKey(WORKOUT_FK, ondelete="CASCADE"), primary_key=True
    )
    ts: Mapped[datetime] = mapped_column(primary_key=True)
    lat: Mapped[float | None] = mapped_column(Double)
    lon: Mapped[float | None] = mapped_column(Double)
    position: Mapped[object | None] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False),
        Computed(POSITION_FROM_LAT_LON, persisted=True),
    )
    elevation_m: Mapped[float | None] = mapped_column(REAL)
    hr: Mapped[int | None] = mapped_column(SmallInteger)
    speed_ms: Mapped[float | None] = mapped_column(REAL)
    cadence: Mapped[int | None] = mapped_column(SmallInteger)
    power_w: Mapped[int | None] = mapped_column(SmallInteger)
    distance_m: Mapped[float | None] = mapped_column(Double)
    vertical_speed_ms: Mapped[float | None] = mapped_column(REAL)
    temperature_c: Mapped[float | None] = mapped_column(REAL)
    ddfa: Mapped[float | None] = mapped_column(REAL)


class WorkoutLap(Base):
    """A lap or interval from the FIT file."""

    __tablename__ = "workout_laps"
    __table_args__ = (UniqueConstraint("workout_id", "lap_index"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workout_id: Mapped[int] = mapped_column(ForeignKey(WORKOUT_FK, ondelete="CASCADE"))
    lap_index: Mapped[int] = mapped_column(SmallInteger)
    start_time: Mapped[datetime]
    duration_s: Mapped[float]
    distance_m: Mapped[float | None]
    avg_hr: Mapped[int | None] = mapped_column(SmallInteger)
    max_hr: Mapped[int | None] = mapped_column(SmallInteger)
    avg_speed_ms: Mapped[float | None]
    ascent_m: Mapped[float | None]


class WorkoutHrv(Base):
    """All RR intervals (beat-to-beat times) of a workout, in milliseconds, as one array."""

    __tablename__ = "workout_hrv"

    workout_id: Mapped[int] = mapped_column(
        ForeignKey(WORKOUT_FK, ondelete="CASCADE"), primary_key=True
    )
    rr_intervals_ms: Mapped[list[float]] = mapped_column(ARRAY(REAL))


class WorkoutMetrics(Base):
    """Values Move derives from a workout; recalculated when the athlete profile changes."""

    __tablename__ = "workout_metrics"
    __table_args__ = (
        allowed_values("intensity_source", INTENSITY_SOURCES),
        allowed_values("zone_method", ZONE_METHODS),
    )

    workout_id: Mapped[int] = mapped_column(
        ForeignKey(WORKOUT_FK, ondelete="CASCADE"), primary_key=True
    )
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("athlete_profiles.id", ondelete="SET NULL")
    )
    intensity_source: Mapped[str] = mapped_column(String(20))
    trimp: Mapped[float | None]
    met_minutes: Mapped[float | None]
    moderate_min: Mapped[float | None]
    vigorous_min: Mapped[float | None]
    time_in_zones_s: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    # Seconds low, threshold and high in Seiler's three zones (82 and 87 % HRmax).
    seiler_zones_s: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    # The zone model really used for time_in_zones_s (Karvonen needs a resting heart rate).
    zone_method: Mapped[str | None] = mapped_column(String(10))
    efficiency_factor: Mapped[float | None]
    decoupling_pct: Mapped[float | None]
    algorithm_version: Mapped[int] = mapped_column(SmallInteger)
    flat_speed_ms: Mapped[float | None]
    estimated_power_w: Mapped[float | None]
    best_power_5min_w: Mapped[float | None]
    best_power_20min_w: Mapped[float | None]
    best_power_60min_w: Mapped[float | None]
    calculated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RawFile(Base):
    """An original file downloaded from Sports Tracker, kept unchanged in the rawdata volume."""

    __tablename__ = "raw_files"
    __table_args__ = (
        UniqueConstraint("workout_id", "file_type"),
        allowed_values("file_type", RAW_FILE_TYPES),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workout_id: Mapped[int] = mapped_column(ForeignKey(WORKOUT_FK, ondelete="CASCADE"))
    file_type: Mapped[str] = mapped_column(String(20))
    path: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    downloaded_at: Mapped[datetime] = mapped_column(server_default=func.now())
