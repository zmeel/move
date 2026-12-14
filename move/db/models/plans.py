"""Plans for trips still to be made: their routes per day, waypoints, notes and who sees them.

`owner_user_id` NULL means the plan belongs to the admin from .env. The owner chooses who
else sees the plan: users through plan_members, the admin through `shared_with_admin`.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base, allowed_values
from move.db.models.plan_surfaces import SURFACE_STATUSES

WAYPOINT_CATEGORIES = (
    "camping",
    "lodging",
    "bakery",
    "supermarket",
    "food",
    "water",
    "bike_shop",
    "other",
)


class SharedNotes:
    """Notes in Markdown that everyone who sees the plan may edit.

    The version goes up with every save, so a save based on an older version is refused
    instead of silently overwriting what someone else wrote (no lost updates).
    """

    notes: Mapped[str] = mapped_column(Text, server_default="")
    notes_version: Mapped[int] = mapped_column(server_default="0")
    notes_updated_by: Mapped[str | None] = mapped_column(String(50))
    notes_updated_at: Mapped[datetime | None]


class Plan(SharedNotes, Base):
    """A planned trip, with shared notes for the whole trip."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    shared_with_admin: Mapped[bool] = mapped_column(server_default=expression.false())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PlanMember(Base):
    """A user (not the owner) who may see and edit a plan."""

    __tablename__ = "plan_members"

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class PlanDay(SharedNotes, Base):
    """One day of a plan: a route from a GPX track, in the order of `position`, with its notes.

    The route keeps the elevation of every point as Z; `has_elevation` tells whether those
    are real elevations (False: the GPX had none, or the day predates migration 0010).
    `surface_status` says whether the surface of the route is known (plan_surfaces.py);
    `surface_attempts` counts failed look-ups since the last success. Earlier routes of the day
    are kept as versions (plan_route_versions.py). Only `route_owner_id` (NULL: the admin from
    .env) and the owner of the plan change the route; others make an alternative of it
    (plan_alternatives.py).
    """

    __tablename__ = "plan_days"
    # Deferred: moving days shifts positions one row at a time within one statement.
    __table_args__ = (
        UniqueConstraint("plan_id", "position", deferrable=True, initially="DEFERRED"),
        allowed_values("surface_status", SURFACE_STATUSES),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(200))
    source_file: Mapped[str] = mapped_column(String(255))
    route: Mapped[object] = mapped_column(Geometry("LINESTRINGZ", srid=4326, spatial_index=False))
    has_elevation: Mapped[bool] = mapped_column(server_default=expression.false())
    ascent_m: Mapped[float | None]
    descent_m: Mapped[float | None]
    surface_status: Mapped[str] = mapped_column(String(10), server_default="pending")
    surface_attempts: Mapped[int] = mapped_column(server_default="0")
    route_owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PlanWaypoint(Base):
    """A place on the map of a plan, such as a campsite, hotel, bakery or supermarket."""

    __tablename__ = "plan_waypoints"
    __table_args__ = (allowed_values("category", WAYPOINT_CATEGORIES),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    note: Mapped[str] = mapped_column(Text, server_default="")
    position: Mapped[object] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))
    created_by: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


PLAN_DAY_WORKOUT_KINDS = ("added", "hidden")


class PlanDayWorkout(Base):
    """A choice made by hand about a workout on a day: added to the day, or hidden from it.

    Workouts found automatically are not stored; a 'hidden' row only removes one of them.
    """

    __tablename__ = "plan_day_workouts"
    __table_args__ = (allowed_values("kind", PLAN_DAY_WORKOUT_KINDS),)

    plan_day_id: Mapped[int] = mapped_column(
        ForeignKey("plan_days.id", ondelete="CASCADE"), primary_key=True
    )
    workout_id: Mapped[int] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(10))
    created_by: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
