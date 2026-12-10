"""Log of synchronisation runs and the app-wide settings."""

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from move.db.base import Base, allowed_values

SYNC_STATUSES = ("queued", "running", "succeeded", "failed")
ACTIVE_SYNC_STATUSES = ("queued", "running")


class SyncRun(Base):
    """One synchronisation of one account with Sports Tracker.

    The web app queues a run ('queued'); the worker carries it out. An account never has
    more than one queued or running synchronisation.
    """

    __tablename__ = "sync_runs"
    __table_args__ = (
        allowed_values("status", SYNC_STATUSES),
        Index(
            "uq_sync_runs_account_id_active",
            "account_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index("ix_sync_runs_account_id_started_at", "account_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(10), server_default="running")
    new_count: Mapped[int] = mapped_column(server_default="0")
    updated_count: Mapped[int] = mapped_column(server_default="0")
    error_count: Mapped[int] = mapped_column(server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)


class ImportFailure(Base):
    """A workout whose import failed, with the list item it failed on.

    After MAX_IMPORT_ATTEMPTS failures of the same list item the worker skips it, so a broken
    workout is not downloaded again on every synchronisation. A changed list item (another
    hash) is tried again; a successful import removes the row.
    """

    __tablename__ = "import_failures"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    workout_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    list_item_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(server_default="1")
    last_failed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AppSetting(Base):
    """A setting that can be changed in the UI, such as the heart rate zone model."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
