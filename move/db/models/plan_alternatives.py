"""Alternatives of a plan day's route: a copy someone made to try another way, next to the
route of the day. Only its owner changes it; the owner of the day's route may choose it, and
then it becomes the route of the day (and that route goes to the archive, plan_archive.py).

`owner_user_id` NULL means the admin from .env, as for plans. The surface and the legs go
along as JSON, as with a version (plan_route_versions.py): NULL surface is not known, NULL
legs is one fixed leg.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base

MAX_ROUTE_NAME_LENGTH = 200


class PlanDayAlternative(Base):
    """Another route for a day, made by one person from a copy."""

    __tablename__ = "plan_day_alternatives"

    id: Mapped[int] = mapped_column(primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("plan_days.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(MAX_ROUTE_NAME_LENGTH))
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    route: Mapped[object] = mapped_column(Geometry("LINESTRINGZ", srid=4326, spatial_index=False))
    has_elevation: Mapped[bool] = mapped_column(server_default=expression.false())
    ascent_m: Mapped[float | None]
    descent_m: Mapped[float | None]
    surfaces: Mapped[list | None] = mapped_column(JSONB)
    legs: Mapped[list | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
