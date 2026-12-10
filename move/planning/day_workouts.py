"""The workouts shown with a day of a plan: those found automatically and those chosen by hand.

A person can add a workout that strayed too far from the route to be found, and hide one that
was found but does not belong to the day. How much of the day is ridden is still measured
from the route: an added workout only counts where it came within RIDDEN_BUFFER_M of it.
"""

from dataclasses import dataclass

from move.planning.ridden import RouteOverlap, is_ridden

ADDED = "added"
HIDDEN = "hidden"
NEARBY_M = 2000.0  # workouts this close to a day's route are offered for adding
MAX_CANDIDATES = 30


@dataclass(frozen=True)
class DayLink:
    """A choice made by hand: a workout added to a day, or hidden from it."""

    day_id: int
    workout_id: int
    kind: str


@dataclass(frozen=True)
class DayWorkout:
    """A workout shown with a day; manual when a person added it."""

    day_id: int
    workout_id: int
    is_manual: bool


def day_workouts(found: list[RouteOverlap], links: list[DayLink]) -> list[DayWorkout]:
    """The automatic matches that were not hidden, then the added workouts not already found."""
    hidden = {(link.day_id, link.workout_id) for link in links if link.kind == HIDDEN}
    automatic = [
        DayWorkout(match.day_id, match.workout_id, False)
        for match in found
        if (match.day_id, match.workout_id) not in hidden
    ]
    shown = {(workout.day_id, workout.workout_id) for workout in automatic}
    added = [
        DayWorkout(link.day_id, link.workout_id, True)
        for link in links
        if link.kind == ADDED and (link.day_id, link.workout_id) not in shown
    ]
    return automatic + added


def hidden_by_day(links: list[DayLink]) -> dict[int, list[int]]:
    """The hidden workout ids per day."""
    hidden: dict[int, list[int]] = {}
    for link in links:
        if link.kind == HIDDEN:
            hidden.setdefault(link.day_id, []).append(link.workout_id)
    return hidden


def candidates(
    nearby: list[RouteOverlap], linked_ids: set[int], limit: int = MAX_CANDIDATES
) -> list[RouteOverlap]:
    """Nearby workouts not yet shown or hidden, the most on the route first."""
    offered = [
        overlap
        for overlap in nearby
        if not is_ridden(overlap) and overlap.workout_id not in linked_ids
    ]
    offered.sort(key=lambda overlap: overlap.on_route_m, reverse=True)
    return offered[:limit]
