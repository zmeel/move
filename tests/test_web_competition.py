"""The competition screen: standings per calendar year, only for who may see everything."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from move.db.models import Workout
from move.db.queries.accounts import create_account
from tests.geo_helpers import CYCLING_ACTIVITY_ID, WALKING_ACTIVITY_ID
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
HOUR_S = 3600.0


def add_workout(
    session: Session, account_id: int, start: datetime, hours: float, activity: int
) -> None:
    """A workout of a number of hours; the start is in UTC."""
    session.add(
        Workout(
            account_id=account_id,
            workout_key=f"competition-{start.isoformat()}",
            activity_id=activity,
            start_time=start,
            duration_s=hours * HOUR_S,
            list_item_hash="0" * 64,
            raw_summary={},
            source="summary",
        )
    )
    session.flush()


@pytest.fixture
def piet_id(session: Session) -> int:
    """Admin: 2 h walking + 1.5 h cycling in 2026; piet: 1 h cycling in 2026 and 9 h in 2025."""
    piet = new_user(session, "piet")
    mine = create_account(session, "Mijn account", "fake-key").id
    his = create_account(session, "Piets account", "fake-key", piet.id).id
    add_workout(session, mine, datetime(2026, 3, 1, 9, tzinfo=UTC), 2.0, WALKING_ACTIVITY_ID)
    add_workout(session, mine, datetime(2026, 3, 2, 9, tzinfo=UTC), 1.5, CYCLING_ACTIVITY_ID)
    # 31 Dec 23:30 UTC is 1 January 00:30 in Amsterdam: it counts for 2026
    add_workout(session, his, datetime(2025, 12, 31, 23, 30, tzinfo=UTC), 1.0, CYCLING_ACTIVITY_ID)
    add_workout(session, his, datetime(2025, 6, 1, 9, tzinfo=UTC), 9.0, WALKING_ACTIVITY_ID)
    return piet.id


def section(page: str, start: str, end: str) -> str:
    """The part of the page between two markers."""
    return page.split(start, 1)[1].split(end, 1)[0]


def test_scoreboard_counts_hours_per_person_in_the_calendar_year(session: Session, piet_id) -> None:
    page = admin_client(session).get("/competition?year=2026").text
    cards = section(page, 'class="scoreboard"', "</section>")
    assert cards.index("Mijn account") < cards.index("Piets account")
    assert "3,5 u" in cards and "1,0 u" in cards and "2,5 u voor" in cards
    assert "2,5 u achter" in section(page, 'class="race-list"', "</ol>")


def test_bars_have_a_segment_per_sport_and_the_race_data_for_the_script(
    session: Session, piet_id
) -> None:
    page = admin_client(session).get("/competition?year=2026").text
    bars = section(page, 'class="race-list"', "</ol>")
    assert 'title="Wandelen: 2,0 u"' in bars and 'title="Fietsen: 1,5 u"' in bars
    assert 'id="race-data"' in page and "competition_race.js" in page


def test_two_people_get_the_lead_chart(session: Session, piet_id) -> None:
    page = admin_client(session).get("/competition?year=2026").text
    lead = section(page, "Wie staat voor?", "</figure>")
    assert "Mijn account</strong> staat 2,5 u voor" in lead
    assert '<svg class="lead-chart"' in lead


def test_an_earlier_year_has_its_own_winner_and_a_final_score(session: Session, piet_id) -> None:
    page = admin_client(session).get("/competition?year=2025").text
    cards = section(page, 'class="scoreboard"', "</section>")
    assert cards.index("Piets account") < cards.index("Mijn account")
    assert "9,0 u" in cards and "Eindstand" in page and "Prognose" not in page


def test_only_who_may_see_everything_opens_the_competition(session: Session, piet_id) -> None:
    piet = client_as(session, "piet")
    assert piet.get("/competition").status_code == 403
    assert "Competitie" not in piet.get("/workouts").text
    admin = admin_client(session)
    form = {f"see_all_{piet_id}": "on", "csrf_token": csrf_from(admin, "/settings")}
    admin.post("/settings/users/access", data=form)
    assert piet.get("/competition").status_code == 200
    assert 'href="/competition"' in piet.get("/workouts").text
