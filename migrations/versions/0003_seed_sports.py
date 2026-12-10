"""Fill sport_types and activity_types with the sports found in phase 0.

Sources: SPEC section 3 and docs/api-notes.md (activityIds confirmed against the FIT files).
MET values: Ainsworth et al. (2011), Compendium of Physical Activities. They are only used
for workouts without heart rate and without speed (intensity source 'met_table').

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (id, code, Dutch name, has GPS, counts as strength, MET and the Compendium description)
SPORT_TYPES = [
    (1, "walking", "Wandelen", True, False, 3.5),  # walking 2.8-3.2 mph, level, moderate
    (2, "cycling", "Fietsen", True, False, 6.8),  # bicycling 10-11.9 mph, leisure, light
    (3, "indoor_cycling", "Spinnen", False, False, 7.0),  # bicycling, stationary, general
    (4, "weight_training", "Krachttraining", False, True, 3.5),  # resistance training, 8-15 reps
    (5, "pilates", "Pilates", False, True, 3.0),  # pilates, general
    (6, "other", "Overig", False, False, 4.0),  # no single Compendium entry: moderate default
]

# (Sports Tracker activityId, name, FIT sport, FIT sub-sport, Move sport_types.id)
ACTIVITY_TYPES = [
    (0, "Walking", "walking", None, 1),
    (2, "Cycling", "cycling", None, 2),
    (52, "Indoor cycling", "cycling", "indoor_cycling", 3),
    (23, "Gym", "training", "strength_training", 4),
    (51, "Yoga", "training", "yoga", 5),
    (1, "Running", "running", None, 6),
    (4, "Other 1", "generic", None, 6),
    (9, "Other 6", "generic", None, 6),
    (15, "Rowing", "rowing", None, 6),
    (21, "Swimming", "swimming", None, 6),
    (34, "Tennis", "tennis", None, 6),
    (54, "Crossfit", "training", None, 6),
    (61, "Stand-up paddling", "stand_up_paddleboarding", None, 6),
    (68, "Multisport", "multisport", None, 6),
    (70, "Trekking", "hiking", None, 6),
    (83, "Mountaineering", "mountaineering", None, 6),
    (85, "Open water swimming", "swimming", "open_water", 6),
]

SPORT_TYPE_COLUMNS = ("id", "code", "name_nl", "has_gps", "counts_as_strength", "default_met")
ACTIVITY_TYPE_COLUMNS = ("activity_id", "name", "fit_sport", "fit_sub_sport", "sport_type_id")


def insert_rows(table_name: str, column_names: tuple[str, ...], rows: list[tuple]) -> None:
    """Insert rows into a table, given as tuples in the order of column_names."""
    table = sa.table(table_name, *(sa.column(name) for name in column_names))
    op.bulk_insert(table, [dict(zip(column_names, row, strict=True)) for row in rows])


def upgrade() -> None:
    """Insert the sports and the Sports Tracker activities."""
    insert_rows("sport_types", SPORT_TYPE_COLUMNS, SPORT_TYPES)
    insert_rows("activity_types", ACTIVITY_TYPE_COLUMNS, ACTIVITY_TYPES)
    op.execute("SELECT setval('sport_types_id_seq', (SELECT max(id) FROM sport_types))")


def refuse_when_workouts_exist() -> None:
    """Stop the downgrade with a clear message: workouts point to the seeded activities."""
    workout_count = op.get_bind().scalar(sa.text("SELECT count(*) FROM workouts"))
    if workout_count:
        raise RuntimeError(
            f"Downgrade below 0003 removes the sports that {workout_count} workouts refer to. "
            "Restore a back-up instead, or delete the workouts first."
        )


def downgrade() -> None:
    """Remove the seeded rows, and activities added later for these sports."""
    refuse_when_workouts_exist()
    activity_ids = ", ".join(str(row[0]) for row in ACTIVITY_TYPES)
    op.execute(
        f"DELETE FROM activity_types WHERE activity_id IN ({activity_ids}) "
        f"OR sport_type_id BETWEEN 1 AND {len(SPORT_TYPES)}"
    )
    op.execute(f"DELETE FROM sport_types WHERE id BETWEEN 1 AND {len(SPORT_TYPES)}")
