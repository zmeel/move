"""A new day from a stretch of an inspiration route (Nieuwe dag tekenen), through BRouter
(mocked)."""

import pytest
import respx
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.inspiration import own_inspirations, show_in_plan
from move.db.queries.plan_days import day_rows
from move.db.queries.plans import create_plan
from move.db.queries.route_versions import day_legs
from move.planning.import_inspiration import import_inspirations
from tests.editor_helpers import brouter_direct, editor, lonlats_sent
from tests.inspiration_helpers import FAR_FILE, LONG_FILE, STAGES_M
from tests.test_reroute import BROUTER_URL
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
# From halfway stage 1 to halfway stage 2, over the gap from 50.1 to 50.2.
OVER_THE_GAP = {"start": "50.05,4.0", "end": "50.25,4.0"}


@pytest.fixture(autouse=True)
def brouter(monkeypatch: pytest.MonkeyPatch) -> respx.Route:
    """BRouter at a test address, going over a bend from each first point to the last."""
    monkeypatch.setenv("MOVE_BROUTER_URL", BROUTER_URL)
    get_settings.cache_clear()
    with respx.mock:
        yield respx.get(BROUTER_URL).mock(side_effect=brouter_direct())


def empty_plan(session: Session, file: tuple[str, bytes]) -> tuple[int, dict[str, str]]:
    """A plan without days that shows the route of the file; its id and the route's field."""
    plan = create_plan(session, "Langs het pad", None)
    import_inspirations(session, [file], None)
    own_id = own_inspirations(session, None)[0].id
    show_in_plan(session, plan.id, own_id)
    session.commit()
    return plan.id, {"inspiration_id": str(own_id)}


def test_the_stretch_becomes_a_day_with_the_gap_filled(session: Session, brouter) -> None:
    plan_id, own = empty_plan(session, LONG_FILE)
    response = post(admin_client(session), f"/plans/{plan_id}/draw", own | OVER_THE_GAP)
    (row,) = day_rows(session, plan_id)
    assert response.headers["location"] == editor(plan_id, row.id)
    day = session.get(PlanDay, row.id)
    assert (day.name, day.source_file) == ("langpad", "inspiratie: langpad")
    assert (day.has_elevation, day.surface_status) == (True, "pending")
    assert [leg.kind for leg in day_legs(session, row.id)] == ["fixed", "routed", "fixed"]
    assert lonlats_sent(brouter.calls.last.request) == [(4.0, 50.1), (4.0, 50.2)]


def test_a_route_without_elevations_makes_a_day_without(session: Session) -> None:
    plan_id, own = empty_plan(session, FAR_FILE)
    fields = own | {"start": "52.02,6.0", "end": "52.05,6.0"}
    post(admin_client(session), f"/plans/{plan_id}/draw", fields)
    (row,) = day_rows(session, plan_id)
    assert row.ascent_m is None
    assert row.distance_m == pytest.approx(0.03 * STAGES_M / 0.3, rel=0.002)


def test_the_page_shows_the_stretch_before_it_becomes_a_day(session: Session, brouter) -> None:
    plan_id, own = empty_plan(session, LONG_FILE)
    client = admin_client(session)
    url = f"/api/plans/{plan_id}/draw/stretch"
    data = client.get(url, params=own | OVER_THE_GAP).json()
    assert data["coordinates"] == [[[50.05, 4.0], [50.1, 4.0]], [[50.2, 4.0], [50.25, 4.0]]]
    assert data["length_m"] == pytest.approx(STAGES_M / 3, rel=0.002)  # without the gap
    aside = client.get(url, params=own | {"start": "50.05,4.1", "end": "50.25,4.0"})
    assert aside.status_code == 400 and "gele band" in aside.json()["error"]
    assert brouter.call_count == 0 and day_rows(session, plan_id) == []


def test_the_draw_page_can_offer_the_stretch(session: Session) -> None:
    plan_id, _ = empty_plan(session, LONG_FILE)
    page = admin_client(session).get(f"/plans/{plan_id}/draw").text
    assert 'name="inspiration_id"' in page and "Weg zoeken met BRouter" in page
