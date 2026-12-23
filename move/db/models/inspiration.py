"""Routes to get ideas from (inspiration): GPX files a person collects, apart from any plan, and
which of them a plan shows.

An inspiration route is never part of a trip: it does not count in distances, profiles or GPX
downloads. `owner_user_id` is whose collection it is in (NULL: the admin from .env, as for
plans). It has one or more parts: the stages of a long route joined into one, with the gaps
between them left open. A row in plan_inspirations shows the route in that plan, to everyone who
sees the plan.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base

MAX_INSPIRATION_NAME_LENGTH = 200
MAX_SOURCE_URL_LENGTH = 500


class InspirationRoute(Base):
    """A route someone keeps as an example for routes of their own."""

    __tablename__ = "inspiration_routes"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(MAX_INSPIRATION_NAME_LENGTH))
    note: Mapped[str] = mapped_column(Text, server_default="")
    source_url: Mapped[str] = mapped_column(String(MAX_SOURCE_URL_LENGTH), server_default="")
    source_file: Mapped[str] = mapped_column(String(255))
    route: Mapped[object] = mapped_column(
        Geometry("MULTILINESTRINGZ", srid=4326, spatial_index=False)
    )
    has_elevation: Mapped[bool] = mapped_column(server_default=expression.false())
    ascent_m: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PlanInspiration(Base):
    """An inspiration route shown in a plan."""

    __tablename__ = "plan_inspirations"

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )
    inspiration_id: Mapped[int] = mapped_column(
        ForeignKey("inspiration_routes.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())
