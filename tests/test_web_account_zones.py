"""Heart rate zones per account: set on the account page, used for that account's workouts."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.analysis.workout_intensity import AnalysisSettings, ZoneModel
from move.db.models import Account, Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from move.metrics.settings import settings_for_account, zone_model_for_account
from tests.sync_helpers import import_fixture_workouts
from tests.user_helpers import client_as, new_user
from tests.web_helpers import client_for, csrf_from, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
OWN_LIMITS = ("50", "65", "70", "80", "90", "100")
OWN_ZONES = {"method": "hr_max", **{f"limit_{i}": limit for i, limit in enumerate(OWN_LIMITS)}}


@pytest.fixture
def account_id(session: Session, tmp_path) -> int:
    """An account with the fixture workouts, each with a metrics row."""
    account_id = create_account(session, "Zones", "fake-key").id
    import_fixture_workouts(session, account_id, tmp_path)
    for workout_id in session.scalars(select(Workout.id)):
        session.add(
            WorkoutMetrics(workout_id=workout_id, intensity_source="met_table", algorithm_version=1)
        )
    session.flush()
    return account_id


@pytest.fixture
def client(session: Session):
    """The admin, logged in."""
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def post_zones(client, account_id: int, form: dict):
    """Send the zone form of the account page."""
    data = {**form, "csrf_token": csrf_from(client, f"/accounts/{account_id}")}
    return client.post(f"/accounts/{account_id}/zones", data=data)


def test_an_account_starts_with_the_default_zones(client, account_id, session) -> None:
    page = client.get(f"/accounts/{account_id}").text
    assert '<option value="default" selected>Standaard (50–60–70–80–90–100 % van HRmax)' in page
    assert zone_model_for_account(session, account_id) == ZoneModel()


def test_own_zones_are_stored_and_the_workouts_recalculated(client, account_id, session) -> None:
    assert post_zones(client, account_id, OWN_ZONES).status_code == 200
    own = ZoneModel("hr_max", (50.0, 65.0, 70.0, 80.0, 90.0, 100.0))
    assert zone_model_for_account(session, account_id) == own
    assert settings_for_account(session, AnalysisSettings(), account_id).zones == own
    assert session.scalar(select(func.count()).select_from(WorkoutMetrics)) == 0
    indoor = session.scalar(select(Workout.id).where(Workout.activity_id == 52))
    page = client.get(f"/workouts/{indoor}").text
    # HRmax 182: 65 % = 118.3 and 70 % = 127.4 bpm, as in test_web_workout_metrics.
    assert "50–65–70–80–90–100 % van HRmax" in page and "118–126 bpm" in page


def test_choosing_the_default_again_removes_the_own_zones(client, account_id, session) -> None:
    post_zones(client, account_id, OWN_ZONES)
    post_zones(client, account_id, {"method": "default"})
    assert session.get(Account, account_id).zone_model is None


def test_wrong_limits_are_refused_with_the_reason(client, account_id) -> None:
    response = post_zones(client, account_id, {**OWN_ZONES, "limit_2": "60"})
    assert response.status_code == 422 and "van laag naar hoog oplopen" in response.text


def test_a_user_cannot_change_the_zones_of_someone_else(session: Session, account_id) -> None:
    new_user(session, "piet")
    piet = client_as(session, "piet")
    token = csrf_from(piet, "/password")
    response = piet.post(f"/accounts/{account_id}/zones", data={**OWN_ZONES, "csrf_token": token})
    assert response.status_code == 404
