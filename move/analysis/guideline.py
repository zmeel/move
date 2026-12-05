"""The Dutch physical activity guideline and WHO 2020 recommendation, per week (SPEC section 8.4).

Per week: at least 150 minutes of moderate activity, where a vigorous minute counts double
(so 75 vigorous minutes also suffice), and muscle-strengthening activity on at least 2 days.
Sources: Gezondheidsraad, Beweegrichtlijnen 2017; Bull et al. (2020), WHO guidelines on
physical activity and sedentary behaviour, Br J Sports Med 54:1451-1462.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from move.analysis.volume import week_start

SECONDS_PER_MINUTE = 60.0
MODERATE_MIN_PCT_HR_MAX = 64.0  # ACSM: moderate 64-76 % HRmax, vigorous 77-95 %
VIGOROUS_MIN_PCT_HR_MAX = 77.0
MODERATE_MIN_MET = 3.0  # WHO absolute intensity: moderate 3.0-5.9 MET, vigorous >= 6.0
VIGOROUS_MIN_MET = 6.0
WEEKLY_MODERATE_TARGET_MIN = 150.0
VIGOROUS_WEIGHT = 2.0
WEEKLY_STRENGTH_DAYS_TARGET = 2
PERCENT = 100.0


@dataclass(frozen=True)
class IntensityMinutes:
    """Minutes of moderate and of vigorous activity."""

    moderate_min: float
    vigorous_min: float


def minutes_by_level(
    levels: Sequence[float | None],
    durations_s: Sequence[float],
    moderate_from: float,
    vigorous_from: float,
) -> IntensityMinutes:
    """Add each sample's duration to moderate or vigorous, by its level (MET or % HRmax)."""
    moderate_s = vigorous_s = 0.0
    for level, duration_s in zip(levels, durations_s, strict=True):
        if level is not None and level >= vigorous_from:
            vigorous_s += duration_s
        elif level is not None and level >= moderate_from:
            moderate_s += duration_s
    return IntensityMinutes(moderate_s / SECONDS_PER_MINUTE, vigorous_s / SECONDS_PER_MINUTE)


def minutes_by_heart_rate(
    heart_rates_bpm: Sequence[float | None], durations_s: Sequence[float], hr_max_bpm: float
) -> IntensityMinutes:
    """Moderate = 64-76 % HRmax, vigorous >= 77 % HRmax (ACSM's Guidelines, 11th ed.)."""
    percentages = [None if hr is None else hr / hr_max_bpm * PERCENT for hr in heart_rates_bpm]
    return minutes_by_level(
        percentages, durations_s, MODERATE_MIN_PCT_HR_MAX, VIGOROUS_MIN_PCT_HR_MAX
    )


def minutes_by_met(mets: Sequence[float | None], durations_s: Sequence[float]) -> IntensityMinutes:
    """Moderate = 3.0-5.9 MET, vigorous = >= 6.0 MET (WHO 2020, absolute intensity)."""
    return minutes_by_level(mets, durations_s, MODERATE_MIN_MET, VIGOROUS_MIN_MET)


@dataclass(frozen=True)
class GuidelineDay:
    """What one workout contributes to the guideline."""

    day: date
    moderate_min: float
    vigorous_min: float
    is_strength: bool


@dataclass(frozen=True)
class GuidelineWeek:
    """One week (Monday to Sunday) tested against the guideline."""

    week_start: date
    moderate_min: float
    vigorous_min: float
    strength_days: int

    @property
    def moderate_equivalent_min(self) -> float:
        """Moderate minutes plus vigorous minutes counted double."""
        return self.moderate_min + VIGOROUS_WEIGHT * self.vigorous_min

    @property
    def aerobic_met(self) -> bool:
        """At least 150 moderate-equivalent minutes."""
        return self.moderate_equivalent_min >= WEEKLY_MODERATE_TARGET_MIN

    @property
    def strength_met(self) -> bool:
        """Muscle-strengthening activity on at least 2 days."""
        return self.strength_days >= WEEKLY_STRENGTH_DAYS_TARGET


def weeks_between(first: date, last: date) -> list[date]:
    """Every Monday from the week of `first` up to and including the week of `last`."""
    mondays, monday = [], week_start(first)
    while monday <= last:
        mondays.append(monday)
        monday += timedelta(days=7)
    return mondays


def guideline_weeks(days: Iterable[GuidelineDay], first: date, last: date) -> list[GuidelineWeek]:
    """Every week from `first` to `last`, also weeks without workouts."""
    moderate, vigorous = defaultdict(float), defaultdict(float)
    strength_days: dict[date, set[date]] = defaultdict(set)
    for item in days:
        monday = week_start(item.day)
        moderate[monday] += item.moderate_min
        vigorous[monday] += item.vigorous_min
        if item.is_strength:
            strength_days[monday].add(item.day)
    return [
        GuidelineWeek(monday, moderate[monday], vigorous[monday], len(strength_days[monday]))
        for monday in weeks_between(first, last)
    ]
