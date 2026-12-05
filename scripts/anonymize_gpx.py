"""Turn a real GPX file into an anonymous test fixture.

Usage:
    python scripts/anonymize_gpx.py <input.gpx> <output.gpx> [--max-points 60]

What it does, so the fixture cannot reveal where or when someone exercised:
- keeps only the first ``--max-points`` track points;
- moves the track so it starts at a fixed spot in the North Sea (``ANCHOR_LAT``/``ANCHOR_LON``),
  at a latitude close to the Netherlands so distances stay realistic;
- moves all times so the track starts at ``ANCHOR_TIME``;
- replaces names and the author with neutral text.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

GPX_NAMESPACE = "http://www.topografix.com/GPX/1/1"
EXTENSION_NAMESPACES = {
    "gpxtpx": "http://www.garmin.com/xmlschemas/TrackPointExtension/v1",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}
NS = {"gpx": GPX_NAMESPACE}
ANCHOR_LAT = 52.0
ANCHOR_LON = 3.0
ANCHOR_TIME = datetime.fromisoformat("2024-01-01T08:00:00+00:00")
NEUTRAL_NAME = "anonymous"
DEFAULT_MAX_POINTS = 60
COORDINATE_DECIMALS = 6


def register_namespaces() -> None:
    """Make ElementTree write the usual GPX prefixes instead of ns0, ns1, ..."""
    ElementTree.register_namespace("", GPX_NAMESPACE)
    for prefix, uri in EXTENSION_NAMESPACES.items():
        ElementTree.register_namespace(prefix, uri)


def keep_first_points(root: ElementTree.Element, max_points: int) -> list[ElementTree.Element]:
    """Remove every track point after the first ``max_points`` and return the ones kept."""
    kept: list[ElementTree.Element] = []
    for segment in root.iterfind(".//gpx:trkseg", NS):
        for point in list(segment.findall("gpx:trkpt", NS)):
            if len(kept) < max_points:
                kept.append(point)
            else:
                segment.remove(point)
    return kept


def shift_coordinates(points: list[ElementTree.Element]) -> None:
    """Move all points by the same offset so the first point lands on the anchor."""
    lat_offset = ANCHOR_LAT - float(points[0].get("lat"))
    lon_offset = ANCHOR_LON - float(points[0].get("lon"))
    for point in points:
        new_lat = float(point.get("lat")) + lat_offset
        new_lon = float(point.get("lon")) + lon_offset
        point.set("lat", f"{new_lat:.{COORDINATE_DECIMALS}f}")
        point.set("lon", f"{new_lon:.{COORDINATE_DECIMALS}f}")


def parse_gpx_time(text: str) -> datetime:
    """Parse a GPX timestamp such as 2026-12-05T08:55:20Z."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def shift_times(root: ElementTree.Element) -> None:
    """Move every timestamp by the same offset so the track starts at the anchor time."""
    time_elements = root.findall(".//gpx:time", NS)
    if not time_elements:
        return
    offset: timedelta = ANCHOR_TIME - parse_gpx_time(time_elements[0].text)
    for element in time_elements:
        new_time = parse_gpx_time(element.text) + offset
        element.text = new_time.strftime("%Y-%m-%dT%H:%M:%SZ")


def neutralize_names(root: ElementTree.Element) -> None:
    """Replace every name and description, including the author's name."""
    for tag in ("name", "desc"):
        for element in root.iterfind(f".//gpx:{tag}", NS):
            element.text = NEUTRAL_NAME if tag == "name" else ""


def anonymize(input_path: Path, output_path: Path, max_points: int) -> None:
    """Read a GPX file, anonymize it and write the result."""
    register_namespaces()
    tree = ElementTree.parse(input_path)
    root = tree.getroot()
    points = keep_first_points(root, max_points)
    if not points:
        raise SystemExit(f"No track points in {input_path}")
    shift_coordinates(points)
    shift_times(root)
    neutralize_names(root)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(output_path, encoding="UTF-8", xml_declaration=True)


def parse_arguments() -> argparse.Namespace:
    """Read the command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--max-points", type=int, default=DEFAULT_MAX_POINTS)
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_arguments()
    anonymize(arguments.input, arguments.output, arguments.max_points)
