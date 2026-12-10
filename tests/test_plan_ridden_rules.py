"""When a workout counts as having ridden a day of a plan, and how much of the day it covers."""

import pytest

from move.planning.ridden import RouteOverlap, day_coverage, is_ridden


def overlap(day_m: float, workout_m: float, on_route_m: float, day_id: int = 1) -> RouteOverlap:
    """A workout near a day's route, with made-up lengths."""
    return RouteOverlap(day_id, day_m, workout_id=7, workout_m=workout_m, on_route_m=on_route_m)


def test_a_workout_that_follows_the_route_rides_the_day() -> None:
    assert is_ridden(overlap(day_m=20_000, workout_m=10_000, on_route_m=9_000))  # 90% and 45%


def test_crossing_the_route_or_a_short_ride_on_it_does_not_count() -> None:
    assert not is_ridden(overlap(day_m=20_000, workout_m=20_000, on_route_m=100))  # 0.5% of it
    assert not is_ridden(overlap(day_m=50_000, workout_m=1_000, on_route_m=1_000))  # 2% of day
    assert not is_ridden(overlap(day_m=20_000, workout_m=0, on_route_m=0))


def test_coverage_adds_up_the_workouts_of_a_day_up_to_all_of_it() -> None:
    split_day = [overlap(10_000, 6_000, 6_000), overlap(10_000, 5_500, 5_000)]
    half_day = [overlap(10_000, 4_000, 4_000, day_id=2)]
    coverage = day_coverage(split_day + half_day)
    assert coverage == {1: 1.0, 2: pytest.approx(0.4)}
