"""Workouts that rode a day of a plan, found with PostGIS on synthetic straight routes."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.models import Plan
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_ridden import route_overlaps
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
    assert overlaps[rides["crossing"]].on_route_m == pytest.approx(100, rel=0.05)  # 2 x 50 m
    ridden = {workout_id for workout_id, item in overlaps.items() if is_ridden(item)}
    assert ridden == {rides["first_part"], rides["second_part"]}


def test_only_workouts_of_the_given_accounts_are_considered(session: Session) -> None:
    plan = ten_km_plan(session)
    add_rides(session, new_account(session))
    assert route_overlaps(session, plan.id, frozenset()) == []


def test_plan_page_shows_the_ridden_day_only_to_who_may_see_the_workouts(session) -> None:
    plan = ten_km_plan(session)
    rides = add_rides(session, new_account(session))
    set_sharing(session, plan, {new_user(session, "meefietser").id}, with_admin=False)
    page = admin_client(session).get(f"/plans/{plan.id}").text
    assert "✓ Gereden (100%)" in page and "1 van 1 gereden" in page
    assert f'href="/workouts/{rides["first_part"]}"' in page
    assert f'href="/workouts/{rides["crossing"]}"' not in page
    friend = client_as(session, "meefietser")
    assert "Gereden" not in friend.get(f"/plans/{plan.id}").text  # owns no accounts
    assert friend.get(f"/api/plans/{plan.id}/map").json()["ridden"] == []


def test_map_has_the_ridden_workouts_as_lines(session: Session) -> None:
    plan = ten_km_plan(session)
    rides = add_rides(session, new_account(session))
    client: TestClient = admin_client(session)
    ridden = client.get(f"/api/plans/{plan.id}/map").json()["ridden"]
    assert sorted(item["id"] for item in ridden) == sorted(
        [rides["first_part"], rides["second_part"]]
    )
    assert len(ridden[0]["coordinates"]) == 2
    assert len(day_rows(session, plan.id)) == 1
