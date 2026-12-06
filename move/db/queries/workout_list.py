"""The workouts list: filter on account, sport and period, sort, and split into pages."""

from dataclasses import dataclass
from datetime import datetime
from math import ceil
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from move.db.models import Account, ActivityType, SportType, Workout

PAGE_SIZE = 50
SORT_COLUMNS = {
    "date": Workout.start_time,
    "duration": Workout.duration_s,
    "distance": Workout.distance_m,
    "ascent": Workout.ascent_m,
}
DEFAULT_SORT = "date"


@dataclass(frozen=True)
class WorkoutFilter:
    """What the list shows; times are UTC, the end is exclusive.

    `visible_account_ids` are the accounts the viewer may see (None: all). The web app always
    fills it in from the logged-in viewer; `account_id` is the account chosen in the filter.
    """

    visible_account_ids: frozenset[int] | None = None
    account_id: int | None = None
    sport_code: str | None = None
    start_from: datetime | None = None
    start_before: datetime | None = None
    sort: str = DEFAULT_SORT
    descending: bool = True
    page: int = 1


@dataclass(frozen=True)
class WorkoutRow:
    """One line of the workouts list."""

    id: int
    start_time: datetime
    account_name: str
    sport_code: str
    sport_name: str
    duration_s: float
    distance_m: float | None
    ascent_m: float | None
    avg_hr: int | None
    avg_speed_ms: float | None
    source: str
    was_cleaned: bool


@dataclass(frozen=True)
class WorkoutPage:
    """A page of the list, with the total number of matching workouts."""

    rows: list[WorkoutRow]
    total: int
    page: int
    page_count: int


def apply_filter(query: Select, workout_filter: WorkoutFilter) -> Select:
    """Restrict a query on workouts (joined with sport_types) to the filter."""
    if workout_filter.visible_account_ids is not None:
        query = query.where(Workout.account_id.in_(workout_filter.visible_account_ids))
    if workout_filter.account_id is not None:
        query = query.where(Workout.account_id == workout_filter.account_id)
    if workout_filter.sport_code is not None:
        query = query.where(SportType.code == workout_filter.sport_code)
    if workout_filter.start_from is not None:
        query = query.where(Workout.start_time >= workout_filter.start_from)
    if workout_filter.start_before is not None:
        query = query.where(Workout.start_time < workout_filter.start_before)
    return query


def base_query(*columns: Any) -> Select:
    """Select from workouts joined with their sport and account."""
    return (
        select(*columns)
        .select_from(Workout)
        .join(ActivityType, Workout.activity_id == ActivityType.activity_id)
        .join(SportType, ActivityType.sport_type_id == SportType.id)
        .join(Account, Workout.account_id == Account.id)
    )


def order_by(query: Select, workout_filter: WorkoutFilter) -> Select:
    """Sort on the chosen column (empty values last), then by start time."""
    column = SORT_COLUMNS.get(workout_filter.sort, SORT_COLUMNS[DEFAULT_SORT])
    direction = column.desc() if workout_filter.descending else column.asc()
    return query.order_by(direction.nulls_last(), Workout.start_time.desc(), Workout.id)


def was_cleaned(cleaning_report: dict | None) -> bool:
    """True when the import removed or filled in any value."""
    return any((cleaning_report or {}).values())


def row_from(result: Any) -> WorkoutRow:
    """Build a list row from a query result."""
    return WorkoutRow(
        id=result.id,
        start_time=result.start_time,
        account_name=result.display_name,
        sport_code=result.code,
        sport_name=result.name_nl,
        duration_s=result.duration_s,
        distance_m=result.distance_m,
        ascent_m=result.ascent_m,
        avg_hr=result.avg_hr,
        avg_speed_ms=result.avg_speed_ms,
        source=result.source,
        was_cleaned=was_cleaned(result.cleaning_report),
    )


LIST_COLUMNS = (
    Workout.id,
    Workout.start_time,
    Account.display_name,
    SportType.code,
    SportType.name_nl,
    Workout.duration_s,
    Workout.distance_m,
    Workout.ascent_m,
    Workout.avg_hr,
    Workout.avg_speed_ms,
    Workout.source,
    Workout.cleaning_report,
)


def list_workouts(session: Session, workout_filter: WorkoutFilter) -> WorkoutPage:
    """Return one page of workouts that match the filter."""
    total = session.scalar(apply_filter(base_query(func.count()), workout_filter))
    page_count = max(1, ceil(total / PAGE_SIZE))
    page = min(max(workout_filter.page, 1), page_count)
    query = order_by(apply_filter(base_query(*LIST_COLUMNS), workout_filter), workout_filter)
    results = session.execute(query.limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE))
    return WorkoutPage([row_from(result) for result in results], total, page, page_count)
