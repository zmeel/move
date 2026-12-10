"""Combining the workouts found on a day with those added or hidden by hand."""

from move.planning.day_workouts import (
    ADDED,
    HIDDEN,
    DayLink,
    DayWorkout,
    LinkOnParts,
    candidates,
    day_workouts,
    hidden_by_day,
    overlay_candidates,
    parts_for_link,
)
from move.planning.ridden import RouteOverlap

DAY_M = 10_000.0


def found(day_id: int, workout_id: int) -> RouteOverlap:
    """A workout that rode the whole day."""
    return RouteOverlap(day_id, DAY_M, workout_id, DAY_M, DAY_M)


def test_hidden_workouts_drop_out_and_added_ones_follow_the_found_ones() -> None:
    links = [DayLink(1, 11, HIDDEN), DayLink(1, 13, ADDED), DayLink(2, 11, ADDED)]
    shown = day_workouts([found(1, 11), found(1, 12)], links)
    assert shown == [DayWorkout(1, 12, False), DayWorkout(1, 13, True), DayWorkout(2, 11, True)]


def test_an_added_workout_that_is_also_found_is_shown_once_as_found() -> None:
    shown = day_workouts([found(1, 11)], [DayLink(1, 11, ADDED)])
    assert shown == [DayWorkout(1, 11, False)]


def test_hidden_workouts_are_listed_per_day() -> None:
    links = [DayLink(1, 11, HIDDEN), DayLink(1, 12, ADDED), DayLink(2, 14, HIDDEN)]
    assert hidden_by_day(links) == {1: [11], 2: [14]}


def test_candidates_leave_out_ridden_and_linked_workouts_and_sort_by_part_on_route() -> None:
    nearby = [
        found(1, 11),  # found automatically: already shown
        RouteOverlap(1, DAY_M, 12, 20_000.0, 3000.0),  # mostly off the route
        RouteOverlap(1, DAY_M, 13, 9000.0, 0.0),  # parallel, never on the route
        RouteOverlap(1, DAY_M, 14, 20_000.0, 6000.0),
        RouteOverlap(1, DAY_M, 15, 20_000.0, 7000.0),  # already added or hidden
    ]
    offered = candidates(nearby, linked_ids={15})
    assert [item.workout_id for item in offered] == [14, 12, 13]
    assert [item.workout_id for item in candidates(nearby, set(), limit=1)] == [15]


def on_parts(kind: str, samples: tuple[int, int], distances_m=(0.0, 0.0)) -> LinkOnParts:
    """A choice measured on both parts of a split day."""
    return LinkOnParts(1, kind, *samples, *distances_m)


def test_an_added_workout_goes_to_the_part_it_rode_most_else_the_nearer_one() -> None:
    assert parts_for_link(on_parts(ADDED, (3, 40))) == (False, True)
    assert parts_for_link(on_parts(ADDED, (40, 3))) == (True, False)
    assert parts_for_link(on_parts(ADDED, (0, 0), (900.0, 200.0))) == (False, True)
    assert parts_for_link(on_parts(ADDED, (0, 0), (200.0, 200.0))) == (True, False)


def test_a_hidden_workout_stays_hidden_on_every_part_it_rode() -> None:
    assert parts_for_link(on_parts(HIDDEN, (10, 30))) == (True, True)
    assert parts_for_link(on_parts(HIDDEN, (0, 30))) == (False, True)
    assert parts_for_link(on_parts(HIDDEN, (30, 0))) == (True, False)
    assert parts_for_link(on_parts(HIDDEN, (0, 0))) == (True, False)


def test_the_overlay_offers_each_workout_once_with_the_day_it_lay_most_on() -> None:
    nearby = [
        RouteOverlap(1, DAY_M, 12, 20_000.0, 2000.0),
        RouteOverlap(2, DAY_M, 12, 20_000.0, 5000.0),  # more of it on day 2
        RouteOverlap(1, DAY_M, 13, 9000.0, 0.0),
        RouteOverlap(2, DAY_M, 13, 9000.0, 0.0),  # a tie: the first day
        found(2, 14),  # found on day 2: shown there, so not offered for day 1 either
        RouteOverlap(1, DAY_M, 14, DAY_M, 0.0),
        RouteOverlap(1, DAY_M, 15, 9000.0, 100.0),  # already added or hidden somewhere
    ]
    offered = overlay_candidates(nearby, linked_ids={15})
    assert [(item.day_id, item.workout_id) for item in offered] == [(2, 12), (1, 13)]
    assert len(overlay_candidates(nearby, set(), limit=1)) == 1
