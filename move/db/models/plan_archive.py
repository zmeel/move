"""The archive of a plan: routes that are no longer a day's route or an alternative, kept so
they can come back. A route lands here when an alternative replaces the day's route, when an
alternative is taken away, when its day is deleted, and from before a split or a join.

`source_day_id` is the day it came from while that day exists. `owner_user_id` is whose
route it was (NULL: the admin from .env); `archived_by` is who put it here. Surface and legs
go along as JSON, as with a version (plan_route_versions.py); `notes` keeps the notes of a
deleted day.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base, allowed_values
from move.db.models.plan_alternatives import MAX_ROUTE_NAME_LENGTH

REPLACED, REMOVED, DELETED, SPLIT, JOINED = "replaced", "removed", "deleted", "split", "joined"
ARCHIVE_REASONS = (REPLACED, REMOVED, DELETED, SPLIT, JOINED)


class PlanArchivedRoute(Base):
    """A route kept in the archive of a plan, with why it is there."""

    __tablename__ = "plan_archived_routes"
    __table_args__ = (allowed_values("reason", ARCHIVE_REASONS),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    source_day_id: Mapped[int | None] = mapped_column(
        ForeignKey("plan_days.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(MAX_ROUTE_NAME_LENGTH))
    reason: Mapped[str] = mapped_column(String(10))
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    archived_by: Mapped[str] = mapped_column(String(50))
    route: Mapped[object] = mapped_column(Geometry("LINESTRINGZ", srid=4326, spatial_index=False))
    has_elevation: Mapped[bool] = mapped_column(server_default=expression.false())
    ascent_m: Mapped[float | None]
    descent_m: Mapped[float | None]
    surfaces: Mapped[list | None] = mapped_column(JSONB)
    legs: Mapped[list | None] = mapped_column(JSONB)
    notes: Mapped[str] = mapped_column(Text, server_default="")
    archived_at: Mapped[datetime] = mapped_column(server_default=func.now())
