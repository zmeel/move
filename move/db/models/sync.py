"""Log of synchronisation runs and the app-wide settings."""

from datetime import datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from move.db.base import Base, allowed_values

SYNC_STATUSES = ("running", "succeeded", "failed")


class SyncRun(Base):
    """One synchronisation of one account with Sports Tracker."""

    __tablename__ = "sync_runs"
    __table_args__ = (allowed_values("status", SYNC_STATUSES),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(10), server_default="running")
    new_count: Mapped[int] = mapped_column(server_default="0")
    updated_count: Mapped[int] = mapped_column(server_default="0")
    error_count: Mapped[int] = mapped_column(server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)


class AppSetting(Base):
    """A setting that can be changed in the UI, such as the heart rate zone model."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
