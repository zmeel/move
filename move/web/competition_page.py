"""The competition screen: running hours per person in a calendar year, in total and per sport.

Builds chart specs for static/js/charts.js: one line per person, a point on each day the
person did sport, so the line rises at a point and stays flat in between.
"""

from dataclasses import dataclass
from datetime import date

from move.analysis.competition import CompetitorLines, days_shown, standings
from move.web.analyses.charts import MONTH_NAMES, chart, dataset
from move.web.formatting import dutch_decimal

PERSON_COLORS = ("#2563eb", "#ea580c", "#16a34a", "#9333ea", "#db2777", "#0891b2")
POINT_RADIUS_PX = 2
HOURS_DECIMALS = 2  # in the chart data: enough for a tooltip, small to send
HOURS_TEXT_DECIMALS = 1


@dataclass(frozen=True)
class StandingRow:
    """One line of the standings: place, person, total and hours per sport (texts)."""

    place: int
    name: str
    total_text: str
    behind_text: str
    sport_texts: list[str]


def short_day_label(day: date) -> str:
    """'3 jun': the year is the one chosen above the chart."""
    return f"{day.day} {MONTH_NAMES[day.month - 1]}"


def rising_points(hours: list[float]) -> list[int]:
    """A point where the running total went up, i.e. on days with sport."""
    previous = [0.0, *hours][:-1]
    rising = zip(hours, previous, strict=True)
    return [POINT_RADIUS_PX if now > before else 0 for now, before in rising]


def person_dataset(name: str, hours: list[float], color: str) -> dict:
    """The line of one person in one chart."""
    data = [round(value, HOURS_DECIMALS) for value in hours]
    return dataset(name, data, color, point_radii=rising_points(hours))


def colors_by_person(names: list[str]) -> dict[str, str]:
    """A fixed colour per person (alphabetical), the same in every chart."""
    return {name: PERSON_COLORS[index % len(PERSON_COLORS)] for index, name in enumerate(names)}


def year_chart(title: str, labels: list[str], lines: dict[str, list[float]], colors: dict) -> dict:
    """A line chart over the whole year with one line per person."""
    datasets = [person_dataset(name, hours, colors[name]) for name, hours in lines.items()]
    return chart("line", title, labels, datasets, y_title="uren", y_min=0, legend=True)


def full_year_labels(year: int) -> list[str]:
    """A label for every day of the year, so the axis always runs to 31 December."""
    return [short_day_label(day) for day in days_shown(year, date(year, 12, 31))]


def sports_done(lines: dict[str, CompetitorLines], sports: list[tuple[str, str]]) -> list:
    """(code, name) of the sports anyone did this year, in the usual sport order."""
    done = {code for competitor in lines.values() for code in competitor.hours_by_sport}
    return [(code, name) for code, name in sports if code in done]


def sport_chart(code: str, name: str, lines: dict, labels: list[str], colors: dict) -> dict:
    """The running hours of one sport, for everyone who did it."""
    per_person = {
        person: competitor.hours_by_sport[code]
        for person, competitor in lines.items()
        if code in competitor.hours_by_sport
    }
    return year_chart(name, labels, per_person, colors)


def hours_text(hours: float) -> str:
    """'123,4 u'."""
    return f"{dutch_decimal(hours, HOURS_TEXT_DECIMALS)} u"


def standing_rows(lines: dict[str, CompetitorLines], sports: list) -> list[StandingRow]:
    """The standings: total hours, how far behind the leader, and hours per sport."""
    scores = standings(lines)
    leader_hours = scores[0][1] if scores else 0.0
    rows = []
    for place, (name, hours) in enumerate(scores, start=1):
        by_sport = lines[name].hours_by_sport
        sport_texts = [
            hours_text(by_sport[code][-1] if code in by_sport else 0.0) for code, _ in sports
        ]
        behind = "–" if place == 1 else hours_text(leader_hours - hours)
        rows.append(StandingRow(place, name, hours_text(hours), behind, sport_texts))
    return rows


def competition_context(lines: dict[str, CompetitorLines], sports: list, year: int) -> dict:
    """Standings, the chart of the total and a chart per sport."""
    labels = full_year_labels(year)
    colors = colors_by_person(list(lines))
    totals = {person: competitor.total_hours for person, competitor in lines.items()}
    done = sports_done(lines, sports)
    return {
        "rows": standing_rows(lines, done),
        "sports": done,
        "total_chart": year_chart(f"Totaal {year}", labels, totals, colors),
        "sport_charts": [sport_chart(code, name, lines, labels, colors) for code, name in done],
    }
