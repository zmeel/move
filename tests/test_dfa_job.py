"""The worker job that stores DFA alpha1 per workout with RR intervals."""

import random
from contextlib import nullcontext
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import Workout, WorkoutDfa, WorkoutHrv
from move.db.queries.accounts import create_account
from move.db.queries.profiles import save_profile
from move.db.queries.workouts import delete_workout_details
from move.metrics import dfa_job
from tests.geo_helpers import add_route_workout, east_line

pytestmark = pytest.mark.integration
BEATS = 660  # 660 beats around 750 ms: 8.25 minutes, 13 windows of two minutes
PROFILE = {"valid_from": date(2020, 1, 1), "sex": "male", "birth_year": 1980}


def synthetic_rr() -> list[float]:
    """Seeded white noise around 750 ms (80 bpm)."""
    generator = random.Random(3)
    return [750.0 + generator.gauss(0.0, 20.0) for _ in range(BEATS)]


@pytest.fixture
def workout_ids(session: Session) -> tuple[int, int]:
    """A workout with RR intervals and one without."""
    account = create_account(session, "Dfa", "fake-key")
    with_rr = add_route_workout(session, account.id, east_line(1000.0), day=1)
    without_rr = add_route_workout(session, account.id, east_line(1000.0), day=2)
    session.add(WorkoutHrv(workout_id=with_rr, rr_intervals_ms=synthetic_rr()))
    session.flush()
    return with_rr, without_rr


def run(session: Session) -> int:
    """Run the worker job on the test session."""
    return dfa_job.compute_pending_dfa(lambda: nullcontext(session))


def test_only_workouts_with_rr_get_a_row_once(session: Session, workout_ids) -> None:
    assert run(session) == 1
    row = session.get(WorkoutDfa, workout_ids[0])
    assert (row.window_count, row.skipped_count, row.unstable_count) == (13, 0, 0)
    assert row.alpha1_median == pytest.approx(0.5, abs=0.2)
    assert row.hrvt1_bpm is None  # a steady workout never crosses the threshold
    assert sum(row.alpha1_zones_s) == 13 * 30
    assert len(row.window_hr_bpm) == len(row.window_alpha1) == 13
    assert (row.alpha1_aerobic, row.alpha1_anaerobic) == (0.75, 0.5)  # no profile: the default
    assert session.get(WorkoutDfa, workout_ids[1]) is None
    assert run(session) == 0


def test_a_new_version_recalculates(session: Session, workout_ids, monkeypatch) -> None:
    run(session)
    newer = dfa_job.DFA_ALGORITHM_VERSION + 1
    monkeypatch.setattr(dfa_job, "DFA_ALGORITHM_VERSION", newer)
    assert run(session) == 1
    assert session.get(WorkoutDfa, workout_ids[0]).algorithm_version == newer


def test_a_reimport_removes_the_row(session: Session, workout_ids) -> None:
    run(session)
    delete_workout_details(session, workout_ids[0])
    session.expire_all()
    assert session.scalars(select(WorkoutDfa)).all() == []


def account_of(session: Session, workout_id: int) -> int:
    """The account of a test workout."""
    return session.get(Workout, workout_id).account_id


def test_personal_levels_of_the_profile_are_used_and_stored(session: Session, workout_ids) -> None:
    levels = {"alpha1_aerobic": 0.9, "alpha1_anaerobic": 0.6}
    save_profile(session, account_of(session, workout_ids[0]), {**PROFILE, **levels})
    run(session)
    row = session.get(WorkoutDfa, workout_ids[0])
    assert row.alpha1_aerobic == pytest.approx(0.9) and row.alpha1_anaerobic == pytest.approx(0.6)


def test_a_profile_change_recalculates_only_when_alpha1_levels_are_involved(
    session: Session, workout_ids
) -> None:
    account_id = account_of(session, workout_ids[0])
    run(session)
    save_profile(session, account_id, {**PROFILE, "weight_kg": 70.0})  # no levels: rows stay
    assert session.get(WorkoutDfa, workout_ids[0]) is not None
    save_profile(session, account_id, {**PROFILE, "alpha1_aerobic": 0.9})
    session.expire_all()
    assert session.get(WorkoutDfa, workout_ids[0]) is None
    run(session)
    save_profile(session, account_id, {**PROFILE, "alpha1_aerobic": None})  # levels removed
    session.expire_all()
    assert session.get(WorkoutDfa, workout_ids[0]) is None
