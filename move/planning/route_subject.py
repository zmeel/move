"""What the route editor changes: the route of a day, or one of the day's alternatives
(plan_alternatives.py). Both have a concept with steps and saved versions of their own; an
alternative keeps its surface and legs as JSON, the day in rows of their own.
"""

from dataclasses import dataclass

from move.db.models import PlanDay, PlanDayAlternative
from move.db.queries.route_geometry import Route


@dataclass(frozen=True)
class RouteSubject:
    """A day's own route (alternative None), or one of its alternatives."""

    day: PlanDay
    alternative: PlanDayAlternative | None = None

    @property
    def alternative_id(self) -> int | None:
        """The alternative's id; None for the day's own route."""
        return None if self.alternative is None else self.alternative.id

    @property
    def route(self) -> Route:
        """The route as saved, before any step of a concept."""
        return self.day.route if self.alternative is None else self.alternative.route

    @property
    def has_elevation(self) -> bool:
        """Whether the route's elevations are real."""
        holder = self.day if self.alternative is None else self.alternative
        return holder.has_elevation

    @property
    def owner_id(self) -> int | None:
        """Who may change the route besides the plan's owner (None: the admin)."""
        if self.alternative is None:
            return self.day.route_owner_id
        return self.alternative.owner_user_id
