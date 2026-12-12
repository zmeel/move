"""Surface classes from OpenStreetMap tags, and stretches of one surface along a route."""

from move.planning.surfaces import (
    UNKNOWN,
    SurfaceStretch,
    WaySurface,
    classify_way,
    smooth_pieces,
    stretches_of,
)

ASPHALT = WaySurface("paved", "asphalt")
GRAVEL = WaySurface("gravel", "gravel")


def test_the_surface_tag_decides_first() -> None:
    assert classify_way({"highway": "track", "surface": "fine_gravel"}) == WaySurface(
        "gravel", "fine_gravel"
    )
    assert classify_way({"surface": "Paving_stones"}) == WaySurface("sett", "paving_stones")
    assert classify_way({"surface": "compacted;gravel"}) == WaySurface("gravel", "compacted")
    assert classify_way({"surface": "dirt", "tracktype": "grade1"}) == WaySurface("unpaved", "dirt")


def test_without_a_surface_tag_tracktype_and_road_kind_estimate_it() -> None:
    assert classify_way({"highway": "track", "tracktype": "grade1"}) == WaySurface("paved", None)
    assert classify_way({"highway": "track", "tracktype": "grade4"}) == WaySurface("unpaved", None)
    assert classify_way({"highway": "tertiary"}) == WaySurface("paved", None)
    assert classify_way({"highway": "residential"}) == WaySurface("paved", None)
    assert classify_way({"highway": "unclassified"}) == WaySurface("paved", None)  # country lanes


def test_unknown_tags_and_unsure_road_kinds_stay_unknown() -> None:
    assert classify_way({"highway": "track"}) == UNKNOWN
    assert classify_way({"highway": "cycleway"}) == UNKNOWN
    assert classify_way({"highway": "path", "surface": "stepping_stones"}) == UNKNOWN


def test_a_single_piece_at_a_crossing_takes_the_surface_around_it() -> None:
    pieces = [GRAVEL, ASPHALT, GRAVEL, GRAVEL, ASPHALT, ASPHALT]
    assert smooth_pieces(pieces) == [GRAVEL, GRAVEL, GRAVEL, GRAVEL, ASPHALT, ASPHALT]
    assert smooth_pieces([ASPHALT]) == [ASPHALT]


def test_pieces_in_a_row_become_stretches_of_the_route() -> None:
    pieces = [ASPHALT, ASPHALT, GRAVEL, UNKNOWN]
    assert stretches_of(pieces) == [
        SurfaceStretch(0.0, 0.5, "paved", "asphalt"),
        SurfaceStretch(0.5, 0.75, "gravel", "gravel"),
        SurfaceStretch(0.75, 1.0, "unknown", None),
    ]
    assert stretches_of([]) == []
