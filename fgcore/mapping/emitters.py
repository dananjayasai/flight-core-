"""Range/AOA (Angle of Arrival) computation for the four emitter kinds
(static/airborne/marine/ship) against the main, user-controlled aircraft.

In-scope for DO-178C purposes (see certification/PSAC.md sec 1.1) - built
from certification/requirements/BASELINE_REQUIREMENTS.md's REQ-EM-*
entries, written before this module (requirements-first, unlike the
reverse-documented session-11 baseline).
"""

import bisect
import math
from dataclasses import dataclass

from fgcore.mapping.geo import (
    angle_diff_deg,
    cross_track_and_along_track_km,
    destination_point_deg,
    haversine_distance_km,
    initial_bearing_deg,
)
from fgcore.mapping.models import MapMarker

_KT_TO_KMH = 1.852
_GRAVITY_MS2 = 9.80665
_FT_TO_M = 0.3048

# Session 62, user ask: "see how sut is giving data i want it to be
# realistic like that for emitters" - SUT's roll/pitch/vertical speed come
# from FlightGear's real flight-dynamics model, so a turn rolls in/out
# smoothly over a couple seconds (limited by real control authority) and
# a climb/descent has a real, gradually-established vertical speed. An
# emitter's bank angle used to SNAP instantly to compute_bank_deg's exact
# value the instant a turn segment started (and back to 0 the instant it
# ended), and altitude/pitch were hardcoded flat with no climb/descent
# concept at all - see step_bank_deg_toward/step_altitude_ft_toward/
# compute_pitch_deg below, which add realistic rate-limited transitions
# on top of the exact values compute_bank_deg/the pattern's own configured
# altitude already establish, without touching the exact lat/lon path
# math at all (bank_deg/altitude_ft/pitch_deg are display+logged values
# only - see compute_bank_deg's own docstring on this same point - so
# ramping them here can't introduce any drift into the actual flown path).
#
# 10 deg/sec is a typical general-aviation/light-fighter standard
# roll-into-a-turn rate (a lazy, comfortable roll-in, not a snap-roll) -
# fast enough that a pattern's own turn is still clearly established
# within 1-3 seconds for a normal 15-45 degree bank, slow enough to
# visibly NOT be instantaneous.
_EMITTER_MAX_ROLL_RATE_DEG_PER_SEC = 10.0

# 1,500 ft/min is a normal, comfortable climb/descent rate for a light
# aircraft in cruise (well under a fighter's much higher climb
# performance, deliberately conservative/generic since this app has no
# per-aircraft performance model to draw a more specific number from).
_EMITTER_CLIMB_RATE_FPS = 1500.0 / 60.0


def compute_range_km(aircraft_lat: float, aircraft_lon: float, emitter_lat: float, emitter_lon: float) -> float:
    """Great-circle range from the aircraft to an emitter, in kilometers -
    a thin wrapper over geo.py's haversine_distance_km, kept as a separate
    named function so callers/call sites read "range to an emitter"
    instead of the generic geo-math name. To generalize this to "range
    between any two emitters" (not just aircraft-to-emitter), just pass
    two emitter positions instead of one aircraft + one emitter - the math
    doesn't care which point is "the aircraft", see
    compute_all_pairs_readings() below.

    Satisfies: REQ-EM-010
    """
    return haversine_distance_km(aircraft_lat, aircraft_lon, emitter_lat, emitter_lon)


def compute_aoa_deg(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_heading_deg: float,
    emitter_lat: float,
    emitter_lon: float,
) -> float:
    """Angle of Arrival (AOA) of an emitter relative to the aircraft's own
    heading/nose - i.e. "if I'm flying this heading right now, how many
    degrees do I need to turn, and which way, to point straight at the
    emitter." Range -180..+180: 0 = dead ahead, positive = the emitter is
    to the right (clockwise from the nose), negative = to the left. Same
    shared shortest-path wraparound formula (geo.angle_diff_deg, session
    25 - factored out after being found live-duplicated three ways) as the
    Navigation panel's heading-error computation and session replay's
    heading interpolation, both in main_window.py - if the underlying
    formula is ever changed, all three follow automatically now instead of
    silently disagreeing on sign convention.

    How it works: first get the true compass bearing FROM the aircraft TO
    the emitter (initial_bearing_deg, 0-360, 0=north) - that's an absolute
    direction, not relative to the aircraft at all yet. angle_diff_deg from
    the aircraft's heading to that bearing turns it into "how far around
    from the nose, going clockwise, the short way" - e.g. bearing 90 (due
    east) from heading 90 (already facing east) = 0 (dead ahead), correct.

    Verified against hand-worked examples before trusting this (re-run
    these by hand if this formula is ever touched): aircraft heading 0
    (north) with an emitter due east -> bearing 90 -> AOA = angle_diff_deg(0, 90)
    = +90 (right), correct. Same aircraft with an emitter due
    west -> bearing 270 -> AOA = angle_diff_deg(0, 270) = -90 (left),
    correct. Aircraft heading 90 (east) with an emitter dead ahead (also
    due east) -> bearing 90 -> AOA = 0, correct.

    Satisfies: REQ-EM-020
    """
    bearing_deg = initial_bearing_deg(aircraft_lat, aircraft_lon, emitter_lat, emitter_lon)
    return angle_diff_deg(aircraft_heading_deg, bearing_deg)


@dataclass(frozen=True)
class EmitterReading:
    marker: MapMarker
    range_km: float
    aoa_deg: float


def compute_emitter_readings(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_heading_deg: float,
    markers: list[MapMarker],
) -> list[EmitterReading]:
    """Range/AOA for every emitter-kind marker in markers, computed fresh
    against the aircraft's current position/heading - non-emitter markers
    (waypoints, destinations, airports) are skipped.

    Satisfies: REQ-EM-030, REQ-EM-040
    """
    readings = []
    for marker in markers:
        if not marker.kind.is_emitter:
            continue
        range_km = compute_range_km(aircraft_lat, aircraft_lon, marker.lat, marker.lon)
        aoa_deg = compute_aoa_deg(aircraft_lat, aircraft_lon, aircraft_heading_deg, marker.lat, marker.lon)
        readings.append(EmitterReading(marker=marker, range_km=range_km, aoa_deg=aoa_deg))
    return readings


@dataclass(frozen=True)
class CrossReading:
    """Range/bearing/AOA between one PAIR of emitters - not involving the
    main aircraft at all (that's EmitterReading above). "AOA from A" only
    means anything if A has a known heading to measure the angle relative
    to - static/marine/ship emitters don't have one (they're stationary
    map markers with no orientation concept), so those come back None
    rather than a fabricated 0. Airborne emitters do have a heading (see
    MainWindow._airborne_emitter_state), same as the main aircraft."""

    marker_a: MapMarker
    marker_b: MapMarker
    range_km: float
    bearing_a_to_b_deg: float  # true compass bearing, 0=north - see initial_bearing_deg
    bearing_b_to_a_deg: float  # the reciprocal direction, B looking back at A
    aoa_from_a_deg: float | None  # None if A's heading isn't known (static/marine/ship)
    aoa_from_b_deg: float | None  # None if B's heading isn't known


def compute_emitter_cross_readings(
    markers: list[MapMarker], airborne_headings: dict[int, float]
) -> list[CrossReading]:
    """Range/bearing/AOA between every unordered PAIR of emitter-kind
    markers (not involving the main aircraft - see compute_emitter_readings
    above for that) - e.g. "how far apart are these two airborne emitters,
    and which way would each need to turn to point at the other." Only
    computed once per pair (A-B, not also B-A as a separate row) since
    both directions' numbers are already in that one row
    (bearing_b_to_a_deg/aoa_from_b_deg are the reverse-direction values).

    airborne_headings maps marker.id -> heading_deg for markers whose
    heading is actually known (only EMITTER_AIRBORNE ones currently - see
    MainWindow._airborne_emitter_state, the only place a heading is
    tracked for a non-aircraft entity). A marker not present in this dict
    (or any non-airborne emitter, which never has an entry) gets None for
    its AOA columns rather than a guessed value.

    Satisfies: REQ-EM-030, REQ-EM-040 (same requirements as
    compute_emitter_readings - this is the same range/AOA computation,
    just generalized to any pair instead of always anchoring on the
    aircraft)
    """
    emitter_markers = [m for m in markers if m.kind.is_emitter and m.id is not None]
    readings = []
    for i, marker_a in enumerate(emitter_markers):
        for marker_b in emitter_markers[i + 1 :]:
            range_km = compute_range_km(marker_a.lat, marker_a.lon, marker_b.lat, marker_b.lon)
            bearing_a_to_b = initial_bearing_deg(marker_a.lat, marker_a.lon, marker_b.lat, marker_b.lon)
            bearing_b_to_a = initial_bearing_deg(marker_b.lat, marker_b.lon, marker_a.lat, marker_a.lon)
            heading_a = airborne_headings.get(marker_a.id)
            heading_b = airborne_headings.get(marker_b.id)
            aoa_from_a = compute_aoa_deg(marker_a.lat, marker_a.lon, heading_a, marker_b.lat, marker_b.lon) if heading_a is not None else None
            aoa_from_b = compute_aoa_deg(marker_b.lat, marker_b.lon, heading_b, marker_a.lat, marker_a.lon) if heading_b is not None else None
            readings.append(CrossReading(
                marker_a=marker_a, marker_b=marker_b, range_km=range_km,
                bearing_a_to_b_deg=bearing_a_to_b, bearing_b_to_a_deg=bearing_b_to_a,
                aoa_from_a_deg=aoa_from_a, aoa_from_b_deg=aoa_from_b,
            ))
    return readings


def advance_airborne_position(
    lat: float, lon: float, heading_deg: float, speed_kt: float, elapsed_sec: float
) -> tuple[float, float]:
    """Dead-reckons an airborne emitter's position forward by elapsed_sec at
    a constant heading/speed - used to actually move an EMITTER_AIRBORNE
    marker between the user's lat/lon/heading/speed edits, rather than only
    jumping when a value is manually changed.

    Satisfies: REQ-EM-050
    """
    distance_km = speed_kt * _KT_TO_KMH * (elapsed_sec / 3600.0)
    return destination_point_deg(lat, lon, heading_deg, distance_km)


# Default distance (km) within which a waypoint counts as "reached" -
# matches the same-purpose threshold main_window.py already uses for the
# main aircraft's own nav-target arrival notification
# (_TARGET_ARRIVAL_THRESHOLD_KM = 1.5), scaled down since airborne emitter
# routes are typically flown at a much smaller/tighter scale (a circle/
# racetrack pattern) than a cross-country nav leg.
DEFAULT_WAYPOINT_ARRIVAL_THRESHOLD_KM = 0.5


def advance_along_route(
    lat: float,
    lon: float,
    waypoints: list[tuple[float, float]],
    current_index: int,
    speed_kt: float,
    elapsed_sec: float,
    arrival_threshold_km: float = DEFAULT_WAYPOINT_ARRIVAL_THRESHOLD_KM,
    repeat: bool = True,
) -> tuple[float, float, float, int, bool]:
    """Advances an airborne emitter one tick along a waypoint route, built
    entirely from the already-verified primitives above rather than new
    low-level geo math: bearing to the current target waypoint
    (initial_bearing_deg), one dead-reckoning step along that bearing
    (advance_airborne_position), then an arrival check
    (haversine_distance_km) against arrival_threshold_km. On arrival,
    advances to the next waypoint - wrapping to 0 if repeat, else holding
    at the last waypoint (further calls are then a no-op position-wise,
    reached_final_waypoint stays True).

    Returns (new_lat, new_lon, new_heading_deg, new_waypoint_index,
    reached_final_waypoint). Empty waypoints list is a no-op: returns the
    input position unchanged with new_waypoint_index=0.

    Satisfies: REQ-EM-060
    """
    if not waypoints:
        return lat, lon, 0.0, 0, False

    current_index = max(0, min(current_index, len(waypoints) - 1))
    target_lat, target_lon = waypoints[current_index]
    heading_deg = initial_bearing_deg(lat, lon, target_lat, target_lon)
    new_lat, new_lon = advance_airborne_position(lat, lon, heading_deg, speed_kt, elapsed_sec)

    if haversine_distance_km(new_lat, new_lon, target_lat, target_lon) > arrival_threshold_km:
        return new_lat, new_lon, heading_deg, current_index, False

    at_final = current_index == len(waypoints) - 1
    if at_final and not repeat:
        return target_lat, target_lon, heading_deg, current_index, True
    return target_lat, target_lon, heading_deg, (current_index + 1) % len(waypoints), False


# ---------------------------------------------------------------------------
# Closed-form flight paths (session 22) - replaces advance_along_route's
# per-tick dead reckoning for anything that flies a defined pattern/route.
#
# Real problems found live with the tick-based approach above: (1) a
# "circle" was actually generate_circle_waypoints's 16-sided polygon flown
# as straight lines between waypoints - each leg genuinely IS dead straight,
# and with a default-sized circle and default speed that first straight leg
# takes long enough to read as "it's not curving at all" rather than "it's
# one facet of a many-sided polygon" (user report: "i clicked on circle
# option its going straight"); (2) position only ever updated once a second
# (_AIRBORNE_EMITTER_TICK_INTERVAL_MS), which on both the 2D map and
# (worse) in FlightGear's own 3D view reads as a discrete jump/teleport
# every second rather than continuous motion (user report: "going like a
# slideshow", "should act like a real aircraft").
#
# Segment/position_at_elapsed_time below fix both at once: a flight path is
# a start position/heading plus an ordered list of Segments (a straight run
# at constant heading, or a constant-radius/constant-turn-rate arc - a real
# turn, not a polygon corner), and position_at_elapsed_time evaluates the
# EXACT position/heading at any elapsed time directly from that fixed
# definition - not accumulated tick by tick, so a repeating pattern can loop
# for hours with no drift, and can be evaluated as often as useful (every
# GUI repaint, every FlightGear frame) since each evaluation is independent
# and exact. flightcore_emitters.nas evaluates this same math on the
# FlightGear side every rendered frame (~69fps typical) instead of only
# ever seeing whatever position FlightCore last pushed over telnet once a
# second - see that file's own header comment.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Segment:
    """One leg of a flight path - either a straight run at a constant
    heading, or a constant-radius turn (arc) flown at a constant turn rate.
    heading_deg means "the heading flown" for a straight segment, or "the
    heading at the moment the turn begins" for an arc. turn_deg (arc only)
    is signed: positive turns right/clockwise (heading increases),
    negative turns left/counter-clockwise (heading decreases); its
    magnitude is how many degrees of heading change the turn covers (180
    for a semicircle, 360 for a full circle)."""

    kind: str  # "straight" or "arc"
    heading_deg: float
    distance_km: float = 0.0  # straight only
    radius_km: float = 0.0  # arc only
    turn_deg: float = 0.0  # arc only


def segment_length_km(segment: Segment) -> float:
    """A straight leg's own distance_km, or an arc's arc length (radius *
    angle-in-radians) - the speed-independent "how long is this segment"
    both segment_duration_sec (divides by speed for timing) and
    project_onto_path_km (pure geometry, no speed involved at all) build
    on, factored out so the two can't independently drift on the same arc-
    length formula."""
    if segment.kind == "straight":
        return segment.distance_km
    return segment.radius_km * abs(math.radians(segment.turn_deg))


def segment_duration_sec(segment: Segment, speed_kt: float) -> float:
    """How long segment takes to fly at speed_kt, in seconds. speed_kt <= 0
    returns +inf (nothing to divide by, and "never finishes" is the
    correct answer for a stopped emitter anyway - see
    position_at_elapsed_time's own speed_kt <= 0 short-circuit)."""
    if speed_kt <= 0:
        return float("inf")
    speed_kmh = speed_kt * _KT_TO_KMH
    return segment_length_km(segment) / speed_kmh * 3600.0


@dataclass(frozen=True)
class PatternCycleStatus:
    """Live pattern-timing/cycle-count info (session 54, user ask: "add
    accurate pattern timing for both airborne emitters and SUT... Cycle:
    4, Status: RUNNING, Elapsed: 00:47.32, Last Duration: 01:45.46,
    Completed Cycles: 3... when a repeating pattern starts another cycle,
    do not hide the timing information"). Deliberately a pure function of
    already-tracked state (laps_completed, path_progress_km,
    total_path_length_km, speed_kt) rather than new persisted timer state
    of its own - both the SUT (MainWindow._sut_pattern's existing
    laps_completed, session 51) and an airborne emitter (derived fresh
    every tick from its own exact elapsed-time evaluation - see
    pattern_cycle_status's own docstring) already have everything this
    needs, so there's no second "when did this cycle start" clock to drift
    out of sync with the path-following logic that already exists.

    cycle_number: 1-based - the very first pass is "Cycle 1", not 0.
    completed_cycles: laps_completed itself, unchanged (0 until the first
    full lap actually finishes).
    elapsed_in_cycle_sec: time flown so far in the CURRENT (still in
    progress) cycle - resets to ~0 the instant a new cycle begins, per the
    user's own "reset the current-cycle timer while preserving the
    previous cycle's duration" ask.
    cycle_duration_sec: how long one full lap takes at speed_kt - None for
    a stopped pattern (speed_kt <= 0, nothing to divide by) or a
    non-repeating one that hasn't finished its single pass yet.
    last_cycle_duration_sec: cycle_duration_sec once at least one cycle
    has completed, else None ("Last Duration" has no real value yet, not
    a fabricated 0:00) - since every cycle of an exact closed-form path
    flown at a constant speed takes the identical duration, this doesn't
    need its own separate "remember the previous cycle's actual timing"
    state either.
    repeating: echoes the pattern's own repeat flag, so a display can show
    "Cycle 1 (single pass)" instead of implying more cycles are coming."""

    cycle_number: int
    completed_cycles: int
    elapsed_in_cycle_sec: float
    cycle_duration_sec: float | None
    last_cycle_duration_sec: float | None
    repeating: bool


def pattern_cycle_status(
    laps_completed: int, path_progress_km: float, total_path_length_km: float, speed_kt: float, repeat: bool
) -> PatternCycleStatus:
    """See PatternCycleStatus's own docstring for the fields and why this
    needs no new persisted state. total_path_length_km <= 0 (a
    zero-length/degenerate path - shouldn't normally happen, but a
    negative-dimension pattern config could produce one) or speed_kt <= 0
    (stopped) both return a "nothing timed yet" status rather than
    dividing by zero."""
    if speed_kt <= 0 or total_path_length_km <= 0:
        return PatternCycleStatus(
            cycle_number=laps_completed + 1, completed_cycles=laps_completed,
            elapsed_in_cycle_sec=0.0, cycle_duration_sec=None, last_cycle_duration_sec=None, repeating=repeat,
        )
    speed_kmh = speed_kt * _KT_TO_KMH
    cycle_duration_sec = total_path_length_km / speed_kmh * 3600.0
    elapsed_in_cycle_sec = path_progress_km / speed_kmh * 3600.0
    return PatternCycleStatus(
        cycle_number=laps_completed + 1,
        completed_cycles=laps_completed,
        elapsed_in_cycle_sec=elapsed_in_cycle_sec,
        cycle_duration_sec=cycle_duration_sec,
        last_cycle_duration_sec=cycle_duration_sec if laps_completed > 0 else None,
        repeating=repeat,
    )


def format_cycle_duration(seconds: float | None) -> str:
    """mm:ss.cc (matches the user's own example format, "00:47.32") - "--"
    for None (nothing timed yet)."""
    if seconds is None:
        return "--"
    minutes, remainder = divmod(max(0.0, seconds), 60.0)
    return f"{int(minutes):02d}:{remainder:05.2f}"


def compute_bank_deg(segment: Segment | None, speed_kt: float) -> float:
    """Coordinated-turn bank angle a real aircraft would need to hold to
    fly segment's own turn radius at speed_kt - straight segments, a
    stopped emitter (speed_kt <= 0), or a manually-driven emitter with no
    segment at all (segment=None) are always level (0.0). Signed: a
    positive (right/clockwise) segment.turn_deg gives a positive (right)
    bank, negative gives a left bank - the same sign convention Segment.
    turn_deg itself already uses.

    tan(bank) = v^2 / (g * r) is the standard coordinated-turn relation
    (the net lift vector's horizontal component supplies exactly the
    centripetal acceleration the turn radius/speed require, its vertical
    component still supports weight) - used here purely so an airborne
    emitter LOOKS like it's actually banking into the curve it's flying
    instead of sliding around it flat (session 33, user ask: the emitter
    "should be like real aircraft what it does how it turns... roll,
    pitch"). Not a certified/traced calculation (see this module's own
    DO-178C scope note above) - a visual/telemetry-display aid, nothing
    else in this app depends on it for correctness."""
    if segment is None or segment.kind != "arc" or speed_kt <= 0 or segment.radius_km <= 0:
        return 0.0
    speed_ms = speed_kt * _KT_TO_KMH * 1000.0 / 3600.0
    radius_m = segment.radius_km * 1000.0
    bank_deg = math.degrees(math.atan((speed_ms**2) / (_GRAVITY_MS2 * radius_m)))
    return bank_deg if segment.turn_deg >= 0 else -bank_deg


def step_bank_deg_toward(current_bank_deg: float, target_bank_deg: float, dt_sec: float) -> float:
    """Session 62 - moves current_bank_deg toward target_bank_deg by at
    most _EMITTER_MAX_ROLL_RATE_DEG_PER_SEC * dt_sec, instead of snapping
    straight to it - the roll-rate-limited realism compute_bank_deg's own
    docstring didn't have (it returns the exact TARGET bank for the
    current segment, with no notion of "how long it takes to get there").
    Called every tick with whatever compute_bank_deg (or 0.0 for a
    straight/manual leg) returns as target_bank_deg, so both rolling INTO
    a turn and rolling back OUT of one ease at the same realistic rate -
    a real aircraft's control authority doesn't care which direction it's
    rolling. dt_sec <= 0 (a stalled clock, or the very first call) is a
    no-op, same principle position_at_elapsed_time's own span > 0 guard
    uses elsewhere in this module."""
    if dt_sec <= 0:
        return current_bank_deg
    max_step_deg = _EMITTER_MAX_ROLL_RATE_DEG_PER_SEC * dt_sec
    diff_deg = target_bank_deg - current_bank_deg
    return current_bank_deg + max(-max_step_deg, min(max_step_deg, diff_deg))


def step_altitude_ft_toward(
    current_altitude_ft: float, target_altitude_ft: float, dt_sec: float
) -> tuple[float, float]:
    """Session 62 - moves current_altitude_ft toward target_altitude_ft
    at a bounded, realistic climb/descent rate (_EMITTER_CLIMB_RATE_FPS)
    instead of a manual altitude edit or a new target snapping instantly
    to the new value the way it always used to. Returns (new_altitude_ft,
    vertical_speed_fps) - vertical_speed_fps is the ACTUAL rate used this
    tick (0.0 once/if target is reached, not the nominal climb rate
    forever), so it directly feeds compute_pitch_deg below and can be
    logged/displayed as a genuine value rather than always 0. dt_sec <= 0
    is a no-op (see step_bank_deg_toward's own comment for why)."""
    if dt_sec <= 0:
        return current_altitude_ft, 0.0
    diff_ft = target_altitude_ft - current_altitude_ft
    max_step_ft = _EMITTER_CLIMB_RATE_FPS * dt_sec
    if abs(diff_ft) <= max_step_ft:
        return target_altitude_ft, diff_ft / dt_sec
    step_ft = max_step_ft if diff_ft > 0 else -max_step_ft
    return current_altitude_ft + step_ft, step_ft / dt_sec


def compute_pitch_deg(vertical_speed_fps: float, speed_kt: float) -> float:
    """Session 62 - derives a real pitch angle from an emitter's actual
    climb/descent rate and groundspeed, replacing the "always exactly
    0.0" placeholder this app used everywhere emitter pitch was needed
    (this app has no separate airspeed-vs-groundspeed/wind model for
    emitters, so groundspeed doubles as the horizontal-speed term here,
    same simplification compute_bank_deg already makes for turn speed).
    Geometrically the pitch angle of the velocity vector above/below the
    horizontal: atan2(vertical component, horizontal component) - the
    same relationship a real aircraft's flight-path angle has to its
    climb rate and groundspeed. Returns 0.0 for a stopped emitter
    (speed_kt <= 0) - "climbing" while not moving horizontally at all
    isn't a real aircraft's pitch angle, it's a stationary object being
    manually repositioned, which is what a speed_kt<=0 emitter already
    is elsewhere in this module."""
    if speed_kt <= 0:
        return 0.0
    horizontal_speed_fps = speed_kt * _KT_TO_KMH * 1000.0 / 3600.0 / _FT_TO_M
    return math.degrees(math.atan2(vertical_speed_fps, horizontal_speed_fps))


def bank_to_turn_radius_km(bank_deg: float, speed_kt: float) -> float | None:
    """Inverse of compute_bank_deg's coordinated-turn relation - r = v^2 /
    (g * tan(bank)) - for display purposes (session 33): showing a live
    "turn radius ~X km" reading next to a bank angle is more concretely
    meaningful than the angle alone. None for level flight (bank ~0, no
    turn radius - not "an infinite circle") or a stopped emitter."""
    if abs(bank_deg) < 0.05 or speed_kt <= 0:
        return None
    speed_ms = speed_kt * _KT_TO_KMH * 1000.0 / 3600.0
    radius_m = (speed_ms**2) / (_GRAVITY_MS2 * math.tan(math.radians(abs(bank_deg))))
    return radius_m / 1000.0


# A conservative "hard but sane" bank limit for the feasibility check below
# - most GA/light aircraft and ordinary coordinated turns stay well under
# this; a real pilot/autopilot COULD bank steeper still, but this is meant
# to flag "this pattern is unrealistically tight for this speed", not to
# be the actual last word on what any specific aircraft can do.
_MAX_REASONABLE_BANK_DEG = 60.0


def min_achievable_turn_radius_km(speed_kt: float, max_bank_deg: float = _MAX_REASONABLE_BANK_DEG) -> float:
    """Inverse of bank_to_turn_radius_km, evaluated AT max_bank_deg - "the
    tightest circle a coordinated turn can achieve at speed_kt without
    exceeding max_bank_deg of bank." Session 40, user ask: "if its set
    small it should be able to its minimum like how a real flight would" -
    used to warn (not silently fail) when a configured pattern's own turn
    radius is tighter than this: a real aircraft asked to turn tighter
    than it physically can will fly the tightest circle IT can manage
    instead (which is exactly what the pursuit-guidance fix already
    degrades to gracefully - see fgcore/gui/main_window.py's
    _update_sut_pattern_guidance docstring), not silently succeed at an
    impossible geometry - this just makes that constraint visible ahead of
    time instead of only showing up as "why doesn't it match the shape
    exactly" after the fact. speed_kt <= 0 returns 0.0 (no meaningful
    minimum for a stopped aircraft - nothing to warn about yet)."""
    if speed_kt <= 0:
        return 0.0
    speed_ms = speed_kt * _KT_TO_KMH * 1000.0 / 3600.0
    radius_m = (speed_ms**2) / (_GRAVITY_MS2 * math.tan(math.radians(max_bank_deg)))
    return radius_m / 1000.0


def _arc_position(
    lat: float, lon: float, start_heading_deg: float, radius_km: float, angle_flown_deg: float
) -> tuple[float, float, float]:
    """Closed-form position/heading after flying angle_flown_deg (signed,
    see Segment's own docstring) around a constant-radius turn that began
    at (lat, lon) heading start_heading_deg. Built entirely from
    destination_point_deg (find the turn's center point, 90 degrees to the
    side being turned toward and radius_km away, then walk radius_km
    around that center) rather than new trigonometry from scratch, so it
    inherits that function's own already-verified accuracy. Evaluating
    this directly with a large angle_flown_deg is exactly as accurate as
    many smaller calls chained together would be - there's no
    accumulation step to drift.

    Worked example (used to catch a sign error before trusting this - see
    test_queue_coalescing.py-style verification, re-run this by hand if
    the formula is ever touched): starting at (0,0) heading 90 (east) in a
    clockwise turn of radius R - the turn center is 90 degrees clockwise
    of heading 90, i.e. bearing 180 (south) from the start, distance R.
    After a full 360 degree turn, angle_flown_deg=360 must land back on
    the exact start point with heading 90 again - sin/cos of a full turn
    are identities, so this holds for any R by construction, not just
    checked numerically for one case."""
    sign = 1.0 if angle_flown_deg >= 0 else -1.0
    center_lat, center_lon = destination_point_deg(lat, lon, (start_heading_deg + 90 * sign) % 360, radius_km)
    bearing_center_to_start = (start_heading_deg + 90 * sign + 180) % 360
    bearing_now = (bearing_center_to_start + angle_flown_deg) % 360
    new_lat, new_lon = destination_point_deg(center_lat, center_lon, bearing_now, radius_km)
    new_heading = (start_heading_deg + angle_flown_deg) % 360
    return new_lat, new_lon, new_heading


def _segment_end_state(
    lat: float, lon: float, heading_deg: float, segment: Segment
) -> tuple[float, float, float]:
    """Position/heading at the very end of segment, given it started at
    (lat, lon, heading_deg) - heading_deg is only actually used for an arc
    segment (its own heading_deg field is authoritative for a straight
    segment, in case the two ever disagree); ignored either way in favor
    of segment.heading_deg since a path's segments are always built
    consistently end-to-end by the *_flight_path generators below."""
    if segment.kind == "straight":
        end_lat, end_lon = destination_point_deg(lat, lon, segment.heading_deg, segment.distance_km)
        return end_lat, end_lon, segment.heading_deg
    return _arc_position(lat, lon, segment.heading_deg, segment.radius_km, segment.turn_deg)


def position_at_elapsed_time(
    start_lat: float,
    start_lon: float,
    start_heading_deg: float,
    segments: list[Segment],
    speed_kt: float,
    elapsed_sec: float,
    repeat: bool,
) -> tuple[float, float, float, int, bool]:
    """The exact position/heading of a flight path defined by (start_lat,
    start_lon, start_heading_deg, segments), flown at a constant speed_kt,
    evaluated directly at elapsed_sec since the path started - not
    accumulated tick by tick (see this section's own header comment for
    why that matters).

    Returns (lat, lon, heading_deg, segment_index, finished). finished is
    True only once a non-repeating path has flown its very last segment in
    full - holds at that final position/heading forever after. An empty
    segments list, or speed_kt <= 0, is a no-op: returns the start
    position/heading unchanged with segment_index=0.

    Satisfies: REQ-EM-060 (elapsed-time evaluation - replaces
    advance_along_route for anything that flies a defined route/pattern)
    """
    if not segments or speed_kt <= 0:
        return start_lat, start_lon, start_heading_deg, 0, False

    durations = [segment_duration_sec(s, speed_kt) for s in segments]
    total_duration = sum(durations)

    if repeat:
        elapsed_sec = elapsed_sec % total_duration if total_duration > 0 else 0.0
    elif elapsed_sec >= total_duration:
        lat, lon, heading = start_lat, start_lon, start_heading_deg
        for segment in segments:
            lat, lon, heading = _segment_end_state(lat, lon, heading, segment)
        return lat, lon, heading, len(segments) - 1, True

    lat, lon, heading = start_lat, start_lon, start_heading_deg
    remaining = elapsed_sec
    for index, (segment, duration) in enumerate(zip(segments, durations)):
        if remaining < duration:
            frac = remaining / duration if duration > 0 else 0.0
            if segment.kind == "straight":
                partial_lat, partial_lon = destination_point_deg(lat, lon, segment.heading_deg, segment.distance_km * frac)
                return partial_lat, partial_lon, segment.heading_deg, index, False
            partial_lat, partial_lon, partial_heading = _arc_position(
                lat, lon, segment.heading_deg, segment.radius_km, segment.turn_deg * frac
            )
            return partial_lat, partial_lon, partial_heading, index, False
        lat, lon, heading = _segment_end_state(lat, lon, heading, segment)
        remaining -= duration
    # Only reachable if every segment had zero duration (e.g. all
    # zero-length) - fall back to the path's own start rather than raising.
    return start_lat, start_lon, start_heading_deg, 0, False


def _arc_center_km(lat0: float, lon0: float, segment: Segment) -> tuple[float, float, float]:
    """(center_lat, center_lon, sign) of the constant-radius turn segment
    starts at (lat0, lon0) - the same center-point/sign geometry
    _arc_position, _closest_point_on_arc_km, and tangent_intercept_point_km
    all need, factored out once so none of them can independently disagree
    on the turn's own center or rotational sign convention."""
    sign = 1.0 if segment.turn_deg >= 0 else -1.0
    center_lat, center_lon = destination_point_deg(lat0, lon0, (segment.heading_deg + 90 * sign) % 360, segment.radius_km)
    return center_lat, center_lon, sign


def _closest_point_on_arc_km(
    lat0: float, lon0: float, segment: Segment, lat: float, lon: float
) -> tuple[float, float]:
    """Companion to cross_track_and_along_track_km for an ARC segment (that
    function only handles straight great-circle legs) - returns
    (perpendicular_distance_km, arc_length_km) of the point on segment
    (which starts at (lat0, lon0)) closest to (lat, lon): the perpendicular
    distance is how far (lat, lon) is from the constant-radius arc itself
    (not from its center), and arc_length_km is clamped to the segment's
    own [0, its own length] extent, same clamping principle
    project_onto_path_km's straight-segment case uses.

    Built from the exact same center-point/bearing-from-center geometry
    _arc_position already uses (so this can't disagree with it on sign
    convention) - the closest point on a circle to any external point is
    simply the point on that circle at the SAME bearing from the center."""
    center_lat, center_lon, sign = _arc_center_km(lat0, lon0, segment)
    dist_to_center_km = haversine_distance_km(lat, lon, center_lat, center_lon)
    bearing_center_to_point = initial_bearing_deg(center_lat, center_lon, lat, lon)
    bearing_center_to_start = (segment.heading_deg + 90 * sign + 180) % 360
    # "how far around, in the direction of travel" the point's own bearing
    # from center is from the segment's start bearing - same relationship
    # _arc_position's own bearing_now = bearing_center_to_start +
    # angle_flown_deg formula defines, solved for angle_flown_deg instead
    # of bearing_now.
    raw_angle_deg = (bearing_center_to_point - bearing_center_to_start) % 360.0
    if sign < 0:
        raw_angle_deg = (360.0 - raw_angle_deg) % 360.0
    turn_extent_deg = abs(segment.turn_deg)
    # A full loop (circle/figure-8, turn_extent==360) has no "before
    # start"/"past end" gap at all - every raw_angle_deg is already a
    # genuine position on the arc, so no clamping is needed or correct
    # there. A partial arc (racetrack's 180-degree turns) does have such a
    # gap; clamping to whichever end raw_angle_deg is closer to is a
    # disclosed approximation right at the turn's own boundary (a point
    # exactly opposite the arc, over 90 degrees automatically), not a
    # position an autopilot would ever actually be lined up near.
    #
    # Session 61 REAL BUG found by review: this used to be plain
    # min(raw_angle_deg, turn_extent_deg) - which only ever clamps toward
    # the END of the arc whenever raw_angle_deg > turn_extent_deg, even
    # when raw_angle_deg is actually much closer to the START by wrapping
    # the other way around the circle. Concretely: a 180-degree turn with
    # a point at raw_angle_deg=350 (only 10 degrees "before" the arc's own
    # start, the short way around) used to clamp to angle_from_start_deg
    # =180 (the far END of the turn) instead of ~0 (its actual near
    # START) - an error of the entire turn's own arc length. This directly
    # corrupts project_onto_path_km/project_onto_path_tracked_km's
    # progress and cross-track distance for a racetrack's two 180-degree
    # turns (a circle/figure-8 loop is unaffected - turn_extent_deg is
    # already 360 there, skipping this branch entirely) - a strong
    # candidate for the previously-unreproduced "racetrack pattern...
    # locks at one turn" report (commit d213ce83).
    if turn_extent_deg >= 360.0:
        angle_from_start_deg = raw_angle_deg
    elif raw_angle_deg <= turn_extent_deg:
        angle_from_start_deg = raw_angle_deg  # genuinely within the arc's own span
    else:
        # In the gap outside the arc - clamp to whichever end is nearer,
        # measured the short way around the circle in each direction.
        dist_to_end_deg = raw_angle_deg - turn_extent_deg
        dist_to_start_deg = 360.0 - raw_angle_deg
        angle_from_start_deg = turn_extent_deg if dist_to_end_deg <= dist_to_start_deg else 0.0
    perp_distance_km = abs(dist_to_center_km - segment.radius_km)
    arc_length_km = segment.radius_km * math.radians(angle_from_start_deg)
    return perp_distance_km, arc_length_km


def tangent_intercept_point_km(
    lat: float, lon: float, lat0: float, lon0: float, segment: Segment
) -> tuple[float, float] | None:
    """The point on a FULL-LOOP arc segment's own circle (segment.turn_deg
    magnitude >= 360 - a circle, or one loop of a figure-8) where a
    straight line from (lat, lon) is TANGENT to it, chosen specifically so
    that continuing past that point in the segment's own rotational
    direction (segment.turn_deg's sign) needs no further heading change at
    all right at the moment of joining - the textbook-smoothest possible
    way to join a circular path from outside it (the same "straight-then-
    curve" construction real holding-pattern entry procedures and robotic
    path planning both use, and for the same reason: the OTHER tangent
    point would need an abrupt extra turn immediately after arriving).

    Returns None when it doesn't apply - not a full loop (a racetrack's
    180-degree turn has a "before start"/"past end" boundary a tangent
    point could easily fall the wrong side of; the existing nearest-point/
    lookahead pursuit already handles a partial arc's entry reasonably,
    see this function's own caller), or (lat, lon) is already inside/on
    the circle (no tangent line exists - nothing to intercept, already
    time to just track normally).

    Session 46 follow-up, user ask: "make the transition when getting
    into a pattern smoooth it should know and be ready when it gets in
    the pattern... how would u do it". Closed-loop simulation showed the
    existing nearest-point+lookahead pursuit, while itself smooth and non-
    oscillating (session 46 already fixed actual hunting), can still need
    an unnecessarily large initial turn when starting far from the curve -
    purely because its aim point is always "wherever (lat, lon) currently
    projects onto the circle", which bears no relationship to a GOOD
    intercept geometry at all. Aiming at the true tangent point instead
    means the very FIRST commanded heading already anticipates the curve
    ahead, rather than only correcting into it once nearly on top of it.

    Geometry: in the right triangle formed by the aircraft, the circle's
    center, and a tangent point (the tangent line is perpendicular to the
    radius at the point of tangency, so the right angle is AT the tangent
    point), the angle at the center between "bearing to aircraft" and
    "bearing to tangent point" is acos(radius / distance-to-center) - two
    solutions (the two tangent points, symmetric across the center-to-
    aircraft line). Whichever one is picked, computes BOTH and keeps
    whichever needs the LESS additional heading change immediately after
    arrival (comparing the straight-line approach bearing against the
    curve's own direction of travel at that exact point) - self-verifying
    by construction rather than trusting a hand-derived sign convention
    for which of the two candidates is "the right one": a true tangent
    point needs ~0 degrees of correction on arrival, the other one needs
    close to 180."""
    if segment.kind != "arc" or segment.radius_km <= 0 or abs(segment.turn_deg) < 360.0:
        return None
    center_lat, center_lon, sign = _arc_center_km(lat0, lon0, segment)
    dist_to_center_km = haversine_distance_km(lat, lon, center_lat, center_lon)
    if dist_to_center_km <= segment.radius_km:
        return None
    half_angle_deg = math.degrees(math.acos(segment.radius_km / dist_to_center_km))
    bearing_center_to_aircraft = initial_bearing_deg(center_lat, center_lon, lat, lon)
    best_point = None
    best_diff_deg = None
    for candidate_bearing in (
        (bearing_center_to_aircraft + half_angle_deg) % 360.0,
        (bearing_center_to_aircraft - half_angle_deg) % 360.0,
    ):
        candidate_lat, candidate_lon = destination_point_deg(center_lat, center_lon, candidate_bearing, segment.radius_km)
        # Direction of travel AT this point, moving in the segment's own
        # rotational sense - _arc_center_km's own "center is 90*sign to
        # the side of the direction of travel" relationship, solved for
        # direction of travel given the point's own bearing from center
        # instead of the other way around.
        path_heading_at_point = (candidate_bearing - 180.0 - 90.0 * sign) % 360.0
        straight_line_bearing = initial_bearing_deg(lat, lon, candidate_lat, candidate_lon)
        diff_deg = abs(angle_diff_deg(straight_line_bearing, path_heading_at_point))
        if best_diff_deg is None or diff_deg < best_diff_deg:
            best_diff_deg = diff_deg
            best_point = (candidate_lat, candidate_lon)
    return best_point


def nearest_full_loop_tangent_km(
    lat: float, lon: float, start_lat: float, start_lon: float, start_heading_deg: float, segments: list[Segment]
) -> tuple[float, float] | None:
    """Walks segments (the same start-point accumulation project_onto_
    path_km/position_at_elapsed_time already do) looking for whichever
    FULL-LOOP arc segment (a circle, or one loop of a figure-8 - see
    tangent_intercept_point_km's own scope note for why a racetrack's
    partial arcs don't qualify) (lat, lon) is currently closest to
    entering, and returns its tangent intercept point - or None if no such
    segment applies at all (a racetrack/custom route) or (lat, lon) is
    already inside every full-loop arc present (nothing left to intercept,
    ordinary nearest-point/lookahead pursuit already handles that
    correctly).

    "Closest to entering" is measured by GAP (distance to that loop's own
    center, minus its own radius) rather than raw distance to center, so a
    figure-8's two differently-radiused loops are compared on equal
    footing."""
    lat0, lon0 = start_lat, start_lon
    best_gap_km = float("inf")
    best_point = None
    for segment in segments:
        if segment.kind == "arc" and abs(segment.turn_deg) >= 360.0 and segment.radius_km > 0:
            center_lat, center_lon, _sign = _arc_center_km(lat0, lon0, segment)
            gap_km = haversine_distance_km(lat, lon, center_lat, center_lon) - segment.radius_km
            if 0.0 < gap_km < best_gap_km:
                candidate = tangent_intercept_point_km(lat, lon, lat0, lon0, segment)
                if candidate is not None:
                    best_gap_km = gap_km
                    best_point = candidate
        lat0, lon0, _heading0 = _segment_end_state(lat0, lon0, 0.0, segment)
    return best_point


def project_onto_path_km(
    lat: float, lon: float, start_lat: float, start_lon: float, start_heading_deg: float, segments: list[Segment]
) -> tuple[float, float]:
    """Returns (progress_km, cross_track_km): progress_km is the arc-length
    distance along segments (starting at (start_lat, start_lon,
    start_heading_deg)) of the point on the path CLOSEST to (lat, lon) -
    i.e. answers "given where the aircraft actually is right now, how far
    along the INTENDED curve has it really progressed", as opposed to raw
    cumulative distance flown (which conflates genuine along-path progress
    with sideways drift off the curve); cross_track_km is how far off that
    true curve (lat, lon) actually is - a genuinely useful "how well is
    this being tracked" figure in its own right, not just an intermediate
    of the progress calculation. Checks every segment's own closest point
    independently and keeps whichever is nearest overall - correct for any
    segment count, though the three preset patterns this exists for
    (circle/racetrack/figure-8) only ever need one segment considered at a
    time in practice, since each of their segments is either a single full
    loop or one straight leg with no ambiguity against its neighbors.

    Session 37, real bug found via closed-loop simulation (not live
    FlightGear - see fgcore/gui/main_window.py's
    _update_sut_pattern_guidance docstring): pursuit guidance driven purely
    off raw distance_flown_km (no position feedback at all) measurably
    converges onto a SMALLER-radius circle than the one actually
    configured - classic "pure pursuit cuts the corner" behavior. Feeding
    THIS function's progress_km into the guidance loop instead closes that
    feedback gap: if the aircraft drifts inside the curve, its projected
    progress advances slower than raw distance flown would suggest (since
    a lot of that raw motion is sideways, not along-track), which correctly
    widens the commanded lookahead point back toward the true curve instead
    of reinforcing the cut."""
    lat0, lon0, heading0 = start_lat, start_lon, start_heading_deg
    cumulative_km = 0.0
    best_perp_km = float("inf")
    best_progress_km = 0.0
    for segment in segments:
        seg_len_km = segment_length_km(segment)
        perp_km, clamped_along_km = _closest_point_on_segment_km(lat0, lon0, segment, lat, lon)
        if perp_km < best_perp_km:
            best_perp_km = perp_km
            best_progress_km = cumulative_km + clamped_along_km
        cumulative_km += seg_len_km
        lat0, lon0, heading0 = _segment_end_state(lat0, lon0, heading0, segment)
    return best_progress_km, best_perp_km


def _closest_point_on_segment_km(
    lat0: float, lon0: float, segment: Segment, lat: float, lon: float
) -> tuple[float, float]:
    """Shared per-segment "closest point" logic for BOTH straight and arc
    segments, factored out of project_onto_path_km so
    project_onto_path_tracked_km (session 51) can reuse the exact same
    per-segment geometry without duplicating it - returns
    (perpendicular_distance_km, along_segment_km), the latter clamped to
    the segment's own [0, its own length] extent."""
    seg_len_km = segment_length_km(segment)
    if segment.kind == "straight":
        cross_km, along_km = cross_track_and_along_track_km(lat0, lon0, segment.heading_deg, lat, lon)
        clamped_along_km = max(0.0, min(seg_len_km, along_km))
        perp_km = abs(cross_km)
        if clamped_along_km != along_km:
            # Beyond the segment's own extent, the along/cross-track
            # decomposition describes distance to the infinite line, not
            # to the (finite) segment - re-measure directly against the
            # clamped endpoint instead.
            clamp_lat, clamp_lon = destination_point_deg(lat0, lon0, segment.heading_deg, clamped_along_km)
            perp_km = haversine_distance_km(lat, lon, clamp_lat, clamp_lon)
        return perp_km, clamped_along_km
    return _closest_point_on_arc_km(lat0, lon0, segment, lat, lon)


# How close along_km has to sit to a BOUNDED segment's own full length to
# count as "clamped at the end" (see project_onto_path_tracked_km's own
# docstring) - tiny relative to any realistic segment length, so it can
# only ever match a genuine clamp (which lands EXACTLY at the boundary,
# not merely close to it), never a full loop still legitimately
# progressing around at, say, 99.9% of its own length.
_SEGMENT_CLAMP_EPSILON_KM = 0.001


def project_onto_path_tracked_km(
    lat: float,
    lon: float,
    start_lat: float,
    start_lon: float,
    start_heading_deg: float,
    segments: list[Segment],
    current_segment_index: int,
    last_along_segment_km: float,
) -> tuple[float, float, int, float]:
    """Session 51, real live bug found from a user report ("figure 8 has
    issues... almost did 8 but next half it circled around") and confirmed
    via closed-loop simulation: project_onto_path_km's plain "check every
    segment, keep whichever is globally nearest" search works fine for a
    circle (only one segment, nothing to confuse it with) or a racetrack
    (whose arcs are PARTIAL 180-degree turns with a real "before start"/
    "past end" boundary - see _closest_point_on_arc_km's own clamping
    comment), but breaks down for a figure-8: its two loops are both FULL
    360-degree arcs sharing one tangent crossing point, and a full loop has
    no "past the end" region at all (every angle in [0, 360) is a valid
    position on it) - so once the aircraft reaches that crossing point
    (having just finished loop 1), it is still, geometrically, sitting
    essentially ON loop 1's own circle too (the two circles touch there),
    and the plain nearest-point search keeps re-attributing its position
    to loop 1, measuring progress as wrapping back to loop 1's own START
    instead of ever recognizing "this position is now the START of loop
    2". Confirmed directly via simulation: progress climbed to ~31km (loop
    1's own ~31.4km length) then reset to ~0km, forever, on every single
    lap - loop 2 was never reached even once in a long simulated flight.

    FIRST fix attempt caught wrong by simulation before shipping: comparing
    perpendicular distance to the current vs. next segment (advancing once
    the next one is closer by a real margin) sounds reasonable, but is
    fundamentally unreliable right at a tangent point - a real aircraft's
    ordinary pursuit-tracking "cuts the corner" slightly (the same known,
    already-accepted residual bias other sessions have documented), which
    consistently favors whichever circle it's currently flying even as it
    approaches the crossing, since the bias pulls it toward that circle's
    OWN side of the shared tangent line - the perpendicular-distance gap
    shrinks smoothly toward zero right at the crossing but empirically
    never actually flips sign. Confirmed directly: simulated logging of
    both distances all the way to the crossing point showed loop 1 staying
    marginally closer than loop 2 for the entire approach, by design of
    the bias, not by chance.

    Fixed properly by not comparing DIFFERENT segments' geometry against
    each other at all - instead tracks how far along the CURRENT segment
    the aircraft is (last_along_segment_km, carried in from the previous
    tick) and detects that SEGMENT's own completion the exact same way the
    existing whole-path lap-completion logic already does (a large
    backward jump in progress = wrapped) - just scoped to one segment
    instead of the whole path. This works because every segment in every
    one of these preset patterns (circle/racetrack/figure-8) is visited
    exactly once per lap by construction - a wrap of the CURRENT segment's
    own progress always means "move on to the next segment in the
    sequence", exactly how a real flight computer advances through a
    route's legs one at a time rather than re-deriving "which leg" from
    position alone every tick.

    Returns (progress_km, cross_track_km, next_segment_index, next_along_
    segment_km) - the last two are what the CALLER passes back in as
    current_segment_index/last_along_segment_km on the following tick (the
    whole point of this being "tracked" rather than stateless); progress_km
    is the true along-the-ENTIRE-path distance (previous segments' full
    lengths, in path order, plus how far into the now-current segment).
    Falls back to segment 0 if segments is empty (defensive only - the
    pattern dict this feeds is always built with a valid initial state).

    Known minor residual, disclosed rather than hidden: a full-loop-to-
    full-loop transition (figure-8 only) lands the re-measured along_km
    exactly at the 0/360-degree seam, and ordinary floating-point noise in
    the aircraft's real (not-exactly-on-the-crossing-point) position can
    occasionally put that re-measurement on either side of the seam - seen
    once in an extended (multiple-lap) simulation as a single tick briefly
    re-reading the just-finished loop before immediately correcting itself
    on the very next tick, with no lasting effect on tracking and no
    repeat of the original "never reaches loop 2" bug. Not fully eliminated
    here since it's a one-tick, self-correcting artifact of exact-boundary
    floating point, not the structural bug this function exists to fix."""
    if not segments:
        return 0.0, 0.0, 0, 0.0
    current_segment_index = current_segment_index % len(segments)

    def _segment_start(index: int) -> tuple[float, float]:
        seg_lat, seg_lon, seg_heading = start_lat, start_lon, start_heading_deg
        for segment in segments[:index]:
            seg_lat, seg_lon, seg_heading = _segment_end_state(seg_lat, seg_lon, seg_heading, segment)
        return seg_lat, seg_lon

    current_start_lat, current_start_lon = _segment_start(current_segment_index)
    current_segment = segments[current_segment_index]
    perp_km, along_km = _closest_point_on_segment_km(current_start_lat, current_start_lon, current_segment, lat, lon)
    current_length_km = segment_length_km(current_segment)

    # Two different ways a segment signals "I'm done", handled together:
    # a FULL LOOP (a circle, or a figure-8 loop) never clamps - its own
    # along_km wraps back from near its full length to near zero, the same
    # "a big backward jump means it wrapped" signal the existing whole-
    # path laps_completed logic already uses, just scoped to one segment.
    # A BOUNDED segment (a straight leg, or a racetrack's PARTIAL 180-
    # degree turn) instead CLAMPS at its own full length for any position
    # past its end (see _closest_point_on_segment_km/_closest_point_on_
    # arc_km's own clamping) - it never "wraps" on its own at all, so a
    # backward-jump check alone would never fire for it (confirmed by
    # simulation: a racetrack got stuck pinned at a straight leg's own
    # full length instead of ever reaching its first turn). Caught via a
    # tight epsilon on "am I sitting exactly at this segment's own clamped
    # end" instead - a full loop practically never lands there exactly
    # (it wraps via modulo well before floating-point could coincide with
    # the boundary), so this can't be confused with genuinely still
    # progressing around one.
    wrapped = current_length_km > 0 and last_along_segment_km - along_km > current_length_km / 2.0
    clamped_at_end = current_length_km > 0 and along_km >= current_length_km - _SEGMENT_CLAMP_EPSILON_KM
    if wrapped or clamped_at_end:
        next_index = (current_segment_index + 1) % len(segments)
        next_start_lat, next_start_lon = _segment_start(next_index)
        next_segment = segments[next_index]
        # Re-measure against the segment we've actually just moved onto,
        # for this same tick - the aircraft's real position hasn't
        # changed, only which segment it's now correctly attributed to.
        perp_km, along_km = _closest_point_on_segment_km(next_start_lat, next_start_lon, next_segment, lat, lon)
        if next_index == 0:
            # Wrapped all the way back to the FIRST segment - a genuine
            # full-PATH lap just completed. Reset progress small (not
            # prior_lengths_km + ..., which would just keep climbing past
            # the whole path's own total length) so the caller's existing
            # laps_completed logic (a big DROP in total progress) still
            # sees exactly the signal it's already built to recognize -
            # unchanged by this fix.
            return along_km, perp_km, next_index, along_km
        prior_lengths_km = sum(segment_length_km(s) for s in segments[:next_index])
        return prior_lengths_km + along_km, perp_km, next_index, along_km

    prior_lengths_km = sum(segment_length_km(s) for s in segments[:current_segment_index])
    return prior_lengths_km + along_km, perp_km, current_segment_index, along_km


def sample_flight_path(
    start_lat: float, start_lon: float, start_heading_deg: float, segments: list[Segment], points_per_arc: int = 24
) -> list[tuple[float, float]]:
    """Dense (lat, lon) polyline tracing segments exactly - for DRAWING a
    pattern's true shape on the map (session 33, user ask: "make it in a
    way we can see how big a circle, figure of 8 and racetrack" is), not
    for flight timing (see position_at_elapsed_time for that). A straight
    segment only needs its two endpoints; an arc is sampled at
    points_per_arc even steps so it actually looks curved rather than like
    a straight line between its own two endpoints - 24 steps per full
    360-degree turn (a 15-degree facet) is dense enough to look smooth at
    ordinary map zoom levels without generating an excessive point count
    for _draw_marker_glyph-style rendering.

    Not a certified/traced calculation (see this module's own DO-178C
    scope note) - this is a rendering aid, the actual flown path always
    comes from position_at_elapsed_time/the real aircraft's own autopilot,
    never from this function."""
    points = [(start_lat, start_lon)]
    lat, lon, heading = start_lat, start_lon, start_heading_deg
    for segment in segments:
        if segment.kind == "straight":
            lat, lon, heading = _segment_end_state(lat, lon, heading, segment)
            points.append((lat, lon))
            continue
        steps = max(1, round(points_per_arc * abs(segment.turn_deg) / 360.0))
        for step in range(1, steps + 1):
            partial_lat, partial_lon, _partial_heading = _arc_position(
                lat, lon, segment.heading_deg, segment.radius_km, segment.turn_deg * step / steps
            )
            points.append((partial_lat, partial_lon))
        lat, lon, heading = _segment_end_state(lat, lon, heading, segment)
    return points


def circle_flight_path(
    center_lat: float, center_lon: float, radius_km: float, clockwise: bool = True
) -> tuple[float, float, float, list[Segment]]:
    """Start (lat, lon, heading_deg) plus a single constant-radius arc
    Segment tracing an exact circle of radius_km around (center_lat,
    center_lon) - replaces generate_circle_waypoints's polygon
    approximation with a real turn. Starts at the point due north of
    center (bearing 0 - same first point generate_circle_waypoints used),
    heading east (90) if clockwise else west (270), both tangent to the
    circle there.

    Satisfies: REQ-EM-070
    """
    start_lat, start_lon = destination_point_deg(center_lat, center_lon, 0.0, radius_km)
    start_heading = 90.0 if clockwise else 270.0
    turn_deg = 360.0 if clockwise else -360.0
    segments = [Segment(kind="arc", heading_deg=start_heading, radius_km=radius_km, turn_deg=turn_deg)]
    return start_lat, start_lon, start_heading, segments


def racetrack_flight_path(
    center_lat: float,
    center_lon: float,
    orientation_deg: float,
    length_km: float,
    diameter_km: float,
    clockwise: bool = True,
) -> tuple[float, float, float, list[Segment]]:
    """Start (lat, lon, heading_deg) plus 4 segments (leg, turn, leg, turn)
    tracing an exact racetrack: two length_km straight legs oriented at
    orientation_deg, joined by two constant-radius (diameter_km / 2)
    semicircular turns - replaces generate_racetrack_waypoints's
    polygon-approximated turns with real ones. Same leg-center geometry as
    generate_racetrack_waypoints (so the two shapes line up if compared
    side by side), just flown as an exact turn instead of turn_points
    straight facets.

    Satisfies: REQ-EM-080
    """
    radius_km = diameter_km / 2.0
    turn_deg = 180.0 if clockwise else -180.0
    side_deg = 90.0 if clockwise else -90.0
    half_length_km = length_km / 2.0
    leg1_center = destination_point_deg(center_lat, center_lon, (orientation_deg + side_deg) % 360, radius_km)
    start_lat, start_lon = destination_point_deg(leg1_center[0], leg1_center[1], (orientation_deg + 180) % 360, half_length_km)
    reverse_heading = (orientation_deg + 180) % 360
    segments = [
        Segment(kind="straight", heading_deg=orientation_deg, distance_km=length_km),
        Segment(kind="arc", heading_deg=orientation_deg, radius_km=radius_km, turn_deg=turn_deg),
        Segment(kind="straight", heading_deg=reverse_heading, distance_km=length_km),
        Segment(kind="arc", heading_deg=reverse_heading, radius_km=radius_km, turn_deg=turn_deg),
    ]
    return start_lat, start_lon, orientation_deg, segments


def figure8_flight_path(
    center_lat: float, center_lon: float, orientation_deg: float, loop_radius_km: float, clockwise_first: bool = True
) -> tuple[float, float, float, list[Segment]]:
    """Start (lat, lon, heading_deg) plus 2 segments (opposite-direction
    full-circle arcs) tracing an exact figure-8 through (center_lat,
    center_lon) - replaces generate_figure8_waypoints's two-tangent-circle
    polygon approximation with two real turns.

    Both loops start and end at the shared crossing point (center_lat,
    center_lon) itself, same as generate_figure8_waypoints's own tangent-
    circle construction: real tangent circles share one tangent line at
    their point of contact, so the heading the first loop finishes at
    (a full 360 degrees later, back to where it started) is already the
    exact correct entry heading for the second, opposite-curving loop -
    no extra geometry needed to join them.

    Satisfies: REQ-EM-090
    """
    # loop1's center is loop_radius_km along orientation_deg from the
    # crossing point - the bearing FROM loop1's center BACK TO the
    # crossing point is therefore the reverse, orientation_deg + 180;
    # tangent to the circle there is 90 degrees either side of that.
    bearing_center_to_crossing = (orientation_deg + 180) % 360
    start_heading = (bearing_center_to_crossing + (90 if clockwise_first else -90)) % 360
    turn1 = 360.0 if clockwise_first else -360.0
    turn2 = -turn1
    segments = [
        Segment(kind="arc", heading_deg=start_heading, radius_km=loop_radius_km, turn_deg=turn1),
        Segment(kind="arc", heading_deg=start_heading, radius_km=loop_radius_km, turn_deg=turn2),
    ]
    return center_lat, center_lon, start_heading, segments


def waypoints_to_segments(waypoints: list[tuple[float, float]]) -> list[Segment]:
    """Converts a plain hand-built waypoint list (Custom Waypoints card,
    or the control dialog's route table) into straight Segments, one per
    leg - lets position_at_elapsed_time drive a custom route exactly the
    same way as a generated pattern (continuous, no per-tick drift),
    without needing a second, separate evaluation path for the "no
    inherent radius, just fly point to point" case. The path's start
    position is waypoints[0] itself - callers use that as
    (start_lat, start_lon), not the first Segment's endpoint."""
    segments = []
    for (lat1, lon1), (lat2, lon2) in zip(waypoints, waypoints[1:]):
        heading_deg = initial_bearing_deg(lat1, lon1, lat2, lon2)
        distance_km = haversine_distance_km(lat1, lon1, lat2, lon2)
        segments.append(Segment(kind="straight", heading_deg=heading_deg, distance_km=distance_km))
    return segments


def generate_circle_waypoints(
    center_lat: float, center_lon: float, radius_km: float, num_points: int = 16
) -> list[tuple[float, float]]:
    """Waypoints evenly spaced around a circle of radius_km centered on
    (center_lat, center_lon) - fed into advance_along_route the same as
    any custom waypoint list, so a "circle pattern" is just a route with
    generated points, not a separate flight mode.

    Approximation, disclosed rather than hidden: travel between waypoints
    is straight-line dead reckoning (same as everywhere else in this app),
    so the flown path is a num_points-sided polygon approximating a
    circle, not a true continuous arc - denser num_points reads smoother.

    Satisfies: REQ-EM-070
    """
    return [
        destination_point_deg(center_lat, center_lon, (360.0 / num_points) * i, radius_km)
        for i in range(num_points)
    ]


def generate_racetrack_waypoints(
    center_lat: float,
    center_lon: float,
    orientation_deg: float,
    length_km: float,
    width_km: float,
    turn_points: int = 8,
) -> list[tuple[float, float]]:
    """Waypoints tracing a racetrack pattern centered on (center_lat,
    center_lon): two straight legs of length_km, oriented at
    orientation_deg, joined by two semicircular turns of radius
    width_km / 2 (turn_points waypoints each, so the turns read as curved
    rather than a sharp diamond cut-corner - same straight-line-between-
    waypoints approximation as generate_circle_waypoints).

    Satisfies: REQ-EM-080
    """
    turn_radius_km = width_km / 2.0
    half_length_km = length_km / 2.0
    # Local axes: "forward" runs along orientation_deg (the racetrack's
    # long axis), "right" is 90 degrees clockwise from it - both ends'
    # geometry is built by walking from a leg-center point that's already
    # offset half a turn radius to the side, then out along the leg.
    leg1_center = destination_point_deg(center_lat, center_lon, (orientation_deg + 90) % 360, turn_radius_km)
    leg2_center = destination_point_deg(center_lat, center_lon, (orientation_deg - 90) % 360, turn_radius_km)

    def leg_endpoint(leg_center: tuple[float, float], along_bearing: float) -> tuple[float, float]:
        return destination_point_deg(leg_center[0], leg_center[1], along_bearing, half_length_km)

    waypoints: list[tuple[float, float]] = []
    # Leg 1: from turn 2's exit into turn 1's entry.
    waypoints.append(leg_endpoint(leg1_center, (orientation_deg + 180) % 360))
    waypoints.append(leg_endpoint(leg1_center, orientation_deg))
    # Turn 1: semicircle around leg1's forward end, from leg1's side over
    # to leg2's side.
    turn1_pivot = leg_endpoint(leg1_center, orientation_deg)
    for i in range(1, turn_points):
        bearing = (orientation_deg + 90) - (180.0 / turn_points) * i
        waypoints.append(destination_point_deg(turn1_pivot[0], turn1_pivot[1], bearing % 360, turn_radius_km))
    # Leg 2: back the other way.
    waypoints.append(leg_endpoint(leg2_center, orientation_deg))
    waypoints.append(leg_endpoint(leg2_center, (orientation_deg + 180) % 360))
    # Turn 2: semicircle back to leg1's start.
    turn2_pivot = leg_endpoint(leg2_center, (orientation_deg + 180) % 360)
    for i in range(1, turn_points):
        bearing = (orientation_deg - 90) - (180.0 / turn_points) * i
        waypoints.append(destination_point_deg(turn2_pivot[0], turn2_pivot[1], bearing % 360, turn_radius_km))
    return waypoints


def generate_figure8_waypoints(
    center_lat: float,
    center_lon: float,
    orientation_deg: float,
    loop_radius_km: float,
    points_per_loop: int = 16,
) -> list[tuple[float, float]]:
    """Waypoints tracing a figure-8: two tangent circles of loop_radius_km,
    centered loop_radius_km to either side of (center_lat, center_lon)
    along orientation_deg, each traced as a full loop (generate_circle_waypoints)
    - flown consecutively, the shared crossing point at the center is what
    reads as a figure-8 rather than two separate circles.

    Satisfies: REQ-EM-090
    """
    loop1_center = destination_point_deg(center_lat, center_lon, orientation_deg, loop_radius_km)
    loop2_center = destination_point_deg(center_lat, center_lon, (orientation_deg + 180) % 360, loop_radius_km)
    loop1 = generate_circle_waypoints(loop1_center[0], loop1_center[1], loop_radius_km, points_per_loop)
    loop2 = generate_circle_waypoints(loop2_center[0], loop2_center[1], loop_radius_km, points_per_loop)
    # Reverse the second loop so the pattern actually crosses through the
    # shared center point in a consistent rotational direction (tangent
    # circles traced the same rotational sense just touch and bounce back,
    # not cross) - a real figure-8 alternates direction loop to loop.
    return loop1 + list(reversed(loop2))


# ---------------------------------------------------------------------------
# Recorded-trajectory interpolation (session 28) - shared by session
# Replay's own main-aircraft path AND every emitter that was present during
# the recorded session ("everything should be shown in replay", user's own
# ask). Deliberately placed here rather than in main_window.py, the same
# home every other "position of a moving thing over time" calculation in
# this codebase already has (position_at_elapsed_time above,
# advance_airborne_position) - a real inconsistency a code review flagged
# for the first version of Replay (main_window.py owned this same math
# itself) and left as a deliberate follow-up, now addressed while
# generalizing it to more than one trajectory anyway.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordedSample:
    """One logged snapshot - either the main aircraft's own telemetry, or
    one emitter's position at that moment - normalized to the same shape
    so interpolate_recorded_trajectory doesn't care which it's replaying.
    t is seconds since the recording's own first sample (see
    MainWindow._on_replay_session_load_requested), not a real-world
    timestamp."""

    t: float
    lat: float
    lon: float
    altitude_ft: float
    heading_deg: float
    speed_kt: float


def interpolate_recorded_trajectory(samples: list[RecordedSample], position_sec: float) -> tuple[float, float, float, float, float]:
    """(lat, lon, altitude_ft, heading_deg, speed_kt) at position_sec into
    a recorded trajectory (samples sorted by "t", ascending) - linearly
    interpolated between the two samples bracketing it, since playback
    speed/seeking mean position_sec essentially never lands exactly on a
    logged sample's own timestamp. bisect (with key=, Python 3.10+, no
    separate parallel list of just the "t" values needed) keeps this
    O(log n) regardless of how long the recording is.

    position_sec is clamped to [0, the trajectory's own last "t"] - never
    extrapolates before the first or past the last recorded sample. A
    single-sample trajectory (e.g. a static emitter's own placement
    snapshot, if only ever recorded once) is a valid, if degenerate, input:
    every position_sec just returns that one sample's own values.

    Satisfies: REQ-EM-060 (elapsed-time evaluation, replay of a real
    recorded trajectory rather than a generated flight path)
    """
    if len(samples) == 1:
        s = samples[0]
        return s.lat, s.lon, s.altitude_ft, s.heading_deg, s.speed_kt

    # Clamped to the trajectory's OWN first/last "t", not [0, duration] -
    # real bug found via code review: for the main aircraft samples[0].t
    # is always 0 by construction, so max(0.0, ...) happened to look
    # correct there, but an emitter added partway through a recorded
    # session (its own first sample's "t" > 0, since "t" is shared across
    # every trajectory - see _on_replay_session_load_requested) would get
    # linearly extrapolated BACKWARD past its actual first recorded
    # position for any position_sec before it appeared, contradicting this
    # function's own docstring promise to "never extrapolate before the
    # first". Holding at the first sample for any earlier position_sec
    # matches "this emitter wasn't there yet, so it's exactly where it
    # first appeared" rather than inventing a position before that.
    position_sec = max(samples[0].t, min(position_sec, samples[-1].t))
    index = bisect.bisect_right(samples, position_sec, key=lambda s: s.t) - 1
    index = max(0, min(index, len(samples) - 2))
    a, b = samples[index], samples[index + 1]
    span = b.t - a.t
    frac = (position_sec - a.t) / span if span > 0 else 0.0
    lat = a.lat + (b.lat - a.lat) * frac
    # Session 61 bug found by review: this used to be a naive lerp
    # (a.lon + (b.lon - a.lon) * frac) with no antimeridian wraparound -
    # heading three lines below already uses angle_diff_deg specifically
    # to avoid this, but longitude was missed even though it wraps at
    # +-180 the exact same way a compass heading wraps at 0/360.
    # Concretely: a.lon=179.0, b.lon=-179.0 (a 2-degree hop across the
    # 180-degree meridian) used to lerp to lon=0.0 at the midpoint -
    # teleporting to the opposite side of the planet - instead of the
    # true ~+-180 the aircraft/emitter actually passed through. Only
    # matters for a recorded trajectory that crosses the International
    # Date Line during Replay; angle_diff_deg's shortest-path formula
    # works identically for longitude as for heading (both are just
    # degrees on a 360-degree circle), normalized back to (-180, 180]
    # afterward since unlike heading, longitude isn't stored mod 360.
    lon = ((a.lon + angle_diff_deg(a.lon, b.lon) * frac + 180.0) % 360.0) - 180.0
    alt = a.altitude_ft + (b.altitude_ft - a.altitude_ft) * frac
    speed_kt = a.speed_kt + (b.speed_kt - a.speed_kt) * frac
    # Shortest-path wraparound, not a naive lerp - see angle_diff_deg's own
    # docstring.
    heading = (a.heading_deg + angle_diff_deg(a.heading_deg, b.heading_deg) * frac) % 360
    return lat, lon, alt, heading, speed_kt
