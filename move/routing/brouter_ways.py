"""The roads of a BRouter route: its GeoJSON 'messages' list, per block of road with the same
tags, the block's end point (in millionths of a degree), its length in metres and its
OpenStreetMap tags ("highway=track surface=gravel"). The first row names the columns.
Source: BRouter, OsmTrack.formatAsGeoJson (brouter.de answers, 2026).
"""

from dataclasses import dataclass

MICRODEGREES = 1_000_000
COLUMNS = ("Longitude", "Latitude", "Distance", "WayTags")


@dataclass(frozen=True)
class WayPart:
    """A block of road with the same tags, up to its end point (in millionths of a degree)."""

    end_lon_e6: int
    end_lat_e6: int
    length_m: float
    tags: dict[str, str]


def parse_tags(text: str) -> dict[str, str]:
    """{"highway": "track", ...} from "highway=track surface=gravel"; other words are left out."""
    pairs = (word.split("=", 1) for word in text.split() if "=" in word)
    return {key: value for key, value in pairs}


def way_part(row: list[str], positions: list[int]) -> WayPart:
    """One row of the messages, read by the positions of COLUMNS."""
    lon, lat, distance, tags = (row[position] for position in positions)
    return WayPart(int(lon), int(lat), float(distance), parse_tags(tags))


def parse_way_parts(properties: dict) -> list[WayPart]:
    """The blocks of road in order; empty when the answer has no (readable) messages."""
    try:
        header, *rows = properties["messages"]
        positions = [header.index(column) for column in COLUMNS]
        return [way_part(row, positions) for row in rows]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return []  # the route itself is still good: its surface is then unknown
