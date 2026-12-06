"""Everything the spinning page shows about one rider: workout, heart rate, HRmax and zones."""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.hr_max import HrMax
from move.analysis.joint_sessions import TimedWorkout
from move.db.models import Workout
from move.db.queries.workout_detail import chart_samples, metrics_of
from move.metrics.settings import zone_model_for_account
from move.web.workout_zones import ZoneSummary, hr_max_for, zone_summary


@dataclass(frozen=True)
class Rider:
    """One person's workout in a joint session; offsets count from the session start."""

    name: str
    color: str
    workout: Workout
    offsets_s: list[float]
    heart_rates: list[float | None]
    hr_max: HrMax | None
    zones: ZoneSummary
    trimp: float | None


@dataclass(frozen=True)
class RiderIdentity:
    """Who rode a workout: the person's name and colour."""

    name: str
    color: str


def load_rider(
    session: Session, timed: TimedWorkout, who: RiderIdentity, start: datetime, zone: ZoneInfo
) -> Rider:
    """Read the workout, its heart rate samples, HRmax, zones and TRIMP."""
    workout = session.get(Workout, timed.workout_id)
    samples = chart_samples(session, workout.id)
    metrics = metrics_of(session, workout.id)
    zone_model = zone_model_for_account(session, workout.account_id)
    return Rider(
        name=who.name,
        color=who.color,
        workout=workout,
        offsets_s=[(sample.ts - start).total_seconds() for sample in samples],
        heart_rates=[sample.hr for sample in samples],
        hr_max=hr_max_for(session, workout, zone),
        zones=zone_summary(session, workout, zone, zone_model, metrics),
        trimp=metrics.trimp if metrics else None,
    )
