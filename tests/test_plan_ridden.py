"""Workouts that rode a day of a plan, found with PostGIS on synthetic straight routes."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.models import Plan
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_ridden import day_coverages, route_overlaps
from move.db.queries.plans import create_plan, set_sharing
from move.planning.import_gpx import import_files
from move.planning.ridden import is_ridden
from tests.geo_helpers import add_route_workout, new_account, position
from tests.gpx_helpers import gpx_file, track_xml
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
DAY_M = 10_000.0


def line(*points_m: tuple[float, float]) -> str:
    """WKT of a workout route through (east m, north m) points from the synthetic origin."""
    coordinates = ", ".join("{} {}".format(*position(east, north)) for east, north in points_m)
    return f"SRID=4326;LINESTRING({coordinates})"


def ten_km_plan(session: Session) -> Plan:
    """A plan with one day going 10 km east from the origin."""
    plan = create_plan(session, "Rechtdoor", None)
    points = [(*reversed(position(east, 0)), 0.0) for east in range(0, 10_001, 1000)]
    import_files(session, plan.id, [("dag.gpx", gpx_file(track_xml("Oost", points)))], "admin")
    return plan


def add_rides(session: Session, account_id: int) -> dict[str, int]:
    """Two rides along the day (in two parts), one crossing it and one on a parallel road."""
    rides = {
        "first_part": line((0, 10), (6000, 10)),
        "second_part": line((6000, 20), (10_000, 20)),
        "crossing": line((5000, -5000), (5000, 5000)),
        "parallel": line((0, 200), (10_000, 200)),
    }
    return {
        name: add_route_workout(session, account_id, wkt, day)
        for day, (name, wkt) in enumerate(rides.items())
    }


def test_rides_along_the_route_count_and_a_crossing_does_not(session: Session) -> None:
    plan = ten_km_plan(session)
    rides = add_rides(session, new_account(session))
    overlaps = {item.workout_id: item for item in route_overlaps(session, plan.id, None)}
    assert rides["parallel"] not in overlaps  # 200 m away: outside the 50 m zone
    assert overlaps[rides["first_part"]].on_route_m == pytest.approx(6000, rel=0.01)
    assert overlaps[rides["first_part"]].day_m == pytest.approx(DAY_M, rel=0.01)
    assert rides["crossing"] not in overlaps  # the first samples show it cannot follow the route
    ridden = {workout_id for workout_id, item in overlaps.items() if is_ridden(item)}
    assert ridden == {rides["first_part"], rides["second_part"]}


def northern_plan(session: Session) -> Plan:
    """A plan with one day going 5.5 km north, at latitude 70."""
    plan = create_plan(session, "Lapland", None)
    points = [(70.0 + step * 0.01, 25.0, 0.0) for step in range(6)]
    import_files(session, plan.id, [("dag.gpx", gpx_file(track_xml("Noord", points)))], "admin")
    return plan


def test_the_first_samples_are_in_metres_far_north_too(session: Session) -> None:
    # 5.6 km north on the route, then 4.6 km east (0.12 degrees at latitude 70): 55% follows it.
    # Counted in degrees that would be 0.05 of 0.17: 29%, too few to look at.
    plan = northern_plan(session)
    ride = "SRID=4326;LINESTRING(25.0 70.0, 25.0 70.05, 25.12 70.05)"
    workout_id = add_route_workout(session, new_account(session), ride, 1)
    assert [item.workout_id for item in ridden_on(session, plan.id)] == [workout_id]


def test_a_workout_that_stands_still_is_no_ride(session: Session) -> None:
    plan = ten_km_plan(session)
    add_route_workout(session, new_account(session), line((100, 0), (100, 0), (100, 0)), 1)
    assert route_overlaps(session, plan.id, None) == []


def ridden_on(session: Session, plan_id: int) -> list:
    """The overlaps with the plan that count as riding a day."""
    return [item for item in route_overlaps(session, plan_id, None) if is_ridden(item)]


def test_coverage_counts_each_part_of_the_day_once(session: Session) -> None:
    plan = ten_km_plan(session)
    account_id = new_account(session)
    for day in (1, 2):  # the same 5 km twice, as if recorded on two watches
        add_route_workout(session, account_id, line((0, 10), (5000, 10)), day)
    (day_id,) = {item.day_id for item in ridden_on(session, plan.id)}
    coverage = day_coverages(session, ridden_on(session, plan.id))[day_id]
    assert coverage == pytest.approx(0.5, abs=0.01)


def test_two_parts_cover_the_whole_day(session: Session) -> None:
    plan = ten_km_plan(session)
    add_rides(session, new_account(session))
    (coverage,) = day_coverages(session, ridden_on(session, plan.id)).values()
    assert coverage == pytest.approx(1.0, abs=0.01)


def test_only_workouts_of_the_given_accounts_are_considered(session: Session) -> None:
    plan = ten_km_plan(session)
    add_rides(session, new_account(session))
    assert route_overlaps(session, plan.id, frozenset()) == []


def test_plan_page_shows_the_ridden_day_only_to_who_may_see_the_workouts(session) -> None:
    plan = ten_km_plan(session)
    rides = add_rides(session, new_account(session))
    set_sharing(session, plan, {new_user(session, "meefietser").id}, with_admin=False)
    admin = admin_client(session)
    page = admin.get(f"/plans/{plan.id}").text
    assert "✓ Gereden (100%)" in page and "1 van 1 gereden" in page and "2 workouts" in page
    day_url = f"/plans/{plan.id}/days/{day_rows(session, plan.id)[0].id}"
    day_page = admin.get(day_url).text
    assert f'href="/workouts/{rides["first_part"]}"' in day_page
    assert f'href="/workouts/{rides["crossing"]}"' not in day_page
    friend = client_as(session, "meefietser")
    assert "Gereden" not in friend.get(f"/plans/{plan.id}").text  # owns no accounts
    assert "Gereden" not in friend.get(day_url).text
    asked = f"/api/plans/{plan.id}/map?ridden={rides['first_part']}"
    assert friend.get(asked).json()["ridden"] == []  # may not see the workout


def test_map_has_the_ridden_workouts_as_lines(session: Session) -> None:
    plan = ten_km_plan(session)
    rides = add_rides(session, new_account(session))
    client: TestClient = admin_client(session)
    page = client.get(f"/plans/{plan.id}").text
    ids = sorted([rides["first_part"], rides["second_part"]])
    assert f'data-ridden-ids="{ids[0]},{ids[1]}"' in page
    ridden = client.get(f"/api/plans/{plan.id}/map?ridden={ids[0]},{ids[1]}").json()["ridden"]
    assert sorted(item["id"] for item in ridden) == sorted(
        [rides["first_part"], rides["second_part"]]
    )
    assert len(ridden[0]["coordinates"]) == 2
    assert len(day_rows(session, plan.id)) == 1


def test_who_sees_only_map_and_plans_sees_the_ridden_workouts_without_links(session) -> None:
    plan = ten_km_plan(session)
    rides = add_rides(session, new_account(session))
    planner = new_user(session, "kaartkijker", map_and_plans_only=True)
    set_sharing(session, plan, {planner.id}, with_admin=False)
    day_url = f"/plans/{plan.id}/days/{day_rows(session, plan.id)[0].id}"
    day_page = client_as(session, "kaartkijker").get(day_url).text
    assert "Gereden" in day_page  # the workouts of everyone count
    assert f'href="/workouts/{rides["first_part"]}"' not in day_page
