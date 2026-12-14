"""GeoJSON lines from PostGIS as [lat, lon] pairs, the order Leaflet wants."""

import json


def lat_lon_pairs(geojson: str) -> list[list[float]]:
    """The coordinates of a GeoJSON line as [lat, lon] pairs (without elevation), for Leaflet."""
    return [[lat, lon] for lon, lat, *_elevation in json.loads(geojson)["coordinates"]]
