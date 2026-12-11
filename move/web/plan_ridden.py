"""Which days of a plan have been ridden, and by which workouts, as the plan page shows it.

Only workouts the viewer may see count: sharing a plan does not share anyone's workouts.
The workouts found automatically are combined with those a person added or hid by hand.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.queries.plan_day_workouts import day_links
from move.db.queries.plan_ridden import (
    RiddenWorkout,
    day_coverages,
    ridden_workouts,
    route_overlaps,
)
from move.planning.day_workouts import DayWorkout, day_workouts, hidden_by_day
from move.planning.ridden import FULLY_RIDDEN_SHARE, is_ridden
from move.web.formatting import distance_km_text
from move.web.templating import local_time
from move.web.viewer import Viewer, visible_account_ids

PERCENT = 100


@dataclass(frozen=True)
class WorkoutEntry:
    """A workout in the list of a day: its id, its label and whether a person added it."""

    id: int
    label: str
    is_manual: bool = False


@dataclass(frozen=True)
class RiddenDay:
    """How much of a day was ridden (no text without workouts), its workouts and hidden ones."""

    is_complete: bool
    status_text: str
    workouts: list[WorkoutEntry]
    hidden: list[WorkoutEntry]


@dataclass(frozen=True)
class DayChoices:
    """The workouts shown with the days of a plan, and those hidden per day."""

    shown: list[DayWorkout]
    hidden: dict[int, list[int]]


def day_choices(
    session: Session, plan_id: int, viewer: Viewer, day_id: int | None = None
) -> DayChoices:
    """The viewer's workouts found on the plan (or one day), with the choices made by hand."""
    account_ids = visible_account_ids(viewer, session)
    overlaps = route_overlaps(session, plan_id, account_ids, day_id)
    found = [item for item in overlaps if is_ridden(item)]
    links = day_links(session, plan_id, account_ids)
    links = [link for link in links if day_id is None or link.day_id == day_id]
    return DayChoices(day_workouts(found, links), hidden_by_day(links))


def workout_label(workout: RiddenWorkout) -> str:
    """'12-05-2027 08:30 · Fietsen · 84,21 km · Jan' (without distance if it is unknown)."""
    parts = [local_time(workout.start_time), workout.sport_name]
    if workout.distance_m:
        parts.append(distance_km_text(workout.distance_m))
    return " · ".join([*parts, workout.account_name])


def status_text(coverage: float) -> str:
    """'Gereden (92%)' or, below 80%, 'Deels gereden (35%)'."""
    label = "Gereden" if coverage >= FULLY_RIDDEN_SHARE else "Deels gereden"
    return f"{label} ({round(coverage * PERCENT)}%)"


def entries(
    workouts: dict[int, RiddenWorkout], ids_and_flags: list[tuple[int, bool]]
) -> list[WorkoutEntry]:
    """The workouts as list entries, in order of start time."""
    known = [(workout_id, manual) for workout_id, manual in ids_and_flags if workout_id in workouts]
    known.sort(key=lambda pair: (workouts[pair[0]].start_time, pair[0]))
    return [WorkoutEntry(id_, workout_label(workouts[id_]), manual) for id_, manual in known]


def ridden_day(
    coverage: float | None, shown: list[WorkoutEntry], hidden: list[WorkoutEntry]
) -> RiddenDay:
    """A day's status from its coverage; no status when no workout is shown with it."""
    if coverage is None or not shown:
        return RiddenDay(False, "", shown, hidden)
    return RiddenDay(coverage >= FULLY_RIDDEN_SHARE, status_text(coverage), shown, hidden)


def ridden_days(session: Session, choices: DayChoices) -> dict[int, RiddenDay]:
    """Per day with workouts shown or hidden: whether ridden completely, the text and lists."""
    all_ids = {item.workout_id for item in choices.shown}
    all_ids |= {workout_id for ids in choices.hidden.values() for workout_id in ids}
    workouts = ridden_workouts(session, all_ids)
    coverages = day_coverages(session, choices.shown)
    days = {}
    for day_id in {item.day_id for item in choices.shown} | set(choices.hidden):
        shown = [
            (item.workout_id, item.is_manual) for item in choices.shown if item.day_id == day_id
        ]
        hidden = [(workout_id, False) for workout_id in choices.hidden.get(day_id, [])]
        days[day_id] = ridden_day(
            coverages.get(day_id), entries(workouts, shown), entries(workouts, hidden)
        )
    return days
