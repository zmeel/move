"""Inspiration routes in the database: importing GPX files and finding those near a plan."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.inspiration import (
    hide_from_plan,
    own_inspirations,
    plan_inspiration_lines,
    show_in_plan,
)
from move.db.queries.inspiration_nearby import NEARBY_M, inspiration_choices
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_waypoints import waypoint_rows
from move.db.queries.plans import create_plan
from move.planning.import_gpx import import_files
from move.planning.import_inspiration import import_inspirations
from tests.gpx_helpers import TWO_DAYS
from tests.inspiration_helpers import FAR_FILE, NEAR_FILE, WAYPOINT
from tests.user_helpers import new_user

pytestmark = pytest.mark.integration
# 0.5 degrees of latitude at latitude 50 is 55.6 km on the ellipsoid.
NORTH_ROUTE_M = 55_600.0


def plan_with_days(session: Session) -> int:
    """A plan of the admin with the two synthetic days."""
    plan_id = create_plan(session, "Ardennen", None).id
    import_files(session, plan_id, [("reis.gpx", TWO_DAYS)], "admin")
    return plan_id


def test_every_track_becomes_a_route_and_a_refused_file_gives_a_message(session: Session) -> None:
    empty = ("punt.gpx", f"<gpx>{WAYPOINT}</gpx>".encode())
    result = import_inspirations(session, [NEAR_FILE, FAR_FILE, empty, ("x.gpx", b"x")], None)
    assert result.routes == 2
    assert result.errors == [
        "punt.gpx: Het bestand bevat geen route.",
        "x.gpx: Dit is geen geldig GPX-bestand.",
    ]
    rows = {row.name: row for row in own_inspirations(session, None)}
    assert rows["Naar het noorden"].distance_m == pytest.approx(NORTH_ROUTE_M, rel=0.01)
    assert rows["Naar het noorden"].ascent_m == pytest.approx(50.0)
    assert rows["Ver weg"].ascent_m is None


def test_the_part_near_the_days_is_measured(session: Session) -> None:
    plan_id = plan_with_days(session)
    import_inspirations(session, [NEAR_FILE, FAR_FILE], None)
    near, far = inspiration_choices(session, plan_id, None)
    assert (near.name, near.is_shown) == ("Naar het noorden", False)
    # 10 km from day 1 and a little further along day 2, which ends 1.1 km to the north.
    assert NEARBY_M < near.nearby_m < NEARBY_M + 1_500.0
    assert (far.name, far.nearby_m) == ("Ver weg", 0.0)
    day_one = day_rows(session, plan_id)[0].id
    of_day_one = inspiration_choices(session, plan_id, None, day_one)[0]
    assert of_day_one.nearby_m == pytest.approx(NEARBY_M, abs=300.0)


def test_without_days_nothing_is_near(session: Session) -> None:
    plan_id = create_plan(session, "Leeg", None).id
    import_inspirations(session, [NEAR_FILE], None)
    assert [choice.nearby_m for choice in inspiration_choices(session, plan_id, None)] == [0.0]


def test_someone_else_sees_only_what_the_plan_shows(session: Session) -> None:
    plan_id, friend = plan_with_days(session), new_user(session, "maatje")
    import_inspirations(session, [NEAR_FILE, FAR_FILE], None)
    assert inspiration_choices(session, plan_id, friend.id) == []
    near_id = inspiration_choices(session, plan_id, None)[0].id
    show_in_plan(session, plan_id, near_id)
    show_in_plan(session, plan_id, near_id)  # twice is once
    shown = inspiration_choices(session, plan_id, friend.id)
    assert [(choice.id, choice.is_shown) for choice in shown] == [(near_id, True)]
    lines = plan_inspiration_lines(session, plan_id, 0.0001)
    assert [line[:3] for line in lines] == [(near_id, "Naar het noorden", None)]
    hide_from_plan(session, plan_id, near_id)
    assert plan_inspiration_lines(session, plan_id, 0.0001) == []


def test_an_inspiration_route_is_not_part_of_the_plan(session: Session) -> None:
    plan_id = plan_with_days(session)
    import_inspirations(session, [NEAR_FILE], None)
    show_in_plan(session, plan_id, own_inspirations(session, None)[0].id)
    assert [day.name for day in day_rows(session, plan_id)] == ["Dag 1", "Dag 2"]
    assert [point.name for point in waypoint_rows(session, plan_id)] == ["Kampeerplek"]
