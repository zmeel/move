"""JSON for one plan: the route of every day and the waypoints, and the elevation profile."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from move.db.queries.plan_days import day_lines, day_rows, plan_day
from move.db.queries.plan_profile import profile_points
from move.db.queries.plan_ridden import workout_lines
from move.db.queries.plan_waypoints import waypoint_rows
from move.db.queries.route_geometry import route_geojson
from move.planning.categories import CATEGORY_LABELS, CATEGORY_SYMBOLS
from move.planning.profile import profile_days
from move.planning.route_saving import previous_route
from move.web.api.geojson_lines import lat_lon_pairs
from move.web.api.inspiration import plan_inspiration_features
from move.web.api.route_layers import route_layer_data
from move.web.dependencies import DatabaseSession
from move.web.plan_access import VisiblePlan
from move.web.plan_page import DayView, day_views
from move.web.viewer import CurrentViewer, Viewer, current_viewer, visible_account_ids

# About 1 m: removes points on straight stretches without changing how the route looks.
SIMPLIFY_TOLERANCE_DEG = 0.00001
# About 10 m: enough for the other days, drawn small and grey behind the day being edited.
BACKDROP_TOLERANCE_DEG = 0.0001
COORDINATE_DECIMALS = 5  # about 1 m
MAX_RIDDEN_IDS = 200
ELEVATION_DECIMALS = 1

RiddenIds = Annotated[str, Query(max_length=4000)]
OneDay = Annotated[int | None, Query(alias="day")]  # only this day of the plan

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])


def day_feature(view: DayView, line: str) -> dict:
    """One day for the map: id, number, name, colour, distance and its line as [lat, lon]."""
    return {
        "id": view.day.id,
        "number": view.number,
        "name": view.day.name,
        "color": view.color,
        "distance": view.distance_text,
        "distance_m": round(view.day.distance_m),
        "coordinates": lat_lon_pairs(line),
    }


def day_features(session: DatabaseSession, plan_id: int, day_id: int | None) -> list[dict]:
    """Every day (or only day_id) with its number, name, colour and simplified line."""
    lines = dict(day_lines(session, plan_id, SIMPLIFY_TOLERANCE_DEG, day_id))
    views = day_views(day_rows(session, plan_id))
    return [day_feature(view, lines[view.day.id]) for view in views if view.day.id in lines]


def other_day_features(session: DatabaseSession, plan_id: int, day_id: int | None) -> list[dict]:
    """With day_id: the plan's other days, simplified more, as a grey backdrop for that day."""
    if day_id is None:
        return []
    lines = dict(day_lines(session, plan_id, BACKDROP_TOLERANCE_DEG))
    views = day_views(day_rows(session, plan_id))
    return [
        day_feature(view, lines[view.day.id])
        for view in views
        if view.day.id != day_id and view.day.id in lines
    ]


def previous_coordinates(session: DatabaseSession, plan_id: int, day_id: int | None) -> list | None:
    """With day_id: that day's route before its last save, to show it apart; else None."""
    day = None if day_id is None else plan_day(session, plan_id, day_id)
    route = None if day is None else previous_route(session, day)
    return None if route is None else route_coordinates(session, route)


def route_coordinates(session: DatabaseSession, route: object) -> list[list[float]]:
    """A route as simplified [lat, lon] pairs."""
    return lat_lon_pairs(route_geojson(session, route, SIMPLIFY_TOLERANCE_DEG))


def workout_ids_from(text: str) -> set[int]:
    """'12,15' as {12, 15}; anything that is not a number is left out."""
    parts = [part.strip() for part in text.split(",")[:MAX_RIDDEN_IDS]]
    return {int(part) for part in parts if part.isdecimal()}


def ridden_features(session: DatabaseSession, ridden: str, viewer: Viewer) -> list[dict]:
    """The workouts the plan page found as ridden, as lines; only those the viewer may see.

    The page passes their ids, so the detection (a heavy query) runs once per visit.
    """
    account_ids = visible_account_ids(viewer, session)
    lines = workout_lines(session, workout_ids_from(ridden), account_ids, SIMPLIFY_TOLERANCE_DEG)
    return [
        {"id": workout_id, "url": f"/workouts/{workout_id}", "coordinates": lat_lon_pairs(line)}
        for workout_id, line in sorted(lines.items())
    ]


def waypoint_features(session: DatabaseSession, plan_id: int) -> list[dict]:
    """Every waypoint with its place, texts and category."""
    return [
        {
            "id": row.id,
            "lat": row.lat,
            "lon": row.lon,
            "name": row.name,
            "note": row.note,
            "label": CATEGORY_LABELS[row.category],
            "symbol": CATEGORY_SYMBOLS[row.category],
        }
        for row in waypoint_rows(session, plan_id)
    ]


@router.get("/{plan_id}/map")
def plan_map(
    session: DatabaseSession,
    plan: VisiblePlan,
    viewer: CurrentViewer,
    ridden: RiddenIds = "",
    day_id: OneDay = None,
) -> dict:
    """Days (or one day, with the others apart) and waypoints of a plan, and ridden workouts."""
    return {
        "days": day_features(session, plan.id, day_id),
        "other_days": other_day_features(session, plan.id, day_id),
        "previous_route": previous_coordinates(session, plan.id, day_id),
        **({} if day_id is None else route_layer_data(session, plan.id, day_id)),
        "waypoints": waypoint_features(session, plan.id),
        "ridden": ridden_features(session, ridden, viewer),
        "inspirations": plan_inspiration_features(session, plan.id),
    }


def profile_series(points: list, start_m: float) -> list[list[float]]:
    """[distance from the start of the plan in m, elevation in m, lat, lon] per point."""
    return [
        [round(start_m + point.distance_m), round(point.elevation_m, ELEVATION_DECIMALS),
         round(point.lat, COORDINATE_DECIMALS), round(point.lon, COORDINATE_DECIMALS)]
        for point in points
    ]  # fmt: skip


@router.get("/{plan_id}/profile")
def plan_profile(session: DatabaseSession, plan: VisiblePlan, day_id: OneDay = None) -> dict:
    """The elevation profile: the days one after the other in their colours, or one day."""
    views = day_views(day_rows(session, plan.id))
    views = [view for view in views if day_id is None or view.day.id == day_id]
    points_by_day: dict[int, list] = {}
    for point in profile_points(session, plan.id):
        points_by_day.setdefault(point.day_id, []).append(point)
    lengths = [(view.day.id, view.day.distance_m) for view in views]
    profile = profile_days(lengths, points_by_day)
    days = [
        {"id": view.day.id, "number": view.number, "name": view.day.name, "color": view.color,
         "start_m": round(part.start_m), "end_m": round(part.start_m + view.day.distance_m),
         "points": profile_series(part.points, part.start_m)}
        for view, part in zip(views, profile, strict=True)
    ]  # fmt: skip
    return {"days": days}
