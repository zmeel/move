"""Inspiration routes (inspiration.py in models): the collection of one person, and which routes
a plan shows. An owner is given as a user id; None is the admin from .env.
"""

from dataclasses import dataclass
from datetime import datetime

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.models import InspirationRoute, PlanInspiration, User
from move.db.queries.plan_days import WGS84, NewDay, horizontal_length_m, line_wkt


@dataclass(frozen=True)
class InspirationRow:
    """A route as the collection lists it."""

    id: int
    name: str
    note: str
    source_url: str
    source_file: str
    distance_m: float
    ascent_m: float | None
    created_at: datetime
    plan_count: int  # the plans that show it


def add_inspiration(session: Session, new_route: NewDay, owner_id: int | None) -> InspirationRoute:
    """Add a route to the collection of owner_id."""
    elevation = new_route.elevation
    route = InspirationRoute(
        owner_user_id=owner_id,
        name=new_route.name,
        source_file=new_route.source_file,
        route=WKTElement(line_wkt(new_route.points, new_route.elevations_m), srid=WGS84),
        has_elevation=new_route.elevations_m is not None,
        ascent_m=elevation.ascent_m if elevation else None,
    )
    session.add(route)
    session.flush()
    return route


def own_inspirations(session: Session, owner_id: int | None) -> list[InspirationRow]:
    """The collection of owner_id, newest first."""
    route = InspirationRoute
    plan_count = select(func.count()).where(PlanInspiration.inspiration_id == route.id)
    query = (
        select(
            route.id, route.name, route.note, route.source_url, route.source_file,
            horizontal_length_m(route.route), route.ascent_m, route.created_at,
            plan_count.correlate(route).scalar_subquery(),
        )
        .where(route.owner_user_id.is_not_distinct_from(owner_id))
        .order_by(route.created_at.desc(), route.id.desc())
    )  # fmt: skip
    return [InspirationRow(*row) for row in session.execute(query)]


def own_inspiration(
    session: Session, inspiration_id: int, owner_id: int | None
) -> InspirationRoute | None:
    """The route, if it is in the collection of owner_id."""
    query = select(InspirationRoute).where(
        InspirationRoute.id == inspiration_id,
        InspirationRoute.owner_user_id.is_not_distinct_from(owner_id),
    )
    return session.scalar(query)


def own_inspiration_lines(
    session: Session, owner_id: int | None, tolerance_deg: float
) -> list[tuple[int, str]]:
    """(id, GeoJSON of the simplified route) per route in the collection of owner_id."""
    simplified = func.ST_SimplifyPreserveTopology(InspirationRoute.route, tolerance_deg)
    query = select(InspirationRoute.id, func.ST_AsGeoJSON(simplified))
    query = query.where(InspirationRoute.owner_user_id.is_not_distinct_from(owner_id))
    return [tuple(row) for row in session.execute(query)]


def plan_inspiration(
    session: Session, plan_id: int, inspiration_id: int
) -> InspirationRoute | None:
    """The inspiration route, if the plan shows it."""
    query = (
        select(InspirationRoute)
        .join(PlanInspiration, PlanInspiration.inspiration_id == InspirationRoute.id)
        .where(PlanInspiration.plan_id == plan_id, InspirationRoute.id == inspiration_id)
    )
    return session.scalar(query)


def plan_inspiration_lines(
    session: Session, plan_id: int, tolerance_deg: float
) -> list[tuple[int, str, str | None, str]]:
    """(id, name, owner or None for the admin, GeoJSON) per route the plan shows, by name."""
    simplified = func.ST_SimplifyPreserveTopology(InspirationRoute.route, tolerance_deg)
    query = (
        select(
            InspirationRoute.id, InspirationRoute.name, User.username, func.ST_AsGeoJSON(simplified)
        )
        .join(PlanInspiration, PlanInspiration.inspiration_id == InspirationRoute.id)
        .outerjoin(User, User.id == InspirationRoute.owner_user_id)
        .where(PlanInspiration.plan_id == plan_id)
        .order_by(InspirationRoute.name, InspirationRoute.id)
    )
    return [tuple(row) for row in session.execute(query)]


def show_in_plan(session: Session, plan_id: int, inspiration_id: int) -> None:
    """Show the route in the plan; nothing changes when the plan shows it already."""
    values = {"plan_id": plan_id, "inspiration_id": inspiration_id}
    session.execute(insert(PlanInspiration).values(**values).on_conflict_do_nothing())


def hide_from_plan(session: Session, plan_id: int, inspiration_id: int) -> None:
    """Take the route out of the plan; it stays in the collection of its owner."""
    query = delete(PlanInspiration).where(
        PlanInspiration.plan_id == plan_id, PlanInspiration.inspiration_id == inspiration_id
    )
    session.execute(query)
