"""Which inspiration route a request is about: one of the viewer's own collection."""

from typing import Annotated

from fastapi import Depends, HTTPException

from move.db.models import InspirationRoute
from move.db.queries.inspiration import own_inspiration
from move.web.dependencies import DatabaseSession
from move.web.viewer import CurrentViewer

HTTP_NOT_FOUND = 404


def inspiration_of(
    session: DatabaseSession, viewer: CurrentViewer, inspiration_id: int
) -> InspirationRoute:
    """Dependency: a route of the viewer's own collection, else 404."""
    route = own_inspiration(session, inspiration_id, viewer.user_id)
    if route is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze inspiratieroute bestaat niet.")
    return route


OwnInspiration = Annotated[InspirationRoute, Depends(inspiration_of)]
