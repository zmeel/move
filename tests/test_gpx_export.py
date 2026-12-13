"""Writing a plan as GPX: read back by Move's own reader, it gives the same days and waypoints."""

from move.planning.categories import CATEGORY_LABELS, category_from_symbol
from move.planning.gpx import GpxPoint, GpxTrack, parse_gpx
from move.planning.gpx_export import ExportWaypoint, gpx_document
from move.web.routes.plan_gpx import ascii_file_name, readable_file_name

DAY = GpxTrack("1. Naar de kust", [GpxPoint(52.0, 4.5, 1.25), GpxPoint(52.01, 4.51, 3.0)])
FLAT = GpxTrack("2. Terug", [GpxPoint(52.01, 4.51), GpxPoint(52.0, 4.5)])
CAMPING = ExportWaypoint(
    "Duin & Zee <camping>", GpxPoint(52.005, 4.505), "Bel vóór 18 uur", "camping"
)


def test_days_and_waypoints_come_back_when_read_again() -> None:
    parsed = parse_gpx(gpx_document("Kusttocht", [DAY, FLAT], [CAMPING]), "kusttocht")
    assert [track.name for track in parsed.tracks] == ["1. Naar de kust", "2. Terug"]
    assert parsed.tracks[0].points == [GpxPoint(52.0, 4.5, 1.2), GpxPoint(52.01, 4.51, 3.0)]
    assert parsed.tracks[1].points[0].elevation_m is None  # no elevations: no <ele>
    [camping] = parsed.waypoints
    assert (camping.name, camping.description, camping.symbol) == (
        "Duin & Zee <camping>", "Bel vóór 18 uur", "Campground"
    )  # fmt: skip


def test_the_file_is_gpx_1_1_with_a_name() -> None:
    document = gpx_document("Kusttocht", [DAY], []).decode()
    assert document.startswith("<?xml version='1.0' encoding='utf-8'?>")
    assert 'xmlns="http://www.topografix.com/GPX/1/1"' in document and 'version="1.1"' in document
    assert "<metadata>\n    <name>Kusttocht</name>" in document


def test_every_category_comes_back_from_its_symbol() -> None:
    for category in CATEGORY_LABELS:
        waypoint = ExportWaypoint("Plek", GpxPoint(52.0, 4.5), "", category)
        [read] = parse_gpx(gpx_document("x", [], [waypoint]), "x").waypoints
        assert category_from_symbol(read.symbol) == category


def test_file_names_are_plain() -> None:
    assert ascii_file_name("Eifel – 2. Daun") == "Eifel-2-Daun"
    assert ascii_file_name("Côte d'Azur") == "Cote-d-Azur"
    assert ascii_file_name("–––") == "planning"


def test_readable_names_lose_what_a_file_name_cannot_have() -> None:
    assert readable_file_name("Eifel – 1. Dag 1: naar Daun") == "Eifel – 1. Dag 1 naar Daun"
    assert readable_file_name('a/b\\c*?"<>|') == "a b c"
    assert readable_file_name("...") == "planning"
