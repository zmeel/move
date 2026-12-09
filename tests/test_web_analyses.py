"""The analyses screen and its JSON endpoints, on the synthetic workouts."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from move.web.analyses.request import EXPLORE_TAB, TAB_CODES
from tests.sync_helpers import import_fixture_workouts
from tests.web_helpers import client_for, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
WIDE_PERIOD = "from=2000-01-01&to=2030-12-31"


@pytest.fixture
def client(session: Session, tmp_path) -> TestClient:
    """A logged-in client; the indoor ride has metrics from measured heart rate."""
    account_id = create_account(session, "Analyses", "fake-key").id
    import_fixture_workouts(session, account_id, tmp_path)
    indoor_id = session.scalar(select(Workout.id).where(Workout.activity_id == 52))
    session.add(
        WorkoutMetrics(
            workout_id=indoor_id,
            intensity_source="heart_rate",
            trimp=40.0,
            moderate_min=20.0,
            vigorous_min=5.0,
            time_in_zones_s=[60, 120, 300, 600, 300, 60],
            algorithm_version=1,
        )
    )
    session.flush()
    test_client = client_for(session)
    log_in(test_client)
    return test_client


@pytest.mark.parametrize("tab", [code for code in TAB_CODES if code != EXPLORE_TAB])
def test_every_tab_renders_with_explanation_and_counts(client: TestClient, tab: str) -> None:
    page = client.get(f"/analyses?tab={tab}&{WIDE_PERIOD}")
    assert page.status_code == 200
    assert "Wat zie je hier?" in page.text and "1 gemeten hartslag" in page.text


def test_intensity_tab_embeds_chart_specs_for_charts_js(client: TestClient) -> None:
    page = client.get(f"/analyses?tab=intensity&{WIDE_PERIOD}").text
    assert (
        "charts.js" in page and "data-chart=" in page and "Gemeten: uren per hartslagzone" in page
    )


def test_api_returns_the_same_data_as_json(client: TestClient) -> None:
    data = client.get(f"/api/analyses/load?{WIDE_PERIOD}").json()
    trimp, pte = data["loads"]
    assert trimp["key"] == "trimp" and trimp["today"][0][0] == "Fitheid (CTL)"
    assert pte["key"] == "pte" and pte["charts"]  # the indoor ride has PTE 2.7
    assert data["source_counts"][0][1] == 1
    assert client.get("/api/analyses/unknown").status_code == 422


def test_analyses_need_a_login(session: Session) -> None:
    anonymous = client_for(session)
    assert anonymous.get("/api/analyses/volume").status_code == 401
    assert anonymous.get("/analyses", follow_redirects=False).status_code == 303


def test_dashboard_shows_weeks_latest_workouts_and_sync_status(client: TestClient) -> None:
    page = client.get("/").text
    assert "Deze week" in page and "Richtlijn deze week" in page and "Laatste workouts" in page
    assert "Analyses" in page and "Synchronisatie" in page and "gemeten" in page
