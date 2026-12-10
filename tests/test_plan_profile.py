"""The elevation profile of a plan: min-max downsampling and days placed one after another."""

from dataclasses import dataclass

from move.planning.profile import bucket_size_for, min_max_downsample, profile_days


@dataclass(frozen=True)
class Point:
    """A point along a route, as the profile needs it."""

    distance_m: float
    elevation_m: float


def points(*elevations_m: float) -> list[Point]:
    """Points 100 m apart with these elevations."""
    return [Point(index * 100.0, elevation_m) for index, elevation_m in enumerate(elevations_m)]


def test_each_bucket_keeps_its_lowest_and_highest_point_in_order() -> None:
    route = points(10, 15, 40, 12, 5, 30, 20, 18)
    # Inner points in buckets of three: (15, 40, 12) and (5, 30, 20); ends 10 and 18 stay.
    kept = [point.elevation_m for point in min_max_downsample(route, 3)]
    assert kept == [10, 40, 12, 5, 30, 18]


def test_short_routes_and_buckets_of_one_are_kept_whole() -> None:
    assert min_max_downsample(points(1, 2), 5) == points(1, 2)
    assert min_max_downsample(points(1, 2, 3), 1) == points(1, 2, 3)
    assert [p.elevation_m for p in min_max_downsample(points(1, 7, 7, 2), 2)] == [1, 7, 2]


def test_bucket_size_leaves_about_the_maximum_number_of_points() -> None:
    assert bucket_size_for(1000, max_points=2000) == 1
    assert bucket_size_for(10_000, max_points=2000) == 10  # 1000 buckets of two points


def test_days_start_where_the_previous_day_ended() -> None:
    days = profile_days([(1, 1500.0), (2, 800.0), (3, 400.0)], {1: points(5, 9), 3: points(2)})
    assert [(day.day_id, day.start_m, len(day.points)) for day in days] == [
        (1, 0.0, 2),
        (2, 1500.0, 0),  # a day without elevations still takes up its distance
        (3, 2300.0, 1),
    ]
