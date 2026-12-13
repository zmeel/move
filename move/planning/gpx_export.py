"""Write a plan (or one day of it) as a GPX 1.1 file, for a watch, a bike computer or another
app: each day a track, the waypoints as <wpt> with a symbol devices know (Garmin's names).

Elevations go along only where the route has real ones. The file is made with ElementTree, so
names and notes people typed are escaped. The categories come back on import (categories.py).
"""

from dataclasses import dataclass
from xml.etree import ElementTree

from move import __version__
from move.planning.categories import CATEGORY_LABELS, EXPORT_SYMBOLS
from move.planning.gpx import GpxPoint, GpxTrack

GPX_NAMESPACE = "http://www.topografix.com/GPX/1/1"
SCHEMA_LOCATION = f"{GPX_NAMESPACE} http://www.topografix.com/GPX/1/1/gpx.xsd"
COORDINATE_DECIMALS = 6  # about 10 cm
ELEVATION_DECIMALS = 1


@dataclass(frozen=True)
class ExportWaypoint:
    """A waypoint of the plan as it goes into the file."""

    name: str
    point: GpxPoint
    note: str
    category: str


def point_attributes(point: GpxPoint) -> dict[str, str]:
    """lat and lon as GPX writes them."""
    places = COORDINATE_DECIMALS
    return {"lat": f"{point.lat:.{places}f}", "lon": f"{point.lon:.{places}f}"}


def add_text(parent: ElementTree.Element, tag: str, text: str) -> None:
    """A child element with text, left out when the text is empty."""
    if text:
        ElementTree.SubElement(parent, tag).text = text


def add_point(parent: ElementTree.Element, tag: str, point: GpxPoint) -> ElementTree.Element:
    """A <trkpt> or <wpt>, with <ele> if the point has an elevation."""
    element = ElementTree.SubElement(parent, tag, point_attributes(point))
    if point.elevation_m is not None:
        add_text(element, "ele", f"{point.elevation_m:.{ELEVATION_DECIMALS}f}")
    return element


def add_track(root: ElementTree.Element, track: GpxTrack) -> None:
    """One day as a track of one segment."""
    element = ElementTree.SubElement(root, "trk")
    add_text(element, "name", track.name)
    segment = ElementTree.SubElement(element, "trkseg")
    for point in track.points:
        add_point(segment, "trkpt", point)


def add_waypoint(root: ElementTree.Element, waypoint: ExportWaypoint) -> None:
    """A waypoint with its name, note, symbol and (as <type>) its Dutch category."""
    element = add_point(root, "wpt", waypoint.point)
    add_text(element, "name", waypoint.name)
    add_text(element, "desc", waypoint.note)
    add_text(element, "sym", EXPORT_SYMBOLS[waypoint.category])
    add_text(element, "type", CATEGORY_LABELS[waypoint.category])


def gpx_document(name: str, tracks: list[GpxTrack], waypoints: list[ExportWaypoint]) -> bytes:
    """The GPX file: a name, the waypoints first (as GPX 1.1 orders them), then the tracks."""
    root = ElementTree.Element("gpx", {"version": "1.1", "creator": f"Move {__version__}"})
    root.set("xmlns", GPX_NAMESPACE)  # plain tags with the default namespace, as devices expect
    root.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
    root.set("xsi:schemaLocation", SCHEMA_LOCATION)
    add_text(ElementTree.SubElement(root, "metadata"), "name", name)
    for waypoint in waypoints:
        add_waypoint(root, waypoint)
    for track in tracks:
        add_track(root, track)
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
