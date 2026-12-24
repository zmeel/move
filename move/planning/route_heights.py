"""Elevations for points of a new line that have none: estimated between the nearest known ones,
in proportion to the distance along the line (linear interpolation).
"""

from itertools import accumulate, pairwise

from move.planning.route_stretch import Point, step_m


def height_between(known: list[tuple[float, float]], along_m: float, before: int) -> float:
    """The height at along_m; known[before] is the last known (distance, height) up to there
    (-1: none). Before the first and after the last known one the height stays level."""
    if before < 0:
        return known[0][1]
    if before == len(known) - 1:
        return known[-1][1]
    (start_m, start_height), (end_m, end_height) = known[before], known[before + 1]
    share = (along_m - start_m) / (end_m - start_m) if end_m > start_m else 0.0
    return start_height + (end_height - start_height) * share


def with_heights(points: list[Point]) -> list[tuple[float, float, float]]:
    """Every point with an elevation; 0 everywhere when none is known."""
    along = list(accumulate((step_m(*pair) for pair in pairwise(points)), initial=0.0))
    known = [
        (at, point[2]) for at, point in zip(along, points, strict=True) if point[2] is not None
    ]
    if not known:
        return [(lon, lat, 0.0) for lon, lat, _ in points]
    filled, before = [], -1
    for along_m, (lon, lat, height) in zip(along, points, strict=True):
        if height is not None:
            before += 1
        level = height_between(known, along_m, before) if height is None else height
        filled.append((lon, lat, level))
    return filled
