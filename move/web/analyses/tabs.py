"""Build one tab of the analyses screen: load the inputs once, then call the tab's module."""

from collections.abc import Callable
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.db.queries.analysis_data import analysis_workouts, resting_heart_rates
from move.db.queries.people import Person
from move.metrics.settings import load_analysis_settings, zone_models_of_accounts
from move.web.analyses import (
    condition_tab,
    guideline_tab,
    intensity_tab,
    load_tab,
    records_tab,
    volume_tab,
)
from move.web.analyses.counts import source_counts
from move.web.analyses.explore_page import explore_data
from move.web.analyses.inputs import TabInputs
from move.web.analyses.request import EXPLORE_TAB, AnalysisRequest

BUILDERS: dict[str, Callable[[TabInputs], dict]] = {
    "volume": volume_tab.build,
    "intensity": intensity_tab.build,
    "load": load_tab.build,
    "guideline": guideline_tab.build,
    "condition": condition_tab.build,
    "records": records_tab.build,
}


def load_inputs(session: Session, request: AnalysisRequest, zone: ZoneInfo) -> TabInputs:
    """Workouts up to the end of the period, the settings and the resting heart rates."""
    workouts = analysis_workouts(session, request.until_filter, zone)
    resting = resting_heart_rates(session, request.until_filter)
    zone_models = zone_models_of_accounts(session, request.until_filter.visible_account_ids)
    settings = load_analysis_settings(session)
    return TabInputs(workouts, request, settings, resting, zone_models)


def build_tab(session: Session, request: AnalysisRequest, zone: ZoneInfo) -> dict:
    """The data of the requested tab, plus how many workouts are measured or estimated."""
    inputs = load_inputs(session, request, zone)
    data = BUILDERS[request.tab](inputs)
    return {**data, "source_counts": source_counts(inputs.in_period)}


def page_data(
    session: Session, request: AnalysisRequest, people: list[Person], zone: ZoneInfo
) -> dict:
    """The data of the requested tab: Verkennen covers everyone the viewer may see."""
    if request.tab == EXPLORE_TAB:
        return explore_data(session, request, people, zone)
    return build_tab(session, request, zone)
