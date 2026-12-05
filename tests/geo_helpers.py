"""Synthetic routes for the map tests: straight lines measured in metres from a made-up origin."""

from datetime import UTC, datetime, timedelta
from math import cos, radians

from sqlalchemy.orm import Session

from move.db.models import Workout
from move.db.queries.accounts import create_account

ORIGIN_LATITUDE = 45.0  # synthetic: no real place of the user
ORIGIN_LONGITUDE = 5.0
METRES_PER_DEGREE_LATITUDE = 111_320.0
WALKING_ACTIVITY_ID = 0
CYCLING_ACTIVITY_ID = 2
FIRST_START = datetime(2024, 6, 1, 8, tzinfo=UTC)


def position(east_m: float, north_m: float) -> tuple[float, float]:
    """Longitude and latitude of a point east_m and north_m from the origin."""
    latitude = ORIGIN_LATITUDE + north_m / METRES_PER_DEGREE_LATITUDE
    metres_per_degree_longitude = METRES_PER_DEGREE_LATITUDE * cos(radians(ORIGIN_LATITUDE))
    return ORIGIN_LONGITUDE + east_m / metres_per_degree_longitude, latitude


def east_line(length_m: float, north_m: float = 0.0, steps: int = 1) -> str:
    """WKT of a line going east from (0, north_m), with `steps` segments of equal length."""
    points = [position(length_m * step / steps, north_m) for step in range(steps + 1)]
    return "SRID=4326;LINESTRING(" + ", ".join(f"{lon} {lat}" for lon, lat in points) + ")"


FIXED_COLUMNS = {
    "duration_s": 600.0,
    "list_item_hash": "0" * 64,
    "raw_summary": {},
    "source": "fit",
}


def add_route_workout(
    session: Session,
    account_id: int,
    route_wkt: str,
    day: int,
    activity_id: int = WALKING_ACTIVITY_ID,
) -> int:
    """Store a workout with only a route; `day` sets the start (newer for higher days)."""
    workout = Workout(
        account_id=account_id,
        workout_key=f"synthetic-route-{day}",
        activity_id=activity_id,
        start_time=FIRST_START + timedelta(days=day),
        route=route_wkt,
        **FIXED_COLUMNS,
    )
    session.add(workout)
    session.flush()
    return workout.id


def new_account(session: Session) -> int:
    """An account to hang synthetic workouts on."""
    return create_account(session, "Kaart", "fake-key").id
