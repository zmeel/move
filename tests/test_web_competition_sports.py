"""The sport summaries of the competition page: walking, cycling and spinning per person."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from move.db.models import Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from tests.geo_helpers import CYCLING_ACTIVITY_ID, WALKING_ACTIVITY_ID
from tests.user_helpers import admin_client, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
SPINNING_ACTIVITY_ID = 52
HOUR_S = 3600.0
FIRST_DAY = datetime(2026, 3, 1, 9, tzinfo=UTC)


def add_workout(session: Session, account_id: int, activity: int, values: dict) -> int:
    """A workout on the next free day of 2026; values holds duration_s and distance_m."""
    count = session.query(Workout).count()
    workout = Workout(
        account_id=account_id,
        workout_key=f"summary-{count}",
        activity_id=activity,
        start_time=FIRST_DAY + timedelta(days=count),
        list_item_hash="0" * 64,
        raw_summary={},
        **values,
    )
    session.add(workout)
    session.flush()
    return workout.id


def add_spinning(session: Session, account_id: int, trimp: float, pte: float) -> None:
    """45 minutes of spinning with a TRIMP and a Suunto PTE."""
    values = {"duration_s": 2700.0, "suunto_pte": pte}
    workout_id = add_workout(session, account_id, SPINNING_ACTIVITY_ID, values)
    metrics = WorkoutMetrics(
        workout_id=workout_id, intensity_source="heart_rate", trimp=trimp, algorithm_version=1
    )
    session.add(metrics)
    session.flush()


@pytest.fixture
def summaries(session: Session) -> None:
    """Admin: walks of 6 and 4 km (1 h each), spins with TRIMP 60 and 250 (PTE 2.4 and 3.2).

    Piet: a 30 km ride.
    """
    his = create_account(session, "Piets account", "fake-key", new_user(session, "piet").id).id
    mine = create_account(session, "Mijn account", "fake-key").id
    for distance_m in (6000.0, 4000.0):
        add_workout(
            session, mine, WALKING_ACTIVITY_ID, {"duration_s": HOUR_S, "distance_m": distance_m}
        )
    add_workout(
        session, his, CYCLING_ACTIVITY_ID, {"duration_s": 1.5 * HOUR_S, "distance_m": 30000.0}
    )
    add_spinning(session, mine, 60.0, 2.4)
    add_spinning(session, mine, 250.0, 3.2)  # a TRIMP outlier: left out of the average


def summary_of(page: str, sport: str) -> str:
    """The table of one sport."""
    return page.split(f"<h2>{sport}</h2>", 1)[1].split("</table>", 1)[0]


@pytest.mark.usefixtures("summaries")
def test_walking_and_cycling_show_distance_and_speed(session: Session) -> None:
    page = admin_client(session).get("/competition?year=2026").text
    walking = summary_of(page, "Wandelen")
    assert "10,0 km" in walking and "5,0 km" in walking and "5,0 km/u" in walking
    cycling = summary_of(page, "Fietsen")
    assert "30,0 km" in cycling and "20,0 km/u" in cycling and "Gemiddeld per tocht" in cycling


@pytest.mark.usefixtures("summaries")
def test_spinning_shows_duration_and_trimp_without_outliers(session: Session) -> None:
    spinning = summary_of(admin_client(session).get("/competition?year=2026").text, "Spinnen")
    assert "Totale duur" in spinning and "1,5 u" in spinning
    assert '<td class="number">60</td>' in spinning and "155" not in spinning
    pte_row = spinning.split("Gemiddelde PTE", 1)[1].split("</tr>", 1)[0]
    assert '<td class="number">2,8</td>' in pte_row  # (2.4 + 3.2) / 2 = 2.8
