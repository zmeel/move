"""Splitting a day where its route was clicked and joining it with the next one, in PostGIS."""

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDay
from move.db.queries.plan_day_workouts import day_links, save_links
from move.db.queries.plan_days import day_rows, plan_day
from move.db.queries.plan_waypoints import add_waypoint, delete_waypoints, waypoint_rows
from move.db.queries.plans import create_plan
from move.planning.day_edits import DayEditError, join_with_next, split_day
from move.planning.day_workouts import ADDED, HIDDEN, DayLink
from move.planning.import_gpx import import_files
from tests.archive_helpers import JOINING, SPLITTING
from tests.geo_helpers import add_route_workout, east_line, new_account
from tests.gpx_helpers import TWO_DAYS

pytestmark = pytest.mark.integration
MIDDLE_OF_DAY_ONE = (50.0, 4.01)  # the second of its three points, at 20 m


def two_day_plan(session: Session) -> Plan:
    """A plan with 'Dag 1' (10 -> 20 -> 12 m, about 1431 m long) and 'Dag 2'."""
    plan = create_plan(session, "Splitsen", None)
    import_files(session, plan.id, [("reis.gpx", TWO_DAYS)], "admin")
    return plan


def first_day(session: Session, plan: Plan):
    """The PlanDay in first position."""
    return plan_day(session, plan.id, day_rows(session, plan.id)[0].id)


def test_split_gives_each_part_its_own_distance_and_climbing(session: Session) -> None:
    plan = two_day_plan(session)
    split_day(session, first_day(session, plan), MIDDLE_OF_DAY_ONE, SPLITTING)
    first, second, third = day_rows(session, plan.id)
    assert [first.name, second.name, third.name] == ["Dag 1 (deel 1)", "Dag 1 (deel 2)", "Dag 2"]
    # Half of 0.02 degree of longitude at 50 degrees north: about 716 m each.
    assert first.distance_m == pytest.approx(716, abs=3)
    assert second.distance_m == pytest.approx(716, abs=3)
    assert (first.ascent_m, first.descent_m) == (10.0, 0.0)  # 10 -> 20 m
    assert (second.ascent_m, second.descent_m) == (0.0, 8.0)  # 20 -> 12 m


def test_joining_the_parts_gives_back_the_original_day(session: Session) -> None:
    plan = two_day_plan(session)
    split_day(session, first_day(session, plan), MIDDLE_OF_DAY_ONE, SPLITTING)
    join_with_next(session, first_day(session, plan), JOINING)
    first, second = day_rows(session, plan.id)
    assert (first.name, second.name) == ("Dag 1", "Dag 2")
    assert first.distance_m == pytest.approx(1431, abs=5)
    assert (first.ascent_m, first.descent_m) == (10.0, 8.0)


def test_split_refuses_clicks_beside_the_route_or_at_its_ends(session: Session) -> None:
    plan = two_day_plan(session)
    day = first_day(session, plan)
    with pytest.raises(DayEditError, match="Klik op de route"):
        split_day(session, day, (50.1, 4.01), SPLITTING)  # about 11 km north of it
    with pytest.raises(DayEditError, match="100 m"):
        split_day(session, day, (50.0, 4.0005), SPLITTING)  # about 36 m after the start
    last = plan_day(session, plan.id, day_rows(session, plan.id)[-1].id)
    with pytest.raises(DayEditError, match="laatste dag"):
        join_with_next(session, last, JOINING)


def test_join_without_elevations_adds_up_the_known_climbing(session: Session) -> None:
    plan = two_day_plan(session)
    first = first_day(session, plan)
    first.has_elevation = False  # a day imported before elevations were kept per point
    join_with_next(session, first, JOINING)
    assert (first.ascent_m, first.descent_m) == (10.0 + 18.0, 8.0 + 0.0)
    assert not first.has_elevation


def test_selected_waypoints_are_deleted_only_from_their_own_plan(session: Session) -> None:
    plan, other = two_day_plan(session), create_plan(session, "Ander", None)
    values = {"category": "water", "name": "Kraan", "note": "", "lat": 50.0, "lon": 4.0}
    elsewhere = add_waypoint(session, other.id, values, "admin")
    own = [point.id for point in waypoint_rows(session, plan.id)]
    assert delete_waypoints(session, plan.id, {*own, elsewhere.id}) == 1
    assert waypoint_rows(session, plan.id) == []
    assert len(waypoint_rows(session, other.id)) == 1


def test_joining_keeps_the_workouts_chosen_for_the_second_day(session: Session) -> None:
    plan = two_day_plan(session)
    first, second = day_rows(session, plan.id)
    account_id = new_account(session)
    added, hidden = (add_route_workout(session, account_id, east_line(100), n) for n in (1, 2))
    save_links(session, second.id, {added}, ADDED, "admin")
    save_links(session, second.id, {hidden}, HIDDEN, "admin")
    save_links(session, first.id, {hidden}, ADDED, "admin")  # the first day's choice stays
    join_with_next(session, first_day(session, plan), JOINING)
    session.flush()
    links = set(day_links(session, plan.id, None))
    assert links == {DayLink(first.id, added, ADDED), DayLink(first.id, hidden, ADDED)}


def east_of(start_lon: float, end_lon: float, lat: float = 50.0) -> str:
    """WKT of a workout going east along latitude `lat` (day one runs along 50.0)."""
    return f"SRID=4326;LINESTRING({start_lon} {lat}, {end_lon} {lat})"


SPLIT_ROUTES = {
    "first": east_of(4.001, 4.008),
    "second": east_of(4.012, 4.019),
    "beside_second": east_of(4.013, 4.019, lat=50.002),  # about 220 m north: never on it
    "both": east_of(4.002, 4.018),
}


def test_splitting_gives_the_second_part_the_workouts_chosen_for_it(session: Session) -> None:
    plan = two_day_plan(session)
    day = first_day(session, plan)
    account_id = new_account(session)
    ids = {name: add_route_workout(session, account_id, wkt, n) for n, (name, wkt) in
           enumerate(SPLIT_ROUTES.items())}  # fmt: skip
    save_links(session, day.id, {ids["first"], ids["second"], ids["beside_second"]}, ADDED, "a")
    save_links(session, day.id, {ids["both"]}, HIDDEN, "admin")
    second = split_day(session, day, MIDDLE_OF_DAY_ONE, SPLITTING)
    assert set(day_links(session, plan.id, None)) == {
        DayLink(day.id, ids["first"], ADDED),
        DayLink(second.id, ids["second"], ADDED),
        DayLink(second.id, ids["beside_second"], ADDED),
        DayLink(day.id, ids["both"], HIDDEN),
        DayLink(second.id, ids["both"], HIDDEN),
    }


def test_join_reads_the_notes_saved_after_the_days_were_loaded(session: Session) -> None:
    plan = two_day_plan(session)
    day = first_day(session, plan)
    second_id = day_rows(session, plan.id)[1].id
    behind_the_session = {"synchronize_session": False}  # the loaded objects stay as they were
    changes = ((second_id, {"notes": "Bakker", "notes_version": 4}), (day.id, {"notes_version": 7}))
    for day_id, values in changes:
        statement = update(PlanDay).where(PlanDay.id == day_id).values(values)
        session.execute(statement.execution_options(**behind_the_session))
    join_with_next(session, day, JOINING)
    session.flush()
    assert (day.notes, day.notes_version) == ("Bakker", 8)
