"""Detection results for attached Radars and Sensors - the only place
they are computed. See docs/superpowers/specs/2026-12-10-attached-objects-
c1-design.md, section 2.

This module adds no new physics. It decides which existing, unchanged
function applies to one attachment and one observer/target pair, and
applies the attachment's own gates (on/off, radar sector, sensor field of
view and range limits) in front of it:
- radar_detects: the monostatic radar Pd (fgcore.los.detection's abstract
  reference-range model, or its dBm link budget when the radar has real
  RF values), after terrain line of sight and the radar's sector.
- rwr_hears: one-way RWR intercept of a radiating radar
  (fgcore.los.rwr.check_rwr_detection for an airborne receiver; for a
  ground or sea receiver, terrain line of sight AND its sector AND the
  transmitter's intercept range - the same gate MainWindow used before).
- sensor_detects: field of view and range gates, then either terrain line
  of sight (geometry only) or fgcore.los.eoir.check_eoir_detection (EOIR).
Every result carries a reason, shown as the results table's tooltip.

EndState is one side of a check. heading_deg is None for a ground or sea
platform; on an aircraft, a radar's facing and a fixed sensor's azimuth
are relative to the nose (heading + value), elsewhere they are compass
bearings. Plain Python, no Qt."""

import math
from dataclasses import dataclass
from functools import lru_cache

from fgcore.attachments.model import (
    DETECT_EOIR, FOV_CONIC, POINT_FIXED, POINT_TARGETED, Attachment, AttachmentType,
    RadarSettings, SensorSettings, antenna_sector,
)
from fgcore.los.detection import (
    compute_detection_probability, compute_detection_probability_from_rf, radar_equation_constant,
    receiver_noise_floor_dbm, required_snr_for_pd, wavelength_m,
)
from fgcore.los.engine import AccessReading, check_access_straight_line
from fgcore.los.eoir import check_eoir_detection
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EoirSignaturePreset
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RcsPreset, rcs_at_aspect
from fgcore.los.rwr import check_rwr_detection
from fgcore.mapping.geo import angle_diff_deg, bearing_within_sector, haversine_distance_km, initial_bearing_deg

REASON_DETECTED = "detected"
REASON_OFF = "off"
REASON_SECTOR = "out of sector"
REASON_FOV = "outside field of view"
REASON_TERRAIN = "below horizon / terrain"
REASON_MAX_RANGE = "beyond max range"
REASON_MIN_RANGE = "inside min range"
REASON_PD = "too far for Pd"
REASON_UNKNOWN = "unknown preset"
REASON_NO_TARGET = "target not found"
REASON_NO_SIGNATURE = "no target signature"
# Set by MainWindow's line-of-sight tick, not by this module: the
# attachment's values made one of the functions below raise ValueError,
# OverflowError or ZeroDivisionError (for example a receiver bandwidth of 0
# stored before validation existed), so its result is left blank.
REASON_INVALID = "invalid values"

# Bisection bounds and fixed heights for eoir_range_at_pd: both ends at
# 1000 m over a sea-level smooth earth, where the radio horizon (about
# 226 km between the two) is beyond any EOIR preset's range.
_EOIR_SEARCH_HEIGHT_M = 1000.0
_EOIR_SEARCH_MIN_KM = 0.01
_EOIR_SEARCH_MAX_KM = 1000.0
_KM_PER_DEG_LON_AT_EQUATOR = 111.32


@dataclass
class EndState:
    lat: float
    lon: float
    height_m: float
    heading_deg: float | None
    is_airborne: bool


@dataclass
class AttachmentResult:
    """detected: the yes/no answer. pd: the probability when the
    attachment has a probability model (radar, EOIR sensor), else None
    (geometry-only sensor, or the attachment is off/unknown). A gate that
    blocks a radar or EOIR sensor gives a computed 0.0, the same "hard no"
    the old engine reported for an occluded reading. signal_dbm: received
    power, only for a radar with real RF values that got past its gates."""
    detected: bool
    pd: float | None
    signal_dbm: float | None
    reason: str


@dataclass
class AttachmentReadout:
    """One attachment's numbers for the results table: its own detection
    of the SUT (pd, signal, detected, reason) and, for a radar, whether
    the SUT's RWR hears it (None for a sensor)."""
    pd: float | None
    signal_dbm: float | None
    heard_by_sut: bool | None
    detected: bool
    reason: str


@dataclass
class PlatformCombined:
    """A platform's combined row (ruling 5 of the plan)."""
    detection_pd: float | None
    signal_dbm: float | None
    eoir_pd: float | None
    sensor_seen: bool | None
    sut_rwr: bool | None


def _nose_relative(value_deg: float, observer: EndState) -> float:
    """value_deg as a compass bearing: heading + value on an aircraft with
    a known heading, unchanged otherwise."""
    if observer.is_airborne and observer.heading_deg is not None:
        return (observer.heading_deg + value_deg) % 360.0
    return value_deg % 360.0


def target_az_el_range(observer: EndState, target: EndState) -> tuple[float, float, float]:
    """Azimuth (compass bearing, degrees), elevation (degrees above the
    observer's horizontal) and slant range (km) from observer to target,
    over a flat local tangent plane: elevation = atan2(height difference,
    ground distance). Used only for the field-of-view and range gates;
    terrain blocking is checked separately (ruling 7)."""
    azimuth = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
    ground_m = haversine_distance_km(observer.lat, observer.lon, target.lat, target.lon) * 1000.0
    rise_m = target.height_m - observer.height_m
    elevation = math.degrees(math.atan2(rise_m, ground_m)) if (ground_m or rise_m) else 0.0
    return azimuth, elevation, math.hypot(ground_m, rise_m) / 1000.0


def mean_rcs_m2(preset: RcsPreset) -> float:
    """The RCS averaged over aspect angle: the trapezoid-rule area under
    the preset's (aspect, rcs) curve divided by the aspect span. Used for
    a target with no heading (ruling 6)."""
    curve = preset.aspect_curve
    area = sum((a2 - a1) * (r1 + r2) / 2.0 for (a1, r1), (a2, r2) in zip(curve, curve[1:]))
    span = curve[-1][0] - curve[0][0]
    return area / span if span > 0 else curve[0][1]


def rcs_toward(preset: RcsPreset, target: EndState, observer: EndState) -> float:
    """The target's RCS as seen by the observer: interpolated at the
    aspect angle |heading - bearing(target -> observer)| (0 = nose-on), as
    MainWindow computed it before; mean_rcs_m2 when the target has no
    heading."""
    if target.heading_deg is None:
        return mean_rcs_m2(preset)
    bearing_to_observer = initial_bearing_deg(target.lat, target.lon, observer.lat, observer.lon)
    return rcs_at_aspect(preset, abs(angle_diff_deg(target.heading_deg, bearing_to_observer)))


@lru_cache(maxsize=None)
def _radar_k(preset_id: str) -> float:
    """The abstract model's radar-equation constant for a preset, derived
    once (radar_equation_constant) and cached for the process lifetime;
    presets are fixed at import time."""
    preset = RADAR_PRESETS[preset_id]
    return radar_equation_constant(preset.reference_range_km, preset.reference_rcs_m2, preset.pfa)


def radar_detects(
    radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset, reading: AccessReading,
) -> AttachmentResult:
    """Does this radar on the observer detect the target? Gates in order:
    off (no result), unknown preset (no result), reading not visible
    (terrain, 0.0), target outside facing/sector (0.0). Then the target's
    RCS toward the observer (rcs_toward) feeds either the dBm link budget
    (rf set) or the abstract model, at reading.slant_range_km. Detected =
    Pd of at least 0.5."""
    if not radar.enabled:
        return AttachmentResult(False, None, None, REASON_OFF)
    settings = radar.radar
    preset = RADAR_PRESETS.get(settings.preset_id)
    if preset is None:
        return AttachmentResult(False, None, None, REASON_UNKNOWN)
    if not reading.visible:
        return AttachmentResult(False, 0.0, None, REASON_TERRAIN)
    sector = antenna_sector(settings.antenna)
    if sector is not None:
        facing = _nose_relative(sector[0], observer)
        bearing = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
        if not bearing_within_sector(facing, sector[1], bearing):
            return AttachmentResult(False, 0.0, None, REASON_SECTOR)
    rcs_m2 = rcs_toward(target_rcs, target, observer)
    signal_dbm = None
    if settings.rf is not None:
        rf = settings.rf
        pd, signal_dbm = compute_detection_probability_from_rf(
            reading.slant_range_km, rcs_m2, preset.pfa,
            rf["transmit_power_dbm"], rf["antenna_gain_dbi"], rf["frequency_mhz"],
            rf["receiver_bandwidth_mhz"], rf["noise_figure_db"], rf["system_losses_db"],
        )
    else:
        pd = compute_detection_probability(reading.slant_range_km, rcs_m2, _radar_k(settings.preset_id), preset.pfa)
    detected = pd >= 0.5
    return AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD)


def rwr_hears(
    receiver: EndState, transmitter: EndState, radar: Attachment, elevation_grid,
    ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None,
) -> bool:
    """Does the receiver's RWR hear this radiating radar on the
    transmitter? Off or unknown radars are silent. An airborne receiver
    (or any call without ground_reading) uses check_rwr_detection, the
    antenna-array model, with the receiver's heading (0 if unknown, as
    before). A ground or sea receiver uses the line-of-sight reading
    MainWindow already has from its Az-El mask: visible AND the
    transmitter inside receiver_sector (facing, width - None = all-round)
    AND within the radar preset's intercept_range_km."""
    if not radar.enabled:
        return False
    preset = RADAR_PRESETS.get(radar.radar.preset_id)
    if preset is None:
        return False
    if receiver.is_airborne or ground_reading is None:
        return check_rwr_detection(
            receiver.lat, receiver.lon, receiver.height_m, receiver.heading_deg or 0.0,
            transmitter.lat, transmitter.lon, transmitter.height_m, preset, elevation_grid,
        ).detected
    in_sector = True
    if receiver_sector is not None:
        facing, width = receiver_sector
        bearing = initial_bearing_deg(receiver.lat, receiver.lon, transmitter.lat, transmitter.lon)
        in_sector = bearing_within_sector(facing, width, bearing)
    return ground_reading.visible and in_sector and ground_reading.slant_range_km <= preset.intercept_range_km


def sensor_boresight(
    sensor: Attachment, observer: EndState, now_s: float, ref_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Where the sensor points, as (compass azimuth, elevation) in
    degrees. Targeted: ref_az_el, the azimuth/elevation of its
    target_ref object (None when MainWindow couldn't find that object).
    Fixed: fixed_az_deg (nose-relative on an aircraft) and fixed_el_deg.
    Spinning: azimuth spin_rate_deg_s * now_s, wrapped to 0-360, at
    spin_el_deg."""
    settings = sensor.sensor
    if settings.pointing == POINT_TARGETED:
        return ref_az_el
    if settings.pointing == POINT_FIXED:
        return _nose_relative(settings.fixed_az_deg, observer), settings.fixed_el_deg
    return (settings.spin_rate_deg_s * now_s) % 360.0, settings.spin_el_deg


def _unit_vector(azimuth_deg: float, elevation_deg: float) -> tuple[float, float, float]:
    """East-North-Up unit vector for a compass azimuth and an elevation."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)


def in_fov(settings: SensorSettings, boresight_az_el: tuple[float, float], target_az_el: tuple[float, float]) -> bool:
    """Conic: the angle between the boresight and target directions
    (arccos of their unit vectors' dot product) is at most the half angle;
    180° or more always passes. Rectangular: the azimuth offset (wrapped
    to -180..180) is at most the horizontal half angle and the elevation
    offset at most the vertical one (an az-el box, a known approximation
    near the zenith)."""
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return True
        b = _unit_vector(*boresight_az_el)
        t = _unit_vector(*target_az_el)
        dot = max(-1.0, min(1.0, b[0] * t[0] + b[1] * t[1] + b[2] * t[2]))
        return math.degrees(math.acos(dot)) <= settings.cone_half_angle_deg + 1e-9
    az_offset = (target_az_el[0] - boresight_az_el[0] + 180.0) % 360.0 - 180.0
    el_offset = target_az_el[1] - boresight_az_el[1]
    return abs(az_offset) <= settings.horizontal_half_angle_deg and abs(el_offset) <= settings.vertical_half_angle_deg


def sensor_detects(
    sensor: Attachment, observer: EndState, target: EndState, target_ir: EoirSignaturePreset | None,
    elevation_grid, now_s: float, ref_az_el: tuple[float, float] | None,
) -> AttachmentResult:
    """Does this sensor on the observer see the target? Gates in order:
    off, min range, max range, boresight unknown (targeted object
    missing), outside the field of view. A gated-out EOIR sensor reports
    pd 0.0 (a computed no); a geometry-only one reports pd None. Then
    geometry only: detected when check_access_straight_line says the line
    is clear of terrain. EOIR: check_eoir_detection with the sensor's
    preset and the target's IR signature (it does its own terrain check);
    detected when its Pd is at least 0.5."""
    if not sensor.enabled:
        return AttachmentResult(False, None, None, REASON_OFF)
    settings = sensor.sensor
    is_eoir = settings.detection == DETECT_EOIR
    blocked_pd = 0.0 if is_eoir else None
    azimuth, elevation, slant_km = target_az_el_range(observer, target)
    if slant_km < settings.min_range_km:
        return AttachmentResult(False, blocked_pd, None, REASON_MIN_RANGE)
    if settings.max_range_km is not None and slant_km > settings.max_range_km:
        return AttachmentResult(False, blocked_pd, None, REASON_MAX_RANGE)
    boresight = sensor_boresight(sensor, observer, now_s, ref_az_el)
    if boresight is None:
        return AttachmentResult(False, blocked_pd, None, REASON_NO_TARGET)
    if not in_fov(settings, boresight, (azimuth, elevation)):
        return AttachmentResult(False, blocked_pd, None, REASON_FOV)
    if not is_eoir:
        reading = check_access_straight_line(
            observer.lat, observer.lon, observer.height_m, target.lat, target.lon, target.height_m, elevation_grid,
        )
        if not reading.visible:
            return AttachmentResult(False, None, None, REASON_TERRAIN)
        return AttachmentResult(True, None, None, REASON_DETECTED)
    preset = EOIR_SENSOR_PRESETS.get(settings.eoir_preset_id)
    if preset is None:
        return AttachmentResult(False, None, None, REASON_UNKNOWN)
    if target_ir is None:
        return AttachmentResult(False, None, None, REASON_NO_SIGNATURE)
    result = check_eoir_detection(
        observer.lat, observer.lon, observer.height_m, target.lat, target.lon, target.height_m,
        preset, target_ir, elevation_grid,
    )
    return AttachmentResult(
        result.detected, result.detection_probability, None, REASON_DETECTED if result.detected else REASON_PD,
    )


def range_at_pd(radar: RadarSettings, rcs_m2: float, pd: float) -> float:
    """The range (km) at which this radar reaches detection probability pd
    against a target of rcs_m2, solved in closed form from the same
    equations the detection uses. Required SNR = ln(Pfa)/ln(Pd) - 1
    (required_snr_for_pd). Abstract model: SNR = K*sigma/R^4, so
    R = (K*sigma/SNR)^(1/4). Real RF: the radar equation in dB,
    Pr = A - 40*log10(R) with A = Pt + 2G + 20*log10(lambda) +
    10*log10(sigma) - 30*log10(4*pi) - L, must equal the noise floor Pn
    plus 10*log10(SNR), so R = 10^((A - Pn - 10*log10(SNR)) / 40)."""
    preset = RADAR_PRESETS[radar.preset_id]
    snr_required = required_snr_for_pd(pd, preset.pfa)
    if radar.rf is None:
        range_m = (_radar_k(radar.preset_id) * rcs_m2 / snr_required) ** 0.25
        return range_m / 1000.0
    rf = radar.rf
    a_db = (
        rf["transmit_power_dbm"] + 2 * rf["antenna_gain_dbi"] + 20 * math.log10(wavelength_m(rf["frequency_mhz"]))
        + 10 * math.log10(rcs_m2) - 30 * math.log10(4 * math.pi) - rf["system_losses_db"]
    )
    noise_dbm = receiver_noise_floor_dbm(rf["receiver_bandwidth_mhz"], rf["noise_figure_db"])
    range_m = 10 ** ((a_db - noise_dbm - 10 * math.log10(snr_required)) / 40.0)
    return range_m / 1000.0


def pd_at_range(radar: RadarSettings, rcs_m2: float, range_km: float) -> float:
    """This radar's detection probability against a target of rcs_m2 at
    range_km, from the same two models radar_detects uses: the dBm link
    budget when rf is set, else the preset's abstract reference-range
    model. No gates (terrain, sector): it is the curve the Performance
    page plots. An unknown preset id or a target with no radar cross
    section (rcs_m2 <= 0) can never be detected, so both give 0.0 instead
    of raising."""
    preset = RADAR_PRESETS.get(radar.preset_id)
    if preset is None or rcs_m2 <= 0.0:
        return 0.0
    if radar.rf is not None:
        rf = radar.rf
        pd, _signal_dbm = compute_detection_probability_from_rf(
            range_km, rcs_m2, preset.pfa, rf["transmit_power_dbm"], rf["antenna_gain_dbi"], rf["frequency_mhz"],
            rf["receiver_bandwidth_mhz"], rf["noise_figure_db"], rf["system_losses_db"],
        )
        return pd
    return compute_detection_probability(range_km, rcs_m2, _radar_k(radar.preset_id), preset.pfa)


class _FlatEarth:
    """A sea-level smooth earth with the two methods
    check_access_straight_line calls on an elevation grid."""

    def has_coverage(self, lat: float, lon: float) -> bool:
        return True

    def height_m(self, lat: float, lon: float) -> float:
        return 0.0


def eoir_range_at_pd(sensor_preset_id: str, signature: EoirSignaturePreset, pd: float = 0.5) -> float | None:
    """The range (km) at which an EOIR sensor's Pd falls to pd against a
    signature, found by bisection on check_eoir_detection (Pd only falls
    with range) with both ends at 1000 m over a flat earth along the
    equator. None when the preset is unknown or even the shortest range
    is below pd."""
    preset = EOIR_SENSOR_PRESETS.get(sensor_preset_id)
    if preset is None:
        return None
    flat = _FlatEarth()

    def pd_at(range_km: float) -> float:
        return check_eoir_detection(
            0.0, 0.0, _EOIR_SEARCH_HEIGHT_M, 0.0, range_km / _KM_PER_DEG_LON_AT_EQUATOR, _EOIR_SEARCH_HEIGHT_M,
            preset, signature, flat,
        ).detection_probability

    low, high = _EOIR_SEARCH_MIN_KM, _EOIR_SEARCH_MAX_KM
    if pd_at(low) < pd:
        return None
    if pd_at(high) >= pd:
        return high
    for _ in range(60):
        middle = (low + high) / 2.0
        if pd_at(middle) >= pd:
            low = middle
        else:
            high = middle
    return low


def combine_platform(attachments: list[Attachment], readouts: dict[int, AttachmentReadout]) -> PlatformCombined:
    """One platform's combined row from its attachments' readouts (ruling
    5): best radar Pd and that radar's signal; best EOIR-sensor Pd; any
    geometry-only sensor in view; any radar heard by the SUT. Each is None
    when the platform has no attachment of that sort, so the table shows
    "--" exactly as before for a platform without a radar."""
    radar_readouts = [readouts[a.id] for a in attachments if a.type is AttachmentType.RADAR and a.id in readouts]
    has_radar = any(a.type is AttachmentType.RADAR for a in attachments)
    eoir_readouts = [
        readouts[a.id] for a in attachments
        if a.type is AttachmentType.SENSOR and a.sensor.detection == DETECT_EOIR and a.id in readouts
    ]
    geometry_readouts = [
        readouts[a.id] for a in attachments
        if a.type is AttachmentType.SENSOR and a.sensor.detection != DETECT_EOIR and a.id in readouts
    ]
    scored = [r for r in radar_readouts if r.pd is not None]
    best = max(scored, key=lambda r: r.pd) if scored else None
    eoir_pds = [r.pd for r in eoir_readouts if r.pd is not None]
    return PlatformCombined(
        detection_pd=best.pd if best is not None else None,
        signal_dbm=best.signal_dbm if best is not None else None,
        eoir_pd=max(eoir_pds) if eoir_pds else None,
        sensor_seen=any(r.detected for r in geometry_readouts) if geometry_readouts else None,
        sut_rwr=any(bool(r.heard_by_sut) for r in radar_readouts) if has_radar else None,
    )


def fov_wedge(
    attachment: Attachment, observer: EndState, now_s: float, ref_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """The 2D map wedge for an attachment as (centre compass azimuth,
    half width) in degrees, or None when there is nothing narrower than
    all-round to draw: a radar without facing/sector or with a 360°
    sector; a sensor with a 180° cone or an unknown boresight. A
    rectangular sensor's wedge uses its horizontal half angle. An antenna
    attachment has no wedge of its own."""
    if attachment.type is AttachmentType.ANTENNA:
        return None
    if attachment.type is AttachmentType.RADAR:
        sector = antenna_sector(attachment.radar.antenna)
        if sector is None or sector[1] >= 360.0:
            return None
        return _nose_relative(sector[0], observer), sector[1] / 2.0
    settings = attachment.sensor
    boresight = sensor_boresight(attachment, observer, now_s, ref_az_el)
    if boresight is None:
        return None
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return None
        return boresight[0], settings.cone_half_angle_deg
    return boresight[0], settings.horizontal_half_angle_deg
