"""Reading GPX files, elevation change with hysteresis, and waypoint categories."""

import pytest

from move.analysis.elevation import elevation_change
from move.planning.categories import category_from_symbol
from move.planning.gpx import GpxError, GpxPoint, parse_gpx
from tests.gpx_helpers import DAY_ONE, TWO_DAYS, gpx_file, track_xml


def test_every_track_is_a_day_with_its_points_and_waypoints() -> None:
    parsed = parse_gpx(TWO_DAYS, "reis")
    assert [track.name for track in parsed.tracks] == ["Dag 1", "Dag 2"]
    assert parsed.tracks[0].points[1] == GpxPoint(50.0, 4.01, 20.0)
    waypoint = parsed.waypoints[0]
    assert (waypoint.name, waypoint.description, waypoint.symbol) == (
        "Kampeerplek",
        "Bij het meer",
        "Campground",
    )


def test_segments_of_one_track_are_joined_and_routes_count_as_days() -> None:
    first, second = '<trkpt lat="1" lon="1"/>', '<trkpt lat="1" lon="2"/>'
    segments = f"<trk><trkseg>{first}</trkseg><trkseg>{second}</trkseg></trk>"
    route = '<rte><rtept lat="2" lon="1"/><rtept lat="2" lon="2"/></rte>'
    parsed = parse_gpx(gpx_file(segments, route), "tocht")
    assert [track.name for track in parsed.tracks] == ["tocht (1)", "tocht (2)"]
    assert [len(track.points) for track in parsed.tracks] == [2, 2]


def test_single_unnamed_track_gets_the_file_name_and_a_one_point_track_is_skipped() -> None:
    unnamed = track_xml("", DAY_ONE).replace("<name></name>", "")
    assert parse_gpx(gpx_file(unnamed), "dag3").tracks[0].name == "dag3"
    assert parse_gpx(gpx_file(track_xml("kort", DAY_ONE[:1])), "x").tracks == []


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not xml", "geen geldig GPX"),
        (b"<kml></kml>", "geen GPX-bestand"),
        (gpx_file('<wpt lat="91" lon="0"/>'), "buiten de aarde"),
        (gpx_file('<wpt lat="x" lon="0"/>'), "geldige coördinaten"),
    ],
)
def test_bad_files_are_refused_with_a_dutch_message(content: bytes, message: str) -> None:
    with pytest.raises(GpxError, match=message):
        parse_gpx(content, "x")


def test_steady_climb_counts_every_metre() -> None:
    # 0 -> 12 m in steps of 1 m: the first 5 m turn the direction, then every new high counts.
    change = elevation_change([float(metres) for metres in range(13)])
    assert (change.ascent_m, change.descent_m) == (12.0, 0.0)


def test_wiggles_below_five_metres_are_ignored() -> None:
    # Up to 20, a 3 m dip (ignored), up to 25, down to 10 (15 m), up 4 (ignored).
    change = elevation_change([0.0, 20.0, 17.0, 25.0, 10.0, 14.0])
    assert (change.ascent_m, change.descent_m) == (25.0, 15.0)


def test_no_elevation_change_without_two_values() -> None:
    assert elevation_change([3.0]) is None


def test_gpx_symbols_map_to_categories() -> None:
    assert category_from_symbol("Campground") == "camping"
    assert category_from_symbol("Lodging") == "lodging"
    assert category_from_symbol("Shopping Center") == "supermarket"
    assert category_from_symbol("Flag, Blue") == "other"


@pytest.mark.parametrize("elevation", ["nan", "inf", "-inf", "12000", "-800"])
def test_impossible_elevations_are_dropped_but_the_point_is_kept(elevation: str) -> None:
    points = [(50.0, 4.0, elevation), (50.0, 4.01, 20.0)]
    track = parse_gpx(gpx_file(track_xml("dag", points)), "x").tracks[0]
    assert [point.elevation_m for point in track.points] == [None, 20.0]
