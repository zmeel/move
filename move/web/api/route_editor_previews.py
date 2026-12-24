"""JSON for the tools of the route editor (of a day or an alternative), before a change is
made: the new line BRouter finds for a stretch (Verleggen, Stuk eruit) or at an end
(Verlengen), a stretch of an inspiration route (Overnemen), and where a route would be cut
(Inkorten). Nothing is stored: the page shows the line and the numbers to choose from. Only for
who may change the route, as BRouter is asked.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from move.planning.day_edits import DayEditError
from move.planning.reroute import plan_reroute, summarize
from move.planning.route_draft import concept_of, working_route
from move.planning.route_extend import plan_extension, summarize_extension
from move.planning.route_trim import trim_place
from move.planning.take_over import plan_take_over, summarize_take_over
from move.web.dependencies import DatabaseSession
from move.web.plan_reroute_forms import brouter_fetch, parse_extension, parse_place, parse_reroute
from move.web.route_subjects import EditableRoute
from move.web.taken_inspiration import taken_source
from move.web.viewer import current_viewer

router = APIRouter(tags=["plans"], dependencies=[Depends(current_viewer)])  # mounted twice
HTTP_BAD_REQUEST = 400
COORDINATE_DECIMALS = 6


def refused(message: str) -> JSONResponse:
    """Why there is no preview, in Dutch, for the page to show."""
    return JSONResponse({"error": message}, status_code=HTTP_BAD_REQUEST)


def lat_lon_line(coordinates: list[tuple[float, float, float]]) -> list[list[float]]:
    """A new line as [lat, lon] pairs, for Leaflet."""
    return [[round(lat, COORDINATE_DECIMALS), round(lon, COORDINATE_DECIMALS)]
            for lon, lat, _ in coordinates]  # fmt: skip


@router.get("/editor/reroute")
def reroute_preview(
    request: Request, session: DatabaseSession, subject: EditableRoute
) -> JSONResponse:
    """The new line for the stretch (as [lat, lon]), and its length and ascent before and after."""
    wanted = parse_reroute(request.query_params)
    if wanted is None:
        return refused("Kies het begin en het eind van het stuk op de route.")
    working = working_route(session, subject, concept_of(session, subject))
    try:
        with brouter_fetch() as fetch:
            reroute = plan_reroute(session, working.route, wanted, fetch)
    except DayEditError as error:
        return refused(str(error))
    summary = summarize(session, working, subject.has_elevation, reroute)
    return JSONResponse({"coordinates": lat_lon_line(reroute.coordinates), **vars(summary)})


@router.get("/editor/extend")
def extension_preview(
    request: Request, session: DatabaseSession, subject: EditableRoute
) -> JSONResponse:
    """The new part before the start or after the end (as [lat, lon]), its length and ascent."""
    wanted = parse_extension(request.query_params)
    if wanted is None:
        return refused("Sleep het begin of het eind van de route naar een nieuwe plek.")
    working = working_route(session, subject, concept_of(session, subject))
    try:
        with brouter_fetch() as fetch:
            extension = plan_extension(session, working.route, wanted, fetch)
    except DayEditError as error:
        return refused(str(error))
    summary = summarize_extension(session, extension, subject.has_elevation)
    coordinates = lat_lon_line(extension.piece.route.coordinates)
    return JSONResponse({"coordinates": coordinates, **vars(summary)})


@router.get("/editor/takeover")
def take_over_preview(
    request: Request, session: DatabaseSession, subject: EditableRoute
) -> JSONResponse:
    """The stretch of the inspiration route with what connects it (as [lat, lon]), where it
    goes, and the whole route before and after."""
    working = working_route(session, subject, concept_of(session, subject))
    try:
        source, wanted = taken_source(session, subject.day.plan_id, request.query_params)
        with brouter_fetch() as fetch:
            take = plan_take_over(session, working.route, source.parts, wanted, fetch)
        summary = summarize_take_over(session, working, subject.has_elevation, take)
    except DayEditError as error:
        return refused(str(error))
    coordinates = lat_lon_line(take.reroute.coordinates)
    return JSONResponse({"name": source.name, "coordinates": coordinates, **vars(summary)})


@router.get("/editor/trim")
def trim_preview(
    request: Request, session: DatabaseSession, subject: EditableRoute
) -> JSONResponse:
    """How much of the route lies before and after the place, to cut off either."""
    place = parse_place(request.query_params.get("place", ""))
    if place is None:
        return refused("Kies een plek op de route.")
    working = working_route(session, subject, concept_of(session, subject))
    try:
        cut = trim_place(session, working.route, place)
    except DayEditError as error:
        return refused(str(error))
    return JSONResponse({"before_m": cut.before_m, "after_m": cut.after_m})
