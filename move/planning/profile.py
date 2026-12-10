"""The elevation profile of a plan: all days one after the other along the distance.

Long tours have tens of thousands of points; the chart gets at most a few thousand. Each
bucket of points keeps its lowest and highest point (min-max downsampling), so no climb or
valley disappears from the profile, which taking every n-th point could do.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

MAX_PROFILE_POINTS = 2000
ENDS = 2  # the first and the last point are always kept
POINTS_PER_BUCKET = 2  # its lowest and its highest


class AlongRoute(Protocol):
    """A point with a distance from the start of its day and an elevation."""

    distance_m: float
    elevation_m: float


@dataclass(frozen=True)
class ProfileDay:
    """A day in the profile: where it starts along the tour, and its points (may be empty)."""

    day_id: int
    start_m: float
    points: list


def extremes_in_order[P: AlongRoute](bucket: Sequence[P]) -> list[P]:
    """The lowest and the highest point of the bucket, in route order (one if they coincide)."""
    lowest = min(bucket, key=lambda point: point.elevation_m)
    highest = max(bucket, key=lambda point: point.elevation_m)
    if lowest is highest:
        return [lowest]
    return [lowest, highest] if lowest.distance_m < highest.distance_m else [highest, lowest]


def min_max_downsample[P: AlongRoute](points: Sequence[P], bucket_size: int) -> list[P]:
    """Per bucket of points the lowest and the highest one, in route order; ends are kept."""
    if bucket_size <= 1 or len(points) <= ENDS:
        return list(points)
    kept = [points[0]]
    for start in range(1, len(points) - 1, bucket_size):
        kept.extend(extremes_in_order(points[start : min(start + bucket_size, len(points) - 1)]))
    kept.append(points[-1])
    return kept


def bucket_size_for(point_count: int, max_points: int = MAX_PROFILE_POINTS) -> int:
    """How many points share a bucket so that about max_points remain (two per bucket)."""
    return max(1, math.ceil(POINTS_PER_BUCKET * point_count / max_points))


def profile_days[P: AlongRoute](
    day_lengths_m: list[tuple[int, float]], points_by_day: dict[int, list[P]]
) -> list[ProfileDay]:
    """The days in order, each starting where the previous one ended (cumulative distance)."""
    bucket_size = bucket_size_for(sum(len(points) for points in points_by_day.values()))
    days, start_m = [], 0.0
    for day_id, length_m in day_lengths_m:
        points = min_max_downsample(points_by_day.get(day_id, []), bucket_size)
        days.append(ProfileDay(day_id, start_m, points))
        start_m += length_m
    return days
