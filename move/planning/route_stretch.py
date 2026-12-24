"""The stretch of an inspiration route between two places tapped on it.

A route can pass the same place more than once (out and back, a loop). Each time it passes a
tap is a passage; of all pairs of passages, the one with the shortest stretch between them
counts. The gaps between the parts (stages) of the route have no length and stay open here.
"""

import math
from dataclasses import dataclass
from itertools import pairwise, product

from move.cleaning.gps import haversine_distance_m
from move.planning.day_edits import DayEditError

NEAR_TAP_M = 30.0  # the page snaps a tap to a line simplified to 5 m
MIN_STRETCH_M = 50.0
M_PER_DEGREE = 111_195.0  # of latitude: 6371 km x pi / 180
NEAR_TAP_DEG = NEAR_TAP_M / M_PER_DEGREE
Point = tuple[float, float, float | None]  # lon, lat and elevation (None: not known)
LatLon = tuple[float, float]


@dataclass(frozen=True)
class Passage:
    """Where the route passes a tap: after which point of which part, how far along the route
    (gaps left out), and how far from the tap."""

    along_m: float
    distance_m: float
    part: int
    index: int
    point: Point


@dataclass(frozen=True)
class Stretch:
    """The stretch from the first tap to the second: a line per part it runs over."""

    lines: list[list[Point]]
    length_m: float


def step_m(start: Point, end: Point) -> float:
    """The distance over the ground between two points."""
    return haversine_distance_m(start[1], start[0], end[1], end[0])


def is_far(start: Point, end: Point, tap: LatLon) -> bool:
    """Whether both ends lie on the same side of the tap, further away than NEAR_TAP_M: a quick
    look before measuring."""
    lon_margin = NEAR_TAP_DEG / max(math.cos(math.radians(tap[0])), NEAR_TAP_DEG)
    lats, lons = (start[1] - tap[0], end[1] - tap[0]), (start[0] - tap[1], end[0] - tap[1])
    return (
        min(lats) > NEAR_TAP_DEG
        or max(lats) < -NEAR_TAP_DEG
        or min(lons) > lon_margin
        or max(lons) < -lon_margin
    )


def nearest_share(start: Point, end: Point, tap: LatLon) -> float:
    """How far from start to end (0 to 1) the place nearest to the tap lies, on a flat map
    around the tap (longitude scaled by the cosine of the latitude)."""
    scale = math.cos(math.radians(tap[0]))
    step_x, step_y = (end[0] - start[0]) * scale, end[1] - start[1]
    tap_x, tap_y = (tap[1] - start[0]) * scale, tap[0] - start[1]
    squared = step_x**2 + step_y**2
    share = (tap_x * step_x + tap_y * step_y) / squared if squared else 0.0
    return min(max(share, 0.0), 1.0)


def between(start: Point, end: Point, share: float) -> Point:
    """The point at this share of the way, its elevation too if both ends have one."""
    lon, lat = (start[at] + (end[at] - start[at]) * share for at in (0, 1))
    if start[2] is None or end[2] is None:
        return lon, lat, None
    return lon, lat, start[2] + (end[2] - start[2]) * share


def near_steps(part: int, line: list[Point], start_m: float, tap: LatLon) -> list[Passage]:
    """The nearest place on every step of the line that comes near the tap."""
    found, along_m = [], start_m
    for index, (start, end) in enumerate(pairwise(line)):
        length_m = step_m(start, end)
        if not is_far(start, end, tap):
            share = nearest_share(start, end, tap)
            place = between(start, end, share)
            distance_m = step_m(place, (tap[1], tap[0], None))
            if distance_m <= NEAR_TAP_M:
                passage = Passage(along_m + share * length_m, distance_m, part, index, place)
                found.append(passage)
        along_m += length_m
    return found


def nearest_per_pass(steps: list[Passage]) -> list[Passage]:
    """The nearest place of each time the route comes by: further along the route than two
    times NEAR_TAP_M, it has been away and came back."""
    nearest: list[Passage] = []
    previous_m = -math.inf
    for step in steps:
        if step.along_m - previous_m > 2 * NEAR_TAP_M:
            nearest.append(step)
        elif step.distance_m < nearest[-1].distance_m:
            nearest[-1] = step
        previous_m = step.along_m
    return nearest


def passages(lines: list[list[Point]], tap: LatLon) -> list[Passage]:
    """Every time the route passes the tap; refused when it never does."""
    steps, start_m = [], 0.0
    for part, line in enumerate(lines):
        steps += near_steps(part, line, start_m, tap)
        start_m += sum(step_m(start, end) for start, end in pairwise(line))
    if not steps:
        raise DayEditError("Tik op de gele band op het begin en het eind van het stuk.")
    return nearest_per_pass(steps)


def without_repeats(line: list[Point]) -> list[Point]:
    """The line without points that stand still."""
    return [point for at, point in enumerate(line) if at == 0 or point[:2] != line[at - 1][:2]]


def cut_lines(lines: list[list[Point]], start: Passage, end: Passage) -> list[list[Point]]:
    """The lines from one passage to a later one; a line without length is left out."""
    if start.part == end.part:
        cut = [[start.point, *lines[start.part][start.index + 1 : end.index + 1], end.point]]
    else:
        first = [start.point, *lines[start.part][start.index + 1 :]]
        last = [*lines[end.part][: end.index + 1], end.point]
        cut = [first, *lines[start.part + 1 : end.part], last]
    kept = [without_repeats(line) for line in cut]
    return [line for line in kept if len(line) > 1]


def turned(lines: list[list[Point]]) -> list[list[Point]]:
    """The lines the other way: the last one first, each from its end to its start."""
    return [line[::-1] for line in reversed(lines)]


def stretch_between(lines: list[list[Point]], first: LatLon, second: LatLon) -> Stretch:
    """The shortest stretch of the route from the first tap to the second."""
    pairs = product(passages(lines, first), passages(lines, second))
    start, end = min(pairs, key=lambda pair: abs(pair[1].along_m - pair[0].along_m))
    length_m = abs(end.along_m - start.along_m)
    if length_m < MIN_STRETCH_M:
        raise DayEditError("Kies een stuk van minstens 50 m.")
    if start.along_m <= end.along_m:
        return Stretch(cut_lines(lines, start, end), length_m)
    return Stretch(turned(cut_lines(lines, end, start)), length_m)
