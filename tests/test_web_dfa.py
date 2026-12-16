"""DFA alpha1 on the workout page, its API, the Condition tab and the Verkennen variables."""

import random

import pytest
from sqlalchemy.orm import Session

from move.db.models import WorkoutDfa, WorkoutHrv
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
    dfa = WorkoutDfa(
        workout_id=with_rr,
        algorithm_version=1,
        window_count=12,
        skipped_count=1,
        artefact_share=0.04,
        alpha1_median=0.81,
        hrvt1_bpm=145.0,
        alpha1_zones_s=[120, 180, 60],
    )
    session.add(dfa)
    session.flush()
    return {"with_rr": with_rr, "without_rr": without_rr}


def test_the_workout_page_shows_the_dfa_summary(session: Session, ids) -> None:
    page = admin_client(session).get(f"/workouts/{ids['with_rr']}").text
    assert "DFA-α1" in page and "145 bpm" in page and "0,81" in page
    assert "12 van 13" in page and "4,0 %" in page and "Meer dan 3 %" in page
    middle = page.split("<td>Tussen de drempels</td>")[1].split("</tr>")[0]
    assert "3:00" in middle and "50 %" in middle
    assert 'data-dfa-url="/api/workouts/' in page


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
    assert "HRVT1 uit DFA-α1 (schatting)" in client.get(f"/analyses?tab=condition&{JUNE_2024}").text
    url = f"/api/analyses/explore?{JUNE_2024}&time_y=hrvt1_bpm"
    datasets = client.get(url).json()["time"]["chart"]["datasets"]
    values = [value for series in datasets for value in series["data"] if value is not None]
    assert values == [145.0]  # per month by default: the mean of the one workout
