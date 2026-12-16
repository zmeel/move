"""DFA alpha1 on the workout page, its API, the Condition tab and the Verkennen variables."""

import random

import pytest
from sqlalchemy.orm import Session

from move.db.models import WorkoutDfa, WorkoutHrv, WorkoutSuuntoThresholds
from move.db.queries.accounts import create_account
from tests.geo_helpers import add_route_workout, east_line
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
JUNE_2024 = "from=2024-06-01&to=2024-06-30"  # add_route_workout starts on 1 June 2024 + day


def synthetic_rr(beats: int) -> list[float]:
    """Seeded white noise around 750 ms (80 bpm)."""
    generator = random.Random(5)
    return [750.0 + generator.gauss(0.0, 20.0) for _ in range(beats)]


@pytest.fixture
def ids(session: Session) -> dict[str, int]:
    """A walk with RR intervals and a hand-made DFA row, and a walk without RR intervals."""
    account_id = create_account(session, "Dfa", "fake-key").id
    with_rr = add_route_workout(session, account_id, east_line(1000.0), day=1)
    without_rr = add_route_workout(session, account_id, east_line(1000.0), day=2)
    session.add(WorkoutHrv(workout_id=with_rr, rr_intervals_ms=synthetic_rr(660)))
    session.flush()
    session.add(hand_made_dfa(with_rr))
    session.add(WorkoutSuuntoThresholds(workout_id=with_rr, aerobic_threshold_bpm=139.0))
    session.flush()
    return {"with_rr": with_rr, "without_rr": without_rr}


def hand_made_dfa(workout_id: int) -> WorkoutDfa:
    """A DFA row with known values: 12 windows used, 3 skipped (2 for an unstable heart rate)."""
    return WorkoutDfa(
        workout_id=workout_id,
        algorithm_version=1,
        alpha1_aerobic=0.75,
        alpha1_anaerobic=0.5,
        window_count=12,
        skipped_count=3,
        unstable_count=2,
        artefact_share=0.04,
        alpha1_median=0.81,
        hrvt1_bpm=145.0,
        alpha1_zones_s=[120, 180, 60],
        window_hr_bpm=[],
        window_alpha1=[],
    )


def test_the_workout_page_shows_the_dfa_summary(session: Session, ids) -> None:
    page = admin_client(session).get(f"/workouts/{ids['with_rr']}").text
    assert "DFA-α1" in page and "145 bpm" in page and "0,81" in page
    assert "12 van 15" in page and "4,0 %" in page and "Meer dan 3 %" in page
    middle = page.split("<td>Tussen de drempels</td>")[1].split("</tr>")[0]
    assert "3:00" in middle and "50 %" in middle
    assert 'data-dfa-url="/api/workouts/' in page and "HRVT1 (α1 = 0,75)<" in page
    assert "3 vensters kregen geen α1: 2 omdat de hartslag erin meer dan 10 bpm veranderde" in page
    assert "Aerobe drempel (Suunto)" in page and "139 bpm" in page
    assert "Anaerobe drempel (Suunto)" not in page


def test_a_workout_without_rr_has_no_dfa_section(session: Session, ids) -> None:
    assert "DFA-α1" not in admin_client(session).get(f"/workouts/{ids['without_rr']}").text


def test_the_api_gives_alpha1_and_heart_rate_per_window(session: Session, ids) -> None:
    client = admin_client(session)
    data = client.get(f"/api/workouts/{ids['with_rr']}/dfa").json()
    assert len(data["middle_s"]) == 13 and data["middle_s"][:2] == [60.0, 90.0]
    assert data["hr_bpm"][0] == pytest.approx(80.0, abs=1.0)
    assert all(value is not None for value in data["alpha1"])
    assert client.get(f"/api/workouts/{ids['without_rr']}/dfa").json()["middle_s"] == []


@pytest.mark.usefixtures("ids")
def test_condition_tab_and_explore_show_hrvt1(session: Session) -> None:
    client = admin_client(session)
    condition = client.get(f"/analyses?tab=condition&{JUNE_2024}").text
    assert "HRVT1 uit DFA-α1 (schatting)" in condition
    assert "Drempels volgens Suunto ZoneSense" in condition
    url = f"/api/analyses/explore?{JUNE_2024}&time_y=hrvt1_bpm"
    datasets = client.get(url).json()["time"]["chart"]["datasets"]
    values = [value for series in datasets for value in series["data"] if value is not None]
    assert values == [145.0]  # per month by default: the mean of the one workout
    url = f"/api/analyses/explore?{JUNE_2024}&time_y=suunto_aerobic_threshold_bpm"
    datasets = client.get(url).json()["time"]["chart"]["datasets"]
    assert [value for series in datasets for value in series["data"] if value] == [139.0]


def test_personal_levels_show_in_the_labels_and_the_chart(session: Session, ids) -> None:
    row = session.get(WorkoutDfa, ids["with_rr"])
    row.alpha1_aerobic, row.alpha1_anaerobic = 0.9, 0.6
    session.flush()
    page = admin_client(session).get(f"/workouts/{ids['with_rr']}").text
    assert "HRVT1 (α1 = 0,9, persoonlijk)" in page
    assert "α1 &gt; 0,9" in page and "α1 &lt; 0,6" in page
    assert 'data-alpha1-aerobic="0.9" data-alpha1-anaerobic="0.6"' in page
