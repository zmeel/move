"""The surface of plan routes on the pages: map data, the day's shares and looking it up again."""

import pytest
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from move.db.queries.plans import create_plan
from tests.test_surface_lookup import two_day_plan, with_known_surface
from tests.test_web_plans import post
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def test_surfaces_come_per_day_with_distances_from_the_start(session: Session) -> None:
    plan = two_day_plan(session)
    first, second = with_known_surface(session, plan)
    data = admin_client(session).get(f"/api/plans/{plan.id}/surfaces").json()
    assert list(data["labels"]) == ["paved", "sett", "gravel", "unpaved", "unknown"]
    day_one, day_two = data["days"]
    assert [stretch["surface"] for stretch in day_one["stretches"]] == ["gravel", "paved"]
    gravel, paved = day_one["stretches"]
    assert gravel["start_m"] == 0 and abs(gravel["end_m"] - paved["start_m"]) <= 1
    assert gravel["coordinates"][0] == pytest.approx([50.0, 4.0], abs=1e-4)
    day_one_m = day_rows(session, plan.id)[0].distance_m
    assert day_two["stretches"][0]["start_m"] == pytest.approx(day_one_m, abs=1)
    assert (day_one["status"], day_two["id"]) == ("done", second)


def test_surfaces_of_one_day_start_at_zero_and_name_the_status(session: Session) -> None:
    plan = two_day_plan(session)
    second = day_rows(session, plan.id)[1]
    data = admin_client(session).get(f"/api/plans/{plan.id}/surfaces?day={second.id}").json()
    assert data["days"] == [{"id": second.id, "number": 2, "status": "pending", "stretches": []}]


def lookup_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn MOVE_SURFACE_LOOKUP on (it is off by default)."""
    monkeypatch.setenv("MOVE_SURFACE_LOOKUP", "true")
    get_settings.cache_clear()


def test_the_day_page_shows_the_shares_and_can_look_it_up_again(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lookup_on(monkeypatch)
    plan = two_day_plan(session)
    first, _ = with_known_surface(session, plan)
    client = admin_client(session)
    day_url = f"/plans/{plan.id}/days/{first}"
    assert "Asfalt / verhard 50&nbsp;%" in client.get(day_url).text
    again = post(client, f"{day_url}/surface", {})
    assert again.headers["location"] == day_url
    day = session.get(PlanDay, first)
    session.refresh(day)
    assert (day.surface_status, day.surface_attempts) == ("pending", 0)
    page = client.get(day_url).text
    assert "De ondergrond wordt opnieuw opgehaald." in page
    assert "wordt opgehaald uit OpenStreetMap" in page and "Ondergrond opnieuw ophalen" not in page


def test_without_the_lookup_the_pages_say_it_is_off(session: Session) -> None:
    plan = two_day_plan(session)
    first, second = (row.id for row in day_rows(session, plan.id))
    client = admin_client(session)
    page = client.get(f"/plans/{plan.id}/days/{first}").text
    assert "Ondergrond ophalen staat uit" in page and f"/days/{first}/surface" not in page
    assert client.get(f"/api/plans/{plan.id}/surfaces").json()["lookup"] is False


def test_only_who_sees_the_plan_gets_its_surface_or_asks_for_it(session: Session) -> None:
    plan = two_day_plan(session)
    first = day_rows(session, plan.id)[0].id
    other = create_plan(session, "Ander", None)
    admin = admin_client(session)
    assert admin.get(f"/api/plans/{other.id}/surfaces?day={first}").json()["days"] == []
    assert post(admin, f"/plans/{other.id}/days/{first}/surface", {}).status_code == 404
    unsafe = admin.post(f"/plans/{plan.id}/days/{first}/surface", follow_redirects=False)
    assert unsafe.status_code == 403  # no CSRF token
    new_user(session, "vreemde")
    stranger = client_as(session, "vreemde")
    assert stranger.get(f"/api/plans/{plan.id}/surfaces").status_code == 404
