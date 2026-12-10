"""Workouts added to a day of a plan by hand, or hidden from it."""

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDayWorkout, Workout
from move.planning.day_workouts import DayLink


def day_links(session: Session, plan_id: int, account_ids: frozenset[int] | None) -> list[DayLink]:
    """The choices made by hand on the days of a plan, for workouts of these accounts."""
    query = (
        select(PlanDayWorkout.plan_day_id, PlanDayWorkout.workout_id, PlanDayWorkout.kind)
        .join(PlanDay, PlanDay.id == PlanDayWorkout.plan_day_id)
        .join(Workout, Workout.id == PlanDayWorkout.workout_id)
        .where(PlanDay.plan_id == plan_id)
    )
    if account_ids is not None:
        query = query.where(Workout.account_id.in_(sorted(account_ids)))
    return [DayLink(*row) for row in session.execute(query)]


def save_links(
    session: Session, day_id: int, workout_ids: set[int], kind: str, author: str
) -> None:
    """Add or hide these workouts on a day; an earlier choice for the same workout is replaced."""
    rows = [
        {"plan_day_id": day_id, "workout_id": workout_id, "kind": kind, "created_by": author}
        for workout_id in sorted(workout_ids)
    ]
    if not rows:
        return
    statement = insert(PlanDayWorkout).values(rows)
    excluded = statement.excluded
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["plan_day_id", "workout_id"],
            set_={"kind": excluded.kind, "created_by": excluded.created_by,
                  "created_at": excluded.created_at},
        )
    )  # fmt: skip


def remove_link(session: Session, day_id: int, workout_id: int, kind: str) -> bool:
    """Undo a choice of this kind; False when there was none."""
    result = session.execute(
        delete(PlanDayWorkout).where(
            PlanDayWorkout.plan_day_id == day_id,
            PlanDayWorkout.workout_id == workout_id,
            PlanDayWorkout.kind == kind,
        )
    )
    return result.rowcount > 0


def visible_workout_ids(
    session: Session, workout_ids: set[int], account_ids: frozenset[int] | None
) -> set[int]:
    """Those of these workouts that exist and belong to the given accounts (None: all)."""
    query = select(Workout.id).where(Workout.id.in_(sorted(workout_ids)))
    if account_ids is not None:
        query = query.where(Workout.account_id.in_(sorted(account_ids)))
    return set(session.scalars(query))


def move_links(session: Session, from_day_id: int, to_day_id: int) -> None:
    """Move the choices of one day to another, e.g. when the days are joined.

    Where both days have a choice for the same workout, the one of to_day stays.
    """
    taken = select(PlanDayWorkout.workout_id).where(PlanDayWorkout.plan_day_id == to_day_id)
    session.execute(
        update(PlanDayWorkout)
        .where(PlanDayWorkout.plan_day_id == from_day_id, PlanDayWorkout.workout_id.not_in(taken))
        .values(plan_day_id=to_day_id)
        .execution_options(synchronize_session=False)
    )
