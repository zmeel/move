"""Summarize the FIT sample files that scripts/explore_api.py downloaded.

Usage, without installing anything on the host (for example on a Synology NAS):
    docker run --rm -v "$PWD":/work -w /work python:3.12-slim \\
        sh -c "pip install -q fitdecode && python scripts/inspect_fit.py"

Or with fitdecode installed locally:
    python scripts/inspect_fit.py [exploration_output]

Writes ``fit_report.md`` next to the samples: per activityId the sport and sub-sport that
the watch recorded, the device, the message types and which fields the per-second records
contain. No positions, heart rates, serial numbers or other personal values are written.
"""

from __future__ import annotations

import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import fitdecode

DEFAULT_OUTPUT_DIR = Path("exploration_output")
SPORT_MESSAGES = ("sport", "session")
SPORT_FIELDS = ("sport", "sub_sport", "name")
DEVICE_FIELDS = ("manufacturer", "product", "garmin_product", "product_name")


@dataclass
class FitSummary:
    """What one FIT file contains, without personal values."""

    activity: str
    sports: set[str] = field(default_factory=set)
    devices: set[str] = field(default_factory=set)
    message_counts: Counter = field(default_factory=Counter)
    record_fields: Counter = field(default_factory=Counter)
    error: str = ""


def find_fit_files(output_dir: Path) -> list[Path]:
    """Return one FIT file per activity folder (the header-authenticated download)."""
    return sorted(output_dir.glob("samples/activity_*/*.fit.fit"), key=activity_number)


def activity_number(path: Path) -> int:
    """Return the activityId from a path like samples/activity_52/<key>.fit.fit."""
    return int(path.parent.name.split("_")[1])


def read_data_frames(path: Path) -> list:
    """Return all data messages of a FIT file."""
    with fitdecode.FitReader(str(path)) as reader:
        return [frame for frame in reader if frame.frame_type == fitdecode.FIT_FRAME_DATA]


def describe_fields(frame, names: tuple[str, ...]) -> str:
    """Join the values of the named fields that the frame has, e.g. 'cycling/indoor_cycling'."""
    values = [str(frame.get_value(name)) for name in names if frame.has_field(name)]
    return "/".join(value for value in values if value not in ("None", ""))


def filled_field_names(frame) -> list[str]:
    """Return the names of the fields in a frame that have a value."""
    return [item.name for item in frame.fields if item.value is not None]


def add_frame(summary: FitSummary, frame) -> None:
    """Add what one data message tells us to the summary."""
    summary.message_counts[frame.name] += 1
    if frame.name in SPORT_MESSAGES:
        summary.sports.add(f"{frame.name}: {describe_fields(frame, SPORT_FIELDS)}")
    elif frame.name == "file_id":
        summary.devices.add(describe_fields(frame, DEVICE_FIELDS))
    elif frame.name == "record":
        summary.record_fields.update(filled_field_names(frame))


def summarize_fit_file(path: Path) -> FitSummary:
    """Read one FIT file and summarize it; a broken file gives a summary with an error."""
    summary = FitSummary(activity=str(activity_number(path)))
    try:
        frames = read_data_frames(path)
    except fitdecode.FitError as error:
        summary.error = str(error)
        return summary
    for frame in frames:
        add_frame(summary, frame)
    return summary


def format_record_fields(summary: FitSummary) -> str:
    """Show each record field with the share of records that has it, e.g. 'heart_rate 98%'."""
    total = max(summary.message_counts["record"], 1)
    parts = [f"{name} {count * 100 // total}%" for name, count in summary.record_fields.items()]
    return ", ".join(sorted(parts)) or "-"


def format_message_counts(summary: FitSummary) -> str:
    """Show how often each message type occurs, e.g. 'lap 3, record 3600, session 1'."""
    counts = sorted(summary.message_counts.items())
    return ", ".join(f"{name} {count}" for name, count in counts)


def format_sports(summary: FitSummary) -> str:
    """Show the sports the watch recorded, e.g. 'session: cycling/indoor_cycling'."""
    return "; ".join(sorted(summary.sports))


def format_row(summary: FitSummary) -> str:
    """Return one Markdown table row for a FIT summary."""
    if summary.error:
        return f"| {summary.activity} | error: {summary.error} | | | | |"
    return (
        f"| {summary.activity} | {format_sports(summary)} "
        f"| {'; '.join(sorted(summary.devices))} | {summary.message_counts['record']} "
        f"| {format_record_fields(summary)} | {format_message_counts(summary)} |"
    )


def write_report(summaries: list[FitSummary], output_dir: Path) -> Path:
    """Write the FIT summaries as a Markdown table and return the report path."""
    lines = [
        "# FIT exploration",
        "",
        "| activityId | sport (FIT) | device | records | record fields | message types |",
        "|---|---|---|---|---|---|",
        *(format_row(summary) for summary in summaries),
    ]
    report_path = output_dir / "fit_report.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def main() -> None:
    """Summarize every FIT sample and write fit_report.md."""
    output_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT_DIR
    fit_files = find_fit_files(output_dir)
    if not fit_files:
        sys.exit(f"No FIT files found under {output_dir}/samples. Run explore_api.py first.")
    summaries = [summarize_fit_file(path) for path in fit_files]
    for summary in summaries:
        print(f"activity {summary.activity:>3}: {format_sports(summary) or summary.error}")
    print(f"Done. Read {write_report(summaries, output_dir)}")


if __name__ == "__main__":
    main()
