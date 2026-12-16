"""The spinning page: a joint session of the admin and piet, with synthetic heart rate."""

import random
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from move.db.models import Workout, WorkoutHrv, WorkoutMetrics, WorkoutSample
from move.db.queries.accounts import create_account
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
SPINNING_ACTIVITY_ID = 52
SAMPLE_STEP_S = 5
DURATION_S = 2700.0  # 45 minutes
SESSION_START = datetime(2026, 11, 10, 18, 0, tzinfo=UTC)


def add_samples(
    session: Session, workout_id: int, start: datetime, heart_rates: tuple[int, int]
) -> None:
    """A sample every 5 s: the first heart rate in the first half, the second after that."""
    for offset_s in range(0, int(DURATION_S), SAMPLE_STEP_S):
        hr = heart_rates[0] if offset_s < DURATION_S / 2 else heart_rates[1]
        ts = start + timedelta(seconds=offset_s)
        session.add(WorkoutSample(workout_id=workout_id, ts=ts, hr=hr))
    session.flush()


def add_spinning(
    session: Session, account_id: int, start: datetime, heart_rates: tuple[int, int], hr_max: int
) -> int:
    """45 minutes of spinning: one heart rate in the first half, another in the second."""
    workout = Workout(
        account_id=account_id,
        workout_key=f"spinning-{account_id}-{start.isoformat()}",
        activity_id=SPINNING_ACTIVITY_ID,
        start_time=start,
        duration_s=DURATION_S,
        hr_coverage=1.0,
        list_item_hash="0" * 64,
        raw_summary={"hrdata": {"userMaxHR": hr_max}},
        source="fit",
    )
    session.add(workout)
    session.flush()
    add_samples(session, workout.id, start, heart_rates)
    return workout.id


@pytest.fixture
def piet_id(session: Session) -> int:
    """The admin and piet spin together (piet starts 2 minutes later); piet also spins alone."""
    piet = new_user(session, "piet")
    mine = create_account(session, "Mijn account", "fake-key").id
    his = create_account(session, "Piets account", "fake-key", piet.id).id
    add_spinning(session, mine, SESSION_START, (140, 160), 190)
    add_spinning(session, his, SESSION_START + timedelta(minutes=2), (120, 150), 180)
    add_spinning(session, his, SESSION_START + timedelta(days=3), (130, 130), 180)
    return piet.id


def test_the_joint_session_shows_both_riders_side_by_side(session: Session, piet_id) -> None:
    page = admin_client(session).get("/spinning").text
    assert "di 10 nov 2026, 19:00 · Mijn account &amp; Piets account" in page
    sessions = page.split('<select name="session"')[1].split("</select>")[0]
    assert sessions.count("<option ") == 1  # piet's solo ride is no session
    assert "Hartslag als % van de eigen HRmax" in page and "data-chart=" in page
    assert "150 bpm" in page and "135 bpm" in page and "−15 bpm" in page  # mean HR
    assert "79 %" in page and "75 %" in page  # 150 / 190 and 135 / 180
    assert "+14,3 %" in page and "+25,0 %" in page  # drift: 160 vs 140, 150 vs 120


def test_only_who_may_see_everything_opens_spinning(session: Session, piet_id) -> None:
    assert client_as(session, "piet").get("/spinning").status_code == 403
    assert 'href="/spinning"' in admin_client(session).get("/workouts").text


def test_the_trimp_and_pte_charts_show_every_joint_session(session: Session, piet_id) -> None:
    for workout in session.query(Workout).all():
        workout.suunto_pte = 3.42
        session.add(
            WorkoutMetrics(
                workout_id=workout.id,
                intensity_source="heart_rate",
                trimp=61.26,
                algorithm_version=1,
            )
        )
    session.flush()
    page = admin_client(session).get("/spinning").text
    assert "TRIMP per gezamenlijke sessie" in page and "61.3" in page
    assert "/spinning?session=" in page and "#1f2933" in page
    assert "PTE per gezamenlijke sessie" in page and "3.4" in page
    assert "data-measure-select" in page and 'data-measure-panel="pte" hidden' in page


def test_dfa_alpha1_and_suuntos_ddfa_of_both_riders(session: Session, piet_id) -> None:
    mine, his = sorted(workout.id for workout in session.query(Workout).all())[:2]
    generator = random.Random(4)
    rr_ms = [750.0 + generator.gauss(0.0, 20.0) for _ in range(660)]  # 13 windows at 80 bpm
    session.add(WorkoutHrv(workout_id=mine, rr_intervals_ms=rr_ms))
    for sample in session.query(WorkoutSample).filter_by(workout_id=his):
        sample.ddfa = 0.42
    session.flush()
    page = admin_client(session).get("/spinning").text
    assert "DFA-α1 per venster van 2 minuten (Move)" in page
    assert "Aerobe drempel (0,75)" in page and "Geen van beiden" not in page
    assert "ddfa van het horloge (Suunto), per 30 s" in page and "0.42" in page
    assert 'data-measure-panel="ddfa" hidden' in page
