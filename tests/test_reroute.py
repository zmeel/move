"""Changing a stretch of a plan day through BRouter (mocked with respx), turning the route
around, and undoing either."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from move.planning.day_edits import split_day
from tests.test_brouter import geojson, message
from tests.test_surface_lookup import surfaces_of, two_day_plan, with_known_surface
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
BROUTER_URL = "https://brouter.test/brouter"
# Day 1 runs east along latitude 50 from 4.00 to 4.02. The stretch from 4.005 to 4.015 is
# changed into a detour north through 50.003, 4.01.
STRETCH = {"start": "50.0,4.005", "end": "50.0,4.015", "via": "50.003,4.01"}
DETOUR = [[4.005, 50.0, 15.0], [4.01, 50.003, 40.0], [4.015, 50.0, 16.0]]
# The roads of the detour: a gravel track up to its top, a dirt path down.
DETOUR_ROADS = [message(4.01, 50.003, 400, "highway=track surface=gravel"),
                message(4.015, 50.0, 400, "highway=path surface=dirt")]  # fmt: skip


@pytest.fixture(autouse=True)
def brouter(monkeypatch: pytest.MonkeyPatch) -> respx.Route:
    """BRouter at a test address, answering with the detour."""
    monkeypatch.setenv("MOVE_BROUTER_URL", BROUTER_URL)
    get_settings.cache_clear()
    with respx.mock:
        yield respx.get(BROUTER_URL).mock(return_value=httpx.Response(200, json=geojson(DETOUR)))


def first_day(session: Session) -> tuple[int, int]:
    """A plan with two days whose surface is known; the ids of the plan and its first day."""
    plan = two_day_plan(session)
    first, _ = with_known_surface(session, plan)
    return plan.id, first


def test_the_preview_shows_the_new_stretch_and_compares_it(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    url = f"/api/plans/{plan_id}/days/{day_id}/reroute"
    data = admin_client(session).get(url, params=STRETCH).json()
    assert data["coordinates"][1] == [50.003, 4.01]
    assert data["old_m"] == pytest.approx(716, abs=2)  # 0.01 degree of longitude at 50 N
    assert data["new_m"] > data["old_m"] and data["new_ascent_m"] > data["old_ascent_m"]
    sent = parse_qs(urlparse(str(brouter.calls.last.request.url)).query)
    assert sent["lonlats"] == ["4.005000,50.000000|4.010000,50.003000|4.015000,50.000000"]
    assert sent["profile"] == ["trekking"]


def test_saving_replaces_the_stretch_and_keeps_the_rest(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    before_m = day_rows(session, plan_id)[0].distance_m
    response = post(client, f"/plans/{plan_id}/days/{day_id}/route", STRETCH)
    assert response.headers["location"] == f"/plans/{plan_id}/days/{day_id}"
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    assert day.previous_route is not None and day_rows(session, plan_id)[0].distance_m > before_m
    assert [row[2] for row in surfaces_of(session, day_id)] == ["gravel", "unknown", "paved"]
    assert (day.surface_status, day.ascent_m > 0) == ("pending", True)
    assert "Route gewijzigd" in client.get(f"/plans/{plan_id}/days/{day_id}").text


def test_undo_puts_the_old_route_back(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    before_m = day_rows(session, plan_id)[0].distance_m
    post(client, f"/plans/{plan_id}/days/{day_id}/route", STRETCH)
    assert "Routewijziging ongedaan maken" in client.get(f"/plans/{plan_id}/days/{day_id}").text
    post(client, f"/plans/{plan_id}/days/{day_id}/route/undo", {})
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    assert day.previous_route is None and surfaces_of(session, day_id) == []
    assert day_rows(session, plan_id)[0].distance_m == pytest.approx(before_m, abs=0.5)
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "ongedaan gemaakt" in page and "Routewijziging ongedaan maken" not in page


def test_a_refusal_of_brouter_changes_nothing(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    brouter.mock(
        return_value=httpx.Response(400, text="via1-position not mapped in existing datafile")
    )
    client = admin_client(session)
    post(client, f"/plans/{plan_id}/days/{day_id}/route", STRETCH)
    assert session.get(PlanDay, day_id).previous_route is None
    assert "te ver van een weg" in client.get(f"/plans/{plan_id}/days/{day_id}").text


def test_places_off_the_route_or_too_close_are_refused(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    url = f"/api/plans/{plan_id}/days/{day_id}/reroute"
    client = admin_client(session)
    far = client.get(url, params=STRETCH | {"start": "50.1,4.005"})
    close = client.get(url, params=STRETCH | {"end": "50.0,4.0051"})
    broken = client.get(url, params={"start": "50.0", "end": "x"})
    assert [answer.status_code for answer in (far, close, broken)] == [400, 400, 400]
    assert "op de route" in far.json()["error"] and "50 m" in close.json()["error"]
    assert brouter.call_count == 0


def test_a_split_forgets_the_change_that_could_be_undone(session: Session) -> None:
    plan_id, day_id = first_day(session)
    post(admin_client(session), f"/plans/{plan_id}/days/{day_id}/route", STRETCH)
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    split_day(session, day, 50.0, 4.003)
    assert day.previous_route is None


def route_ends(session: Session, day_id: int) -> tuple[float, float]:
    """The longitude of the first and the last point of the day's route."""
    route = select(PlanDay.route).where(PlanDay.id == day_id).scalar_subquery()
    query = select(func.ST_X(func.ST_StartPoint(route)), func.ST_X(func.ST_EndPoint(route)))
    start, end = session.execute(query).one()
    return round(start, 4), round(end, 4)


def reversed_day(session: Session) -> tuple[int, int, PlanDay, tuple]:
    """The first day turned around through the page; plan id, day id, the day and how it was."""
    plan_id, day_id = first_day(session)
    day = session.get(PlanDay, day_id)
    before = (route_ends(session, day_id), day.ascent_m, day.descent_m)
    post(admin_client(session), f"/plans/{plan_id}/days/{day_id}/route/reverse", {})
    session.refresh(day)
    return plan_id, day_id, day, before


def test_turning_around_swaps_start_end_climbing_and_surface(session: Session) -> None:
    _plan_id, day_id, day, ((start, end), ascent_m, descent_m) = reversed_day(session)
    assert route_ends(session, day_id) == (end, start)
    assert (day.ascent_m, day.descent_m) == (pytest.approx(descent_m), pytest.approx(ascent_m))
    assert [row[2] for row in surfaces_of(session, day_id)] == ["paved", "gravel"]
    assert (day.surface_status, day.previous_route is not None) == ("done", True)


def test_undoing_a_turn_turns_the_surface_back_too(session: Session) -> None:
    plan_id, day_id, day, ((start, end), _ascent_m, _descent_m) = reversed_day(session)
    post(admin_client(session), f"/plans/{plan_id}/days/{day_id}/route/undo", {})
    session.refresh(day)
    assert route_ends(session, day_id) == (start, end) and day.previous_route is None
    assert [row[:3] for row in surfaces_of(session, day_id)] == [
        (0.0, 0.5, "gravel"), (0.5, 1.0, "paved")]  # fmt: skip
    assert day.surface_status == "done"


def test_the_map_of_a_changed_day_shows_its_previous_route(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    url = f"/api/plans/{plan_id}/map"
    assert client.get(url, params={"day": day_id}).json()["previous_route"] is None
    post(client, f"/plans/{plan_id}/days/{day_id}/route", STRETCH)
    previous = client.get(url, params={"day": day_id}).json()["previous_route"]
    assert [50.003, 4.01] not in previous and previous[0] == [50.0, 4.0]
    assert client.get(url).json()["previous_route"] is None  # the plan page has none
    other_plan = two_day_plan(session)
    other_url = f"/api/plans/{other_plan.id}/map"
    assert client.get(other_url, params={"day": day_id}).json()["previous_route"] is None


def test_the_roads_of_the_new_stretch_give_its_surface(session: Session, brouter) -> None:
    brouter.mock(return_value=httpx.Response(200, json=geojson(DETOUR, messages=DETOUR_ROADS)))
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    preview = client.get(f"/api/plans/{plan_id}/days/{day_id}/reroute", params=STRETCH).json()
    assert preview["old_surface"] == [["Asfalt / verhard", 50], ["Gravel", 50]]
    assert preview["new_surface"] == [["Gravel", 50], ["Onverhard", 50]]
    post(client, f"/plans/{plan_id}/days/{day_id}/route", STRETCH)
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    surfaces = [row[2] for row in surfaces_of(session, day_id)]
    assert surfaces == ["gravel", "gravel", "unpaved", "paved"]
    assert day.surface_status == "done"  # nothing left to look up
