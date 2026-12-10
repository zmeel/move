"""Settings changed in the UI, stored as JSON per key in app_settings."""

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.models import AppSetting


def read_setting(session: Session, key: str) -> dict | None:
    """The stored value of a setting, or None when it was never changed."""
    setting = session.get(AppSetting, key)
    return None if setting is None else setting.value


def write_setting(session: Session, key: str, value: dict) -> None:
    """Store a setting, replacing an earlier value."""
    statement = insert(AppSetting).values(key=key, value=value)
    statement = statement.on_conflict_do_update(
        index_elements=["key"], set_={"value": value, "updated_at": func.now()}
    )
    session.execute(statement)
