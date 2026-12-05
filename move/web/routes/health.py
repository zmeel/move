"""Health check, used by Docker to decide whether the app is up."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from move import __version__
from move.web.dependencies import DatabaseSession

HTTP_SERVICE_UNAVAILABLE = 503

router = APIRouter()


def read_database_status(session: Session) -> dict[str, str]:
    """Return the PostGIS version and the schema revision; raises if the database is down."""
    postgis_version = session.execute(text("SELECT postgis_lib_version()")).scalar_one()
    schema_revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return {"postgis": postgis_version, "schema_revision": schema_revision or "none"}


@router.get("/health")
def health(session: DatabaseSession) -> JSONResponse:
    """Report whether the app, the database and PostGIS work, and which schema is installed."""
    try:
        database_status = read_database_status(session)
    except SQLAlchemyError:
        unavailable = {"status": "error", "database": "unavailable", "version": __version__}
        return JSONResponse(unavailable, status_code=HTTP_SERVICE_UNAVAILABLE)
    return JSONResponse(
        {"status": "ok", "database": "ok", "version": __version__, **database_status}
    )
