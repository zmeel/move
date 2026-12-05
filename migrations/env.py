"""Alembic environment: runs the migrations against Move's database."""

from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine, pool

import move.db.models  # noqa: F401  (registers every table on Base.metadata)
from move.config import get_settings
from move.db.base import Base


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Compare only Move's own tables, never the ones PostGIS installs (tiger, topology, ...)."""
    is_foreign_table = type_ == "table" and reflected and compare_to is None
    if is_foreign_table:
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def database_url() -> str:
    """Use the URL set by the caller (for example the tests), else the app settings."""
    return context.config.get_main_option("sqlalchemy.url") or get_settings().database_url


def configure_context(**options) -> None:
    """Configure Alembic with the options that online and offline mode share."""
    context.configure(
        target_metadata=Base.metadata,
        include_object=include_object,
        compare_type=True,
        **options,
    )


def run_migrations_offline() -> None:
    """Write the migrations as SQL instead of running them ('alembic upgrade --sql')."""
    configure_context(url=database_url(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations on the database."""
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        configure_context(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


def configure_logging() -> None:
    """Use the log settings from alembic.ini, so 'Running upgrade ...' shows in the logs."""
    if context.config.config_file_name is not None:
        fileConfig(context.config.config_file_name, disable_existing_loggers=False)


configure_logging()
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
