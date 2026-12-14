"""What the pages say around alternatives and the archive: where a route went, whose a route is
and who may change it, and the way back from the archive to the day it was opened from."""

import pytest
from sqlalchemy.orm import Session

from move.db.models.plan_alternatives import MAX_ROUTE_NAME_LENGTH
from move.planning.alternatives import copy_name
from move.web.plan_day_routes import changers_text
from tests.test_plan_alternatives import friends_copy, shared_day
from tests.test_web_plans import post

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def test_a_copy_gets_a_name_of_its_own() -> None:
    assert copy_name("Dag 1", "maatje", set()) == "maatje: Dag 1"
    assert copy_name("maatje: Dag 1", "maatje", set()) == "maatje: Dag 1"
    taken = {"maatje: Dag 1", "maatje: Dag 1 (2)"}
    assert copy_name("Dag 1", "maatje", taken) == "maatje: Dag 1 (3)"
    longest = ("maatje: " + "x" * 300)[:MAX_ROUTE_NAME_LENGTH]
    second = copy_name("x" * 300, "maatje", {longest})
    assert len(second) == MAX_ROUTE_NAME_LENGTH and second.endswith("x (2)")


def test_who_may_change_a_route_is_named_once() -> None:
    both = "admin (eigenaar van de route en maker van de tocht)"
    assert changers_text("admin", "admin") == both
    apart = "maatje (eigenaar van de route) of admin (maker van de tocht)"
    assert changers_text("maatje", "admin") == apart


def test_a_removed_copy_says_where_it_went(session: Session) -> None:
    shared = shared_day(session)
    alternative_id = friends_copy(session, shared)
    alternative_url = shared.url(f"/alternatives/{alternative_id}")
    post(shared.friend, alternative_url + "/delete", {})
    page = shared.friend.get(shared.url()).text
    archive = f"/plans/{shared.plan_id}/archive?day={shared.day_id}"
    assert "maatje: Dag 1 staat nu in het archief." in page
    assert f'href="{archive}#archived-' in page and f'href="{archive}">🗄 Archief (1)' in page
    gone = shared.friend.get(alternative_url + "/editor", follow_redirects=False)
    assert gone.headers["location"] == shared.url("#alternatives")
    assert "Dit alternatief is er niet meer" in shared.friend.get(shared.url()).text


def test_the_archive_leads_back_to_the_day_it_was_opened_from(session: Session) -> None:
    shared = shared_day(session)
    archive_url = f"/plans/{shared.plan_id}/archive"
    page = shared.friend.get(f"{archive_url}?day={shared.day_id}").text
    assert f'<a href="{shared.url()}">← Terug naar Dag 1</a>' in page
    assert "plan_street_view.js" in page
    without_day = shared.friend.get(archive_url).text
    assert shared.url() not in without_day and "← Terug naar Samen" in without_day


def test_the_archive_keeps_the_way_back_after_a_form(session: Session) -> None:
    shared = shared_day(session)
    friends_copy(session, shared)
    page = shared.friend.get(shared.url()).text
    alternative_id = page.split('data-alternative-id="')[1].split('"')[0]
    post(shared.friend, shared.url(f"/alternatives/{alternative_id}/delete"), {})
    archive_url = f"/plans/{shared.plan_id}/archive"
    archived_id = shared.friend.get(archive_url).text.split('data-archived-id="')[1].split('"')[0]
    form = {"name": "Nieuwe naam", "from_day": str(shared.day_id)}
    response = post(shared.friend, f"{archive_url}/{archived_id}/name", form)
    assert response.headers["location"] == f"{archive_url}?day={shared.day_id}"
    assert "Naam wijzigen en definitief verwijderen" not in shared.friend.get(archive_url).text
