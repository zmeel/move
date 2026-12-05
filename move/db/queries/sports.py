"""Which Move sport an activityId belongs to; unknown activityIds become 'other'."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import ActivityType, SportType

OTHER_SPORT_CODE = "other"


@dataclass(frozen=True)
class ActivityInfo:
    """The Move sport of an activityId and the sport the FIT file is expected to name."""

    sport_code: str
    fit_sport: str | None


def activity_infos(session: Session) -> dict[int, ActivityInfo]:
    """Return the sport per known activityId."""
    query = select(ActivityType.activity_id, SportType.code, ActivityType.fit_sport).join(
        SportType, ActivityType.sport_type_id == SportType.id
    )
    return {
        row.activity_id: ActivityInfo(row.code, row.fit_sport) for row in session.execute(query)
    }


def add_unknown_activity(session: Session, activity_id: int) -> ActivityInfo:
    """Register an activityId that Move does not know yet as sport 'other'."""
    other_id = session.scalar(select(SportType.id).where(SportType.code == OTHER_SPORT_CODE))
    session.add(
        ActivityType(activity_id=activity_id, name=f"Unknown {activity_id}", sport_type_id=other_id)
    )
    session.flush()
    return ActivityInfo(OTHER_SPORT_CODE, None)
