"""Whether the database is still empty or holds workouts (for the back-up jobs)."""

from sqlalchemy import Engine, text

HAS_NO_TABLES = text(
    "SELECT to_regclass('public.alembic_version') IS NULL "
    "AND to_regclass('public.workouts') IS NULL"
)
WORKOUTS_TABLE = text("SELECT to_regclass('public.workouts')")
ANY_WORKOUT = text("SELECT EXISTS (SELECT 1 FROM workouts)")


def database_is_empty(engine: Engine) -> bool:
    """True when Move never created its tables here, as in a new database after a lost volume."""
    with engine.connect() as connection:
        return bool(connection.scalar(HAS_NO_TABLES))


def database_has_workouts(engine: Engine) -> bool:
    """True when the workouts table exists and holds at least one workout."""
    with engine.connect() as connection:
        if connection.scalar(WORKOUTS_TABLE) is None:
            return False
        return bool(connection.scalar(ANY_WORKOUT))
