"""JSON for the tools of the route editor, before a change is made: the new line BRouter finds
for a stretch (Verleggen, Stuk eruit) or at an end (Verlengen), and where a route would be cut
(Inkorten). Nothing is stored: the page shows the line and the numbers to choose from.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from move.planning.day_edits import DayEditError
from move.planning.reroute import plan_reroute, summarize
from move.planning.route_draft import concept_of, working_route
from move.planning.route_extend import plan_extension, summarize_extension
from move.planning.route_trim import trim_place
from move.web.api.route_editor import EDITOR
from move.web.dependencies import DatabaseSession
from move.web.plan_access import DayOfPlan
from move.web.plan_reroute_forms import brouter_fetch, parse_extension, parse_place, parse_reroute
from move.web.viewer import current_viewer

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])
HTTP_BAD_REQUEST = 400
COORDINATE_DECIMALS = 6


def refused(message: str) -> JSONResponse:
    """Why there is no preview, in Dutch, for the page to show."""
    return JSONResponse({"error": message}, status_code=HTTP_BAD_REQUEST)


def lat_lon_line(coordinates: list[tuple[float, float, float]]) -> list[list[float]]:
    """A new line as [lat, lon] pairs, for Leaflet."""
    return [[round(lat, COORDINATE_DECIMALS), round(lon, COORDINATE_DECIMALS)]
            for lon, lat, _ in coordinates]  # fmt: skip


@router.get(f"{EDITOR}/reroute")
def reroute_preview(request: Request, session: DatabaseSession, day: DayOfPlan) -> JSONResponse:
    """The new line for the stretch (as [lat, lon]), and its length and ascent before and after."""
    wanted = parse_reroute(request.query_params)
    if wanted is None:
        return refused("Kies het begin en het eind van het stuk op de route.")
    working = working_route(session, day, concept_of(session, day))
    try:
        with brouter_fetch() as fetch:
            reroute = plan_reroute(session, working.route, wanted, fetch)
    except DayEditError as error:
        return refused(str(error))
    summary = summarize(session, working, day.has_elevation, reroute)
    return JSONResponse({"coordinates": lat_lon_line(reroute.coordinates), **vars(summary)})


@router.get(f"{EDITOR}/extend")
def extension_preview(request: Request, session: DatabaseSession, day: DayOfPlan) -> JSONResponse:
    """The new part before the start or after the end (as [lat, lon]), its length and ascent."""
    wanted = parse_extension(request.query_params)
    if wanted is None:
        return refused("Sleep het begin of het eind van de route naar een nieuwe plek.")
    working = working_route(session, day, concept_of(session, day))
    try:
        with brouter_fetch() as fetch:
            extension = plan_extension(session, working.route, wanted, fetch)
    except DayEditError as error:
        return refused(str(error))
    summary = summarize_extension(session, extension, day.has_elevation)
    coordinates = lat_lon_line(extension.piece.route.coordinates)
    return JSONResponse({"coordinates": coordinates, **vars(summary)})


@router.get(f"{EDITOR}/trim")
def trim_preview(request: Request, session: DatabaseSession, day: DayOfPlan) -> JSONResponse:
    """How much of the route lies before and after the place, to cut off either."""
    place = parse_place(request.query_params.get("place", ""))
    if place is None:
        return refused("Kies een plek op de route.")
    working = working_route(session, day, concept_of(session, day))
    try:
        cut = trim_place(session, working.route, place)
    except DayEditError as error:
        return refused(str(error))
    return JSONResponse({"before_m": cut.before_m, "after_m": cut.after_m})
