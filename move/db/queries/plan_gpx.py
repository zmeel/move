"""The points of a plan's days and its waypoints, to write as a GPX file (gpx_export.py)."""

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanWaypoint
from move.planning.gpx import GpxPoint, GpxTrack
from move.planning.gpx_export import ExportWaypoint

WAYPOINT_NEAR_DAY_M = 1000.0  # the waypoints a day's file takes along
ROUTE_POINTS = text("""
SELECT ST_Y(dump.geom), ST_X(dump.geom), ST_Z(dump.geom)
FROM plan_days, ST_DumpPoints(plan_days.route) AS dump
WHERE plan_days.id = :day_id
ORDER BY dump.path
""")


def day_tracks(session: Session, plan_id: int, day_id: int | None = None) -> list[GpxTrack]:
    """Every day of the plan (or the one day) as a track "number. name", in order; elevations
    only where the day has real ones."""
    days = select(PlanDay.id, PlanDay.name, PlanDay.has_elevation).where(PlanDay.plan_id == plan_id)
    numbered = enumerate(session.execute(days.order_by(PlanDay.position)), start=1)
    return [
        GpxTrack(f"{number}. {name}", route_points(session, own_id, has_elevation))
        for number, (own_id, name, has_elevation) in numbered
        if day_id is None or own_id == day_id
    ]


def route_points(session: Session, day_id: int, has_elevation: bool) -> list[GpxPoint]:
    """The points of the day's route in order."""
    return [
        GpxPoint(lat, lon, elevation if has_elevation else None)
        for lat, lon, elevation in session.execute(ROUTE_POINTS, {"day_id": day_id})
    ]


def export_waypoints(session: Session, plan_id: int, near_day: int | None = None) -> list:
    """The plan's waypoints by name; with near_day only those within 1 km of that day's route."""
    waypoint = PlanWaypoint
    query = select(waypoint.name, func.ST_Y(waypoint.position), func.ST_X(waypoint.position),
                   waypoint.note, waypoint.category).where(waypoint.plan_id == plan_id)  # fmt: skip
    if near_day is not None:
        route = select(func.geography(func.ST_Force2D(PlanDay.route))).where(PlanDay.id == near_day)
        near = func.ST_DWithin(func.geography(waypoint.position), route.scalar_subquery(),
                               WAYPOINT_NEAR_DAY_M)  # fmt: skip
        query = query.where(near)
    rows = session.execute(query.order_by(waypoint.name, waypoint.id))
    return [ExportWaypoint(name, GpxPoint(lat, lon), note, category)
            for name, lat, lon, note, category in rows]  # fmt: skip
