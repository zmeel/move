"""Support points and legs in the route editor, and drawing a new day, through BRouter
(mocked with respx): every new line is a leg with a profile, or straight."""

import pytest
import respx
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from move.db.queries.route_versions import day_legs
from move.planning.day_edits import join_with_next, split_day
from move.planning.legs import RouteLeg
from tests.archive_helpers import JOINING, SPLITTING
from tests.editor_helpers import brouter_direct, editor, first_day, profiles_sent, working
from tests.test_reroute import BROUTER_URL
from tests.test_web_plans import post
from tests.user_helpers import admin_client
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
# A day drawn south of the plan's days (which run east along latitude 50 from 4.00 to 4.04).
DRAWN = {"start": "49.99,4.0", "end": "49.99,4.01", "profile": "gravel"}


@pytest.fixture(autouse=True)
def brouter(monkeypatch: pytest.MonkeyPatch) -> respx.Route:
    """BRouter at a test address, going over a bend from each first point to the last."""
    monkeypatch.setenv("MOVE_BROUTER_URL", BROUTER_URL)
    get_settings.cache_clear()
    with respx.mock:
        yield respx.get(BROUTER_URL).mock(side_effect=brouter_direct())


def drawn_day(session: Session) -> tuple[int, int]:
    """A plan with a day drawn on the map: the ids of the plan and of that day."""
    plan_id, _ = first_day(session)
    response = post(admin_client(session), f"/plans/{plan_id}/draw", DRAWN)
    day_id = day_rows(session, plan_id)[-1].id
    assert response.headers["location"] == f"{editor(plan_id, day_id)}?tool=draw"
    return plan_id, day_id


def kinds(session: Session, day_id: int) -> list[tuple[str, str | None]]:
    """The kind and profile of every leg of the route being edited."""
    return [(leg.kind, leg.profile) for leg in working(session, day_id).legs]


def test_a_drawn_day_is_one_routed_leg_with_its_surface(session: Session, brouter) -> None:
    plan_id, day_id = drawn_day(session)
    day = session.get(PlanDay, day_id)
    assert (day.name, day.source_file, day.position) == ("Getekende dag", "Getekend in Move", 3)
    assert day_legs(session, day_id) == [RouteLeg(0.0, 1.0, "routed", "gravel")]
    assert (day.surface_status, day.has_elevation, day.ascent_m) == ("done", True, 20.0)
    assert profiles_sent(brouter) == ["gravel"]


def test_drawing_needs_two_places_and_a_profile_move_offers(session: Session, brouter) -> None:
    plan_id, _ = first_day(session)
    client = admin_client(session)
    unknown = post(client, f"/plans/{plan_id}/draw", DRAWN | {"profile": "car-fast"})
    half = post(client, f"/plans/{plan_id}/draw", DRAWN | {"end": ""})
    assert {unknown.headers["location"], half.headers["location"]} == {f"/plans/{plan_id}/draw"}
    assert len(day_rows(session, plan_id)) == 2 and brouter.call_count == 0
    assert "Tik op de kaart" in client.get(f"/plans/{plan_id}/draw").text


def test_drawing_on_adds_a_leg_at_the_end_with_the_profile(session: Session, brouter) -> None:
    plan_id, day_id = drawn_day(session)
    client = admin_client(session)
    place = {"side": "end", "place": "49.99,4.02", "tool": "draw", "profile": "mtb"}
    post(client, editor(plan_id, day_id, "extend"), place)
    assert kinds(session, day_id) == [("routed", "gravel"), ("routed", "mtb")]
    assert "Getekend: +0,8 km" in client.get(editor(plan_id, day_id)).text  # over the bend
    data = client.get(f"/api{editor(plan_id, day_id, 'map')}").json()
    assert [leg["profile_name"] for leg in data["legs"]] == ["Gravelfiets", "Mountainbike"]
    assert [anchor["movable"] for anchor in data["anchors"]] == [True, True, True]
    assert data["anchors"][1]["lon"] == pytest.approx(4.01)


def test_moving_a_support_point_lays_both_legs_again(session: Session, brouter) -> None:
    plan_id, day_id = drawn_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "extend"), {"side": "end", "place": "49.99,4.02"})
    post(client, editor(plan_id, day_id, "anchor"), {"anchor": "1", "place": "49.98,4.01"})
    assert profiles_sent(brouter)[-2:] == ["gravel", "trekking"]  # each leg keeps its profile
    data = client.get(f"/api{editor(plan_id, day_id, 'map')}").json()
    assert data["anchors"][1]["lat"] == pytest.approx(49.98)
    assert "Steunpunt 2 verplaatst" in client.get(editor(plan_id, day_id)).text


def test_a_support_point_can_be_taken_out_and_added(session: Session, brouter) -> None:
    plan_id, day_id = drawn_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "extend"), {"side": "end", "place": "49.99,4.02"})
    post(client, editor(plan_id, day_id, "anchor/remove"), {"anchor": "1"})
    assert kinds(session, day_id) == [("routed", "gravel")]
    route = working(session, day_id).route
    post(client, editor(plan_id, day_id, "anchor/add"), {"place": "49.991,4.01"})
    assert kinds(session, day_id) == [("routed", "gravel"), ("routed", "gravel")]
    assert working(session, day_id).route == route  # the same line, now with a support point


def test_a_leg_can_be_laid_straight_without_brouter(session: Session, brouter) -> None:
    plan_id, day_id = drawn_day(session)
    asked = brouter.call_count
    post(admin_client(session), editor(plan_id, day_id, "leg"), {"leg": "0", "straight": "1"})
    assert kinds(session, day_id) == [("straight", None)] and brouter.call_count == asked
    assert [stretch.surface for stretch in working(session, day_id).surfaces] == ["unknown"]


def test_an_imported_route_is_cut_into_legs_where_it_is_changed(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    stretch = {"start": "50.0,4.005", "end": "50.0,4.015", "via": "50.003,4.01"}
    post(client, editor(plan_id, day_id, "reroute"), stretch | {"profile": "fastbike"})
    assert kinds(session, day_id) == [
        ("fixed", None), ("routed", "fastbike"), ("routed", "fastbike"), ("fixed", None)
    ]  # fmt: skip
    post(client, editor(plan_id, day_id, "save"), {})
    assert len(day_legs(session, day_id)) == 4


def test_support_points_at_a_fixed_leg_stay_put(session: Session, brouter) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "anchor"), {"anchor": "0", "place": "50.0,3.99"})
    assert "vast stuk route" in client.get(editor(plan_id, day_id)).text
    post(client, editor(plan_id, day_id, "anchor/add"), {"place": "50.0,4.01"})
    assert "alleen op een getekend stuk" in client.get(editor(plan_id, day_id)).text
    assert brouter.call_count == 0 and kinds(session, day_id) == [("fixed", None)]


def test_legs_go_along_when_a_day_is_split_and_joined_again(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    stretch = {"start": "50.0,4.005", "end": "50.0,4.015", "via": "50.003,4.01"}
    post(client, editor(plan_id, day_id, "reroute"), stretch)
    post(client, editor(plan_id, day_id, "save"), {})
    day = session.get(PlanDay, day_id)
    second = split_day(
        session, day, (50.003, 4.01), SPLITTING
    )  # at the support point on the detour
    assert [leg.kind for leg in day_legs(session, day_id)] == ["fixed", "routed"]
    assert [leg.kind for leg in day_legs(session, second.id)] == ["routed", "fixed"]
    join_with_next(session, day, JOINING)
    assert [leg.kind for leg in day_legs(session, day_id)] == ["fixed", "routed", "routed", "fixed"]


def test_the_editor_page_gets_json_and_its_sidebar_alone(session: Session, brouter) -> None:
    plan_id, day_id = drawn_day(session)
    client = admin_client(session)
    form = {"side": "end", "place": "49.99,4.02", "csrf_token": csrf_from(client, "/plans")}
    live = {"accept": "application/json"}
    done = client.post(editor(plan_id, day_id, "extend"), data=form, headers=live)
    refused = client.post(
        editor(plan_id, day_id, "anchor"), data=form | {"anchor": "9"}, headers=live
    )
    undone = client.post(editor(plan_id, day_id, "undo"), data=form, headers=live)
    assert (done.status_code, done.json()) == (200, {"error": None})
    assert (refused.status_code, refused.json()) == (
        400,
        {"error": "Kies een steunpunt op de route."},
    )
    assert undone.json() == {"error": None}
    panel = client.get(editor(plan_id, day_id, "panel")).text
    assert 'data-can-undo="False"' in panel and 'data-can-redo="True"' in panel
    assert "<html" not in panel and "Alle wijzigingen zijn ongedaan gemaakt" in panel
