"""The inspiration of a plan or a day: the routes it shows, those of the viewer that come near,
and the rest of the viewer's collection to choose from.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import Plan
from move.db.queries.inspiration_nearby import InspirationChoice, inspiration_choices
from move.web.formatting import km_text, route_numbers_text, stages_text
from move.web.route_subjects import may_change
from move.web.viewer import Viewer


@dataclass(frozen=True)
class InspirationLine:
    """An inspiration route as the plan lists it."""

    route: InspirationChoice
    numbers: str
    owner_text: str  # empty for the viewer's own
    may_hide: bool


def numbers_text(route: InspirationChoice) -> str:
    """'120,0 km · ↑ 900 m · 8 etappes · 38,0 km in de buurt', without what does not apply."""
    nearby = f" · {km_text(route.nearby_m)} in de buurt" if route.nearby_m > 0 else ""
    numbers = route_numbers_text(route.distance_m, route.ascent_m)
    return numbers + stages_text(route.part_count) + nearby


def inspiration_line(viewer: Viewer, plan: Plan, route: InspirationChoice) -> InspirationLine:
    """One route with whose it is and whether the viewer may take it out of the plan."""
    owner = route.owner_name or get_settings().admin_username
    is_own = route.owner_user_id == viewer.user_id
    may_hide = may_change(plan, viewer, route.owner_user_id)
    return InspirationLine(route, numbers_text(route), "" if is_own else f"van {owner}", may_hide)


def inspiration_context(
    session: Session, viewer: Viewer, plan: Plan, day_id: int | None = None
) -> dict:
    """The routes shown, those near the plan (or the day) and the others, for the section."""
    choices = inspiration_choices(session, plan.id, viewer.user_id, day_id)
    lines = [inspiration_line(viewer, plan, route) for route in choices]
    hidden = [line for line in lines if not line.route.is_shown]
    return {
        "inspiration_shown": [line for line in lines if line.route.is_shown],
        "inspiration_nearby": [line for line in hidden if line.route.nearby_m > 0],
        "inspiration_others": [line for line in hidden if line.route.nearby_m == 0],
        "inspiration_day_id": day_id,
    }
