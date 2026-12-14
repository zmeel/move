"""What the page of a day shows about its route and the alternatives next to it: whose the
route is, who may change it, what the viewer may do with it, each alternative with its numbers,
and how many routes the archive of the plan holds.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import Plan, PlanDay
from move.db.queries.plan_alternatives import AlternativeRow, alternative_rows
from move.db.queries.plan_archive import count_archived
from move.db.queries.users import get_user
from move.web.formatting import whole_text
from move.web.plan_page import km_text
from move.web.route_subjects import may_change
from move.web.templating import local_time
from move.web.viewer import Viewer


@dataclass(frozen=True)
class AlternativeLine:
    """An alternative as the page of the day lists it."""

    row: AlternativeRow
    owner_name: str
    numbers: str  # distance, and the climbing when known
    made_at: str
    may_change: bool  # rename, edit, take away
    is_own: bool


def owner_name(session: Session, owner_id: int | None) -> str:
    """The name of whoever owns a route; the admin's for None (or a user who is gone)."""
    user = None if owner_id is None else get_user(session, owner_id)
    return get_settings().admin_username if user is None else user.username


def changers_text(route_owner: str, plan_maker: str) -> str:
    """Who may change the day's route, each person named once."""
    if route_owner == plan_maker:
        return f"{route_owner} (eigenaar van de route en maker van de tocht)"
    return f"{route_owner} (eigenaar van de route) of {plan_maker} (maker van de tocht)"


def route_numbers_text(distance_m: float, ascent_m: float | None) -> str:
    """'42,3 km · ↑ 512 m', without the climbing when it is not known."""
    climb = "" if ascent_m is None else f" · ↑ {whole_text(ascent_m, 'm')}"
    return km_text(distance_m) + climb


def alternative_line(row: AlternativeRow, viewer: Viewer, plan: Plan) -> AlternativeLine:
    """One alternative with what the viewer may do with it."""
    return AlternativeLine(
        row, row.owner_name or get_settings().admin_username,
        route_numbers_text(row.distance_m, row.ascent_m), local_time(row.created_at),
        may_change(plan, viewer, row.owner_user_id), row.owner_user_id == viewer.user_id,
    )  # fmt: skip


def routes_context(session: Session, viewer: Viewer, plan: Plan, day: PlanDay) -> dict:
    """Whose the day's route is, who may change it and whether the viewer may, its alternatives
    and the number of archived routes of the plan."""
    rows = alternative_rows(session, day.id)
    route_owner = owner_name(session, day.route_owner_id)
    return {
        "route_owner": route_owner,
        "route_changers": changers_text(route_owner, owner_name(session, plan.owner_user_id)),
        "may_change_day": may_change(plan, viewer, day.route_owner_id),
        "alternatives": [alternative_line(row, viewer, plan) for row in rows],
        "archive_count": count_archived(session, plan.id),
    }
