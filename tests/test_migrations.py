"""The migrations create exactly the schema the models describe, and can be undone."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from geoalchemy2 import alembic_helpers
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import Session

import move.db.models  # noqa: F401  (registers every table)
from move.db.base import Base
from move.db.queries.accounts import create_account
from tests.conftest import alembic_config, fresh_migrated_database
from tests.geo_helpers import add_route_workout
from tests.sync_helpers import TEST_ENCRYPTION_KEY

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


def test_downgrading_below_the_seeded_sports_is_refused_while_workouts_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Workouts point to the seeded activities, so 0003 explains why it cannot be undone."""
    monkeypatch.setattr("move.security.encryption.configured_key", lambda: TEST_ENCRYPTION_KEY)
    url = fresh_migrated_database("_seeded_downgrade")
    data_engine = create_engine(url)
    with Session(data_engine) as session:
        add_route_workout(
            session, create_account(session, "Data", "key").id, "LINESTRING(5 45, 5.01 45)", 1
        )
        session.commit()
    data_engine.dispose()
    with pytest.raises(RuntimeError, match="1 workouts refer to"):
        command.downgrade(alembic_config(url), "0002")


def test_inspiration_routes_get_parts_and_become_one_line_again() -> None:
    """0031 keeps every point; undoing it closes the gap of a joined route."""
    url = fresh_migrated_database("_inspiration_parts")
    command.downgrade(alembic_config(url), "0030")
    engine = create_engine(url)
    add = "INSERT INTO inspiration_routes (name, source_file, route) VALUES ('a', 'a.gpx', {})"
    line = "LINESTRING Z (4 50 1,4 51 2)"
    with engine.begin() as connection:
        connection.execute(text(add.format(f"ST_GeomFromText('{line}', 4326)")))
    command.upgrade(alembic_config(url), "0031")
    with engine.begin() as connection:
        shown = connection.execute(text("SELECT ST_AsText(route) FROM inspiration_routes"))
        assert shown.scalar_one() == "MULTILINESTRING Z ((4 50 1,4 51 2))"
        parts = "MULTILINESTRING Z ((4 50 1,4 51 2),(4 52 3,4 53 4))"
        connection.execute(text(f"UPDATE inspiration_routes SET route = 'SRID=4326;{parts}'"))
    command.downgrade(alembic_config(url), "0030")
    with engine.connect() as connection:
        shown = connection.execute(text("SELECT ST_AsText(route) FROM inspiration_routes"))
        assert shown.scalar_one() == "LINESTRING Z (4 50 1,4 51 2,4 52 3,4 53 4)"
    engine.dispose()
