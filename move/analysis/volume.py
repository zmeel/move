"""Volume and consistency: totals per week, month and year, active days and streaks (SPEC 8.1)."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

WEEK = "week"
MONTH = "month"
YEAR = "year"
PERIODS = (WEEK, MONTH, YEAR)


def week_start(day: date) -> date:
    """The Monday of the ISO week that contains the day."""
    return day - timedelta(days=day.weekday())


def period_start(day: date, period: str) -> date:
    """First day of the week (Monday), month or year that contains the day."""
    if period == WEEK:
        return week_start(day)
    if period == MONTH:
        return day.replace(day=1)
    return day.replace(month=1, day=1)


@dataclass(frozen=True)
class WorkoutVolume:
    """The volume of one workout, on its local date."""

    day: date
    sport_code: str
    duration_s: float
    distance_m: float | None
    ascent_m: float | None


@dataclass
class VolumeTotal:
    """Totals of one sport in one period."""

    period_start: date
    sport_code: str
    sessions: int = 0
    duration_s: float = 0.0
    distance_m: float = 0.0
    ascent_m: float = 0.0


def volume_per_period(workouts: Iterable[WorkoutVolume], period: str) -> list[VolumeTotal]:
    """Sessions, duration, distance and ascent per period and sport, oldest period first."""
    totals: dict[tuple[date, str], VolumeTotal] = {}
    for workout in workouts:
        key = (period_start(workout.day, period), workout.sport_code)
        total = totals.setdefault(key, VolumeTotal(*key))
        total.sessions += 1
        total.duration_s += workout.duration_s
        total.distance_m += workout.distance_m or 0.0
        total.ascent_m += workout.ascent_m or 0.0
    return [totals[key] for key in sorted(totals)]


def active_days_per_week(days: Iterable[date]) -> dict[date, int]:
    """Number of different days with a workout, per week (key: the Monday)."""
    per_week: dict[date, set[date]] = defaultdict(set)
    for day in days:
        per_week[week_start(day)].add(day)
    return {monday: len(active) for monday, active in sorted(per_week.items())}


@dataclass(frozen=True)
class Streak:
    """A run of consecutive days with at least one workout."""

    first_day: date
    last_day: date

    @property
    def length_days(self) -> int:
        """Number of days in the streak."""
        return (self.last_day - self.first_day).days + 1


def longest_streak(days: Iterable[date]) -> Streak | None:
    """The longest run of consecutive active days (the earliest when two are equally long)."""
    best: Streak | None = None
    current: Streak | None = None
    for day in sorted(set(days)):
        if current is not None and day == current.last_day + timedelta(days=1):
            current = Streak(current.first_day, day)
        else:
            current = Streak(day, day)
        if best is None or current.length_days > best.length_days:
            best = current
    return best


def minutes_per_day(workouts: Iterable[WorkoutVolume]) -> dict[date, float]:
    """Minutes of activity per day, for the calendar heatmap."""
    minutes: dict[date, float] = defaultdict(float)
    for workout in workouts:
        minutes[workout.day] += workout.duration_s / 60
    return dict(sorted(minutes.items()))
