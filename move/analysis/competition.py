"""The yearly competition: who does the most hours of sport in a calendar year.

All sports count. For every day of the year the running total of hours so far is shown, per
competitor in total and per sport, so the line on 31 December is the final score.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

S_PER_HOUR = 3600.0


@dataclass(frozen=True)
class SportDay:
    """Time a competitor spent on one sport on one local day."""

    competitor: str
    sport: str
    day: date
    duration_s: float


@dataclass
class CompetitorLines:
    """Running hours per day of one competitor: in total and per sport."""

    total_hours: list[float]
    hours_by_sport: dict[str, list[float]] = field(default_factory=dict)

    @property
    def final_hours(self) -> float:
        """The total at the last day shown (0 without days)."""
        return self.total_hours[-1] if self.total_hours else 0.0


def days_shown(year: int, today: date) -> list[date]:
    """1 January up to 31 December, or up to today in the current year (none in the future)."""
    last_day = min(date(year, 12, 31), today)
    first_day = date(year, 1, 1)
    return [first_day + timedelta(days=offset) for offset in range((last_day - first_day).days + 1)]


def running_hours(duration_s_by_day: Mapping[date, float], days: list[date]) -> list[float]:
    """Hours up to and including each day: H(d) = Σ duration_s of days ≤ d / 3600."""
    total_s = 0.0
    hours = []
    for day in days:
        total_s += duration_s_by_day.get(day, 0.0)
        hours.append(total_s / S_PER_HOUR)
    return hours


def durations_by_day(sport_days: Iterable[SportDay]) -> dict[str, dict[str, dict[date, float]]]:
    """Seconds per competitor, per sport, per day."""
    totals: dict[str, dict[str, dict[date, float]]] = defaultdict(lambda: defaultdict(dict))
    for item in sport_days:
        by_day = totals[item.competitor][item.sport]
        by_day[item.day] = by_day.get(item.day, 0.0) + item.duration_s
    return totals


def competitor_lines(
    by_sport: Mapping[str, Mapping[date, float]], days: list[date]
) -> CompetitorLines:
    """The total line and one line per sport of one competitor."""
    all_sports: dict[date, float] = defaultdict(float)
    for by_day in by_sport.values():
        for day, duration_s in by_day.items():
            all_sports[day] += duration_s
    lines = CompetitorLines(running_hours(all_sports, days))
    lines.hours_by_sport = {
        sport: running_hours(by_day, days) for sport, by_day in by_sport.items()
    }
    return lines


def competition_lines(
    competitors: Iterable[str], sport_days: Iterable[SportDay], days: list[date]
) -> dict[str, CompetitorLines]:
    """Lines of every competitor, also one without any sport (a flat line at 0)."""
    totals = durations_by_day(sport_days)
    names = sorted(set(competitors) | set(totals))
    return {name: competitor_lines(totals.get(name, {}), days) for name in names}


def standings(lines: Mapping[str, CompetitorLines]) -> list[tuple[str, float]]:
    """Competitors with their hours so far, the most hours first."""
    scores = [(name, competitor.final_hours) for name, competitor in lines.items()]
    return sorted(scores, key=lambda score: (-score[1], score[0]))
