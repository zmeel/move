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
MAX_OVERLAY_WORKOUTS = 100  # on the map, for the whole plan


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


def most_on_route(nearby: list[RouteOverlap], left_out: set[int]) -> dict[int, RouteOverlap]:
    """Per workout not left out: its overlap with the day it lay most on (the first on a tie)."""
    best: dict[int, RouteOverlap] = {}
    for overlap in nearby:
        current = best.get(overlap.workout_id)
        if overlap.workout_id not in left_out and (
            current is None or overlap.on_route_m > current.on_route_m
        ):
            best[overlap.workout_id] = overlap
    return best


def overlay_candidates(
    nearby: list[RouteOverlap], linked_ids: set[int], limit: int = MAX_OVERLAY_WORKOUTS
) -> list[RouteOverlap]:
    """Nearby workouts not found on or chosen for any day, each with the day it suits best.

    `nearby` comes in the order of the days; the most on the route first.
    """
    left_out = linked_ids | {overlap.workout_id for overlap in nearby if is_ridden(overlap)}
    offered = list(most_on_route(nearby, left_out).values())
    offered.sort(key=lambda overlap: overlap.on_route_m, reverse=True)
    return offered[:limit]


@dataclass(frozen=True)
class LinkOnParts:
    """A choice for a day that is being split, measured against both parts of the route.

    on_first and on_second count the workout's samples within RIDDEN_BUFFER_M of each part;
    the distances (m) decide for a workout that never came that close to either part.
    """

    workout_id: int
    kind: str
    on_first: int
    on_second: int
    first_distance_m: float
    second_distance_m: float


def parts_for_link(link: LinkOnParts) -> tuple[bool, bool]:
    """(stays on the first part, goes to the second part) for a choice of a split day.

    An added workout goes to the part it rode most, else to the nearer one; ties stay first.
    A hidden workout stays hidden on every part it rode, so it shows up on neither.
    """
    if link.kind == HIDDEN:
        on_second = link.on_second > 0
        return link.on_first > 0 or not on_second, on_second
    if link.on_first != link.on_second:
        to_second = link.on_second > link.on_first
    else:
        to_second = link.second_distance_m < link.first_distance_m
    return not to_second, to_second
