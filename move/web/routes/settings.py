"""Settings screen (admin only): users, zones, cycling model, sync interval, sports, activities
and the database back-ups.

Changing the zone or cycling model deletes all derived values; the worker recalculates them.
"""

from dataclasses import replace
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.config import get_settings
from move.db.queries.filter_options import sport_choices
from move.db.queries.metrics import clear_metrics
from move.db.queries.sport_settings import (
    activity_settings,
    set_activity_sport,
    set_strength_sports,
    sport_settings,
)
from move.db.queries.users import list_users
from move.metrics.settings import (
    load_analysis_settings,
    save_analysis_settings,
    save_sync_interval,
    sync_interval_minutes,
)
from move.web import settings_forms
from move.web.auth import flash, verify_csrf
from move.web.backup_view import backup_section
from move.web.dependencies import DatabaseSession, FormFields
from move.web.forms import FormResult
from move.web.templating import templates
from move.web.viewer import require_admin

HTTP_SEE_OTHER = 303
HTTP_BAD_REQUEST = 400
RECALCULATE_MESSAGE = "Opgeslagen. De worker berekent de afgeleide waarden opnieuw."

router = APIRouter(dependencies=[Depends(require_admin)])
form_router = APIRouter(
    prefix="/settings", dependencies=[Depends(require_admin), Depends(verify_csrf)]
)


def settings_context(session: DatabaseSession) -> dict:
    """The current values of every setting."""
    return {
        "users": list_users(session),
        "analysis": load_analysis_settings(session),
        "interval_minutes": sync_interval_minutes(session),
        "sports": sport_settings(session),
        "activities": activity_settings(session),
        "sport_choices": sport_choices(session),
        "backup": backup_section(get_settings().backup_dir, datetime.now(UTC)),
    }


def render_settings(
    request: Request,
    session: DatabaseSession,
    errors: dict | None = None,
    user_form: FormResult | None = None,
    sql: dict | None = None,
) -> HTMLResponse:
    """The settings page; errors belong to the last submitted form, sql to the SQL field."""
    errors = errors or (user_form.errors if user_form else None)
    context = settings_context(session) | {"sql": sql or {}, "errors": errors or {}}
    context["user_form"] = user_form or FormResult()
    status = HTTP_BAD_REQUEST if errors else 200
    return templates.TemplateResponse(request, "settings.html", context, status_code=status)


def back_to_settings(request: Request, message: str) -> RedirectResponse:
    """Show a message and return to the settings page."""
    flash(request, message, "success")
    return RedirectResponse("/settings", status_code=HTTP_SEE_OTHER)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Show all settings."""
    return render_settings(request, session)


@form_router.post("/zones")
def save_zones(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Store the zone model and recalculate every workout."""
    result = settings_forms.parse_zone_form(form)
    if result.errors:
        return render_settings(request, session, result.errors)
    current = load_analysis_settings(session)
    save_analysis_settings(session, replace(current, zones=result.values["zones"]))
    clear_metrics(session)
    session.commit()
    return back_to_settings(request, RECALCULATE_MESSAGE)


@form_router.post("/cycling")
def save_cycling(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Store the cycling model and recalculate every workout."""
    result = settings_forms.parse_cycling_form(form)
    if result.errors:
        return render_settings(request, session, result.errors)
    current = load_analysis_settings(session)
    save_analysis_settings(session, replace(current, cycling=result.values["cycling"]))
    clear_metrics(session)
    session.commit()
    return back_to_settings(request, RECALCULATE_MESSAGE)


@form_router.post("/sync")
def save_sync(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Store the synchronisation interval; the worker reads it at its next check."""
    result = settings_forms.parse_sync_form(form)
    if result.errors:
        return render_settings(request, session, result.errors)
    save_sync_interval(session, result.values["interval_minutes"])
    session.commit()
    return back_to_settings(request, "Synchronisatie-interval opgeslagen.")


@form_router.post("/sports")
def save_sports(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Store which sports count as muscle-strengthening; the guideline uses it directly."""
    set_strength_sports(session, settings_forms.strength_codes(form))
    session.commit()
    return back_to_settings(request, "Spierversterkende sporten opgeslagen.")


@form_router.post("/activities")
def save_activities(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Map activityIds to sports; workouts of a changed activity are recalculated."""
    mapping = settings_forms.activity_mapping(form)
    changed = [set_activity_sport(session, activity, code) for activity, code in mapping.items()]
    session.commit()
    return back_to_settings(request, f"Sportkoppeling opgeslagen ({sum(changed)} gewijzigd).")
