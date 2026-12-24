"""JSON for drawing a new day (plan_draw.js): the plan's days as a backdrop, and the stretch of
an inspiration route between two taps, which can become the day.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from move.db.queries.route_geometry import line_length_m
from move.planning.day_edits import DayEditError
from move.planning.route_heights import with_heights
from move.planning.route_stretch import stretch_between
from move.web.api.inspiration import plan_inspiration_features
from move.web.api.plans import other_day_features, waypoint_features
from move.web.api.route_editor_previews import lat_lon_line, refused
from move.web.dependencies import DatabaseSession
from move.web.plan_access import VisiblePlan
from move.web.taken_inspiration import taken_source
from move.web.viewer import current_viewer

router = APIRouter(
    prefix="/api/plans/{plan_id}/draw", tags=["plans"], dependencies=[Depends(current_viewer)]
)
NO_DAY = 0  # no day of the plan has this id: all of them are the backdrop


@router.get("/map")
def draw_map(session: DatabaseSession, plan: VisiblePlan) -> dict:
    """The plan's days (grey) and waypoints, to draw a new day among them."""
    return {
        "days": [], "other_days": other_day_features(session, plan.id, NO_DAY),
        "previous_route": None, "waypoints": waypoint_features(session, plan.id), "ridden": [],
        "inspirations": plan_inspiration_features(session, plan.id),
    }  # fmt: skip


@router.get("/stretch")
def draw_stretch(request: Request, session: DatabaseSession, plan: VisiblePlan) -> JSONResponse:
    """The stretch of an inspiration route between two taps, as [lat, lon] lines, to show it
    before it becomes a day. Asks nothing from BRouter: gaps between stages stay open."""
    try:
        source, wanted = taken_source(session, plan.id, request.query_params)
        stretch = stretch_between(source.parts, wanted.first, wanted.second)
    except DayEditError as error:
        return refused(str(error))
    lines = [lat_lon_line(line) for line in stretch.lines]
    # Measured as routes are, so the day made of it says the same.
    length_m = sum(line_length_m(session, with_heights(line)) for line in stretch.lines)
    return JSONResponse({"coordinates": lines, "length_m": length_m})
