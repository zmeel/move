"""Health check, used by Docker to decide whether the app is up.

Anyone may ask whether Move works, but only the logged-in admin sees which versions run:
the app, PostGIS and schema versions would help an attacker pick a known weakness.
"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from move import __version__
from move.db.queries.database_state import postgis_and_schema
from move.web.auth import LoginRequiredError
from move.web.dependencies import DatabaseSession
from move.web.viewer import logged_in_viewer

HTTP_SERVICE_UNAVAILABLE = 503

router = APIRouter()


def viewer_is_admin(request: Request, session: DatabaseSession) -> bool:
    """Whether the request comes from the logged-in admin (no login needed for the check)."""
    try:
        return logged_in_viewer(request, session).is_admin
    except LoginRequiredError:
        return False


@router.get("/health")
def health(request: Request, session: DatabaseSession) -> JSONResponse:
    """Report whether the app, the database and PostGIS work; the versions only to the admin."""
    try:
        database_status = postgis_and_schema(session)
    except SQLAlchemyError:
        unavailable = {"status": "error", "database": "unavailable"}
        return JSONResponse(unavailable, status_code=HTTP_SERVICE_UNAVAILABLE)
    body = {"status": "ok"}
    if viewer_is_admin(request, session):
        body |= {"database": "ok", "version": __version__, **database_status}
    return JSONResponse(body)
