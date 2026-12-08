"""Synthetic AnalysisWorkout objects and tab inputs for the analyses-screen tests."""

from dataclasses import replace
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from move.analysis.workout_intensity import AnalysisSettings
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.inputs import TabInputs
from move.web.analyses.request import parse_analysis_request

ZONE = ZoneInfo("Europe/Amsterdam")
BASE_WORKOUT = AnalysisWorkout(
    id=1,
    day=date(2026, 3, 2),
    start_time=datetime(2026, 3, 2, 8, tzinfo=UTC),
    account_id=1,
    sport_code="walking",
    sport_name="Wandelen",
    counts_as_strength=False,
    duration_s=3600.0,
    distance_m=5000.0,
    ascent_m=50.0,
    avg_hr=None,
    avg_speed_ms=1.4,
    suunto_tss=None,
    suunto_pte=None,
    vo2max=None,
    intensity_source=None,
    trimp=None,
    met_minutes=None,
    moderate_min=None,
    vigorous_min=None,
    time_in_zones_s=None,
    flat_speed_ms=None,
    estimated_power_w=None,
    best_power_w={},
)


def workout(day: date, **changes) -> AnalysisWorkout:
    """A one-hour walk on `day`, with the given fields changed."""
    start = datetime.combine(day, time(8), tzinfo=UTC)
    return replace(BASE_WORKOUT, day=day, start_time=start, **changes)


def tab_inputs(
    workouts: list[AnalysisWorkout], parameters: dict[str, str], resting=()
) -> TabInputs:
    """Inputs for a tab builder; `parameters` as in the URL (from, to, period, tab)."""
    request = parse_analysis_request(parameters, ZONE, date(2026, 12, 5), None)
    return TabInputs(workouts, request, AnalysisSettings(), list(resting))
