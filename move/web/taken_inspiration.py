"""The inspiration route a request wants to take a stretch from (Overnemen): only one the plan
shows, so nobody reaches into a collection that is not shared with them.
"""

from collections.abc import Mapping

from sqlalchemy.orm import Session

from move.db.queries.inspiration import plan_inspiration_name
from move.db.queries.inspiration_stretch import parts_between
from move.planning.day_edits import DayEditError
from move.planning.take_over import TakeRequest
from move.planning.taken_day import TakeSource
from move.web.plan_reroute_forms import parse_take_over

MAX_ID = 2**31 - 1  # the ids are 32-bit integers


def taken_source(
    session: Session, plan_id: int, fields: Mapping[str, str]
) -> tuple[TakeSource, TakeRequest]:
    """The route and the request in the fields (inspiration_id, and those of parse_take_over);
    DayEditError when the places are missing or the plan does not show the route."""
    request, raw_id = parse_take_over(fields), fields.get("inspiration_id", "")
    if request is None:
        raise DayEditError("Tik op de gele band op het begin en het eind van het stuk.")
    own_id = int(raw_id) if raw_id.isdecimal() else 0
    name = plan_inspiration_name(session, plan_id, own_id) if own_id <= MAX_ID else None
    if name is None:
        raise DayEditError("Deze inspiratieroute staat niet (meer) bij deze tocht.")
    parts = parts_between(session, own_id, [request.first, request.second])
    return TakeSource(name, parts), request
