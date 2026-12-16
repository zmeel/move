"""Accounts screen against PostGIS; all changes are rolled back after each test."""

import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import (
    Account,
    AthleteProfile,
    SyncRun,
    WorkoutDfa,
    WorkoutHrv,
    WorkoutSuuntoThresholds,
)
from move.sportstracker.client import BASE_URL
from tests.geo_helpers import (
    CYCLING_ACTIVITY_ID,
    WALKING_ACTIVITY_ID,
    add_route_workout,
    east_line,
)
from tests.web_helpers import client_for, csrf_from, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
SESSION_KEY = "fake-session-key-from-the-browser"


@pytest.fixture
def client(session: Session) -> TestClient:
    """A logged-in client that uses the rolled-back test session."""
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def post_form(client: TestClient, path: str, form: dict, page: str = "/accounts/new"):
    """Submit a form with a valid CSRF token; redirects are not followed."""
    return client.post(
        path, data={**form, "csrf_token": csrf_from(client, page)}, follow_redirects=False
    )


def add_account(client: TestClient, name: str = "Eigen account") -> int:
    """Add an account through the form and return its id."""
    form = {
        "display_name": name,
        "session_key": f"STTAuthorization: {SESSION_KEY}",
        "is_active": "on",
    }
    response = post_form(client, "/accounts", form)
    assert response.status_code == 303
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_new_account_is_stored_encrypted_and_queued(client, session) -> None:
    account_id = add_account(client)
    account = session.get(Account, account_id)
    assert SESSION_KEY.encode() not in account.encrypted_session_key
    page = client.get(f"/accounts/{account_id}").text
    assert "Account toegevoegd" in page and SESSION_KEY not in page
    run = session.scalar(select(SyncRun).where(SyncRun.account_id == account_id))
    assert run.status == "queued"


def test_duplicate_name_is_refused(client) -> None:
    add_account(client, "Dubbel")
    response = post_form(client, "/accounts", {"display_name": "dubbel", "session_key": "x"})
    assert response.status_code == 422
    assert "Er is al een account met deze naam" in response.text


def test_sync_now_is_queued_only_once(client) -> None:
    account_id = add_account(client)  # adding already queues the first synchronisation
    page = f"/accounts/{account_id}"
    post_form(client, f"{page}/sync", {}, page)
    assert "al een synchronisatie" in client.get(page).text


@respx.mock
def test_connection_check_flags_a_rejected_key_and_clears_it_again(client, session) -> None:
    account_id = add_account(client)
    page = f"/accounts/{account_id}"
    route = respx.get(f"{BASE_URL}/workouts").respond(403)
    post_form(client, f"{page}/test", {}, page)
    assert session.get(Account, account_id).needs_new_key is True
    assert "Nieuwe sleutel nodig" in client.get(page).text
    route.respond(json={"error": None, "payload": []})
    post_form(client, f"{page}/test", {}, page)
    assert session.get(Account, account_id).needs_new_key is False
    assert route.calls.last.request.headers["STTAuthorization"] == SESSION_KEY


def test_profile_is_validated_and_hr_max_estimated_when_empty(client, session) -> None:
    account_id = add_account(client)
    page = f"/accounts/{account_id}"
    bad = {"valid_from": "2024-01-01", "sex": "male", "birth_year": "1974", "hr_max": "300"}
    response = post_form(client, f"{page}/profiles", bad, page)
    assert response.status_code == 422 and "HRmax moet tussen 100 en 230" in response.text
    no_reserve = {**bad, "hr_max": "110", "hr_rest": "110"}
    response = post_form(client, f"{page}/profiles", no_reserve, page)
    assert response.status_code == 422 and "lager zijn dan HRmax" in response.text
    good = {**bad, "hr_max": "", "weight_kg": "78,5"}
    post_form(client, f"{page}/profiles", good, page)
    profile = session.scalar(select(AthleteProfile).where(AthleteProfile.account_id == account_id))
    assert (profile.weight_kg, profile.hr_max) == (78.5, None)
    assert "(schatting, Tanaka)" in client.get(page).text  # 208 - 0.7 x 50 = 173
    assert ">173 <" in client.get(page).text


def test_account_can_be_renamed_and_deleted(client, session) -> None:
    account_id = add_account(client)
    page = f"/accounts/{account_id}"
    post_form(client, page, {"display_name": "Nieuwe naam", "is_active": "on"}, page)
    assert session.get(Account, account_id).display_name == "Nieuwe naam"
    response = post_form(client, f"{page}/delete", {}, page)
    assert response.headers["location"] == "/accounts"
    assert session.get(Account, account_id) is None


def test_personal_alpha1_levels_are_checked_shown_and_carried_to_a_new_profile(
    client, session
) -> None:
    account_id = add_account(client)
    page = f"/accounts/{account_id}"
    base = {"valid_from": "2024-01-01", "sex": "male", "birth_year": "1974"}
    upside_down = {**base, "alpha1_aerobic": "0,55", "alpha1_anaerobic": "0,6"}
    response = post_form(client, f"{page}/profiles", upside_down, page)
    assert response.status_code == 422 and "lager zijn dan bij de aerobe (0,55)" in response.text
    personal = {**base, "alpha1_aerobic": "0,9", "alpha1_anaerobic": ""}
    post_form(client, f"{page}/profiles", personal, page)
    profile = session.scalar(select(AthleteProfile).where(AthleteProfile.account_id == account_id))
    assert profile.alpha1_aerobic == pytest.approx(0.9) and profile.alpha1_anaerobic is None
    text = client.get(page).text
    assert "0,90 / 0,50" in text  # the empty anaerobic level stays 0.5
    assert 'name="alpha1_aerobic" inputmode="decimal" value="0.9' in text  # the new-profile form


def dfa_row(workout_id: int, hr_bpm: list[float], alpha1: list[float]) -> WorkoutDfa:
    """A DFA row with only the windows filled in meaningfully."""
    return WorkoutDfa(
        workout_id=workout_id,
        algorithm_version=3,
        alpha1_aerobic=0.75,
        alpha1_anaerobic=0.5,
        window_count=len(hr_bpm),
        skipped_count=0,
        artefact_share=0.0,
        alpha1_zones_s=[0, 0, 0],
        window_hr_bpm=hr_bpm,
        window_alpha1=alpha1,
    )


def add_dfa_with_thresholds(
    session: Session, account_id: int, days: range, activity_id: int, alpha1_at_150: float
) -> None:
    """Workouts whose windows lie on alpha1 = alpha1_at_150 - 0.02 x (HR - 150), at 140..180 bpm;
    Suunto's thresholds are 150 and 170 bpm."""
    hr_bpm = [140.0 + step for step in range(41)]
    for day in days:
        line = east_line(1000.0)
        workout_id = add_route_workout(session, account_id, line, day, activity_id)
        session.add(WorkoutHrv(workout_id=workout_id, rr_intervals_ms=[800.0]))
        session.flush()
        alpha1 = [alpha1_at_150 - 0.02 * (hr - 150.0) for hr in hr_bpm]
        session.add(dfa_row(workout_id, hr_bpm, alpha1))
        session.add(
            WorkoutSuuntoThresholds(
                workout_id=workout_id, aerobic_threshold_bpm=150.0, anaerobic_threshold_bpm=170.0
            )
        )
    session.flush()


def test_alpha1_levels_are_estimated_into_the_form_without_saving(client, session) -> None:
    account_id = add_account(client)
    # June 2024, within a year of the start: 12 rides count, 5 walks with alpha1 2.0 do not.
    add_dfa_with_thresholds(session, account_id, range(12), CYCLING_ACTIVITY_ID, 1.1)
    add_dfa_with_thresholds(session, account_id, range(20, 25), WALKING_ACTIVITY_ID, 2.0)
    page = f"/accounts/{account_id}"
    form = {
        "valid_from": "2024-07-01",
        "sex": "male",
        "birth_year": "",
        "action": "estimate-alpha1",
    }
    response = post_form(client, f"{page}/profiles", form, page)
    # At 150 bpm the line gives 1.1, at 170 bpm 1.1 - 0.4 = 0.7.
    assert response.status_code == 200 and 'value="1.1"' in response.text
    assert 'value="0.7"' in response.text
    assert "Aerobe drempel: α1 1,10 uit 252 vensters in 12 workouts" in response.text
    assert "tussen 1,08 en 1,12" in response.text  # quartiles of 148..152 bpm
    assert session.scalar(select(AthleteProfile)) is None
