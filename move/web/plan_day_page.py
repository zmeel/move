"""What the page of one day of a plan shows: its route, profile and workouts, and the forms
that change the day. All editing of a day happens there; the plan page gives the overview.
"""

from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDay
from move.db.queries.plan_days import day_rows
from move.planning.categories import CATEGORY_SYMBOLS, category_choices
from move.web.plan_access import PlanRequest
from move.web.plan_page import DayView, day_views, ridden_context
from move.web.plan_ridden import day_choices, ridden_days
from move.web.templating import templates
from move.web.viewer import Viewer


def neighbours(views: list[DayView], index: int) -> dict:
    """The day before and after the one shown, for the links between days (None at the ends)."""
    return {
        "previous": views[index - 1] if index > 0 else None,
        "next": views[index + 1] if index + 1 < len(views) else None,
    }


def day_context(session: Session, viewer: Viewer, plan: Plan, day: PlanDay) -> dict:
    """Everything plan_day.html needs about one day."""
    views = day_views(day_rows(session, plan.id))
    index = [view.day.id for view in views].index(day.id)
    ridden = ridden_days(session, day_choices(session, plan.id, viewer, day.id))
    return {
        **ridden_context(ridden),
        **neighbours(views, index),
        "plan": plan,
        "day": day,
        "view": views[index],
        "day_count": len(views),
        "categories": category_choices(),
        "category_symbols": CATEGORY_SYMBOLS,
    }


def render_day(on: PlanRequest, day: PlanDay, extra: dict | None = None) -> HTMLResponse:
    """The page of one day; extra holds a refused waypoint or notes save, with its status."""
    extra = dict(extra or {})
    status = extra.pop("status_code", 200)
    context = day_context(on.session, on.viewer, on.plan, day)
    context |= {"errors": {}, "waypoint_form": None, "notes_draft": None, "notes_version": None}
    context |= extra
    return templates.TemplateResponse(on.request, "plan_day.html", context, status_code=status)
