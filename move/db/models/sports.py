"""Sports known to Move and how Sports Tracker activity ids map onto them.

Several Sports Tracker activities can map onto one Move sport: everything outside the
five supported sports maps onto 'other' (see SPEC section 3 and docs/api-notes.md).
"""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression

from move.db.base import Base


class SportType(Base):
    """A sport as Move analyses it, such as walking or indoor_cycling."""

    __tablename__ = "sport_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name_nl: Mapped[str] = mapped_column(String(50))
    has_gps: Mapped[bool] = mapped_column(server_default=expression.false())
    counts_as_strength: Mapped[bool] = mapped_column(server_default=expression.false())
    default_met: Mapped[float]


class ActivityType(Base):
    """A Sports Tracker activityId, with the sport the watch records in the FIT file.

    `default_met` overrides the MET of the Move sport for activities that share a sport with
    very different ones, such as running and swimming under 'other' (migration 0017).
    """

    __tablename__ = "activity_types"

    activity_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(50))
    fit_sport: Mapped[str | None] = mapped_column(String(50))
    fit_sub_sport: Mapped[str | None] = mapped_column(String(50))
    sport_type_id: Mapped[int] = mapped_column(ForeignKey("sport_types.id"))
    default_met: Mapped[float | None]
