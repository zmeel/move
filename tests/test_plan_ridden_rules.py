"""When a workout counts as having ridden a day of a plan."""

from move.planning.ridden import RouteOverlap, is_ridden


def overlap(day_m: float, workout_m: float, on_route_m: float, day_id: int = 1) -> RouteOverlap:
    """A workout near a day's route, with made-up lengths."""
    return RouteOverlap(day_id, day_m, workout_id=7, workout_m=workout_m, on_route_m=on_route_m)


def test_a_workout_that_follows_the_route_rides_the_day() -> None:
    assert is_ridden(overlap(day_m=20_000, workout_m=10_000, on_route_m=9_000))  # 90% and 45%


def test_crossing_the_route_or_a_short_ride_on_it_does_not_count() -> None:
    assert not is_ridden(overlap(day_m=20_000, workout_m=20_000, on_route_m=100))  # 0.5% of it
    assert not is_ridden(overlap(day_m=50_000, workout_m=1_000, on_route_m=1_000))  # 2% of day
    assert not is_ridden(overlap(day_m=20_000, workout_m=0, on_route_m=0))
