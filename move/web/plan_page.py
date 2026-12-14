"""What the page of one plan shows: days, waypoints, notes and sharing."""

import re
from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import Plan
from move.db.queries.plan_archive import count_archived
from move.db.queries.plan_days import DayRow, day_rows
from move.db.queries.plan_waypoints import waypoint_rows
from move.db.queries.plans import member_ids
from move.db.queries.users import get_user, user_choices
from move.planning.categories import CATEGORY_LABELS, CATEGORY_SYMBOLS, category_choices
from move.web.formatting import dutch_decimal, whole_text
from move.web.plan_access import is_owner
from move.web.plan_ridden import RiddenDay, day_choices, ridden_days
from move.web.templating import templates
from move.web.viewer import Viewer

METRES_PER_KM = 1000
# Ten colours, ordered so that days next to each other (also day 10 and day 11, which starts
# again with the first) differ clearly in normal vision and with red-green colour blindness
# (Machado et al., 2009: CIELAB distance at least 46). Each has at least 3:1 contrast against
# the white edge the map draws under a day.
DAY_COLORS = (
    "#4363d8", "#e6194b", "#911eb4", "#2f9e44", "#008080",
    "#e8690c", "#f032e6", "#9a6324", "#000075", "#800000",
)  # fmt: skip


@dataclass(frozen=True)
class DayView:
    """A day with its colour on the map and its numbers as text."""

    day: DayRow
    number: int
    color: str
    distance_text: str
    ascent_text: str

    @property
    def label(self) -> str:
        """'Dag 2: door het bos' says which day it is; another name gets its number: '2. Bos'.
        As dayLabel in plan_map.js."""
        own_number = re.compile(rf"dag\s*{self.number}\b", re.IGNORECASE)
        return (
            self.day.name if own_number.match(self.day.name) else f"{self.number}. {self.day.name}"
        )


@dataclass(frozen=True)
class ShareOption:
    """A person the owner can share the plan with: form field, name, ticked or not."""

    field: str
    label: str
    checked: bool


def km_text(distance_m: float) -> str:
    """A distance in km with one decimal, e.g. '84,3 km'."""
    return f"{dutch_decimal(distance_m / METRES_PER_KM, 1)} km"


def day_views(rows: list[DayRow]) -> list[DayView]:
    """The days numbered from 1, each with its own colour."""
    return [
        DayView(row, index + 1, DAY_COLORS[index % len(DAY_COLORS)], km_text(row.distance_m),
                whole_text(row.ascent_m, "m"))
        for index, row in enumerate(rows)
    ]  # fmt: skip


def owner_name(session: Session, plan: Plan) -> str:
    """The username of the owner; the admin's name from .env."""
    if plan.owner_user_id is None:
        return get_settings().admin_username
    user = get_user(session, plan.owner_user_id)
    return user.username if user else "?"


def share_options(session: Session, plan: Plan) -> list[ShareOption]:
    """Everyone except the owner: the users, and the admin unless the admin owns the plan."""
    members = member_ids(session, plan.id)
    options = [
        ShareOption(f"member_{user_id}", username, user_id in members)
        for user_id, username in user_choices(session)
        if user_id != plan.owner_user_id
    ]
    if plan.owner_user_id is not None:
        admin = f"{get_settings().admin_username} (beheerder)"
        options.insert(0, ShareOption("admin", admin, plan.shared_with_admin))
    return options


def ridden_context(ridden: dict[int, RiddenDay]) -> dict:
    """The ridden days, how many are complete, and the workout ids the map draws."""
    shown = [entry for day in ridden.values() for entry in day.workouts]
    return {
        "ridden": ridden,
        "ridden_count": sum(day.is_complete for day in ridden.values()),
        "ridden_ids": sorted({entry.id for entry in shown}),
        "added_ids": sorted({entry.id for entry in shown if entry.is_manual}),
    }


def plan_context(session: Session, viewer: Viewer, plan: Plan) -> dict:
    """Everything plan.html needs about one plan."""
    days = day_views(day_rows(session, plan.id))
    ridden = ridden_days(session, day_choices(session, plan.id, viewer))
    return {
        **ridden_context(ridden),
        "plan": plan,
        "days": days,
        "total_distance": km_text(sum(view.day.distance_m for view in days)),
        "total_ascent": whole_text(sum(view.day.ascent_m or 0 for view in days), "m"),
        "waypoints": waypoint_rows(session, plan.id),
        "is_owner": is_owner(plan, viewer),
        "owner_name": owner_name(session, plan),
        "share_options": share_options(session, plan),
        "categories": category_choices(),
        "category_labels": CATEGORY_LABELS,
        "category_symbols": CATEGORY_SYMBOLS,
        "archive_count": count_archived(session, plan.id),
    }


def render_plan(
    request: Request, session: Session, viewer: Viewer, plan: Plan, extra: dict | None = None
) -> HTMLResponse:
    """The planning page; extra holds form errors or a notes conflict, with status 400/409."""
    extra = dict(extra or {})
    status = extra.pop("status_code", 200)
    context = (
        plan_context(session, viewer, plan)
        | {"errors": {}, "notes_draft": None, "notes_version": None}
        | extra
    )
    return templates.TemplateResponse(request, "plan.html", context, status_code=status)
