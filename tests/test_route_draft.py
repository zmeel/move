"""The concept of the route editor: steps that are undone and done again, thrown away or saved,
saved versions put back, and the last save undone on the page of a day."""

import pytest
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanRouteVersion
from move.db.queries.route_versions import day_versions, keep_newest_saved
from move.planning.day_edits import split_day
from move.planning.route_saving import joined_labels
from tests.archive_helpers import SPLITTING
from tests.editor_helpers import editor, ends, first_day, surface_classes, working
from tests.test_surface_lookup import surfaces_of
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
CUT_END = {"place": "50.0,4.015", "side": "end"}


def kinds(session: Session, day_id: int) -> list[tuple[str, str]]:
    """(kind, label) of every version of the day, oldest first."""
    session.expire_all()
    return [(row.kind, row.label) for row in day_versions(session, day_id)]


def two_steps(session: Session) -> tuple[int, int, object]:
    """Day 1 turned around (4.02 to 4.00) and its end cut off at 4.015 in the editor."""
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "reverse"), {})
    post(client, editor(plan_id, day_id, "trim"), CUT_END)
    return plan_id, day_id, client


def test_the_first_step_keeps_the_route_of_the_day_as_a_version(session: Session) -> None:
    _plan_id, day_id, _client = two_steps(session)
    assert [kind for kind, _label in kinds(session, day_id)] == ["saved", "draft", "draft"]
    assert kinds(session, day_id)[0][1] == "Route vóór het bewerken"
    assert ends(session, working(session, day_id).route) == (4.02, 4.015)
    assert ends(session, session.get(PlanDay, day_id).route) == (4.0, 4.02)  # not yet saved


def test_undo_and_redo_step_back_and_forth(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    post(client, editor(plan_id, day_id, "undo"), {})
    assert ends(session, working(session, day_id).route) == (4.02, 4.0)
    assert kinds(session, day_id)[-1][0] == "undone"
    assert 'class="undone"' in client.get(editor(plan_id, day_id)).text
    post(client, editor(plan_id, day_id, "redo"), {})
    assert ends(session, working(session, day_id).route) == (4.02, 4.015)


def test_a_new_step_after_an_undo_cannot_bring_the_undone_one_back(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    post(client, editor(plan_id, day_id, "undo"), {})
    post(client, editor(plan_id, day_id, "reverse"), {})
    assert [kind for kind, _label in kinds(session, day_id)] == ["saved", "draft", "draft"]
    assert ends(session, working(session, day_id).route) == (4.0, 4.02)


def test_throwing_away_leaves_the_day_as_it_was(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    response = post(client, editor(plan_id, day_id, "discard"), {})
    assert response.headers["location"] == f"/plans/{plan_id}/days/{day_id}"
    assert kinds(session, day_id) == [("saved", "Route vóór het bewerken")]
    assert ends(session, working(session, day_id).route) == (4.0, 4.02)
    assert surface_classes(working(session, day_id)) == ["gravel", "paved"]


def test_saving_makes_one_version_of_the_steps(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    post(client, editor(plan_id, day_id, "save"), {})
    assert kinds(session, day_id) == [
        ("saved", "Route vóór het bewerken"),
        ("saved", "Omgedraaid · Ingekort bij het eind: −1,1 km"),
    ]
    day = session.get(PlanDay, day_id)
    assert ends(session, day.route) == (4.02, 4.015) and day.surface_status == "done"
    assert [row[2] for row in surfaces_of(session, day_id)] == ["paved"]  # 4.02 to 4.015


def test_a_saved_version_comes_back_as_a_new_step(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    post(client, editor(plan_id, day_id, "save"), {})
    first = day_versions(session, day_id)[0]
    post(client, editor(plan_id, day_id, "restore"), {"version": str(first.id)})
    assert kinds(session, day_id)[-1][1].startswith("Versie van ")
    assert ends(session, working(session, day_id).route) == (4.0, 4.02)
    assert surface_classes(working(session, day_id)) == ["gravel", "paved"]
    post(client, editor(plan_id, day_id, "restore"), {"version": "999999"})
    assert "bestaat niet meer" in client.get(editor(plan_id, day_id)).text


def test_the_page_of_a_day_undoes_the_last_save(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    post(client, editor(plan_id, day_id, "save"), {})
    assert client.get(f"/api/plans/{plan_id}/map", params={"day": day_id}).json()["previous_route"]
    post(client, f"/plans/{plan_id}/days/{day_id}/route/undo", {})
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    assert ends(session, day.route) == (4.0, 4.02) and len(kinds(session, day_id)) == 1
    assert [row[2] for row in surfaces_of(session, day_id)] == ["gravel", "paved"]
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "vorige versie van de route is teruggezet" in page
    assert "Vorige versie terugzetten" not in page


def test_no_last_save_is_undone_while_a_concept_is_open(session: Session) -> None:
    plan_id, day_id, client = two_steps(session)
    post(client, editor(plan_id, day_id, "save"), {})
    post(client, editor(plan_id, day_id, "reverse"), {})
    page = client.get(f"/plans/{plan_id}/days/{day_id}").text
    assert "concept met wijzigingen" in page and "Vorige versie terugzetten" not in page
    post(client, f"/plans/{plan_id}/days/{day_id}/route/undo", {})
    assert "geen vorige versie" in client.get(f"/plans/{plan_id}/days/{day_id}").text


def test_a_split_forgets_the_versions(session: Session) -> None:
    _plan_id, day_id, _client = two_steps(session)
    day = session.get(PlanDay, day_id)
    split_day(session, day, (50.0, 4.01), SPLITTING)
    assert kinds(session, day_id) == []


def test_at_most_twenty_saved_versions_are_kept(session: Session) -> None:
    _plan_id, day_id = first_day(session)
    route = session.get(PlanDay, day_id).route
    for number in range(22):
        session.add(PlanRouteVersion(day_id=day_id, kind="saved", label=str(number), route=route))
    session.flush()
    keep_newest_saved(session, day_id, 20)
    assert [label for _kind, label in kinds(session, day_id)] == [str(n) for n in range(2, 22)]


def test_long_labels_are_cut_with_an_ellipsis() -> None:
    assert joined_labels(["Omgedraaid", "Verlegd"]) == "Omgedraaid · Verlegd"
    label = joined_labels(["Verlegd: 18,7 km → 17,5 km"] * 20)
    assert len(label) == 200 and label.endswith("…")
