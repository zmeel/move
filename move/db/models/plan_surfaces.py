"""The surface of the route of a plan day (asphalt, gravel, ...), from OpenStreetMap.

A day's route is cut into stretches of one surface, each as a part of the route between two
fractions of its length (0 = start, 1 = end), as PostGIS measures them on the route itself.
"""

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from move.db.base import Base, allowed_values

SURFACE_CLASSES = ("paved", "sett", "gravel", "unpaved", "unknown")
# pending: still to be looked up (by the worker); done: stored; failed: given up after retries.
SURFACE_STATUSES = ("pending", "done", "failed")
MAX_OSM_SURFACE_LENGTH = 50


class PlanDaySurface(Base):
    """One stretch of a day's route with a single surface.

    `osm_surface` is the surface tag of the OpenStreetMap way; NULL when the class was
    estimated from the kind of road (or is unknown).
    """

    __tablename__ = "plan_day_surfaces"
    __table_args__ = (
        allowed_values("surface", SURFACE_CLASSES),
        CheckConstraint(
            "0 <= start_fraction AND start_fraction < end_fraction AND end_fraction <= 1",
            name="fractions",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("plan_days.id", ondelete="CASCADE"), index=True)
    start_fraction: Mapped[float]
    end_fraction: Mapped[float]
    surface: Mapped[str] = mapped_column(String(10))
    osm_surface: Mapped[str | None] = mapped_column(String(MAX_OSM_SURFACE_LENGTH))
