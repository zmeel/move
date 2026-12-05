"""The migrations create exactly the schema the models describe, and can be undone."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from geoalchemy2 import alembic_helpers
from sqlalchemy import Engine, create_engine, inspect, text

import move.db.models  # noqa: F401  (registers every table)
from move.db.base import Base
from tests.conftest import alembic_config, fresh_migrated_database

pytestmark = pytest.mark.integration

SUPPORTED_SPORTS = {"walking", "cycling", "indoor_cycling", "weight_training", "pilates"}


def include_move_tables(obj, name, type_, reflected, compare_to) -> bool:
    """Same filter as migrations/env.py: ignore tables that PostGIS installs itself."""
    if type_ == "table" and reflected and compare_to is None:
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def test_migrations_match_models(engine: Engine) -> None:
    """After 'upgrade head' there is no difference between the database and the models."""
    with engine.connect() as connection:
        options = {"include_object": include_move_tables, "compare_type": True}
        context = MigrationContext.configure(connection, opts=options)
        differences = compare_metadata(context, Base.metadata)
    assert differences == []


def test_supported_sports_are_seeded(engine: Engine) -> None:
    """The five sports from the SPEC plus 'other' exist, and walking is activityId 0."""
    with engine.connect() as connection:
        codes = set(connection.execute(text("SELECT code FROM sport_types")).scalars())
        walking_id = connection.execute(
            text(
                "SELECT activity_id FROM activity_types a JOIN sport_types s "
                "ON s.id = a.sport_type_id WHERE s.code = 'walking'"
            )
        ).scalar_one()
    assert codes == SUPPORTED_SPORTS | {"other"}
    assert walking_id == 0


def test_downgrade_and_upgrade_again() -> None:
    """All migrations can be undone and applied again on a separate database."""
    url = fresh_migrated_database("_roundtrip")
    command.downgrade(alembic_config(url), "base")
    roundtrip_engine = create_engine(url)
    assert "workouts" not in inspect(roundtrip_engine).get_table_names()
    command.upgrade(alembic_config(url), "head")
    assert "workouts" in inspect(roundtrip_engine).get_table_names()
    roundtrip_engine.dispose()
