"""Everything a tab needs, loaded once per request, so the tab modules do no database work."""

from dataclasses import dataclass, field
from datetime import date

from move.analysis.workout_intensity import AnalysisSettings, ZoneModel
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.request import AnalysisRequest


@dataclass(frozen=True)
class TabInputs:
    """Workouts up to the end of the period (oldest first), the request and the settings.

    `zone_models` are the zone models of the accounts analysed (one per distinct model).
    """

    workouts: list[AnalysisWorkout]
    request: AnalysisRequest
    settings: AnalysisSettings
    resting_heart_rates: list[tuple[date, int]]
    zone_models: list[ZoneModel] = field(default_factory=list)

    @property
    def in_period(self) -> list[AnalysisWorkout]:
        """The workouts from the first day of the period."""
        return [workout for workout in self.workouts if workout.day >= self.request.first_day]
