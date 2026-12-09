"""The choices of the two charts of the Verkennen tab, read from the URL.

Chart 1 ('time_...'): a variable against time, per workout or per week, month or year.
Chart 2 ('scatter_...'): one variable against another, a point per workout. Both choose
whether people are shown together (one series) or apart, and all sports or one sport.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from move.analysis.volume import PERIODS, WEEK
from move.web.analyses.explore_variables import Variable, variable_or_default

PER_WORKOUT = "workout"
GROUPINGS = (PER_WORKOUT, *PERIODS)
TOGETHER = "together"
APART = "apart"
DEFAULT_TIME_Y = "duration_s"
DEFAULT_SCATTER_X = "duration_s"
DEFAULT_SCATTER_Y = "trimp"


@dataclass(frozen=True)
class ChartChoice:
    """What one chart shows; `x` is None for the time chart, `sport` None for all sports."""

    x: Variable | None
    y: Variable
    together: bool
    sport: str | None
    grouping: str


def sport_or_none(code: str | None, sport_codes: set[str]) -> str | None:
    """A known sport code, or None for all sports."""
    return code if code in sport_codes else None


def time_choice(parameters: Mapping[str, str], sport_codes: set[str]) -> ChartChoice:
    """Chart 1; by default the hours per week of everyone together and all sports."""
    grouping = parameters.get("time_per")
    return ChartChoice(
        x=None,
        y=variable_or_default(parameters.get("time_y"), DEFAULT_TIME_Y),
        together=parameters.get("time_people") != APART,
        sport=sport_or_none(parameters.get("time_sport"), sport_codes),
        grouping=grouping if grouping in GROUPINGS else WEEK,
    )


def scatter_choice(parameters: Mapping[str, str], sport_codes: set[str]) -> ChartChoice:
    """Chart 2; by default TRIMP against duration of everyone together and all sports."""
    return ChartChoice(
        x=variable_or_default(parameters.get("scatter_x"), DEFAULT_SCATTER_X),
        y=variable_or_default(parameters.get("scatter_y"), DEFAULT_SCATTER_Y),
        together=parameters.get("scatter_people") != APART,
        sport=sport_or_none(parameters.get("scatter_sport"), sport_codes),
        grouping=PER_WORKOUT,
    )
