"""What the planning overview shows: every plan the viewer may see, with a colour and size."""

from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from move.db.models import Plan
from move.db.queries.plan_overview import PlanSize, plan_sizes
from move.db.queries.plans import visible_plans
from move.web.formatting import km_text
from move.web.plan_access import is_owner
from move.web.plan_page import DAY_COLORS, owner_name
from move.web.templating import templates
from move.web.viewer import Viewer


@dataclass(frozen=True)
class PlanCard:
    """A plan in the overview: its colour on the map, its size as text, and whose it is."""

    plan: Plan
    color: str
    size_text: str
    owner_text: str


def size_text(size: PlanSize | None) -> str:
    """'3 dagen · 212,4 km · ↑ 3100 m', or that the plan has no routes yet."""
    if size is None:
        return "Nog geen routes"
    days = "1 dag" if size.day_count == 1 else f"{size.day_count} dagen"
    parts = [days, km_text(size.distance_m)]
    if size.ascent_m is not None:
        parts.append(f"↑ {round(size.ascent_m)} m")
    return " · ".join(parts)


def owner_text(session: Session, viewer: Viewer, plan: Plan) -> str:
    """Empty for the viewer's own plans, else who shared it."""
    return "" if is_owner(plan, viewer) else f"Gedeeld door {owner_name(session, plan)}"


def plan_cards(session: Session, viewer: Viewer) -> list[PlanCard]:
    """The viewer's plans by name, each with its own colour (as on the overview map)."""
    plans = visible_plans(session, viewer.user_id)
    sizes = plan_sizes(session, [plan.id for plan in plans])
    return [
        PlanCard(plan, DAY_COLORS[index % len(DAY_COLORS)], size_text(sizes.get(plan.id)),
                 owner_text(session, viewer, plan))
        for index, plan in enumerate(plans)
    ]  # fmt: skip


def render_overview(request: Request, session: Session, viewer: Viewer, extra: dict) -> Response:
    """The overview page; extra may hold the new plan's name and errors, and a status code."""
    extra = dict(extra)
    status = extra.pop("status_code", 200)
    context = {"cards": plan_cards(session, viewer), "errors": {}, "name": ""} | extra
    return templates.TemplateResponse(request, "plans.html", context, status_code=status)
