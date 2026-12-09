"""The Verkennen tab of the analyses: everyone the viewer may see, never more."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from move.db.models import Workout
from move.db.queries.accounts import create_account
from tests.geo_helpers import CYCLING_ACTIVITY_ID, WALKING_ACTIVITY_ID
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
PERIOD = "from=2026-03-01&to=2026-03-31"


def add_workout(session: Session, account_id: int, activity: int, day: int, km: float) -> None:
    """A one-hour workout on a day of March 2026."""
    session.add(
        Workout(
            account_id=account_id,
            workout_key=f"explore-{account_id}-{day}",
            activity_id=activity,
            start_time=datetime(2026, 3, day, 9, tzinfo=UTC),
            duration_s=3600.0,
            distance_m=km * 1000,
            list_item_hash="0" * 64,
            raw_summary={},
        )
    )


@pytest.fixture
def two_people(session: Session) -> None:
    """The admin walks 5 km on 2 March; piet rides 30 km on 3 March."""
    piet = new_user(session, "piet").id
    add_workout(
        session, create_account(session, "Mijn account", "fake-key").id, WALKING_ACTIVITY_ID, 2, 5.0
    )
    add_workout(
        session,
        create_account(session, "Piets account", "fake-key", piet).id,
        CYCLING_ACTIVITY_ID,
        3,
        30.0,
    )
    session.flush()


@pytest.mark.usefixtures("two_people")
def test_the_admin_sees_everyone_together_or_apart(session: Session) -> None:
    client = admin_client(session)
    page = client.get(f"/analyses?tab=explore&{PERIOD}").text
    assert "Verkennen" in page and "2 workout(s) van 2 deelnemer(s)" in page
    assert 'name="scatter_x" form="analysis-filters"' in page and "Deelnemers" in page
    url = f"/api/analyses/explore?{PERIOD}&time_people=apart&time_y=distance_m"
    datasets = client.get(url).json()["time"]["chart"]["datasets"]
    assert {series["label"]: sum(series["data"]) for series in datasets} == {
        "Mijn account": 5.0,
        "Piets account": 30.0,
    }


@pytest.mark.usefixtures("two_people")
def test_a_user_without_see_all_only_sees_themselves(session: Session) -> None:
    client = client_as(session, "piet")
    data = client.get(f"/api/analyses/explore?{PERIOD}&time_people=apart").json()
    assert data["workout_count"] == 1 and data["people_count"] == 1
    assert [series["label"] for series in data["time"]["chart"]["datasets"]] == ["Piets account"]
    assert "Deelnemers" not in client.get(f"/analyses?tab=explore&{PERIOD}").text
