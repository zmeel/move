"""Figures for the competition scoreboard, from the running hours per day of each competitor.

`total_hours[i]` is the running total on `days[i]`; the days are consecutive from 1 January.
"""

from datetime import date

DAYS_PER_WEEK = 7


def hours_before(total_hours: list[float], days: list[date], first_day: date) -> float:
    """The running total on the day before `first_day` (0 before the first day shown)."""
    index = (first_day - days[0]).days - 1
    if index < 0 or not total_hours:
        return 0.0
    return total_hours[min(index, len(total_hours) - 1)]


def hours_since(total_hours: list[float], days: list[date], first_day: date) -> float:
    """Hours from `first_day` up to the last day shown: H(last) − H(first_day − 1)."""
    if not days:
        return 0.0
    return total_hours[-1] - hours_before(total_hours, days, first_day)


def active_days(total_hours: list[float]) -> int:
    """The number of days with sport: days on which the running total went up."""
    previous = [0.0, *total_hours[:-1]]
    return sum(1 for now, before in zip(total_hours, previous, strict=True) if now > before)


def average_hours_per_week(total_hours: float, day_count: int) -> float:
    """Hours per week so far: H / n × 7, with n the number of days shown."""
    return total_hours / day_count * DAYS_PER_WEEK if day_count else 0.0


def projected_hours(total_hours: float, day_count: int, days_in_year: int) -> float:
    """The total on 31 December at the same pace: H / n × days in the year."""
    return total_hours / day_count * days_in_year if day_count else 0.0


def catch_up_hours_per_day(gap_hours: float, remaining_days: int) -> float | None:
    """Extra hours per day needed to draw level by 31 December, or None when no days are left."""
    return gap_hours / remaining_days if remaining_days > 0 else None


def lead_hours(first: list[float], second: list[float]) -> list[float]:
    """Per day how far the first competitor is ahead of the second (negative: behind)."""
    return [mine - theirs for mine, theirs in zip(first, second, strict=True)]


def days_ahead(lead: list[float]) -> int:
    """The number of days on which the first competitor was ahead."""
    return sum(1 for hours in lead if hours > 0)
