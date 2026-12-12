"""Changing a stretch of a plan day through BRouter (mocked with respx), and undoing it."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from move.planning.day_edits import split_day
from tests.test_brouter import geojson
from tests.test_surface_lookup import surfaces_of, two_day_plan, with_known_surface
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
BROUTER_URL = "https://brouter.test/brouter"
# Day 1 runs east along latitude 50 from 4.00 to 4.02. The stretch from 4.005 to 4.015 is
# changed into a detour north through 50.003, 4.01.
STRETCH = {"start": "50.0,4.005", "end": "50.0,4.015", "via": "50.003,4.01"}
DETOUR = [[4.005, 50.0, 15.0], [4.01, 50.003, 40.0], [4.015, 50.0, 16.0]]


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
