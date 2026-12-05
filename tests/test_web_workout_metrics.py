"""Move's metrics on the workout page, and zones that follow the settings screen."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.analysis.workout_intensity import AnalysisSettings, ZoneModel
from move.db.models import Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from move.metrics.settings import save_analysis_settings
from tests.sync_helpers import import_fixture_workouts
from tests.web_helpers import client_for, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


@pytest.fixture
def ids(session: Session, tmp_path) -> dict[str, int]:
    """The walk (with speed-model metrics) and the indoor ride (without metrics)."""
    account_id = create_account(session, "Metrics", "fake-key").id
    import_fixture_workouts(session, account_id, tmp_path)
    rows = session.execute(select(Workout.activity_id, Workout.id))
    by_activity = {row.activity_id: row.id for row in rows}
    walk_metrics = WorkoutMetrics(
        workout_id=by_activity[0],
        intensity_source="speed_model",
        trimp=12.4,
        moderate_min=9.0,
        time_in_zones_s=[0, 30, 30, 0, 0, 0],
        flat_speed_ms=1.6,
        algorithm_version=1,
    )
    session.add(walk_metrics)
    session.flush()
    return {"walk": by_activity[0], "indoor": by_activity[52]}


@pytest.fixture
def client(session: Session):
    """A logged-in client on the test session."""
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def test_walk_shows_estimated_metrics_and_vo2_reserve_zones(client, ids) -> None:
    page = client.get(f"/workouts/{ids['walk']}").text
    assert "geschat uit snelheid en helling" in page and 'class="estimate"' in page
    assert "TRIMP" in page and "Hellingsgecorrigeerde snelheid" in page and "5,8 km/u" in page
    zone_1 = page.split("<td>Zone 1</td>")[1].split("</tr>")[0]
    assert "50–59 % VO2R" in zone_1 and "50 %" in zone_1


def test_measured_zones_follow_the_zone_limits_of_the_settings(client, ids, session) -> None:
    limits = (50.0, 65.0, 70.0, 80.0, 90.0, 100.0)
    save_analysis_settings(session, AnalysisSettings(zones=ZoneModel("hr_max", limits)))
    page = client.get(f"/workouts/{ids['indoor']}").text
    # HRmax 182: 65 % = 118.3 and 70 % = 127.4 bpm, so the 120-123 bpm samples are zone 2.
    zone_2 = page.split("<td>Zone 2</td>")[1].split("</tr>")[0]
    assert "50–65–70–80–90–100 % van HRmax" in page and "118–126 bpm" in zone_2
    assert "Nog niet berekend" in page
