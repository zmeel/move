"""The parts of an inspiration route around two taps, point for point, to take a stretch from."""

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

LINE_DECIMALS = 7  # about 1 cm: the stretch is a copy

# Every part from the first that comes near a tap to the last one: a stretch between the taps
# lies in there. A part of 0 m everywhere has no elevations when it is one of several
# (inspiration_profile.py).
PARTS_BETWEEN = text("""
WITH parts AS MATERIALIZED (
    SELECT part.path[1] AS index, part.geom AS line,
           has_elevation AND (ST_NumGeometries(route) = 1
                              OR ST_ZMin(part.geom) <> 0 OR ST_ZMax(part.geom) <> 0) AS has_height
    FROM inspiration_routes, ST_Dump(route) AS part WHERE id = :inspiration_id
), taps AS (
    SELECT ST_SetSRID(ST_MakePoint(lon, lat), 4326) AS tap
    FROM unnest(CAST(:lats AS float8[]), CAST(:lons AS float8[])) AS place(lat, lon)
), near AS (
    SELECT MIN(index) AS first, MAX(index) AS last FROM parts JOIN taps
      ON line && ST_Expand(tap, :near_deg)
     AND ST_DWithin(geography(ST_Force2D(line)), geography(tap), :near_m)
)
SELECT ST_AsGeoJSON(line, :decimals), has_height FROM parts, near
WHERE index BETWEEN first AND last ORDER BY index
""")
NEAR_M = 50.0  # wider than NEAR_TAP_M of route_stretch.py, which decides
NEAR_DEG = 0.01  # NEAR_M or more in every direction, up to 87 degrees of latitude


def parts_between(
    session: Session, inspiration_id: int, taps: list[tuple[float, float]]
) -> list[list[tuple[float, float, float | None]]]:
    """The parts from the first to the last that comes near one of the (lat, lon) taps, as
    (lon, lat, elevation or None) points; empty if none does."""
    values = {"inspiration_id": inspiration_id, "near_m": NEAR_M, "near_deg": NEAR_DEG}
    values |= {"lats": [lat for lat, _ in taps], "lons": [lon for _, lon in taps]}
    rows = session.execute(PARTS_BETWEEN, values | {"decimals": LINE_DECIMALS})
    return [
        [(lon, lat, height if has_height else None)
         for lon, lat, height in json.loads(line)["coordinates"]]
        for line, has_height in rows
    ]  # fmt: skip
