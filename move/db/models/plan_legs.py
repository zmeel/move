"""The legs of a plan day's route: the parts between its support points (steunpunten).

A leg is 'fixed' (a line as imported from GPX, or kept from before), 'routed' (found by
BRouter between its two support points, with a profile) or 'straight' (a straight line, such
as a ferry). Like the surface, a leg lies between two fractions of the route. A day without
legs is one fixed leg: its route as imported.
"""

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from move.db.base import Base, allowed_values

FIXED, ROUTED, STRAIGHT = "fixed", "routed", "straight"
LEG_KINDS = (FIXED, ROUTED, STRAIGHT)
MAX_PROFILE_LENGTH = 50


class PlanDayLeg(Base):
    """One leg of a day's route; `profile` is the BRouter profile of a routed leg."""

    __tablename__ = "plan_day_legs"
    __table_args__ = (
        allowed_values("kind", LEG_KINDS),
        CheckConstraint(
            "0 <= start_fraction AND start_fraction < end_fraction AND end_fraction <= 1",
            name="fractions",
        ),
        CheckConstraint("(kind = 'routed') = (profile IS NOT NULL)", name="profile"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("plan_days.id", ondelete="CASCADE"), index=True)
    start_fraction: Mapped[float]
    end_fraction: Mapped[float]
    kind: Mapped[str] = mapped_column(String(10))
    profile: Mapped[str | None] = mapped_column(String(MAX_PROFILE_LENGTH))
