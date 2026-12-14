"""Alternatives of a day's route: only the owner of a route (or of the plan) changes it, others
copy it; the owner of the day's route chooses an alternative, and what is replaced or taken
away goes to the archive of the plan."""

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import (
    PlanArchivedRoute,
    PlanDay,
    PlanDayAlternative,
    PlanRouteVersion,
    User,
)
from move.db.queries.plan_days import day_rows
from move.db.queries.plans import create_plan
from move.planning.import_gpx import import_files
from tests.editor_helpers import ends
from tests.gpx_helpers import TWO_DAYS
from tests.test_web_plans import post
from tests.user_helpers import client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
DAY_ONE_ENDS = (4.0, 4.02)  # day 1 runs east along latitude 50


@dataclass
class SharedDay:
    """A plan of 'maker' shared with 'maatje', its first day, and both logged in."""

    plan_id: int
    day_id: int
    maker: TestClient
    friend: TestClient

    def url(self, path: str = "") -> str:
        """A URL of the day."""
        return f"/plans/{self.plan_id}/days/{self.day_id}{path}"


def shared_day(session: Session) -> SharedDay:
    """The plan with its two days, made by 'maker' and shared with 'maatje'."""
    maker, friend = new_user(session, "maker"), new_user(session, "maatje")
    plan = create_plan(session, "Samen", maker.id)
    import_files(session, plan.id, [("reis.gpx", TWO_DAYS)], "maker", maker.id)
    maker_client = client_as(session, "maker")
    post(maker_client, f"/plans/{plan.id}/sharing", {f"member_{friend.id}": "on"})
    first = day_rows(session, plan.id)[0].id
    return SharedDay(plan.id, first, maker_client, client_as(session, "maatje"))


def friends_copy(session: Session, shared: SharedDay) -> int:
    """'maatje' copies the day's route and turns the copy around; the id of the copy."""
    response = post(shared.friend, shared.url("/alternatives"), {})
    assert response.status_code == 303 and response.headers["location"].endswith("/editor")
    alternative_url = response.headers["location"].removesuffix("/editor")
    post(shared.friend, alternative_url + "/editor/reverse", {})
    post(shared.friend, alternative_url + "/editor/save", {})
    return int(alternative_url.rsplit("/", 1)[1])


def archived(session: Session, plan_id: int) -> list[tuple[str, str]]:
    """(reason, name) of the plan's archive, oldest first."""
    query = select(PlanArchivedRoute).where(PlanArchivedRoute.plan_id == plan_id)
    return [(row.reason, row.name) for row in session.scalars(query.order_by("id"))]


def test_only_the_owner_changes_the_route_of_the_day(session: Session) -> None:
    shared = shared_day(session)
    assert shared.friend.get(shared.url("/editor")).status_code == 403
    assert post(shared.friend, shared.url("/editor/reverse"), {}).status_code == 403
    assert post(shared.friend, shared.url("/delete"), {}).status_code == 403
    page = shared.friend.get(shared.url()).text
    assert "Route van maker" in page and "Kopiëren en bewerken" in page
    assert "✏ Route bewerken" not in page
    assert shared.maker.get(shared.url("/editor")).status_code == 200


def test_a_copy_is_changed_on_its_own(session: Session) -> None:
    shared = shared_day(session)
    alternative_id = friends_copy(session, shared)
    session.expire_all()
    alternative = session.get(PlanDayAlternative, alternative_id)
    assert alternative.name == "maatje: Dag 1"
    assert ends(session, alternative.route) == DAY_ONE_ENDS[::-1]
    assert ends(session, session.get(PlanDay, shared.day_id).route) == DAY_ONE_ENDS
    other = shared.url(f"/alternatives/{alternative_id}/editor")
    assert shared.maker.get(other).status_code == 200  # the plan's owner may
    page = shared.maker.get(shared.url()).text
    assert "maatje: Dag 1" in page and "Gebruiken als route van de dag" in page


def test_choosing_a_copy_archives_the_old_route(session: Session) -> None:
    shared = shared_day(session)
    alternative_id = friends_copy(session, shared)
    refused = post(shared.friend, shared.url(f"/alternatives/{alternative_id}/choose"), {})
    assert refused.status_code == 303 and archived(session, shared.plan_id) == []
    post(shared.maker, shared.url(f"/alternatives/{alternative_id}/choose"), {})
    session.expire_all()
    day = session.get(PlanDay, shared.day_id)
    assert ends(session, day.route) == DAY_ONE_ENDS[::-1]
    assert day.route_owner_id == session.scalar(select(User.id).where(User.username == "maatje"))
    assert archived(session, shared.plan_id) == [("replaced", "Dag 1")]
    assert session.get(PlanDayAlternative, alternative_id) is None
    versions = select(PlanRouteVersion).where(PlanRouteVersion.alternative_id.is_not(None))
    assert list(session.scalars(versions)) == []
    assert shared.friend.get(shared.url("/editor")).status_code == 200  # now hers


def test_taking_a_copy_away_and_deleting_a_day_keep_them_in_the_archive(session: Session) -> None:
    shared = shared_day(session)
    first = friends_copy(session, shared)
    friends_copy(session, shared)
    assert post(shared.maker, shared.url(f"/alternatives/{first}/delete"), {}).status_code == 303
    assert archived(session, shared.plan_id) == [("removed", "maatje: Dag 1")]
    session.get(PlanDay, shared.day_id).notes = "Camping de Kei"
    post(shared.maker, shared.url("/delete"), {})
    reasons = [reason for reason, _ in archived(session, shared.plan_id)]
    assert reasons == ["removed", "deleted", "deleted"]
    query = select(PlanArchivedRoute.notes).where(PlanArchivedRoute.name == "Dag 1")
    assert session.scalar(query) == "Camping de Kei"


def archive_two(session: Session, shared: SharedDay) -> tuple[int, int]:
    """'maatje' takes her copy away and 'maker' deletes the day: the two archived ids."""
    alternative_id = friends_copy(session, shared)
    post(shared.friend, shared.url(f"/alternatives/{alternative_id}/delete"), {})
    post(shared.maker, shared.url("/delete"), {})
    rows = session.scalars(select(PlanArchivedRoute.id).order_by(PlanArchivedRoute.id))
    friends, makers = rows
    return friends, makers


def test_the_archive_page_lists_and_only_the_owner_deletes(session: Session) -> None:
    shared = shared_day(session)
    _, makers = archive_two(session, shared)
    archive_url = f"/plans/{shared.plan_id}/archive"
    page = shared.friend.get(archive_url).text
    assert "Weggehaald" in page and "Verwijderde dag" in page
    assert "dag bestaat niet meer" in page
    assert post(shared.friend, f"{archive_url}/{makers}/delete", {}).status_code == 403
    gpx = shared.friend.get(f"{archive_url}/{makers}/gpx")
    assert gpx.status_code == 200 and "<trkpt" in gpx.text
    assert post(shared.maker, f"{archive_url}/{makers}/delete", {}).status_code == 303
    assert archived(session, shared.plan_id) == [("removed", "maatje: Dag 1")]


def test_archived_routes_come_back_as_a_day_or_an_alternative(session: Session) -> None:
    shared = shared_day(session)
    friends, makers = archive_two(session, shared)
    archive_url = f"/plans/{shared.plan_id}/archive"
    post(shared.friend, f"{archive_url}/{makers}/day", {})
    assert [day.name for day in day_rows(session, shared.plan_id)] == ["Dag 2", "Dag 1"]
    second_day = day_rows(session, shared.plan_id)[0].id
    post(shared.friend, f"{archive_url}/{friends}/alternative", {"day_id": str(second_day)})
    assert archived(session, shared.plan_id) == []
    query = select(PlanDayAlternative.day_id)
    assert list(session.scalars(query)) == [second_day]
    map_data = shared.friend.get(f"/api{archive_url}/map").json()
    assert map_data["archived"] == [] and len(map_data["days"]) == 2


def test_splitting_and_joining_archive_the_routes_and_alternatives(session: Session) -> None:
    shared = shared_day(session)
    friends_copy(session, shared)
    response = post(shared.maker, shared.url("/split"), {"lat": "50.0", "lon": "4.01"})
    assert response.status_code == 303
    assert archived(session, shared.plan_id) == [("split", "Dag 1"), ("split", "maatje: Dag 1")]
    post(shared.maker, shared.url("/join"), {})
    reasons = [reason for reason, _ in archived(session, shared.plan_id)]
    assert reasons == ["split", "split", "joined", "joined"]


def test_the_maps_show_the_day_route_and_the_other_alternatives(session: Session) -> None:
    shared = shared_day(session)
    first, second = friends_copy(session, shared), friends_copy(session, shared)
    day_map = shared.maker.get(f"/api/plans/{shared.plan_id}/map?day={shared.day_id}").json()
    assert [line["id"] for line in day_map["alternatives"]] == [first, second]
    assert day_map["alternatives"][0]["owner"] == "maatje"
    editor_map = shared.friend.get(f"/api{shared.url(f'/alternatives/{first}/editor/map')}").json()
    assert [line["id"] for line in editor_map["alternatives"]] == [second]
    assert editor_map["day_route"][0] == [50.0, 4.0]  # the day's own route, not turned around
    own_map = shared.maker.get(f"/api{shared.url('/editor/map')}").json()
    assert own_map["day_route"] is None and len(own_map["alternatives"]) == 2


def test_the_archive_leads_back_to_the_day_it_was_opened_from(session: Session) -> None:
    shared = shared_day(session)
    archive_url = f"/plans/{shared.plan_id}/archive"
    assert f'href="{archive_url}?day={shared.day_id}"' in shared.friend.get(shared.url()).text
    page = shared.friend.get(f"{archive_url}?day={shared.day_id}").text
    assert f'<a href="{shared.url()}">← 1. Dag 1</a>' in page
    assert "plan_street_view.js" in page
    assert shared.url() not in shared.friend.get(archive_url).text
