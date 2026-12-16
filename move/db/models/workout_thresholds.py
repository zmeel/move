"""Suunto's ZoneSense thresholds per workout, as the watch wrote them in the FIT file.

A row means the FIT file was read for them; both values are None when the watch had none.
"""

from sqlalchemy import REAL, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from move.db.base import Base


class WorkoutSuuntoThresholds(Base):
    """Heart rates of the aerobic and anaerobic threshold according to Suunto ZoneSense."""

    __tablename__ = "workout_suunto_thresholds"

    workout_id: Mapped[int] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), primary_key=True
    )
    aerobic_threshold_bpm: Mapped[float | None] = mapped_column(REAL)
    anaerobic_threshold_bpm: Mapped[float | None] = mapped_column(REAL)
