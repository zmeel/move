"""The planning overview (all plans on a map, start a new one) and a plan's elevation profile."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from move.db.queries.plans import create_plan
from tests.test_web_plans import post, start_plan
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def test_overview_lists_and_maps_only_the_plans_one_may_see(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    create_plan(session, "Van iemand anders", new_user(session, "ander").id)
    session.commit()
    page = client.get("/plans")
    assert page.status_code == 200
    assert f'href="/plans/{plan_id}"' in page.text and "2 dagen" in page.text
    assert "Nieuwe planning" in page.text and "Van iemand anders" not in page.text
    plans = client.get("/api/plans/overview").json()["plans"]
    assert [plan["name"] for plan in plans] == ["Ardennen"]
    assert len(plans[0]["lines"]) == 2 and plans[0]["lines"][0][0] == [50.0, 4.0]


def test_new_plan_with_an_empty_name_shows_the_overview_again(session: Session) -> None:
    client = admin_client(session)
    response = post(client, "/plans", {"name": " "})
    assert response.status_code == 400
    assert "Nieuwe planning" in response.text and 'id="plans-map"' in response.text


def test_plan_page_links_back_and_has_an_elevation_profile(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    page = client.get(f"/plans/{plan_id}").text
    assert "Alle planningen" in page and 'id="plan-profile"' in page
    assert "Nieuwe planning" not in page
    days = client.get(f"/api/plans/{plan_id}/profile").json()["days"]
    first_length_m = round(day_rows(session, plan_id)[0].distance_m)
    assert [day["start_m"] for day in days] == [0, first_length_m]
    assert [point[1] for point in days[0]["points"]] == [10.0, 20.0, 12.0]
    assert days[1]["points"][0][0] == first_length_m  # day 2 continues where day 1 ended


def test_profile_of_a_plan_one_may_not_see_is_not_found(session: Session) -> None:
    plan = create_plan(session, "Geheim", None)
    new_user(session, "nieuwsgierig")
    client = client_as(session, "nieuwsgierig")
    assert client.get(f"/api/plans/{plan.id}/profile").status_code == 404
