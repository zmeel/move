"""Synthetic inspiration routes: one that starts on the days of TWO_DAYS and leaves them to the
north, and one far away."""

from tests.gpx_helpers import gpx_file, track_xml

# The days of TWO_DAYS lie around latitude 50.0-50.01, longitude 4.0-4.02.
LEAVING_NORTH = track_xml("Naar het noorden", [(50.0, 4.0, 10.0), (50.5, 4.0, 60.0)])
FAR_AWAY = track_xml("Ver weg", [(52.0, 6.0, None), (52.1, 6.0, None)])
WAYPOINT = '<wpt lat="50.0" lon="4.0"><name>Cafe</name></wpt>'
NEAR_FILE = ("noord.gpx", gpx_file(LEAVING_NORTH, WAYPOINT))
FAR_FILE = ("ver.gpx", gpx_file(FAR_AWAY))
