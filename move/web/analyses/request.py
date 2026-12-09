"""What the analyses screen shows: tab, period and filters, read from the URL."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from move.analysis.volume import MONTH, PERIODS
from move.db.queries.workout_list import WorkoutFilter
from move.web.workout_filters import date_or_none, local_midnight_utc, parse_workout_filter

TABS = (
    ("volume", "Volume"),
    ("intensity", "Intensiteit"),
    ("load", "Belasting"),
    ("guideline", "Richtlijn"),
    ("condition", "Conditie"),
    ("records", "Records"),
    ("explore", "Verkennen"),
)
EXPLORE_TAB = "explore"  # everyone the viewer may see, not one person
TAB_CODES = tuple(code for code, _ in TABS)
DEFAULT_PERIOD_DAYS = 365


@dataclass(frozen=True)
class AnalysisRequest:
    """Chosen tab and period; `until_filter` selects all workouts up to the end of the period."""

    tab: str
    grouping: str
    first_day: date
    last_day: date
    until_filter: WorkoutFilter
    parameters: dict[str, str]


def until_end_of(workout_filter: WorkoutFilter, last_day: date, zone: ZoneInfo) -> WorkoutFilter:
    """The same filter, but for all workouts up to and including the last day of the period."""
    end = local_midnight_utc(last_day + timedelta(days=1), zone)
    return replace(workout_filter, start_from=None, start_before=end)


def parse_analysis_request(
    parameters: Mapping[str, str],
    zone: ZoneInfo,
    today: date,
    visible_account_ids: frozenset[int] | None,
) -> AnalysisRequest:
    """Read tab, grouping (week, month, year) and period; without dates, the last 12 months."""
    last_day = date_or_none(parameters.get("to")) or today
    first_day = date_or_none(parameters.get("from")) or last_day - timedelta(
        days=DEFAULT_PERIOD_DAYS - 1
    )
    tab = parameters.get("tab") if parameters.get("tab") in TAB_CODES else TAB_CODES[0]
    grouping = parameters.get("period") if parameters.get("period") in PERIODS else MONTH
    workout_filter = parse_workout_filter(parameters, zone, visible_account_ids)
    until = until_end_of(workout_filter, last_day, zone)
    return AnalysisRequest(
        tab, grouping, min(first_day, last_day), last_day, until, dict(parameters)
    )
