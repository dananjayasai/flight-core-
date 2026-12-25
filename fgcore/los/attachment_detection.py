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
- radar_result / rwr_result: the same two checks with the radar's resolved
  antenna - C1's sector path unchanged, or the gain pattern (fgcore.antennas),
  evaluated per sweep for a scanning beam (spec docs/superpowers/specs/
  2026-12-11-antenna-patterns-c2-design.md, section 2).
- sensor_detects: field of view and range gates, then either terrain line
  of sight (geometry only) or fgcore.los.eoir.check_eoir_detection (EOIR).
- Jamming (C3b, docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-
  design.md section 4.3): radar_detects and radar_result take the jammers
  a radar's owner sees this tick (fgcore.comms.jamming.JammerSource). With
  none in the radar's band the result is exactly as before; otherwise the
  SNR becomes S/(N+J) and the result carries J/S and the burn-through range.
- radar_eirp_toward_dbm / rwr_rel_db: a radar's EIRP toward a receiver,
  for an ESM receiver (C3b spec 4.6), sharing rwr_result's sweep memory.
Every result carries a reason, shown as the results table's tooltip.

EndState is one side of a check. heading_deg is None for a ground or sea
platform; on an aircraft, a radar's facing and a fixed sensor's azimuth
are relative to the nose (heading + value), elsewhere they are compass
bearings. Plain Python, no Qt."""

import math
from dataclasses import dataclass, replace
from functools import lru_cache

from fgcore.attachments.model import (
    DETECT_EOIR, FOV_CONIC, MODEL_CSC2, MODEL_DIPOLE, MODEL_PHASED_ARRAY, MODEL_SECTOR, POINT_FIXED,
    POINT_TARGETED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK, UNSTEERED_MODELS, AntennaSettings, Attachment,
    AttachmentType, RadarSettings, SensorSettings, antenna_sector, antenna_settings_holder, sector_antenna,
)
from fgcore.attachments.rf_detail import clutter_gamma_db, clutter_value, gains_losses_total
from fgcore.antennas.patterns import MAIN_LOBE_DB, beamwidths_deg, floor_depth_db, gain_dbi, peak_gain_dbi
from fgcore.antennas.scan import SweepTracker, beam_azimuth
from fgcore.comms.jamming import burn_through_km, dbm_to_mw, j_to_s_db, jammed_snr, jamming_in_band
from fgcore.los.detection import (
    radar_equation_constant, received_power_dbm, receiver_noise_floor_dbm, snr_linear_from_dbm, wavelength_m,
)
from fgcore.los.body_mask import BodyMask, body_blocked, body_direction
from fgcore.los.engine import AccessReading, check_access_straight_line
from fgcore.los.eoir import check_eoir_detection
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EoirSignaturePreset
from fgcore.los.pulse_integration import Detector, radar_detector
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RcsPreset, rcs_at_aspect
from fgcore.los.rf_environment import RfEnvironment, clutter_grazing_deg, clutter_to_signal, rain_loss_db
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
REASON_BODY = "blocked by own body"
# A radar that would detect without jamming but doesn't with it (C3b).
REASON_JAMMED = "jammed"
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
    """One end of a detection or link: position (height above MSL), heading (aircraft only; None for
    ground/sea and an SUT without telemetry yet), whether airborne, and for the body-mask gates (E3) a
    ground/sea platform's facing and an aircraft's pitch (nose up +) and roll (right wing down +)."""
    lat: float
    lon: float
    height_m: float
    heading_deg: float | None
    is_airborne: bool
    facing_deg: float | None = None
    pitch_deg: float = 0.0
    roll_deg: float = 0.0
    # Height above the local ground (group C clutter); None = not known,
    # which leaves ground clutter out.
    agl_m: float | None = None


@dataclass
class AttachmentResult:
    """detected: the yes/no answer. pd: the probability when the
    attachment has a probability model (radar, EOIR sensor), else None
    (geometry-only sensor, or the attachment is off/unknown). A gate that
    blocks a radar or EOIR sensor gives a computed 0.0, the same "hard no"
    the old engine reported for an occluded reading. signal_dbm: received
    power, only for a radar with real RF values that got past its gates.
    gain_rel_db / main_lobe: a pattern antenna's gain toward the target
    relative to its peak, and whether that is within 3 dB (None for sensors
    and sector antennas); painted_age_s: seconds since a scanning beam last
    painted the target (None when not scanning). js_db: jamming over
    signal at the radar in dB and burn_through_km: the range along the
    current bearing where its jammed Pd falls to 0.5 (C3b spec 4.3/4.4),
    both None when no jammer is in the radar's band (burn_through_km also
    None when no range reaches Pd 0.5); jammed_by: the attachment ids of
    the jammers whose own J/N is above 0 dB, for the map's jamming lines.
    blocked_at: (lat, lon, height_m) of the ridge that blocked a terrain-blocked result (E3), else None."""
    detected: bool
    pd: float | None
    signal_dbm: float | None
    reason: str
    gain_rel_db: float | None = None
    main_lobe: bool | None = None
    painted_age_s: float | None = None
    js_db: float | None = None
    burn_through_km: float | None = None
    jammed_by: tuple[int, ...] = ()
    blocked_at: tuple[float, float, float] | None = None


@dataclass
class AttachmentReadout:
    """One attachment's numbers for the results table: its own detection
    of the SUT (pd, signal, detected, reason) and, for a radar, whether
    the SUT's RWR hears it (None for a sensor). gain_rel_db / main_lobe:
    a pattern antenna's gain toward the target relative to its peak, and
    whether that is within 3 dB (None for sensors and sector antennas);
    painted_age_s: seconds since a scanning beam last painted the target
    (None when not scanning). js_db, burn_through_km and jammed_by: as
    AttachmentResult (C3b), None / () when unjammed. blocked_at: the blocking ridge point, as
    AttachmentResult (E3)."""
    pd: float | None
    signal_dbm: float | None
    heard_by_sut: bool | None
    detected: bool
    reason: str
    gain_rel_db: float | None = None
    main_lobe: bool | None = None
    painted_age_s: float | None = None
    js_db: float | None = None
    burn_through_km: float | None = None
    jammed_by: tuple[int, ...] = ()
    blocked_at: tuple[float, float, float] | None = None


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


def _ridge(reading: AccessReading) -> tuple[float, float, float] | None:
    """The blocking ridge of a terrain-blocked reading as (lat, lon, height_m), None when not known."""
    if reading.blocking_point is None or reading.blocking_height_m is None:
        return None
    return (*reading.blocking_point, reading.blocking_height_m)


def _body_view(observer: EndState) -> tuple[float, float, float]:
    """(heading, pitch, roll) of the observer's body frame: an airborne end's heading (0 if unknown),
    else its facing (0 if none)."""
    if observer.is_airborne:
        heading = observer.heading_deg or 0.0
    else:
        heading = observer.facing_deg or 0.0
    return heading, observer.pitch_deg, observer.roll_deg


def blocked_toward(mask: BodyMask | None, observer: EndState, target: EndState) -> bool:
    """Whether the observer's body mask blocks the direction to target (False without a mask): the
    world azimuth/elevation to the target is turned into the body frame and looked up in the mask."""
    if mask is None:
        return False
    azimuth, elevation, _range = target_az_el_range(observer, target)
    return body_blocked(mask, *body_direction(*_body_view(observer), azimuth, elevation))


def effective_body_mask(attachment: Attachment, owner_attachments) -> BodyMask | None:
    """The mask that applies to an attachment (spec 4.3): a radar, transmitter or receiver (ESM included)
    with no embedded antenna that links to an Antenna attachment (matched by name, as resolve_antenna
    does) uses that Antenna's mask when it has one, otherwise its own. antenna_settings_holder gives the
    RadarSettings / TransmitterSettings / ReceiverSettings that carry antenna and antenna_link (None for a
    sensor or an antenna, which always use their own mask)."""
    holder = antenna_settings_holder(attachment)
    if holder is not None and holder.antenna is None and holder.antenna_link:
        for other in owner_attachments or ():
            if (other.type is AttachmentType.ANTENNA and other.name == holder.antenna_link
                    and other.body_mask is not None):
                return other.body_mask
    return attachment.body_mask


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


def radar_rf_value(settings: RadarSettings, key: str) -> float:
    """One of the radar's RF figures (frequency_mhz, transmit_power_dbm,
    antenna_gain_dbi, receiver_bandwidth_mhz, noise_figure_db, ...): its
    own real RF value when it has them, else its preset's (every preset
    carries the eight RF fields, C3 spec decision 9). Raises KeyError for
    an unknown preset."""
    if settings.rf is not None:
        return settings.rf[key]
    return getattr(RADAR_PRESETS[settings.preset_id], key)


def radar_snr(settings: RadarSettings, range_km: float, rcs_m2: float, gain_dbi: float,
              path_loss_db: float = 0.0) -> tuple[float, float | None]:
    """(per-pulse linear SNR, received power dBm or None) of an echo from
    rcs_m2 at range_km. Real RF values: the dBm radar equation
    (received_power_dbm with gain_dbi and system_losses_db) plus the
    radar's extra gains and losses (group C spec 4.6), over the thermal
    noise floor. Abstract preset: K * sigma / R^4 (R floored at 1 m) times
    the extra gains and losses as a ratio; there is no dBm power. With no
    extra gains or losses both are exactly the figures FlightCore always used.
    path_loss_db: further loss on the round trip (rain), taken off like a
    negative extra gain."""
    extra_db = gains_losses_total(settings.gains_losses) - path_loss_db
    if settings.rf is not None:
        rf = settings.rf
        signal_dbm = received_power_dbm(rf["transmit_power_dbm"], gain_dbi, rf["frequency_mhz"], range_km, rcs_m2,
                                        rf["system_losses_db"]) + extra_db
        noise_dbm = receiver_noise_floor_dbm(rf["receiver_bandwidth_mhz"], rf["noise_figure_db"])
        return snr_linear_from_dbm(signal_dbm, noise_dbm), signal_dbm
    snr = _radar_k(settings.preset_id) * rcs_m2 / max(range_km * 1000.0, 1.0) ** 4
    return (snr * 10.0 ** (extra_db / 10.0) if extra_db else snr), None


def detector_for(settings: RadarSettings, antenna: AntennaSettings | None) -> Detector:
    """The radar's Detector (fgcore.los.pulse_integration.radar_detector):
    its waveform over its preset's Pfa, Auto pulses read from antenna at
    the frequency that antenna is evaluated at."""
    frequency = antenna_frequency_mhz(settings, antenna) if antenna is not None else None
    return radar_detector(settings, antenna, RADAR_PRESETS[settings.preset_id].pfa, frequency)


def _sector_gain_dbi(settings: RadarSettings, antenna: AntennaSettings | None, observer: EndState,
                     azimuth_deg: float) -> float:
    """A sector (or no) antenna's gain toward a compass azimuth (C3b spec
    4.3): the radar's own antenna gain (RF value or preset) inside the
    sector, that gain minus the antenna's floor_db outside it; an
    all-round sector is always inside."""
    gain = radar_rf_value(settings, "antenna_gain_dbi")
    sector = antenna_sector(antenna)
    if sector is not None and not bearing_within_sector(_nose_relative(sector[0], observer), sector[1], azimuth_deg):
        # A sector antenna has no pattern: its peak is the radar's RF gain.
        depth = antenna.floor_db if antenna.back_lobe_dbi is None else max(0.0, gain - antenna.back_lobe_dbi)
        return gain - depth
    return gain


def _gain_toward(settings: RadarSettings, antenna: AntennaSettings | None, observer: EndState,
                 boresight: tuple[float, float] | None, track_az_el: tuple[float, float] | None):
    """gain(azimuth_deg, elevation_deg) -> dBi: the radar antenna's gain
    toward a direction with the beam where the signal is evaluated (C3b
    spec 4.3). A sector antenna: _sector_gain_dbi. A pattern antenna: the
    pattern's gain (beam_gain) with the beam at boresight (and a tracking
    phased array steered toward track_az_el); with no boresight (a track
    target that isn't known), the floor, peak - floor_db."""
    if not is_pattern_antenna(antenna):
        return lambda azimuth, _elevation: _sector_gain_dbi(settings, antenna, observer, azimuth)
    frequency = antenna_frequency_mhz(settings, antenna)
    if boresight is None:
        floor = peak_gain_dbi(antenna, frequency) - floor_depth_db(antenna, frequency)
        return lambda _azimuth, _elevation: floor
    return lambda azimuth, elevation: beam_gain(antenna, frequency, boresight, azimuth, elevation, track_az_el).gain_dbi


def radar_environment(settings: RadarSettings, antenna: AntennaSettings | None, observer: EndState,
                      target: EndState, range_km: float, rcs_m2: float, target_gain_dbi: float, gain_toward,
                      env: RfEnvironment | None) -> tuple[float, float]:
    """(two-way rain loss dB, clutter-to-noise factor C/S after cancellation)
    for one radar look at a target (group C spec 4.4, 4.5).
    Rain: rain_loss_db along the path, paid out and back.
    Clutter: only for a radar with clutter on, real RF values (it needs the
    pulse width) and a known height above the ground; the ground patch at
    the target's range seen at the grazing angle, through the antenna's
    gain toward it (gain_toward(target azimuth, -grazing)), divided by the
    cancellation. The caller turns C/S into C/N by multiplying by the SNR."""
    frequency = radar_rf_value(settings, "frequency_mhz")
    rain_db = 2.0 * rain_loss_db(env, frequency, range_km, observer.height_m, target.height_m)
    clutter = settings.clutter
    if clutter is None or settings.rf is None or observer.agl_m is None:
        return rain_db, 0.0
    grazing = clutter_grazing_deg(observer.agl_m, range_km)
    if grazing is None:
        return rain_db, 0.0
    if is_pattern_antenna(antenna):
        beam_az, beam_el = beamwidths_deg(antenna, antenna_frequency_mhz(settings, antenna))
    else:
        # ponytail: a sector antenna has no beamwidth; a 1 degree pencil beam
        # stands in. Link a pattern antenna for a real clutter cell.
        beam_az = beam_el = 1.0
    target_az = target_az_el_range(observer, target)[0]
    cs = clutter_to_signal(clutter_gamma_db(clutter, env.clutter if env is not None else None), observer.agl_m, range_km, beam_az, beam_el,
                           settings.rf["pulse_width_us"], gain_toward(target_az, -grazing), target_gain_dbi, rcs_m2)
    return rain_db, cs / 10.0 ** (clutter_value(clutter, "cancellation_db") / 10.0)


def _jammed(
    base: AttachmentResult, settings: RadarSettings, range_km: float, rcs_m2: float, antenna_gain_dbi: float,
    jammers, gain_toward, detector: Detector, path_loss_db: float = 0.0, clutter_cs: float = 0.0,
) -> AttachmentResult:
    """base (the unjammed result) with the jammers applied (C3b spec 4.3
    and 4.4). The victim band is the radar's frequency and receiver
    bandwidth (radar_rf_value), its noise N = -174 + 10 log10(B_Hz) + NF.
    The jamming J in that band comes from jamming_in_band with
    gain_toward. The unjammed SNR is worked out as the radar does: the RF
    link budget (received_power_dbm with antenna_gain_dbi, the radar's
    own system_losses_db, which is not applied to J) over N, or the
    abstract model K * sigma / R^4 (R floored at 1 m) with rcs_m2 already
    scaled for a pattern antenna. Pd = Pfa^(1/(1 + SNR / (1 + J/N))). J/S
    = J - S, S being the RF received power or, abstract, N + 10 log10(SNR).
    burn_through_km splits J/N into stand-off and self-protection parts.
    No jammer in band: base unchanged. path_loss_db and clutter_cs (group
    C rain and clutter, radar_environment) lower the SNR the same way as
    in radar_detects; burn-through leaves clutter out."""
    frequency = radar_rf_value(settings, "frequency_mhz")
    bandwidth = radar_rf_value(settings, "receiver_bandwidth_mhz")
    total = jamming_in_band(jammers, frequency, bandwidth, gain_toward, settings.polarization)
    if total is None:
        return base
    noise_dbm = receiver_noise_floor_dbm(bandwidth, radar_rf_value(settings, "noise_figure_db"))
    snr, signal_dbm = radar_snr(settings, range_km, rcs_m2, antenna_gain_dbi, path_loss_db)
    if signal_dbm is None:
        signal_dbm = noise_dbm + 10.0 * math.log10(snr) if snr > 0.0 else None
    noise_mw = dbm_to_mw(noise_dbm)
    pd = detector.pd(jammed_snr(snr, (total.self_mw + total.standoff_mw) / noise_mw + clutter_cs * snr))
    detected = pd >= 0.5
    reason = REASON_DETECTED if detected else (REASON_JAMMED if base.detected else REASON_PD)
    return replace(
        base, detected=detected, pd=pd, reason=reason,
        js_db=j_to_s_db(total.j_dbm, signal_dbm) if signal_dbm is not None else None,
        burn_through_km=burn_through_km(snr, range_km, total.standoff_mw / noise_mw, total.self_mw / noise_mw,
                                        detector.pfa, detector),
        jammed_by=tuple(sorted(jammer_id for jammer_id, j_dbm in total.by_jammer.items() if j_dbm > noise_dbm)),
    )


def radar_detects(
    radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset, reading: AccessReading,
    antenna: AntennaSettings | None = None, beam: "BeamGain | None" = None, jammers=(),
    boresight: tuple[float, float] | None = None, track_az_el: tuple[float, float] | None = None,
    body_mask: BodyMask | None = None, env: RfEnvironment | None = None,
) -> AttachmentResult:
    """Does this radar on the observer detect the target? body_mask: the mask that applies (None = the
    radar's own); a blocked direction gives Pd 0.0 "blocked by own body" right after the terrain gate. antenna: the
    radar's resolved antenna (None = its embedded antenna). Gates in
    order: off (no result), unknown preset (no result), reading not
    visible (terrain, 0.0). Then:
    - a sector antenna (C1's path, numbers unchanged): target outside the
      sector gives 0.0; otherwise the target's RCS toward the observer
      (rcs_toward) feeds the dBm link budget with the RF antenna gain, or
      the abstract model.
    - a pattern antenna: beam is its gain toward the target (None = no
      direction this tick, e.g. a track target that isn't known: "target
      not found"). The dBm link budget uses beam.gain_dbi as the antenna
      gain (it transmits and receives through the same antenna); the
      abstract model, calibrated at the beam peak, takes the RCS times
      10^(2 rel_db / 10). No sector gate. The result carries gain_rel_db
      and main_lobe.
    Detected = Pd of at least 0.5.
    jammers: the JammerSources the observer sees this tick (C3b); when
    any is in the radar's band, _jammed applies it, reading the antenna's
    gain toward each jammer with the beam at boresight (pattern antennas;
    track_az_el steers a tracking phased array). An empty list, or no
    jammer in band, leaves every number exactly as it was.
    env: the scenario's RF Environment (rain); with the radar's clutter
    settings it lowers the SNR through radar_environment:
    S/(N + C) = SNR / (1 + SNR * C/S)."""
    if not radar.enabled:
        return AttachmentResult(False, None, None, REASON_OFF)
    settings = radar.radar
    preset = RADAR_PRESETS.get(settings.preset_id)
    if preset is None:
        return AttachmentResult(False, None, None, REASON_UNKNOWN)
    if not reading.visible:
        return AttachmentResult(False, 0.0, None, REASON_TERRAIN, blocked_at=_ridge(reading))
    if blocked_toward(body_mask if body_mask is not None else radar.body_mask, observer, target):
        return AttachmentResult(False, 0.0, None, REASON_BODY)
    if antenna is None:
        antenna = settings.antenna
    if not is_pattern_antenna(antenna):
        sector = antenna_sector(antenna)
        if sector is not None:
            facing = _nose_relative(sector[0], observer)
            bearing = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
            if not bearing_within_sector(facing, sector[1], bearing):
                return AttachmentResult(False, 0.0, None, REASON_SECTOR)
        rcs_m2 = rcs_toward(target_rcs, target, observer)
        detector = detector_for(settings, antenna)
        gain = radar_rf_value(settings, "antenna_gain_dbi")
        gain_toward = _gain_toward(settings, antenna, observer, None, None)
        rain_db, clutter_cs = radar_environment(settings, antenna, observer, target, reading.slant_range_km, rcs_m2,
                                                gain, gain_toward, env)
        snr, signal_dbm = radar_snr(settings, reading.slant_range_km, rcs_m2, gain, rain_db)
        pd = detector.pd(jammed_snr(snr, clutter_cs * snr))
        detected = pd >= 0.5
        result = AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD)
        if not jammers:
            return result
        return _jammed(result, settings, reading.slant_range_km, rcs_m2, gain, jammers, gain_toward, detector,
                       rain_db, clutter_cs)
    if beam is None:
        return AttachmentResult(False, None, None, REASON_NO_TARGET)
    rcs_m2 = rcs_toward(target_rcs, target, observer)
    detector = detector_for(settings, antenna)
    # The abstract model is calibrated at the beam peak, so its RCS is
    # scaled by the two-way pattern value; the RF model uses the beam gain.
    model_rcs = rcs_m2 if settings.rf is not None else rcs_m2 * 10 ** (2.0 * beam.rel_db / 10.0)
    gain_toward = _gain_toward(settings, antenna, observer, boresight, track_az_el)
    rain_db, clutter_cs = radar_environment(settings, antenna, observer, target, reading.slant_range_km, model_rcs,
                                            beam.gain_dbi, gain_toward, env)
    snr, signal_dbm = radar_snr(settings, reading.slant_range_km, model_rcs, beam.gain_dbi, rain_db)
    pd = detector.pd(jammed_snr(snr, clutter_cs * snr))
    detected = pd >= 0.5
    result = AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD,
                              beam.rel_db, beam.main_lobe)
    if not jammers:
        return result
    return _jammed(result, settings, reading.slant_range_km, model_rcs, beam.gain_dbi, jammers, gain_toward,
                   detector, rain_db, clutter_cs)


def rwr_hears(
    receiver: EndState, transmitter: EndState, radar: Attachment, elevation_grid,
    ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None,
    antenna: AntennaSettings | None = None, rel_db: float | None = None, body_mask: BodyMask | None = None,
) -> bool:
    """Does the receiver's RWR hear this radiating radar on the
    transmitter? Off or unknown radars are silent, and so is a radar whose body mask (body_mask, else
    its own) blocks the direction to the receiver. antenna: the radar's
    resolved antenna (None = its embedded antenna). A pattern antenna
    scales the preset's intercept range by 10^(rel_db / 20), rel_db being
    its gain toward the receiver relative to peak (None = no direction
    this tick: the floor, -floor_db, applies) - the one-way range scaling
    of spec 2.4; a sector antenna leaves it unchanged. An airborne
    receiver (or any call without ground_reading) then uses
    check_rwr_detection, the antenna-array model, with the receiver's
    heading (0 if unknown, as before) and that (scaled) preset. A ground
    or sea receiver uses the line-of-sight reading MainWindow already has
    from its Az-El mask: visible AND the transmitter inside
    receiver_sector (facing, width - None = all-round) AND within the
    (scaled) intercept range."""
    if not radar.enabled:
        return False
    preset = RADAR_PRESETS.get(radar.radar.preset_id)
    if preset is None:
        return False
    if blocked_toward(body_mask if body_mask is not None else radar.body_mask, transmitter, receiver):
        return False
    if antenna is None:
        antenna = radar.radar.antenna
    if is_pattern_antenna(antenna):
        effective_rel_db = rel_db if rel_db is not None else -floor_depth_db(
            antenna, antenna_frequency_mhz(radar.radar, antenna))
        preset = replace(preset, intercept_range_km=preset.intercept_range_km * 10 ** (effective_rel_db / 20.0))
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


REASON_NOT_PAINTED = "not painted"

# How the 3D access lines colour each reason (E3 spec 7.1): one short word per reason string.
REASON_KIND = {
    REASON_DETECTED: "detected", REASON_TERRAIN: "terrain", REASON_BODY: "body",
    REASON_MAX_RANGE: "range", REASON_MIN_RANGE: "range", REASON_PD: "range", REASON_NOT_PAINTED: "range",
    REASON_SECTOR: "sector", REASON_FOV: "sector",
    REASON_OFF: "other", REASON_UNKNOWN: "other", REASON_NO_TARGET: "other", REASON_NO_SIGNATURE: "other",
    REASON_JAMMED: "other", REASON_INVALID: "other",
}


@dataclass
class BeamGain:
    """An antenna's gain toward one direction and its peak gain, both dBi.
    rel_db (gain - peak) is what scales an abstract radar's RCS and an
    RWR's intercept range; main_lobe means within 3 dB of the peak."""
    gain_dbi: float
    peak_dbi: float

    @property
    def rel_db(self) -> float:
        return self.gain_dbi - self.peak_dbi

    @property
    def main_lobe(self) -> bool:
        return self.rel_db >= MAIN_LOBE_DB


def is_pattern_antenna(antenna: AntennaSettings | None) -> bool:
    """True for every antenna model except the legacy sector (and except
    no antenna at all): those go through the gain pattern, the sector and
    None go through C1's code path unchanged."""
    return antenna is not None and antenna.model != MODEL_SECTOR


def is_scanning(antenna: AntennaSettings | None) -> bool:
    """True for a pattern antenna that rotates or sector-scans (and can be
    steered at all - a dipole cannot), which is evaluated per sweep."""
    return (
        is_pattern_antenna(antenna) and antenna.scan in (SCAN_ROTATING, SCAN_SECTOR)
        and antenna.model not in UNSTEERED_MODELS
    )


def antenna_frequency_mhz(radar: RadarSettings | None, antenna: AntennaSettings) -> float | None:
    """The frequency an antenna is evaluated at (plan ruling 11): the
    radar's RF frequency when it has real RF values, else the antenna's
    own frequency_mhz (None when it has none)."""
    if radar is not None and radar.rf is not None:
        return radar.rf["frequency_mhz"]
    return antenna.frequency_mhz


def _frame_heading(observer: EndState) -> float:
    """The heading that turns antenna-frame azimuths into compass
    bearings: an aircraft's known heading, else 0 (ground and sea
    antennas are already in compass bearings)."""
    if observer.is_airborne and observer.heading_deg is not None:
        return observer.heading_deg
    return 0.0


def boresight_elevation(antenna: AntennaSettings) -> float:
    """The beam's elevation: csc2_el_min_deg for a cosecant-squared fan
    beam (its pattern starts there), 0 for a dipole (its pattern reads the
    target's absolute elevation), el_deg for everything else (plan ruling 5)."""
    if antenna.model == MODEL_CSC2:
        return antenna.csc2_el_min_deg
    if antenna.model == MODEL_DIPOLE:
        return 0.0
    return antenna.el_deg


def antenna_boresight(
    antenna: AntennaSettings, observer: EndState, now_s: float, track_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Where a pattern antenna's beam points - for a phased array, where
    its face points - as (compass azimuth, elevation) in degrees. Dipole:
    (0, 0). Track (any model but a phased array): the track target's
    azimuth and elevation (csc2 keeps its own elevation), or None when the
    target isn't known this tick. Everything else: beam_azimuth (fixed
    az_deg, a rotating or sector-scanning position at now_s, or a phased
    array's fixed face for track) turned into a compass bearing on an
    aircraft, at boresight_elevation."""
    if antenna.model == MODEL_DIPOLE:
        return 0.0, 0.0
    elevation = boresight_elevation(antenna)
    if antenna.scan == SCAN_TRACK and antenna.model != MODEL_PHASED_ARRAY:
        if track_az_el is None:
            return None
        return track_az_el[0], (elevation if antenna.model == MODEL_CSC2 else track_az_el[1])
    return _nose_relative(beam_azimuth(antenna, now_s), observer), elevation


def _steering(
    antenna: AntennaSettings, face: tuple[float, float], track_az_el: tuple[float, float] | None,
) -> tuple[float, float]:
    """A tracking phased array's electronic steering (plan ruling 3): the
    track target's azimuth and elevation offsets from the face normal,
    each clamped to +-steer_limit_deg. (0, 0) for every other antenna and
    for a tracking array whose target isn't known this tick."""
    if antenna.model != MODEL_PHASED_ARRAY or antenna.scan != SCAN_TRACK or track_az_el is None:
        return 0.0, 0.0
    limit = antenna.steer_limit_deg
    d_az = ((track_az_el[0] - face[0] + 180.0) % 360.0) - 180.0
    d_el = track_az_el[1] - face[1]
    return max(-limit, min(limit, d_az)), max(-limit, min(limit, d_el))


def beam_gain(
    antenna: AntennaSettings, frequency_mhz: float | None, boresight: tuple[float, float],
    target_az: float, target_el: float, track_az_el: tuple[float, float] | None = None,
) -> BeamGain:
    """The antenna's gain toward (target_az, target_el) with its beam (or
    face) at boresight, plus its peak, via fgcore.antennas.patterns. A
    tracking phased array is steered toward track_az_el first."""
    steer_az, steer_el = _steering(antenna, boresight, track_az_el)
    return BeamGain(
        gain_dbi(antenna, boresight[0], boresight[1], target_az, target_el, frequency_mhz, steer_az, steer_el),
        peak_gain_dbi(antenna, frequency_mhz),
    )


def beam_direction(
    antenna: AntennaSettings, observer: EndState, now_s: float, track_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Where the main beam actually points, for the map's wedge and sweep
    line: the boresight, plus the clamped electronic steering for a
    tracking phased array. None when a track target isn't known."""
    boresight = antenna_boresight(antenna, observer, now_s, track_az_el)
    if boresight is None:
        return None
    steer_az, steer_el = _steering(antenna, boresight, track_az_el)
    return (boresight[0] + steer_az) % 360.0, boresight[1] + steer_el


def scan_coverage(antenna: AntennaSettings, observer: EndState) -> tuple[float, float] | None:
    """The area a scanning antenna covers over a full scan, as (centre
    compass azimuth, half width): a rotating beam the full circle
    (0, 180), a sector scan its centre and half its width. None for an
    antenna that doesn't scan."""
    if not is_scanning(antenna):
        return None
    if antenna.scan == SCAN_ROTATING:
        return 0.0, 180.0
    return _nose_relative(antenna.az_deg, observer), antenna.scan_width_deg / 2.0


def radar_result(
    radar: Attachment, antenna: AntennaSettings | None, observer: EndState, target: EndState, target_key,
    target_rcs: RcsPreset, reading: AccessReading, now_s: float, track_az_el: tuple[float, float] | None,
    tracker: SweepTracker, jammers=(), body_mask: BodyMask | None = None, env: RfEnvironment | None = None,
) -> AttachmentResult:
    """One radar's detection of one target with its resolved antenna,
    the single call MainWindow's tick makes. antenna None (a dangling
    link, plan ruling 9) is treated as an all-round sector. A sector
    antenna, a radar that is off, and an unknown preset go straight to
    radar_detects (C1's path and reasons). A scanning pattern antenna is
    evaluated per sweep: tracker.update (key ("det", radar.id,
    target_key)) asks whether the beam swept past the target since the
    last tick; on a paint the detection is computed with the beam's
    azimuth on the target at its own elevation and held; the held result
    is returned with painted_age_s, until 2T + 2 s pass without a paint,
    which gives Pd 0 with "not painted". Fixed and track antennas are
    evaluated on every tick at their current boresight. jammers: as
    radar_detects (C3b); a held paint keeps the jamming worked out at
    the paint, with the beam at the paint direction."""
    if antenna is None:
        antenna = sector_antenna(None, None)
    if not is_pattern_antenna(antenna) or not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
        return radar_detects(radar, observer, target, target_rcs, reading, antenna, jammers=jammers,
                             body_mask=body_mask, env=env)
    frequency = antenna_frequency_mhz(radar.radar, antenna)
    target_az, target_el, _range_km = target_az_el_range(observer, target)
    if is_scanning(antenna):
        half_bw = beamwidths_deg(antenna, frequency)[0] / 2.0

        def on_paint() -> AttachmentResult:
            boresight = (target_az, boresight_elevation(antenna))
            beam = beam_gain(antenna, frequency, boresight, target_az, target_el)
            return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam, jammers, boresight,
                                 body_mask=body_mask, env=env)

        held, age = tracker.update(
            ("det", radar.id, target_key), antenna, now_s, half_bw,
            (target_az - _frame_heading(observer)) % 360.0, 2.0 * antenna.scan_period_s + 2.0, on_paint,
        )
        if held is None:
            return AttachmentResult(False, 0.0, None, REASON_NOT_PAINTED)
        return replace(held, painted_age_s=age)
    boresight = antenna_boresight(antenna, observer, now_s, track_az_el)
    beam = None if boresight is None else beam_gain(antenna, frequency, boresight, target_az, target_el, track_az_el)
    return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam, jammers, boresight, track_az_el,
                         body_mask, env)


def rwr_result(
    receiver: EndState, transmitter: EndState, radar: Attachment, antenna: AntennaSettings | None,
    elevation_grid, now_s: float, track_az_el: tuple[float, float] | None, tracker: SweepTracker, receiver_key,
    ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None,
    body_mask: BodyMask | None = None,
) -> bool:
    """Does the receiver's RWR hear this radar (body_mask as rwr_hears), with the radar's resolved
    antenna (spec 2.4)? A sector antenna (or None, plan ruling 9) and a
    radar that is off go to rwr_hears unchanged. A pattern antenna scales
    the intercept range by its gain toward the receiver relative to peak,
    at the beam's current position. A scanning antenna also asks
    tracker.update (key ("rwr", radar.id, receiver_key), hold T + 1 s)
    whether the beam swept past the receiver; while that paint is held
    the gain at the paint (azimuth on the receiver, the beam's own
    elevation - plan ruling 7) applies when it is higher."""
    if antenna is None:
        antenna = sector_antenna(None, None)
    if not is_pattern_antenna(antenna) or not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
        return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna,
                         body_mask=body_mask)
    rel_db = rwr_rel_db(receiver, transmitter, radar, antenna, now_s, track_az_el, tracker, receiver_key)
    return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna, rel_db,
                     body_mask)


def rwr_rel_db(
    receiver: EndState, transmitter: EndState, radar: Attachment, antenna: AntennaSettings, now_s: float,
    track_az_el: tuple[float, float] | None, tracker: SweepTracker, receiver_key,
) -> float | None:
    """A pattern antenna's gain toward the receiver relative to its peak,
    as rwr_result and the ESM receivers (C3b spec 4.6) use it: the beam's
    current position (None when it has no boresight this tick), and for a
    scanning antenna also the held sweep paint (tracker key ("rwr",
    radar.id, receiver_key), hold T + 1 s; the paint gain is at the
    receiver's azimuth and the beam's own elevation, C2 plan ruling 7),
    whichever is higher. None when neither is known (callers then use
    the floor, -floor_db)."""
    frequency = antenna_frequency_mhz(radar.radar, antenna)
    receiver_az, receiver_el, _range_km = target_az_el_range(transmitter, receiver)
    boresight = antenna_boresight(antenna, transmitter, now_s, track_az_el)
    rel_db = None
    if boresight is not None:
        rel_db = beam_gain(antenna, frequency, boresight, receiver_az, receiver_el, track_az_el).rel_db
    if is_scanning(antenna):
        half_bw = beamwidths_deg(antenna, frequency)[0] / 2.0
        held, _age = tracker.update(
            ("rwr", radar.id, receiver_key), antenna, now_s, half_bw,
            (receiver_az - _frame_heading(transmitter)) % 360.0, antenna.scan_period_s + 1.0,
            lambda: beam_gain(
                antenna, frequency, (receiver_az, boresight_elevation(antenna)), receiver_az, receiver_el,
            ).rel_db,
        )
        if held is not None:
            rel_db = held if rel_db is None else max(rel_db, held)
    return rel_db


def radar_eirp_toward_dbm(
    receiver: EndState, transmitter: EndState, radar: Attachment, antenna: AntennaSettings | None, now_s: float,
    track_az_el: tuple[float, float] | None, tracker: SweepTracker, receiver_key,
) -> float | None:
    """The radar's EIRP toward the receiver in dBm, for an ESM receiver
    (C3b spec 4.6): its transmit power (RF value or preset) plus its
    antenna's gain toward the receiver. A sector antenna (or None, plan
    ruling 9): _sector_gain_dbi. A pattern antenna: its peak gain plus
    rwr_rel_db (the floor, -floor_db, when that is None), so a scanning
    radar is heard at the higher of its current beam and its held paint,
    on the same sweep memory rwr_result uses. None for a radar that is
    off or has an unknown preset (it radiates nothing)."""
    if not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
        return None
    settings = radar.radar
    if antenna is None:
        antenna = sector_antenna(None, None)
    power = radar_rf_value(settings, "transmit_power_dbm")
    if not is_pattern_antenna(antenna):
        azimuth = initial_bearing_deg(transmitter.lat, transmitter.lon, receiver.lat, receiver.lon)
        return power + _sector_gain_dbi(settings, antenna, transmitter, azimuth)
    rel_db = rwr_rel_db(receiver, transmitter, radar, antenna, now_s, track_az_el, tracker, receiver_key)
    peak = peak_gain_dbi(antenna, antenna_frequency_mhz(settings, antenna))
    return power + peak + (rel_db if rel_db is not None else
                           -floor_depth_db(antenna, antenna_frequency_mhz(settings, antenna)))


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
    if blocked_toward(sensor.body_mask, observer, target):
        return AttachmentResult(False, blocked_pd, None, REASON_BODY)
    if not is_eoir:
        reading = check_access_straight_line(
            observer.lat, observer.lon, observer.height_m, target.lat, target.lon, target.height_m, elevation_grid,
        )
        if not reading.visible:
            return AttachmentResult(False, None, None, REASON_TERRAIN, blocked_at=_ridge(reading))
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


def _rf_with_antenna(radar: RadarSettings, antenna: AntennaSettings | None) -> dict | None:
    """The radar's RF values for the Performance figures: unchanged for a
    sector antenna (or none), else a copy whose antenna_gain_dbi is the
    pattern antenna's peak gain at the radar's frequency (the beam on the
    target, spec 3.2)."""
    if radar.rf is None or not is_pattern_antenna(antenna):
        return radar.rf
    return dict(radar.rf, antenna_gain_dbi=peak_gain_dbi(antenna, radar.rf["frequency_mhz"]))


def range_at_pd(radar: RadarSettings, rcs_m2: float, pd: float, antenna: AntennaSettings | None = None) -> float:
    """The range (km) at which this radar reaches detection probability pd
    against a target of rcs_m2, solved in closed form from the same
    equations the detection uses. Required SNR = ln(Pfa)/ln(Pd) - 1
    (required_snr_for_pd). Abstract model: SNR = K*sigma/R^4, so
    R = (K*sigma/SNR)^(1/4). Real RF: the radar equation in dB,
    Pr = A - 40*log10(R) with A = Pt + 2G + 20*log10(lambda) +
    10*log10(sigma) - 30*log10(4*pi) - L, must equal the noise floor Pn
    plus 10*log10(SNR), so R = 10^((A - Pn - 10*log10(SNR)) / 40). antenna: the
    radar's resolved antenna (None = its embedded antenna); a pattern
    antenna's peak gain replaces the RF antenna gain (_rf_with_antenna)."""
    antenna = antenna if antenna is not None else radar.antenna
    rf = _rf_with_antenna(radar, antenna)
    snr_required = detector_for(radar, antenna).required_snr(pd)
    extra_db = gains_losses_total(radar.gains_losses)
    if rf is None:
        k = _radar_k(radar.preset_id) * (10.0 ** (extra_db / 10.0) if extra_db else 1.0)
        range_m = (k * rcs_m2 / snr_required) ** 0.25
        return range_m / 1000.0
    a_db = (
        rf["transmit_power_dbm"] + 2 * rf["antenna_gain_dbi"] + 20 * math.log10(wavelength_m(rf["frequency_mhz"]))
        + 10 * math.log10(rcs_m2) - 30 * math.log10(4 * math.pi) - rf["system_losses_db"] + extra_db
    )
    noise_dbm = receiver_noise_floor_dbm(rf["receiver_bandwidth_mhz"], rf["noise_figure_db"])
    range_m = 10 ** ((a_db - noise_dbm - 10 * math.log10(snr_required)) / 40.0)
    return range_m / 1000.0


def pd_at_range(radar: RadarSettings, rcs_m2: float, range_km: float, antenna: AntennaSettings | None = None) -> float:
    """This radar's detection probability against a target of rcs_m2 at
    range_km, from the same two models radar_detects uses: the dBm link
    budget when rf is set, else the preset's abstract reference-range
    model. No gates (terrain, sector): it is the curve the Performance
    page plots. An unknown preset id or a target with no radar cross
    section (rcs_m2 <= 0) can never be detected, so both give 0.0 instead
    of raising. antenna: the radar's resolved antenna (None = its embedded
    antenna); a pattern antenna's peak gain replaces the RF antenna gain
    (_rf_with_antenna)."""
    antenna = antenna if antenna is not None else radar.antenna
    rf = _rf_with_antenna(radar, antenna)
    preset = RADAR_PRESETS.get(radar.preset_id)
    if preset is None or rcs_m2 <= 0.0:
        return 0.0
    gain = rf["antenna_gain_dbi"] if rf is not None else 0.0
    snr, _signal_dbm = radar_snr(radar, range_km, rcs_m2, gain)
    return detector_for(radar, antenna).pd(snr)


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
    antenna: AntennaSettings | None = None,
) -> tuple[float, float] | None:
    """The 2D map wedge for an attachment as (centre compass azimuth,
    half width) in degrees, or None when there is nothing narrower than
    all-round to draw. Antenna attachments draw nothing themselves (their
    radars do). A radar's antenna (None = its embedded antenna): a sector
    narrower than 360 draws its sector, as in C1; a pattern antenna draws
    half its azimuth -3 dB beamwidth either side of where the beam points
    now (beam_direction; ref_az_el is its track target's direction),
    nothing when that beamwidth is all-round or the direction is unknown,
    and nothing when its values can't be evaluated (a physical size with
    no frequency). A sensor: its boresight and half angle, nothing for a
    180 degree cone or an unknown boresight; a rectangular sensor uses
    its horizontal half angle."""
    if attachment.type is AttachmentType.ANTENNA:
        return None
    if attachment.type is AttachmentType.RADAR:
        settings = attachment.radar
        antenna = antenna if antenna is not None else settings.antenna
        if not is_pattern_antenna(antenna):
            sector = antenna_sector(antenna)
            if sector is None or sector[1] >= 360.0:
                return None
            return _nose_relative(sector[0], observer), sector[1] / 2.0
        try:
            direction = beam_direction(antenna, observer, now_s, ref_az_el)
            half = beamwidths_deg(antenna, antenna_frequency_mhz(settings, antenna))[0] / 2.0
        except (ValueError, OverflowError, ZeroDivisionError):
            return None
        if direction is None or half >= 180.0:
            return None
        return direction[0], half
    settings = attachment.sensor
    boresight = sensor_boresight(attachment, observer, now_s, ref_az_el)
    if boresight is None:
        return None
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return None
        return boresight[0], settings.cone_half_angle_deg
    return boresight[0], settings.horizontal_half_angle_deg
