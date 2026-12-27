"""One row per workout: the summary that the analyses and lists work with."""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import Computed, ForeignKey, Index, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base, allowed_values

WORKOUT_SOURCES = ("fit", "summary")
ROUTE_LIGHT = "ST_Simplify(route, 0.0000179662, true)"  # about 2 m


class Workout(Base):
    """A workout of one account. Units are SI and named in the column (m, s, m/s)."""

    __tablename__ = "workouts"
    __table_args__ = (
        UniqueConstraint("account_id", "workout_key"),
        Index("ix_workouts_account_id_start_time", "account_id", "start_time"),
        Index("ix_workouts_route", "route", postgresql_using="gist"),
        allowed_values("source", WORKOUT_SOURCES),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    workout_key: Mapped[str] = mapped_column(String(64))
    activity_id: Mapped[int] = mapped_column(ForeignKey("activity_types.activity_id"))
    start_time: Mapped[datetime]
    utc_offset_min: Mapped[int | None] = mapped_column(SmallInteger)

    duration_s: Mapped[float]
    distance_m: Mapped[float | None]
    ascent_m: Mapped[float | None]
    descent_m: Mapped[float | None]
    avg_hr: Mapped[int | None] = mapped_column(SmallInteger)
    max_hr: Mapped[int | None] = mapped_column(SmallInteger)
    avg_speed_ms: Mapped[float | None]
    max_speed_ms: Mapped[float | None]
    avg_cadence: Mapped[int | None] = mapped_column(SmallInteger)
    avg_power_w: Mapped[int | None] = mapped_column(SmallInteger)
    energy_kcal: Mapped[int | None]
    steps: Mapped[int | None]

    device_name: Mapped[str | None] = mapped_column(String(100))
    suunto_tss: Mapped[float | None]
    suunto_pte: Mapped[float | None]
    suunto_recovery_time_s: Mapped[int | None]
    vo2max: Mapped[float | None]
    hr_coverage: Mapped[float | None]
    is_manually_added: Mapped[bool] = mapped_column(server_default=expression.false())

    source: Mapped[str] = mapped_column(String(10), server_default="summary")
    list_item_hash: Mapped[str] = mapped_column(String(64))
    raw_summary: Mapped[dict]
    cleaning_report: Mapped[dict | None]
    route: Mapped[object | None] = mapped_column(
        Geometry("LINESTRING", srid=4326, spatial_index=False)
    )
    # The route without detail smaller than 2 m, kept by PostgreSQL: the map and plan queries.
    route_light: Mapped[object | None] = mapped_column(
        Geometry("LINESTRING", srid=4326, spatial_index=False),
        Computed(ROUTE_LIGHT, persisted=True),
        deferred=True,
    )
    imported_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
