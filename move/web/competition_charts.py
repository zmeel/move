"""The growing bars (played from 1 January) and the lead between two people, for the page.

The bars are drawn by the server at the last day; static/js/competition_race.js redraws them
for any other day from the race data. The lead is an inline SVG: no chart library needed.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from move.analysis import competition_stats as stats
from move.analysis.competition import CompetitorLines
from move.web.analyses.charts import MONTH_NAMES
from move.web.formatting import dutch_decimal

PERSON_COLORS = ("#2563eb", "#ea580c", "#16a34a", "#9333ea", "#db2777", "#0891b2")
HOURS_DECIMALS = 2  # in the race data: enough for smooth bars, small to send
LEAD_VIEW_WIDTH = 1000  # SVG user units; the SVG stretches to the page width
LEAD_ZERO_Y = 100
LEAD_AMPLITUDE = 90  # the largest lead reaches 10 units from the edge
PERCENT = 100.0
MAX_LIGHTEN = 0.65  # the last sport's share of white in a shade of the person's colour
LEGEND_COLOR = "#52606d"  # neutral grey: the legend shows dark to light, not a person
HEX_BASE = 16
COLOR_CHANNEL_MAX = 255


@dataclass(frozen=True)
class Segment:
    """The part of a bar for one sport."""

    sport_name: str
    color: str
    width_pct: float
    hours_text: str


@dataclass(frozen=True)
class LeadChart:
    """The lead of the first person over the second: areas above and below the zero line."""

    names: tuple[str, str]
    colors: tuple[str, str]
    above_points: str
    below_points: str
    months: list[tuple[str, float]]
    days_ahead: tuple[int, int]
    final_lead_hours: float

    @property
    def leader(self) -> int | None:
        """0 or 1: who is ahead on the last day shown; None when they are level."""
        if self.final_lead_hours == 0:
            return None
        return 0 if self.final_lead_hours > 0 else 1

    @property
    def lead_text(self) -> str:
        """How far the leader is ahead, e.g. '25,5 u'."""
        return hours_text(abs(self.final_lead_hours))


def hours_text(hours: float) -> str:
    """'123,4 u'."""
    return f"{dutch_decimal(hours, 1)} u"


def colors_by_person(names: list[str]) -> dict[str, str]:
    """A fixed colour per person (alphabetical), the same in every part of the page."""
    return {name: PERSON_COLORS[index % len(PERSON_COLORS)] for index, name in enumerate(names)}


def lighten(color: str, white_share: float) -> str:
    """Mix a '#rrggbb' colour with white: 0 keeps the colour, 1 gives white."""
    channels = [int(color[start : start + 2], HEX_BASE) for start in (1, 3, 5)]
    mixed = [round(value + (COLOR_CHANNEL_MAX - value) * white_share) for value in channels]
    return "#" + "".join(f"{value:02x}" for value in mixed)


def sport_shade(color: str, sport_index: int, sport_count: int) -> str:
    """The shade of a person's colour for one sport: the first sport darkest, the last lightest."""
    if sport_count < 2:
        return color
    return lighten(color, sport_index / (sport_count - 1) * MAX_LIGHTEN)


def sport_legend(sports: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """(sport name, grey shade): the bars use the same steps in each person's colour."""
    return [
        (name, sport_shade(LEGEND_COLOR, index, len(sports)))
        for index, (_, name) in enumerate(sports)
    ]


def segments(competitor: CompetitorLines, sports: list, color: str) -> list[Segment]:
    """One segment per sport anyone did (empty ones too, so the script can grow them)."""
    total = competitor.final_hours
    result = []
    for index, (code, name) in enumerate(sports):
        hours = competitor.hours_by_sport.get(code, [0.0])[-1] if total else 0.0
        width_pct = hours / total * PERCENT if total else 0.0
        shade = sport_shade(color, index, len(sports))
        result.append(Segment(name, shade, width_pct, hours_text(hours)))
    return result


def sport_series(competitor: CompetitorLines, code: str, day_count: int) -> list[float]:
    """The running hours of one sport, zeros when the person did not do it."""
    series = competitor.hours_by_sport.get(code, [0.0] * day_count)
    return [round(hours, HOURS_DECIMALS) for hours in series]


def race_data(lines: dict[str, CompetitorLines], sports: list, labels: list[str]) -> dict:
    """What the script needs: day labels and per person (in page order) hours per sport."""
    people = [
        [sport_series(competitor, code, len(labels)) for code, _ in sports]
        for competitor in lines.values()
    ]
    scale_hours = max((competitor.final_hours for competitor in lines.values()), default=0.0)
    return {"labels": labels, "hours": people, "scale_hours": scale_hours or 1.0}


def short_day_label(day: date) -> str:
    """'3 jun': the year is the one chosen at the top of the page."""
    return f"{day.day} {MONTH_NAMES[day.month - 1]}"


def area_points(
    lead: list[float], keep: Callable[[float], float], days_in_year: int, limit: float
) -> str:
    """SVG polygon points between the zero line and the part of the lead that `keep` keeps."""
    step = LEAD_VIEW_WIDTH / max(days_in_year - 1, 1)
    points = [(0.0, float(LEAD_ZERO_Y))]
    for index, hours in enumerate(lead):
        points.append((index * step, LEAD_ZERO_Y - keep(hours) / limit * LEAD_AMPLITUDE))
    points.append(((len(lead) - 1) * step, float(LEAD_ZERO_Y)))
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def month_positions(year: int, days_in_year: int) -> list[tuple[str, float]]:
    """Each month's name with the position of its first day, in percent of the width."""
    first = date(year, 1, 1)
    return [
        (name, (date(year, month, 1) - first).days / days_in_year * PERCENT)
        for month, name in enumerate(MONTH_NAMES, start=1)
    ]


def lead_chart(lines: dict[str, CompetitorLines], colors: dict, year: int) -> LeadChart | None:
    """The lead chart for exactly two people of whom at least one did sport; otherwise None."""
    if len(lines) != 2 or not any(competitor.final_hours for competitor in lines.values()):
        return None
    (first, mine), (second, theirs) = lines.items()
    lead = stats.lead_hours(mine.total_hours, theirs.total_hours)
    limit = max(abs(hours) for hours in lead) or 1.0
    days_in_year = (date(year, 12, 31) - date(year, 1, 1)).days + 1
    return LeadChart(
        names=(first, second),
        colors=(colors[first], colors[second]),
        above_points=area_points(lead, lambda hours: max(hours, 0.0), days_in_year, limit),
        below_points=area_points(lead, lambda hours: min(hours, 0.0), days_in_year, limit),
        months=month_positions(year, days_in_year),
        days_ahead=(stats.days_ahead(lead), stats.days_ahead([-hours for hours in lead])),
        final_lead_hours=lead[-1],
    )


@dataclass(frozen=True)
class RaceRow:
    """One growing bar as drawn at the last day; the bar's width is relative to the leader."""

    place: int
    name: str
    color: str
    hours_text: str
    gap_text: str
    width_pct: float
    segments: list[Segment]


def race_gap_text(place: int, hours: float, leader_hours: float) -> str:
    """'koploper' or '4,5 u achter' (static/js/competition_race.js writes the same)."""
    return "koploper" if place == 1 else f"{hours_text(leader_hours - hours)} achter"


def race_rows(
    scores: list[tuple[str, float]], lines: dict, colors: dict, sports: list
) -> list[RaceRow]:
    """The bars in the order of the standings."""
    leader_hours = scores[0][1] if scores else 0.0
    return [
        RaceRow(
            place=place,
            name=name,
            color=colors[name],
            hours_text=hours_text(hours),
            gap_text=race_gap_text(place, hours, leader_hours),
            width_pct=hours / (leader_hours or 1.0) * PERCENT,
            segments=segments(lines[name], sports, colors[name]),
        )
        for place, (name, hours) in enumerate(scores, start=1)
    ]
