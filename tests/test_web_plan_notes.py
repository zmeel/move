"""Notes of a plan and of a day: saving, ticking a task on the page, preview, split and join."""

import pytest
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries.plan_days import day_rows
from tests.test_web_plans import post, start_plan
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]

PACKING = "Paklijst\n\n- [ ] tent\n- [x] kachel"


def day_notes(session: Session, day_id: int) -> PlanDay:
    """The day as stored now, not as this session remembers it."""
    day = session.get(PlanDay, day_id)
    session.refresh(day)
    return day


def test_a_day_has_its_own_notes_shown_formatted(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first = day_rows(session, plan_id)[0]
    url = f"/plans/{plan_id}/days/{first.id}"
    saved = post(
        client,
        f"{url}/notes",
        {"notes": "**Camping Zonneweide** gereserveerd", "notes_version": "0"},
    )
    assert saved.headers["location"] == f"{url}#notes"
    assert "<strong>Camping Zonneweide</strong> gereserveerd" in client.get(url).text
    plan_page = client.get(f"/plans/{plan_id}").text
    assert (
        "Zonneweide" not in plan_page
        and f'days/{first.id}#notes" class="day-notes-mark"' in plan_page
    )
    assert plan_page.count("day-notes-mark") == 1
    late = post(client, f"{url}/notes", {"notes": "Hotel", "notes_version": "0"})
    assert late.status_code == 409 and "intussen opgeslagen" in late.text


def test_only_notes_with_text_mark_the_day_in_the_list(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    second = day_rows(session, plan_id)[1]
    post(
        client, f"/plans/{plan_id}/days/{second.id}/notes", {"notes": " \n ", "notes_version": "0"}
    )
    assert [day.has_notes for day in day_rows(session, plan_id)] == [False, False]
    assert "day-notes-mark" not in client.get(f"/plans/{plan_id}").text


def test_a_task_is_ticked_without_the_editor(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    post(client, f"/plans/{plan_id}/notes", {"notes": PACKING, "notes_version": "0"})
    ticked = post(
        client, f"/plans/{plan_id}/notes/task", {"line": "2", "done": "1", "notes_version": "1"}
    )
    assert ticked.json() == {"version": 2, "notes": "Paklijst\n\n- [x] tent\n- [x] kachel"}
    old = post(
        client, f"/plans/{plan_id}/notes/task", {"line": "3", "done": "0", "notes_version": "1"}
    )
    assert old.status_code == 409 and "intussen gewijzigd" in old.json()["error"]
    no_task = post(
        client, f"/plans/{plan_id}/notes/task", {"line": "0", "done": "1", "notes_version": "2"}
    )
    assert no_task.status_code == 400


def test_a_task_of_a_day_is_ticked_on_the_page_of_the_day(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    url = f"/plans/{plan_id}/days/{day_rows(session, plan_id)[1].id}"
    post(client, f"{url}/notes", {"notes": PACKING, "notes_version": "0"})
    assert 'data-line="3" checked' in client.get(url).text
    post(client, f"{url}/notes/task", {"line": "3", "done": "0", "notes_version": "1"})
    assert day_notes(session, day_rows(session, plan_id)[1].id).notes.endswith("- [ ] kachel")


def test_the_preview_shows_markdown_safely(session: Session) -> None:
    client = admin_client(session)
    answer = post(client, "/notes/preview", {"notes": "## Kop\n<b>x</b>"})
    assert answer.text == "<h2>Kop</h2>\n<p>&lt;b&gt;x&lt;/b&gt;</p>\n"


def test_joining_days_keeps_the_notes_of_both(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first, second = day_rows(session, plan_id)
    for day, text in ((first, "Camping A"), (second, "Bakker B")):
        post(client, f"/plans/{plan_id}/days/{day.id}/notes", {"notes": text, "notes_version": "0"})
    post(client, f"/plans/{plan_id}/days/{first.id}/join", {})
    joined = day_notes(session, first.id)
    assert (joined.notes, joined.notes_version) == ("Camping A\n\nBakker B", 2)


def test_splitting_a_day_keeps_its_notes_on_the_first_part(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first = day_rows(session, plan_id)[0]
    post(
        client,
        f"/plans/{plan_id}/days/{first.id}/notes",
        {"notes": "Camping A", "notes_version": "0"},
    )
    post(client, f"/plans/{plan_id}/days/{first.id}/split", {"lat": "50", "lon": "4.01"})
    parts = day_rows(session, plan_id)[:2]
    assert [day_notes(session, part.id).notes for part in parts] == ["Camping A", ""]
