"""JSON for changing a stretch of a plan day: the new route BRouter finds, to show before saving.

Nothing is stored: the page draws the line and compares the stretch as it is and would become.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from move.planning.day_edits import DayEditError
from move.planning.reroute import plan_reroute, summarize
from move.web.dependencies import DatabaseSession
from move.web.plan_access import DayOfPlan
from move.web.plan_reroute_forms import brouter_fetch, parse_reroute
from move.web.viewer import current_viewer

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])
HTTP_BAD_REQUEST = 400
COORDINATE_DECIMALS = 6


def refused(message: str) -> JSONResponse:
    """Why there is no preview, in Dutch, for the page to show."""
    return JSONResponse({"error": message}, status_code=HTTP_BAD_REQUEST)


@router.get("/{plan_id}/days/{day_id}/reroute")
def reroute_preview(request: Request, session: DatabaseSession, day: DayOfPlan) -> JSONResponse:
    """The new line for the stretch (as [lat, lon]), and its length and ascent before and after."""
    wanted = parse_reroute(request.query_params)
    if wanted is None:
        return refused("Kies het begin en het eind van het stuk op de route.")
    try:
        with brouter_fetch() as fetch:
            reroute = plan_reroute(session, day, wanted, fetch)
    except DayEditError as error:
        return refused(str(error))
    summary = summarize(session, day, reroute)
    line = [[round(lat, COORDINATE_DECIMALS), round(lon, COORDINATE_DECIMALS)]
            for lon, lat, _ in reroute.route.coordinates]  # fmt: skip
    return JSONResponse({"coordinates": line, **vars(summary)})
