"""All plans a viewer may see at a glance: their size and a coarse line per day for the map."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries.plan_days import horizontal_length_m

GEOJSON_DECIMALS = 5  # about 1 m, plenty for a map of whole tours


@dataclass(frozen=True)
class PlanSize:
    """How many days a plan has, how long it is and how much it climbs (known days only)."""

    day_count: int
    distance_m: float
    ascent_m: float | None


def plan_sizes(session: Session, plan_ids: list[int]) -> dict[int, PlanSize]:
    """The size of each plan that has days; plans without days are left out."""
    query = (
        select(
            PlanDay.plan_id,
            func.count(),
            func.sum(horizontal_length_m(PlanDay.route)),
            func.sum(PlanDay.ascent_m),
        )
        .where(PlanDay.plan_id.in_(plan_ids))
        .group_by(PlanDay.plan_id)
    )
    return {plan_id: PlanSize(*size) for plan_id, *size in session.execute(query)}


def overview_lines(
    session: Session, plan_ids: list[int], tolerance_deg: float
) -> list[tuple[int, str]]:
    """(plan id, GeoJSON of a simplified 2D route) per day, in the order of the days."""
    simplified = func.ST_SimplifyPreserveTopology(func.ST_Force2D(PlanDay.route), tolerance_deg)
    query = (
        select(PlanDay.plan_id, func.ST_AsGeoJSON(simplified, GEOJSON_DECIMALS))
        .where(PlanDay.plan_id.in_(plan_ids))
        .order_by(PlanDay.plan_id, PlanDay.position)
    )
    return [tuple(row) for row in session.execute(query)]
