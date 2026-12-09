"""JSON endpoints for the analyses: the same data as the tabs of the analyses screen."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder

from move.web.analysed_person import AnalysedPerson
from move.web.analyses.request import parse_analysis_request
from move.web.analyses.tabs import page_data
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.viewer import current_viewer

router = APIRouter(
    prefix="/api/analyses", tags=["analyses"], dependencies=[Depends(current_viewer)]
)
TabName = Literal["volume", "intensity", "load", "guideline", "condition", "records", "explore"]


@router.get("/{tab}")
def analysis_tab(
    tab: TabName, request: Request, session: DatabaseSession, choice: AnalysedPerson
) -> dict:
    """One analysis of one person (person, sport, from, to; period=week|month|year).

    Without person the viewer, without dates the last 12 months. Charts use the UI's units.
    """
    zone = display_zone()
    parameters = {**request.query_params, "tab": tab}
    today = datetime.now(zone).date()
    analysis = parse_analysis_request(parameters, zone, today, choice.account_ids)
    return jsonable_encoder(page_data(session, analysis, choice.people, zone))
