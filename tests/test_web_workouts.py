"""Workouts list, workout page and the workouts API, on the synthetic workouts."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import Workout
from move.db.queries.accounts import create_account
from tests.sync_helpers import import_fixture_workouts
from tests.web_helpers import client_for, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


@pytest.fixture
def workout_ids(session: Session, tmp_path) -> dict[str, int]:
    """Import the walk, the indoor ride and the swim; return their ids by sport."""
    account_id = create_account(session, "Workouts", "fake-key").id
    import_fixture_workouts(session, account_id, tmp_path)
    rows = session.execute(select(Workout.activity_id, Workout.id))
    by_activity = {row.activity_id: row.id for row in rows}
    return {"walk": by_activity[0], "indoor": by_activity[52], "swim": by_activity[21]}


@pytest.fixture
def client(session: Session) -> TestClient:
    """A logged-in client on the rolled-back test session."""
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def test_list_shows_all_workouts_newest_first(client, workout_ids) -> None:
    page = client.get("/workouts").text
    assert "3 workouts" in page
    body = page.split("<tbody>")[1]  # the sport filter above the table also names every sport
    assert body.index("Spinnen") < body.index("Wandelen") < body.index("Overig")
    assert "0,09 km" in body and "5,4 km/u" in body and "opgeschoond" in body


def test_list_filters_on_sport_and_period(client, workout_ids) -> None:
    walking = client.get("/workouts?sport=walking").text
    assert "1 workout<" in walking and "Spinnen" not in walking.split("<tbody>")[1]
    old = client.get("/workouts?to=2020-01-01").text
    assert "1 workout<" in old and "Overig" in old.split("<tbody>")[1]


def test_htmx_filter_pushes_url_without_empty_parameters(client, workout_ids) -> None:
    response = client.get("/workouts?sport=walking&from=&to=", headers={"HX-Request": "true"})
    assert response.headers["HX-Push-Url"] == "/workouts?sport=walking"


def test_list_sorts_on_distance_with_empty_values_last(client, workout_ids) -> None:
    body = client.get("/workouts?sort=distance&order=desc").text.split("<tbody>")[1]
    assert body.index("1,00 km") < body.index("0,09 km") < body.index("Spinnen")


def test_indoor_ride_shows_time_per_zone_with_suunto_hr_max(client, workout_ids) -> None:
    page = client.get(f"/workouts/{workout_ids['indoor']}").text
    # HRmax 182 (hrdata.userMaxHR): 60 % = 109.2 and 70 % = 127.4 bpm, so 120-123 bpm is
    # zone 2. 40 samples of 1 s, of which the last counts 0 s: 39 s in zone 2.
    assert "HRmax 182 bpm" in page and "ingesteld op het horloge" in page
    zone_2 = page.split("<td>Zone 2</td>")[1].split("</tr>")[0]
    assert "109–126 bpm" in zone_2 and "0:39" in zone_2 and "100 %" in zone_2
    assert "Rondes" in page and "121 / 126" in page
    assert "2 onmogelijke hartslagwaarde(n) verwijderd" in page
    assert "Suunto PTE" in page and "2,7" in page  # from the SummaryExtension of the item


def test_walk_shows_route_and_explains_missing_heart_rate(client, workout_ids) -> None:
    page = client.get(f"/workouts/{workout_ids['walk']}").text
    assert 'data-route-url="/api/workouts/' in page
    assert "Bij deze workout is geen hartslag gemeten." in page
    assert "Gem. tempo" in page and "11:07 /km" in page
    assert "1 GPS-uitschieter(s) verwijderd" in page


def test_swim_without_samples_has_no_map_or_charts(client, workout_ids) -> None:
    page = client.get(f"/workouts/{workout_ids['swim']}").text
    assert "Alleen de samenvatting" in page
    assert "route-map" not in page and 'id="charts"' not in page
    assert client.get("/workouts/999999").status_code == 404


def test_api_gives_route_series_and_list_in_si_units(client, workout_ids) -> None:
    route = client.get(f"/api/workouts/{workout_ids['walk']}/route").json()
    assert route["geometry"]["type"] == "LineString"
    assert len(route["geometry"]["coordinates"]) == 29
    series = client.get(f"/api/workouts/{workout_ids['walk']}/series").json()
    assert set(series) == {"elapsed_s", "speed_ms", "elevation_m", "cadence_per_min"}
    assert series["speed_ms"][0] == pytest.approx(1.5) and len(series["elapsed_s"]) == 60
    listing = client.get("/api/workouts?sport=cycling").json()
    assert listing["total"] == 0
    assert client.get(f"/api/workouts/{workout_ids['indoor']}/route").status_code == 404


def test_api_answers_401_when_not_logged_in(session, workout_ids) -> None:
    response = client_for(session).get("/api/workouts", follow_redirects=False)
    assert response.status_code == 401
