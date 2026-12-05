"""Sport settings for the settings screen: which sports count as strength, and activity mapping."""

from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from move.db.models import ActivityType, SportType, Workout
from move.db.queries.metrics import clear_metrics_of_activity


@dataclass(frozen=True)
class SportSetting:
    """A Move sport and whether it counts as muscle-strengthening activity."""

    code: str
    name: str
    counts_as_strength: bool


@dataclass(frozen=True)
class ActivitySetting:
    """A Sports Tracker activityId, the Move sport it maps to and how many workouts it has."""

    activity_id: int
    name: str
    sport_code: str
    workout_count: int


def sport_settings(session: Session) -> list[SportSetting]:
    """All sports in seed order (walking first)."""
    query = select(SportType.code, SportType.name_nl, SportType.counts_as_strength)
    rows = session.execute(query.order_by(SportType.id))
    return [SportSetting(row.code, row.name_nl, row.counts_as_strength) for row in rows]


def activity_settings(session: Session) -> list[ActivitySetting]:
    """All known activityIds with their sport; those with the most workouts first."""
    counts = (
        select(Workout.activity_id, func.count().label("workouts"))
        .group_by(Workout.activity_id)
        .subquery()
    )
    workouts = func.coalesce(counts.c.workouts, 0)
    query = (
        select(ActivityType.activity_id, ActivityType.name, SportType.code, workouts.label("count"))
        .join(SportType, ActivityType.sport_type_id == SportType.id)
        .outerjoin(counts, counts.c.activity_id == ActivityType.activity_id)
        .order_by(workouts.desc(), ActivityType.activity_id)
    )
    return [ActivitySetting(*row) for row in session.execute(query)]


def set_strength_sports(session: Session, codes: set[str]) -> None:
    """Mark exactly these sports as muscle-strengthening (SPEC 8.4)."""
    session.execute(update(SportType).values(counts_as_strength=SportType.code.in_(codes)))


def set_activity_sport(session: Session, activity_id: int, sport_code: str) -> bool:
    """Map an activityId to a sport; its metrics are recalculated. True when it changed."""
    sport_id = session.scalar(select(SportType.id).where(SportType.code == sport_code))
    activity = session.get(ActivityType, activity_id)
    if sport_id is None or activity is None or activity.sport_type_id == sport_id:
        return False
    activity.sport_type_id = sport_id
    clear_metrics_of_activity(session, activity_id)
    return True
