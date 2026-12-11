"""Plans in the database: visibility, sharing, notes without lost updates, GPX import."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from move.db.queries.notes import NotesEdit, save_notes
from move.db.queries.plan_days import day_lines, day_rows, move_day, plan_day
from move.db.queries.plan_overview import overview_lines, plan_sizes
from move.db.queries.plan_profile import profile_points
from move.db.queries.plan_waypoints import waypoint_rows
from move.db.queries.plans import (
    create_plan,
    set_sharing,
    visible_plan,
    visible_plans,
)
from move.db.queries.users import delete_user
from move.planning.import_gpx import import_files, natural_key
from tests.gpx_helpers import DAY_TWO, TWO_DAYS, gpx_file, track_xml
from tests.user_helpers import new_user

pytestmark = pytest.mark.integration
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_plan_is_visible_to_owner_and_chosen_people_only(session: Session) -> None:
    owner, friend, other = (new_user(session, name) for name in ("eigenaar", "vriend", "ander"))
    plan = create_plan(session, "Vakantie", owner.id)
    assert [p.id for p in visible_plans(session, owner.id)] == [plan.id]
    assert visible_plan(session, plan.id, friend.id) is None
    assert visible_plan(session, plan.id, None) is None  # the admin is not told automatically
    set_sharing(session, plan, {friend.id, owner.id}, with_admin=True)
    assert visible_plan(session, plan.id, friend.id) is plan
    assert visible_plan(session, plan.id, None) is plan
    assert visible_plan(session, plan.id, other.id) is None


def test_plan_of_a_deleted_user_goes_to_the_admin(session: Session) -> None:
    owner = new_user(session, "vertrekt")
    plan = create_plan(session, "Weekend", owner.id)
    delete_user(session, owner)
    session.expire_all()
    assert visible_plan(session, plan.id, None).owner_user_id is None


def test_notes_are_not_overwritten_after_someone_else_saved(session: Session) -> None:
    plan = create_plan(session, "Notities", None)
    assert save_notes(session, plan, NotesEdit("Tent mee", 0, "admin", NOW))
    assert not save_notes(session, plan, NotesEdit("Geen tent", 0, "vriend", NOW))
    assert (plan.notes, plan.notes_version, plan.notes_updated_by) == ("Tent mee", 1, "admin")
    assert save_notes(session, plan, NotesEdit("Tent mee, geen kachel", 1, "vriend", NOW))
    assert plan.notes_version == 2


def test_gpx_tracks_become_days_with_distance_and_climbing(session: Session) -> None:
    plan = create_plan(session, "Fietstocht", None)
    result = import_files(session, plan.id, [("reis.gpx", TWO_DAYS)], "admin")
    assert (result.days, result.waypoints, result.errors) == (2, 1, [])
    first, second = day_rows(session, plan.id)
    assert (first.name, first.position, second.name) == ("Dag 1", 1, "Dag 2")
    # 0.02 degree of longitude at 50 degrees north: about 1431 m on the ellipsoid.
    assert first.distance_m == pytest.approx(1431, abs=5)
    assert (first.ascent_m, first.descent_m) == (10.0, 8.0)
    waypoint = waypoint_rows(session, plan.id)[0]
    assert (waypoint.category, waypoint.name, waypoint.note) == (
        "camping",
        "Kampeerplek",
        "Bij het meer",
    )
    assert len(day_lines(session, plan.id, 0.00001)) == 2


def test_separate_files_are_added_in_natural_order_and_bad_ones_reported(session) -> None:
    plan = create_plan(session, "Losse dagen", None)
    uploads = [("dag 10.gpx", gpx_file(track_xml("Tien", DAY_TWO))), ("dag 2.gpx", TWO_DAYS)]
    uploads.append(("kapot.gpx", b"niet goed"))
    result = import_files(session, plan.id, uploads, "admin")
    assert [day.name for day in day_rows(session, plan.id)] == ["Dag 1", "Dag 2", "Tien"]
    assert result.errors == ["kapot.gpx: Dit is geen geldig GPX-bestand."]
    assert natural_key("dag 2") < natural_key("dag 10")
    assert sorted(["dag².gpx", "dag 1.gpx"], key=natural_key) == ["dag 1.gpx", "dag².gpx"]


def test_same_waypoint_is_not_added_twice_and_days_can_be_reordered(session) -> None:
    plan = create_plan(session, "Twee keer", None)
    import_files(session, plan.id, [("a.gpx", TWO_DAYS), ("b.gpx", TWO_DAYS)], "admin")
    assert len(waypoint_rows(session, plan.id)) == 1
    days = day_rows(session, plan.id)
    move_day(session, plan_day(session, plan.id, days[1].id), -1)
    move_day(session, plan_day(session, plan.id, days[0].id), -5)  # beyond the start: nothing
    assert [day.name for day in day_rows(session, plan.id)][:2] == ["Dag 2", "Dag 1"]


def test_profile_points_measure_the_distance_from_the_start_of_each_day(session) -> None:
    plan = create_plan(session, "Profiel", None)
    import_files(session, plan.id, [("reis.gpx", TWO_DAYS)], "admin")
    first_day = profile_points(session, plan.id)[:3]
    assert [point.elevation_m for point in first_day] == [10.0, 20.0, 12.0]
    # Steps of 0.01 degree of longitude at 50 degrees north: about 716 m each.
    assert [round(point.distance_m, -1) for point in first_day] == [0, 720, 1430]
    assert (first_day[1].lat, first_day[1].lon) == (50.0, 4.01)


def test_overview_has_the_size_and_lines_of_each_plan(session) -> None:
    plan, empty = create_plan(session, "Twee dagen", None), create_plan(session, "Leeg", None)
    import_files(session, plan.id, [("reis.gpx", TWO_DAYS)], "admin")
    sizes = plan_sizes(session, [plan.id, empty.id])
    assert list(sizes) == [plan.id]
    assert sizes[plan.id].day_count == 2
    assert sizes[plan.id].ascent_m == 10.0 + 18.0
    assert [plan_id for plan_id, _ in overview_lines(session, [plan.id], 0.0002)] == [plan.id] * 2


def test_distance_is_measured_over_the_ground_without_the_climbing(session) -> None:
    plan = create_plan(session, "Steil", None)
    # 0.01 degree of latitude is about 1112 m; a 1000 m climb would make the 3D line ~1496 m.
    steep = gpx_file(track_xml("Muur", [(50.0, 4.0, 0.0), (50.01, 4.0, 1000.0)]))
    import_files(session, plan.id, [("steil.gpx", steep)], "admin")
    assert day_rows(session, plan.id)[0].distance_m == pytest.approx(1112, abs=2)
    assert plan_sizes(session, [plan.id])[plan.id].distance_m == pytest.approx(1112, abs=2)


def test_two_days_of_a_plan_cannot_share_a_position(session) -> None:
    plan = create_plan(session, "Uniek", None)
    import_files(session, plan.id, [("a.gpx", TWO_DAYS)], "admin")
    first, second = day_rows(session, plan.id)
    moved = plan_day(session, plan.id, second.id)
    move_day(session, moved, -1)
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))  # a swap ends unique
    plan_day(session, plan.id, first.id).position = moved.position
    with pytest.raises(IntegrityError), session.begin_nested():
        session.flush()
        session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
