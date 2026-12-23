"""GeoJSON lines from PostGIS as [lat, lon] pairs, the order Leaflet wants."""

import json


def lat_lon_line(coordinates: list[list[float]]) -> list[list[float]]:
    """GeoJSON positions (longitude first) as [lat, lon] pairs, without elevation."""
    return [[lat, lon] for lon, lat, *_elevation in coordinates]


def lat_lon_pairs(geojson: str) -> list[list[float]]:
    """The coordinates of a GeoJSON line as [lat, lon] pairs (without elevation), for Leaflet."""
    return lat_lon_line(json.loads(geojson)["coordinates"])


def lat_lon_lines(geojson: str) -> list[list[list[float]]]:
    """The lines of a GeoJSON multi-line, each as [lat, lon] pairs."""
    return [lat_lon_line(line) for line in json.loads(geojson)["coordinates"]]
