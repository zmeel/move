"""Inspiration routes (inspiration.py in models): the collection of one person, and which routes
a plan shows. An owner is given as a user id; None is the admin from .env.
"""

from dataclasses import dataclass
from datetime import datetime

from geoalchemy2.elements import WKTElement
from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, defer

from move.db.models import InspirationRoute, PlanInspiration, User
from move.db.queries.plan_days import WGS84, NewDay, coordinates_wkt, horizontal_length_m

COORDINATE_DECIMALS = 5  # about 1 m


@dataclass(frozen=True)
class NewInspiration:
    """A route to add: its name, the file it is from, and its parts in order."""

    name: str
    source_file: str
    parts: list[NewDay]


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
    part_count: int  # the stages joined into it
    plan_count: int  # the plans that show it


def parts_wkt(parts: list[NewDay]) -> str:
    """The parts as a 3D WKT multi-line."""
    lines = ", ".join(coordinates_wkt(part.points, part.elevations_m) for part in parts)
    return f"MULTILINESTRING Z ({lines})"


def add_inspiration(
    session: Session, new_route: NewInspiration, owner_id: int | None
) -> InspirationRoute:
    """Add a route to the collection of owner_id. A gap between parts is no climbing."""
    ascents_m = [part.elevation.ascent_m for part in new_route.parts if part.elevation]
    route = InspirationRoute(
        owner_user_id=owner_id,
        name=new_route.name,
        source_file=new_route.source_file,
        route=WKTElement(parts_wkt(new_route.parts), srid=WGS84),
        has_elevation=any(part.elevations_m for part in new_route.parts),
        ascent_m=sum(ascents_m) if ascents_m else None,
    )
    session.add(route)
    session.flush()
    return route


def simplified_lines(tolerance_deg: float) -> ColumnElement:
    """GeoJSON of the route simplified, a line per part, without elevations."""
    flat = func.ST_Force2D(InspirationRoute.route)
    simplified = func.ST_SimplifyPreserveTopology(flat, tolerance_deg)
    # ST_Multi: simplifying gives a route of one part back as a plain line.
    return func.ST_AsGeoJSON(func.ST_Multi(simplified), COORDINATE_DECIMALS)


def in_collection(owner_id: int | None, only_id: int | None = None) -> ColumnElement:
    """Whether a route is in the collection of owner_id; with only_id: and is that route."""
    owned = InspirationRoute.owner_user_id.is_not_distinct_from(owner_id)
    return owned if only_id is None else owned & (InspirationRoute.id == only_id)


def own_inspirations(
    session: Session, owner_id: int | None, only_id: int | None = None
) -> list[InspirationRow]:
    """The collection of owner_id, newest first, or only one route of it."""
    route = InspirationRoute
    plan_count = select(func.count()).where(PlanInspiration.inspiration_id == route.id)
    query = (
        select(
            route.id, route.name, route.note, route.source_url, route.source_file,
            horizontal_length_m(route.route), route.ascent_m, route.created_at,
            func.ST_NumGeometries(route.route),
            plan_count.correlate(route).scalar_subquery(),
        )
        .where(in_collection(owner_id, only_id))
        .order_by(route.created_at.desc(), route.id.desc())
    )  # fmt: skip
    return [InspirationRow(*row) for row in session.execute(query)]


def own_inspiration(
    session: Session, inspiration_id: int, owner_id: int | None
) -> InspirationRoute | None:
    """The route, if it is in the collection of owner_id."""
    query = select(InspirationRoute).options(defer(InspirationRoute.route))  # it can be large
    return session.scalar(query.where(in_collection(owner_id, inspiration_id)))


def own_inspiration_lines(
    session: Session, owner_id: int | None, tolerance_deg: float, only_id: int | None = None
) -> list[tuple[int, str]]:
    """(id, GeoJSON of the simplified route) per route in the collection of owner_id, or of
    only one route of it."""
    query = select(InspirationRoute.id, simplified_lines(tolerance_deg))
    query = query.where(in_collection(owner_id, only_id))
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


def plan_inspiration_name(session: Session, plan_id: int, inspiration_id: int) -> str | None:
    """The name of the inspiration route, if the plan shows it (without its large line)."""
    query = (
        select(InspirationRoute.name)
        .join(PlanInspiration, PlanInspiration.inspiration_id == InspirationRoute.id)
        .where(PlanInspiration.plan_id == plan_id, InspirationRoute.id == inspiration_id)
    )
    return session.scalar(query)


def plan_inspiration_lines(
    session: Session, plan_id: int, tolerance_deg: float
) -> list[tuple[int, str, str | None, str]]:
    """(id, name, owner or None for the admin, GeoJSON) per route the plan shows, by name."""
    lines = simplified_lines(tolerance_deg)
    query = (
        select(InspirationRoute.id, InspirationRoute.name, User.username, lines)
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
