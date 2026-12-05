"""Performance test of SPEC section 7: are the queries fast with 1000 workouts x 5000 samples?

Creates a separate database '<MOVE_DATABASE_URL name>_perf' (dropped and refilled each run),
times the queries behind the screens and prints a Markdown table for docs/performance.md.

Usage: MOVE_DATABASE_URL=... python scripts/performance_test.py [--keep]
"""

import argparse
import os
import statistics
import time
from collections.abc import Callable
from zoneinfo import ZoneInfo

from performance_cases import timed_cases
from performance_seed import create_performance_database
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter
from move.metrics.compute import compute_pending_metrics

REPEATS = 5
MS_PER_S = 1000
SIZE_SQL = """
SELECT relname, n_live_tup, pg_size_pretty(pg_total_relation_size(relid))
FROM pg_stat_user_tables WHERE relname IN ('workouts', 'workout_samples') ORDER BY relname
"""
ZONE = ZoneInfo("Europe/Amsterdam")


def time_ms(action: Callable[[], object]) -> tuple[float, float]:
    """First run and median of REPEATS further runs, in milliseconds."""
    started = time.perf_counter()
    action()
    first_ms = (time.perf_counter() - started) * MS_PER_S
    runs = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        action()
        runs.append((time.perf_counter() - started) * MS_PER_S)
    return first_ms, statistics.median(runs)


def print_sizes(engine: Engine) -> None:
    """Rows and size on disk of the two largest tables."""
    print("| Tabel | Rijen | Grootte (incl. indexen) |\n|---|---:|---:|")
    with engine.connect() as connection:
        for name, rows, size in connection.execute(text(SIZE_SQL)):
            print(f"| `{name}` | {rows:,} | {size} |".replace(",", "."))


def print_timings(session: Session) -> None:
    """Time every case and print a Markdown row per case."""
    walk_id = session.scalar(select(Workout.id).where(Workout.activity_id == 0).limit(1))
    print("\n| Wat | Eerste keer (ms) | Mediaan (ms) |\n|---|---:|---:|")
    for label, action in timed_cases(session, walk_id, WorkoutFilter(), ZONE):
        first_ms, median_ms = time_ms(action)
        print(f"| {label} | {first_ms:.0f} | {median_ms:.0f} |")
        session.rollback()


def main() -> None:
    """Fill the performance database, print sizes and timings, and drop it unless --keep."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="keep the database afterwards")
    base_url = make_url(os.environ["MOVE_DATABASE_URL"])
    url = base_url.set(database=f"{base_url.database}_perf")
    keep = parser.parse_args().keep
    started = time.perf_counter()
    engine = create_performance_database(url)
    print(f"Database gevuld in {time.perf_counter() - started:.0f} s.\n")
    print_sizes(engine)
    started = time.perf_counter()
    computed = compute_pending_metrics(sessionmaker(bind=engine))
    print(f"\nWorker: metrics van {computed} workouts in {time.perf_counter() - started:.0f} s.")
    with Session(engine) as session:
        print_timings(session)
    engine.dispose()
    if not keep:
        drop_database(url)


def drop_database(url) -> None:
    """Remove the performance database again."""
    maintenance = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with maintenance.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
    maintenance.dispose()


if __name__ == "__main__":
    main()
