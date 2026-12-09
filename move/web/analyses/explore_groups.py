"""The series of a Verkennen chart: everyone together as one series, or a series per person."""

from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

from move.db.queries.explore_data import ExploreWorkout
from move.db.queries.people import Person
from move.web.analyses.explore_request import ChartChoice
from move.web.competition_charts import colors_by_person

TOGETHER_LABEL = "Iedereen"
TOGETHER_COLOR = "#0b6e4f"  # the green of the app


@dataclass(frozen=True)
class ExploreInputs:
    """The workouts of everyone the viewer may see in the period, and those people."""

    workouts: list[ExploreWorkout]
    people: list[Person]
    first_day: date
    last_day: date
    zone: ZoneInfo


@dataclass(frozen=True)
class Group:
    """One series: its name in the legend, its colour and its workouts (oldest first)."""

    label: str
    color: str
    workouts: list[ExploreWorkout]


def of_sport(workouts: list[ExploreWorkout], sport: str | None) -> list[ExploreWorkout]:
    """The workouts of one sport, or all workouts when no sport is chosen."""
    return [workout for workout in workouts if sport is None or workout.sport_code == sport]


def chart_groups(inputs: ExploreInputs, choice: ChartChoice) -> list[Group]:
    """One group of everyone, or a group per person with workouts (in the person's colour)."""
    chosen = of_sport(inputs.workouts, choice.sport)
    if choice.together:
        return [Group(TOGETHER_LABEL, TOGETHER_COLOR, chosen)]
    colors = colors_by_person(sorted(person.name for person in inputs.people))
    groups = []
    for person in inputs.people:
        own = [workout for workout in chosen if workout.owner == person.user_id]
        if own:
            groups.append(Group(person.name, colors[person.name], own))
    return groups
