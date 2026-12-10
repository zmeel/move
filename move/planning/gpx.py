"""Read a GPX file (version 1.0 or 1.1) into tracks and waypoints, without a database.

Every <trk> becomes one track, with the points of all its segments in order; every <rte>
becomes one track as well. Elevation is optional. Waypoints (<wpt>) keep their name,
description and symbol, so they can become waypoints of the plan.
"""

import math
from dataclasses import dataclass, field
from xml.etree import ElementTree

MIN_TRACK_POINTS = 2
MAX_NAME_LENGTH = 100
LOWEST_ELEVATION_M = -500.0  # below the Dead Sea shore (-430 m)
HIGHEST_ELEVATION_M = 9000.0  # above Mount Everest (8849 m)


class GpxError(ValueError):
    """The file is not a GPX file Move can read."""


@dataclass(frozen=True)
class GpxPoint:
    """One position; elevation in metres, or None."""

    lat: float
    lon: float
    elevation_m: float | None = None


@dataclass(frozen=True)
class GpxTrack:
    """A named line of points: one day of the plan."""

    name: str
    points: list[GpxPoint]


@dataclass(frozen=True)
class GpxWaypoint:
    """A named point with an optional description and symbol (such as 'Campground')."""

    name: str
    point: GpxPoint
    description: str = ""
    symbol: str = ""


@dataclass(frozen=True)
class ParsedGpx:
    """Everything Move uses from a GPX file."""

    tracks: list[GpxTrack] = field(default_factory=list)
    waypoints: list[GpxWaypoint] = field(default_factory=list)


def local_name(element: ElementTree.Element) -> str:
    """The tag without its namespace: '{http://www.topografix.com/GPX/1/1}trk' -> 'trk'."""
    return element.tag.rsplit("}", 1)[-1]


def children(element: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    """The direct children with this tag name, in any GPX namespace."""
    return [child for child in element if local_name(child) == name]


def child_text(element: ElementTree.Element, name: str) -> str:
    """The stripped text of the first child with this name, or ''."""
    found = children(element, name)
    return (found[0].text or "").strip() if found else ""


def plausible_elevation(text: str) -> float | None:
    """The <ele> value in metres; None when missing, not finite or outside the earth's range."""
    if not text:
        return None
    elevation_m = float(text)
    if not math.isfinite(elevation_m):
        return None
    return elevation_m if LOWEST_ELEVATION_M <= elevation_m <= HIGHEST_ELEVATION_M else None


def read_point(element: ElementTree.Element) -> GpxPoint:
    """A trkpt, rtept or wpt as a point; refuses coordinates outside the earth."""
    try:
        lat, lon = float(element.attrib["lat"]), float(element.attrib["lon"])
        elevation_m = plausible_elevation(child_text(element, "ele"))
    except (KeyError, ValueError) as error:
        raise GpxError("Een punt heeft geen geldige coördinaten.") from error
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise GpxError("Een punt ligt buiten de aarde.")
    return GpxPoint(lat, lon, elevation_m)


def read_track(element: ElementTree.Element, point_tag: str, fallback_name: str) -> GpxTrack:
    """A <trk> (points of all segments) or <rte> as one named track."""
    if point_tag == "trkpt":
        point_elements = [point for segment in children(element, "trkseg") for point in segment]
    else:
        point_elements = list(element)
    points = [read_point(point) for point in point_elements if local_name(point) == point_tag]
    name = child_text(element, "name")[:MAX_NAME_LENGTH] or fallback_name
    return GpxTrack(name, points)


def read_waypoint(element: ElementTree.Element, fallback_name: str) -> GpxWaypoint:
    """A <wpt> with its name, description and symbol."""
    name = child_text(element, "name")[:MAX_NAME_LENGTH] or fallback_name
    description = child_text(element, "desc") or child_text(element, "cmt")
    return GpxWaypoint(name, read_point(element), description, child_text(element, "sym"))


def parse_root(content: bytes) -> ElementTree.Element:
    """The <gpx> element; refuses files that are not XML or not GPX."""
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise GpxError("Dit is geen geldig GPX-bestand.") from error
    if local_name(root) != "gpx":
        raise GpxError("Dit is geen GPX-bestand.")
    return root


def parse_gpx(content: bytes, file_stem: str) -> ParsedGpx:
    """Tracks and routes with at least two points, and the waypoints of a GPX file."""
    root = parse_root(content)
    lines = [(element, "trkpt") for element in children(root, "trk")]
    lines += [(element, "rtept") for element in children(root, "rte")]
    tracks = []
    for number, (element, point_tag) in enumerate(lines, start=1):
        fallback = file_stem if len(lines) == 1 else f"{file_stem} ({number})"
        track = read_track(element, point_tag, fallback)
        if len(track.points) >= MIN_TRACK_POINTS:
            tracks.append(track)
    waypoints = [read_waypoint(element, file_stem) for element in children(root, "wpt")]
    return ParsedGpx(tracks, waypoints)
