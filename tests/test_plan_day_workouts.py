"""Workouts added to a plan day by hand, or hidden from it, on synthetic straight routes."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDayWorkout
from move.db.queries.plan_candidates import nearby_workouts
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_ridden import day_coverages
from move.db.queries.plans import set_sharing
from move.planning.day_workouts import DayWorkout
from tests.geo_helpers import add_route_workout, new_account
from tests.test_plan_ridden import line, ten_km_plan
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
RIDES = {
    "along": line((0, 10), (10_000, 10)),
    "detour": line((0, 10), (3000, 10), (3000, 500), (10_000, 500)),  # 3 km on the route
    "parallel": line((0, 200), (10_000, 200)),  # never within 50 m
    "far": line((0, 3000), (10_000, 3000)),  # more than 2 km away
}


def plan_with_rides(session: Session, names: tuple[str, ...]) -> tuple[int, int, dict[str, int]]:
    """A 10 km plan with these rides: the plan id, its day id and the workout ids."""
    plan = ten_km_plan(session)
    account_id = new_account(session)
    rides = {
        name: add_route_workout(session, account_id, RIDES[name], number)
        for number, name in enumerate(names)
    }
    (day,) = day_rows(session, plan.id)
    return plan.id, day.id, rides


def post(client: TestClient, plan_id: int, path: str, fields: dict | None = None) -> int:
    """Post a form of the plan page; returns the status code."""
    data = {"csrf_token": csrf_from(client, f"/plans/{plan_id}"), **(fields or {})}
    response = client.post(f"/plans/{plan_id}{path}", data=data, follow_redirects=False)
    return response.status_code


def test_nearby_workouts_are_measured_on_the_route(session: Session) -> None:
    _plan_id, day_id, rides = plan_with_rides(session, tuple(RIDES))
    nearby = {item.workout_id: item for item in nearby_workouts(session, [day_id], None)}
    assert rides["far"] not in nearby
    assert nearby[rides["parallel"]].on_route_m == 0
    assert nearby[rides["detour"]].on_route_m == pytest.approx(3000, rel=0.03)
    assert nearby[rides["along"]].on_route_m == pytest.approx(10_000, rel=0.01)
    assert nearby_workouts(session, [day_id], frozenset()) == []


def test_candidates_are_the_nearby_workouts_not_found_on_the_day(session: Session) -> None:
    plan_id, day_id, rides = plan_with_rides(session, tuple(RIDES))
    url = f"/api/plans/{plan_id}/days/{day_id}/candidates"
    offered = admin_client(session).get(url).json()["workouts"]
    assert [item["id"] for item in offered] == [rides["detour"], rides["parallel"]]
    assert offered[0]["on_route"].endswith(" km op de route")
    assert offered[1]["on_route"] == "niet op de route"
    assert len(offered[0]["coordinates"]) == 4


def test_the_overlay_offers_what_no_day_shows_yet(session: Session) -> None:
    plan_id, day_id, rides = plan_with_rides(session, tuple(RIDES))
    client = admin_client(session)
    added = {f"workout_{rides['parallel']}": "on"}
    assert post(client, plan_id, f"/days/{day_id}/workouts", added) == 303
    offered = client.get(f"/api/plans/{plan_id}/candidates").json()["workouts"]
    assert [(item["id"], item["day_id"]) for item in offered] == [(rides["detour"], day_id)]
    assert offered[0]["label"] and offered[0]["coordinates"]


def test_an_added_workout_counts_only_where_it_was_on_the_route(session: Session) -> None:
    plan_id, day_id, rides = plan_with_rides(session, ("detour",))
    client = admin_client(session)
    added = {f"workout_{rides['detour']}": "on"}
    assert post(client, plan_id, f"/days/{day_id}/workouts", added) == 303
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "handmatig toegevoegd" in page and "Deels gereden (" in page
    assert f'data-added-ids="{rides["detour"]}"' in page
    coverage = day_coverages(session, [DayWorkout(day_id, rides["detour"], True)])[day_id]
    assert coverage == pytest.approx(0.3, abs=0.02)
    candidates_url = f"/api/plans/{plan_id}/days/{day_id}/candidates"
    assert client.get(candidates_url).json()["workouts"] == []
    assert post(client, plan_id, f"/days/{day_id}/workouts/{rides['detour']}/remove") == 303
    assert "handmatig toegevoegd" not in client.get(f"/plans/{plan_id}/days/{day_id}").text


def test_a_found_workout_can_be_hidden_and_restored(session: Session) -> None:
    plan_id, day_id, rides = plan_with_rides(session, ("along",))
    client = admin_client(session)
    assert post(client, plan_id, f"/days/{day_id}/workouts/{rides['along']}/hide") == 303
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "Verborgen (1)" in page and "Gereden (100%)" not in page
    assert post(client, plan_id, f"/days/{day_id}/workouts/{rides['along']}/restore") == 303
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "Gereden (100%)" in page and "Verborgen" not in page


def test_only_workouts_the_viewer_may_see_can_be_chosen(session: Session) -> None:
    plan_id, day_id, rides = plan_with_rides(session, ("along", "detour"))
    friend_id = new_user(session, "meefietser").id
    set_sharing(session, session.get_one(Plan, plan_id), {friend_id}, with_admin=False)
    friend = client_as(session, "meefietser")  # owns no accounts
    added = {f"workout_{rides['detour']}": "on"}
    assert post(friend, plan_id, f"/days/{day_id}/workouts", added) == 303
    assert post(friend, plan_id, f"/days/{day_id}/workouts/{rides['along']}/hide") == 404
    assert session.scalar(select(func.count()).select_from(PlanDayWorkout)) == 0
    url = f"/api/plans/{plan_id}/days/{day_id}/candidates"
    assert friend.get(url).json()["workouts"] == []
