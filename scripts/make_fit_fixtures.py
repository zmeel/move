"""Write the synthetic FIT files in tests/fixtures/fit/ that the import tests read.

Real FIT files contain serial numbers and GPS tracks, so the fixtures are generated.
Positions lie in the North Sea (52.0 N, 3.0 E), like the GPX fixtures.

Usage (fit-tool is only needed to regenerate the fixtures, not by Move itself):
    pip install fit-tool
    python scripts/make_fit_fixtures.py
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from fit_tool.base_type import BaseType
from fit_tool.developer_field import DeveloperField
from fit_tool.fit_file_builder import FitFileBuilder
from fit_tool.profile.messages.developer_data_id_message import DeveloperDataIdMessage
from fit_tool.profile.messages.field_description_message import FieldDescriptionMessage
from fit_tool.profile.messages.file_id_message import FileIdMessage
from fit_tool.profile.messages.hrv_message import HrvMessage
from fit_tool.profile.messages.lap_message import LapMessage
from fit_tool.profile.messages.record_message import RecordMessage
from fit_tool.profile.messages.session_message import SessionMessage
from fit_tool.profile.profile_type import FileType, Manufacturer, Sport, SubSport

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "fit"
START = datetime(2024, 5, 1, 8, 0, 0, tzinfo=UTC)
START_LAT, START_LON = 52.0, 3.0
METRES_PER_DEGREE_LAT = 111_195.0
WALKING_SPEED_MS = 1.5
WALKING_SECONDS = 60
GPS_SPIKE_SECOND = 21  # one position about 1.1 km off the track
INDOOR_SECONDS = 40
SUUNTO_VERTICAL = 59
# Developer field numbers as Suunto uses them; the thresholds are synthetic values.
DDFA_FIELD = 18
AEROBIC_FIELD = 13
ANAEROBIC_FIELD = 14
AEROBIC_THRESHOLD_BPM = 138.5
ANAEROBIC_THRESHOLD_BPM = 162.0


def epoch_ms(second: int) -> int:
    """Return the time `second` seconds after START in milliseconds since 1970."""
    return round((START + timedelta(seconds=second)).timestamp() * 1000)


def file_id(product_name: str) -> FileIdMessage:
    """Return the file_id message of a Suunto activity (no serial number)."""
    message = FileIdMessage()
    message.type = FileType.ACTIVITY
    message.manufacturer = Manufacturer.SUUNTO.value
    message.product = SUUNTO_VERTICAL
    message.product_name = product_name
    message.time_created = epoch_ms(0)
    return message


def session(
    sport: Sport, sub_sport: SubSport, duration_s: int, developer_fields: list | None = None
) -> SessionMessage:
    """Return the session message with the sport the watch recorded."""
    message = SessionMessage(developer_fields=developer_fields or [])
    message.timestamp = epoch_ms(duration_s)
    message.start_time = epoch_ms(0)
    message.sport = sport
    message.sub_sport = sub_sport
    message.total_elapsed_time = duration_s
    return message


def walking_record(second: int) -> RecordMessage:
    """Return one walking record: GPS every 2 s, barometric altitude, no heart rate."""
    record = RecordMessage()
    record.timestamp = epoch_ms(second)
    if second % 2 == 1:
        lat = START_LAT + second * WALKING_SPEED_MS / METRES_PER_DEGREE_LAT
        record.position_lat = lat + (0.01 if second == GPS_SPIKE_SECOND else 0.0)
        record.position_long = START_LON
    record.enhanced_altitude = 10.0 + 0.1 * second
    record.enhanced_speed = WALKING_SPEED_MS
    record.distance = WALKING_SPEED_MS * second
    record.cadence = 55
    record.temperature = 15
    return record


def walking_messages() -> list:
    """A one-minute walk with a GPS spike and a duplicate timestamp at 30 s."""
    duplicate = RecordMessage()
    duplicate.timestamp = epoch_ms(30)
    duplicate.temperature = 16
    records = [walking_record(second) for second in range(WALKING_SECONDS)]
    records.insert(31, duplicate)
    sport = session(Sport.WALKING, SubSport.GENERIC, WALKING_SECONDS)
    return [file_id("Suunto Vertical"), *records, sport]


def indoor_heart_rate(second: int) -> int | None:
    """Heart rate with three artefacts: 250 bpm, a jump to 180 bpm and a 4 s gap."""
    if second == 10:
        return 250
    if second == 20:
        return 180
    if 25 <= second <= 28:
        return None
    return 120 + second // 10


def float_field_description(number: int, name: str) -> FieldDescriptionMessage:
    """Describe a float32 developer field."""
    description = FieldDescriptionMessage()
    description.developer_data_index = 0
    description.field_definition_number = number
    description.fit_base_type_id = BaseType.FLOAT32
    description.field_name = name
    return description


def developer_definitions() -> list:
    """Messages that define 'ddfa' and the two thresholds (as Suunto ZoneSense writes them)."""
    developer = DeveloperDataIdMessage()
    developer.application_id = b"synthetic-move-01"[:16]
    developer.developer_data_index = 0
    return [
        developer,
        float_field_description(DDFA_FIELD, "ddfa"),
        float_field_description(AEROBIC_FIELD, "aerobic_threshold"),
        float_field_description(ANAEROBIC_FIELD, "anaerobic_threshold"),
    ]


def float_developer_field(number: int, value: float) -> DeveloperField:
    """A float32 developer field with its value."""
    field = DeveloperField(
        developer_data_index=0, field_id=number, size=4, base_type=BaseType.FLOAT32
    )
    field.set_value(0, value)
    return field


def indoor_record(second: int) -> RecordMessage:
    """Return one indoor cycling record with heart rate, cadence and ddfa, without GPS."""
    record = RecordMessage(developer_fields=[float_developer_field(DDFA_FIELD, 0.75)])
    record.timestamp = epoch_ms(second)
    heart_rate = indoor_heart_rate(second)
    if heart_rate is not None:
        record.heart_rate = heart_rate
    record.cadence = 90
    record.enhanced_altitude = 3.0
    return record


def lap(index: int, start_second: int, duration_s: int, avg_hr: int) -> LapMessage:
    """Return a lap without distance (indoor)."""
    message = LapMessage()
    message.message_index = index
    message.timestamp = epoch_ms(start_second + duration_s)
    message.start_time = epoch_ms(start_second)
    message.total_elapsed_time = duration_s
    message.avg_heart_rate = avg_hr
    message.max_heart_rate = avg_hr + 5
    return message


def hrv(intervals_s: list[float]) -> HrvMessage:
    """Return an hrv message with RR intervals in seconds."""
    message = HrvMessage()
    message.time = intervals_s
    return message


def indoor_messages() -> list:
    """Forty seconds of indoor cycling: heart rate artefacts, RR intervals, ddfa, two laps."""
    records = [indoor_record(second) for second in range(INDOOR_SECONDS)]
    rr_messages = [hrv([0.5, 0.5]), hrv([0.51, 0.49]), hrv([0.5])]
    laps = [lap(0, 0, 20, 121), lap(1, 20, 20, 123)]
    thresholds = [
        float_developer_field(AEROBIC_FIELD, AEROBIC_THRESHOLD_BPM),
        float_developer_field(ANAEROBIC_FIELD, ANAEROBIC_THRESHOLD_BPM),
    ]
    sport = session(Sport.CYCLING, SubSport.INDOOR_CYCLING, INDOOR_SECONDS, thresholds)
    return [
        file_id("Suunto Vertical"),
        *developer_definitions(),
        *records,
        *rr_messages,
        *laps,
        sport,
    ]


def swim_messages() -> list:
    """An old pool swim: only a session, no records (as the Ambit2 S writes it)."""
    return [file_id("Suunto Ambit2 S"), session(Sport.SWIMMING, SubSport.LAP_SWIMMING, 1800)]


def write_fit(name: str, messages: list) -> None:
    """Build a FIT file from messages and write it to the fixture folder."""
    builder = FitFileBuilder(auto_define=True, min_string_size=50)
    builder.add_all(messages)
    path = FIXTURE_DIR / name
    path.write_bytes(builder.build().to_bytes())
    print(f"Wrote {path.relative_to(FIXTURE_DIR.parent.parent.parent)}")


def main() -> None:
    """Write all FIT fixtures."""
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    write_fit("walking.fit", walking_messages())
    write_fit("indoor_cycling.fit", indoor_messages())
    write_fit("swim_without_records.fit", swim_messages())


if __name__ == "__main__":
    main()
