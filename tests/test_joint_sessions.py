"""Finding spinning sessions two people did together."""

from datetime import UTC, datetime, timedelta

from move.analysis.joint_sessions import TimedWorkout, is_joint, joint_sessions, overlap_s

MONDAY = datetime(2026, 11, 2, 18, 0, tzinfo=UTC)
HOUR_S = 3600.0


def workout(workout_id: int, owner: int | None, start_min: float, duration_s: float = HOUR_S):
    """A workout starting `start_min` minutes after Monday 18:00."""
    return TimedWorkout(workout_id, owner, MONDAY + timedelta(minutes=start_min), duration_s)


def test_overlap_is_the_time_both_were_running() -> None:
    assert overlap_s(workout(1, None, 0), workout(2, 7, 10)) == 3000.0  # 18:10–19:00
    assert overlap_s(workout(1, None, 0), workout(2, 7, 90)) == 0.0


def test_joint_means_two_people_together_for_half_of_the_shorter_workout() -> None:
    assert is_joint(workout(1, None, 0), workout(2, 7, 30))  # 30 of 60 min
    assert not is_joint(workout(1, None, 0), workout(2, 7, 31))
    assert not is_joint(workout(1, 7, 0), workout(2, 7, 0))  # the same person


def test_each_workout_is_in_one_session_with_its_best_partner_newest_first() -> None:
    sessions = joint_sessions(
        [
            workout(1, None, 0),
            workout(2, 7, 25),
            workout(3, 7, 2),  # overlaps workout 1 more than workout 2 does
            workout(4, None, 7 * 24 * 60),
            workout(5, 7, 7 * 24 * 60 + 5),
        ]
    )
    assert [(a.workout_id, b.workout_id) for a, b in sessions] == [(4, 5), (1, 3)]
