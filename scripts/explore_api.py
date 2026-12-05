"""Explore the unofficial Sports Tracker API and save raw samples for analysis.

Usage (one of the two):
    STT_USERNAME=you@example.com STT_PASSWORD=secret python scripts/explore_api.py
    STT_SESSION_KEY=abc123 python scripts/explore_api.py

Only the Python standard library is used, so the script runs without installing anything.
Works with Python 3.8 and newer.
Everything is written to ``exploration_output/`` (ignored by git). Secrets are never
written to disk or printed. The report contains field names and counts, not personal values.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://api.sports-tracker.com/apiserver/v1"
AUTH_HEADER = "STTAuthorization"
USER_AGENT = "move-explorer/0.1"
SECONDS_BETWEEN_REQUESTS = 1.0
REQUEST_TIMEOUT_S = 60
WORKOUT_LIST_LIMIT = 1_000_000
MAX_STRUCTURE_DEPTH = 6
OUTPUT_DIR = Path(os.environ.get("STT_OUTPUT_DIR", "exploration_output"))

# Endpoints tried for one example workout per activity. "{token}" is filled in with the
# session key, but only the template (never the filled-in URL) is written to the report.
PROBE_ENDPOINTS = {
    "detail": "workouts/{key}",
    "data": "workouts/{key}/data",
    "combined": "workouts/combined/{key}",
    "gpx": "workout/exportGpx/{key}",
    "gpx_token": "workout/exportGpx/{key}?token={token}",
    "fit": "workout/exportFit/{key}",
    "fit_token": "workout/exportFit/{key}?token={token}",
}

FILE_EXTENSIONS = {
    "application/json": "json",
    "application/gpx+xml": "gpx",
    "text/xml": "gpx",  # exportGpx answers with text/xml
    "application/octet-stream": "fit",
    "application/vnd.ant.fit": "fit",
}


@dataclass
class ApiResponse:
    """The parts of an HTTP response the explorer needs."""

    status: int
    content_type: str
    body: bytes


@dataclass
class Findings:
    """Everything the exploration learns; written to report.json and report.md."""

    login_response_fields: list[str] = field(default_factory=list)
    workout_count: int = 0
    workout_list_structure: object = None
    field_coverage: dict[str, float] = field(default_factory=dict)
    activities: dict[int, dict] = field(default_factory=dict)
    probes: list[dict] = field(default_factory=list)
    response_structures: dict[str, object] = field(default_factory=dict)


def fetch(path: str, session_key: str | None = None, form: dict | None = None) -> ApiResponse:
    """Send a GET request (or a POST when a form is given), respecting the rate limit."""
    time.sleep(SECONDS_BETWEEN_REQUESTS)
    request = urllib.request.Request(f"{BASE_URL}/{path}", headers={"User-Agent": USER_AGENT})
    if session_key:
        request.add_header(AUTH_HEADER, session_key)
    if form is not None:
        request.data = urllib.parse.urlencode(form).encode()
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:
            content_type = response.headers.get_content_type()
            return ApiResponse(response.status, content_type, response.read())
    except urllib.error.HTTPError as error:
        return ApiResponse(error.code, error.headers.get_content_type(), error.read())


def describe_error(response: ApiResponse) -> str:
    """Return the API's error description, or the start of the body if it is not JSON."""
    try:
        return json.loads(response.body)["error"]["description"]
    except (ValueError, KeyError, TypeError):
        return response.body[:200].decode(errors="replace")


def stop(message: str) -> None:
    """Print a message to stderr and stop the script."""
    print(message, file=sys.stderr)
    sys.exit(1)


def find_session_key(login_data: dict) -> str | None:
    """Look for the session key at the top level of the login response or in its payload."""
    payload = login_data.get("payload") or {}
    return login_data.get("sessionkey") or payload.get("sessionkey")


def log_in(username: str, password: str, findings: Findings) -> str:
    """Log in with username and password and return the session key."""
    response = fetch("login", form={"l": username, "p": password})
    if response.status != 200:
        stop(f"Login failed (HTTP {response.status}): {describe_error(response)}")
    login_data = json.loads(response.body)
    findings.login_response_fields = sorted(login_data)
    session_key = find_session_key(login_data)
    if not session_key:
        stop(f"Login gave no session key. Fields in response: {sorted(login_data)}")
    return session_key


def obtain_session_key(findings: Findings) -> str:
    """Use STT_SESSION_KEY if set, otherwise log in with STT_USERNAME and STT_PASSWORD."""
    session_key = os.environ.get("STT_SESSION_KEY")
    if session_key:
        return session_key
    username = os.environ.get("STT_USERNAME")
    password = os.environ.get("STT_PASSWORD")
    if not (username and password):
        stop("Set STT_SESSION_KEY, or both STT_USERNAME and STT_PASSWORD.")
    return log_in(username, password, findings)


def save_bytes(path: Path, content: bytes) -> None:
    """Write bytes to a file, creating its folder when needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def fetch_workout_list(session_key: str) -> list[dict]:
    """Download the list of all workouts and save the raw response."""
    path = f"workouts?limited=true&limit={WORKOUT_LIST_LIMIT}"
    response = fetch(path, session_key)
    if response.status != 200:
        stop(f"Workout list failed (HTTP {response.status}): {describe_error(response)}")
    save_bytes(OUTPUT_DIR / "workout_list.json", response.body)
    return json.loads(response.body).get("payload") or []


def describe_structure(value: object, depth: int = 0) -> object:
    """Return the shape of a JSON value: keys and type names, lists reduced to one item."""
    if depth >= MAX_STRUCTURE_DEPTH:
        return type(value).__name__
    if isinstance(value, dict):
        return {key: describe_structure(item, depth + 1) for key, item in value.items()}
    if isinstance(value, list):
        return [describe_structure(value[0], depth + 1)] if value else []
    return type(value).__name__


def calculate_field_coverage(workouts: list[dict]) -> dict[str, float]:
    """Return, per top-level field, the share of workouts where it has a value."""
    filled_counts: dict[str, int] = defaultdict(int)
    for workout in workouts:
        for name, value in workout.items():
            if value not in (None, "", [], {}):
                filled_counts[name] += 1
    total = max(len(workouts), 1)
    return {name: round(count / total, 2) for name, count in sorted(filled_counts.items())}


def group_by_activity(workouts: list[dict]) -> dict[int, list[dict]]:
    """Group workouts by their Sports Tracker activityId."""
    groups: dict[int, list[dict]] = defaultdict(list)
    for workout in workouts:
        groups[workout.get("activityId", -1)].append(workout)
    return dict(sorted(groups.items()))


def format_timestamp_ms(timestamp_ms: int) -> str:
    """Turn a Unix timestamp in milliseconds into an ISO date (UTC)."""
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).date().isoformat()


def summarize_activity(workouts: list[dict]) -> dict:
    """Summarize one activity group so a person can recognize which sport it is."""
    start_times = sorted(workout.get("startTime") or 0 for workout in workouts)
    durations_min = [(workout.get("totalTime") or 0) / 60 for workout in workouts]
    distances_km = [(workout.get("totalDistance") or 0) / 1000 for workout in workouts]
    with_distance = sum(1 for distance in distances_km if distance > 0)
    return {
        "count": len(workouts),
        "first": format_timestamp_ms(start_times[0]),
        "last": format_timestamp_ms(start_times[-1]),
        "median_duration_min": round(statistics.median(durations_min), 1),
        "median_distance_km": round(statistics.median(distances_km), 2),
        "share_with_distance": round(with_distance / len(workouts), 2),
    }


def pick_example(workouts: list[dict]) -> dict:
    """Pick the most recent workout of a group as its example."""
    return max(workouts, key=lambda workout: workout.get("startTime") or 0)


def file_extension(content_type: str) -> str:
    """Return a file extension that fits the response's content type."""
    return FILE_EXTENSIONS.get(content_type, "bin")


def record_probe(findings: Findings, name: str, activity_id: int, response: ApiResponse) -> None:
    """Store the outcome of one probe, plus the JSON structure when there is one."""
    findings.probes.append(
        {
            "endpoint": name,
            "template": PROBE_ENDPOINTS[name],
            "activity_id": activity_id,
            "status": response.status,
            "content_type": response.content_type,
            "size_bytes": len(response.body),
        }
    )
    if response.status == 200 and response.content_type == "application/json":
        structure = describe_structure(json.loads(response.body))
        findings.response_structures[f"{name} (activity {activity_id})"] = structure


def probe_workout(workout: dict, session_key: str, findings: Findings) -> None:
    """Try every probe endpoint for one workout and save the successful responses."""
    key = workout["workoutKey"]
    activity_id = workout.get("activityId", -1)
    folder = OUTPUT_DIR / "samples" / f"activity_{activity_id}"
    for name, template in PROBE_ENDPOINTS.items():
        response = fetch(template.format(key=key, token=session_key), session_key)
        record_probe(findings, name, activity_id, response)
        if response.status == 200:
            extension = file_extension(response.content_type)
            save_bytes(folder / f"{key}.{name}.{extension}", response.body)
        print(f"  activity {activity_id:>3} {name:<10} HTTP {response.status}")


def activity_table(findings: Findings) -> str:
    """Return the Markdown table that summarizes each activityId."""
    lines = [
        "| activityId | count | first | last | median min | median km | share with distance |",
        "|---|---|---|---|---|---|---|",
    ]
    for activity_id, summary in findings.activities.items():
        lines.append(
            f"| {activity_id} | {summary['count']} | {summary['first']} | {summary['last']} "
            f"| {summary['median_duration_min']} | {summary['median_distance_km']} "
            f"| {summary['share_with_distance']} |"
        )
    return "\n".join(lines)


def probe_table(findings: Findings) -> str:
    """Return the Markdown table with the result of every probed endpoint."""
    lines = ["| activityId | endpoint | template | HTTP | content type | bytes |"]
    lines.append("|---|---|---|---|---|---|")
    for probe in findings.probes:
        lines.append(
            f"| {probe['activity_id']} | {probe['endpoint']} | `{probe['template']}` "
            f"| {probe['status']} | {probe['content_type']} | {probe['size_bytes']} |"
        )
    return "\n".join(lines)


def write_report(findings: Findings) -> None:
    """Write the findings as JSON (complete) and Markdown (readable)."""
    report_json = json.dumps(asdict(findings), indent=2, default=str)
    save_bytes(OUTPUT_DIR / "report.json", report_json.encode())
    markdown = [
        "# Sports Tracker API exploration",
        f"Workouts found: {findings.workout_count}",
        "## Activities",
        activity_table(findings),
        "## Endpoints",
        probe_table(findings),
        "## Field coverage in workout list",
        "```json\n" + json.dumps(findings.field_coverage, indent=2) + "\n```",
    ]
    save_bytes(OUTPUT_DIR / "report.md", "\n\n".join(markdown).encode())


def main() -> None:
    """Run the full exploration: log in, list workouts, probe one example per activity."""
    findings = Findings()
    session_key = obtain_session_key(findings)
    workouts = fetch_workout_list(session_key)
    findings.workout_count = len(workouts)
    findings.workout_list_structure = describe_structure(workouts[:1])
    findings.field_coverage = calculate_field_coverage(workouts)
    groups = group_by_activity(workouts)
    findings.activities = {key: summarize_activity(group) for key, group in groups.items()}
    print(f"{len(workouts)} workouts in {len(groups)} activity types. Probing endpoints...")
    for group in groups.values():
        probe_workout(pick_example(group), session_key, findings)
    write_report(findings)
    print(f"Done. Read {OUTPUT_DIR / 'report.md'}")


if __name__ == "__main__":
    main()
