"""Training load over time: fitness (CTL), fatigue (ATL), form (TSB) and ACWR (SPEC section 8.3).

CTL and ATL are exponentially weighted averages of the daily load, with time constants of
42 and 7 days: x_today = x_yesterday + (load_today - x_yesterday) / tau. TSB = CTL - ATL of
the day before. Source: Banister et al. (1975), A systems model of training for athletic
performance, Aust J Sports Med 7:57-61; formulation of Coggan, as used in TrainingPeaks.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

FITNESS_DAYS = 42  # CTL, chronic training load
FATIGUE_DAYS = 7  # ATL, acute training load
ACUTE_WINDOW_DAYS = 7
CHRONIC_WINDOW_DAYS = 28
ACWR_HIGH = 1.5  # above: injury risk rises (Gabbett, 2016)
ACWR_LOW = 0.8  # below: undertraining (Gabbett, 2016)


def daily_loads(loads: Iterable[tuple[date, float]], first: date, last: date) -> list[float]:
    """Total load per day from `first` to `last`, with 0 on days without training."""
    per_day: dict[date, float] = defaultdict(float)
    for day, load in loads:
        per_day[day] += load
    return [per_day[first + timedelta(days=offset)] for offset in range((last - first).days + 1)]


def exponential_average(loads: Sequence[float], time_constant_days: float) -> list[float]:
    """x_t = x_(t-1) + (load_t - x_(t-1)) / tau, starting from 0."""
    averages, current = [], 0.0
    for load in loads:
        current += (load - current) / time_constant_days
        averages.append(current)
    return averages


@dataclass(frozen=True)
class LoadDay:
    """Fitness, fatigue and form on one day."""

    day: date
    load: float
    fitness: float
    fatigue: float
    form: float


def fitness_fatigue_form(loads: Sequence[float], first: date) -> list[LoadDay]:
    """CTL (42 days), ATL (7 days) and TSB = CTL - ATL of the previous day, per day."""
    fitness = exponential_average(loads, FITNESS_DAYS)
    fatigue = exponential_average(loads, FATIGUE_DAYS)
    days = []
    for index, load in enumerate(loads):
        form = fitness[index - 1] - fatigue[index - 1] if index else 0.0
        days.append(
            LoadDay(first + timedelta(days=index), load, fitness[index], fatigue[index], form)
        )
    return days


def acute_chronic_ratio(loads: Sequence[float]) -> list[float | None]:
    """ACWR per day: mean load of the last 7 days / mean load of the last 28 days.

    None until 28 days of data exist or when the chronic load is 0. Rolling-average method of
    Hulin et al. (2014), Br J Sports Med 48:708-712; thresholds from Gabbett (2016), Br J Sports
    Med 50:273-280.
    """
    ratios: list[float | None] = []
    for index in range(len(loads)):
        if index + 1 < CHRONIC_WINDOW_DAYS:
            ratios.append(None)
            continue
        acute = sum(loads[index + 1 - ACUTE_WINDOW_DAYS : index + 1]) / ACUTE_WINDOW_DAYS
        chronic = sum(loads[index + 1 - CHRONIC_WINDOW_DAYS : index + 1]) / CHRONIC_WINDOW_DAYS
        ratios.append(acute / chronic if chronic > 0 else None)
    return ratios
