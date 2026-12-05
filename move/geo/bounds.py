"""The map area a request asks for: a bounding box in longitude and latitude (WGS 84)."""

from dataclasses import dataclass
from math import isfinite

MAX_LONGITUDE = 180.0
MAX_MERCATOR_LATITUDE = 85.051_128_78  # Web Mercator ends here: atan(sinh(pi)) in degrees
BOUNDING_BOX_PARTS = 4


@dataclass(frozen=True)
class BoundingBox:
    """West, south, east and north edges in degrees; west < east and south < north."""

    west: float
    south: float
    east: float
    north: float

    @property
    def center_latitude(self) -> float:
        """Latitude halfway between south and north."""
        return (self.south + self.north) / 2


WHOLE_WORLD = BoundingBox(
    -MAX_LONGITUDE, -MAX_MERCATOR_LATITUDE, MAX_LONGITUDE, MAX_MERCATOR_LATITUDE
)


def clamp(value: float, limit: float) -> float:
    """Keep a value between -limit and limit."""
    return min(max(value, -limit), limit)


def parse_bounding_box(text: str | None) -> BoundingBox:
    """Read 'west,south,east,north'; anything unusable means the whole world."""
    try:
        values = [float(part) for part in (text or "").split(",")]
    except ValueError:
        return WHOLE_WORLD
    if len(values) != BOUNDING_BOX_PARTS or not all(isfinite(value) for value in values):
        return WHOLE_WORLD
    west, east = clamp(values[0], MAX_LONGITUDE), clamp(values[2], MAX_LONGITUDE)
    south, north = clamp(values[1], MAX_MERCATOR_LATITUDE), clamp(values[3], MAX_MERCATOR_LATITUDE)
    if west >= east or south >= north:
        return WHOLE_WORLD
    return BoundingBox(west, south, east, north)
