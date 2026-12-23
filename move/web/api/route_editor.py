"""JSON for the route editor of a plan day or an alternative: the route being edited (the
concept's newest step, else the route as saved) on the map, in the elevation profile and with
its surface, in the same shapes as for the page of a day. The saved route shows grey while a
concept is open. editor_router is mounted twice (app.py), as the editor's pages are.
"""

from fastapi import APIRouter, Depends

from move.config import get_settings
from move.db.models import Plan, PlanDay
from move.db.queries.plan_days import day_rows
from move.db.queries.route_geometry import length_m
from move.db.queries.route_views import leg_lines, route_profile_points, route_stretch_rows
from move.planning.legs import is_movable
from move.planning.profile import profile_days
from move.planning.route_draft import WorkingRoute, concept_of, working_route
from move.planning.route_subject import RouteSubject
from move.planning.surfaces import SURFACE_LABELS
from move.routing.profiles import PROFILE_NAMES
from move.web.api.inspiration import plan_inspiration_features
from move.web.api.plan_surfaces import stretch_feature
from move.web.api.plans import (
    SIMPLIFY_TOLERANCE_DEG,
    lat_lon_pairs,
    other_day_features,
    profile_series,
    route_coordinates,
    waypoint_features,
)
from move.web.api.route_layers import route_layer_data
from move.web.dependencies import DatabaseSession
from move.web.formatting import km_text
from move.web.plan_access import VisiblePlan
from move.web.plan_page import DayView, day_views
from move.web.route_subjects import RouteOfDay
from move.web.viewer import current_viewer

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])
editor_router = APIRouter(tags=["plans"], dependencies=[Depends(current_viewer)])
NO_DAY = 0  # no day of the plan has this id: all of them are the backdrop


def day_view(session: DatabaseSession, plan: Plan, day: PlanDay) -> DayView:
    """The day's number and colour in the plan."""
    return next(view for view in day_views(day_rows(session, plan.id)) if view.day.id == day.id)


def working_feature(session: DatabaseSession, view: DayView, working: WorkingRoute) -> dict:
    """The route being edited, as a day on the map."""
    distance_m = length_m(session, working.route)
    return {
        "id": view.day.id, "number": view.number, "name": view.day.name, "color": view.color,
        "distance": km_text(distance_m), "distance_m": round(distance_m),
        "coordinates": route_coordinates(session, working.route),
    }  # fmt: skip


def leg_features(session: DatabaseSession, working: WorkingRoute) -> dict:
    """The legs of the route being edited as lines, and its support points."""
    lines = leg_lines(session, working.route, working.legs, SIMPLIFY_TOLERANCE_DEG)
    legs = [
        {"index": index, "kind": leg.kind, "profile": leg.profile,
         "profile_name": PROFILE_NAMES.get(leg.profile or "", leg.profile),
         "distance": km_text(line.length_m), "coordinates": lat_lon_pairs(line.geojson)}
        for index, (leg, line) in enumerate(zip(working.legs, lines, strict=True))
    ]  # fmt: skip
    places = [line.start for line in lines] + [lines[-1].end]
    anchors = [
        {"index": index, "lat": lat, "lon": lon, "movable": is_movable(working.legs, index)}
        for index, (lat, lon) in enumerate(places)
    ]
    return {"legs": legs, "anchors": anchors}


def day_route_line(session: DatabaseSession, subject: RouteSubject) -> list | None:
    """For an alternative: the route of the day itself, to compare with; else None."""
    return None if subject.alternative is None else route_coordinates(session, subject.day.route)


@editor_router.get("/editor/map")
def editor_map(session: DatabaseSession, plan: VisiblePlan, subject: RouteOfDay) -> dict:
    """The route being edited, the plan's other days and waypoints, and the saved route."""
    day, concept = subject.day, concept_of(session, subject)
    working = working_route(session, subject, concept)
    saved = route_coordinates(session, subject.route) if concept.drafts else None
    return {
        "days": [working_feature(session, day_view(session, plan, day), working)],
        "other_days": other_day_features(session, plan.id, day.id),
        "previous_route": saved,
        "day_route": day_route_line(session, subject),
        **route_layer_data(session, plan.id, day.id, subject.alternative_id),
        "waypoints": waypoint_features(session, plan.id),
        "ridden": [],
        "inspirations": plan_inspiration_features(session, plan.id),
        **leg_features(session, working),
    }


@editor_router.get("/editor/profile")
def editor_profile(session: DatabaseSession, plan: VisiblePlan, subject: RouteOfDay) -> dict:
    """The elevation profile of the route being edited (no points without real elevations)."""
    day, working = subject.day, working_route(session, subject, concept_of(session, subject))
    view, distance_m = day_view(session, plan, day), length_m(session, working.route)
    has_elevation = subject.has_elevation
    points = route_profile_points(session, day.id, working.route) if has_elevation else []
    part = profile_days([(day.id, distance_m)], {day.id: points})[0]
    return {"days": [
        {"id": day.id, "number": view.number, "name": day.name, "color": view.color,
         "start_m": 0, "end_m": round(distance_m), "points": profile_series(part.points, 0.0)}
    ]}  # fmt: skip


@editor_router.get("/editor/surfaces")
def editor_surfaces(session: DatabaseSession, plan: VisiblePlan, subject: RouteOfDay) -> dict:
    """The surface of the route being edited; 'pending' when it is looked up after saving."""
    day, working = subject.day, working_route(session, subject, concept_of(session, subject))
    stretches = working.surfaces or []
    rows = route_stretch_rows(session, day.id, working.route, stretches, SIMPLIFY_TOLERANCE_DEG)
    status = "pending" if working.surfaces is None else "done"
    number = day_view(session, plan, day).number
    days = [{"id": day.id, "number": number, "status": status,
             "stretches": [stretch_feature(row, 0.0) for row in rows]}]  # fmt: skip
    return {"labels": SURFACE_LABELS, "lookup": get_settings().surface_lookup, "days": days}


@router.get("/{plan_id}/draw/map")
def draw_map(session: DatabaseSession, plan: VisiblePlan) -> dict:
    """The plan's days (grey) and waypoints, to draw a new day among them."""
    return {
        "days": [], "other_days": other_day_features(session, plan.id, NO_DAY),
        "previous_route": None, "waypoints": waypoint_features(session, plan.id), "ridden": [],
        "inspirations": plan_inspiration_features(session, plan.id),
    }  # fmt: skip
