"""The competition screen: scoreboard, sport summaries, bars and (for two people) who is ahead.

The scoreboard has a card per person and a table with this week, this month, the average per
week, the days with sport and the projection for 31 December (the last three: running year).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from move.analysis import competition_stats as stats
from move.analysis.competition import CompetitorLines, standings
from move.analysis.sport_summary import SportTotals
from move.web.competition_charts import (
    colors_by_person,
    hours_text,
    lead_chart,
    race_rows,
    sport_legend,
)
from move.web.competition_sports import sport_summaries

MIN_PER_HOUR = 60


@dataclass(frozen=True)
class Season:
    """The chosen year up to the last day shown: 31 December, or today in the running year."""

    year: int
    days: list[date]
    today: date

    @property
    def is_running(self) -> bool:
        """True in the current year, when the result is not final yet."""
        return self.today.year == self.year

    @property
    def days_in_year(self) -> int:
        """365 or 366."""
        return (date(self.year, 12, 31) - date(self.year, 1, 1)).days + 1

    @property
    def remaining_days(self) -> int:
        """Days after today up to and including 31 December (0 once the year is over)."""
        return (date(self.year, 12, 31) - self.today).days if self.is_running else 0


@dataclass(frozen=True)
class ScoreCard:
    """A big card per person: place, hours, the gap and what it takes to catch up."""

    place: int
    name: str
    color: str
    hours_text: str
    gap_text: str
    catch_up_text: str


@dataclass(frozen=True)
class ScoreCell:
    """A figure in the table; `best` marks the highest of its column."""

    text: str
    best: bool


Measure = Callable[[CompetitorLines], float]


def per_day_text(hours: float) -> str:
    """'35 min per dag' below an hour, '1,2 u per dag' from an hour."""
    if hours < 1:
        return f"{round(hours * MIN_PER_HOUR)} min per dag"
    return f"{hours_text(hours)} per dag"


def gap_text(place: int, gap_hours: float, people: int) -> str:
    """'12,3 u voor' for the leader (on number 2), '4,5 u achter' for the others."""
    if people < 2:
        return ""
    if gap_hours == 0:
        return "gelijk"
    return f"{hours_text(gap_hours)} {'voor' if place == 1 else 'achter'}"


def catch_up_text(place: int, gap_hours: float, season: Season) -> str:
    """For the others in the running year: the extra sport per day needed to draw level."""
    per_day = stats.catch_up_hours_per_day(gap_hours, season.remaining_days)
    if place == 1 or gap_hours <= 0 or per_day is None:
        return ""
    return f"{per_day_text(per_day)} extra nodig"


def score_cards(scores: list[tuple[str, float]], colors: dict, season: Season) -> list[ScoreCard]:
    """A card per person in the order of the standings."""
    cards = []
    for place, (name, hours) in enumerate(scores, start=1):
        other = scores[1][1] if place == 1 and len(scores) > 1 else scores[0][1]
        gap = abs(hours - other)
        cards.append(
            ScoreCard(
                place,
                name,
                colors[name],
                hours_text(hours),
                gap_text(place, gap, len(scores)),
                catch_up_text(place, gap, season),
            )
        )
    return cards


@dataclass(frozen=True)
class ScoreRow:
    """A line of the table: the person and their figures."""

    name: str
    color: str
    cells: list[ScoreCell]


def whole_hours_text(hours: float) -> str:
    """'324 u': a projection is no more precise than that."""
    return f"{round(hours)} u"


def days_text(days: float) -> str:
    """'248'."""
    return str(round(days))


def year_columns(season: Season) -> list[tuple[str, Measure, Callable[[float], str]]]:
    """Columns for every year: average per week and days with sport."""
    count = len(season.days)
    return [
        ("Gem. per week", lambda c: stats.average_hours_per_week(c.final_hours, count), hours_text),
        ("Dagen gesport", lambda c: float(stats.active_days(c.total_hours)), days_text),
    ]


def score_columns(season: Season) -> list[tuple[str, Measure, Callable[[float], str]]]:
    """The table's columns: title, how to measure a person and how to show the value."""
    if not season.is_running:
        return year_columns(season)
    week_start = season.today - timedelta(days=season.today.weekday())
    month_start = season.today.replace(day=1)
    days, count, length = season.days, len(season.days), season.days_in_year
    return [
        ("Deze week", lambda c: stats.hours_since(c.total_hours, days, week_start), hours_text),
        ("Deze maand", lambda c: stats.hours_since(c.total_hours, days, month_start), hours_text),
        *year_columns(season),
        (
            "Prognose 31 dec",
            lambda c: stats.projected_hours(c.final_hours, count, length),
            whole_hours_text,
        ),
    ]


def score_rows(scores: list, lines: dict, colors: dict, columns: list) -> list[ScoreRow]:
    """A row per person; with two or more people the highest value of each column is marked."""
    values = [[measure(lines[name]) for _, measure, _ in columns] for name, _ in scores]
    highest = [max(column) for column in zip(*values, strict=True)] if values else []
    rows = []
    for (name, _), row in zip(scores, values, strict=True):
        cells = [
            ScoreCell(show(value), len(scores) > 1 and top > 0 and value == top)
            for (_, _, show), value, top in zip(columns, row, highest, strict=True)
        ]
        rows.append(ScoreRow(name, colors[name], cells))
    return rows


def sports_done(lines: dict[str, CompetitorLines], sports: list[tuple[str, str]]) -> list:
    """(code, name) of the sports anyone did this year, in the usual sport order."""
    done = {code for competitor in lines.values() for code in competitor.hours_by_sport}
    return [(code, name) for code, name in sports if code in done]


def competition_context(
    lines: dict[str, CompetitorLines], sports: list, season: Season, totals: list[SportTotals]
) -> dict:
    """Scoreboard, summaries per sport, bars at the last day, and the lead for two people."""
    done = sports_done(lines, sports)
    colors = colors_by_person(list(lines))
    scores = standings(lines)
    columns = score_columns(season)
    return {
        "cards": score_cards(scores, colors, season),
        "column_titles": [title for title, _, _ in columns],
        "score_rows": score_rows(scores, lines, colors, columns),
        "race_rows": race_rows(scores, lines, colors, done),
        "people": [(name, colors[name]) for name, _ in scores],
        "sport_summaries": sport_summaries(totals, [name for name, _ in scores], dict(sports)),
        "sport_legend": sport_legend(done),
        "lead": lead_chart(lines, colors, season.year),
    }
