"""Helpers for tests of the route editor: its URLs, the route being edited and route ends."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.planning.route_draft import WorkingRoute, concept_of, working_route
from tests.test_surface_lookup import two_day_plan, with_known_surface


def first_day(session: Session) -> tuple[int, int]:
    """A plan with two days whose surface is known; the ids of the plan and its first day.

    Day 1 runs east along latitude 50 from 4.00 to 4.02: gravel to 4.01, then asphalt."""
    plan = two_day_plan(session)
    first, _ = with_known_surface(session, plan)
    return plan.id, first


def editor(plan_id: int, day_id: int, action: str = "") -> str:
    """The URL of the route editor of a day, or of one of its actions."""
    return f"/plans/{plan_id}/days/{day_id}/editor" + (f"/{action}" if action else "")


def working(session: Session, day_id: int) -> WorkingRoute:
    """The route the editor shows for the day, read anew."""
    session.expire_all()
    day = session.get(PlanDay, day_id)
    return working_route(session, day, concept_of(session, day))


def ends(session: Session, route: object) -> tuple[float, float]:
    """The longitude of the first and the last point of a route."""
    query = select(func.ST_X(func.ST_StartPoint(route)), func.ST_X(func.ST_EndPoint(route)))
    start, end = session.execute(query).one()
    return round(start, 4), round(end, 4)


def surface_classes(route: WorkingRoute) -> list[str] | None:
    """The surface of each stretch of the route, None if not known."""
    return None if route.surfaces is None else [stretch.surface for stretch in route.surfaces]
