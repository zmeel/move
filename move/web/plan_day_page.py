"""What the page of one day of a plan shows: its route, profile and workouts, and the forms
that change the day. All editing of a day happens there; the plan page gives the overview.
"""

from fastapi import Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDay
from move.db.queries.plan_days import day_rows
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
        "view": views[index],
        "day_count": len(views),
    }


def render_day(
    request: Request, session: Session, viewer: Viewer, plan: Plan, day: PlanDay
) -> HTMLResponse:
    """The page of one day of a plan."""
    context = day_context(session, viewer, plan, day)
    return templates.TemplateResponse(request, "plan_day.html", context)
