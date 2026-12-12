"""Verlengen in the route editor: the start or end dragged further, through BRouter (mocked)."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.route_geometry import length_m
from tests.editor_helpers import editor, ends, first_day, surface_classes, working
from tests.test_brouter import geojson, message
from tests.test_reroute import BROUTER_URL
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
# Day 1 runs east along latitude 50 from 4.00 to 4.02 (gravel, then asphalt). Its end is
# dragged east to 4.03; its start west to 3.99.
TO_THE_EAST = [[4.02, 50.0, 10.0], [4.025, 50.001, 30.0], [4.03, 50.0, 20.0]]
FROM_THE_WEST = [[3.99, 50.0, 5.0], [4.0, 50.0, 15.0]]
EAST = {"side": "end", "place": "50.0,4.03"}


@pytest.fixture(autouse=True)
def brouter(monkeypatch: pytest.MonkeyPatch) -> respx.Route:
    """BRouter at a test address, answering with the part to the east."""
    monkeypatch.setenv("MOVE_BROUTER_URL", BROUTER_URL)
    get_settings.cache_clear()
    with respx.mock:
        yield respx.get(BROUTER_URL).mock(
            return_value=httpx.Response(200, json=geojson(TO_THE_EAST))
        )


def sent_points(brouter: respx.Route) -> str:
    """The places the last request asked BRouter to connect."""
    return parse_qs(urlparse(str(brouter.calls.last.request.url)).query)["lonlats"][0]


def test_the_preview_shows_how_much_longer_the_route_gets(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    data = admin_client(session).get(f"/api{editor(plan_id, day_id, 'extend')}", params=EAST)
    assert data.json()["coordinates"][-1] == [50.0, 4.03]
    # Each leg: 0.005 degree east (358 m at 50 N) and 0.001 north (111 m): about 375 m.
    assert data.json()["added_m"] == pytest.approx(750, abs=3)
    assert data.json()["added_ascent_m"] == pytest.approx(20)
    assert sent_points(brouter) == "4.020000,50.000000|4.030000,50.000000"


def test_a_longer_end_comes_after_the_route(session: Session) -> None:
    plan_id, day_id = first_day(session)
    before_m = length_m(session, session.get(PlanDay, day_id).route)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "extend"), EAST)
    route = working(session, day_id)
    assert ends(session, route.route) == (4.0, 4.03)
    assert length_m(session, route.route) == pytest.approx(before_m + 750, abs=3)
    assert route.surfaces is None  # BRouter sent no roads: looked up after saving
    page = client.get(editor(plan_id, day_id)).text
    assert "Verlengd bij het eind: +0,8 km" in page  # 750.4 m on the ellipsoid


def test_a_longer_start_comes_before_the_route(session: Session, brouter) -> None:
    brouter.mock(return_value=httpx.Response(200, json=geojson(FROM_THE_WEST)))
    plan_id, day_id = first_day(session)
    post(admin_client(session), editor(plan_id, day_id, "extend"),
         {"side": "start", "place": "50.0,3.99"})  # fmt: skip
    assert sent_points(brouter) == "3.990000,50.000000|4.000000,50.000000"
    assert ends(session, working(session, day_id).route) == (3.99, 4.02)


def test_a_place_too_close_or_a_wrong_side_is_refused(session: Session, brouter) -> None:
    brouter.mock(
        return_value=httpx.Response(200, json=geojson([[4.02, 50.0, 0], [4.0201, 50.0, 0]]))
    )
    plan_id, day_id = first_day(session)
    url = f"/api{editor(plan_id, day_id, 'extend')}"
    client = admin_client(session)
    close = client.get(url, params={"side": "end", "place": "50.0,4.0201"})
    wrong = client.get(url, params={"side": "middle", "place": "50.0,4.03"})
    assert [close.status_code, wrong.status_code] == [400, 400]
    assert "50 m" in close.json()["error"] and brouter.call_count == 1


def test_a_longer_end_on_known_roads_keeps_the_surface_known(session: Session, brouter) -> None:
    roads = [message(4.03, 50.0, 750, "highway=tertiary surface=asphalt")]
    brouter.mock(return_value=httpx.Response(200, json=geojson(TO_THE_EAST, messages=roads)))
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    preview = client.get(f"/api{editor(plan_id, day_id, 'extend')}", params=EAST).json()
    assert preview["surface"] == [["Asfalt / verhard", 100]]
    post(client, editor(plan_id, day_id, "extend"), EAST)
    assert surface_classes(working(session, day_id)) == ["gravel", "paved", "paved"]
    post(client, editor(plan_id, day_id, "save"), {})
    assert session.get(PlanDay, day_id).surface_status == "done"
