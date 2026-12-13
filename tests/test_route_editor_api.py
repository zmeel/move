"""The data of the route editor: the route being edited on the map, in the profile and with its
surface, in the shapes the page of a day uses."""

import re

import pytest
from sqlalchemy.orm import Session

from tests.editor_helpers import editor, first_day
from tests.test_web_plans import post
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def test_the_map_shows_the_route_being_edited_and_the_saved_one_grey(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    url = f"/api{editor(plan_id, day_id, 'map')}"
    plain = client.get(url).json()
    assert plain["previous_route"] is None and len(plain["other_days"]) == 1
    assert plain["days"][0]["coordinates"][0] == [50.0, 4.0]
    post(client, editor(plan_id, day_id, "reverse"), {})
    changed = client.get(url).json()
    assert changed["days"][0]["coordinates"][0] == [50.0, 4.02]
    assert changed["previous_route"][0] == [50.0, 4.0]
    assert changed["days"][0]["distance_m"] == plain["days"][0]["distance_m"]


def test_the_profile_and_surface_follow_the_route_being_edited(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "reverse"), {})
    profile = client.get(f"/api{editor(plan_id, day_id, 'profile')}").json()["days"][0]
    assert profile["points"][0][3] == pytest.approx(4.02) and profile["start_m"] == 0
    surfaces = client.get(f"/api{editor(plan_id, day_id, 'surfaces')}").json()["days"][0]
    assert surfaces["status"] == "done"
    assert [stretch["surface"] for stretch in surfaces["stretches"]] == ["paved", "gravel"]
    assert surfaces["stretches"][0]["start_m"] == 0
    assert surfaces["stretches"][1]["end_m"] == pytest.approx(profile["end_m"], abs=1)


def test_the_editor_page_shows_the_numbers_and_the_versions(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    page = client.get(editor(plan_id, day_id)).text
    assert "Geen wijzigingen" in page and "Nog niets veranderd" in page
    post(client, editor(plan_id, day_id, "trim"), {"place": "50.0,4.015", "side": "end"})
    page = client.get(editor(plan_id, day_id)).text
    assert "1,1 km" in page and "−0,4 km" in page and "Route vóór het bewerken" in page
    assert "Gravel 67" in page  # by metres: 0.01 of 0.015 degree


def summary_of(html: str, element_id: str) -> str:
    """The numbers of the bar at the bottom of a phone, as text without tags."""
    start = html.index(f'id="{element_id}"')
    inner = html[
        html.index(">", start) + 1 : html.index("</", html.index("editor-change-inline", start))
    ]
    return " ".join(re.sub(r"<[^>]+>", " ", inner).split())


def test_the_phone_bar_shows_distance_and_climbing_with_their_change(session: Session) -> None:
    plan_id, day_id = first_day(session)
    client = admin_client(session)
    post(client, editor(plan_id, day_id, "trim"), {"place": "50.0,4.015", "side": "end"})
    page = client.get(editor(plan_id, day_id)).text
    panel = client.get(editor(plan_id, day_id, "panel")).text
    assert summary_of(page, "editor-summary").startswith("1,1 km −0,4 km")
    assert summary_of(panel, "editor-summary-next").startswith("1,1 km −0,4 km")
    assert 'class="editor-discard-here"' in panel
