"""What the route editor of a plan day (or of an alternative) shows besides the map: the
numbers of the route being edited and how the concept changes them, its surface, the steps of
the concept and the saved versions to go back to. Also the labels of the steps, as the list
shows them.
"""

from dataclasses import dataclass

from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.config import get_settings
from move.db.models import Plan, PlanDay, PlanRouteVersion
from move.db.models.plan_route_versions import UNDONE
from move.db.queries.plan_days import day_rows
from move.db.queries.route_geometry import Route, elevations, length_m, same_route
from move.db.queries.route_views import route_stretch_rows
from move.planning.route_draft import Concept, WorkingRoute, concept_of, working_route
from move.planning.route_subject import RouteSubject
from move.planning.surfaces import surface_shares
from move.routing.profiles import profile_choices
from move.web.formatting import dutch_decimal, whole_text
from move.web.plan_access import PlanRequest
from move.web.plan_day_routes import owner_name
from move.web.plan_page import METRES_PER_KM, day_views, km_text
from move.web.route_subjects import editor_url
from move.web.templating import local_time, templates

KM_DECIMALS = 1
UNCHANGED = "gelijk"  # a change that rounds to nothing
LINE_TOLERANCE = 0.0001  # the lines are not shown here, only measured


@dataclass(frozen=True)
class RouteNumbers:
    """Length and climbing of a route (climbing None without real elevations)."""

    distance_m: float
    ascent_m: float | None
    descent_m: float | None


@dataclass(frozen=True)
class StatLine:
    """A number of the route being edited, and its change against the saved route ('' if none)."""

    label: str
    value: str
    change: str


@dataclass(frozen=True)
class VersionLine:
    """A saved version: what was done, when, and whether it is the day's route now."""

    id: int
    label: str
    moment: str
    is_current: bool


def route_numbers(session: Session, route: Route, has_elevation: bool) -> RouteNumbers:
    """The length of the route and, with real elevations, its climbing."""
    change = elevation_change(elevations(session, route)) if has_elevation else None
    return RouteNumbers(
        length_m(session, route),
        change.ascent_m if change else None,
        change.descent_m if change else None,
    )


def signed_km(delta_m: float) -> str:
    """'+0,4 km' or '−1,2 km', rounded as km_text shows it (so never '−0,0 km')."""
    km = round(delta_m / METRES_PER_KM, KM_DECIMALS)
    return f"{'−' if km < 0 else '+'}{dutch_decimal(abs(km), KM_DECIMALS)} km"


def signed_m(delta_m: float) -> str:
    """'+35 m' or '−12 m'."""
    return f"{'−' if round(delta_m) < 0 else '+'}{whole_text(abs(delta_m), 'm')}"


def km_difference(delta_m: float) -> str:
    """The change of the distance as the sidebar shows it: 'gelijk' when it rounds to 0,0 km."""
    unchanged = round(delta_m / METRES_PER_KM, KM_DECIMALS) == 0
    return UNCHANGED if unchanged else signed_km(delta_m)


def m_difference(delta_m: float) -> str:
    """The change of the climbing or descent: 'gelijk' when it rounds to 0 m."""
    return UNCHANGED if round(delta_m) == 0 else signed_m(delta_m)


def stat_lines(now: RouteNumbers, saved: RouteNumbers, changed: bool) -> list[StatLine]:
    """Distance, ascent and descent; with changes not saved, how much they differ."""
    distance_change = km_difference(now.distance_m - saved.distance_m) if changed else ""
    lines = [StatLine("Afstand", km_text(now.distance_m), distance_change)]
    for label, value, before in (("Klimmen", now.ascent_m, saved.ascent_m),
                                 ("Dalen", now.descent_m, saved.descent_m)):  # fmt: skip
        if value is not None and before is not None:
            change = m_difference(value - before) if changed else ""
            lines.append(StatLine(label, whole_text(value, "m"), change))
    return lines


def surface_lines(session: Session, day: PlanDay, working: WorkingRoute) -> list | None:
    """(label, percent) per surface, by metres as on the map; None when it is not known."""
    if working.surfaces is None:
        return None
    totals: dict[str, float] = {}
    rows = route_stretch_rows(session, day.id, working.route, working.surfaces, LINE_TOLERANCE)
    for row in rows:
        totals[row.surface] = totals.get(row.surface, 0.0) + row.length_m
    return surface_shares(totals)


def version_lines(session: Session, route: Route, saved: list[PlanRouteVersion]) -> list:
    """The saved versions, newest first; the newest is current if it is the route as saved."""
    current_id = saved[-1].id if saved and same_route(session, saved[-1].route, route) else None
    return [VersionLine(row.id, row.label, local_time(row.created_at), row.id == current_id)
            for row in reversed(saved)]  # fmt: skip


def step_lines(concept: Concept) -> list[tuple[str, bool]]:
    """The steps of the concept in order: (label, undone)."""
    steps = sorted([*concept.drafts, *concept.undone], key=lambda row: row.id)
    return [(row.label, row.kind == UNDONE) for row in steps]


def last_profile(working: WorkingRoute) -> str:
    """The profile new legs start with: that of the last routed leg, else the settings'."""
    routed = [leg.profile for leg in working.legs if leg.profile]
    return routed[-1] if routed else get_settings().brouter_profile


def subject_numbers(
    session: Session, subject: RouteSubject, working: WorkingRoute, concept: Concept
) -> tuple[RouteNumbers, RouteNumbers]:
    """The numbers of the route being edited and of the route as saved."""
    now = route_numbers(session, working.route, subject.has_elevation)
    if not concept.drafts:
        return now, now
    return now, route_numbers(session, subject.route, subject.has_elevation)


def editor_context(session: Session, plan: Plan, subject: RouteSubject) -> dict:
    """Everything plan_day_editor.html needs."""
    day, concept = subject.day, concept_of(session, subject)
    working = working_route(session, subject, concept)
    now, saved = subject_numbers(session, subject, working, concept)
    view = next(view for view in day_views(day_rows(session, plan.id)) if view.day.id == day.id)
    return {
        "plan": plan, "day": day, "alternative": subject.alternative, "view": view,
        "editor_url": editor_url(subject), "concept": concept,
        "stats": stat_lines(now, saved, bool(concept.drafts)),
        "surface": surface_lines(session, day, working), "steps": step_lines(concept),
        "versions": version_lines(session, subject.route, concept.saved),
        "profiles": profile_choices(get_settings().brouter_profile),
        "profile": last_profile(working),
    }  # fmt: skip


def alternative_label(on: PlanRequest, subject: RouteSubject) -> str | None:
    """Editing an alternative: 'Jouw alternatief' or whose it is; None for the day's route."""
    if subject.alternative is None:
        return None
    if subject.owner_id == on.viewer.user_id:
        return "Jouw alternatief"
    return f"Alternatief van {owner_name(on.session, subject.owner_id)}"


def render_editor(
    on: PlanRequest, subject: RouteSubject, template: str = "plan_day_editor.html"
) -> HTMLResponse:
    """The route editor of a day or an alternative, or (template) its sidebar alone."""
    context = editor_context(on.session, on.plan, subject)
    context["alternative_label"] = alternative_label(on, subject)
    return templates.TemplateResponse(on.request, template, context)
