"""Verleggen and Stuk eruit in the route editor, through BRouter (mocked with respx): each is a
step of the concept, and the day keeps its route until the concept is saved."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from move.planning.reroute import RerouteRequest, plan_reroute, rerouted
from move.planning.route_draft import WorkingRoute
from move.planning.surfaces import SurfaceStretch
from tests.editor_helpers import (
    brouter_along,
    editor,
    ends,
    first_day,
    surface_classes,
    working,
)
from tests.test_brouter import geojson, message
from tests.test_surface_lookup import surfaces_of
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
BROUTER_URL = "https://brouter.test/brouter"
# The stretch of day 1 from 4.005 to 4.015 becomes a detour north through 50.003, 4.01.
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
        yield respx.get(BROUTER_URL).mock(side_effect=brouter_along(DETOUR))


def test_the_preview_shows_the_new_stretch_and_compares_it(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    data = admin_client(session).get(f"/api{editor(plan_id, day_id, 'reroute')}", params=STRETCH)
    assert data.json()["coordinates"][1] == [50.003, 4.01]
    assert data.json()["old_m"] == pytest.approx(716, abs=2)  # 0.01 degree of longitude at 50 N
    assert data.json()["new_m"] > data.json()["old_m"]
    assert data.json()["new_ascent_m"] > data.json()["old_ascent_m"]
    sent = [parse_qs(urlparse(str(call.request.url)).query) for call in brouter.calls]
    assert [query["lonlats"] for query in sent] == [  # a leg to the place, a leg on from it
        ["4.005000,50.000000|4.010000,50.003000"],
        ["4.010000,50.003000|4.015000,50.000000"],
    ]
    assert {query["profile"][0] for query in sent} == {"trekking"}


def test_a_change_is_a_step_and_the_day_keeps_its_route(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    before_m = day_rows(session, plan_id)[0].distance_m
    response = post(client, editor(plan_id, day_id, "reroute"), STRETCH)
    assert response.headers["location"] == editor(plan_id, day_id)
    assert day_rows(session, plan_id)[0].distance_m == pytest.approx(before_m)
    assert surface_classes(working(session, day_id)) is None  # BRouter sent no roads
    page = client.get(editor(plan_id, day_id)).text
    assert "Verlegd: 0,7 km → 1,0 km" in page and "1 wijziging niet opgeslagen" in page


def test_saving_makes_the_concept_the_route_of_the_day(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    before_m = day_rows(session, plan_id)[0].distance_m
    post(client, editor(plan_id, day_id, "reroute"), STRETCH)
    response = post(client, editor(plan_id, day_id, "save"), {})
    assert response.headers["location"] == f"/plans/{plan_id}/days/{day_id}"
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    assert day_rows(session, plan_id)[0].distance_m > before_m
    assert (day.surface_status, surfaces_of(session, day_id), day.ascent_m > 0) == (
        "pending",
        [],
        True,
    )
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "De route is opgeslagen" in page and "Vorige versie terugzetten" in page


def test_a_refusal_of_brouter_changes_nothing(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    brouter.mock(
        return_value=httpx.Response(400, text="via1-position not mapped in existing datafile")
    )
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "reroute"), STRETCH)
    page = client.get(editor(plan_id, day_id)).text
    assert "te ver van een weg" in page and "Nog niets veranderd" in page


def test_places_off_the_route_or_too_close_are_refused(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    url = f"/api{editor(plan_id, day_id, 'reroute')}"
    client = admin_client(session)
    far = client.get(url, params=STRETCH | {"start": "50.1,4.005"})
    close = client.get(url, params=STRETCH | {"end": "50.0,4.0051"})
    broken = client.get(url, params={"start": "50.0", "end": "x"})
    assert [answer.status_code for answer in (far, close, broken)] == [400, 400, 400]
    assert "op de route" in far.json()["error"] and "50 m" in close.json()["error"]
    assert brouter.call_count == 0


def test_a_stretch_taken_out_goes_along_brouter_without_places(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    brouter.mock(return_value=httpx.Response(200, json=geojson(DETOUR[::2])))
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "reroute"), STRETCH | {"via": ""})
    sent = parse_qs(urlparse(str(brouter.calls.last.request.url)).query)
    assert sent["lonlats"] == ["4.005000,50.000000|4.015000,50.000000"]
    assert "Stuk eruit: 0,7 km → 0,7 km" in client.get(editor(plan_id, day_id)).text


def loop_route(session: Session) -> object:
    """East from 4.00 to 4.01, a loop north and back to 4.0102 (14 m further), then to 4.02."""
    line = "SRID=4326;LINESTRING Z (4 50 0, 4.01 50 0, 4.01 50.005 0, 4.0102 50 0, 4.02 50 0)"
    return session.scalar(select(func.ST_GeomFromEWKT(line)))


def test_a_loop_taken_out_is_joined_straight(session: Session) -> None:
    gravel = [SurfaceStretch(0.0, 1.0, "gravel", "gravel")]
    loop = WorkingRoute(loop_route(session), gravel)
    request = RerouteRequest((50.0, 4.01), (50.0, 4.0102), [])
    reroute = plan_reroute(session, loop.route, request, fetch=lambda *_: pytest.fail())
    changed = rerouted(session, loop, False, reroute)
    [piece] = reroute.pieces
    assert piece.kind == "straight" and piece.route.length_m == pytest.approx(14, abs=1)
    assert ends(session, changed.route) == (4.0, 4.02)
    assert surface_classes(changed) == ["gravel", "unknown", "gravel"]


def test_the_roads_of_the_new_stretch_give_its_surface(session: Session, brouter) -> None:
    brouter.mock(side_effect=brouter_along(DETOUR, DETOUR_ROADS))
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    url = f"/api{editor(plan_id, day_id, 'reroute')}"
    preview = client.get(url, params=STRETCH).json()
    assert preview["old_surface"] == [["Asfalt / verhard", 50], ["Gravel", 50]]
    assert preview["new_surface"] == [["Gravel", 50], ["Onverhard", 50]]
    post(client, editor(plan_id, day_id, "reroute"), STRETCH)
    post(client, editor(plan_id, day_id, "save"), {})
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    assert [row[2] for row in surfaces_of(session, day_id)] == [
        "gravel",
        "gravel",
        "unpaved",
        "paved",
    ]
    assert day.surface_status == "done"  # nothing left to look up
