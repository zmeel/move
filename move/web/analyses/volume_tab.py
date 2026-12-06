"""Tab Volume (SPEC 8.1): sessions, time, distance and ascent per period; active days and streak."""

from collections import defaultdict
from datetime import date, timedelta

from move.analysis import volume
from move.analysis.guideline import weeks_between
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset, day_label, period_label
from move.web.analyses.inputs import TabInputs
from move.web.sport_colors import DEFAULT_SPORT_COLOR, SPORT_COLORS

SECONDS_PER_HOUR = 3600
METRES_PER_KM = 1000
CALENDAR_WEEKS = 53
# Minutes per day from which a calendar cell gets the next shade (0 = rest day).
CALENDAR_STEPS_MIN = (1, 30, 60, 90)


def volumes(workouts: list[AnalysisWorkout]) -> list[volume.WorkoutVolume]:
    """The volume input of the analysis module."""
    return [
        volume.WorkoutVolume(w.day, w.sport_code, w.duration_s, w.distance_m, w.ascent_m)
        for w in workouts
    ]


def hours_chart(totals: list[volume.VolumeTotal], grouping: str, names: dict[str, str]) -> dict:
    """Stacked bars: hours per period, one colour per sport."""
    periods = sorted({total.period_start for total in totals})
    hours: dict[str, dict[date, float]] = defaultdict(dict)
    for total in totals:
        hours[total.sport_code][total.period_start] = total.duration_s / SECONDS_PER_HOUR
    datasets = [
        dataset(
            names[sport],
            [round(by_period.get(p, 0), 2) for p in periods],
            SPORT_COLORS.get(sport, DEFAULT_SPORT_COLOR),
        )
        for sport, by_period in hours.items()
    ]
    labels = [period_label(p, grouping) for p in periods]
    return chart("bar", "Uren per periode", labels, datasets, y_title="uur", stacked=True)


def empty_row(start: date, grouping: str) -> dict:
    """A table row for a period, before any workout is added."""
    totals = {"sessions": 0, "duration_s": 0.0, "distance_m": 0.0, "ascent_m": 0.0}
    return {"label": period_label(start, grouping), **totals}


def period_rows(totals: list[volume.VolumeTotal], grouping: str) -> list[dict]:
    """Table rows: all sports together per period, newest first."""
    rows: dict[date, dict] = {}
    for total in totals:
        row = rows.setdefault(total.period_start, empty_row(total.period_start, grouping))
        row["sessions"] += total.sessions
        row["duration_s"] += total.duration_s
        row["distance_m"] += total.distance_m
        row["ascent_m"] += total.ascent_m
    return [rows[start] for start in sorted(rows, reverse=True)]


def active_days_chart(workouts: list[AnalysisWorkout], first: date, last: date) -> dict:
    """Bars: active days per week, also weeks without workouts."""
    per_week = volume.active_days_per_week(w.day for w in workouts)
    mondays = weeks_between(first, last)
    data = [per_week.get(monday, 0) for monday in mondays]
    labels = [day_label(monday) for monday in mondays]
    days = dataset("dagen", data, "#0b6e4f")
    return chart("bar", "Actieve dagen per week", labels, [days], y_title="dagen")


def calendar_level(minutes: float) -> int:
    """Shade 0-4 of a calendar cell."""
    return sum(minutes >= step for step in CALENDAR_STEPS_MIN)


def calendar_day(day: date, minutes: float, last: date) -> dict:
    """One cell of the calendar heatmap."""
    return {
        "day": day.isoformat(),
        "minutes": round(minutes),
        "level": calendar_level(minutes),
        "future": day > last,
    }


def calendar_weeks(workouts: list[AnalysisWorkout], last: date) -> list[list[dict]]:
    """53 weeks up to `last`, Monday to Sunday, each day with its minutes and shade."""
    minutes = volume.minutes_per_day(volumes(workouts))
    first_monday = volume.week_start(last) - timedelta(weeks=CALENDAR_WEEKS - 1)
    weeks = []
    for week in range(CALENDAR_WEEKS):
        days = [first_monday + timedelta(weeks=week, days=offset) for offset in range(7)]
        weeks.append([calendar_day(day, minutes.get(day, 0.0), last) for day in days])
    return weeks


def build(inputs: TabInputs) -> dict:
    """Everything the Volume tab shows, for the workouts in the period."""
    request, in_period = inputs.request, inputs.in_period
    totals = volume.volume_per_period(volumes(in_period), request.grouping)
    names = {w.sport_code: w.sport_name for w in in_period}
    charts = [
        hours_chart(totals, request.grouping, names),
        active_days_chart(in_period, request.first_day, request.last_day),
    ]
    return {
        "charts": charts,
        "rows": period_rows(totals, request.grouping),
        "streak": volume.longest_streak(w.day for w in in_period),
        "calendar": calendar_weeks(inputs.workouts, request.last_day),
    }
