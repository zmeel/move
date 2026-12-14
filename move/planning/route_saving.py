"""Saving the route editor's concept as the route of a day or of an alternative, putting back an
earlier saved version, and the route a day had before its last save (route_draft.py).
"""

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.models import PlanDay, PlanDayAlternative, PlanRouteVersion
from move.db.models.plan_route_versions import DRAFT, MAX_LABEL_LENGTH, SAVED, UNDONE
from move.db.queries import route_versions as versions
from move.db.queries.plan_day_edits import lock_day
from move.db.queries.plan_surfaces import DONE, PENDING
from move.db.queries.route_geometry import Route, elevations, same_route
from move.planning.day_edits import update_climbing
from move.planning.legs import legs_json
from move.planning.route_draft import (
    ELLIPSIS,
    LABEL_SEPARATOR,
    MAX_SAVED_VERSIONS,
    WorkingRoute,
    concept_of,
    surfaces_json,
    version_route,
)
from move.planning.route_subject import RouteSubject


def joined_labels(labels: list[str]) -> str:
    """The labels of the steps as one label of at most MAX_LABEL_LENGTH characters."""
    label = LABEL_SEPARATOR.join(labels)
    if len(label) <= MAX_LABEL_LENGTH:
        return label
    return label[: MAX_LABEL_LENGTH - len(ELLIPSIS)] + ELLIPSIS


def apply_route(session: Session, day: PlanDay, working: WorkingRoute) -> None:
    """The day gets this route, its climbing, legs and surface (looked up again if not known)."""
    day.route = working.route
    update_climbing(session, day)
    versions.replace_stretches(session, day.id, working.surfaces or [])
    versions.replace_legs(session, day.id, working.legs)
    day.surface_status = PENDING if working.surfaces is None else DONE
    day.surface_attempts = 0


def apply_alternative(
    session: Session, alternative: PlanDayAlternative, working: WorkingRoute
) -> None:
    """The alternative gets this route, its climbing, surface and legs."""
    alternative.route = working.route
    change = None
    if alternative.has_elevation:
        change = elevation_change(elevations(session, working.route))
    alternative.ascent_m = change.ascent_m if change else None
    alternative.descent_m = change.descent_m if change else None
    alternative.surfaces = surfaces_json(working.surfaces)
    alternative.legs = legs_json(working.legs)


def apply_to(session: Session, subject: RouteSubject, working: WorkingRoute) -> None:
    """The day or the alternative gets this route."""
    if subject.alternative is None:
        apply_route(session, subject.day, working)
    else:
        apply_alternative(session, subject.alternative, working)


def save_concept(session: Session, subject: RouteSubject) -> bool:
    """The newest step becomes the route and one saved version; False without steps."""
    lock_day(session, subject.day)
    drafts = concept_of(session, subject).drafts
    if not drafts:
        return False
    newest = drafts[-1]
    apply_to(session, subject, version_route(newest))
    newest.kind, newest.label = SAVED, joined_labels([draft.label for draft in drafts])
    session.flush()
    day_id, alternative_id = subject.day.id, subject.alternative_id
    versions.delete_kinds(session, day_id, (DRAFT, UNDONE), alternative_id)
    versions.keep_newest_saved(session, day_id, MAX_SAVED_VERSIONS, alternative_id)
    return True


def saved_version(
    session: Session, subject: RouteSubject, version_id: int
) -> PlanRouteVersion | None:
    """One of the route's saved versions; None if it has no such one."""
    saved = concept_of(session, subject).saved
    return next((row for row in saved if row.id == version_id), None)


def previous_saved(session: Session, day: PlanDay) -> WorkingRoute | None:
    """The route the day had before its last save; None if there is none or a concept is open.

    Only when the newest saved version is still the day's route (a split or join forgets them).
    """
    concept = concept_of(session, RouteSubject(day))
    if concept.is_open or len(concept.saved) < 2:
        return None
    if not same_route(session, concept.saved[-1].route, day.route):
        return None
    return version_route(concept.saved[-2])


def undo_last_save(session: Session, day: PlanDay) -> bool:
    """Put back the route from before the last save, which is forgotten; False if none."""
    lock_day(session, day)
    previous = previous_saved(session, day)
    if previous is None:
        return False
    session.delete(concept_of(session, RouteSubject(day)).saved[-1])
    apply_route(session, day, previous)
    return True


def previous_route(session: Session, day: PlanDay) -> Route | None:
    """The route to show grey under the day: before its last save."""
    previous = previous_saved(session, day)
    return None if previous is None else previous.route
