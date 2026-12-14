"""Alternatives on the page of a day: copy the day's route (or an alternative) to change on
your own, rename your copy, choose one as the route of the day, or take one away.

Everyone who may see the plan may copy. Choosing is for the owner of the day's route or of the
plan; renaming and taking away for the owner of the alternative or of the plan. What is
replaced or taken away goes to the archive of the plan.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse, Response

from move.planning.alternatives import choose_alternative, copy_route, remove_alternative
from move.planning.route_subject import RouteSubject
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import OnPlan
from move.web.plan_forms import MAX_DAY_NAME_LENGTH, parse_name
from move.web.route_subjects import (
    DAY_PREFIX,
    NOT_YOURS_DAY,
    EditableRoute,
    RouteOfDay,
    editor_url,
    may_change_route,
)
from move.web.routes.plan_items import HTTP_SEE_OTHER, to_day
from move.web.viewer import current_viewer

router = APIRouter(prefix=DAY_PREFIX, dependencies=[Depends(current_viewer), Depends(verify_csrf)])
ALTERNATIVE = "/alternatives/{alternative_id}"


def archive_link(on: OnPlan, day_id: int, archived_id: int, text: str) -> tuple[str, str]:
    """A link (url, text) to a route in the archive, opened from the page of the day."""
    return (f"/plans/{on.plan.id}/archive?day={day_id}#archived-{archived_id}", text)


def to_alternatives(on: OnPlan, day_id: int) -> Response:
    """Back to the list of alternatives on the page of the day."""
    return to_day(on.plan.id, day_id, "#alternatives")


def copy_and_edit(on: OnPlan, subject: RouteOfDay) -> Response:
    """Copy the route as saved; the copier owns the copy and edits it in the route editor."""
    copy = copy_route(on.session, subject, on.viewer.user_id, on.viewer.username)
    on.session.commit()
    flash(on.request, f"Kopie gemaakt: {copy.name}. Je bewerkt nu je eigen route.", "success")
    target = editor_url(RouteSubject(subject.day, copy))
    return RedirectResponse(target, status_code=HTTP_SEE_OTHER)


@router.post("/alternatives")
def copy_day_route(on: OnPlan, subject: RouteOfDay) -> Response:
    """Copy the route of the day."""
    return copy_and_edit(on, subject)


@router.post(ALTERNATIVE + "/copy")
def copy_alternative(on: OnPlan, subject: RouteOfDay) -> Response:
    """Copy someone's alternative, to go on from there."""
    return copy_and_edit(on, subject)


@router.post(ALTERNATIVE + "/name")
def rename_alternative(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Give your alternative another name."""
    result = parse_name(form, MAX_DAY_NAME_LENGTH)
    if result.errors:
        flash(on.request, result.errors["name"], "error", place="alternatives")
    else:
        subject.alternative.name = result.values["name"]
        on.session.commit()
    return to_alternatives(on, subject.day.id)


@router.post(ALTERNATIVE + "/choose")
def choose(on: OnPlan, subject: RouteOfDay) -> Response:
    """The alternative becomes the route of the day; the old route goes to the archive."""
    day = subject.day
    if not may_change_route(on, day.route_owner_id):
        flash(on.request, NOT_YOURS_DAY, "error")
        return to_alternatives(on, day.id)
    name = subject.alternative.name
    archived = choose_alternative(on.session, day, subject.alternative, on.viewer.username)
    on.session.commit()
    message = f"{name} is nu de route van de dag. De vorige route staat in het archief."
    link = archive_link(on, day.id, archived.id, "Bekijken in het 🗄 Archief →")
    flash(on.request, message, "success", link)
    return to_day(on.plan.id, day.id)


@router.post(ALTERNATIVE + "/delete")
def remove(on: OnPlan, subject: EditableRoute) -> Response:
    """Take your alternative away; it stays in the archive of the plan."""
    day = subject.day
    archived = remove_alternative(on.session, day, subject.alternative, on.viewer.username)
    on.session.commit()
    link = archive_link(on, day.id, archived.id, "Terughalen of bekijken in het 🗄 Archief →")
    message = f"{archived.name} staat nu in het archief."
    flash(on.request, message, "success", link, "alternatives")
    return to_alternatives(on, day.id)
