"""Inkorten and Omdraaien in the route editor: cut off the start or the end at a place on the
route, or turn the route around; the surface follows."""

import pytest
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries.route_geometry import length_m
from move.planning.surfaces import SurfaceStretch
from tests.editor_helpers import editor, ends, first_day, surface_classes, working
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
METRES_PER_DEGREE_AT_50_N = 71_700  # of longitude, roughly: day 1 is 0.02 degree long
CUT_AT = {"place": "50.0,4.015"}


def test_the_preview_measures_both_sides_of_the_place(session: Session) -> None:
    plan_id, day_id = first_day(session)
    data = admin_client(session).get(f"/api{editor(plan_id, day_id, 'trim')}", params=CUT_AT)
    assert data.json()["before_m"] == pytest.approx(0.015 * METRES_PER_DEGREE_AT_50_N, rel=0.01)
    assert data.json()["after_m"] == pytest.approx(0.005 * METRES_PER_DEGREE_AT_50_N, rel=0.01)


def test_cutting_off_the_end_keeps_the_start_and_its_surface(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "trim"), CUT_AT | {"side": "end"})
    route = working(session, day_id)
    assert ends(session, route.route) == (4.0, 4.015)
    # Gravel to 4.01 and asphalt after it: two thirds and one third of what is left.
    assert [(round(s.start_fraction, 3), round(s.end_fraction, 3), s.surface)
            for s in route.surfaces] == [(0.0, 0.667, "gravel"), (0.667, 1.0, "paved")]  # fmt: skip
    assert "Ingekort bij het eind: −0,4 km" in client.get(editor(plan_id, day_id)).text


def test_cutting_off_the_start_keeps_the_end(session: Session) -> None:
    plan_id, day_id = first_day(session)
    post(admin_client(session), editor(plan_id, day_id, "trim"), CUT_AT | {"side": "start"})
    route = working(session, day_id)
    assert ends(session, route.route) == (4.015, 4.02)
    assert surface_classes(route) == ["paved"]


def test_a_place_near_an_end_or_too_little_left_is_refused(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    near_end = client.get(f"/api{editor(plan_id, day_id, 'trim')}", params={"place": "50.0,4.0199"})
    assert near_end.status_code == 400 and "50 m" in near_end.json()["error"]
    post(
        client, editor(plan_id, day_id, "trim"), {"place": "50.0,4.001", "side": "end"}
    )  # 72 m left
    assert "minstens 100 m" in client.get(editor(plan_id, day_id)).text
    assert ends(session, working(session, day_id).route) == (4.0, 4.02)


def test_turning_around_swaps_start_end_climbing_and_surface(session: Session) -> None:
    plan_id, day_id = first_day(session)
    day = session.get(PlanDay, day_id)
    ascent_m, descent_m = day.ascent_m, day.descent_m
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "reverse"), {})
    assert surface_classes(working(session, day_id)) == ["paved", "gravel"]
    post(client, editor(plan_id, day_id, "save"), {})
    session.refresh(day)
    assert ends(session, day.route) == (4.02, 4.0) and day.surface_status == "done"
    assert (day.ascent_m, day.descent_m) == (pytest.approx(descent_m), pytest.approx(ascent_m))


def test_the_trimmed_route_is_measured_like_any_route(session: Session) -> None:
    plan_id, day_id = first_day(session)
    post(admin_client(session), editor(plan_id, day_id, "trim"), CUT_AT | {"side": "end"})
    trimmed_m = length_m(session, working(session, day_id).route)
    assert trimmed_m == pytest.approx(0.015 * METRES_PER_DEGREE_AT_50_N, rel=0.01)
    assert working(session, day_id).surfaces[0] == SurfaceStretch(
        0.0, pytest.approx(2 / 3), "gravel", "gravel"
    )
