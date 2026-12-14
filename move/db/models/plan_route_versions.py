"""Versions of the route of a plan day, made in the route editor (route_draft.py).

A 'saved' version is a route the day had (the latest is the route it has). While the editor
has a concept open, each change is a 'draft' version; an undone change becomes 'undone' until
it is done again or a new change replaces it. The surface goes along as JSON: a list of
[start_fraction, end_fraction, surface, osm_surface], or NULL when it is not known (it is
looked up again once the route is saved). So do the legs (plan_legs.py): a list of
[start_fraction, end_fraction, kind, profile], or NULL for one fixed leg.

Versions with an `alternative_id` belong to that alternative of the day
(plan_alternatives.py), the others to the day's own route.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from move.db.base import Base, allowed_values

SAVED, DRAFT, UNDONE = "saved", "draft", "undone"
VERSION_KINDS = (SAVED, DRAFT, UNDONE)
MAX_LABEL_LENGTH = 200


class PlanRouteVersion(Base):
    """A route of a day, saved before or part of the concept in the editor; newest has the
    highest id."""

    __tablename__ = "plan_route_versions"
    __table_args__ = (allowed_values("kind", VERSION_KINDS),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("plan_days.id", ondelete="CASCADE"), index=True)
    alternative_id: Mapped[int | None] = mapped_column(
        ForeignKey("plan_day_alternatives.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(MAX_LABEL_LENGTH))
    route: Mapped[object] = mapped_column(Geometry("LINESTRINGZ", srid=4326, spatial_index=False))
    surfaces: Mapped[list | None] = mapped_column(JSONB)
    legs: Mapped[list | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
