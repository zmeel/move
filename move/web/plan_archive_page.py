"""What the archive page of a plan shows: every archived route with why it is there, where it
came from and who put it there, the reasons to filter on, and what the viewer may do.
"""

from collections import Counter
from dataclasses import dataclass

from fastapi.responses import HTMLResponse

from move.config import get_settings
from move.db.models.plan_archive import ARCHIVE_REASONS, DELETED, JOINED, REMOVED, REPLACED, SPLIT
from move.db.queries.plan_archive import ArchiveRow, archive_rows
from move.db.queries.plan_days import day_rows
from move.web.formatting import route_numbers_text
from move.web.plan_access import PlanRequest
from move.web.plan_day_routes import changers_text, owner_name
from move.web.plan_page import day_views
from move.web.route_subjects import may_change
from move.web.templating import local_time, templates

REASON_LABELS = {
    REPLACED: "Vervangen", REMOVED: "Weggehaald", DELETED: "Verwijderde dag",
    SPLIT: "Vóór splitsen", JOINED: "Vóór samenvoegen",
}  # fmt: skip


@dataclass(frozen=True)
class ArchiveLine:
    """An archived route as the archive page lists it."""

    row: ArchiveRow
    reason_label: str
    owner_name: str
    numbers: str  # distance and climbing, and the day it came from
    archived_at: str
    may_change: bool  # rename and delete for good
    changers: str  # who may: the owner of the route and the plan's maker


def source_text(row: ArchiveRow) -> str:
    """Where the route came from: the day, or that the day is gone."""
    return f"van {row.source_day_name}" if row.source_day_name else "dag bestaat niet meer"


def archive_line(on: PlanRequest, row: ArchiveRow, plan_maker: str) -> ArchiveLine:
    """One archived route with what the viewer may do with it, and who may if not."""
    numbers = f"{route_numbers_text(row.distance_m, row.ascent_m)} · {source_text(row)}"
    owner = row.owner_name or get_settings().admin_username
    return ArchiveLine(
        row, REASON_LABELS[row.reason], owner, numbers, local_time(row.archived_at),
        may_change(on.plan, on.viewer, row.owner_user_id), changers_text(owner, plan_maker),
    )  # fmt: skip


def reason_filters(lines: list[ArchiveLine]) -> list[tuple[str, str, int]]:
    """(reason, label, count) for every reason the archive holds, in the order of the model."""
    counts = Counter(line.row.reason for line in lines)
    return [(reason, REASON_LABELS[reason], counts[reason])
            for reason in ARCHIVE_REASONS if counts[reason]]  # fmt: skip


def render_archive(on: PlanRequest, from_day_id: int | None = None) -> HTMLResponse:
    """The archive page of the plan; from_day_id: the day whose page linked here, to go back."""
    plan_maker = owner_name(on.session, on.plan.owner_user_id)
    lines = [archive_line(on, row, plan_maker) for row in archive_rows(on.session, on.plan.id)]
    days = day_views(day_rows(on.session, on.plan.id))
    context = {
        "plan": on.plan, "lines": lines, "filters": reason_filters(lines), "days": days,
        "from_day": next((view for view in days if view.day.id == from_day_id), None),
    }  # fmt: skip
    return templates.TemplateResponse(on.request, "plan_archive.html", context)
