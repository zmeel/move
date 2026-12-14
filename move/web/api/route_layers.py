"""The alternatives of a day as lines for its map and its route editor, so routes can be
compared and switched on and off ("Routes op de kaart", plan_route_layers.js), and how many
routes the archive holds (fetched only when switched on).
"""

from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries.plan_alternatives import alternative_lines
from move.db.queries.plan_archive import count_archived
from move.web.api.geojson_lines import lat_lon_pairs

ALTERNATIVE_TOLERANCE_DEG = 0.00005  # about 5 m: a line to compare with, not to edit


def alternative_features(session: Session, day_id: int, except_id: int | None = None) -> list:
    """The day's alternatives (but except_id, the one being edited) with name and owner."""
    admin = get_settings().admin_username
    return [
        {"id": own_id, "name": name, "owner": owner or admin, "coordinates": lat_lon_pairs(line)}
        for own_id, name, owner, line in alternative_lines(
            session, day_id, ALTERNATIVE_TOLERANCE_DEG
        )
        if own_id != except_id
    ]


def route_layer_data(
    session: Session, plan_id: int, day_id: int, except_id: int | None = None
) -> dict:
    """The alternatives of the day (but except_id) and the number of archived routes."""
    return {
        "alternatives": alternative_features(session, day_id, except_id),
        "archive_count": count_archived(session, plan_id),
    }
