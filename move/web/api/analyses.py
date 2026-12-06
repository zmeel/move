"""JSON endpoints for the analyses: the same data as the tabs of the analyses screen."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder

from move.web.analyses.request import parse_analysis_request
from move.web.analyses.tabs import build_tab
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.viewer import VisibleAccounts, current_viewer

router = APIRouter(
    prefix="/api/analyses", tags=["analyses"], dependencies=[Depends(current_viewer)]
)
TabName = Literal["volume", "intensity", "load", "guideline", "condition", "records"]


@router.get("/{tab}")
def analysis_tab(
    tab: TabName, request: Request, session: DatabaseSession, visible: VisibleAccounts
) -> dict:
    """One analysis (filters: account, sport, from, to; period=week|month|year).

    Without dates the last 12 months. Charts hold values in the units of the UI.
    """
    zone = display_zone()
    parameters = {**request.query_params, "tab": tab}
    analysis = parse_analysis_request(parameters, zone, datetime.now(zone).date(), visible)
    return jsonable_encoder(build_tab(session, analysis, zone))
