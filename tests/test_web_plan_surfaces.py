"""The surface of plan routes on the pages: map data, the day's shares and looking it up again."""

import pytest
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from tests.test_surface_lookup import two_day_plan, with_known_surface
from tests.test_web_plans import post
from tests.user_helpers import admin_client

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


def test_the_day_page_shows_the_shares_and_can_look_it_up_again(session: Session) -> None:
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
