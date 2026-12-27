"""Turning an inspiration route around: its last stage becomes the first, and each stage runs
from its end to its start. The gaps between the stages stay where they are.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

# ST_Reverse on a multi-line turns every line but keeps their order; a route needs both.
TURN_ROUTE = text("""
UPDATE inspiration_routes SET route = (
    SELECT ST_Collect(ST_Reverse(part.geom) ORDER BY part.path[1] DESC)
    FROM ST_Dump(route) AS part
)
WHERE id = :inspiration_id
""")
# A part without elevations (stored as 0 everywhere) is left out when other parts have them,
# as in inspiration_profile.py.
PART_ELEVATIONS = text("""
SELECT (SELECT array_agg(ST_Z(point.geom) ORDER BY point.path[1])
        FROM ST_DumpPoints(part.geom) AS point)
FROM inspiration_routes, ST_Dump(route) AS part
WHERE id = :inspiration_id AND (ST_NumGeometries(route) = 1
      OR ST_ZMin(part.geom) <> 0 OR ST_ZMax(part.geom) <> 0)
ORDER BY part.path[1]
""")


def turn_route(session: Session, inspiration_id: int) -> None:
    """Turn the stored line around, elevations included."""
    session.execute(TURN_ROUTE, {"inspiration_id": inspiration_id})


def part_elevations(session: Session, inspiration_id: int) -> list[list[float]]:
    """The elevations along each part that has them, in the order of the route."""
    return list(session.scalars(PART_ELEVATIONS, {"inspiration_id": inspiration_id}))
