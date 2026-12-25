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

import copy
import math
import re
from dataclasses import dataclass, field
from enum import Enum

from fgcore.comms.modulation import MODULATIONS
from fgcore.attachments.rf_detail import clutter_errors, gains_losses_errors, polarization_errors, waveform_errors
from fgcore.los.body_mask import BodyMask, body_mask_dict_errors, body_mask_from_dict, body_mask_to_dict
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

# Antenna pattern models (spec section 2.1). MODEL_SECTOR is the legacy
# flat beam every C1 radar migrates to, so its numbers never change.
MODEL_ISOTROPIC = "isotropic"
MODEL_SECTOR = "sector"
MODEL_GAUSSIAN = "gaussian"
MODEL_PARABOLIC = "parabolic"
MODEL_RECTANGULAR = "rectangular"
MODEL_COSINE = "cosine"
MODEL_CSC2 = "csc2"
MODEL_PHASED_ARRAY = "phased_array"
MODEL_DIPOLE = "dipole"
MODEL_HELIX = "helix"
MODEL_FILE = "file"
ANTENNA_MODELS = (
    MODEL_ISOTROPIC, MODEL_SECTOR, MODEL_GAUSSIAN, MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE,
    MODEL_CSC2, MODEL_PHASED_ARRAY, MODEL_DIPOLE, MODEL_HELIX, MODEL_FILE,
)
ANTENNA_MODEL_LABELS = {
    MODEL_ISOTROPIC: "Isotropic", MODEL_SECTOR: "Sector (flat beam, hard edge)", MODEL_GAUSSIAN: "Gaussian",
    MODEL_PARABOLIC: "Parabolic dish", MODEL_RECTANGULAR: "Rectangular aperture",
    MODEL_COSINE: "Cosine-tapered aperture", MODEL_CSC2: "Cosecant squared", MODEL_PHASED_ARRAY: "Phased array",
    MODEL_DIPOLE: "Half-wave dipole", MODEL_HELIX: "Helix (axial mode)", MODEL_FILE: "Imported pattern file",
}
# Models whose size can be given physically (diameter, width x height);
# every other model is described by beamwidths or its own parameters.
PHYSICAL_SIZE_MODELS = (MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE)
# Models that are never steered: a sector keeps its own facing, a
# vertical dipole is omnidirectional in azimuth.
UNSTEERED_MODELS = (MODEL_SECTOR, MODEL_DIPOLE)

SIZE_BEAMWIDTH = "beamwidth"
SIZE_PHYSICAL = "physical"
# Which of STK's three linked Gaussian inputs the user typed in (STK's
# "Use Beamwidth" / "Use Diameter" / "Use Main-lobe Gain"); the other two
# are worked out from it by fgcore.antennas.patterns. Old files have no
# such key and load as beamwidth, which is what a Gaussian always was.
GAUSSIAN_INPUT_BEAMWIDTH = "beamwidth"
GAUSSIAN_INPUT_DIAMETER = "diameter"
GAUSSIAN_INPUT_GAIN = "gain"
GAUSSIAN_INPUTS = (GAUSSIAN_INPUT_BEAMWIDTH, GAUSSIAN_INPUT_DIAMETER, GAUSSIAN_INPUT_GAIN)

SCAN_FIXED = "fixed"
SCAN_ROTATING = "rotating"
SCAN_SECTOR = "sector_scan"
SCAN_TRACK = "track"
SCAN_MODES = (SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK)

# Transmitter and Receiver keywords (spec sections 1.2 and 1.3). A
# Transmitter's role is "comm" or "jammer" (C3b, spec 4.1); a Receiver's
# is "comm" or "esm" (C3b, spec 4.6).
ROLE_COMM = "comm"
ROLE_JAMMER = "jammer"
ROLE_ESM = "esm"
TRANSMITTER_ROLES = (ROLE_COMM, ROLE_JAMMER)
RECEIVER_ROLES = (ROLE_COMM, ROLE_ESM)
# A jammer's technique (spec 4.1): barrage and spot noise use the same
# maths; the technique sets the default bandwidth (the form switches to it
# when the technique changes) and the label shown in the results.
TECHNIQUE_BARRAGE = "barrage"
TECHNIQUE_SPOT = "spot"
TECHNIQUE_BANDWIDTH_MHZ = {TECHNIQUE_BARRAGE: 4000.0, TECHNIQUE_SPOT: 10.0}
COMM_SIMPLE = "simple"
COMM_COMPLEX = "complex"
RELAY_BENT_PIPE = "bent_pipe"
RELAY_REGENERATIVE = "regenerative"
NOISE_NF = "nf"
NOISE_TSYS = "tsys"
BANDWIDTH_AUTO = "auto"
BANDWIDTH_MANUAL = "manual"

# (minimum, maximum), inclusive, of every numeric Transmitter and
# Receiver field: transmitter_field_errors and receiver_field_errors
# reject anything outside, and the Properties forms take their spin box
# ranges from here, so a form, a scenario file and a library file face
# the same limits.
TRANSMITTER_FIELD_RANGES = {
    "frequency_mhz": (1.0, 100000.0),
    "eirp_dbm": (-50.0, 150.0),
    "power_dbm": (-50.0, 120.0),
    "line_loss_db": (0.0, 30.0),
    "data_rate_kbps": (0.001, 10000000.0),
    "coding_gain_db": (0.0, 15.0),
    "jammer_bandwidth_mhz": (0.001, 20000.0),
}
RECEIVER_FIELD_RANGES = {
    "gt_dbk": (-60.0, 40.0),
    "noise_figure_db": (0.0, 30.0),
    "antenna_temp_k": (1.0, 10000.0),
    "tsys_k": (1.0, 100000.0),
    "line_loss_db": (0.0, 30.0),
    "frequency_mhz": (1.0, 100000.0),
    "bandwidth_mhz": (0.001, 20000.0),
    "target_ber": (1e-12, 1e-2),
    "marginal_below_db": (0.0, 20.0),
    "sensitivity_dbm": (-130.0, 0.0),
    "esm_min_mhz": (1.0, 100000.0),
    "esm_max_mhz": (1.0, 100000.0),
    "gain_dbi": (-10.0, 60.0),
}


@dataclass
class AntennaSettings:
    """One antenna: its pattern model and the inputs that model reads,
    its sidelobe floor, and where it points. Which inputs each model
    reads is listed in spec section 2.1; the validator ignores the rest.
    Azimuths (az_deg, sector_facing_deg) are compass bearings on ground
    and sea platforms and nose-relative on aircraft. frequency_mhz is
    used only by a standalone Antenna attachment's plot and summary; a
    radar always evaluates its antenna at its own RF frequency.
    pattern: the imported table (MODEL_FILE only), in the dict shape
    fgcore.antennas.pattern_files produces."""
    model: str = MODEL_GAUSSIAN
    size_mode: str = SIZE_BEAMWIDTH
    gaussian_input: str = GAUSSIAN_INPUT_BEAMWIDTH
    peak_gain_dbi: float | None = None
    beamwidth_az_deg: float = 3.0
    beamwidth_el_deg: float = 3.0
    diameter_m: float = 1.0
    width_m: float = 1.0
    height_m: float = 1.0
    efficiency: float = 0.6
    csc2_el_min_deg: float = 2.0
    csc2_el_max_deg: float = 40.0
    array_n_az: int = 16
    array_n_el: int = 16
    array_spacing_wl: float = 0.5
    element_exponent: float = 1.5
    steer_limit_deg: float = 60.0
    helix_turns: int = 10
    helix_circumference_wl: float = 1.0
    helix_spacing_wl: float = 0.25
    floor_db: float = 40.0
    pattern: dict | None = None
    sector_facing_deg: float | None = None
    sector_width_deg: float | None = None
    scan: str = SCAN_FIXED
    az_deg: float = 0.0
    el_deg: float = 0.0
    scan_period_s: float = 10.0
    scan_clockwise: bool = True
    scan_width_deg: float = 90.0
    target_ref: str = TARGET_SUT
    frequency_mhz: float | None = None
    # STK's absolute back-lobe gain (group C spec 3.3): None = the floor is
    # peak - floor_db (today); a value = no direction gets less than this dBi.
    back_lobe_dbi: float | None = None


BACK_LOBE_RANGE_DBI = (-60.0, 30.0)

# (field, minimum, maximum), inclusive: antenna_field_errors' range table
# (spec section 1.5). Integer fields are checked as integers.
ANTENNA_FIELD_RANGES = {
    "peak_gain_dbi": (-10.0, 60.0),
    "beamwidth_az_deg": (0.1, 180.0),
    "beamwidth_el_deg": (0.1, 180.0),
    "diameter_m": (0.01, 100.0),
    "width_m": (0.01, 100.0),
    "height_m": (0.01, 100.0),
    "efficiency": (0.05, 1.0),
    "csc2_el_min_deg": (0.5, 30.0),
    "csc2_el_max_deg": (5.0, 89.0),
    "array_n_az": (1, 256),
    "array_n_el": (1, 256),
    "array_spacing_wl": (0.1, 2.0),
    "element_exponent": (0.0, 4.0),
    "steer_limit_deg": (0.0, 80.0),
    "helix_turns": (1, 50),
    "helix_circumference_wl": (0.75, 1.33),
    "helix_spacing_wl": (0.1, 0.5),
    "floor_db": (10.0, 80.0),
    "scan_period_s": (0.5, 600.0),
    "scan_width_deg": (1.0, 359.0),
    "el_deg": (-90.0, 90.0),
}
_INTEGER_ANTENNA_FIELDS = ("array_n_az", "array_n_el", "helix_turns")


def antenna_field_errors(settings: AntennaSettings) -> dict[str, str]:
    """Field name -> message for every invalid antenna value. Every
    number must be finite and inside ANTENNA_FIELD_RANGES (integer fields
    must be whole numbers); model, size_mode, gaussian_input and scan must
    be known keywords; a Gaussian given by its main-lobe gain needs that
    gain; csc2_el_min_deg must be below csc2_el_max_deg; az_deg must
    be a number; a track target must be "sut" or "marker:<id>"; a
    standalone frequency, when set, is inside RF_FIELD_RANGES; a sector
    antenna's width, when set, is above 0 and at most 360; a file model
    needs a pattern dict. The imported table itself is checked by
    fgcore.antennas.pattern_files when it is read."""
    errors: dict[str, str] = {}
    if settings.model not in ANTENNA_MODELS:
        errors["model"] = f"Unknown antenna model {settings.model!r}."
    if settings.size_mode not in (SIZE_BEAMWIDTH, SIZE_PHYSICAL):
        errors["size_mode"] = "Size must be given as beamwidths or as a physical size."
    if settings.gaussian_input not in GAUSSIAN_INPUTS:
        errors["gaussian_input"] = "A Gaussian beam must be given by its beamwidth, diameter or main-lobe gain."
    elif (
        settings.model == MODEL_GAUSSIAN and settings.gaussian_input == GAUSSIAN_INPUT_GAIN
        and settings.peak_gain_dbi is None
    ):
        errors["peak_gain_dbi"] = "Enter the main-lobe gain."
    if settings.scan not in SCAN_MODES:
        errors["scan"] = "Pointing must be fixed, rotating, sector scan or track."
    for name, (minimum, maximum) in ANTENNA_FIELD_RANGES.items():
        value = getattr(settings, name)
        if name == "peak_gain_dbi" and value is None:
            continue
        if name in _INTEGER_ANTENNA_FIELDS:
            valid = isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= maximum
        else:
            valid = _is_number(value) and minimum <= value <= maximum
        if not valid:
            errors[name] = f"Must be between {minimum:g} and {maximum:g}."
    if (
        "csc2_el_min_deg" not in errors and "csc2_el_max_deg" not in errors
        and settings.csc2_el_min_deg >= settings.csc2_el_max_deg
    ):
        errors["csc2_el_min_deg"] = "The lower elevation limit must be below the upper limit."
    if not _is_number(settings.az_deg):
        errors["az_deg"] = "Azimuth must be a number."
    if settings.target_ref != TARGET_SUT and target_marker_id(settings.target_ref) is None:
        errors["target_ref"] = "Target must be the SUT or a platform."
    if settings.frequency_mhz is not None:
        minimum, maximum = RF_FIELD_RANGES["frequency_mhz"]
        if not (_is_number(settings.frequency_mhz) and minimum <= settings.frequency_mhz <= maximum):
            errors["frequency_mhz"] = f"Frequency must be between {minimum:g} and {maximum:g} MHz."
    if settings.sector_facing_deg is not None and not _is_number(settings.sector_facing_deg):
        errors["sector_facing_deg"] = "Facing must be a number."
    if settings.sector_width_deg is not None and not (
        _is_number(settings.sector_width_deg) and 0 < settings.sector_width_deg <= 360
    ):
        errors["sector_width_deg"] = "Sector width must be above 0° and at most 360°."
    if settings.model == MODEL_FILE and not isinstance(settings.pattern, dict):
        errors["pattern"] = "Import a pattern file first."
    if settings.back_lobe_dbi is not None and not (
        _is_number(settings.back_lobe_dbi) and BACK_LOBE_RANGE_DBI[0] <= settings.back_lobe_dbi <= BACK_LOBE_RANGE_DBI[1]
    ):
        errors["back_lobe_dbi"] = f"Must be between {BACK_LOBE_RANGE_DBI[0]:g} and {BACK_LOBE_RANGE_DBI[1]:g} dBi."
    return errors


def sector_antenna(facing_deg: float | None, sector_width_deg: float | None) -> AntennaSettings:
    """The legacy antenna every C1 radar migrates to: MODEL_SECTOR with the
    radar's old facing and sector width (None = all-round). It gives
    exactly the C1 numbers (spec section 1.4)."""
    return AntennaSettings(model=MODEL_SECTOR, sector_facing_deg=facing_deg, sector_width_deg=sector_width_deg)


def antenna_sector(antenna: AntennaSettings | None) -> tuple[float, float] | None:
    """(facing, width) of a sector antenna narrower than all-round, or
    None: not a sector antenna, no antenna, or all-round. The sector gate,
    the platform RWR's receiver sector and the legacy map wedge read it."""
    if antenna is None or antenna.model != MODEL_SECTOR:
        return None
    if antenna.sector_facing_deg is None or antenna.sector_width_deg is None:
        return None
    return antenna.sector_facing_deg, antenna.sector_width_deg


DEFAULT_ANTENNA_FREQUENCY_MHZ = 9500.0


def default_antenna() -> AntennaSettings:
    """Insert Default's antenna (spec 3.4): a 1.0 m parabolic dish at 60%
    efficiency, fixed at azimuth 0 / elevation 0, evaluated at 9500 MHz
    when it is not linked to a radar with its own frequency."""
    return AntennaSettings(
        model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0, efficiency=0.6, scan=SCAN_FIXED,
        az_deg=0.0, el_deg=0.0, frequency_mhz=DEFAULT_ANTENNA_FREQUENCY_MHZ,
    )


def default_radar_antenna() -> AntennaSettings:
    """Insert Default radar's embedded antenna (spec 3.4): a Gaussian beam
    3 degrees wide in azimuth and elevation, rotating clockwise once every
    10 s at elevation 0 - a typical search radar. frequency_mhz is the
    standard 9500 MHz so the antenna form round-trips it unchanged (a
    radar with real RF values uses its own frequency instead)."""
    return AntennaSettings(
        model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0, scan=SCAN_ROTATING,
        scan_period_s=10.0, scan_clockwise=True, el_deg=0.0, frequency_mhz=DEFAULT_ANTENNA_FREQUENCY_MHZ,
    )


def _strictly_increasing(values, minimum: float, maximum: float, maximum_inclusive: bool) -> bool:
    """True for a non-empty list of finite numbers, each larger than the
    one before, all within [minimum, maximum] (or [minimum, maximum) when
    maximum_inclusive is False)."""
    if not isinstance(values, list) or not values or not all(_is_number(v) for v in values):
        return False
    if any(b <= a for a, b in zip(values, values[1:])):
        return False
    return values[0] >= minimum and (values[-1] <= maximum if maximum_inclusive else values[-1] < maximum)


MAX_PATTERN_POINTS = 100_000


def pattern_dict_errors(pattern: dict) -> list[str]:
    """Every structural problem in a stored pattern table (the dict
    fgcore.antennas.pattern_files produces and AntennaSettings.pattern
    keeps), so a hand-edited scenario or library file can't put a broken
    table into the gain maths. MSI: peak_dbi between -10 and 60, and
    "horizontal"/"vertical" lists of 360 finite attenuations of 0 or more.
    CSV: peak_dbi between -10 and 60; "az" strictly increasing within
    [-180, 180); "el" None or strictly increasing within [-90, 90];
    "gain" one finite number per azimuth (el None) or one list of one
    number per elevation per azimuth; at most MAX_PATTERN_POINTS values."""
    if not isinstance(pattern, dict) or pattern.get("format") not in ("msi", "csv"):
        return ["pattern: format must be 'msi' or 'csv'"]
    errors = []
    peak = pattern.get("peak_dbi")
    if not (_is_number(peak) and -10.0 <= peak <= 60.0):
        errors.append("pattern: 'peak_dbi' must be between -10 and 60 dBi")
    if pattern["format"] == "msi":
        for cut in ("horizontal", "vertical"):
            values = pattern.get(cut)
            if not (isinstance(values, list) and len(values) == 360 and all(_is_number(v) and v >= 0 for v in values)):
                errors.append(f"pattern: '{cut}' must be 360 attenuations of 0 dB or more")
        return errors
    az, el, gain = pattern.get("az"), pattern.get("el"), pattern.get("gain")
    if not _strictly_increasing(az, -180.0, 180.0, maximum_inclusive=False):
        return errors + ["pattern: 'az' must be increasing azimuths from -180 to below 180"]
    if el is not None and not _strictly_increasing(el, -90.0, 90.0, maximum_inclusive=True):
        return errors + ["pattern: 'el' must be null or increasing elevations from -90 to 90"]
    points = len(az) * (len(el) if el is not None else 1)
    if points > MAX_PATTERN_POINTS:
        errors.append(f"pattern: more than {MAX_PATTERN_POINTS} points")
    if el is None:
        shape_ok = isinstance(gain, list) and len(gain) == len(az) and all(_is_number(g) for g in gain)
    else:
        shape_ok = isinstance(gain, list) and len(gain) == len(az) and all(
            isinstance(row, list) and len(row) == len(el) and all(_is_number(g) for g in row) for row in gain
        )
    if not shape_ok:
        errors.append("pattern: 'gain' must hold one finite number per azimuth (and per elevation)")
    return errors


def antenna_to_dict(antenna: AntennaSettings) -> dict:
    """Every AntennaSettings field as plain JSON; the pattern table is
    deep-copied so the dict and the settings never share lists."""
    data = dict(vars(antenna))
    data["pattern"] = copy.deepcopy(antenna.pattern)
    return data


def antenna_from_dict(data: dict) -> AntennaSettings:
    """The inverse of antenna_to_dict. Unknown keys are ignored, missing
    keys take AntennaSettings' defaults, the pattern is deep-copied. Call
    validate_attachment_dict (or antenna_field_errors) first."""
    known = AntennaSettings.__dataclass_fields__
    return AntennaSettings(**{
        key: (copy.deepcopy(value) if key == "pattern" else value) for key, value in data.items() if key in known
    })


def _antenna_dict_type_errors(data: object, prefix: str) -> list[str]:
    """JSON type problems in one antenna dict, checked before any
    AntennaSettings is built so a string where a number belongs is
    reported instead of crashing the range checks. Each known key's
    expected JSON type follows its AntennaSettings default: bool fields
    true/false, int fields whole numbers, float fields numbers, str fields
    text; peak_gain_dbi, sector_facing_deg, sector_width_deg and
    frequency_mhz may also be null; pattern is null or an object that
    passes pattern_dict_errors."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors = []
    known = AntennaSettings.__dataclass_fields__
    nullable_numbers = ("peak_gain_dbi", "sector_facing_deg", "sector_width_deg", "frequency_mhz", "back_lobe_dbi")
    for key, value in data.items():
        if key not in known:
            continue
        default = known[key].default
        if key == "pattern":
            if value is not None and not isinstance(value, dict):
                errors.append(f"{prefix}: 'pattern' must be an object or null")
            elif value is not None:
                errors.extend(f"{prefix}: {message}" for message in pattern_dict_errors(value))
        elif key in nullable_numbers:
            if value is not None and not _is_number(value):
                errors.append(f"{prefix}: '{key}' must be numeric or null")
        elif isinstance(default, bool):
            if not isinstance(value, bool):
                errors.append(f"{prefix}: '{key}' must be true or false")
        elif isinstance(default, int):
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"{prefix}: '{key}' must be a whole number")
        elif isinstance(default, float):
            if not _is_number(value):
                errors.append(f"{prefix}: '{key}' must be numeric")
        elif isinstance(default, str) and not isinstance(value, str):
            errors.append(f"{prefix}: '{key}' must be text")
    return errors


class AttachmentType(Enum):
    RADAR = "radar"
    SENSOR = "sensor"
    ANTENNA = "antenna"
    TRANSMITTER = "transmitter"
    RECEIVER = "receiver"

    @property
    def display_name(self) -> str:
        """The type's name in the GUI and the base of new names ("Radar 1")."""
        return {AttachmentType.RADAR: "Radar", AttachmentType.SENSOR: "Sensor",
                AttachmentType.ANTENNA: "Antenna", AttachmentType.TRANSMITTER: "Transmitter",
                AttachmentType.RECEIVER: "Receiver"}[self]


@dataclass
class RadarSettings:
    """A monostatic search/track radar. preset_id is a RADAR_PRESETS key
    (it supplies Pfa and the abstract reference-range model). rf is None
    (abstract model) or a dict with all 8 RF_FIELD_NAMES keys (dBm link
    budget). Exactly one of antenna and antenna_link is set: antenna is
    the radar's own embedded antenna (by default an all-round legacy
    sector, which behaves exactly like a C1 radar with no facing);
    antenna_link is the name of an ANTENNA attachment on the same owner
    that this radar uses instead (resolve_antenna finds it)."""
    preset_id: str
    rf: dict | None = None
    antenna: AntennaSettings | None = field(default_factory=lambda: sector_antenna(None, None))
    antenna_link: str | None = None
    # Group C (spec 3.1, fgcore.attachments.rf_detail): None = today's
    # single-pulse, no-clutter, no-polarization, no-extra-loss radar.
    waveform: dict | None = None
    clutter: dict | None = None
    polarization: dict | None = None
    gains_losses: list | None = None


# The RadarSettings fields group C added (spec 3.1), saved under the radar dict.
_RADAR_DETAIL_KEYS = ("waveform", "clutter", "polarization", "gains_losses")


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


def comm_antenna() -> AntennaSettings:
    """The embedded antenna a new Transmitter or Receiver carries: an
    isotropic (0 dBi, every direction) antenna. Only the Complex model
    reads it; Simple ignores it but keeps it, so switching models loses
    nothing."""
    return AntennaSettings(model=MODEL_ISOTROPIC)


@dataclass
class TransmitterSettings:
    """A communication transmitter or a jammer (spec sections 1.2 and
    4.1). role: "comm" or "jammer". model: "simple" (eirp_dbm in every direction) or
    "complex" (power_dbm - line_loss_db + the antenna's gain toward the
    receiver). The signal is data_rate_kbps of modulation (a MODULATIONS
    name) with coding_gain_db of forward error correction. relay_of: the
    name of a RECEIVER on the same owner whose signal this transmitter
    re-sends (None = an ordinary transmitter), in relay_mode
    "bent_pipe" or "regenerative". Exactly one of antenna (embedded) and
    antenna_link (the name of an ANTENNA on the same owner) is set, as
    for a radar. A jammer uses frequency_mhz as its centre,
    jammer_bandwidth_mhz as its width and eirp_dbm (Simple) or power,
    line loss and antenna (Complex) as its ERP; jammer_technique is
    "barrage" or "spot". The signal and relay fields mean nothing for a
    jammer (it can't relay); the jammer fields mean nothing for a comm
    transmitter."""
    role: str = "comm"
    model: str = "simple"
    frequency_mhz: float = 1000.0
    eirp_dbm: float = 50.0
    power_dbm: float = 40.0
    line_loss_db: float = 1.0
    data_rate_kbps: float = 1000.0
    modulation: str = "QPSK"
    coding_gain_db: float = 0.0
    relay_of: str | None = None
    relay_mode: str = "bent_pipe"
    antenna: AntennaSettings | None = field(default_factory=comm_antenna)
    antenna_link: str | None = None
    jammer_technique: str = "barrage"
    jammer_bandwidth_mhz: float = 4000.0
    # Group C (spec 3.2): None = not modelled / no extra gains or losses.
    polarization: dict | None = None
    gains_losses: list | None = None


@dataclass
class ReceiverSettings:
    """A communication receiver or an ESM receiver (spec sections 1.3
    and 4.6). role: "comm" or "esm". model: "simple" (gt_dbk) or "complex" (the antenna's
    gain toward the transmitter and a system temperature from
    noise_mode "nf" - noise_figure_db, antenna_temp_k and line_loss_db -
    or "tsys" - tsys_k typed in, line_loss_db then taken off the gain).
    link_from: None for "Auto: strongest in band" (centred on
    frequency_mhz), or {"owner": "sut" | "marker:<id>", "name": <the
    transmitter's name>}. bandwidth_mode "auto" uses the linked signal's
    own bandwidth, "manual" uses bandwidth_mhz. target_ber sets the
    required Eb/N0; a margin below marginal_below_db reads Marginal.
    antenna / antenna_link as for a transmitter. An ESM receiver hears
    every emitter whose band overlaps esm_min_mhz..esm_max_mhz and whose
    power at it is at least sensitivity_dbm; its antenna gain is gain_dbi
    in every direction (Simple) or its antenna's gain minus line_loss_db
    (Complex). The comm fields mean nothing for an ESM receiver, and the
    ESM fields nothing for a comm one."""
    role: str = "comm"
    model: str = "simple"
    gt_dbk: float = -28.0
    noise_mode: str = "nf"
    noise_figure_db: float = 3.0
    antenna_temp_k: float = 290.0
    tsys_k: float = 580.0
    line_loss_db: float = 0.0
    link_from: dict | None = None
    frequency_mhz: float = 1000.0
    bandwidth_mode: str = "auto"
    bandwidth_mhz: float = 1.0
    target_ber: float = 1e-6
    marginal_below_db: float = 3.0
    antenna: AntennaSettings | None = field(default_factory=comm_antenna)
    antenna_link: str | None = None
    sensitivity_dbm: float = -65.0
    esm_min_mhz: float = 500.0
    esm_max_mhz: float = 18000.0
    gain_dbi: float = 0.0
    # Group C (spec 3.2): None = not modelled / no extra gains or losses.
    polarization: dict | None = None
    gains_losses: list | None = None


@dataclass
class Attachment:
    """One attached Radar, Sensor, Antenna, Transmitter or Receiver. radar
    is set exactly when type is RADAR, sensor exactly when SENSOR, antenna
    exactly when ANTENNA, transmitter exactly when TRANSMITTER, receiver
    exactly when RECEIVER. An Antenna detects nothing itself; its enabled
    flag has no effect on detection. enabled: a radar is
    radiating (off = emission control: it neither detects nor is heard by
    any RWR), a sensor is active, a transmitter transmits, a receiver
    listens. owner_marker_id None = owned by the SUT.
    id and owner_marker_id come from the attachments table and are never
    written to a scenario or library dict.
    body_mask: the optional Az-El body mask (E3), None = the platform blocks nothing."""
    type: AttachmentType
    name: str
    enabled: bool = True
    radar: RadarSettings | None = None
    sensor: SensorSettings | None = None
    antenna: AntennaSettings | None = None
    transmitter: TransmitterSettings | None = None
    receiver: ReceiverSettings | None = None
    id: int | None = None
    owner_marker_id: int | None = None
    body_mask: BodyMask | None = None


def target_marker_id(target_ref: str) -> int | None:
    """The marker id in a "marker:<id>" target reference, or None for
    "sut" (or anything else)."""
    match = _TARGET_MARKER_PATTERN.match(target_ref or "")
    return int(match.group(1)) if match else None


# -- dicts ---------------------------------------------------------------------

def attachment_to_dict(attachment: Attachment) -> dict:
    """Plain-JSON form: type, name, enabled, and one of "radar" (preset_id,
    rf, antenna - the embedded antenna's dict or None - and antenna_link),
    "sensor" (every SensorSettings field) or "antenna" (every
    AntennaSettings field). id and owner_marker_id are left out (they
    belong to the database, not to the file)."""
    data = {"type": attachment.type.value, "name": attachment.name, "enabled": attachment.enabled}
    if attachment.type is AttachmentType.RADAR:
        radar = attachment.radar
        data["radar"] = {
            "preset_id": radar.preset_id, "rf": dict(radar.rf) if radar.rf is not None else None,
            "antenna": antenna_to_dict(radar.antenna) if radar.antenna is not None else None,
            "antenna_link": radar.antenna_link,
        }
        # Group C settings, written only when set so older readers see the dict they know.
        for key in _RADAR_DETAIL_KEYS:
            if getattr(radar, key) is not None:
                data["radar"][key] = copy.deepcopy(getattr(radar, key))
    elif attachment.type is AttachmentType.ANTENNA:
        data["antenna"] = antenna_to_dict(attachment.antenna)
    elif attachment.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER):
        key = attachment.type.value
        settings = attachment.transmitter if attachment.type is AttachmentType.TRANSMITTER else attachment.receiver
        data[key] = _comm_to_dict(settings)
    else:
        data["sensor"] = dict(vars(attachment.sensor))
    if attachment.body_mask is not None:
        data["body_mask"] = body_mask_to_dict(attachment.body_mask)
    return data


def _comm_to_dict(settings) -> dict:
    """A TransmitterSettings or ReceiverSettings as plain JSON: every
    field, with the embedded antenna as its own dict (or None) and a
    receiver's link_from copied so the dict and the settings never share
    it."""
    data = dict(vars(settings))
    data["antenna"] = antenna_to_dict(settings.antenna) if settings.antenna is not None else None
    for key in ("polarization", "gains_losses"):
        data[key] = copy.deepcopy(data[key])
    if "link_from" in data and data["link_from"] is not None:
        data["link_from"] = dict(data["link_from"])
    return data


def _comm_from_dict(cls, data: dict):
    """The inverse of _comm_to_dict for cls (TransmitterSettings or
    ReceiverSettings). Unknown keys are ignored and missing keys take the
    dataclass defaults; an "antenna" object becomes the embedded antenna,
    and a dict with a non-empty "antenna_link" and no antenna object
    links instead. Call validate_attachment_dict first."""
    known = cls.__dataclass_fields__
    values = {key: value for key, value in data.items() if key in known and key != "antenna"}
    for key in ("polarization", "gains_losses"):
        if key in values:
            values[key] = copy.deepcopy(values[key])
    if isinstance(values.get("link_from"), dict):
        values["link_from"] = dict(values["link_from"])
    antenna_data = data.get("antenna")
    if antenna_data is not None:
        values["antenna"] = antenna_from_dict(antenna_data)
        values["antenna_link"] = None
    elif data.get("antenna_link"):
        values["antenna"] = None
    return cls(**values)


def attachment_from_dict(data: dict) -> Attachment:
    """_attachment_from_dict_base plus the optional "body_mask" object (absent or null = None, so
    attachments saved before E3 load unchanged)."""
    attachment = _attachment_from_dict_base(data)
    if data.get("body_mask") is not None:
        attachment.body_mask = body_mask_from_dict(data["body_mask"])
    return attachment


def _attachment_from_dict_base(data: dict) -> Attachment:
    """The inverse of attachment_to_dict, and the single place old radar
    dicts migrate (plan ruling 1): a radar dict with no "antenna" object
    and no "antenna_link" is a C1 radar (database row, version 1/2
    scenario entry, older library file), and gets an embedded sector
    antenna from its "facing_deg"/"sector_width_deg" (absent = all-round),
    which reproduces its C1 behaviour exactly. Call
    validate_attachment_dict first: this assumes the dict is valid.
    Missing optional settings keys take the dataclasses' defaults."""
    kind = AttachmentType(data["type"])
    if kind is AttachmentType.RADAR:
        radar_data = data["radar"]
        rf = radar_data.get("rf")
        antenna_data = radar_data.get("antenna")
        link = radar_data.get("antenna_link")
        if antenna_data is not None:
            antenna = antenna_from_dict(antenna_data)
        elif link:
            antenna = None
        else:
            antenna = sector_antenna(radar_data.get("facing_deg"), radar_data.get("sector_width_deg"))
        return Attachment(
            type=kind, name=data["name"], enabled=data["enabled"],
            radar=RadarSettings(
                preset_id=radar_data["preset_id"], rf=dict(rf) if rf is not None else None,
                antenna=antenna, antenna_link=link if antenna is None else None,
                **{key: copy.deepcopy(radar_data.get(key)) for key in _RADAR_DETAIL_KEYS},
            ),
        )
    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          antenna=antenna_from_dict(data["antenna"]))
    if kind is AttachmentType.TRANSMITTER:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          transmitter=_comm_from_dict(TransmitterSettings, data["transmitter"]))
    if kind is AttachmentType.RECEIVER:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          receiver=_comm_from_dict(ReceiverSettings, data["receiver"]))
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
    outlast its own repetition interval); exactly one of antenna and
    antenna_link; an embedded antenna passes antenna_field_errors, and a
    physical-size one needs a frequency (real RF values or its own
    frequency_mhz, plan ruling 11); a link is a non-empty name."""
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
    if (settings.antenna is None) == (settings.antenna_link is None):
        errors["antenna"] = "A radar needs either its own antenna or a link to one antenna, not both."
    elif settings.antenna is not None:
        errors.update(antenna_field_errors(settings.antenna))
        antenna = settings.antenna
        if (
            antenna.model in PHYSICAL_SIZE_MODELS and antenna.size_mode == SIZE_PHYSICAL
            and rf is None and antenna.frequency_mhz is None
        ):
            errors["antenna"] = ("A physical antenna size needs a frequency: turn on real RF values "
                                 "or give the antenna its own frequency.")
    elif not isinstance(settings.antenna_link, str) or not settings.antenna_link.strip():
        errors["antenna_link"] = "The linked antenna's name is empty."
    errors.update(waveform_errors(settings.waveform))
    errors.update(clutter_errors(settings.clutter))
    errors.update(polarization_errors(settings.polarization))
    errors.update(gains_losses_errors(settings.gains_losses))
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


def _range_errors(settings, ranges: dict) -> dict[str, str]:
    """Field name -> message for every numeric field of settings outside
    its (minimum, maximum) in ranges, or not a finite number."""
    errors = {}
    for name, (minimum, maximum) in ranges.items():
        value = getattr(settings, name)
        if not (_is_number(value) and minimum <= value <= maximum):
            errors[name] = f"Must be between {minimum:g} and {maximum:g}."
    return errors


def _comm_antenna_errors(settings) -> dict[str, str]:
    """The antenna rule shared by transmitters and receivers: exactly one
    of an embedded antenna and an antenna_link; the embedded antenna
    passes antenna_field_errors and is not the legacy sector model
    (which has no gain of its own, spec 1.2); a physical-size antenna
    needs no frequency check here because the comm frequency is always
    known; a link is a non-empty name."""
    errors: dict[str, str] = {}
    if (settings.antenna is None) == (settings.antenna_link is None):
        errors["antenna"] = "Needs either its own antenna or a link to one antenna, not both."
    elif settings.antenna is not None:
        errors.update(antenna_field_errors(settings.antenna))
        if settings.antenna.model == MODEL_SECTOR:
            errors["antenna"] = "Sector antennas are for radars only."
    elif not isinstance(settings.antenna_link, str) or not settings.antenna_link.strip():
        errors["antenna_link"] = "The linked antenna's name is empty."
    return errors


def transmitter_field_errors(settings: TransmitterSettings) -> dict[str, str]:
    """Field name -> message for every invalid transmitter value: role
    comm/jammer, model simple/complex, every number inside
    TRANSMITTER_FIELD_RANGES, a known modulation, relay_of None or a
    non-empty name (and None for a jammer, which can't relay),
    relay_mode bent_pipe/regenerative, jammer_technique barrage/spot, and
    the antenna rule (_comm_antenna_errors)."""
    errors = _range_errors(settings, TRANSMITTER_FIELD_RANGES)
    if settings.role not in TRANSMITTER_ROLES:
        errors["role"] = "Role must be communication or jammer."
    if settings.jammer_technique not in TECHNIQUE_BANDWIDTH_MHZ:
        errors["jammer_technique"] = "Technique must be barrage or spot."
    if settings.role == ROLE_JAMMER and settings.relay_of is not None:
        errors["relay_of"] = "A jammer can't be a relay."
    if settings.model not in (COMM_SIMPLE, COMM_COMPLEX):
        errors["model"] = "Model must be simple or complex."
    if settings.modulation not in MODULATIONS:
        errors["modulation"] = f"Unknown modulation {settings.modulation!r}."
    if (settings.relay_of is not None and "relay_of" not in errors
            and not (isinstance(settings.relay_of, str) and settings.relay_of.strip())):
        errors["relay_of"] = "The relay's input receiver name is empty."
    if settings.relay_mode not in (RELAY_BENT_PIPE, RELAY_REGENERATIVE):
        errors["relay_mode"] = "Relay mode must be bent-pipe or regenerative."
    errors.update(_comm_antenna_errors(settings))
    errors.update(polarization_errors(settings.polarization))
    errors.update(gains_losses_errors(settings.gains_losses))
    return errors


def link_from_errors(link_from) -> str | None:
    """The message for an invalid receiver link_from, or None when it is
    valid: None (Auto), or a dict whose "owner" is "sut" or
    "marker:<id>" and whose "name" is non-empty text."""
    if link_from is None:
        return None
    if not isinstance(link_from, dict):
        return "Link must name a transmitter or be Auto."
    owner = link_from.get("owner")
    if owner != TARGET_SUT and (not isinstance(owner, str) or target_marker_id(owner) is None):
        return "Link must be to a transmitter on the SUT or a platform."
    name = link_from.get("name")
    if not isinstance(name, str) or not name.strip():
        return "Link must name a transmitter."
    return None


def receiver_field_errors(settings: ReceiverSettings) -> dict[str, str]:
    """Field name -> message for every invalid receiver value: role
    comm/esm, model simple/complex, noise_mode nf/tsys,
    bandwidth_mode auto/manual, every number inside
    RECEIVER_FIELD_RANGES, esm_min_mhz below esm_max_mhz, a valid
    link_from (link_from_errors), and the antenna rule
    (_comm_antenna_errors)."""
    errors = _range_errors(settings, RECEIVER_FIELD_RANGES)
    if settings.role not in RECEIVER_ROLES:
        errors["role"] = "Role must be communication or ESM."
    if "esm_min_mhz" not in errors and "esm_max_mhz" not in errors and settings.esm_min_mhz >= settings.esm_max_mhz:
        errors["esm_max_mhz"] = "Must be above the lowest frequency."
    if settings.model not in (COMM_SIMPLE, COMM_COMPLEX):
        errors["model"] = "Model must be simple or complex."
    if settings.noise_mode not in (NOISE_NF, NOISE_TSYS):
        errors["noise_mode"] = "Noise must be a noise figure or a system temperature."
    if settings.bandwidth_mode not in (BANDWIDTH_AUTO, BANDWIDTH_MANUAL):
        errors["bandwidth_mode"] = "Bandwidth must be automatic or manual."
    message = link_from_errors(settings.link_from)
    if message is not None:
        errors["link_from"] = message
    errors.update(_comm_antenna_errors(settings))
    errors.update(polarization_errors(settings.polarization))
    errors.update(gains_losses_errors(settings.gains_losses))
    return errors


def _comm_dict_type_errors(data: object, cls, prefix: str) -> list[str]:
    """JSON type problems in a transmitter or receiver dict, checked
    before any settings object is built: each known key's JSON type
    follows the dataclass default (text for str fields, a number for
    float fields); relay_of and antenna_link are text or null;
    link_from is an object or null; antenna is null or an antenna
    object (_antenna_dict_type_errors)."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors = []
    known = cls.__dataclass_fields__
    for key, value in data.items():
        if key not in known:
            continue
        if key == "antenna":
            if value is not None:
                errors.extend(_antenna_dict_type_errors(value, f"{prefix}.antenna"))
        elif key in ("relay_of", "antenna_link"):
            if value is not None and not isinstance(value, str):
                errors.append(f"{prefix}: '{key}' must be text or null")
        elif key == "link_from":
            if value is not None and not isinstance(value, dict):
                errors.append(f"{prefix}: 'link_from' must be an object or null")
        elif isinstance(known[key].default, str):
            if not isinstance(value, str):
                errors.append(f"{prefix}: '{key}' must be text")
        elif isinstance(known[key].default, float) and not _is_number(value):
            errors.append(f"{prefix}: '{key}' must be numeric")
    return errors


def validate_attachment_dict(data: object, prefix: str) -> list[str]:
    """_validate_attachment_fields plus body_mask_dict_errors for an optional "body_mask" object
    (absent or null is valid, so pre-E3 dicts pass)."""
    errors = _validate_attachment_fields(data, prefix)
    if isinstance(data, dict) and data.get("body_mask") is not None:
        errors.extend(body_mask_dict_errors(data["body_mask"], prefix))
    return errors


def _validate_attachment_fields(data: object, prefix: str) -> list[str]:
    """Every problem in one attachment dict (a scenario file entry or a
    library file's "attachment"), each message starting with prefix.
    Never raises. Checks JSON types first (so a string where a number
    belongs is reported, not crashed on), then runs radar_field_errors/
    sensor_field_errors/antenna_field_errors on the built settings. A
    radar dict may carry an embedded "antenna" object, an "antenna_link"
    name, or neither (C1 form with facing_deg/sector_width_deg). A
    transmitter or receiver dict needs its "transmitter" / "receiver"
    object; its JSON types are checked (_comm_dict_type_errors), then
    transmitter_field_errors / receiver_field_errors run on the settings
    built from it (_comm_from_dict, which ignores unknown keys and defaults
    missing ones)."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    type_value = data.get("type")
    if type_value not in {kind.value for kind in AttachmentType}:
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
        antenna_data = radar.get("antenna")
        link = radar.get("antenna_link")
        if antenna_data is not None:
            errors.extend(_antenna_dict_type_errors(antenna_data, f"{prefix}.radar.antenna"))
        if link is not None and not isinstance(link, str):
            errors.append(f"{prefix}.radar: 'antenna_link' must be text or null")
        if errors:
            return errors
        if antenna_data is not None:
            antenna, antenna_link = antenna_from_dict(antenna_data), None
        elif link:
            antenna, antenna_link = None, link
        else:
            antenna, antenna_link = sector_antenna(radar.get("facing_deg"), radar.get("sector_width_deg")), None
        settings = RadarSettings(radar["preset_id"], rf, antenna, antenna_link,
                                 **{key: radar.get(key) for key in _RADAR_DETAIL_KEYS})
        errors.extend(f"{prefix}.radar.{key}: {message}" for key, message in radar_field_errors(settings).items())
        return errors
    if type_value == AttachmentType.ANTENNA.value:
        antenna_data = data.get("antenna")
        if not isinstance(antenna_data, dict):
            return errors + [f"{prefix}: missing 'antenna' object"]
        errors.extend(_antenna_dict_type_errors(antenna_data, f"{prefix}.antenna"))
        if errors:
            return errors
        errors.extend(f"{prefix}.antenna.{key}: {message}"
                      for key, message in antenna_field_errors(antenna_from_dict(antenna_data)).items())
        return errors
    if type_value in (AttachmentType.TRANSMITTER.value, AttachmentType.RECEIVER.value):
        cls, check = ((TransmitterSettings, transmitter_field_errors) if type_value == AttachmentType.TRANSMITTER.value
                      else (ReceiverSettings, receiver_field_errors))
        settings_data = data.get(type_value)
        if not isinstance(settings_data, dict):
            return errors + [f"{prefix}: missing '{type_value}' object"]
        errors.extend(_comm_dict_type_errors(settings_data, cls, f"{prefix}.{type_value}"))
        if errors:
            return errors
        errors.extend(f"{prefix}.{type_value}.{key}: {message}"
                      for key, message in check(_comm_from_dict(cls, settings_data)).items())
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
    errors.extend(f"{prefix}.sensor.{key}: {message}" for key, message in sensor_field_errors(settings).items())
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

def next_attachment_name(kind: AttachmentType, existing_names, prefix: str | None = None) -> str:
    """"Radar 1", "Radar 2", ...: the type's name (or prefix, such as
    "Jammer") plus the lowest number not already used on the same owner."""
    taken = set(existing_names)
    base = prefix or kind.display_name
    number = 1
    while f"{base} {number}" in taken:
        number += 1
    return f"{base} {number}"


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
            radar=RadarSettings(
                radar_preset_id, dict(rf) if rf is not None else None, sector_antenna(facing_deg, sector_width_deg),
            ),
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
    preset (or DEFAULT_RADAR_PRESET_ID), abstract model, with
    default_radar_antenna(); or a
    sensor with a 15° cone targeted at the SUT using the type's EOIR preset
    (or DEFAULT_EOIR_PRESET_ID); or an antenna holding default_antenna().
    Named with next_attachment_name."""
    name = next_attachment_name(kind, existing_names)
    if kind is AttachmentType.RADAR:
        preset = radar_preset_id if radar_preset_id in RADAR_PRESETS else DEFAULT_RADAR_PRESET_ID
        return Attachment(type=kind, name=name, radar=RadarSettings(preset, antenna=default_radar_antenna()))
    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=name, antenna=default_antenna())
    if kind is AttachmentType.TRANSMITTER:
        return Attachment(type=kind, name=name, transmitter=TransmitterSettings())
    if kind is AttachmentType.RECEIVER:
        return Attachment(type=kind, name=name, receiver=ReceiverSettings())
    preset = eoir_preset_id if eoir_preset_id in EOIR_SENSOR_PRESETS else DEFAULT_EOIR_PRESET_ID
    return Attachment(type=kind, name=name, sensor=SensorSettings(
        cone_half_angle_deg=DEFAULT_SENSOR_HALF_ANGLE_DEG, pointing=POINT_TARGETED, target_ref=TARGET_SUT,
        detection=DETECT_EOIR, eoir_preset_id=preset,
    ))


def default_jammer(existing_names) -> Attachment:
    """Insert Default jammer (spec 4.1): a Simple barrage Transmitter,
    ERP 70 dBm, centred on 10,000 MHz and 4000 MHz wide (8 to 12 GHz),
    named "Jammer 1", "Jammer 2", ... (next_attachment_name)."""
    return Attachment(
        type=AttachmentType.TRANSMITTER, name=next_attachment_name(AttachmentType.TRANSMITTER, existing_names, "Jammer"),
        transmitter=TransmitterSettings(
            role=ROLE_JAMMER, eirp_dbm=70.0, frequency_mhz=10000.0, jammer_technique=TECHNIQUE_BARRAGE,
            jammer_bandwidth_mhz=TECHNIQUE_BANDWIDTH_MHZ[TECHNIQUE_BARRAGE],
        ),
    )


def antenna_settings_holder(attachment: Attachment):
    """The settings object that carries an attachment's antenna and
    antenna_link: its RadarSettings, TransmitterSettings or
    ReceiverSettings; None for a sensor or an antenna."""
    return attachment.radar or attachment.transmitter or attachment.receiver


def resolve_antenna(radar: Attachment, owner_attachments) -> AntennaSettings | None:
    """The antenna a radar, transmitter or receiver uses: its embedded
    antenna, or the settings of the ANTENNA attachment on the same owner
    whose name is its antenna_link. None when the link names no antenna
    there (plan ruling 9: detection then treats a radar as all-round,
    C1's behaviour; a transmitter or receiver as isotropic, C3 plan
    ruling 3)."""
    settings = antenna_settings_holder(radar)
    if settings.antenna is not None:
        return settings.antenna
    for other in owner_attachments:
        if other.type is AttachmentType.ANTENNA and other.name == settings.antenna_link:
            return other.antenna
    return None
