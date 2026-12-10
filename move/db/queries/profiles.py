"""Athlete profiles per account, and starting values for a new profile from the workouts."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import AthleteProfile, Workout
from move.db.queries.metrics import clear_metrics


@dataclass(frozen=True)
class ProfileSuggestions:
    """Values Suunto knows: the HRmax set on the watch and the latest VO2max."""

    hr_max: int | None
    vo2max: float | None


def list_profiles(session: Session, account_id: int) -> list[AthleteProfile]:
    """Return the profiles of an account, the most recent first."""
    query = select(AthleteProfile).where(AthleteProfile.account_id == account_id)
    return list(session.scalars(query.order_by(AthleteProfile.valid_from.desc())))


def save_profile(session: Session, account_id: int, values: dict[str, Any]) -> AthleteProfile:
    """Add a profile (same start date: overwritten); the account's metrics are calculated again."""
    clear_metrics(session, account_id)
    profile = session.scalar(
        select(AthleteProfile).where(
            AthleteProfile.account_id == account_id,
            AthleteProfile.valid_from == values["valid_from"],
        )
    )
    if profile is None:
        profile = AthleteProfile(account_id=account_id)
        session.add(profile)
    for name, value in values.items():
        setattr(profile, name, value)
    session.flush()
    return profile


def delete_profile(session: Session, account_id: int, profile_id: int) -> None:
    """Delete one profile of an account; the account's metrics are calculated again."""
    profile = session.get(AthleteProfile, profile_id)
    if profile is not None and profile.account_id == account_id:
        clear_metrics(session, account_id)
        session.delete(profile)
        session.flush()


def latest_value(session: Session, account_id: int, column: Any) -> Any:
    """Return the value of a column in the most recent workout where it is positive."""
    query = (
        select(column)
        .where(Workout.account_id == account_id, column > 0)
        .order_by(Workout.start_time.desc())
        .limit(1)
    )
    return session.scalar(query)


def profile_suggestions(session: Session, account_id: int) -> ProfileSuggestions:
    """HRmax from hrdata.userMaxHR in the workout list, VO2max from the fitness extension."""
    hr_max_setting = Workout.raw_summary["hrdata"]["userMaxHR"].as_integer()
    return ProfileSuggestions(
        hr_max=latest_value(session, account_id, hr_max_setting),
        vo2max=latest_value(session, account_id, Workout.vo2max),
    )
