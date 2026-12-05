"""The settings screen: every form stores its value and clears metrics where needed."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import ActivityType, SportType, Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from move.metrics.settings import load_analysis_settings, sync_interval_minutes
from tests.sync_helpers import import_fixture_workouts
from tests.web_helpers import client_for, csrf_from, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
ZONES = {"method": "karvonen", **{f"limit_{i}": str(50 + 10 * i) for i in range(6)}}


@pytest.fixture
def client(session: Session, tmp_path) -> TestClient:
    """A logged-in client; every imported workout has a metrics row."""
    account_id = create_account(session, "Instellingen", "fake-key").id
    import_fixture_workouts(session, account_id, tmp_path)
    for workout_id in session.scalars(select(Workout.id)):
        session.add(
            WorkoutMetrics(workout_id=workout_id, intensity_source="met_table", algorithm_version=1)
        )
    session.flush()
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def post(client: TestClient, path: str, form: dict[str, str]):
    """Submit a settings form with a valid CSRF token."""
    form = {**form, "csrf_token": csrf_from(client, "/settings")}
    return client.post(path, data=form, follow_redirects=False)


def metrics_count(session: Session) -> int:
    """Number of stored metrics rows."""
    return session.scalar(select(func.count()).select_from(WorkoutMetrics))


def test_saving_zones_stores_them_and_clears_all_metrics(client, session) -> None:
    assert post(client, "/settings/zones", ZONES).status_code == 303
    assert load_analysis_settings(session).zones.method == "karvonen"
    assert metrics_count(session) == 0


def test_invalid_zones_show_the_page_again_and_keep_metrics(client, session) -> None:
    response = post(client, "/settings/zones", {**ZONES, "limit_1": "40"})
    assert response.status_code == 400 and "oplopen" in response.text
    assert metrics_count(session) == 3


def test_sync_interval_and_strength_sports_are_stored(client, session) -> None:
    post(client, "/settings/sync", {"interval_minutes": "120"})
    post(client, "/settings/sports", {"strength_weight_training": "on"})
    assert sync_interval_minutes(session) == 120
    strength = session.scalars(select(SportType.code).where(SportType.counts_as_strength))
    assert list(strength) == ["weight_training"]


def test_remapping_an_activity_clears_only_its_metrics(client, session) -> None:
    assert post(client, "/settings/activities", {"activity_52": "other"}).status_code == 303
    activity = session.get(ActivityType, 52)
    assert session.get(SportType, activity.sport_type_id).code == "other"
    assert metrics_count(session) == 2


def test_settings_forms_need_a_csrf_token(client) -> None:
    assert client.post("/settings/sync", data={"interval_minutes": "60"}).status_code == 403
