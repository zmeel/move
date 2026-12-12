"""The surface of a new part of a route, from the roads BRouter says it follows.

Each block of road ends at a point of the line; its stretch runs from the previous block's end
to there. Fractions are of the flat line (degrees, as ST_LineLocatePoint measures), like the
stored surface of a day; the shares shown before saving are by BRouter's metres.
"""

import math
from collections import defaultdict

from move.planning.surfaces import (
    SurfaceStretch,
    WaySurface,
    classify_way,
    surface_shares,
)
from move.routing.brouter_ways import MICRODEGREES, WayPart

MIN_FRACTION = 1e-9  # shorter is rounding, not a stretch
Coordinates = list[tuple[float, float, float]]


def flat_distances(coordinates: Coordinates) -> list[float]:
    """The flat distance (in degrees) from the start to each point."""
    distances = [0.0]
    for (lon_a, lat_a, _), (lon_b, lat_b, _) in zip(coordinates, coordinates[1:], strict=False):
        distances.append(distances[-1] + math.hypot(lon_b - lon_a, lat_b - lat_a))
    return distances


def end_indexes(coordinates: Coordinates, parts: list[WayPart]) -> list[int]:
    """The index of the point each block ends at; a block not found ends where the last did."""
    keys = [(round(lon * MICRODEGREES), round(lat * MICRODEGREES)) for lon, lat, _ in coordinates]
    indexes, index = [], 0
    for part in parts:
        key = (part.end_lon_e6, part.end_lat_e6)
        found = next((at for at in range(index, len(keys)) if keys[at] == key), None)
        index = index if found is None else found
        indexes.append(index)
    return [*indexes[:-1], len(coordinates) - 1] if indexes else []  # the last ends the line


def merged(pieces: list[tuple[float, float, WaySurface]]) -> list[SurfaceStretch]:
    """Pieces in a row with the same surface become one stretch; empty pieces are left out."""
    stretches: list[SurfaceStretch] = []
    for start, end, way in pieces:
        if end - start <= MIN_FRACTION:
            continue
        last = stretches[-1] if stretches else None
        if last and (last.surface, last.osm_surface) == (way.surface, way.osm_surface):
            stretches[-1] = SurfaceStretch(last.start_fraction, end, way.surface, way.osm_surface)
        else:
            stretches.append(SurfaceStretch(start, end, way.surface, way.osm_surface))
    return stretches


def part_stretches(coordinates: Coordinates, parts: list[WayPart]) -> list[SurfaceStretch]:
    """Stretches of one surface along the new line (fractions 0 to 1); empty without roads."""
    distances = flat_distances(coordinates)
    total = distances[-1]
    if not parts or total <= 0:
        return []
    ends = [distances[index] / total for index in end_indexes(coordinates, parts)]
    starts = [0.0, *ends[:-1]]
    return merged([(start, end, classify_way(part.tags))
                   for start, end, part in zip(starts, ends, parts, strict=True)])  # fmt: skip


def part_shares(parts: list[WayPart]) -> list[tuple[str, int]]:
    """(label, whole percent) per surface of the new part, by BRouter's metres."""
    totals_m: dict[str, float] = defaultdict(float)
    for part in parts:
        totals_m[classify_way(part.tags).surface] += part.length_m
    return surface_shares(totals_m)
