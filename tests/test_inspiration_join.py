"""Joining the stages of a long inspiration route, at the upload and afterwards."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.inspiration import (
    InspirationRow,
    own_inspiration,
    own_inspiration_lines,
    own_inspirations,
    plan_inspiration_lines,
    show_in_plan,
)
from move.db.queries.inspiration_join import join_upload, joinable_uploads
from move.db.queries.inspiration_nearby import inspiration_choices
from move.db.queries.inspiration_profile import inspiration_profile_points
from move.db.queries.plans import create_plan
from move.planning.import_gpx import import_files
from move.planning.import_inspiration import Joining, JoinMode, import_inspirations
from move.web.api.geojson_lines import lat_lon_lines
from tests.gpx_helpers import TWO_DAYS
from tests.inspiration_helpers import FAR_FILE, LONG_FILE, NEAR_FILE, STAGE_LINES, STAGES_M
from tests.user_helpers import new_user

pytestmark = pytest.mark.integration
SEPARATE = Joining(JoinMode.SEPARATE)


def assert_long_route(session: Session, row: InspirationRow) -> None:
    """The three stages in order, with the gap left out of distance, climbing and line."""
    assert (row.name, row.part_count) == ("langpad", 3)
    assert row.distance_m == pytest.approx(STAGES_M, rel=0.002)
    assert row.ascent_m == pytest.approx(50.0 + 30.0)  # not the 40 m between stage 1 and 2
    lines = dict(own_inspiration_lines(session, None, 0.00005))
    assert lat_lon_lines(lines[row.id]) == STAGE_LINES


def test_the_tracks_of_a_file_become_one_route(session: Session) -> None:
    result = import_inspirations(session, [LONG_FILE, NEAR_FILE], None)
    assert (result.routes, result.tracks) == (2, 4)
    rows = {row.name: row for row in own_inspirations(session, None)}
    assert_long_route(session, rows["langpad"])
    assert rows["Naar het noorden"].part_count == 1  # a single track keeps its own name


def test_all_files_become_one_route_with_the_name_given(session: Session) -> None:
    files = [LONG_FILE, NEAR_FILE, FAR_FILE]
    import_inspirations(session, files, None, Joining(JoinMode.ALL, "Dwars door alles"))
    import_inspirations(session, files, None, Joining(JoinMode.ALL))
    unnamed, named = own_inspirations(session, None)
    assert (named.name, named.part_count) == ("Dwars door alles", 5)
    assert named.source_file == "langpad.gpx en 2 andere"
    assert unnamed.name == "langpad"


def test_the_profile_skips_the_gap_and_a_stage_without_elevations(session: Session) -> None:
    import_inspirations(session, [LONG_FILE], None)
    (row,) = own_inspirations(session, None)
    points = inspiration_profile_points(session, row.id)
    stage_m = STAGES_M / 3
    expected_m = [0.0, stage_m, stage_m, 2 * stage_m]
    assert [point.distance_m for point in points] == pytest.approx(expected_m, rel=0.002)
    assert [point.elevation_m for point in points] == [10.0, 60.0, 100.0, 130.0]


def test_the_gap_is_not_near_a_plan(session: Session) -> None:
    """A plan of two days around latitude 50: only stage 1 comes within 10 km."""
    plan_id = create_plan(session, "Ardennen", None).id
    import_files(session, plan_id, [("reis.gpx", TWO_DAYS)], "admin")
    import_inspirations(session, [LONG_FILE], None)
    (choice,) = inspiration_choices(session, plan_id, None)
    assert choice.part_count == 3
    # Day 2 ends at 50.01, 1.4 km to the east: all but the last few metres of stage 1.
    assert choice.nearby_m == pytest.approx(STAGES_M / 3, rel=0.03)


def test_routes_of_one_upload_are_joined_and_plans_keep_showing_them(session: Session) -> None:
    import_inspirations(session, [LONG_FILE, NEAR_FILE], None, SEPARATE)
    plan_id = create_plan(session, "Ardennen", None).id
    stages = [row for row in own_inspirations(session, None) if row.name.startswith("Etappe")]
    for row in stages[:2]:
        show_in_plan(session, plan_id, row.id)
    (upload,) = joinable_uploads(session, None)
    assert (upload.source_file, upload.route_count) == ("langpad.gpx", 3)
    route = own_inspiration(session, stages[0].id, None)
    kept_id, count = join_upload(session, route, "langpad")
    assert (kept_id, count) == (min(row.id for row in stages), 3)
    rows = {row.id: row for row in own_inspirations(session, None)}
    assert len(rows) == 2 and rows[kept_id].plan_count == 1
    assert_long_route(session, rows[kept_id])
    assert [line[0] for line in plan_inspiration_lines(session, plan_id, 0.0001)] == [kept_id]
    assert joinable_uploads(session, None) == []


def test_only_routes_of_the_same_owner_are_joined(session: Session) -> None:
    """Both uploads have the same file name, and here the same moment (one transaction)."""
    friend = new_user(session, "maatje")
    import_inspirations(session, [LONG_FILE], None, SEPARATE)
    import_inspirations(session, [LONG_FILE], friend.id, SEPARATE)
    own = own_inspiration(session, own_inspirations(session, None)[0].id, None)
    assert join_upload(session, own, "langpad")[1] == 3
    assert len(own_inspirations(session, friend.id)) == 3


def test_a_single_link_and_a_route_on_its_own_stay(session: Session) -> None:
    import_inspirations(session, [LONG_FILE, NEAR_FILE], None, SEPARATE)
    rows = {row.name: row.id for row in own_inspirations(session, None)}
    stage = own_inspiration(session, rows["Etappe 2"], None)
    stage.source_url, stage.note = "https://example.org/pad", "Mooi stuk"
    session.flush()
    single = own_inspiration(session, rows["Naar het noorden"], None)
    assert join_upload(session, single, "noord") == (rows["Naar het noorden"], 1)
    kept_id, _count = join_upload(session, stage, "langpad")
    joined = {row.id: row for row in own_inspirations(session, None)}[kept_id]
    assert (joined.source_url, joined.note) == ("https://example.org/pad", "")
