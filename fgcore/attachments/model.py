"""The attachment data model: what a Radar or Sensor attached to a
platform (or to the SUT) holds, how it is written to and read from a plain
dict (scenario files, the attachment library, the attachments table's
settings_json column), how its values are validated, and how the old flat
per-platform radar/EOIR fields convert into attachments.

Plain Python, no Qt: the database migration, the scenario loader, the
Properties forms and the detection module all import it. See
docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md, section 1.

Every validation rule lives in exactly one function here
(radar_field_errors, sensor_field_errors), returning field name ->
message. validate_attachment_dict first checks the JSON types, then builds
the settings objects and runs those same functions, so a scenario file, a
library file and a Properties form all reject the same values with the
same words."""

import math
import re
from dataclasses import dataclass
from enum import Enum

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS

RF_FIELD_NAMES = (
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us", "pri_us",
    "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
)
# The allowed (minimum, maximum) of each RF field, inclusive. This dict is
# the one source of truth: radar_field_errors rejects any value outside it,
# and RadarForm's spin boxes (fgcore/gui/widgets/attachment_forms.py) take
# their ranges from it, so a value typed in a form, a library file and a
# scenario file all face the same limits. Every minimum of a field the
# detection maths divides by or takes a logarithm of (frequency, pulse
# width, PRI, receiver bandwidth) is above 0, and the transmit power
# maximum keeps 10^(dBm/10) well inside a float.
RF_FIELD_RANGES = {
    "transmit_power_dbm": (-50.0, 120.0),
    "antenna_gain_dbi": (-10.0, 60.0),
    "frequency_mhz": (1.0, 100000.0),
    "pulse_width_us": (0.001, 1000.0),
    "pri_us": (0.01, 1000000.0),
    "receiver_bandwidth_mhz": (0.001, 1000.0),
    "noise_figure_db": (0.0, 30.0),
    "system_losses_db": (0.0, 30.0),
}
_RF_FIELD_LABELS = {
    "transmit_power_dbm": ("Peak power", "dBm"), "antenna_gain_dbi": ("Antenna gain", "dBi"),
    "frequency_mhz": ("Frequency", "MHz"), "pulse_width_us": ("Pulse width", "µs"), "pri_us": ("PRI", "µs"),
    "receiver_bandwidth_mhz": ("Receiver bandwidth", "MHz"), "noise_figure_db": ("Noise figure", "dB"),
    "system_losses_db": ("System losses", "dB"),
}

FOV_CONIC = "conic"
FOV_RECTANGULAR = "rectangular"
POINT_FIXED = "fixed"
POINT_TARGETED = "targeted"
POINT_SPINNING = "spinning"
DETECT_GEOMETRY = "geometry"
DETECT_EOIR = "eoir"
TARGET_SUT = "sut"
_TARGET_MARKER_PATTERN = re.compile(r"^marker:(\d+)$")

DEFAULT_RADAR_PRESET_ID = "Fire-control radar"
DEFAULT_EOIR_PRESET_ID = "IR search and track"
# Insert Default's sensor: a narrow cone pointed at its target. Legacy
# conversion uses 180 degrees instead (the whole sphere), which is how an
# old all-round EOIR preset behaved.
DEFAULT_SENSOR_HALF_ANGLE_DEG = 15.0
DUTY_CYCLE_WARNING = 0.5


class AttachmentType(Enum):
    RADAR = "radar"
    SENSOR = "sensor"

    @property
    def display_name(self) -> str:
        """The type's name in the GUI and the base of new names ("Radar 1")."""
        return {AttachmentType.RADAR: "Radar", AttachmentType.SENSOR: "Sensor"}[self]


@dataclass
class RadarSettings:
    """A monostatic search/track radar. preset_id is a RADAR_PRESETS key
    (it supplies Pfa and the abstract reference-range model). rf is None
    (abstract model) or a dict with all 8 RF_FIELD_NAMES keys (dBm link
    budget). facing_deg/sector_width_deg: None = all-round; on a ground or
    sea platform facing is a compass bearing, on an aircraft it is relative
    to the nose."""
    preset_id: str
    rf: dict | None = None
    facing_deg: float | None = None
    sector_width_deg: float | None = None


@dataclass
class SensorSettings:
    """A field-of-view sensor. Shape: a cone (cone_half_angle_deg, 180 =
    whole sphere) or an azimuth/elevation box (horizontal/vertical half
    angles). Pointing: fixed (fixed_az_deg/fixed_el_deg; azimuth is a
    compass bearing on ground and sea platforms, nose-relative on
    aircraft), targeted (always at target_ref: "sut", or "marker:<id>" for
    a sensor on the SUT) or spinning about the local vertical
    (spin_rate_deg_s at spin_el_deg). min/max_range_km limit where it can
    detect (max None = no limit). detection: "geometry" (seen = in view,
    in range and not behind terrain) or "eoir" (the Johnson-criteria EOIR
    model with eoir_preset_id, gated by the same view and range)."""
    fov_shape: str = FOV_CONIC
    cone_half_angle_deg: float = 180.0
    horizontal_half_angle_deg: float = 10.0
    vertical_half_angle_deg: float = 10.0
    pointing: str = POINT_TARGETED
    fixed_az_deg: float = 0.0
    fixed_el_deg: float = 0.0
    target_ref: str = TARGET_SUT
    spin_rate_deg_s: float = 36.0
    spin_el_deg: float = 0.0
    min_range_km: float = 0.0
    max_range_km: float | None = None
    detection: str = DETECT_GEOMETRY
    eoir_preset_id: str | None = None


@dataclass
class Attachment:
    """One attached Radar or Sensor. radar is set exactly when type is
    RADAR, sensor exactly when type is SENSOR. enabled: a radar is
    radiating (off = emission control: it neither detects nor is heard by
    any RWR), a sensor is active. owner_marker_id None = owned by the SUT.
    id and owner_marker_id come from the attachments table and are never
    written to a scenario or library dict."""
    type: AttachmentType
    name: str
    enabled: bool = True
    radar: RadarSettings | None = None
    sensor: SensorSettings | None = None
    id: int | None = None
    owner_marker_id: int | None = None


def target_marker_id(target_ref: str) -> int | None:
    """The marker id in a "marker:<id>" target reference, or None for
    "sut" (or anything else)."""
    match = _TARGET_MARKER_PATTERN.match(target_ref or "")
    return int(match.group(1)) if match else None


# -- dicts ---------------------------------------------------------------------

def attachment_to_dict(attachment: Attachment) -> dict:
    """Plain-JSON form: type, name, enabled and either "radar" or "sensor"
    with every settings field. id and owner_marker_id are left out (they
    belong to the database, not to the file)."""
    data = {"type": attachment.type.value, "name": attachment.name, "enabled": attachment.enabled}
    if attachment.type is AttachmentType.RADAR:
        radar = attachment.radar
        data["radar"] = {
            "preset_id": radar.preset_id, "rf": dict(radar.rf) if radar.rf is not None else None,
            "facing_deg": radar.facing_deg, "sector_width_deg": radar.sector_width_deg,
        }
    else:
        data["sensor"] = dict(vars(attachment.sensor))
    return data


def attachment_from_dict(data: dict) -> Attachment:
    """The inverse of attachment_to_dict. Call validate_attachment_dict
    first: this assumes the dict is valid. Missing optional settings keys
    take SensorSettings'/RadarSettings' defaults."""
    kind = AttachmentType(data["type"])
    if kind is AttachmentType.RADAR:
        radar_data = data["radar"]
        rf = radar_data.get("rf")
        return Attachment(
            type=kind, name=data["name"], enabled=data["enabled"],
            radar=RadarSettings(
                preset_id=radar_data["preset_id"], rf=dict(rf) if rf is not None else None,
                facing_deg=radar_data.get("facing_deg"), sector_width_deg=radar_data.get("sector_width_deg"),
            ),
        )
    known = SensorSettings.__dataclass_fields__
    return Attachment(
        type=kind, name=data["name"], enabled=data["enabled"],
        sensor=SensorSettings(**{key: value for key, value in data["sensor"].items() if key in known}),
    )


# -- validation ----------------------------------------------------------------

def _is_number(value) -> bool:
    """True for an int or float that is finite. bool is an int subclass in
    Python, so it is rejected explicitly."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # An integer too large to convert to a float (hundreds of digits).
        return False


def radar_field_errors(settings: RadarSettings) -> dict[str, str]:
    """Field name -> message for every invalid radar value. Rules: the
    preset must exist; rf is None or has all 8 numeric RF fields, each
    within its RF_FIELD_RANGES minimum and maximum (the same limits as
    RadarForm's spin boxes; this keeps, for example, a receiver bandwidth
    of 0 or a transmit power of 10^6 dBm out of the detection maths, where
    they would raise), and PRI longer than the pulse width (a pulse can't
    outlast its own repetition interval); sector width, when set, is above
    0 and at most 360."""
    errors: dict[str, str] = {}
    if settings.preset_id not in RADAR_PRESETS:
        errors["preset_id"] = f"Unknown radar type {settings.preset_id!r}."
    rf = settings.rf
    if rf is not None:
        if set(rf) != set(RF_FIELD_NAMES) or not all(_is_number(rf[name]) for name in RF_FIELD_NAMES):
            errors["rf"] = "Real RF values need all 8 numbers (or none)."
        else:
            for name, (minimum, maximum) in RF_FIELD_RANGES.items():
                if not minimum <= rf[name] <= maximum:
                    label, unit = _RF_FIELD_LABELS[name]
                    errors[name] = f"{label} must be between {minimum:g} and {maximum:g} {unit}."
            if "pri_us" not in errors and rf["pri_us"] <= rf["pulse_width_us"]:
                errors["pri_us"] = "PRI must be longer than the pulse width."
    if settings.facing_deg is not None and not _is_number(settings.facing_deg):
        errors["facing_deg"] = "Facing must be a number."
    if settings.sector_width_deg is not None and not (
        _is_number(settings.sector_width_deg) and 0 < settings.sector_width_deg <= 360
    ):
        errors["sector_width_deg"] = "Sector width must be above 0° and at most 360°."
    return errors


def sensor_field_errors(settings: SensorSettings) -> dict[str, str]:
    """Field name -> message for every invalid sensor value: known shape,
    pointing and detection keywords; half angles above 0 and at most 180;
    elevations between -90 and 90; a valid target reference; ranges at or
    above 0 with max above min; an existing EOIR preset when detection is
    "eoir"."""
    errors: dict[str, str] = {}
    if settings.fov_shape not in (FOV_CONIC, FOV_RECTANGULAR):
        errors["fov_shape"] = "Field of view must be conic or rectangular."
    for name in ("cone_half_angle_deg", "horizontal_half_angle_deg", "vertical_half_angle_deg"):
        value = getattr(settings, name)
        if not (_is_number(value) and 0 < value <= 180):
            errors[name] = "Half angle must be above 0° and at most 180°."
    if settings.pointing not in (POINT_FIXED, POINT_TARGETED, POINT_SPINNING):
        errors["pointing"] = "Pointing must be fixed, targeted or spinning."
    for name in ("fixed_el_deg", "spin_el_deg"):
        value = getattr(settings, name)
        if not (_is_number(value) and -90 <= value <= 90):
            errors[name] = "Elevation must be between -90° and 90°."
    for name in ("fixed_az_deg", "spin_rate_deg_s"):
        if not _is_number(getattr(settings, name)):
            errors[name] = "Must be a number."
    if settings.target_ref != TARGET_SUT and target_marker_id(settings.target_ref) is None:
        errors["target_ref"] = "Target must be the SUT or a platform."
    if not (_is_number(settings.min_range_km) and settings.min_range_km >= 0):
        errors["min_range_km"] = "Minimum range must be 0 km or more."
    if settings.max_range_km is not None and not (
        _is_number(settings.max_range_km) and _is_number(settings.min_range_km)
        and settings.max_range_km > settings.min_range_km
    ):
        errors["max_range_km"] = "Maximum range must be greater than the minimum range."
    if settings.detection not in (DETECT_GEOMETRY, DETECT_EOIR):
        errors["detection"] = "Detection must be geometry only or EOIR."
    elif settings.detection == DETECT_EOIR and settings.eoir_preset_id not in EOIR_SENSOR_PRESETS:
        errors["eoir_preset_id"] = "Choose an EOIR sensor type."
    return errors


def validate_attachment_dict(data: object, prefix: str) -> list[str]:
    """Every problem in one attachment dict (a scenario file entry or a
    library file's "attachment"), each message starting with prefix.
    Never raises. Checks JSON types first (so a string where a number
    belongs is reported, not crashed on), then runs radar_field_errors/
    sensor_field_errors on the built settings."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    type_value = data.get("type")
    if type_value not in (AttachmentType.RADAR.value, AttachmentType.SENSOR.value):
        return [f"{prefix}: unknown type {type_value!r}"]
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        errors.append(f"{prefix}: missing or empty 'name'")
    if not isinstance(data.get("enabled"), bool):
        errors.append(f"{prefix}: 'enabled' must be true or false")
    if type_value == AttachmentType.RADAR.value:
        radar = data.get("radar")
        if not isinstance(radar, dict):
            return errors + [f"{prefix}: missing 'radar' object"]
        if not isinstance(radar.get("preset_id"), str):
            return errors + [f"{prefix}.radar: missing or non-string 'preset_id'"]
        for name in ("facing_deg", "sector_width_deg"):
            if radar.get(name) is not None and not _is_number(radar[name]):
                errors.append(f"{prefix}.radar: '{name}' must be numeric if present")
        rf = radar.get("rf")
        if rf is not None and not isinstance(rf, dict):
            errors.append(f"{prefix}.radar: 'rf' must be an object or null")
        if errors:
            return errors
        settings = RadarSettings(radar["preset_id"], rf, radar.get("facing_deg"), radar.get("sector_width_deg"))
        errors.extend(f"{prefix}.radar: {message}" for message in radar_field_errors(settings).values())
        return errors
    sensor = data.get("sensor")
    if not isinstance(sensor, dict):
        return errors + [f"{prefix}: missing 'sensor' object"]
    known = SensorSettings.__dataclass_fields__
    for key, value in sensor.items():
        if key not in known:
            continue
        default = known[key].default
        if isinstance(default, str) and not isinstance(value, str):
            errors.append(f"{prefix}.sensor: '{key}' must be text")
        elif isinstance(default, float) and not _is_number(value):
            errors.append(f"{prefix}.sensor: '{key}' must be numeric")
        elif key == "max_range_km" and value is not None and not _is_number(value):
            errors.append(f"{prefix}.sensor: 'max_range_km' must be numeric or null")
        elif key == "eoir_preset_id" and value is not None and not isinstance(value, str):
            errors.append(f"{prefix}.sensor: 'eoir_preset_id' must be text or null")
    if errors:
        return errors
    settings = SensorSettings(**{key: value for key, value in sensor.items() if key in known})
    errors.extend(f"{prefix}.sensor: {message}" for message in sensor_field_errors(settings).values())
    return errors


def radar_warnings(settings: RadarSettings) -> list[str]:
    """Allowed but suspicious values, shown under the form without
    blocking OK: a duty cycle (pulse width / PRI) above 50%."""
    rf = settings.rf
    if rf is None or not rf.get("pri_us"):
        return []
    duty = rf["pulse_width_us"] / rf["pri_us"]
    if duty > DUTY_CYCLE_WARNING:
        return [f"Duty cycle is {duty:.0%} - pulsed radars are usually far below 50%."]
    return []


# -- construction ----------------------------------------------------------------

def next_attachment_name(kind: AttachmentType, existing_names) -> str:
    """"Radar 1", "Radar 2", ...: the type's name plus the lowest number
    not already used on the same owner."""
    taken = set(existing_names)
    number = 1
    while f"{kind.display_name} {number}" in taken:
        number += 1
    return f"{kind.display_name} {number}"


def legacy_attachments(
    radar_preset_id: str | None, eoir_sensor_preset_id: str | None,
    facing_deg: float | None, sector_width_deg: float | None, rf: dict | None,
    airborne: bool = False,
) -> list[Attachment]:
    """Converts one platform's old flat fields (database columns, a
    version 1 scenario entry, the Add Emitter dialog's values) into
    attachments that behave exactly as before. A known radar preset
    becomes "Radar 1" (its RF values, facing and sector carried over). A
    known EOIR preset becomes "Sensor 1": a whole-sphere cone (180°)
    targeted at the SUT with EOIR detection, which is how an old all-round
    EOIR preset behaved. Unknown preset names are dropped, as the old
    scenario loader dropped them. airborne: the platform is an Aircraft.
    The old code never gated an Aircraft's radar by facing or sector, so
    for an Aircraft both are dropped and Radar 1 is all-round, whatever
    stray values the old fields held."""
    if airborne:
        facing_deg = sector_width_deg = None
    attachments = []
    if radar_preset_id in RADAR_PRESETS:
        attachments.append(Attachment(
            type=AttachmentType.RADAR, name="Radar 1",
            radar=RadarSettings(radar_preset_id, dict(rf) if rf is not None else None, facing_deg, sector_width_deg),
        ))
    if eoir_sensor_preset_id in EOIR_SENSOR_PRESETS:
        attachments.append(Attachment(
            type=AttachmentType.SENSOR, name="Sensor 1",
            sensor=SensorSettings(
                fov_shape=FOV_CONIC, cone_half_angle_deg=180.0, pointing=POINT_TARGETED, target_ref=TARGET_SUT,
                detection=DETECT_EOIR, eoir_preset_id=eoir_sensor_preset_id,
            ),
        ))
    return attachments


def default_attachment(
    kind: AttachmentType, radar_preset_id: str | None, eoir_preset_id: str | None, existing_names,
) -> Attachment:
    """Insert Default: a radar with the owner type's Platform Library radar
    preset (or DEFAULT_RADAR_PRESET_ID), abstract model, all-round; or a
    sensor with a 15° cone targeted at the SUT using the type's EOIR preset
    (or DEFAULT_EOIR_PRESET_ID). Named with next_attachment_name."""
    name = next_attachment_name(kind, existing_names)
    if kind is AttachmentType.RADAR:
        preset = radar_preset_id if radar_preset_id in RADAR_PRESETS else DEFAULT_RADAR_PRESET_ID
        return Attachment(type=kind, name=name, radar=RadarSettings(preset))
    preset = eoir_preset_id if eoir_preset_id in EOIR_SENSOR_PRESETS else DEFAULT_EOIR_PRESET_ID
    return Attachment(type=kind, name=name, sensor=SensorSettings(
        cone_half_angle_deg=DEFAULT_SENSOR_HALF_ANGLE_DEG, pointing=POINT_TARGETED, target_ref=TARGET_SUT,
        detection=DETECT_EOIR, eoir_preset_id=preset,
    ))
