"""Synthetic GPX files for the planning tests (made-up coordinates, no real routes)."""

GPX_HEADER = '<?xml version="1.0"?>\n<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'


def track_xml(name: str, points: list[tuple[float, float, float | None]]) -> str:
    """A <trk> with one segment."""
    rows = "".join(
        f'<trkpt lat="{lat}" lon="{lon}">'
        + (f"<ele>{ele}</ele>" if ele is not None else "")
        + "</trkpt>"
        for lat, lon, ele in points
    )
    return f"<trk><name>{name}</name><trkseg>{rows}</trkseg></trk>"


def gpx_file(*parts: str) -> bytes:
    """A complete GPX document from tracks, routes and waypoints."""
    return (GPX_HEADER + "".join(parts) + "</gpx>").encode()


DAY_ONE = [(50.0, 4.0, 10.0), (50.0, 4.01, 20.0), (50.0, 4.02, 12.0)]
DAY_TWO = [(50.0, 4.02, 12.0), (50.01, 4.02, 30.0)]
TWO_DAYS = gpx_file(
    track_xml("Dag 1", DAY_ONE),
    track_xml("Dag 2", DAY_TWO),
    '<wpt lat="50.005" lon="4.015"><name>Kampeerplek</name><sym>Campground</sym>'
    "<desc>Bij het meer</desc></wpt>",
)
