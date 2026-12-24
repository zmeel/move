"""Overnemen in the route editor: a stretch of an inspiration route the plan shows, instead of
a part of the route or at its start or end, through BRouter (mocked)."""

import pytest
import respx
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.inspiration import own_inspirations, show_in_plan
from move.planning.import_inspiration import import_inspirations
from tests.editor_helpers import (
    brouter_direct,
    editor,
    ends,
    first_day,
    lonlats_sent,
    surface_classes,
    working,
)
from tests.gpx_helpers import gpx_file, track_xml
from tests.test_reroute import BROUTER_URL
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
# Day 1 runs east along latitude 50 from 4.00 to 4.02 (gravel to 4.01, then asphalt). The
# inspiration runs west 0.0002 degree (22 m) north of it, and on beyond both ends.
ALONG = track_xml("Langs", [(50.0002, 4.05, 80.0), (50.0002, 4.0, 30.0), (50.0002, 3.95, 30.0)])
FLAT = track_xml("Vlak", [(50.01, 4.03, None), (50.01, 4.06, None)])
MIDDLE = {"start": "50.0002,4.015", "end": "50.0002,4.005"}
BEYOND_END = {"start": "50.0002,4.04", "end": "50.0002,4.03"}
HUNDREDTH_M = 716.6  # 0.01 degree east at 50 N: 111.32 km x cos(50), on the ellipsoid


@pytest.fixture(autouse=True)
def brouter(monkeypatch: pytest.MonkeyPatch) -> respx.Route:
    """BRouter at a test address, going over a bend from each first point to the last."""
    monkeypatch.setenv("MOVE_BROUTER_URL", BROUTER_URL)
    get_settings.cache_clear()
    with respx.mock:
        yield respx.get(BROUTER_URL).mock(side_effect=brouter_direct())


def with_inspiration(session: Session, track: str = ALONG) -> tuple[int, int, dict[str, str]]:
    """A plan that shows the track: the ids of the plan and its first day, and the field that
    names the inspiration route."""
    plan_id, day_id = first_day(session)
    import_inspirations(session, [("route.gpx", gpx_file(track))], None)
    own_id = own_inspirations(session, None)[0].id
    show_in_plan(session, plan_id, own_id)
    session.commit()
    return plan_id, day_id, {"inspiration_id": str(own_id)}


def preview(session: Session, plan_id: int, day_id: int, fields: dict) -> dict:
    """What the page gets to show before the change."""
    url = f"/api{editor(plan_id, day_id, 'takeover')}"
    return admin_client(session).get(url, params=fields).json()


def test_a_stretch_along_the_route_replaces_it_the_way_the_route_runs(
    session: Session, brouter
) -> None:
    plan_id, day_id, own = with_inspiration(session)
    data = preview(session, plan_id, day_id, own | MIDDLE)
    assert (data["name"], data["where"], data["estimated"]) == ("Langs", "replace", False)
    assert data["taken_m"] == pytest.approx(HUNDREDTH_M, abs=1)
    assert data["replaceable_m"] == pytest.approx(HUNDREDTH_M, abs=1)
    assert data["connecting_m"] == pytest.approx(2 * 22.2, abs=0.5)  # straight: under 50 m
    assert data["new_m"] - data["old_m"] == pytest.approx(2 * 22.2, abs=1)
    # Tapped from east to west, but the route runs east: so does the stretch.
    assert data["coordinates"][0] == [50.0, 4.005] and data["coordinates"][-1] == [50.0, 4.015]
    assert data["coordinates"][1:-1] == [[50.0002, 4.005], [50.0002, 4.015]]
    assert brouter.call_count == 0


def test_taking_it_over_is_a_step_with_a_fixed_leg(session: Session) -> None:
    plan_id, day_id, own = with_inspiration(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "takeover"), own | MIDDLE)
    route = working(session, day_id)
    kinds = [leg.kind for leg in route.legs]
    assert kinds == ["fixed", "straight", "fixed", "straight", "fixed"]
    assert ends(session, route.route) == (4.0, 4.02)
    assert surface_classes(route) == ["gravel", "unknown", "unknown", "unknown", "paved"]
    assert "Overgenomen: 0,7 km uit Langs" in client.get(editor(plan_id, day_id)).text


def test_with_the_lookup_on_the_surface_is_looked_up_after_saving(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MOVE_SURFACE_LOOKUP", "true")
    get_settings.cache_clear()
    plan_id, day_id, own = with_inspiration(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "takeover"), own | MIDDLE)
    post(client, editor(plan_id, day_id, "save"), {})
    session.expire_all()
    assert session.get(PlanDay, day_id).surface_status == "pending"


def test_a_stretch_beyond_the_end_is_connected_over_the_road(session: Session, brouter) -> None:
    plan_id, day_id, own = with_inspiration(session)
    data = preview(session, plan_id, day_id, own | BEYOND_END)
    assert (data["where"], data["replaceable_m"]) == ("end", None)
    # From the first tap to the second: the road leads to 4.04 and the stretch back to 4.03.
    assert lonlats_sent(brouter.calls.last.request) == [(4.02, 50.0), (4.04, 50.0002)]
    assert data["coordinates"][-1] == [50.0002, 4.03]
    turned = preview(session, plan_id, day_id, own | BEYOND_END | {"turned": "1"})
    assert lonlats_sent(brouter.calls.last.request) == [(4.02, 50.0), (4.03, 50.0002)]
    assert turned["coordinates"][-1] == [50.0002, 4.04]


def test_the_place_can_be_chosen_and_a_straight_line(session: Session, brouter) -> None:
    plan_id, day_id, own = with_inspiration(session)
    refused = preview(session, plan_id, day_id, own | BEYOND_END | {"where": "replace"})
    at_start = own | BEYOND_END | {"where": "start", "profile": "straight"}
    post(admin_client(session), editor(plan_id, day_id, "takeover"), at_start)
    route = working(session, day_id)
    assert ends(session, route.route) == (4.04, 4.02)
    assert [leg.kind for leg in route.legs] == ["fixed", "straight", "fixed"]
    assert "loopt niet langs je route" in refused["error"] and brouter.call_count == 0


def test_without_elevations_they_are_estimated(session: Session) -> None:
    plan_id, day_id, own = with_inspiration(session, FLAT)
    fields = own | {"start": "50.01,4.035", "end": "50.01,4.055"}
    data = preview(session, plan_id, day_id, fields)
    assert (data["where"], data["estimated"]) == ("end", True)
    # The mocked road ends at 20 m, and climbs 20 m over its bend; the stretch stays level.
    assert data["new_ascent_m"] - data["old_ascent_m"] == pytest.approx(20, abs=5)


def test_only_an_inspiration_route_of_the_plan_can_be_taken_from(session: Session) -> None:
    plan_id, day_id, own = with_inspiration(session)
    import_inspirations(session, [("ander.gpx", gpx_file(ALONG))], None)
    session.commit()
    hidden = {"inspiration_id": str(own_inspirations(session, None)[0].id)}
    assert hidden != own
    for fields in (hidden, {"inspiration_id": "x"}, {"inspiration_id": "9" * 20}):
        data = preview(session, plan_id, day_id, fields | MIDDLE)
        assert "staat niet (meer) bij deze tocht" in data["error"]
    aside = preview(session, plan_id, day_id, own | {"start": "50.1,4.0", "end": "50.1,4.1"})
    assert "gele band" in aside["error"]
