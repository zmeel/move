"""FastAPI application factory.

Started by uvicorn with: uvicorn move.web.app:create_app --factory
"""

import logging
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.middleware.sessions import SessionMiddleware

from move import __version__
from move.config import get_settings
from move.web.access_log import leave_out_health_checks
from move.web.api import analyses as analyses_api
from move.web.api import inspiration as inspiration_api
from move.web.api import map as map_api
from move.web.api import plan_archive as plan_archive_api
from move.web.api import plan_candidates as plan_candidates_api
from move.web.api import plan_draw as plan_draw_api
from move.web.api import plan_overview as plan_overview_api
from move.web.api import plan_surfaces as plan_surfaces_api
from move.web.api import plans as plans_api
from move.web.api import route_editor as route_editor_api
from move.web.api import route_editor_previews
from move.web.api import workouts as workouts_api
from move.web.auth import SESSION_COOKIE, SESSION_MAX_AGE_S, LoginRequiredError, session_secret
from move.web.body_limit import BodySizeLimitMiddleware
from move.web.map_and_plans_access import PLANS_PATH, MapAndPlansStartError
from move.web.route_subjects import ROUTE_PREFIXES
from move.web.routes import (
    account_actions,
    accounts,
    analyses,
    api_docs,
    auth,
    backups,
    competition,
    health,
    home,
    inspiration,
    map,
    password,
    plan_alternatives,
    plan_archive,
    plan_day_page,
    plan_day_workouts,
    plan_draw,
    plan_edits,
    plan_gpx,
    plan_inspiration,
    plan_items,
    plan_notes,
    plans,
    pwa,
    route_editor,
    route_editor_edits,
    route_editor_legs,
    settings,
    spinning,
    sql_console,
    users,
    workouts,
)
from move.web.security_headers import SecurityHeadersMiddleware
from move.web.static_files import RevalidatedStaticFiles
from move.web.templating import STATIC_DIR
from move.web.viewer import PasswordChangeRequiredError

HTTP_SEE_OTHER = 303
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403
API_PREFIX = "/api/"
ROUTERS = (
    health.router,
    pwa.router,
    api_docs.router,
    auth.router,
    home.router,
    accounts.router,
    accounts.form_router,
    account_actions.router,
    workouts.router,
    workouts_api.router,
    map.router,
    map_api.router,
    # Before the routers of one plan: 'inspiration' is not the id of a plan.
    inspiration.router,
    inspiration.form_router,
    inspiration_api.router,
    plan_inspiration.router,
    plans.router,
    plans.form_router,
    plan_items.router,
    plan_edits.router,
    route_editor.day_router,
    plan_notes.router,
    plan_day_page.router,
    plan_alternatives.router,
    plan_archive.router,
    plan_archive.form_router,
    plan_archive_api.router,
    plan_draw.router,
    plan_gpx.router,
    plan_day_workouts.router,
    plan_overview_api.router,
    plans_api.router,
    plan_surfaces_api.router,
    plan_draw_api.router,
    plan_candidates_api.router,
    analyses.router,
    analyses_api.router,
    competition.router,
    spinning.router,
    settings.router,
    sql_console.router,
    settings.form_router,
    backups.router,
    users.router,
    password.router,
)
# The route editor, under the day's own route and under each of its alternatives.
EDITOR_ROUTERS = (
    route_editor.router,
    route_editor_edits.router,
    route_editor_legs.router,
    plan_day_page.editor_router,
)
EDITOR_API_ROUTERS = (route_editor_api.editor_router, route_editor_previews.router)


def include_editor(app: FastAPI) -> None:
    """Mount the route editor's pages and JSON once per kind of route (route_subjects.py)."""
    for prefix in ROUTE_PREFIXES:
        for router in EDITOR_ROUTERS:
            app.include_router(router, prefix=prefix)
        for router in EDITOR_API_ROUTERS:
            app.include_router(router, prefix="/api" + prefix)


def redirect_to_login(request: Request, _error: Exception) -> Response:
    """Send a visitor who is not logged in to the login page; the API answers 401 instead."""
    if request.url.path.startswith(API_PREFIX):
        return JSONResponse({"detail": "Niet ingelogd"}, status_code=HTTP_UNAUTHORIZED)
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/login?next={quote(target)}", status_code=HTTP_SEE_OTHER)


def redirect_to_password(request: Request, _error: Exception) -> Response:
    """A user with a temporary password must choose a new one before anything else."""
    if request.url.path.startswith(API_PREFIX):
        return JSONResponse(
            {"detail": "Kies eerst een nieuw wachtwoord"}, status_code=HTTP_FORBIDDEN
        )
    return RedirectResponse("/password", status_code=HTTP_SEE_OTHER)


def redirect_to_plans(_request: Request, _error: Exception) -> Response:
    """The start page of a user who sees only the map and the plans: the list of plans."""
    return RedirectResponse(PLANS_PATH, status_code=HTTP_SEE_OTHER)


def add_middleware(app: FastAPI) -> None:
    """Signed session cookie, a limit on request bodies and security headers."""
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_secret(),
        session_cookie=SESSION_COOKIE,
        max_age=SESSION_MAX_AGE_S,
        same_site="lax",
        https_only=get_settings().secure_cookies,
    )
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, hsts=get_settings().secure_cookies)


def create_app() -> FastAPI:
    """Build the Move web application with its session cookie and all routes."""
    logging.basicConfig(level=get_settings().log_level)
    leave_out_health_checks()
    app = FastAPI(
        title="Move", version=__version__, docs_url=None, redoc_url=None, openapi_url=None
    )
    add_middleware(app)
    app.add_exception_handler(LoginRequiredError, redirect_to_login)
    app.add_exception_handler(PasswordChangeRequiredError, redirect_to_password)
    app.add_exception_handler(MapAndPlansStartError, redirect_to_plans)
    app.mount("/static", RevalidatedStaticFiles(directory=STATIC_DIR), name="static")
    for router in ROUTERS:
        app.include_router(router)
    include_editor(app)
    return app
