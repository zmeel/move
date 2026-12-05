"""Synthetic data for the performance test of SPEC section 7: 1000 workouts x 5000 samples.

Everything is generated in SQL (generate_series), around a made-up origin (45 N, 5 E),
so no real place or person is involved. Used by scripts/performance_test.py.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL

from move.db.session import CONNECTION_OPTIONS

WORKOUT_COUNT = 1000
SAMPLES_PER_WORKOUT = 5000
MAINTENANCE_DATABASE = "postgres"
ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"

ACCOUNT_SQL = """
INSERT INTO accounts (display_name) VALUES ('Prestatietest') RETURNING id
"""
PROFILE_SQL = """
INSERT INTO athlete_profiles (account_id, valid_from, sex, birth_year, weight_kg, hr_max, hr_rest)
VALUES (:account_id, DATE '2020-01-01', 'male', 1970, 80, 180, 55)
"""
# Every fourth workout is indoor cycling (heart rate, no GPS); the rest are walks and rides
# on loops of 500-2300 m radius that overlap, like real routes from home.
WORKOUTS_SQL = """
INSERT INTO workouts (account_id, workout_key, activity_id, start_time, duration_s,
                      distance_m, avg_speed_ms, hr_coverage, list_item_hash, raw_summary, source)
SELECT :account_id, 'perf-' || n,
       (ARRAY[0, 0, 2, 52])[n % 4 + 1],
       TIMESTAMPTZ '2021-01-01 08:00+00' + n * INTERVAL '1 day',
       :samples, CASE WHEN n % 4 = 3 THEN NULL ELSE :samples * speed END,
       speed, CASE WHEN n % 4 = 3 THEN 1.0 ELSE 0.0 END,
       md5(n::text) || md5(n::text), '{}'::jsonb, 'fit'
FROM generate_series(0, :count - 1) AS n,
     LATERAL (SELECT CASE n % 4 WHEN 2 THEN 5.5 ELSE 1.4 END AS speed) AS s
"""
SAMPLES_SQL = """
INSERT INTO workout_samples (workout_id, ts, lat, lon, elevation_m, hr, speed_ms,
                             distance_m, temperature_c)
SELECT w.id, w.start_time + k * INTERVAL '1 second',
       CASE WHEN indoor THEN NULL ELSE 45 + (cy + r * sin(angle)) / 111320 END,
       CASE WHEN indoor THEN NULL ELSE 5 + (cx + r * cos(angle)) / 78715 END,
       10 + 5 * sin(k / 300.0),
       CASE WHEN indoor THEN 120 + (k % 40) ELSE NULL END,
       w.avg_speed_ms, w.avg_speed_ms * k, 15
FROM workouts w
CROSS JOIN generate_series(0, :samples - 1) AS k
CROSS JOIN LATERAL (
    SELECT w.activity_id = 52 AS indoor,
           500 + (w.id % 10) * 200 AS r, (w.id % 7) * 300 AS cx, (w.id % 5) * 300 AS cy,
           2 * pi() * k / :samples AS angle
) AS shape
"""
ROUTES_SQL = """
UPDATE workouts w SET route = line.geom
FROM (SELECT workout_id, ST_MakeLine(position ORDER BY ts) AS geom
      FROM workout_samples WHERE position IS NOT NULL GROUP BY workout_id) AS line
WHERE line.workout_id = w.id
"""


def recreate_database(url: URL) -> None:
    """Drop the performance database if it exists and create it empty."""
    maintenance = create_engine(
        url.set(database=MAINTENANCE_DATABASE), isolation_level="AUTOCOMMIT"
    )
    with maintenance.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    maintenance.dispose()


def migrate(url: URL) -> None:
    """Create the schema with the Alembic migrations."""
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    command.upgrade(config, "head")


def fill(engine: Engine) -> None:
    """Insert the account, profile, workouts, samples and routes, then update statistics."""
    sizes = {"samples": SAMPLES_PER_WORKOUT, "count": WORKOUT_COUNT}
    with engine.begin() as connection:
        account_id = connection.execute(text(ACCOUNT_SQL)).scalar_one()
        connection.execute(text(PROFILE_SQL), {"account_id": account_id})
        connection.execute(text(WORKOUTS_SQL), {"account_id": account_id, **sizes})
        connection.execute(text(SAMPLES_SQL), sizes)
        connection.execute(text(ROUTES_SQL))
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM ANALYZE"))


def create_performance_database(url: URL) -> Engine:
    """A fresh, migrated database filled with the synthetic data."""
    recreate_database(url)
    migrate(url)
    engine = create_engine(url, connect_args=CONNECTION_OPTIONS)
    fill(engine)
    return engine
