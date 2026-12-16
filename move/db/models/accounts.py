"""Sports Tracker accounts and the physiological profile of the person behind each account."""

from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import Date, ForeignKey, LargeBinary, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression, func

from move.db.base import Base, allowed_values

AUTH_METHODS = ("session_key", "password")
SEXES = ("male", "female")


class Account(Base):
    """A Sports Tracker account whose workouts Move imports. Secrets are stored encrypted.

    `user_id` is the user the account belongs to; NULL means it belongs to the admin.
    `zone_model` is the account's own heart rate zone model; NULL uses the default one.
    """

    __tablename__ = "accounts"
    __table_args__ = (allowed_values("auth_method", AUTH_METHODS),)

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100), unique=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    auth_method: Mapped[str] = mapped_column(String(20), server_default="session_key")
    username: Mapped[str | None] = mapped_column(String(255))
    encrypted_session_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    encrypted_password: Mapped[bytes | None] = mapped_column(LargeBinary)
    needs_new_key: Mapped[bool] = mapped_column(server_default=expression.false())
    is_active: Mapped[bool] = mapped_column(server_default=expression.true())
    privacy_zone_center: Mapped[object | None] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False)
    )
    privacy_zone_radius_m: Mapped[int | None]
    zone_model: Mapped[dict | None]
    last_synced_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AthleteProfile(Base):
    """Physiological values of an account's owner, valid from a date until the next profile."""

    __tablename__ = "athlete_profiles"
    __table_args__ = (
        UniqueConstraint("account_id", "valid_from"),
        allowed_values("sex", SEXES),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    valid_from: Mapped[date] = mapped_column(Date)
    sex: Mapped[str] = mapped_column(String(6))
    birth_year: Mapped[int] = mapped_column(SmallInteger)
    weight_kg: Mapped[float | None]
    hr_max: Mapped[int | None] = mapped_column(SmallInteger)
    hr_rest: Mapped[int | None] = mapped_column(SmallInteger)
    vo2max: Mapped[float | None]
    ftp_w: Mapped[int | None] = mapped_column(SmallInteger)
    # DFA alpha1 at the aerobic and anaerobic threshold from a test; empty means 0.75 and 0.5.
    alpha1_aerobic: Mapped[float | None]
    alpha1_anaerobic: Mapped[float | None]
