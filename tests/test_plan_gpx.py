"""Downloading a plan, or one of its days, as GPX."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from move.db.queries.plan_waypoints import add_waypoint
from move.planning.gpx import parse_gpx
from tests.test_surface_lookup import two_day_plan
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
FAR_AWAY = {"category": "bakery", "name": "Bakker ver weg", "lat": 51.0, "lon": 4.0}


def plan_with_far_waypoint(session: Session) -> int:
    """The two-day plan (a camping between the days) and a bakery 100 km north."""
    plan = two_day_plan(session)
    add_waypoint(session, plan.id, FAR_AWAY, "admin")
    return plan.id


def test_the_whole_plan_is_every_day_and_every_waypoint(session: Session) -> None:
    plan_id = plan_with_far_waypoint(session)
    response = admin_client(session).get(f"/plans/{plan_id}/gpx")
    assert response.headers["content-type"] == "application/gpx+xml"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="Ondergrond.gpx"'
    )
    parsed = parse_gpx(response.content, "x")
    assert [(track.name, len(track.points)) for track in parsed.tracks] == [
        ("1. Dag 1", 3), ("2. Dag 2", 2)
    ]  # fmt: skip
    assert parsed.tracks[0].points[1].elevation_m == pytest.approx(20.0)
    assert [point.name for point in parsed.waypoints] == ["Bakker ver weg", "Kampeerplek"]


def test_a_day_takes_the_waypoints_near_it(session: Session) -> None:
    plan_id = plan_with_far_waypoint(session)
    second = day_rows(session, plan_id)[1].id
    response = admin_client(session).get(f"/plans/{plan_id}/days/{second}/gpx")
    parsed = parse_gpx(response.content, "x")
    assert [track.name for track in parsed.tracks] == ["2. Dag 2"]
    assert [point.name for point in parsed.waypoints] == ["Kampeerplek"]
    assert "Ondergrond-2-Dag-2.gpx" in response.headers["content-disposition"]


def test_the_links_are_on_the_plan_and_day_pages(session: Session) -> None:
    plan_id = plan_with_far_waypoint(session)
    client = admin_client(session)
    first = day_rows(session, plan_id)[0].id
    assert f"/plans/{plan_id}/gpx" in client.get(f"/plans/{plan_id}").text
    assert f"/plans/{plan_id}/days/{first}/gpx" in client.get(f"/plans/{plan_id}/days/{first}").text
    assert client.get(f"/plans/{plan_id}/days/999999/gpx").status_code == 404
