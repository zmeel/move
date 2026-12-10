"""The waypoints of a plan: adding, changing, listing and finding duplicates."""

from dataclasses import dataclass

from geoalchemy2 import Geography
from geoalchemy2.elements import WKTElement
from sqlalchemy import cast, delete, func, select
from sqlalchemy.orm import Session

from move.db.models import PlanWaypoint

WGS84 = 4326
SAME_PLACE_M = 25.0  # a GPX waypoint this close to one with the same name is not added again


@dataclass(frozen=True)
class WaypointRow:
    """A waypoint as the plan page and map show it."""

    id: int
    category: str
    name: str
    note: str
    lat: float
    lon: float
    created_by: str


def point_element(lat: float, lon: float) -> WKTElement:
    """A WGS84 point, longitude first."""
    return WKTElement(f"POINT({lon} {lat})", srid=WGS84)


def add_waypoint(session: Session, plan_id: int, values: dict, created_by: str) -> PlanWaypoint:
    """Add a waypoint from category, name, note, lat and lon."""
    waypoint = PlanWaypoint(plan_id=plan_id, created_by=created_by)
    waypoint.category, waypoint.name = values["category"], values["name"]
    waypoint.note = values.get("note", "")
    waypoint.position = point_element(values["lat"], values["lon"])
    session.add(waypoint)
    session.flush()
    return waypoint


def plan_waypoint(session: Session, plan_id: int, waypoint_id: int) -> PlanWaypoint | None:
    """A waypoint of this plan, or None."""
    query = select(PlanWaypoint).where(
        PlanWaypoint.plan_id == plan_id, PlanWaypoint.id == waypoint_id
    )
    return session.scalar(query)


def waypoint_rows(session: Session, plan_id: int) -> list[WaypointRow]:
    """The waypoints of a plan, by category and name."""
    query = select(
        PlanWaypoint.id,
        PlanWaypoint.category,
        PlanWaypoint.name,
        PlanWaypoint.note,
        func.ST_Y(PlanWaypoint.position),
        func.ST_X(PlanWaypoint.position),
        PlanWaypoint.created_by,
    ).where(PlanWaypoint.plan_id == plan_id)
    ordered = query.order_by(PlanWaypoint.category, PlanWaypoint.name, PlanWaypoint.id)
    return [WaypointRow(*row) for row in session.execute(ordered)]


def has_waypoint_near(session: Session, plan_id: int, name: str, lat: float, lon: float) -> bool:
    """True when the plan has a waypoint with this name within 25 m (measured by PostGIS)."""
    near = func.ST_DWithin(
        cast(PlanWaypoint.position, Geography),
        cast(point_element(lat, lon), Geography),
        SAME_PLACE_M,
    )
    query = select(PlanWaypoint.id).where(
        PlanWaypoint.plan_id == plan_id, PlanWaypoint.name == name, near
    )
    return session.scalar(query.limit(1)) is not None


def delete_waypoints(session: Session, plan_id: int, waypoint_ids: set[int]) -> int:
    """Delete these waypoints of the plan (ids of other plans are ignored); return how many."""
    statement = delete(PlanWaypoint).where(
        PlanWaypoint.plan_id == plan_id, PlanWaypoint.id.in_(sorted(waypoint_ids))
    )
    return session.execute(statement).rowcount
