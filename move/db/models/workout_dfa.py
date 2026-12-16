"""DFA alpha1 per workout: what the RR intervals say about the aerobic threshold.

A separate table, not workout_metrics: alpha1 needs no athlete profile, only its optional alpha1
levels, so a workout without a profile still gets a row, and the row hangs on the RR intervals,
so it disappears with them on re-import. A profile change deletes the rows of that account.
"""

from datetime import datetime

from sqlalchemy import REAL, ForeignKey, Integer, SmallInteger
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from move.db.base import Base


class WorkoutDfa(Base):
    """Summary of the two-minute alpha1 windows of a workout with RR intervals."""

    __tablename__ = "workout_dfa"

    workout_id: Mapped[int] = mapped_column(
        ForeignKey("workout_hrv.workout_id", ondelete="CASCADE"), primary_key=True
    )
    algorithm_version: Mapped[int] = mapped_column(SmallInteger)
    window_count: Mapped[int]
    skipped_count: Mapped[int]
    # Of the skipped windows: those lost only because the heart rate changed more than 10 bpm.
    unstable_count: Mapped[int] = mapped_column(Integer, server_default="0")
    # Mean share (0-1) of artefact beats per window.
    artefact_share: Mapped[float] = mapped_column(REAL)
    alpha1_median: Mapped[float | None] = mapped_column(REAL)
    # The alpha1 levels used: the profile's, else 0.75 and 0.5.
    alpha1_aerobic: Mapped[float] = mapped_column(REAL)
    alpha1_anaerobic: Mapped[float] = mapped_column(REAL)
    # Heart rate where alpha1 crosses the aerobic level; None when the workout does not span it.
    hrvt1_bpm: Mapped[float | None] = mapped_column(REAL)
    # Seconds with alpha1 above the aerobic level, between the levels and below the anaerobic.
    alpha1_zones_s: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    # Heart rate and alpha1 of every window with alpha1, in time order (for the level estimate).
    window_hr_bpm: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    window_alpha1: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    calculated_at: Mapped[datetime] = mapped_column(server_default=func.now())
