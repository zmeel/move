"""A user who sees only the map and the plans: no accounts, no analyses, all routes on the map."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.accounts import create_account
from move.db.queries.users import find_user
from tests.geo_helpers import add_route_workout, east_line
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
ROUTE_LENGTH_M = 500.0
ROUTES_APART_M = 2_000.0
CLOSED_PAGES = (
    "/workouts",
    "/analyses",
    "/competition",
    "/spinning",
    "/accounts",
    "/accounts/new",
    "/settings",
    "/docs",
    "/api/workouts",
    "/api/analyses/load",
)


@pytest.fixture
def two_routes(session: Session) -> list[int]:
    """One workout of the admin and one of user 'piet', and the planner 'kees'."""
    piet = new_user(session, "piet")
    admin_account = create_account(session, "Mijn account", "fake-key").id
    piet_account = create_account(session, "Piets account", "fake-key", piet.id).id
    piet_route = east_line(ROUTE_LENGTH_M, north_m=ROUTES_APART_M)
    new_user(session, "kees", map_and_plans_only=True)
    return [
        add_route_workout(session, admin_account, east_line(ROUTE_LENGTH_M), day=1),
        add_route_workout(session, piet_account, piet_route, day=2),
    ]


def test_the_map_shows_the_routes_of_everyone_without_workout_links(session, two_routes) -> None:
    client = client_as(session, "kees")
    assert client.get("/api/map/summary").json()["route_count"] == len(two_routes)
    assert 'data-workout-links="false"' in client.get("/map").text


def test_the_menu_has_only_map_plans_and_password(session: Session, two_routes) -> None:
    menu = client_as(session, "kees").get("/plans").text.split('id="main-menu"')[1]
    menu = menu.split("</nav>")[0]
    for shown in ('href="/map"', 'href="/plans"', 'href="/password"'):
        assert shown in menu
    for hidden in ("/workouts", "/analyses", "/competition", "/accounts", "/settings"):
        assert f'href="{hidden}"' not in menu


def test_every_other_page_is_closed_and_the_start_page_is_the_plans(session, two_routes) -> None:
    client = client_as(session, "kees")
    for page in (*CLOSED_PAGES, f"/workouts/{two_routes[0]}"):
        assert client.get(page, follow_redirects=False).status_code == 403, page
    start = client.get("/", follow_redirects=False)
    assert start.status_code == 303 and start.headers["location"] == "/plans"
    assert client.get("/plans").status_code == 200


def test_see_all_does_not_open_the_competition(session: Session, two_routes) -> None:
    find_user(session, "kees").can_see_all = True
    session.flush()
    assert client_as(session, "kees").get("/competition").status_code == 403


def test_the_planner_takes_part_in_nothing(session: Session, two_routes) -> None:
    page = admin_client(session).get("/competition").text
    assert "Piets account" in page and "kees" not in page
