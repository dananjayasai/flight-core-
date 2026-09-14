import logging
import math
import re
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from fgcore.autopilot.controller import (
    AIRBORNE_EMITTER_SLOT_COUNT,
    ALTITUDE_LOCK_PATH,
    ALTITUDE_MODES,
    DEFAULT_TIME_OF_DAY_LONGITUDE_DEG,
    HEADING_BUG_PATH,
    HEADING_LOCK_PATH,
    HEADING_MODES,
    ILS_APPROACH_DECISION_HEIGHT_AGL_FT,
    ROUTE_MANAGER_CRUISE_ALTITUDE_PATH,
    ROUTE_MANAGER_CRUISE_SPEED_PATH,
    ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH,
    ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH,
    ROUTE_MANAGER_DESTINATION_AIRPORT_PATH,
    ROUTE_MANAGER_DESTINATION_RUNWAY_PATH,
    ROUTE_MANAGER_DISTANCE_REMAINING_PATH,
    ROUTE_MANAGER_ETE_PATH,
    ROUTE_MANAGER_FLIGHT_TIME_PATH,
    ROUTE_MANAGER_MAX_WAYPOINTS_PROBED,
    ROUTE_MANAGER_NEXT_WP_DIST_PATH,
    ROUTE_MANAGER_NEXT_WP_ETA_PATH,
    ROUTE_MANAGER_NEXT_WP_ID_PATH,
    ROUTE_MANAGER_ROUTE_WP_PATH_FMT,
    ROUTE_MANAGER_TOTAL_DISTANCE_PATH,
    SPEED_LOCK_PATH,
    SPEED_MODES,
    TARGET_ALTITUDE_PATH,
    AutopilotController,
)
from fgcore.config import DEFAULT_SETTINGS
from fgcore.flightlog import database, exporters
from fgcore.flightlog.logger import FlightLogger
from fgcore.gui.widgets.autopilot_panel import LIVE_POLL_PATHS as AP_LIVE_POLL_PATHS
from fgcore.gui.widgets.autopilot_panel import AutopilotPanel
from fgcore.gui.widgets.collapsible_section import CollapsibleSection
from fgcore.gui.widgets.console_panel import ConsolePanel
from fgcore.gui.widgets.emitters_panel import EmittersPanel
from fgcore.gui.widgets.environment_panel import EnvironmentPanel
from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel
from fgcore.gui.widgets.flightgear_view_container import FlightGearViewContainer
from fgcore.gui.widgets.logging_panel import LoggingPanel
from fgcore.gui.widgets.map_panel import MapPanel
from fgcore.gui.widgets.map_view import INDIA_BOUNDS
from fgcore.gui.widgets.navigation_panel import NavigationPanel
from fgcore.gui.widgets.patterns_panel import (
    DEFAULT_PATTERN_ALTITUDE_FT,
    DEFAULT_PATTERN_DIMENSIONS,
    DEFAULT_PATTERN_SPEED_KT,
    MapPatternParamsDialog,
    PatternsPanel,
)
from fgcore.gui.widgets.property_tree_panel import PropertyTreePanel
from fgcore.gui.widgets.replay_panel import ReplayPanel
from fgcore.gui.widgets.replay_transport_bar import ReplayTransportBar
from fgcore.gui.widgets.route_manager_panel import RouteManagerPanel
from fgcore.gui.widgets.telemetry_panel import TelemetryPanel
from fgcore.launcher.flightgear_launcher import FlightGearLauncher, discover_aircraft
from fgcore.mapping.airports import load_major_airports
from fgcore.mapping.background import MapBackground, MapBackgroundStore
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.emitters import (
    RecordedSample,
    advance_airborne_position,
    circle_flight_path,
    compute_bank_deg,
    compute_emitter_cross_readings,
    compute_emitter_readings,
    compute_pitch_deg,
    figure8_flight_path,
    generate_circle_waypoints,
    generate_figure8_waypoints,
    generate_racetrack_waypoints,
    interpolate_recorded_trajectory,
    format_cycle_duration,
    min_achievable_turn_radius_km,
    nearest_full_loop_tangent_km,
    pattern_cycle_status,
    position_at_elapsed_time,
    project_onto_path_tracked_km,
    racetrack_flight_path,
    sample_flight_path,
    segment_duration_sec,
    segment_length_km,
    step_altitude_ft_toward,
    step_bank_deg_toward,
    waypoints_to_segments,
)
from fgcore.mapping.geo import angle_diff_deg, haversine_distance_km, initial_bearing_deg
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.models.telemetry import TelemetrySample
from fgcore.network.udp_emitter_feed import UdpEmitterFeedSender
from fgcore.network.udp_telemetry import UdpTelemetryReceiver
from fgcore.settings_store import AppSettingsStore

DB_PATH = Path(__file__).resolve().parent.parent.parent / "flightgear_logs.sqlite3"
# Populated by running scripts/fetch_india_map.py once (needs internet on
# whatever machine runs it) - the app itself only ever reads this local
# file, never touches the network for it. See _load_persisted_background.
DEFAULT_INDIA_MAP_PATH = Path(__file__).resolve().parent.parent / "data" / "india_map.jpg"
# Populated by running scripts/fetch_map_tiles.py (needs internet on
# whatever machine runs it, same offline-app/one-time-online-script split
# as india_map.jpg above) - real high-resolution world imagery, Web
# Mercator XYZ tiles. Auto-detected the same way: present with content ->
# used automatically, no user action needed. See _load_persisted_background.
DEFAULT_TILE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "tile_cache"
# Place-names/borders overlay (session 31, scripts/fetch_map_tiles.py
# --layer labels) - drawn on top of DEFAULT_TILE_CACHE_DIR when present,
# same auto-detect-if-content-exists treatment, but never on its own
# (an overlay is meaningless without the base imagery under it).
DEFAULT_LABEL_TILE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "label_tile_cache"


def _dir_has_content(path: Path) -> bool:
    """Cheap "has this been fetched at all" check shared by every
    DEFAULT_*_TILE_CACHE_DIR auto-detect below - checking just the
    top-level entries exist is enough, without an expensive recursive
    scan of every tile file at startup."""
    return path.is_dir() and next(path.iterdir(), None) is not None


_AUTOPILOT_POLL_INTERVAL_MS = 1000
# Raised from 1000 to 250 (session 22, user report: emitter motion "going
# like a slideshow") - now safe to run faster than the old 1Hz for two
# reasons: (1) _on_airborne_emitter_tick evaluates a route/pattern's exact
# position directly from elapsed time (position_at_elapsed_time) rather
# than accumulating small steps, so a higher call rate is just more exact
# samples of the same fixed path, not faster error accumulation; (2)
# AutopilotController._submit now coalesces by label (session 22's other
# fix), so submitting more often than the telnet worker can actually keep
# up with just means FlightGear gets the freshest position once the
# worker's free, not a growing backlog. Kept at 250 (4Hz) rather than
# pushed further: MarkerStore.update_position opens/closes a real SQLite
# connection on the GUI thread every tick for every moving emitter -
# untested at much higher rates, and this alone doesn't fix FlightGear's
# own 3D view smoothness (that's telnet-round-trip-bound regardless of
# this value - see flightcore_emitters.nas for the real fix there).
_AIRBORNE_EMITTER_TICK_INTERVAL_MS = 250
# _log_emitter_snapshot's throttle skips logging an emitter whose state is
# unchanged since its last snapshot, but forces one anyway at least this
# often even when nothing changed - bounds how long an idle span can go
# between two logged points to this, rather than the whole idle duration
# (see _last_logged_emitter_time's own comment for the drift this fixes).
_EMITTER_SNAPSHOT_KEEPALIVE_SEC = 2.0
# Slot 0's "active" property always exists with a real boolean value
# (0 or 1) once flightcore_emitters.nas has actually run
# flightcore_init_emitters() - checked once per connect (session 33) as a
# proxy for "is the script loaded at all", since a plain telnet `set`
# against an emitter slot's properties succeeds regardless of whether
# anything on the FlightGear side is actually listening.
_EMITTER_SCRIPT_CHECK_PATH = "/ai/models/flightcore-emitter[0]/active"
# Reports whichever FLIGHTCORE_EMITTER_SLOT_COUNT the INSTALLED copy of
# flightcore_emitters.nas was built with - session 34, live user report
# ("still... if 8 not working"): re-running "Install Emitter Control
# Script" after this repo's own copy changes is a manual step nothing
# forces, so an old install can still be sitting in $FG_HOME/Nasal/ with
# a smaller slot count than AIRBORNE_EMITTER_SLOT_COUNT (raised from 8 to
# 32 back in session 16) - FlightCore's Python side round-robins across
# all 32 regardless, so an emitter assigned a slot beyond the STALE
# script's smaller count silently never renders, indistinguishable from
# the script being missing entirely without this separate check.
_EMITTER_SCRIPT_SLOT_COUNT_PATH = "/sim/flightcore/script-slot-count"
# Session replay (session 25) - its own timer, independent of the airborne
# emitter one above, since replay runs whether or not any emitter exists.
# 100ms (10Hz) for a reasonably smooth scrub/playhead on the map; the
# FlightGear-side "ghost" push this drives goes through the same
# AutopilotController coalescing as everything else, so this doesn't
# reopen the queue-backlog problem session 22 fixed.
_REPLAY_TICK_INTERVAL_MS = 100
# Slots reserved for session replay's own "ghosts" - the main aircraft's
# own replayed position, plus (session 28, user's own ask: "it should
# automatically place the emitters that were played... everything should
# be shown in replay") up to _REPLAY_EMITTER_GHOST_SLOTS-many emitters that
# were present during the recorded session. See _register_airborne_
# emitter's own comment for why real emitters never round-robin into any
# of these. A replay with MORE distinct emitters than reserved slots still
# shows all of them on the map (map display isn't slot-limited) - only the
# FlightGear-side 3D ghost is capped at this many simultaneously.
_REPLAY_GHOST_SLOT = AIRBORNE_EMITTER_SLOT_COUNT - 1
_REPLAY_EMITTER_GHOST_SLOT_COUNT = 7
_REPLAY_EMITTER_GHOST_SLOTS = list(range(_REPLAY_GHOST_SLOT - _REPLAY_EMITTER_GHOST_SLOT_COUNT, _REPLAY_GHOST_SLOT))
_REPLAY_RESERVED_SLOT_COUNT = len(_REPLAY_EMITTER_GHOST_SLOTS) + 1
# Sentinel key for the main aircraft's own replay ghost in the unified
# _replay_ghost_slots/_replay_active_ghosts maps (see _push_replay_ghost/
# _deactivate_replay_ghosts) - distinct from any real marker_id (an int),
# so the two can share one dict/set safely.
_REPLAY_SUT_GHOST_KEY = "sut"
# "Arrived" notification threshold for the Navigation panel's target
# tracking - close enough that GPS/telemetry jitter wouldn't plausibly
# still call it "en route".
_TARGET_ARRIVAL_THRESHOLD_KM = 1.5
# How far ahead, in km of actual distance flown (session 36 - a fixed
# TIME lookahead was the real bug found live, "figure 8... going in
# circles" - see _update_sut_pattern_guidance's own docstring for the
# full story), _update_sut_pattern_guidance aims the heading bug on a
# pattern's own curve - a pursuit-guidance lead point, not the aircraft's
# own exact current-progress position (see that method's docstring for
# why a real, physically-turning aircraft needs a lead point at all).
# 0.5km is short enough to hug the curve reasonably tightly even at the
# smallest sensible pattern radius, long enough that the lead point
# doesn't sit right on top of the aircraft's own current position (which
# would give a near-zero-distance bearing that's numerically noisy and
# wouldn't actually lead the aircraft into an upcoming turn early) -
# and, being a distance rather than a time, it means the same thing
# regardless of how fast the real aircraft actually flies.
_SUT_PATTERN_LOOKAHEAD_KM = 0.5

# Session 41, user ask: "it takes long time to stabalize... it should be
# smooth" - the fixed _SUT_PATTERN_LOOKAHEAD_KM above is only a couple of
# seconds ahead at a fast jet's real speed, far too short a horizon for
# stable pursuit tracking (lookahead needs to scale with speed - standard
# pure-pursuit tuning fact). This is the TIME headway used to compute a
# speed-scaled lookahead distance instead, floored at the fixed KM value
# above so slow/GA aircraft behave exactly as before - see
# _update_sut_pattern_guidance's own comment where it's used.
_SUT_PATTERN_LOOKAHEAD_SEC = 10.0

# Session 40, real live bug report: engaging Speed Hold (session 39's fix
# for "the SUT ain't moving" on a stationary aircraft) unconditionally
# on EVERY pattern start meant an aircraft already flying at a real cruise
# speed (a Jaguar at 250kt, say) had its throttle immediately yanked
# toward whatever the pattern's own configured speed_kt was (Patterns
# tab default: 80kt) - a huge, sudden deceleration that can stall/depart
# controlled flight entirely, matching the report ("it just flew off away
# from the set"). Below this groundspeed, the aircraft is taken to be
# stationary/taxiing and genuinely needs the push; at or above it, it's
# assumed to already be under way and its existing throttle/speed is left
# alone entirely - the corner-cutting fix (project_onto_path_km) already
# tracks the curve correctly at whatever real speed the aircraft actually
# has, with no need to match the pattern's own configured speed at all.
_SUT_PATTERN_STATIONARY_SPEED_KT = 20.0

# Session 48, real live CRASH found by live telnet diagnosis (the user's
# own live session, sampled at the moment of takeoff): weight-on-wheels
# flipped false at a mere ~7-8 ft AGL, held there for three straight
# seconds first (not a clean, steadily-climbing takeoff - a marginal
# bounce right at the edge of flying speed) - and the instant telemetry
# reported "airborne", Heading Bug re-engaged immediately (sessions 43/44)
# and banked hard (roll snapped to -20.8 degrees) while still essentially
# skimming the runway, crashing outright (altitude then reads NEGATIVE,
# roll/heading/position frozen solid for the rest of the sample window -
# every value bit-for-bit identical for 28+ straight seconds, the
# unmistakable signature of a wrecked, no-longer-simulating airframe).
# Plain weight-on-wheels is too noisy a signal to trust alone for "safe to
# bank now" - it can read false for one bounce while genuinely still at
# ground-effect height, not real, sustained flight. altitude_agl_ft is a
# direct, real distance-to-ground measurement, immune to a single noisy
# gear-contact sample - required to clear this margin (a modest cushion
# above realistic ground-effect/bounce noise, well below any real cruise
# or pattern altitude) IN ADDITION TO on_ground being false before
# Heading Bug is trusted to re-engage.
_SUT_PATTERN_SAFE_AGL_FT = 100.0

# Session 46, real live bug found by live telnet diagnosis ("its not able
# to predict the way and do the pattern correctly... not able to fly in
# CIRCLE correctly"): a 45-second live trace of a ~540kt jet flying a
# fairly tight circle showed the heading-bug TARGET's own rate of change
# swinging between ~2 deg/s and ~14.6 deg/s second-to-second (not a steady
# sweep at all), with real roll oscillating 11-30 degrees in step instead
# of holding a clean, constant bank - the aircraft visibly hunting rather
# than tracking a smooth curve. Root cause: session 41's speed-scaled
# lookahead (_SUT_PATTERN_LOOKAHEAD_SEC) sizes the lookahead purely off
# real speed, with no regard for how BIG the pattern itself is - at this
# jet's speed the lookahead worked out to ~2.8km, and the circle's own
# radius (backed out from ~45s per lap at 540kt) was only ~2km - i.e. the
# lookahead point was swept ROUGHLY 80 DEGREES of arc ahead of the
# aircraft's own position on the circle. Near a small/tight circle, the
# SAME lookahead distance corresponds to a much larger swept angle than on
# a big one, and how fast that aim point's bearing (as seen from the
# aircraft) changes is what the autopilot's roll response actually has to
# track - an aim point sweeping 80 degrees ahead moves at a wildly
# uneven apparent rate as the geometry changes, which is exactly what
# drove the observed hunting. This is capped below (_SUT_PATTERN_MAX_
# LOOKAHEAD_ARC_DEG) at whatever KM value keeps the swept angle to a much
# gentler ~25 degrees on the pattern's own TIGHTEST turn - comfortably
# inside the roughly 20-30 degree lookahead angle standard pure-pursuit/L1
# guidance schemes for orbit-following actually use, and a large
# improvement over the ~80 degrees the live data showed - while leaving a
# genuinely large pattern (where the speed-scaled lookahead was already a
# small fraction of its own radius) completely unaffected.
_SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25.0

logger = logging.getLogger(__name__)


def _tightest_arc_radius_km(segments: list) -> float | None:
    """The smallest arc radius among segments' own turns, or None if the
    path has no arcs at all (straight-only - not a case any of the three
    preset pattern kinds actually produce today, but kept general rather
    than assuming one exists). Shared by _pattern_feasibility_note (session
    40) and _update_sut_pattern_guidance's lookahead cap (session 46) so
    the two can't independently drift on the same "what's the tightest
    turn in this pattern" question."""
    arc_radii_km = [s.radius_km for s in segments if s.kind == "arc" and s.radius_km > 0]
    return min(arc_radii_km) if arc_radii_km else None


def _pattern_waypoints(kind: str, params: dict) -> tuple[list[tuple[float, float]], float, float, str, str]:
    """Turns a PatternsPanel params dict into (waypoints, center_lat,
    center_lon, kind_label, dims_text) - shared by
    MainWindow._on_pattern_start_requested (flies it with a new airborne
    emitter) and _on_pattern_fly_with_sut_requested (session 16 - flies it
    with the main aircraft instead), so the two entry points can't drift
    out of sync on what a given pattern kind actually generates.

    kind == "custom" is the odd one out: params carries a ready-made
    "waypoints" list directly (from _CustomWaypointsCard's table) instead
    of center_lat/center_lon + dimensions to generate a shape from -
    "center" for display purposes is just the first waypoint, since a
    hand-built route has no single defining center the way a preset
    pattern does."""
    if kind == "custom":
        waypoints = params["waypoints"]
        center_lat, center_lon = waypoints[0]
        return waypoints, center_lat, center_lon, "Custom", f"{len(waypoints)} custom waypoint(s)"

    center_lat = params["center_lat"]
    center_lon = params["center_lon"]
    if kind == "circle":
        diameter_km = params["diameter_km"]
        waypoints = generate_circle_waypoints(center_lat, center_lon, diameter_km / 2.0)
        return waypoints, center_lat, center_lon, "Circle", f"Diameter {diameter_km:.2f} km"
    if kind == "racetrack":
        length_km = params["length_km"]
        diameter_km = params["diameter_km"]
        waypoints = generate_racetrack_waypoints(
            center_lat, center_lon, params["orientation_deg"], length_km, diameter_km
        )
        return waypoints, center_lat, center_lon, "Racetrack", f"Length {length_km:.2f} km x Diameter {diameter_km:.2f} km"
    loop_diameter_km = params["loop_diameter_km"]
    waypoints = generate_figure8_waypoints(center_lat, center_lon, params["orientation_deg"], loop_diameter_km / 2.0)
    return waypoints, center_lat, center_lon, "Figure-8", f"Loop diameter {loop_diameter_km:.2f} km"


def _pattern_flight_path(kind: str, params: dict) -> tuple[float, float, float, list]:
    """The airborne-emitter equivalent of _pattern_waypoints - turns a
    PatternsPanel params dict into (start_lat, start_lon, start_heading_deg,
    segments), an exact closed-form flight path (see fgcore/mapping/
    emitters.py's Segment/position_at_elapsed_time) rather than a flat
    waypoint list.

    Session 22, real bugs found live: a "circle" was actually a 16-sided
    polygon flown as straight lines between waypoints (user report: "i
    clicked on circle option its going straight" - the first straight leg
    of that polygon, not a bug in isolation, but not what "circle" should
    look like either), and position only updated once a second, which read
    as a discrete jump/teleport rather than continuous motion ("going like
    a slideshow"). An airborne emitter now flies real constant-radius
    turns, evaluated directly from elapsed time (no per-tick drift, however
    long a repeating pattern loops for) - see _on_airborne_emitter_tick.

    Session 33: _on_pattern_fly_with_sut_requested now ALSO uses this
    function (previously it only used _pattern_waypoints's flat polygon,
    flown via the plain Fly-To waypoint queue - see that method's own
    docstring for the real bug that caused and how reusing this exact
    curve fixed it). _pattern_waypoints is kept for its
    center/kind_label/dims_text metadata (used for marker naming and the
    live tables in both PatternsPanel and Navigation-adjacent displays),
    not for flight geometry anymore on either entry point."""
    if kind == "custom":
        waypoints = params["waypoints"]
        start_lat, start_lon = waypoints[0]
        start_heading = initial_bearing_deg(waypoints[0][0], waypoints[0][1], waypoints[1][0], waypoints[1][1]) if len(waypoints) > 1 else 0.0
        return start_lat, start_lon, start_heading, waypoints_to_segments(waypoints)

    center_lat = params["center_lat"]
    center_lon = params["center_lon"]
    if kind == "circle":
        return circle_flight_path(center_lat, center_lon, params["diameter_km"] / 2.0)
    if kind == "racetrack":
        return racetrack_flight_path(
            center_lat, center_lon, params["orientation_deg"], params["length_km"], params["diameter_km"]
        )
    return figure8_flight_path(center_lat, center_lon, params["orientation_deg"], params["loop_diameter_km"] / 2.0)



# Session 49, real live CRASH found by live telnet diagnosis ("no flying
# at all just running on land only" -> checked live -> the aircraft had
# already crashed AGAIN): the configured pattern speed read 494kt (an
# earlier live read this same investigation caught 1000kt, then 499kt -
# see session 42/44's own notes on this) - commanding Speed Hold toward a
# target most real aircraft can never physically reach means the
# speed-with-throttle PID has no way to ever stop calling for more power
# and pins the throttle at maximum indefinitely. A full-power ground roll
# with no rudder/nosewheel correction (a control channel this app has
# never modeled at all - see _update_sut_pattern_guidance's own ground-
# handling notes) is a well-understood real-aviation hazard (torque/
# P-factor swerve) with nothing here to counteract it, and live data
# showed exactly that shape: real heading swinging +-20 degrees every
# second while stuck around 50kt with the heading axis genuinely OFF (not
# this app's steering - confirmed live, ruling that out), ending in
# another full crash (every value frozen solid, throttle pinned at 100%,
# engine RPM near zero). Not a guess: 1000/499/494kt appeared in three
# separate live reads across two sessions, so this isn't a one-off typo -
# worth a visible, standing warning, not just something noticed once and
# never resurfaced.
_UNREALISTIC_SPEED_KT_WARNING_THRESHOLD = 300.0


def _pattern_feasibility_note(segments: list, speed_kt: float) -> str:
    """Session 40, user ask: "if its set small it should be able to its
    minimum like how a real flight would" - returns a human-readable note
    (or "" if the pattern's fine) when segments' tightest arc is smaller
    than min_achievable_turn_radius_km at speed_kt: a real aircraft asked
    to turn tighter than that will fly the tightest circle it actually
    can instead of the literal impossible geometry (exactly what the
    pursuit-guidance fix in _update_sut_pattern_guidance already degrades
    to gracefully) - this just surfaces that constraint up front instead
    of only showing up afterward as "why doesn't it match the shape
    exactly". Checks every arc segment (not just "the" radius) so it
    works the same for any kind, present or future, without needing to
    know per-kind which params key holds the radius.

    Session 49 addition: also warns when speed_kt itself is unrealistically
    high for most aircraft (see _UNREALISTIC_SPEED_KT_WARNING_THRESHOLD's
    own comment for the live crash this was found from) - a genuinely fast
    jet is a legitimate use of this app, so this is a warning to double-
    check, not a block, but it's real enough (found live, more than once)
    to always show rather than only being caught by chance."""
    notes = []
    if speed_kt > _UNREALISTIC_SPEED_KT_WARNING_THRESHOLD:
        notes.append(
            f"{speed_kt:.0f} kt is unusually fast for most aircraft - if this one can't actually reach it, "
            "the throttle will stay pinned at maximum, which can cause serious ground-handling problems on "
            "takeoff (this app doesn't control rudder/nosewheel steering) - double-check this is intended"
        )
    tightest_km = _tightest_arc_radius_km(segments)
    if tightest_km is not None:
        min_achievable_km = min_achievable_turn_radius_km(speed_kt)
        if tightest_km < min_achievable_km:
            notes.append(
                f"this pattern's tightest turn ({tightest_km:.2f} km radius) is tighter than {speed_kt:.0f} kt "
                f"can achieve without an unrealistically steep bank (~{min_achievable_km:.2f} km minimum) - "
                "it'll fly the tightest turn it actually can instead"
            )
    if not notes:
        return ""
    return "note: " + "; ".join(notes)


def _segment_remaining_distance_km(
    new_lat: float,
    new_lon: float,
    path_start_lat: float,
    path_start_lon: float,
    path_start_heading_deg: float,
    segments: list,
    speed_kt: float,
    segment_index: int,
) -> float | None:
    """Straight-line distance from the emitter's current position to the
    end of its current segment - the "distance to next" figure shown in
    the Active Routes/Patterns tables, now that a route is flown as
    continuous segments (see fgcore/mapping/emitters.py's Segment) rather
    than discrete waypoints - a segment's own end is the closest
    equivalent left to "the next waypoint". None only if speed_kt <= 0
    (shouldn't happen here - the tick loop already skips stopped emitters
    before this is called - but segment_duration_sec's own contract
    returns +inf for that case, so this stays consistent with it rather
    than assuming it can't happen)."""
    durations = [segment_duration_sec(s, speed_kt) for s in segments]
    if durations[segment_index] == float("inf"):
        return None
    end_of_segment_elapsed = sum(durations[: segment_index + 1])
    end_lat, end_lon, _end_heading, _end_index, _finished = position_at_elapsed_time(
        path_start_lat, path_start_lon, path_start_heading_deg, segments, speed_kt, end_of_segment_elapsed, repeat=False,
    )
    return haversine_distance_km(new_lat, new_lon, end_lat, end_lon)


# Default dimensions for the map's right-click "Fly Pattern Here" (session
# 16) - same defaults PatternsPanel's own spin boxes start at, so a
# right-click shortcut and the Patterns tab agree on what "just fly a
# circle here" means without asking for numbers first. Edit these (and the
# matching spin box defaults in patterns_panel.py, so both stay in sync)
# to change the out-of-the-box pattern size.
# Built from patterns_panel.py's own DEFAULT_PATTERN_DIMENSIONS/ALTITUDE/
# SPEED - a single source of truth shared with the Patterns tab's own
# spin-box defaults, so the map's "Fly Pattern Here" shortcut can never
# silently drift out of sync with the tab again (a real bug found session
# 36: session 33 raised the tab's own defaults but missed this dict,
# which kept handing out the old, smaller sizes indefinitely).
_DEFAULT_PATTERN_PARAMS: dict[str, dict] = {
    kind: {"altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT, "speed_kt": DEFAULT_PATTERN_SPEED_KT, "repeat": True, **dims}
    for kind, dims in DEFAULT_PATTERN_DIMENSIONS.items()
}


class _ConnectionBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.host_edit = QLineEdit(DEFAULT_SETTINGS.fg_host)
        # QLineEdit's default horizontal size policy is Expanding, so in a
        # wide window it would greedily claim all leftover space in this
        # row and push the port fields/Connect button past the window's
        # right edge instead of leaving them visible - a host/IP is never
        # meaningfully longer than this anyway.
        self.host_edit.setMaximumWidth(220)
        self.udp_port_spin = QSpinBox()
        self.udp_port_spin.setRange(1, 65535)
        self.udp_port_spin.setValue(DEFAULT_SETTINGS.telemetry_udp_port)
        self.telnet_port_spin = QSpinBox()
        self.telnet_port_spin.setRange(1, 65535)
        self.telnet_port_spin.setValue(DEFAULT_SETTINGS.telnet_port)
        self.connect_button = QPushButton("Connect")
        self.connect_button.setObjectName("primaryButton")

        # Without this, a plain QWidget's default vertical size policy
        # (Preferred) lets it claim a share of any leftover vertical space
        # in the window - since none of this row's widgets actually want to
        # grow taller, that surplus just stretched the row's QLabels into
        # a ~250px-tall gap instead of going to the screen content below.
        # Fixed pins this bar to its natural single-row height no matter
        # how tall the window gets.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        layout = QHBoxLayout(self)
        layout.addWidget(QLabel("Host:"))
        layout.addWidget(self.host_edit)
        layout.addWidget(QLabel("Telemetry UDP port:"))
        layout.addWidget(self.udp_port_spin)
        layout.addWidget(QLabel("Telnet port:"))
        layout.addWidget(self.telnet_port_spin)
        layout.addWidget(self.connect_button)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FlightCore")
        self.resize(1000, 860)

        self._telemetry_receiver: UdpTelemetryReceiver | None = None
        self._autopilot: AutopilotController | None = None
        # The current "where is it actually headed" target - set by a
        # Route Manager destination or a custom point added to the route,
        # cleared via the Navigation panel's Clear Target button. See
        # _set_active_target/_on_sample. 4th element is the target's own
        # map marker id, or None for a target with no marker (a Route
        # Manager airport destination) - added session 18 so
        # _on_marker_remove_requested can tell whether the marker being
        # removed is the one currently being flown to, and clear the
        # stale target line/state instead of leaving it pointing at
        # nothing (a real bug found live: removing the active waypoint's
        # marker left its dashed line on the map permanently).
        self._active_target: tuple[float, float, str, int | None] | None = None
        self._target_arrived_notified = False
        # Waypoints added via the map's right-click "Add Waypoint Here"
        # while a target is already active queue up here (lat, lon, name,
        # marker_id) instead of immediately overwriting _active_target -
        # real gap found and fixed session 13: adding waypoint 2 used to
        # jump the Navigation panel's bearing/distance/ETA straight to
        # waypoint 2 even though the aircraft (and FlightGear's own route
        # manager, which every added waypoint is also appended to
        # regardless of this queue) was still genuinely flying toward
        # waypoint 1 first. _on_sample advances through this queue
        # automatically on arrival at the current target, same "reach
        # one, advance to the next" pattern as the airborne emitter
        # route-following built earlier this session (advance_along_route)
        # - just driven by real telemetry instead of dead reckoning.
        self._waypoint_queue: list[tuple[float, float, str, int | None]] = []

        # SUT pattern-following (session 33 rewrite - see
        # _on_pattern_fly_with_sut_requested/_update_sut_pattern_guidance).
        # Deliberately separate state from _active_target/_waypoint_queue
        # above, not a variant of it: those chase discrete points one at a
        # time via an arrival threshold, which is the wrong tool for
        # tracking a continuous curve (that mismatch was the real bug -
        # see _update_sut_pattern_guidance's own docstring). Mutually
        # exclusive with _active_target - starting one clears the other
        # (see _set_active_target and _on_clear_sut_pattern) so the two
        # mechanisms never fight over the heading bug at once. None when
        # no pattern is being flown by the main aircraft.
        self._sut_pattern: dict | None = None

        # Installed before anything else constructs, so even early startup
        # errors (e.g. a failed DB open below) land in the Console section.
        self._console_panel = ConsolePanel()
        self._console_panel.install_as_global_sink()

        self._logger = FlightLogger(str(DB_PATH))
        self._logger.session_started.connect(self._on_session_started)
        self._logger.session_ended.connect(self._on_session_ended)
        self._logger.error.connect(self._on_error)
        self._logger.start()

        self._connection_bar = _ConnectionBar()
        self._connection_bar.connect_button.clicked.connect(self._on_connect_clicked)

        self._telemetry_panel = TelemetryPanel()
        self._autopilot_panel = AutopilotPanel()
        self._navigation_panel = NavigationPanel()
        self._logging_panel = LoggingPanel()
        self._replay_panel = ReplayPanel()
        self._replay_transport_bar = ReplayTransportBar()
        self._map_panel = MapPanel()
        self._route_manager_panel = RouteManagerPanel()
        self._emitters_panel = EmittersPanel()
        self._patterns_panel = PatternsPanel()
        self._environment_panel = EnvironmentPanel()
        self._flightgear_launcher_panel = FlightGearLauncherPanel()
        self._flightgear_launcher = FlightGearLauncher(self)
        self._flightgear_view_container = FlightGearViewContainer()
        self._property_tree_panel = PropertyTreePanel()
        # Cached from the marker store each time markers change
        # (_refresh_markers) rather than re-querying the DB every telemetry
        # sample (10 Hz) just to filter out the emitter-kind markers.
        self._emitter_markers: list[MapMarker] = []
        # Session 54 - single shared source of truth for every airborne
        # emitter's persistent "E<n>" label + stable color (see
        # fgcore/mapping/emitter_identity.py's own module docstring for
        # why one shared instance, assigned in _register_airborne_emitter,
        # rather than map_view.py/emitters_panel.py each computing their
        # own independently). A fresh instance every app launch, matching
        # every other piece of per-session emitter state (this app clears
        # its whole map at every startup already).
        self._emitter_identity_registry = EmitterIdentityRegistry()
        self._map_panel.map_view.set_identity_registry(self._emitter_identity_registry)
        self._emitters_panel.set_identity_registry(self._emitter_identity_registry)
        self._patterns_panel.set_identity_registry(self._emitter_identity_registry)
        self._settings_store = AppSettingsStore(DB_PATH)
        # marker_id -> {"slot": int, "lat": float, "lon": float,
        # "altitude_ft": float, "heading_deg": float, "speed_kt": float} -
        # live state for airborne emitters (not persisted in MapMarker,
        # which only stores lat/lon - see EmittersPanel's edit-dialog
        # comment on this known limitation). Slots wrap around past
        # AIRBORNE_EMITTER_SLOT_COUNT - _REPLAY_RESERVED_SLOT_COUNT (24 -
        # 8 slots reserved for session replay's own ghosts, see
        # _REPLAY_GHOST_SLOT/_REPLAY_EMITTER_GHOST_SLOTS) - more than 24
        # concurrently live airborne emitters will share slots, a known
        # cap (raised from an original 8, session 16).
        self._airborne_emitter_state: dict[int, dict] = {}
        self._next_airborne_slot = 0
        # Session 55 - slot -> marker_id, so a command_timed event (which
        # only carries a slot number, via its "airborne_emitter_set:{slot}"
        # label) can be routed back to the right emitter's own state dict
        # for live per-emitter latency display. Slots can be shared past
        # the 24-emitter cap (see the comment above) - whichever emitter
        # currently owns a slot is whichever is most likely still relevant,
        # matching that same known limitation rather than a new one.
        self._airborne_slot_to_marker_id: dict[int, int] = {}
        # Session 57 - the fast/experimental UDP emitter-position feed
        # (see fgcore/network/udp_emitter_feed.py's own module docstring),
        # created on connect only when "Enable fast emitter position feed"
        # is on, torn down on disconnect - None means emitter positions
        # travel over telnet instead (the default, always-available path).
        self._emitter_feed_sender: UdpEmitterFeedSender | None = None
        # Session 55, user ask: "i want to know the delay in ms of data
        # shown live... how long it takes to send and receive packet and
        # elapsed final... for emitters and sut seperately". SUT's own
        # UDP telemetry latency (received_at is already stamped by
        # UdpTelemetryWorker - see models/telemetry.py) - packet_interval_ms
        # is meaningful computed right when a fresh sample arrives (_on_
        # sample); data age is NOT (it would always read ~0 there, since
        # you just received a sample) - that one is refreshed independently
        # on a timer (_poll_autopilot_state, already running at 1Hz whether
        # or not UDP telemetry itself is still flowing) so it actually
        # shows growing staleness if the feed stalls.
        self._last_sut_sample_received_at: float | None = None
        self._sut_packet_interval_ms: float | None = None
        # Last telnet round-trip time for any autopilot command NOT
        # targeting an airborne emitter (heading bug, speed/altitude hold,
        # KAP140, the 1Hz state poll, etc.) - one shared "how responsive is
        # FlightGear's telnet server right now" number for the SUT side,
        # since unlike emitters there's no single "the" SUT command to pick.
        self._last_ap_command_rtt_ms: float | None = None
        # Session 54 - which airborne emitter (if any) FlightGear's chase
        # view is currently following, so removing THAT specific emitter
        # can reset the view instead of leaving it pointed at a now-empty
        # slot (see _on_marker_remove_requested's own docstring for the
        # real bug this fixes). None means the default/cockpit view.
        self._chased_emitter_marker_id: int | None = None
        # marker_id -> the (lat, lon, altitude_ft, heading_deg, speed_kt)
        # tuple last actually written to emitter_samples - lets
        # _log_emitter_snapshot skip re-logging an emitter that hasn't
        # moved since its last snapshot (efficiency finding, code review:
        # a long session with several static/idle emitters was logging a
        # full row per emitter on every tick regardless of whether
        # anything changed - unlike ordinary telemetry, which is naturally
        # rate-limited by real UDP packet arrival). Cleared on
        # _on_session_started so a brand new session always gets at least
        # one fresh snapshot per currently-placed emitter, even one that
        # was already sitting motionless before Start Logging was clicked.
        self._last_logged_emitter_state: dict[int, tuple] = {}
        # marker_id -> time.time() the above was last actually written -
        # forces a re-log at least every _EMITTER_SNAPSHOT_KEEPALIVE_SEC
        # even when nothing changed (real bug found via code review: the
        # throttle above only ever logged the single tick an emitter went
        # idle and the single tick it next moved again, so replaying the
        # idle span in between linearly interpolated a slow spurious drift
        # between those two points instead of holding position exactly -
        # a periodic keepalive bounds that drift window instead of letting
        # it span an entire, potentially very long, idle period).
        self._last_logged_emitter_time: dict[int, float] = {}
        # Last-known main-aircraft lat/lon, or None before any telemetry has
        # arrived - lets PatternsPanel's "Use Aircraft Position" button read
        # a live value without subscribing to the telemetry stream itself.
        self._last_aircraft_position: tuple[float, float] | None = None
        # Last-known main-aircraft groundspeed, or None before any
        # telemetry has arrived (session 40) - lets _on_pattern_fly_with_
        # sut_requested decide whether the aircraft actually needs a
        # throttle push to get moving, or is already flying at real speed
        # and shouldn't have its throttle yanked toward a possibly very
        # different (even stall-inducing) configured pattern speed.
        self._last_aircraft_groundspeed_kt: float | None = None
        # Session 50 - see _set_active_target's own docstring: needed there
        # to gate its one-time INITIAL heading-bug engage the same way
        # _on_sample's own recurring engage is already gated (sessions
        # 43/44/48) - setting a waypoint while genuinely on the ground/too
        # low must not immediately bank the aircraft either, the exact
        # same hazard those sessions fixed for the recurring push.
        self._last_aircraft_on_ground: bool | None = None
        self._last_aircraft_agl_ft: float | None = None
        # Throttles the "Fly To" heading-bug push in _on_sample to ~1/sec
        # instead of every telemetry sample (10Hz by default) - a GA
        # aircraft's bearing to a distant target doesn't change fast enough
        # to need pushing more often than that, and matches the airborne
        # emitter tick's own 1Hz cadence (_AIRBORNE_EMITTER_TICK_INTERVAL_MS).
        self._last_heading_bug_push_time = 0.0
        # Session 44 - see _on_sample's plain Fly-To block for why this
        # exists: tracks whether the heading axis has already been
        # actively disengaged for the current grounded stretch (so it's
        # done once, not every tick), re-armed the moment telemetry
        # reports the aircraft airborne again.
        self._flyto_heading_disengaged_for_ground = False

        # Session replay (session 25, extended session 28 to also replay
        # every emitter present at the time - "everything should be shown
        # in replay", user's own ask). _replay_samples is the main
        # aircraft's own recorded trajectory (RecordedSample list, "t"
        # relative to the session's own first position-bearing sample, so
        # position 0 always means "the start of the flight" regardless of
        # when it was actually logged); _replay_emitter_trajectories is
        # {marker_id: {"kind", "name", "samples"}} for every emitter that
        # had at least one snapshot logged during that same session (see
        # MainWindow._log_emitter_snapshot for how those get recorded in
        # the first place - only sessions logged after session 28 have
        # any). _replay_position_sec is the current scrub/playhead
        # position, seconds since the start. See _on_replay_tick/
        # _apply_replay_position for how these turn into map positions and
        # (optionally) pushed FlightGear ghosts.
        self._replay_samples: list[RecordedSample] = []
        self._replay_emitter_trajectories: dict[int, dict] = {}
        self._replay_duration_sec = 0.0
        self._replay_position_sec = 0.0
        self._replay_speed = 1.0
        self._replay_playing = False
        self._replay_drive_flightgear = True
        # Unified ghost bookkeeping (session 28) - one map/set covers both
        # the main aircraft's own replay ghost (key _REPLAY_SUT_GHOST_KEY)
        # and every replayed emitter's (key = its real marker_id), so
        # _push_replay_ghost/_deactivate_replay_ghosts/reconnect-resync
        # only need to exist once, not once per ghost kind.
        # _replay_ghost_slots always has the SUT's own entry; emitter
        # entries are added by _on_replay_session_load_requested, capped
        # at len(_REPLAY_EMITTER_GHOST_SLOTS) - see its own comment for why
        # a replay with more distinct emitters than that still shows all
        # of them on the map, just not all as FlightGear ghosts.
        self._replay_ghost_slots: dict = {_REPLAY_SUT_GHOST_KEY: _REPLAY_GHOST_SLOT}
        self._replay_active_ghosts: set = set()
        self._replay_last_tick_time = 0.0
        self._replay_timer = QTimer(self)
        self._replay_timer.setInterval(_REPLAY_TICK_INTERVAL_MS)
        self._replay_timer.timeout.connect(self._on_replay_tick)

        # Set once Fly To (or a future "ILS approach" trigger) engages a
        # coupled approach - _on_sample watches telemetry for altitude AGL
        # dropping below ILS_APPROACH_DECISION_HEIGHT_AGL_FT and disengages
        # automatically. See AutopilotController.fly_ils_approach's
        # docstring for why this exists (no aircraft-generic flare logic).
        self._ils_approach_active = False

        self._marker_store = MarkerStore(DB_PATH)
        self._background_store = MapBackgroundStore(DB_PATH)
        # Bulk-preloaded reference data (fgcore/data/major_airports.csv),
        # always shown on the map alongside whatever the user has placed -
        # loaded once here rather than re-reading the CSV on every
        # _refresh_markers()/_lookup_airport_coords() call. Pushed to the
        # map once via set_reference_markers(), NOT folded into
        # _refresh_markers()'s own marker list - see that method's comment
        # for why (session 31 code review: hit-testing + hot-path issues).
        self._major_airports = load_major_airports()
        self._map_panel.set_reference_markers(self._major_airports)

        # Polls FlightGear's actual autopilot state over telnet while
        # connected, so the panel reflects reality instead of only the last
        # command we sent - see autopilot_panel.LIVE_POLL_PATHS. Started only
        # once AutopilotController.connected fires (not right after
        # .start()), so a failed telnet connect doesn't leave this quietly
        # queuing get_property() calls that nothing will ever consume.
        self._ap_poll_timer = QTimer(self)
        self._ap_poll_timer.setInterval(_AUTOPILOT_POLL_INTERVAL_MS)
        self._ap_poll_timer.timeout.connect(self._poll_autopilot_state)

        # Dead-reckons any airborne emitter with speed > 0 forward every
        # tick (fgcore/mapping/emitters.py::advance_airborne_position),
        # regardless of connection state - the local marker position still
        # advances (so the map glyph moves) even offline; the live
        # telnet push to FlightGear only happens while connected.
        self._airborne_emitter_timer = QTimer(self)
        self._airborne_emitter_timer.setInterval(_AIRBORNE_EMITTER_TICK_INTERVAL_MS)
        self._airborne_emitter_timer.timeout.connect(self._on_airborne_emitter_tick)
        self._airborne_emitter_timer.start()

        # Wrapped in lambdas rather than connected directly to the bound
        # methods: self._logger lives on its own QThread that runs a manual
        # queue.get() loop instead of a Qt event loop, so a direct
        # signal->bound-method connection resolves to a QueuedConnection
        # that never gets dispatched (nothing ever pumps that thread's Qt
        # event queue). Lambdas have no owning QObject for Qt to detect
        # thread affinity from, so the connection is direct/immediate
        # instead - same reasoning as the autopilot_panel wiring below.
        self._logging_panel.start_logging.connect(lambda name: self._logger.start_session(name))
        self._logging_panel.stop_logging.connect(lambda: self._logger.end_session())
        self._logging_panel.refresh_sessions_requested.connect(self._refresh_sessions)
        self._logging_panel.export_requested.connect(self._on_export_requested)

        self._replay_panel.refresh_sessions_requested.connect(self._refresh_sessions)
        self._replay_panel.session_load_requested.connect(self._on_replay_session_load_requested)
        self._replay_panel.drive_flightgear_toggled.connect(self._on_replay_drive_flightgear_toggled)
        # Transport controls live under the map (Flight tab), not this
        # panel - see replay_transport_bar.py's own module docstring.
        self._replay_transport_bar.play_requested.connect(self._on_replay_play_requested)
        self._replay_transport_bar.pause_requested.connect(self._on_replay_pause_requested)
        self._replay_transport_bar.stop_requested.connect(self._on_replay_stop_requested)
        self._replay_transport_bar.seek_requested.connect(self._on_replay_seek_requested)
        self._replay_transport_bar.skip_requested.connect(self._on_replay_skip_requested)
        self._replay_transport_bar.speed_changed.connect(self._on_replay_speed_changed)

        self._autopilot_panel.heading_apply.connect(self._on_heading_apply)
        self._autopilot_panel.altitude_apply.connect(self._on_altitude_apply)
        self._autopilot_panel.speed_apply.connect(
            lambda mode, target_path, v: self._autopilot
            and self._autopilot.set_axis_mode(SPEED_LOCK_PATH, mode, target_path, v)
        )
        self._autopilot_panel.custom_get_requested.connect(
            lambda path: self._autopilot and self._autopilot.get_property(path)
        )
        self._autopilot_panel.custom_set_requested.connect(
            lambda path, value: self._autopilot and self._autopilot.set_property(path, value)
        )

        self._map_panel.point_added_requested.connect(self._on_point_added)
        self._map_panel.emitter_added_requested.connect(self._on_emitter_added)
        self._map_panel.marker_remove_requested.connect(self._on_marker_remove_requested)
        # Session 33 follow-up (user ask: "remove pattern or clear
        # whenever we want for both sut and emitter") - map-based quick
        # access, reusing the exact same handlers the Patterns tab's own
        # Stop SUT Pattern / per-emitter stop already use.
        self._map_panel.sut_pattern_stop_requested.connect(self._on_clear_sut_pattern)
        self._map_panel.emitter_pattern_stop_requested.connect(self._on_airborne_route_stop)
        self._map_panel.background_changed.connect(self._on_background_changed)
        self._map_panel.pattern_context_requested.connect(self._on_pattern_context_requested)

        self._navigation_panel.clear_target_clicked.connect(self._on_clear_target)

        self._route_manager_panel.departure_set_requested.connect(self._on_route_departure_set)
        self._route_manager_panel.destination_set_requested.connect(self._on_route_destination_set)
        self._route_manager_panel.cruise_set_requested.connect(self._on_route_cruise_set)
        self._route_manager_panel.waypoint_command_requested.connect(
            lambda cmd: self._autopilot and self._autopilot.route_manager_input(cmd)
        )
        self._route_manager_panel.activate_requested.connect(
            lambda active: self._autopilot and self._autopilot.set_route_active(active)
        )
        self._route_manager_panel.refresh_requested.connect(self._on_route_refresh)
        self._route_manager_panel.ils_approach_requested.connect(self._on_ils_approach_requested)

        self._emitters_panel.fg_home_path_changed.connect(self._on_fg_home_path_changed)
        self._emitters_panel.emitter_model_path_changed.connect(self._on_emitter_model_path_changed)
        self._emitters_panel.emitter_chase_view_enabled_changed.connect(self._on_emitter_chase_view_enabled_changed)
        self._emitters_panel.emitter_feed_enabled_changed.connect(self._on_emitter_feed_enabled_changed)
        self._emitters_panel.install_script_requested.connect(self._on_install_emitter_script_requested)
        self._emitters_panel.airborne_emitter_edited.connect(self._on_airborne_emitter_edited)
        self._emitters_panel.airborne_route_set.connect(self._on_airborne_route_set)
        self._emitters_panel.airborne_route_start.connect(self._on_airborne_route_start)
        self._emitters_panel.airborne_route_stop.connect(self._on_airborne_route_stop)
        self._emitters_panel.airborne_emitter_view_requested.connect(self._on_airborne_emitter_view_requested)
        self._emitters_panel.airborne_emitter_view_stop_requested.connect(self._on_airborne_emitter_view_stop_requested)
        self._emitters_panel.set_fg_home_path(self._settings_store.get_fg_home_path())
        self._emitters_panel.set_emitter_model_path(self._settings_store.get_emitter_model_path())
        self._emitters_panel.set_emitter_chase_view_enabled(self._settings_store.get_emitter_chase_view_enabled())
        self._emitters_panel.set_emitter_feed_enabled(self._settings_store.get_emitter_feed_enabled())

        # "Add Route Waypoint To" (session 20/21; opened up to every
        # airborne emitter regardless of dialog state in a later fix, per
        # user report - lets ANY already-placed airborne emitter's route
        # be built by right-clicking the map instead of hand-typing
        # lat/lon into its control dialog, without first needing to
        # manually open that dialog). The provider is queried fresh on
        # every right-click (see MapView.contextMenuEvent), so it always
        # reflects whichever airborne emitters currently exist.
        self._map_panel.set_route_waypoint_targets_provider(self._emitters_panel.airborne_emitter_names)
        self._map_panel.emitter_waypoint_context_requested.connect(self._emitters_panel.add_route_waypoint)

        self._patterns_panel.pattern_start_requested.connect(self._on_pattern_start_requested)
        self._patterns_panel.pattern_fly_with_sut_requested.connect(self._on_pattern_fly_with_sut_requested)
        self._patterns_panel.open_control_dialog_requested.connect(self._emitters_panel.open_control_dialog_for_marker)
        self._patterns_panel.sut_pattern_stop_requested.connect(self._on_clear_sut_pattern)
        self._patterns_panel.all_emitter_patterns_clear_requested.connect(self._on_clear_all_emitter_patterns)
        self._patterns_panel.set_aircraft_position_provider(lambda: self._last_aircraft_position)

        self._environment_panel.unlimited_fuel_toggled.connect(
            lambda enabled: self._autopilot and self._autopilot.set_unlimited_fuel(enabled)
        )
        self._environment_panel.refuel_requested.connect(
            lambda: self._autopilot and self._autopilot.refuel_all_tanks()
        )
        self._environment_panel.manual_weather_toggled.connect(
            lambda enabled: self._autopilot and self._autopilot.set_manual_weather(enabled)
        )
        self._environment_panel.wind_apply_requested.connect(
            lambda speed_kt, from_hdg: self._autopilot and self._autopilot.set_wind(speed_kt, from_hdg)
        )
        self._environment_panel.visibility_apply_requested.connect(
            lambda visibility_m: self._autopilot and self._autopilot.set_visibility(visibility_m)
        )
        self._environment_panel.atmosphere_apply_requested.connect(
            lambda temp_c, pressure_inhg: self._autopilot and self._autopilot.set_atmosphere(temp_c, pressure_inhg)
        )
        self._environment_panel.turbulence_apply_requested.connect(
            lambda magnitude: self._autopilot and self._autopilot.set_turbulence(magnitude)
        )
        self._environment_panel.clouds_apply_requested.connect(
            lambda layers: self._autopilot and self._autopilot.set_cloud_layers(layers)
        )
        self._environment_panel.clear_clouds_requested.connect(
            lambda: self._autopilot and self._autopilot.clear_all_clouds()
        )
        self._environment_panel.time_of_day_requested.connect(self._on_time_of_day_requested)

        self._flightgear_launcher_panel.fgfs_path_changed.connect(self._settings_store.set_fgfs_exe_path)
        self._flightgear_launcher_panel.fg_root_path_changed.connect(self._settings_store.set_fg_root_path)
        # Re-scan for aircraft whenever either search path changes, so the
        # picker reflects reality instead of going stale the moment FG_ROOT
        # or the custom folder is edited.
        self._flightgear_launcher_panel.fg_root_path_changed.connect(lambda _path: self._refresh_available_aircraft())
        self._flightgear_launcher_panel.terrasync_dir_path_changed.connect(
            self._settings_store.set_terrasync_dir_path
        )
        self._flightgear_launcher_panel.airport_changed.connect(self._settings_store.set_default_airport)
        self._flightgear_launcher_panel.aircraft_changed.connect(self._settings_store.set_aircraft_id)
        self._flightgear_launcher_panel.custom_aircraft_dir_changed.connect(self._settings_store.set_custom_aircraft_dir)
        self._flightgear_launcher_panel.custom_aircraft_dir_changed.connect(lambda _path: self._refresh_available_aircraft())
        self._flightgear_launcher_panel.refresh_aircraft_requested.connect(self._refresh_available_aircraft)
        self._flightgear_launcher_panel.auto_start_engine_changed.connect(
            self._settings_store.set_auto_start_engine_enabled
        )
        self._flightgear_launcher_panel.launch_requested.connect(self._on_flightgear_launch_requested)
        self._flightgear_launcher_panel.stop_requested.connect(self._flightgear_launcher.stop)
        self._flightgear_launcher_panel.set_fgfs_path(self._settings_store.get_fgfs_exe_path())
        self._flightgear_launcher_panel.set_fg_root_path(self._settings_store.get_fg_root_path())
        self._flightgear_launcher_panel.set_terrasync_dir_path(self._settings_store.get_terrasync_dir_path())
        self._flightgear_launcher_panel.set_airport(self._settings_store.get_default_airport())
        self._flightgear_launcher_panel.set_custom_aircraft_dir(self._settings_store.get_custom_aircraft_dir())
        self._flightgear_launcher_panel.set_auto_start_engine_enabled(self._settings_store.get_auto_start_engine_enabled())
        self._refresh_available_aircraft()
        self._flightgear_launcher.status_changed.connect(self._flightgear_launcher_panel.set_status)
        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)
        self._flightgear_launcher.process_error.connect(self._on_error)
        self._flightgear_launcher.render_window_found.connect(self._on_flightgear_render_window_found)

        self._property_tree_panel.children_requested.connect(
            lambda path: self._autopilot and self._autopilot.list_property_children(path)
        )
        self._property_tree_panel.leaf_double_clicked.connect(
            lambda path, _value: self._autopilot_panel.set_custom_path(path)
        )

        self.setCentralWidget(self._build_central_widget())

        screenshot_button = QPushButton("Screenshot")
        screenshot_button.setToolTip("Save a screenshot of the whole window")
        screenshot_button.clicked.connect(self._on_screenshot_clicked)
        self.statusBar().addPermanentWidget(screenshot_button)

        self.statusBar().showMessage("Not connected")
        self._refresh_sessions()
        # User's explicit ask: "whenever we launch the app map points
        # previously set should get removed for a neat new session" - map
        # markers (waypoints, static/airborne/marine/ship emitters alike)
        # used to persist across restarts via MarkerStore/map_markers, the
        # same way flight logging sessions do; now wiped once at startup,
        # before the (now-empty) load below, so every launch starts from a
        # clean map. Flight log sessions/telemetry themselves are
        # untouched - only map_markers is cleared.
        self._marker_store.remove_all()
        self._refresh_markers()
        self._load_persisted_background()

    # -- top-level layout ---------------------------------------------------

    def _build_central_widget(self) -> QWidget:
        # Five tabs (session 16 introduced four, session 18 added the
        # fifth - replaces the old two-tab Flight/Panels split, which the
        # user found cluttered once the launcher controls and eight
        # collapsible sections were all competing for the same space):
        # "Flight" is now JUST the map/FlightGear view, full width,
        # nothing else - the launcher controls moved out entirely, per the
        # user's own explicit ask to "keep the map and flight gear view in
        # the same tab and shift the rest to another main tab". "Aircraft
        # (SUT)" groups everything about the main, user-controlled aircraft
        # - launch controls, live telemetry, autopilot, navigation, route
        # manager - "a separate panel for the main sut where it will be
        # easier to see what its doing". "Emitters" groups everything
        # about the simulated targets - the Emitters and Patterns sections,
        # previously mixed in with the aircraft's own panels. "Fuel &
        # Weather" (session 18) is the user's own explicit ask for
        # "another tab for where we can add unlimited fuel and do all
        # other weather controls through there". "System" groups the
        # diagnostic/lower-level tools - Property Tree (the generic
        # "access anything from FlightGear" escape hatch), Data Logging,
        # Console - things you reach for occasionally, not while actively
        # flying. The connection bar stays pinned above all five tabs
        # since connect/disconnect status is relevant regardless of which
        # tab is active.
        tabs = QTabWidget()
        tabs.addTab(self._build_flight_tab(), "Flight")
        tabs.addTab(self._build_aircraft_tab(), "Aircraft (SUT)")
        tabs.addTab(self._build_emitters_tab(), "Emitters")
        tabs.addTab(self._build_environment_tab(), "Fuel && Weather")
        tabs.addTab(self._build_system_tab(), "System")
        self._tabs = tabs

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self._connection_bar, stretch=0)
        layout.addWidget(tabs, stretch=1)
        return central

    def _build_flight_tab(self) -> QWidget:
        # Map and the embedded FlightGear view can't both be visible at
        # once - Qt's createWindowContainer docs are explicit that nothing
        # can be drawn on top of an embedded foreign window, so this is a
        # toggle between two full-size views rather than a split, per the
        # user's own choice when this was raised. Same exclusive-checkable-
        # button-pair pattern this file's own history already used for its
        # session-12-increment-1 two-screen layout.
        self._map_view_button = QPushButton("Map")
        self._map_view_button.setObjectName("screenSwitchButton")
        self._map_view_button.setCheckable(True)
        self._map_view_button.setChecked(True)
        self._flightgear_view_button = QPushButton("FlightGear View")
        self._flightgear_view_button.setObjectName("screenSwitchButton")
        self._flightgear_view_button.setCheckable(True)
        # Third peer of Map/FlightGear View (session 28, user's own ask:
        # "put the replay under flight next to map tab so it will be easy
        # to access") - previously the session picker/Load/Drive-FlightGear
        # setup only lived in the System tab, a real trip away from where
        # you'd actually want it. Selecting this swaps the same content
        # area to ReplayPanel; the transport bar below stays visible no
        # matter which of the three is selected, so switching back to
        # "Map" after loading a session is the only extra step needed to
        # actually watch it play.
        self._replay_view_button = QPushButton("Replay")
        self._replay_view_button.setObjectName("screenSwitchButton")
        self._replay_view_button.setCheckable(True)
        view_button_group = QButtonGroup(self)
        view_button_group.setExclusive(True)
        view_button_group.addButton(self._map_view_button)
        view_button_group.addButton(self._flightgear_view_button)
        view_button_group.addButton(self._replay_view_button)
        view_button_group.buttonToggled.connect(self._on_view_toggle_changed)

        toggle_row = QHBoxLayout()
        toggle_row.addWidget(self._map_view_button)
        toggle_row.addWidget(self._flightgear_view_button)
        toggle_row.addWidget(self._replay_view_button)
        toggle_row.addStretch(1)

        self._flight_view_stack = QStackedWidget()
        self._flight_view_stack.addWidget(self._map_panel)
        self._flight_view_stack.addWidget(self._flightgear_view_container)
        self._flight_view_stack.addWidget(self._replay_panel)

        # "Add launch button in flight gear view down below" (session 19,
        # user's own words) - a compact Launch/Stop bar pinned under the
        # Map/FlightGear View stack, so switching to the FlightGear View
        # (or just flying) never needs a trip to the Aircraft (SUT) tab's
        # full launcher panel just to start/stop FlightGear. Drives the
        # exact same FlightGearLauncher/_on_flightgear_launch_requested
        # path that panel's own Launch/Stop buttons do - paths/aircraft
        # are still configured there (one-time setup), this is purely a
        # second, more convenient trigger for the same action.
        self._flight_tab_launch_button = QPushButton("Launch FlightGear")
        self._flight_tab_launch_button.setObjectName("primaryButton")
        self._flight_tab_launch_button.clicked.connect(self._on_flightgear_launch_requested)
        self._flight_tab_stop_button = QPushButton("Stop")
        self._flight_tab_stop_button.setEnabled(False)
        self._flight_tab_stop_button.clicked.connect(self._flightgear_launcher.stop)
        self._flight_tab_status_label = QLabel("Not Running")
        self._flight_tab_status_label.setObjectName("apLiveReadout")

        launch_bar = QHBoxLayout()
        launch_bar.addWidget(QLabel("FlightGear:"))
        launch_bar.addWidget(self._flight_tab_status_label)
        launch_bar.addStretch(1)
        launch_bar.addWidget(self._flight_tab_launch_button)
        launch_bar.addWidget(self._flight_tab_stop_button)

        flight_tab = QWidget()
        layout = QVBoxLayout(flight_tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(toggle_row)
        layout.addWidget(self._flight_view_stack, stretch=1)
        # Docked directly under the map/view stack, above the FlightGear
        # launch bar (session 27, user's own ask: "the play system... come
        # under the map... play pause forward backward and stop") - the
        # actual playback controls belong next to what they're controlling
        # rather than tucked away in the System tab, which keeps only the
        # one-time "pick a session and load it" setup (see replay_panel.py/
        # replay_transport_bar.py's own module docstrings for the split).
        layout.addWidget(self._replay_transport_bar)
        layout.addLayout(launch_bar)
        return flight_tab

    def _build_sections_tab(self, sections: list[tuple[str, QWidget, bool]]) -> QWidget:
        """Shared "collapsible sections in a vertical scroll area" layout -
        used by the three panel-grouping tabs below (Aircraft/Emitters/
        System) so they stay visually consistent without repeating the
        QScrollArea boilerplate three times. sections is (title, widget,
        start_expanded)."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(4, 4, 4, 4)
        for title, body, start_expanded in sections:
            layout.addWidget(CollapsibleSection(title, body, start_expanded=start_expanded))
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        return scroll

    def _build_aircraft_tab(self) -> QWidget:
        """"A separate panel for the main SUT" (session 16) - launch
        controls plus everything that shows/drives the main aircraft's own
        state, grouped together instead of spread across the old Flight
        tab (launcher) and Panels tab (telemetry/autopilot/navigation/route
        manager)."""
        return self._build_sections_tab([
            ("FlightGear Launch", self._flightgear_launcher_panel, True),
            ("Telemetry", self._telemetry_panel, True),
            ("Autopilot", self._autopilot_panel, True),
            ("Navigation", self._navigation_panel, True),
            ("Route Manager", self._route_manager_panel, False),
        ])

    def _build_emitters_tab(self) -> QWidget:
        """Everything about the simulated targets, separate from the main
        aircraft's own tab (session 16)."""
        return self._build_sections_tab([
            ("Emitters", self._emitters_panel, True),
            ("Patterns", self._patterns_panel, True),
        ])

    def _build_environment_tab(self) -> QWidget:
        """"Another tab for where we can add unlimited fuel and do all
        other weather controls through there" (session 18, user's own
        words) - a single section since EnvironmentPanel is already one
        cohesive form, just wrapped in the same scrollable-tab convention
        as every other tab."""
        return self._build_sections_tab([
            ("Fuel && Weather", self._environment_panel, True),
        ])

    def _build_system_tab(self) -> QWidget:
        """Diagnostic/lower-level tools, reached for occasionally rather
        than while actively flying (session 16) - Property Tree in
        particular is the generic "get/set/browse any FlightGear property"
        escape hatch, given its own more visible home here instead of
        being one of eight items buried in a single long scroll. Replay
        moved out to the Flight tab (session 28, user's own ask for easier
        access) - it's a third peer of Map/FlightGear View there now, not
        a section here."""
        return self._build_sections_tab([
            ("Property Tree", self._property_tree_panel, True),
            ("Data Logging", self._logging_panel, False),
            ("Console", self._console_panel, False),
        ])

    # -- connection lifecycle -------------------------------------------------

    def _on_connect_clicked(self) -> None:
        if self._telemetry_receiver is not None:
            self._disconnect()
        else:
            self._connect()

    def _connect(self) -> None:
        host = self._connection_bar.host_edit.text().strip()
        udp_port = self._connection_bar.udp_port_spin.value()
        telnet_port = self._connection_bar.telnet_port_spin.value()

        self._telemetry_receiver = UdpTelemetryReceiver(host, udp_port)
        self._telemetry_receiver.sample_received.connect(self._on_sample)
        self._telemetry_receiver.error.connect(self._on_error)
        self._telemetry_receiver.status.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
        self._telemetry_receiver.start()

        self._autopilot = AutopilotController(host, telnet_port, DEFAULT_SETTINGS.telnet_timeout_sec)
        self._autopilot.error.connect(self._on_error)
        self._autopilot.connected.connect(self._on_autopilot_connected)
        self._autopilot.property_result.connect(self._on_autopilot_property_result)
        # Session 55, user ask: "i want to know the delay in ms of data
        # shown live... for emitters and sut seperately" - command_timed
        # already existed (real per-command telnet round-trip time,
        # measured wrapping the actual socket call - see its own emit-site
        # docstring) but had zero consumers anywhere since the old
        # Performance tab it was built for was removed in session 12.
        self._autopilot.command_timed.connect(self._on_command_timed)
        self._autopilot.start()

        # Session 57 - the fast/experimental UDP emitter-position feed,
        # opt-in (see fgcore/network/udp_emitter_feed.py's own module
        # docstring). Created only when the setting is on; every emitter-
        # position call site checks self._emitter_feed_sender rather than
        # re-reading the setting each time, so a mid-session toggle only
        # takes effect on the next reconnect, same as chase view already
        # requires a FlightGear restart to take effect.
        if self._settings_store.get_emitter_feed_enabled():
            self._emitter_feed_sender = UdpEmitterFeedSender(host, DEFAULT_SETTINGS.emitter_feed_udp_port)

        self._connection_bar.connect_button.setText("Disconnect")
        self._connection_bar.host_edit.setEnabled(False)
        self._connection_bar.udp_port_spin.setEnabled(False)
        self._connection_bar.telnet_port_spin.setEnabled(False)

    def _disconnect(self) -> None:
        # Sent while the connection still exists, not after - real bug
        # found live (session 25 code review): disconnecting used to tear
        # down self._autopilot without ever telling FlightGear to park the
        # replay ghost, leaving it stuck at its last position in an
        # otherwise still-running FlightGear session (the exact "stuck
        # emitter" bug class session 22 fixed for real emitters, just not
        # yet covered here). Map-only replay playback itself is left
        # running - only the FlightGear-side ghost needs clearing, since
        # replay is explicitly designed to keep working without a live
        # connection.
        self._deactivate_replay_ghosts()
        self._ap_poll_timer.stop()
        if self._telemetry_receiver is not None:
            self._telemetry_receiver.stop()
            self._telemetry_receiver = None
        if self._autopilot is not None:
            self._autopilot.stop()
            self._autopilot = None
        if self._emitter_feed_sender is not None:
            self._emitter_feed_sender.close()
            self._emitter_feed_sender = None
        # Session 54 - a chase-view selection is meaningless without the
        # connection that set it (the next connection gets a fresh
        # AutopilotController either way), and leaving it set would make
        # _on_marker_remove_requested try to "stop viewing" through an
        # autopilot that no longer exists (harmless - that method already
        # no-ops when self._autopilot is None - but stale state serving no
        # purpose is worth clearing on principle).
        self._chased_emitter_marker_id = None

        self._telemetry_panel.clear()
        self._autopilot_panel.clear_live_state()
        self._emitters_panel.clear()
        self._last_aircraft_position = None
        self._last_aircraft_groundspeed_kt = None
        self._last_aircraft_on_ground = None
        self._last_aircraft_agl_ft = None
        # Session 55 - a new connection starts its own latency history
        # from scratch rather than diffing against a stale timestamp from
        # the previous session.
        self._last_sut_sample_received_at = None
        self._sut_packet_interval_ms = None
        self._last_ap_command_rtt_ms = None
        self._property_tree_panel.reset_root()
        # A trail spanning a disconnect would otherwise draw a straight
        # line jump between the old and new session's positions the next
        # time telemetry starts flowing - a fresh trail per connection is
        # less confusing than trying to bridge that gap. Same reasoning
        # extends to every emitter's own trail (session 19).
        self._map_panel.map_view.clear_trail()
        self._map_panel.map_view.clear_all_emitter_trails()
        self._ils_approach_active = False
        self._route_manager_panel.set_ils_approach_active(False)
        self._connection_bar.connect_button.setText("Connect")
        self._connection_bar.host_edit.setEnabled(True)
        self._connection_bar.udp_port_spin.setEnabled(True)
        self._connection_bar.telnet_port_spin.setEnabled(True)
        self.statusBar().showMessage("Not connected")

    # -- telemetry / logging --------------------------------------------------

    def _on_sample(self, sample: TelemetrySample) -> None:
        self._last_aircraft_position = (sample.latitude_deg, sample.longitude_deg)
        self._last_aircraft_groundspeed_kt = sample.groundspeed_kt
        self._last_aircraft_on_ground = sample.on_ground
        self._last_aircraft_agl_ft = sample.altitude_agl_ft
        # Session 55 - real time between consecutive UDP packets actually
        # arriving (sample.received_at is stamped by UdpTelemetryWorker at
        # the moment recvfrom() returns - see models/telemetry.py), not an
        # assumed/nominal rate. First sample of a connection has nothing to
        # diff against yet.
        if self._last_sut_sample_received_at is not None:
            self._sut_packet_interval_ms = (sample.received_at - self._last_sut_sample_received_at) * 1000.0
        self._last_sut_sample_received_at = sample.received_at
        self._refresh_sut_latency_display()
        self._telemetry_panel.update_sample(sample)
        self._logger.log_sample(sample)
        self._map_panel.map_view.set_aircraft_position(
            sample.latitude_deg, sample.longitude_deg, sample.heading_deg
        )
        if self._emitter_markers:
            self._emitters_panel.refresh(
                compute_emitter_readings(
                    sample.latitude_deg, sample.longitude_deg, sample.heading_deg, self._emitter_markers
                ),
                self._airborne_emitter_state,
            )
        if self._active_target is not None:
            tgt_lat, tgt_lon, tgt_name, _tgt_marker_id = self._active_target
            bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, tgt_lat, tgt_lon)
            distance_km = haversine_distance_km(sample.latitude_deg, sample.longitude_deg, tgt_lat, tgt_lon)
            heading_error = angle_diff_deg(sample.heading_deg, bearing)
            # Keep the aircraft actually turning toward the target as it
            # (and the aircraft) move - see _set_active_target's docstring
            # for why this exists. Throttled to ~1/sec (not every telemetry
            # sample) via _last_heading_bug_push_time.
            #
            # Re-runs the FULL engage sequence every tick (not just a bare
            # HEADING_BUG_PATH set) - deliberately, found live (session 16):
            # the KAP 140 runs a ~10-real-second self-test after power-on
            # before it's even usable, and on this specific aircraft's KAP
            # 140 config can additionally get stuck needing a one-time BARO
            # button press (see _kap140_activate's docstring) - so the very
            # first engage attempt, fired the moment a waypoint is placed
            # (likely well before self-test completes on a just-launched
            # aircraft), can genuinely have nothing to press yet. Re-running
            # the whole thing every ~1s is what makes this self-healing:
            # once self-test naturally finishes, the next tick's call
            # actually catches the panel in a pressable state and completes
            # activation, without either polling for "is it ready yet"
            # separately or the user needing to notice and retry manually.
            # Cheap to repeat once already active - _kap140_activate only
            # sleeps on the one tick where a transition actually fires.
            #
            # Session 43/44: also gated on not sample.on_ground now - see
            # the SUT pattern guidance's own identical fix/docstring below
            # for the live-diagnosed mechanism (Heading Bug steers by
            # banking, which is meaningless with weight on wheels and was
            # found driving a real aircraft into a continuous ground spin/
            # fight instead). Same risk here for a plain Fly-To started/
            # still active while grounded. Session 44 correction: merely
            # skipping the push isn't enough if Heading Bug was already
            # engaged before touchdown - actively disengage it (once per
            # grounded stretch) rather than leaving a stale target armed.
            # Session 48 correction: on_ground alone can read false for one
            # noisy bounce while still essentially skimming the ground - see
            # _SUT_PATTERN_SAFE_AGL_FT's own comment for the live-diagnosed
            # crash this caused (Heading Bug re-engaging into a hard bank
            # the instant weight-on-wheels blipped false at ~7-8ft AGL).
            # Also requires a real altitude_agl_ft margin before trusting
            # "airborne" enough to re-engage.
            if self._autopilot is not None:
                if sample.on_ground or sample.altitude_agl_ft < _SUT_PATTERN_SAFE_AGL_FT:
                    if not self._flyto_heading_disengaged_for_ground:
                        self._autopilot.set_axis_mode(HEADING_LOCK_PATH, "", None, None)
                        self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Off", 0.0)
                        self._flyto_heading_disengaged_for_ground = True
                else:
                    self._flyto_heading_disengaged_for_ground = False
                    if time.monotonic() - self._last_heading_bug_push_time >= 1.0:
                        self._engage_fly_to_heading(bearing)
            # 1 kt = 1.852 km/h - below ~1 kt groundspeed there's no
            # meaningful ETA, so show "--" instead of a huge/divide-by-
            # near-zero number.
            eta_min = (distance_km / (sample.groundspeed_kt * 1.852)) * 60.0 if sample.groundspeed_kt > 1.0 else None
            self._navigation_panel.update_live(bearing, distance_km, eta_min, heading_error)
            if distance_km <= _TARGET_ARRIVAL_THRESHOLD_KM and not self._target_arrived_notified:
                self._target_arrived_notified = True
                self.statusBar().showMessage(f"Reached {tgt_name} - within {distance_km * 1000:.0f} m", 8000)
                if self._waypoint_queue:
                    # More waypoints were added while this one was still
                    # being flown to - advance tracking to the next one in
                    # the order they were added, same as FlightGear's own
                    # route manager (every waypoint was already appended
                    # to its route regardless of this queue) is doing.
                    self._set_active_target(*self._waypoint_queue.pop(0))
                else:
                    # REAL BUG found live (user report): with nothing left
                    # queued, self._active_target used to just stay set to
                    # the point already reached - the block above kept
                    # recomputing "bearing" toward that same fixed point
                    # and re-engaging Heading Bug toward it every ~1s
                    # FOREVER, with no notion of "arrived, stop navigating".
                    # A fast aircraft doesn't stop at a point - it flies
                    # through it, and once past, the live bearing swings
                    # toward "behind you", so the autopilot kept commanding
                    # a turn back around - which for a moving aircraft
                    # naturally settles into continuously orbiting the
                    # target instead of ever leveling out, exactly matching
                    # a sustained non-zero bank angle that never resolves
                    # to wings-level. Clearing the target here (same
                    # "Clear Target" button the Navigation panel already
                    # has) stops the recomputation/re-engage - the autopilot
                    # keeps flying whatever heading it was last actually
                    # given (wings level, not a hard disengage), instead of
                    # continuing to chase a point already behind it.
                    self._on_clear_target()
        elif self._sut_pattern is not None:
            self._update_sut_pattern_guidance(sample)
        if self._ils_approach_active and sample.altitude_agl_ft <= ILS_APPROACH_DECISION_HEIGHT_AGL_FT:
            # Safety floor - see AutopilotController.fly_ils_approach's
            # docstring: the generic autopilot has no flare/touchdown logic
            # for most aircraft, so this hands control back before it would
            # otherwise fly the glideslope into the runway.
            self._on_ils_approach_requested(False)
            self._route_manager_panel.set_ils_approach_active(False)
            self.statusBar().showMessage(
                f"ILS approach disengaged at {sample.altitude_agl_ft:.0f} ft AGL - you have control", 8000
            )

    def _on_session_started(self, session_id: int, name: str) -> None:
        self._logging_panel.on_logging_started(session_id, name)
        # Forces at least one fresh emitter_samples row per currently-
        # placed emitter for this new session, even a static one whose
        # state hasn't changed since before Start Logging was clicked -
        # see _last_logged_emitter_state's own comment.
        self._last_logged_emitter_state = {}
        self._last_logged_emitter_time = {}

    def _on_session_ended(self, session_id: int) -> None:
        self._logging_panel.on_logging_stopped()
        self._refresh_sessions()
        # Overrides set_sessions' own "restore whatever was selected
        # before" behavior for this one refresh - see select_session's own
        # docstring for the regression this fixes.
        self._logging_panel.select_session(session_id)

    def _refresh_sessions(self) -> None:
        if not DB_PATH.exists():
            self._logging_panel.set_sessions([])
            self._replay_panel.set_sessions([])
            return
        conn = database.connect(DB_PATH)
        try:
            sessions = database.list_sessions(conn)
        finally:
            conn.close()
        labeled = [(row["id"], f"#{row['id']}  {row['name']}") for row in sessions]
        self._logging_panel.set_sessions(labeled)
        # Same session list feeds Replay's own picker (session 25) - one
        # query serves both rather than each panel re-fetching the same
        # rows independently.
        self._replay_panel.set_sessions(labeled)

    def _on_export_requested(self, session_id: int, fmt: str, out_path: str) -> None:
        try:
            if fmt == "csv":
                result = exporters.export_csv(DB_PATH, session_id, out_path)
            elif fmt == "excel":
                result = exporters.export_excel(DB_PATH, session_id, out_path)
            else:
                result = exporters.export_text(DB_PATH, session_id, out_path)
        except Exception as exc:  # noqa: BLE001 - surface any export failure to the user
            logger.exception("Export failed (session %s, format %s)", session_id, fmt)
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        # Session 37 - export_* now also cover emitter snapshots and a
        # dedicated turn-analysis breakdown (see exporters.py's own header
        # comment for why). Excel folds those into extra sheets of the same
        # file (nothing more to say); CSV/text write separate companion
        # files instead, so this message says exactly what else was
        # written - the "or else the user has to know what is different"
        # half of the user's own ask.
        message = f"Exported {result.primary_count} telemetry samples to:\n{out_path}"
        if fmt == "excel":
            # Session 60, user ask: "all emitter should individually be
            # logged in excel" - export_excel now gives each emitter its
            # own sheet (was one shared "Emitters" sheet) - see
            # exporters.py's own comment on this.
            if result.emitter_count:
                message += f"\n\n+ {result.emitter_count} emitter snapshots, one sheet per emitter"
            if result.pattern_event_count:
                message += f"\n+ {result.pattern_event_count} pattern start/stop events on the 'Pattern Events' sheet"
            if result.turn_count:
                message += f"\n+ {result.turn_count} turning-moment rows on the 'Turn Analysis' sheet"
        else:
            suffix = Path(out_path).suffix
            for extra_path in result.extra_files:
                if extra_path.endswith(f"_turns{suffix}"):
                    message += f"\n\n+ {result.turn_count} turning-moment rows in a separate file:\n{extra_path}"
                elif extra_path.endswith(f"_patterns{suffix}"):
                    message += f"\n\n+ {result.pattern_event_count} pattern start/stop events in a separate file:\n{extra_path}"
                else:
                    message += f"\n\n+ emitter snapshots in a separate file (one per emitter):\n{extra_path}"
        QMessageBox.information(self, "Export complete", message)

    # -- session replay (session 25) -------------------------------------------

    def _on_replay_session_load_requested(self, session_id: int) -> None:
        """Fetches session_id's telemetry AND emitter snapshots (read-only
        - never writes a row) and lays both out for playback:
        _replay_samples is the main aircraft's own recorded trajectory,
        _replay_emitter_trajectories is one per emitter that was present
        at the time (session 28, user's own ask: "it should automatically
        place the emitters that were played... everything should be shown
        in replay") - both use "t" = seconds since the session's own first
        *position-bearing* telemetry sample, so position 0 always means
        "the start of that flight" for every trajectory alike, and they
        stay correctly synchronized with each other regardless of when
        each was actually logged in the real world.

        A session logged before session 28 simply has no emitter_samples
        rows at all - it replays exactly as it always did, just the main
        aircraft, nothing missing or broken about it.

        REAL BUG found live (session 25 code review): "t" used to be
        measured from rows[0]'s wall_time - the very first logged
        telemetry row, before filtering out rows with no position
        (latitude_deg/longitude_deg can be NULL, e.g. a sample logged in
        the brief window right after Start Logging but before the first
        telemetry packet arrived). If that first row had no position,
        every kept sample's own "t" ended up shifted positive of zero, so
        evaluating position_sec=0.0 (the very first thing _apply_replay_
        position(0.0) does right after loading) fell *before* the first
        real sample - interpolation extrapolated backward past it (a
        negative fraction) instead of clamping there. Computing start_time
        from the first already-filtered sample instead means "t"=0 is
        always exactly the first real position, never negative."""
        self._on_replay_stop_requested()
        conn = database.connect(DB_PATH)
        try:
            rows = database.fetch_session_samples(conn, session_id)
            emitter_rows = database.fetch_session_emitter_samples(conn, session_id)
        finally:
            conn.close()

        valid_rows = [row for row in rows if row["latitude_deg"] is not None and row["longitude_deg"] is not None]
        # start_time anchors every trajectory's own "t" (aircraft's AND
        # every emitter's) to the same zero point. Prefer the aircraft's
        # own first real position sample (matches every other session's
        # replay), but fall back to the earliest emitter sample when the
        # aircraft has none at all - see the "aircraft never got a real fix
        # this session" case below, found via code review: a session
        # logged with emitters running a pattern but the aircraft's own
        # FlightGear connection never established (or its telemetry never
        # got a position, e.g. still on the runway with GPS not yet valid)
        # used to make the ENTIRE session unreplayable, discarding
        # perfectly good emitter data before it was even looked at -
        # directly against the user's own "everything should be shown in
        # replay" ask.
        if valid_rows:
            start_time = valid_rows[0]["wall_time"]
        elif emitter_rows:
            start_time = min(row["wall_time"] for row in emitter_rows)
        else:
            start_time = 0.0
        samples = [
            RecordedSample(
                t=row["wall_time"] - start_time,
                lat=row["latitude_deg"],
                lon=row["longitude_deg"],
                altitude_ft=row["altitude_ft"] or 0.0,
                heading_deg=row["heading_deg"] or 0.0,
                speed_kt=row["groundspeed_kt"] or 0.0,
            )
            for row in valid_rows
        ]

        # Grouped by marker_id, in the order the SQL's own "ORDER BY
        # marker_id, wall_time" already delivers them - deterministic, so
        # the same session always assigns the same emitters to the same
        # (capped) FlightGear ghost slots.
        emitter_trajectories: dict[int, dict] = {}
        for row in emitter_rows:
            entry = emitter_trajectories.setdefault(
                row["marker_id"], {"kind": row["kind"], "name": row["name"], "samples": []}
            )
            entry["samples"].append(RecordedSample(
                t=row["wall_time"] - start_time,
                lat=row["lat"],
                lon=row["lon"],
                altitude_ft=row["altitude_ft"] or 0.0,
                heading_deg=row["heading_deg"] or 0.0,
                speed_kt=row["speed_kt"] or 0.0,
            ))

        if len(samples) < 2 and not emitter_trajectories:
            QMessageBox.warning(
                self, "Replay",
                "That session doesn't have enough recorded position samples to replay "
                "(need at least 2 aircraft samples, or at least one recorded emitter).",
            )
            self._replay_samples = []
            self._replay_emitter_trajectories = {}
            self._replay_duration_sec = 0.0
            self._replay_panel.clear_readout()
            self._replay_transport_bar.set_loaded(False)
            self._map_panel.clear_replay()
            return

        # Fewer than 2 aircraft samples means no aircraft trajectory to
        # replay (see above) - still replay every emitter on its own; no
        # SUT ghost/route/map marker gets shown, only the aircraft-position
        # half of "everything" is unavailable, not all of it.
        self._replay_samples = samples if len(samples) >= 2 else []
        self._replay_emitter_trajectories = emitter_trajectories
        self._replay_duration_sec = max(
            (self._replay_samples[-1].t if self._replay_samples else 0.0),
            max((t["samples"][-1].t for t in emitter_trajectories.values()), default=0.0),
        )
        # Rebuilt fresh each load, always keeping the SUT's own fixed
        # entry - only the first _REPLAY_EMITTER_GHOST_SLOTS-many emitters
        # (by the deterministic order above) get an actual FlightGear
        # ghost slot; every emitter still gets shown on the map regardless
        # (see set_replay_emitters, not slot-limited).
        self._replay_ghost_slots = {_REPLAY_SUT_GHOST_KEY: _REPLAY_GHOST_SLOT}
        self._replay_ghost_slots.update(zip(emitter_trajectories.keys(), _REPLAY_EMITTER_GHOST_SLOTS))
        self._map_panel.set_replay_route([(s.lat, s.lon) for s in self._replay_samples])
        self._replay_transport_bar.set_loaded(True, self._replay_panel.selected_session_label(), self._replay_duration_sec)
        self._apply_replay_position(0.0)
        emitter_note = f"{len(emitter_trajectories)} emitter(s)"
        if not self._replay_samples:
            emitter_note += " (no aircraft position recorded this session - emitters only)"
        if len(emitter_trajectories) > _REPLAY_EMITTER_GHOST_SLOT_COUNT:
            # Every emitter still shows on the 2D map regardless (see
            # _display_replay_position) - only the FlightGear-side 3D ghost
            # is capped, so surface that here rather than leaving a user
            # who placed more than 7 emitters to wonder why some never
            # move in the 3D view (real gap found via code review: the old
            # message just showed the raw count with no hint of the cap).
            emitter_note += f" ({_REPLAY_EMITTER_GHOST_SLOT_COUNT} shown in FlightGear's 3D view, rest map-only)"
        self.statusBar().showMessage(
            f"Loaded replay session #{session_id} - {len(self._replay_samples)} aircraft samples, "
            f"{emitter_note}, {self._replay_duration_sec:.0f}s",
            7000,
        )

    def _display_replay_position(self, position_sec: float) -> tuple[tuple, dict]:
        """Updates the map/panel/transport-bar to show the main aircraft
        AND every replayed emitter's interpolated position at position_sec
        - the "update the UI" half of _apply_replay_position, deliberately
        kept separate from any FlightGear ghost push (see that method, and
        _on_replay_stop_requested which wants position 0 shown here
        without reactivating any ghost it just told FlightGear to park).

        Returns (sut_state, emitter_states) - sut_state is (lat, lon, alt,
        heading, speed_kt), or None if this session has no recorded
        aircraft trajectory (self._replay_samples is empty - an
        emitter-only replay, see _on_replay_session_load_requested);
        emitter_states is {marker_id: (lat, lon, alt, heading, speed_kt)} -
        handed back rather than silently discarded so _apply_replay_
        position doesn't have to interpolate every trajectory a second
        time just to push it to FlightGear too."""
        sut_state = None
        if self._replay_samples:
            sut_state = interpolate_recorded_trajectory(self._replay_samples, position_sec)
            lat, lon, alt, heading, speed_kt = sut_state
            self._map_panel.set_replay_position(lat, lon, heading)
            self._replay_panel.update_readout(lat, lon, alt, heading, speed_kt)
        self._replay_transport_bar.set_playback_state(position_sec, self._replay_duration_sec, self._replay_playing)

        emitter_states = {}
        emitter_positions = {}
        for marker_id, trajectory in self._replay_emitter_trajectories.items():
            state = interpolate_recorded_trajectory(trajectory["samples"], position_sec)
            emitter_states[marker_id] = state
            emitter_positions[marker_id] = (state[0], state[1], state[3], trajectory["kind"], trajectory["name"])
        self._map_panel.set_replay_emitters(emitter_positions)
        return sut_state, emitter_states

    def _replay_has_data(self) -> bool:
        """True once a session is loaded with SOMETHING to replay - either
        an aircraft trajectory, or (session 28's emitter-only case, found
        via code review: a session logged with no aircraft position at all
        but real recorded emitters used to be entirely unreplayable, even
        though the emitters themselves were perfectly good data) at least
        one emitter trajectory. Every replay control (Play/seek/skip/the
        Drive-FlightGear toggle/the actual tick) gates on this, not on
        self._replay_samples alone, so an emitter-only session is fully
        controllable, not just displayed at position 0 and then stuck."""
        return bool(self._replay_samples or self._replay_emitter_trajectories)

    def _apply_replay_position(self, position_sec: float) -> None:
        """The one place that actually moves the replay playhead - updates
        the display (_display_replay_position) and, if enabled and
        connected, pushes every current ghost (the main aircraft's own
        plus every replayed emitter's, up to _REPLAY_EMITTER_GHOST_SLOTS
        of the latter) to FlightGear. Called from the playback timer, from
        a manual scrub/skip, and once right after a session loads (so the
        map/panel show something before Play is ever pressed)."""
        if not self._replay_has_data():
            return
        self._replay_position_sec = max(0.0, min(position_sec, self._replay_duration_sec))
        sut_state, emitter_states = self._display_replay_position(self._replay_position_sec)
        if sut_state is not None:
            lat, lon, alt, heading, _speed_kt = sut_state
            self._push_replay_ghost(_REPLAY_SUT_GHOST_KEY, lat, lon, alt, heading)
        for marker_id, (e_lat, e_lon, e_alt, e_heading, _e_speed) in emitter_states.items():
            self._push_replay_ghost(marker_id, e_lat, e_lon, e_alt, e_heading)

    def _push_replay_ghost(self, key, lat: float, lon: float, altitude_ft: float, heading_deg: float) -> None:
        """Pushes one replay ghost's position to FlightGear - key is
        either _REPLAY_SUT_GHOST_KEY (the main aircraft's own replay) or
        an emitter's real marker_id. No-ops quietly if replay isn't set to
        drive FlightGear, nothing's connected, or key has no assigned slot
        (an emitter beyond the reserved-slot cap - still shown on the map,
        just never pushed to FlightGear - see _REPLAY_EMITTER_GHOST_SLOTS'
        own comment)."""
        if not (self._replay_drive_flightgear and self._autopilot is not None):
            return
        slot = self._replay_ghost_slots.get(key)
        if slot is None:
            return
        self._autopilot.set_airborne_emitter_position(slot, lat, lon, altitude_ft, heading_deg)
        self._replay_active_ghosts.add(key)

    def _deactivate_replay_ghosts(self) -> None:
        """Tells FlightGear to park every currently-active replay ghost
        (the main aircraft's own plus any replayed emitters) back at 0,0 -
        only actually drops a key from _replay_active_ghosts once its
        clear is really sent.

        REAL BUG found live (session 25 code review, generalized session
        28 to cover every ghost, not just the single main-aircraft one):
        the old version cleared its flag unconditionally, even when
        self._autopilot is None (not connected) meant the
        clear_airborne_emitter call itself was skipped - losing track that
        FlightGear's own slot was never actually told to park.
        Reconnecting later had no code path left to catch it up, since
        _on_autopilot_connected's own resync loop only covered real
        registered emitters (self._airborne_emitter_state), which never
        contains a replay ghost - exactly the "now its just stuck" class
        of bug session 22 fixed for real emitters, just not yet covered
        for this newer consumer of the same mechanism. Leaving a key in
        _replay_active_ghosts when the send is skipped lets
        _on_autopilot_connected's own replay resync (added alongside this
        fix) finish the job once a connection exists again."""
        if self._autopilot is None:
            return
        for key in list(self._replay_active_ghosts):
            slot = self._replay_ghost_slots.get(key)
            # Discard only alongside an actual clear send (code review:
            # the discard used to run unconditionally per key whenever
            # self._autopilot wasn't None, even if this key had no current
            # slot - not reachable via today's call graph since a reload
            # always deactivates against the OLD _replay_ghost_slots before
            # rebuilding it, but the whole point of this function is not to
            # rely on "not reachable today" - see its own docstring).
            if slot is not None:
                self._autopilot.clear_airborne_emitter(slot)
                self._replay_active_ghosts.discard(key)

    def _on_replay_play_requested(self) -> None:
        if not self._replay_has_data():
            return
        # Resume from the end is a no-op otherwise (tick would immediately
        # see position >= duration and re-pause) - restart from the
        # beginning instead, since "play" after reaching the end reads as
        # "play it again", not "do nothing".
        if self._replay_position_sec >= self._replay_duration_sec:
            self._replay_position_sec = 0.0
        self._replay_playing = True
        self._replay_last_tick_time = time.monotonic()
        self._replay_timer.start()
        # Reflects the Play/Pause button flipping immediately, rather than
        # waiting for the first tick (up to _REPLAY_TICK_INTERVAL_MS later)
        # to get around to it.
        self._replay_transport_bar.set_playback_state(self._replay_position_sec, self._replay_duration_sec, True)

    def _on_replay_pause_requested(self) -> None:
        self._replay_playing = False
        self._replay_timer.stop()
        if self._replay_has_data():
            self._replay_transport_bar.set_playback_state(self._replay_position_sec, self._replay_duration_sec, False)

    def _on_replay_stop_requested(self) -> None:
        self._replay_playing = False
        self._replay_timer.stop()
        self._deactivate_replay_ghosts()
        self._replay_position_sec = 0.0
        if self._replay_has_data():
            self._display_replay_position(0.0)

    def _on_replay_seek_requested(self, fraction: float) -> None:
        if not self._replay_has_data():
            return
        self._apply_replay_position(fraction * self._replay_duration_sec)

    def _on_replay_skip_requested(self, delta_sec: float) -> None:
        """Step back/forward a fixed increment (the transport bar's -10s/
        +10s buttons) - a plain relative seek from the current position,
        clamped the same way any other seek is inside _apply_replay_position."""
        if not self._replay_has_data():
            return
        self._apply_replay_position(self._replay_position_sec + delta_sec)

    def _on_replay_speed_changed(self, multiplier: float) -> None:
        self._replay_speed = multiplier

    def _on_replay_drive_flightgear_toggled(self, enabled: bool) -> None:
        self._replay_drive_flightgear = enabled
        if not enabled:
            self._deactivate_replay_ghosts()
        elif self._replay_has_data():
            # REAL BUG found live (session 25 code review): re-checking
            # this while paused used to just flip the flag and wait for
            # the next tick/seek to actually push anything - the checkbox
            # itself (and its own tooltip, promising this "shows the
            # replayed flight... inside FlightGear's own 3D view") looked
            # on immediately, but nothing reappeared in FlightGear until
            # Play or a scrub happened to fire. Re-pushing the current
            # position right away makes the checkbox's own state honest
            # the instant it's toggled.
            self._apply_replay_position(self._replay_position_sec)

    def _on_replay_tick(self) -> None:
        if not self._replay_playing or not self._replay_has_data():
            return
        now = time.monotonic()
        # Clamped defensively (same reasoning as flightcore_emitters.nas's
        # own per-frame dt clamp) - real bug found live (session 25 code
        # review): AutopilotController.stop() blocks the GUI thread for up
        # to 2s (QThread.wait(2000)), during which this QTimer can't fire;
        # disconnecting while playing at a high speed multiplier would
        # otherwise let one post-block tick jump the replay position (and
        # anything pushed to FlightGear from it) forward by many simulated
        # seconds in a single frame instead of advancing smoothly. Capped
        # at 1 real second regardless of cause - a GUI-thread stall, the
        # OS deprioritizing the process, a laptop sleep/wake, anything.
        real_elapsed = min(now - self._replay_last_tick_time, 1.0)
        self._replay_last_tick_time = now
        new_position = self._replay_position_sec + real_elapsed * self._replay_speed
        if new_position >= self._replay_duration_sec:
            self._apply_replay_position(self._replay_duration_sec)
            self._on_replay_pause_requested()
            self.statusBar().showMessage("Replay finished", 4000)
            return
        self._apply_replay_position(new_position)

    def _on_error(self, message: str) -> None:
        logger.error(message)
        self.statusBar().showMessage(message, 8000)

    # -- autopilot commands ---------------------------------------------------

    def _on_heading_apply(self, mode_value: str, target_path: str | None, target_value: float) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_axis_mode(HEADING_LOCK_PATH, mode_value, target_path, target_value)
        if mode_value and target_path == HEADING_BUG_PATH:
            # Also attempt the KAP 140-specific engage sequence - harmless
            # on aircraft without one, needed on aircraft that do (the
            # generic lock above may not be read by their autopilot at all).
            # Only for the two modes that actually use a heading value
            # (Heading Bug / True Heading) - Wings Level/NAV1 CDI have no
            # meaningful heading number to hand it.
            self._autopilot.engage_kap140_heading(target_value)

    def _on_altitude_apply(self, mode_value: str, target_path: str | None, target_value: float) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, mode_value, target_path, target_value)
        if mode_value and target_path == TARGET_ALTITUDE_PATH:
            # Only for Altitude Hold specifically - that's the one KAP 140
            # ALT mode corresponds to; the other altitude-axis modes
            # (vertical speed, pitch, FPA, AGL, glideslope) don't map onto
            # a single KAP 140 mode the same way.
            self._autopilot.engage_kap140_altitude(target_value)

    # -- autopilot live state ---------------------------------------------------

    def _on_autopilot_connected(self) -> None:
        self.statusBar().showMessage("Autopilot telnet connected", 5000)
        self._ap_poll_timer.start()
        # Real gap found and fixed session 13: airborne emitters registered
        # (or moved) while disconnected were never pushed to FlightGear -
        # _on_airborne_emitter_tick only pushes emitters with speed_kt > 0,
        # so a stationary one placed offline would silently never reach
        # FlightGear even after connecting later. Push every currently-
        # registered emitter's real position here, once, right as the
        # connection comes up - covers both moving and parked emitters.
        for state in self._airborne_emitter_state.values():
            # Session 63 - also resends this emitter's real bank/pitch on
            # reconnect, not just position/heading - a real value stuck at
            # the telnet default of 0.0 here would contradict an emitter
            # that's genuinely mid-turn or mid-climb the instant the
            # connection comes back up.
            self._autopilot.set_airborne_emitter_position(
                state["slot"], state["lat"], state["lon"], state["altitude_ft"], state["heading_deg"],
                roll_deg=state.get("bank_deg", 0.0), pitch_deg=state.get("pitch_deg", 0.0),
            )
        # Same gap, same fix, for session replay's ghosts (session 25 code
        # review, generalized session 28 to cover every replayed emitter
        # too, not just the main aircraft's own): none of them appear in
        # self._airborne_emitter_state, so the resync loop above never
        # touches any of them - left wanting to be shown (or wanting to be
        # cleared) while disconnected, they'd otherwise stay exactly as
        # FlightGear last had them, forever, with nothing left to correct
        # it. Resolve every ghost to the current desired state here: still
        # wanted -> resend the current position (_apply_replay_position
        # pushes every tracked ghost, not just one, so this covers all of
        # them in one call); not wanted (toggle turned off, or nothing to
        # send in the first place) -> _deactivate_replay_ghosts (a no-op
        # for anything already correctly cleared).
        if self._replay_has_data():
            if self._replay_drive_flightgear:
                self._apply_replay_position(self._replay_position_sec)
            else:
                self._deactivate_replay_ghosts()
        # Same gap, same fix, for the active Fly To target (session 18,
        # found live): a waypoint added while disconnected (or while a
        # since-broken autopilot connection was silently unhealthy - the
        # UDP telemetry receiver and the autopilot's own telnet connection
        # are independent, so one working is not proof the other did) sets
        # self._active_target and draws the map's target line regardless
        # of connection state, but _set_active_target's engage call
        # requires self._autopilot to already be non-None - so it's
        # silently skipped, and nothing ever retries the one-shot route-
        # manager push (_on_sample's periodic re-engage only re-sends the
        # heading-bug value, not the initial route-manager-input/
        # set_route_active calls). Re-running that whole sequence here
        # means (re)connecting is what actually gets a target that was set
        # while disconnected moving for the first time, instead of it
        # sitting there permanently inert with only a stale-looking line
        # on the map to show for it.
        if self._active_target is not None:
            tgt_lat, tgt_lon, tgt_name, _tgt_marker_id = self._active_target
            self._on_add_marker_to_route(tgt_lat, tgt_lon, tgt_name)
            self._autopilot.set_route_active(True)
            self._route_manager_panel.set_route_active_ui(True)
            if self._last_aircraft_position is not None:
                bearing = initial_bearing_deg(*self._last_aircraft_position, tgt_lat, tgt_lon)
                self._engage_fly_to_heading(bearing)

        # Real user report (session 33, "tried adding emitter on my office
        # offline pc it didnt add the airborne emitter in the flight gear
        # it was only showing in map not in flight gear") - the Nasal
        # script (fgcore/protocol/flightcore_emitters.nas) is a manual,
        # per-machine, one-time install (see INSTALL.md Step 7); nothing
        # here fails loudly when it's missing since a plain telnet `set`
        # against ai/models/flightcore-emitter[N]/... "succeeds" whether or
        # not anything is actually listening on the FlightGear side - an
        # emitter just silently never appears in the 3D world while still
        # rendering fine on FlightCore's own map. Checking for it here
        # (once per connect) surfaces that gap immediately instead of the
        # user discovering it only when an emitter doesn't show up.
        self._autopilot.get_property(_EMITTER_SCRIPT_CHECK_PATH)
        self._autopilot.get_property(_EMITTER_SCRIPT_SLOT_COUNT_PATH)

    def _poll_autopilot_state(self) -> None:
        if self._autopilot is None:
            return
        for path in AP_LIVE_POLL_PATHS:
            self._autopilot.get_property(path)
        # Session 55 - refreshed here (1Hz, telnet-driven) rather than only
        # inside _on_sample, specifically so SUT's own "Data Age" keeps
        # ticking up and visibly shows a real stall if UDP telemetry stops
        # arriving - computing it only inside _on_sample would make it
        # always read ~0 (you just received a sample, by definition,
        # whenever that code runs), which would defeat the entire point of
        # a staleness readout.
        self._refresh_sut_latency_display()

    def _refresh_sut_latency_display(self) -> None:
        data_age_ms = (
            (time.time() - self._last_sut_sample_received_at) * 1000.0
            if self._last_sut_sample_received_at is not None else None
        )
        self._telemetry_panel.update_latency(
            self._sut_packet_interval_ms, data_age_ms, self._last_ap_command_rtt_ms,
        )

    def _on_command_timed(self, label: str, elapsed_sec: float) -> None:
        """Real per-command telnet round-trip time (AutopilotController.
        command_timed - wraps the actual socket call, see that signal's
        own emit-site docstring) - user ask: "i want to know the delay in
        ms of data shown live... for emitters and sut seperately". Routes
        an airborne-emitter position push to that specific emitter's own
        state (for the Emitters tab's Update RTT/Data Age columns); every
        other command (heading bug, speed/altitude hold, KAP140, the 1Hz
        state poll) updates one shared "last autopilot command RTT" number
        for the SUT side, since unlike emitters there's no single "the"
        SUT command to track individually."""
        elapsed_ms = elapsed_sec * 1000.0
        if label.startswith("airborne_emitter_set:"):
            slot = int(label.rsplit(":", 1)[1])
            marker_id = self._airborne_slot_to_marker_id.get(slot)
            state = self._airborne_emitter_state.get(marker_id) if marker_id is not None else None
            if state is not None:
                state["last_update_rtt_ms"] = elapsed_ms
                state["last_update_wall_time"] = time.time()
        else:
            self._last_ap_command_rtt_ms = elapsed_ms

    def _on_autopilot_property_result(self, label: str, value: object) -> None:
        if label.startswith("ls:"):
            if isinstance(value, list):
                self._property_tree_panel.apply_children(label[len("ls:") :], value)
            return
        if not label.startswith("get:") or not isinstance(value, str):
            return
        path = label[len("get:") :]
        if path == _EMITTER_SCRIPT_CHECK_PATH:
            self._on_emitter_script_check_result(value)
            return
        if path == _EMITTER_SCRIPT_SLOT_COUNT_PATH:
            self._on_emitter_script_slot_count_result(value)
            return
        self._autopilot_panel.apply_live_value(path, value)
        self._autopilot_panel.apply_custom_result(path, value)
        self._route_manager_panel.apply_result(path, value)

    def _on_emitter_script_check_result(self, value: str) -> None:
        """See _EMITTER_SCRIPT_CHECK_PATH's own comment and
        _on_autopilot_connected's call site - warns once per connect if
        the FlightGear-side Nasal script clearly isn't loaded, instead of
        an airborne emitter just silently never appearing in FlightGear's
        3D world. Deliberately only warns on failure - a working script is
        the expected, unremarkable case and doesn't need its own message,
        same as "Autopilot telnet connected" already covers the happy
        path. Checks "is this parseable as the bool-ish value
        flightcore_init_emitters() always sets" rather than matching a
        specific FlightGear error string, since that wording isn't stable
        across versions - any reply that ISN'T one of those means nothing
        is actually behind that property, which is all that matters here."""
        if value.strip().lower() not in ("0", "1", "0.0", "1.0", "false", "true"):
            self.statusBar().showMessage(
                "Airborne emitter script not detected on this FlightGear session - emitters will show "
                "on the map but won't appear in FlightGear itself. See Emitters panel -> "
                "Install Emitter Control Script (then restart FlightGear).",
                15000,
            )

    def _on_emitter_script_slot_count_result(self, value: str) -> None:
        """See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when
        an OLDER copy of the script (fewer slots than this repo's current
        AIRBORNE_EMITTER_SLOT_COUNT) is what's actually installed, a
        different failure mode than "not installed at all"
        (_on_emitter_script_check_result already covers that one; this
        property simply won't exist either in that case, and a value that
        doesn't parse as an int here is silently ignored rather than
        double-warning about the same root cause)."""
        try:
            installed_slot_count = int(float(value.strip()))
        except ValueError:
            return
        if installed_slot_count < AIRBORNE_EMITTER_SLOT_COUNT:
            self.statusBar().showMessage(
                f"Installed emitter script is out of date (supports {installed_slot_count} slots, "
                f"this version needs {AIRBORNE_EMITTER_SLOT_COUNT}) - emitters beyond slot "
                f"{installed_slot_count} won't appear in FlightGear. See Emitters panel -> "
                "Install Emitter Control Script again (then restart FlightGear).",
                15000,
            )

    # -- route manager ------------------------------------------------------------

    def _on_route_departure_set(self, airport: str, runway: str) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_property(ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH, airport)
        if runway:
            self._autopilot.set_property(ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH, runway)

    def _on_route_destination_set(self, airport: str, runway: str) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_property(ROUTE_MANAGER_DESTINATION_AIRPORT_PATH, airport)
        if runway:
            self._autopilot.set_property(ROUTE_MANAGER_DESTINATION_RUNWAY_PATH, runway)
        coords = self._lookup_airport_coords(airport)
        if coords is not None:
            self._set_active_target(coords[0], coords[1], airport.strip().upper())
        else:
            self.statusBar().showMessage(
                f"Destination {airport} set on FlightGear's route manager, but it isn't in the bundled "
                "airport list - Navigation panel can't track progress toward it.",
                8000,
            )

    def _on_route_cruise_set(self, speed_kt: float, altitude_ft: float) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_property(ROUTE_MANAGER_CRUISE_SPEED_PATH, speed_kt)
        self._autopilot.set_property(ROUTE_MANAGER_CRUISE_ALTITUDE_PATH, altitude_ft)

    def _on_route_refresh(self) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        for path in (
            ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH,
            ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH,
            ROUTE_MANAGER_DESTINATION_AIRPORT_PATH,
            ROUTE_MANAGER_DESTINATION_RUNWAY_PATH,
            ROUTE_MANAGER_CRUISE_SPEED_PATH,
            ROUTE_MANAGER_CRUISE_ALTITUDE_PATH,
            ROUTE_MANAGER_TOTAL_DISTANCE_PATH,
            ROUTE_MANAGER_DISTANCE_REMAINING_PATH,
            ROUTE_MANAGER_ETE_PATH,
            ROUTE_MANAGER_FLIGHT_TIME_PATH,
            ROUTE_MANAGER_NEXT_WP_ID_PATH,
            ROUTE_MANAGER_NEXT_WP_DIST_PATH,
            ROUTE_MANAGER_NEXT_WP_ETA_PATH,
        ):
            self._autopilot.get_property(path)
        # Best-effort full waypoint table - see controller.py's note on
        # ROUTE_MANAGER_ROUTE_WP_PATH_FMT for why this isn't continuously
        # polled and isn't confirmed live yet.
        self._route_manager_panel.clear_waypoint_table()
        for i in range(ROUTE_MANAGER_MAX_WAYPOINTS_PROBED):
            for field in ("id", "dist"):
                self._autopilot.get_property(ROUTE_MANAGER_ROUTE_WP_PATH_FMT.format(index=i, field=field))

    def _on_add_marker_to_route(self, lat: float, lon: float, name: str) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        # Airports are named "ICAO Full Name" (see fgcore/mapping/airports.py)
        # - using the ICAO identifier is more meaningful to the route
        # manager than raw coordinates when it's available. Everything else
        # (custom points, emitters) just uses lon,lat (the order the route
        # manager's own input format expects - see ROUTE_MANAGER_INPUT_PATH's
        # comment in controller.py).
        icao = name.split(" ", 1)[0]
        waypoint = icao if icao.isalnum() and icao.isupper() and 3 <= len(icao) <= 4 else f"{lon:.6f},{lat:.6f}"
        self._autopilot.route_manager_input(waypoint)
        self.statusBar().showMessage(f"Added {waypoint} to route", 5000)

    def _on_ils_approach_requested(self, enabled: bool) -> None:
        if enabled and self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            self._route_manager_panel.set_ils_approach_active(False)
            return
        self._ils_approach_active = enabled
        if self._autopilot is not None:
            self._autopilot.fly_ils_approach(enabled)
        if enabled:
            self.statusBar().showMessage(
                f"ILS approach coupled - will hand back control below "
                f"{ILS_APPROACH_DECISION_HEIGHT_AGL_FT:.0f} ft AGL",
                6000,
            )

    # -- map markers --------------------------------------------------------

    def _refresh_markers(self) -> None:
        # Major airports (self._major_airports) are reference data, not
        # user-managed state - pushed to the map separately, once, via
        # set_reference_markers() (see __init__), NOT concatenated into
        # this list. An earlier version of this method did concatenate
        # them here; code review (session 31) found that broke marker
        # hit-testing (a nearby airport could shadow a user's own marker,
        # silently hiding "Remove") and tied 120 static markers to this
        # method's hot-path callers (e.g. the 250ms airborne-emitter
        # tick), forcing a full static-layer rebuild through all of them
        # on every call.
        markers = self._marker_store.load_all()
        self._map_panel.set_markers(markers)
        self._emitter_markers = [m for m in markers if m.kind.is_emitter]

    def _on_point_added(self, lat: float, lon: float, name: str) -> None:
        """A waypoint placed via the map's right-click "Add Waypoint Here"
        (MapPanel.point_added_requested) - stored as a marker (so it
        renders and persists like any other point), appended to the Route
        Manager's route (same logic "Add to Route" used), and the route is
        activated automatically - "the flight should respond on its own and
        go to that waypoint" means not waiting on a separate manual
        Activate Route click. Also tracked as the active Navigation target
        so bearing/distance/ETA show live progress toward it. Adding a
        second (or third, ...) waypoint while one's already active queues
        it (self._waypoint_queue) instead of jumping the Navigation panel
        straight to it - _on_sample advances through the queue in order as
        each one is actually reached, so the displayed bearing/distance/
        ETA always matches what the aircraft is really flying toward."""
        marker = self._marker_store.add(MapMarker(kind=MarkerKind.WAYPOINT, name=name, lat=lat, lon=lon))
        self._refresh_markers()
        self._on_add_marker_to_route(lat, lon, name)
        if self._autopilot is not None:
            self._autopilot.set_route_active(True)
            self._route_manager_panel.set_route_active_ui(True)
        if self._active_target is None:
            self._set_active_target(lat, lon, name, marker.id)
        else:
            self._waypoint_queue.append((lat, lon, name, marker.id))

    def _marker_name(self, marker_id: int) -> str:
        """Session 60 - small shared lookup for pattern-event logging
        (database.py's pattern_events.source_name), so a stopped/removed
        emitter's pattern-stop record still reads with its real name
        rather than a bare marker id. self._emitter_markers is already
        kept in sync by _refresh_markers on every marker add/remove."""
        for marker in self._emitter_markers:
            if marker.id == marker_id:
                return marker.name
        return f"Emitter {marker_id}"

    def _on_marker_remove_requested(self, marker_id: int) -> None:
        """Right-click a marker on the map, choose "Remove" - see
        MapView.contextMenuEvent's marker hit-test. Handles plain markers
        (waypoints/destinations/static/marine/ship emitters - just a DB
        delete) and airborne emitters specifically (also frees its
        FlightGear slot and closes its live control dialog, if open, so
        nothing keeps pointing at a marker that no longer exists).

        Also clears the Fly To target line/state if the removed marker was
        the active target, or drops it from the queue if it was merely
        queued - real bug found live (session 18): removing the active
        waypoint's marker left its dashed target line on the map
        permanently, since nothing here ever touched _active_target. If
        another waypoint was already queued behind the removed one,
        advances to that instead of just clearing outright - same "reach
        one, move to the next" behavior arrival at a target already
        triggers in _on_sample, just triggered by removal instead.

        Session 54 - also fixed a real chase-view lifecycle bug found by
        inspection (user report: chase view "producing an error for
        emitters... check camera target lifecycle, emitter creation/
        removal"): removing the emitter currently being chased used to
        clear its FlightGear slot's position (parking the model at 0,0 -
        see clear_airborne_emitter's own docstring) while leaving
        FlightGear's active view still pointed at that now-empty slot -
        the camera had no way to know its target had just vanished. Now
        explicitly switches back to the default view first, same as
        clicking "Stop Viewing" would, whenever the emitter being removed
        is the one currently chased."""
        state = self._airborne_emitter_state.pop(marker_id, None)
        if state is not None:
            # Session 60 - a running pattern's durable record should still
            # get a "stopped" row if the emitter flying it is removed
            # outright, not just when Stop Pattern is clicked - otherwise
            # its pattern_events history would show "started" and nothing
            # else, forever.
            #
            # Session 61 bug fix: this used to guard on pattern_kind_label
            # (never cleared once a pattern is tagged) plus segments is not
            # None (also never cleared by a Stop) - so removing an emitter
            # whose pattern had ALREADY been stopped (or had already
            # finished naturally) logged a SECOND, spurious "stopped" row
            # for the same run. pattern_running (see _register_airborne_
            # emitter's own comment) is the actual "is there an
            # unmatched 'started' row for this emitter right now" answer.
            if state.get("pattern_kind_label") and state.get("pattern_running"):
                self._logger.log_pattern_event(
                    time.time(), marker_id, self._marker_name(marker_id),
                    state["pattern_kind_label"], state.get("pattern_dims_text"), "stopped",
                )
                state["pattern_running"] = False
            self._emitters_panel.close_control_dialog(marker_id)
            if self._chased_emitter_marker_id == marker_id:
                self._on_airborne_emitter_view_stop_requested()
            # Session 57 - when the fast feed is active, it's already
            # popped out of self._airborne_emitter_state above, so the
            # very next periodic send (within one tick, <=250ms) will
            # naturally show this slot parked on its own - no telnet call
            # needed (see this class's own _emitter_feed_sender comment).
            if self._autopilot is not None and self._emitter_feed_sender is None:
                self._autopilot.clear_airborne_emitter(state["slot"])
            self._map_panel.map_view.clear_emitter_trail(marker_id)
            self._map_panel.clear_emitter_pattern_preview(marker_id)
            self._emitter_identity_registry.release(marker_id)
            # Session 55 - only remove the slot mapping if THIS emitter
            # still owns it (a later emitter could already have taken it
            # over via the slot-sharing wraparound - see this class's own
            # _airborne_slot_to_marker_id comment).
            if self._airborne_slot_to_marker_id.get(state["slot"]) == marker_id:
                del self._airborne_slot_to_marker_id[state["slot"]]
        self._marker_store.remove(marker_id)
        # Session 61 - _log_emitter_snapshot's own change-detection memo
        # (any emitter kind, not just airborne) is keyed by marker_id and
        # was never pruned here, unlike every other per-marker_id
        # bookkeeping dict above (trail, pattern preview, identity
        # registry, slot mapping) - harmless unless a workflow adds and
        # removes a very large number of emitters within one session
        # (unbounded, if slow, memory growth found by review), but free
        # to fix and consistent with everything else already cleaned up
        # here. .pop(..., None) is a no-op for a non-emitter marker (a
        # waypoint/destination), which never populates these dicts.
        self._last_logged_emitter_state.pop(marker_id, None)
        self._last_logged_emitter_time.pop(marker_id, None)
        self._refresh_markers()

        self._waypoint_queue = [wp for wp in self._waypoint_queue if wp[3] != marker_id]
        if self._active_target is not None and self._active_target[3] == marker_id:
            if self._waypoint_queue:
                self._set_active_target(*self._waypoint_queue.pop(0))
            else:
                self._on_clear_target()

        self.statusBar().showMessage("Removed marker", 5000)

    def _on_emitter_added(self, lat: float, lon: float, kind: MarkerKind, name: str) -> None:
        """A static/airborne/marine/ship emitter placed via the map's
        right-click "Add Emitter" submenu (MapPanel.emitter_added_requested).
        Stored as a marker so it renders on the map and feeds the Emitters
        tab's range/AOA table. EMITTER_AIRBORNE additionally gets a slot in
        the airborne-emitter live-control state (see
        _airborne_emitter_state) so it can be moved via the Emitters tab's
        double-click edit dialog - see AutopilotController.set_airborne_emitter_position's
        docstring for the FlightGear-side requirement (flightcore_emitters.nas
        installed in $FG_HOME/Nasal/) this depends on."""
        marker = self._marker_store.add(MapMarker(kind=kind, name=name, lat=lat, lon=lon))
        self._refresh_markers()
        if kind is MarkerKind.EMITTER_AIRBORNE and marker.id is not None:
            self._register_airborne_emitter(marker.id, lat, lon, altitude_ft=3000.0, heading_deg=0.0, speed_kt=0.0)
        self.statusBar().showMessage(f"Added {kind.display_name.lower()} '{name}'", 5000)

    def _register_airborne_emitter(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float
    ) -> None:
        # Session 54 - assigns this emitter's permanent "E<n>" label/color
        # the instant it exists, before anything else (the map, the
        # Emitters tab table) ever paints/lists it - see
        # EmitterIdentityRegistry.assign's own docstring for why this is
        # safe to call unconditionally even though nothing about identity
        # assignment depends on the rest of this method.
        self._emitter_identity_registry.assign(marker_id)
        slot = self._next_airborne_slot
        # The last _REPLAY_RESERVED_SLOT_COUNT slots are reserved for
        # session replay's own ghosts (session 25, extended session 28 to
        # cover replayed emitters too, not just the main aircraft) - real
        # emitters round-robin through everything else, so a replay
        # running at the same time as real emitters can never collide with
        # one of them for a slot.
        self._next_airborne_slot = (self._next_airborne_slot + 1) % (AIRBORNE_EMITTER_SLOT_COUNT - _REPLAY_RESERVED_SLOT_COUNT)
        # Session 55 - see this class's own _airborne_slot_to_marker_id
        # comment for why command_timed needs this reverse lookup.
        self._airborne_slot_to_marker_id[slot] = marker_id
        self._airborne_emitter_state[marker_id] = {
            "slot": slot,
            "lat": lat,
            "lon": lon,
            "altitude_ft": altitude_ft,
            # Session 62 - the altitude _on_airborne_emitter_tick's
            # step_altitude_ft_toward() ramps altitude_ft TOWARD, at a
            # bounded realistic climb/descent rate, instead of altitude_ft
            # itself snapping straight to a new value the instant it's
            # requested. Starts equal to altitude_ft (no artificial climb
            # on registration) - set to a genuinely different value by
            # _on_airborne_emitter_edited when the user actually requests
            # a new altitude. See step_altitude_ft_toward's own docstring.
            "target_altitude_ft": altitude_ft,
            # Session 62 - derived by _on_airborne_emitter_tick from the
            # actual climb/descent rate step_altitude_ft_toward used this
            # tick (0.0 for level flight) - real data now, not a value
            # nothing ever computes.
            "vertical_speed_fps": 0.0,
            # Session 62, user ask: "i want it to be realistic like [SUT]
            # for emitters" - SUT's pitch comes from FlightGear's real
            # flight-dynamics model; an emitter's used to be hardcoded
            # 0.0 everywhere (this app had no climb/descend concept at
            # all - see emitters_panel.py's old "Pitch (deg)" column
            # comment for the same disclosure). Now genuinely derived
            # each tick from vertical_speed_fps/speed_kt via
            # compute_pitch_deg - see that function's own docstring.
            "pitch_deg": 0.0,
            "heading_deg": heading_deg,
            # Session 55 - filled in by _on_command_timed once this
            # emitter's position has actually been pushed to FlightGear at
            # least once; None until then (shown as "--", not a fabricated
            # 0ms/0s).
            "last_update_rtt_ms": None,
            "last_update_wall_time": None,
            "speed_kt": speed_kt,
            # Route/pattern mode (session 22 - fgcore/mapping/emitters.py's
            # Segment/position_at_elapsed_time, an exact closed-form flight
            # path evaluated directly from elapsed time, not accumulated
            # tick by tick - see position_at_elapsed_time's own docstring
            # for why that matters for accuracy on a long-repeating
            # pattern). segments is None until a route/pattern starts
            # (_on_pattern_start_requested/_on_airborne_route_start);
            # manual control (_on_airborne_emitter_edited) always clears
            # it, since direct user input overrides automation immediately.
            # path_start_lat/lon/heading_deg is the fixed reference point
            # segments are flown relative to; path_start_time is the
            # time.monotonic() timestamp elapsed time is measured from -
            # reset every time a route/pattern (re)starts.
            "segments": None,
            "path_start_lat": lat,
            "path_start_lon": lon,
            "path_start_heading_deg": heading_deg,
            "path_start_time": time.monotonic(),
            "route_index": 0,
            "route_repeat": True,
            # Coordinated-turn bank angle (session 33) - always level until
            # the first tick of an actual route/pattern computes a real
            # value; see compute_bank_deg.
            "bank_deg": 0.0,
            # Session 61 bug fix - the single source of truth for "is a
            # TAGGED pattern currently the thing actually running for this
            # emitter, with its 'started' pattern_events row not yet
            # matched by a 'stopped' one." Before this existed, whether to
            # log a "stopped" row was inferred from pattern_kind_label
            # (never cleared once set) plus segments/speed_kt (also never
            # cleared by _on_airborne_route_stop) - both stayed truthy
            # forever after a pattern was tagged, so removing an
            # already-stopped pattern's marker logged a SECOND "stopped"
            # row for the same run, while a non-repeating pattern that
            # finished naturally (reached_final in _on_airborne_emitter_
            # tick) logged no "stopped" row at all. Set True in
            # _on_pattern_start_requested, set False (after logging
            # exactly once) in _on_airborne_route_stop, the reached_final
            # natural-completion branch, and _on_marker_remove_requested.
            "pattern_running": False,
        }
        # Starts the trail from the placement point (session 19) rather
        # than only after the first tick moves it - a stationary emitter
        # still gets a (single-point, invisible until it moves) trail
        # ready to extend the moment it starts flying a route.
        self._map_panel.map_view.record_emitter_position(marker_id, lat, lon)
        # Session 57 - left on telnet unconditionally even when the fast
        # feed is active: this is a brand-new emitter's very first
        # position, a one-shot event (not a recurring per-tick cost), and
        # pushing it immediately means it's visible right away instead of
        # waiting for the fast feed's own next periodic send (up to 250ms
        # later) - negligible one-time telnet traffic either way.
        if self._autopilot is not None:
            self._autopilot.set_airborne_emitter_position(slot, lat, lon, altitude_ft, heading_deg)

    def _on_pattern_start_requested(self, kind: str, params: dict) -> None:
        """A pattern (or custom route) started from the Patterns tab
        (sessions 15-16) - PatternsPanel.pattern_start_requested. Creates a
        brand-new airborne emitter and immediately flies the route - one
        click instead of the previous place-emitter, open-dialog,
        click-Generate flow. Tags the emitter's state with the pattern's
        kind/dimensions (pattern_kind_label/center/dims_text) so
        _on_airborne_emitter_tick can show it in the Patterns tab's own
        live table, independent of any other pattern or manually driven
        emitter - a route built by hand in the Emitters tab's own control
        dialog (as opposed to this tab's Custom Waypoints card) has no
        single defining shape, so it's never tagged and never appears
        there.

        See _pattern_waypoints() for how a pattern kind/params turns into
        an actual waypoint list, and _on_pattern_fly_with_sut_requested for
        the equivalent "fly this with the main aircraft instead" entry
        point (session 16)."""
        altitude_ft = params["altitude_ft"]
        speed_kt = params["speed_kt"]
        repeat = params["repeat"]
        # _pattern_waypoints is still used here only for center_lat/lon
        # (the Patterns tab's "Center" column) and kind_label/dims_text
        # (marker naming/display) - the actual flight geometry now comes
        # from _pattern_flight_path's exact segments (session 22), not the
        # flat waypoint list.
        _waypoints, center_lat, center_lon, kind_label, dims_text = _pattern_waypoints(kind, params)
        start_lat, start_lon, start_heading_deg, segments = _pattern_flight_path(kind, params)

        # The marker/emitter's actual position starts at the path's own
        # start point (e.g. a circle's edge), not the abstract "center" -
        # placing it at center and dead-reckoning outward to the edge on
        # the first tick (the old behavior) meant a "circle" started by
        # flying straight through the middle, which is exactly the kind of
        # thing this rewrite exists to stop doing.
        marker = self._marker_store.add(
            MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name=f"{kind_label} Pattern", lat=start_lat, lon=start_lon)
        )
        self._refresh_markers()
        if marker.id is None:
            return
        self._register_airborne_emitter(marker.id, start_lat, start_lon, altitude_ft, start_heading_deg, speed_kt=0.0)
        state = self._airborne_emitter_state[marker.id]
        state.update(
            segments=segments, route_index=0, route_repeat=repeat, route_speed_kt=speed_kt, speed_kt=speed_kt,
            path_start_lat=start_lat, path_start_lon=start_lon, path_start_heading_deg=start_heading_deg,
            path_start_time=time.monotonic(),
            pattern_kind_label=kind_label, pattern_center_lat=center_lat, pattern_center_lon=center_lon,
            pattern_dims_text=dims_text,
            # Raw params dict (session 37, user ask: "we should be able to
            # see the height, width and diameter of all the patterns" as
            # explicit fields, not just dims_text's single combined
            # string) - kept as-is rather than picked apart into separate
            # state keys so whichever dimension keys actually apply to
            # `kind` (diameter_km/length_km/orientation_deg - see
            # DIMENSION_FIELD_SPECS) are always available together,
            # without _on_airborne_emitter_tick needing to know per-kind
            # which keys exist.
            pattern_params=dict(params),
            # Session 61 bug fix - see _register_airborne_emitter's own
            # "pattern_running" comment for the full story.
            pattern_running=True,
        )
        self._map_panel.set_emitter_pattern_preview(
            marker.id, sample_flight_path(start_lat, start_lon, start_heading_deg, segments)
        )
        feasibility_note = _pattern_feasibility_note(segments, speed_kt)
        status = f"Started {kind_label} pattern - {dims_text}"
        self.statusBar().showMessage(f"{status} ({feasibility_note})" if feasibility_note else status, 10000)
        # Session 60 - durable start/stop record (see database.py's
        # pattern_events table docstring).
        self._logger.log_pattern_event(time.time(), marker.id, marker.name, kind_label, dims_text, "started")

    def _on_pattern_fly_with_sut_requested(self, kind: str, params: dict) -> None:
        """"These pre-made patterns should work for both SUT and airborne
        emitter" (session 16) - the main-aircraft equivalent of
        _on_pattern_start_requested above.

        Session 33 rewrite - REAL BUG found live (user report: "checked
        with the sut pre made pattern... it feels like its not accurate
        and it doesnt work at all, if i put circle it doesnt circle with
        the points added on map" - same for racetrack/figure-8). The old
        implementation generated a polygon of discrete waypoints
        (_pattern_waypoints, ~16 sides for a circle) and flew them one at
        a time via the plain Fly-To waypoint-queue/arrival-threshold
        mechanism (_on_point_added/_waypoint_queue) - built for
        cross-country navigation, where a 1.5km arrival radius
        (_TARGET_ARRIVAL_THRESHOLD_KM) is reasonable slack. A default-sized
        pattern's polygon legs are often SHORTER than that radius, so the
        aircraft would register "arrived" at several consecutive corners
        almost at once, and every leg was flown as a hard turn-then-
        straight rather than a real curve - the flown shape looked nothing
        like the intended one, exactly matching the report.

        Fixed by reusing airborne emitters' own exact closed-form path math
        (_pattern_flight_path -> Segment/position_at_elapsed_time, session
        22) instead of a polygon: now driven by a proper lookahead pursuit
        controller (see _update_sut_pattern_guidance) that continuously
        aims the heading bug at a point some seconds AHEAD on the true
        curve, the same principle a real pursuit-guidance autopilot uses
        to track a path instead of chasing corners.

        Deliberately separate from _active_target/_waypoint_queue (see
        self._sut_pattern's own comment) - clears whatever plain Fly-To
        target was active first (a deliberate "fly this pattern now"
        command should replace whatever else the aircraft was doing, not
        queue up behind it), same precedence the old implementation had.

        Note: unlike an airborne emitter's route, "repeat" here means
        "loop the pattern forever until Stop SUT Pattern is pressed" -
        genuinely supported now (position_at_elapsed_time already handles
        repeat exactly, no drift), unlike the old per-waypoint-marker
        approach which couldn't loop the real aircraft without re-adding
        the same map markers every lap."""
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._on_clear_target()
        start_lat, start_lon, start_heading_deg, segments = _pattern_flight_path(kind, params)
        _waypoints, center_lat, center_lon, kind_label, dims_text = _pattern_waypoints(kind, params)
        self._sut_pattern = {
            "start_lat": start_lat, "start_lon": start_lon, "start_heading_deg": start_heading_deg,
            "segments": segments, "speed_kt": params["speed_kt"], "repeat": bool(params["repeat"]),
            "kind_label": kind_label, "center_lat": center_lat, "center_lon": center_lon, "dims_text": dims_text,
            # Progress is tracked by actual distance flown (see
            # _update_sut_pattern_guidance's own docstring for the real
            # bug this replaced), not wall-clock time - starts at the
            # aircraft's own current position if known, else the path's
            # own start point (only reachable if a pattern is somehow
            # requested before the very first telemetry sample arrives).
            "distance_flown_km": 0.0,
            "last_lat": (self._last_aircraft_position or (start_lat, start_lon))[0],
            "last_lon": (self._last_aircraft_position or (start_lat, start_lon))[1],
            # Lap-wrap tracking (session 37) - see _update_sut_pattern_
            # guidance's own docstring for why this exists alongside the
            # position-projected path_progress_km fix: a CLOSED loop
            # (circle/figure-8) returns to its own start point, so position
            # alone can never tell "just started lap 1" from "just wrapped
            # into lap 2" - laps_completed is incremented whenever
            # last_path_progress_km jumps from near-the-end back to
            # near-the-start, letting a non-repeating pattern's "has it
            # truly flown a complete pass" question still be answered from
            # real position instead of falling back to raw, uncorrected
            # odometry the way the very first version of this fix did.
            "laps_completed": 0,
            "last_path_progress_km": 0.0,
            "cross_track_km": 0.0,
            "pattern_params": dict(params),
            # Set below once it's known whether Speed Hold was actually
            # engaged (session 40) - used by _update_sut_pattern_guidance's
            # own live status text so it doesn't just always claim "Speed
            # Hold" regardless of which branch was actually taken.
            "speed_hold_engaged": False,
            # Session 44 - see _update_sut_pattern_guidance's own docstring:
            # tracks whether the heading axis has already been actively
            # disengaged for the CURRENT grounded stretch, so that gets
            # done once (not spammed every tick) and re-armed the moment
            # the aircraft is airborne again.
            "heading_disengaged_for_ground": False,
            # Session 46 follow-up - see _update_sut_pattern_guidance's own
            # docstring: the tangent-intercept capture-phase target,
            # solved ONCE and cached (not recomputed every tick, which
            # proved unstable on a small/tight loop) - None whenever not
            # currently in a capture phase.
            "capture_tangent_point": None,
            # Session 51 - see project_onto_path_tracked_km's own docstring:
            # an explicit "which segment of the path are we on" pointer,
            # carried forward tick to tick (not re-derived from scratch
            # each time) so a figure-8's two full-loop segments can't get
            # permanently stuck being measured against the first one.
            "current_segment_index": 0,
            # Session 51 - see project_onto_path_tracked_km's own
            # docstring: how far along ONLY the current segment (not the
            # whole path) the aircraft was last measured at - detecting
            # THIS specific value wrapping backward is what tells the
            # tracker "this segment just finished, move to the next one".
            "current_segment_along_km": 0.0,
        }
        # Session 39, real live bug report: "im in airport engine running
        # just put the figure 8 pattern on the map the sut aint moving" -
        # confirmed the aircraft was stationary (idle throttle) when the
        # pattern was started. Heading Bug mode (_engage_fly_to_heading,
        # every tick above) only ever commands ROLL/heading - it has never
        # touched throttle, same as a real autopilot's heading mode alone
        # can't get a stopped aircraft moving. The pattern's own speed_kt
        # was already being used for the path-timing math but never
        # actually commanded to the real aircraft - engaging Speed Hold
        # (Throttle) closes that gap, using the SAME mechanism the
        # Autopilot tab's own Speed Hold control already drives
        # (SPEED_MODES["Speed (Throttle)"], AutopilotController.
        # set_axis_mode) - proven-live, not a new mechanism.
        #
        # Session 40, second real live bug report: engaging it
        # UNCONDITIONALLY meant an aircraft already flying at a real cruise
        # speed (a fast jet at 250kt, say) had its throttle immediately
        # yanked toward the pattern's own configured speed_kt (Patterns
        # tab default: 80kt) - a huge, sudden deceleration that can
        # stall/depart controlled flight ("it just flew off away from the
        # set"). See _SUT_PATTERN_STATIONARY_SPEED_KT's own comment - only
        # engaged when the aircraft is genuinely stationary/taxiing;
        # otherwise its existing throttle/speed is left alone entirely,
        # since the corner-cutting fix (project_onto_path_km) already
        # tracks the curve correctly at whatever real speed the aircraft
        # actually has. Engaged once here (not re-pushed every tick like
        # the heading bug) since the autopilot's own speed-hold PID runs
        # continuously on its own once armed.
        current_groundspeed_kt = self._last_aircraft_groundspeed_kt
        engaging_speed_hold = current_groundspeed_kt is None or current_groundspeed_kt < _SUT_PATTERN_STATIONARY_SPEED_KT
        if engaging_speed_hold:
            speed_mode_value, speed_target_path = SPEED_MODES["Speed (Throttle)"]
            self._autopilot.set_axis_mode(SPEED_LOCK_PATH, speed_mode_value, speed_target_path, params["speed_kt"])
            # Session 41 - see _engage_fly_to_heading's identical comment;
            # same "keep the Autopilot tab's own controls in sync so
            # people aren't confused" fix, for the Speed axis.
            self._autopilot_panel.set_mode_selection(SPEED_LOCK_PATH, "Speed (Throttle)", params["speed_kt"])
        self._sut_pattern["speed_hold_engaged"] = engaging_speed_hold
        # Session 42, real live bug report right after session 41's crash
        # fix landed: "now it has trouble flying its stick to the land" -
        # a pattern start had ALWAYS only ever engaged Heading Bug + Speed
        # Hold, never anything on the Altitude axis at all - params
        # ["altitude_ft"] was already being carried around and even shown
        # in the status text below, but never actually commanded to the
        # real autopilot. That was invisible while Speed Hold engaged
        # unconditionally (session 39-40), because a stationary aircraft
        # given full throttle with no pitch/altitude command just stalled
        # and crashed (session 41's bug) - a different, louder symptom
        # that happened to mask this one. With that crash fixed, the
        # aircraft now accelerates cleanly on the ground exactly as
        # commanded, which finally exposed the real gap underneath: with
        # no Altitude axis mode engaged at all, nothing ever commands the
        # elevator, so a ground-started aircraft just speeds along the
        # runway forever ("stuck to the land") instead of climbing.
        #
        # Fixed by engaging Altitude Hold to the pattern's own configured
        # altitude_ft using the exact same mechanism the Autopilot tab's
        # own Altitude control already drives (ALTITUDE_MODES["Altitude
        # Hold"], AutopilotController.set_axis_mode + engage_kap140_
        # altitude) - proven-live, not a new mechanism, same precedent as
        # session 39's Speed Hold fix. Engaged unconditionally (like
        # Heading Bug, unlike the speed-hold gate above): Altitude Hold
        # converges smoothly via pitch/elevator rather than snapping a
        # throttle target, so there's no equivalent of session 40's
        # violent-deceleration stall risk here - a real aircraft already
        # near the target altitude just holds, one far below climbs, one
        # far above descends, all through the same gentle capture logic
        # the Autopilot tab's manual "Altitude Hold" mode already relies
        # on today.
        altitude_mode_value, altitude_target_path = ALTITUDE_MODES["Altitude Hold"]
        self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, altitude_mode_value, altitude_target_path, params["altitude_ft"])
        self._autopilot.engage_kap140_altitude(params["altitude_ft"])
        self._autopilot_panel.set_mode_selection(ALTITUDE_LOCK_PATH, "Altitude Hold", params["altitude_ft"])
        self._map_panel.set_sut_pattern_preview(sample_flight_path(start_lat, start_lon, start_heading_deg, segments))
        speed_status = f"Speed Hold {params['speed_kt']:.0f} kt" if engaging_speed_hold else "your own throttle (already flying)"
        self._patterns_panel.set_sut_pattern_status(
            f"Flying {kind_label} with SUT - {dims_text} - Alt {params['altitude_ft']:.0f} ft - "
            f"{speed_status} - {'looping' if params['repeat'] else 'one pass'}"
        )
        # Feasibility note (session 40) evaluated against whichever speed
        # will actually govern the turn - the configured speed_kt if Speed
        # Hold is being armed, or the aircraft's own real current speed if
        # it's already flying and being left alone (see this method's own
        # Speed Hold comment above).
        feasibility_speed_kt = params["speed_kt"] if engaging_speed_hold else current_groundspeed_kt
        feasibility_note = _pattern_feasibility_note(segments, feasibility_speed_kt or 0.0)
        status = f"Flying {kind_label} pattern with the main aircraft - {dims_text}"
        self.statusBar().showMessage(f"{status} ({feasibility_note})" if feasibility_note else status, 10000)
        # Session 60 - durable start/stop record (see database.py's
        # pattern_events table docstring); marker_id is None since the SUT
        # itself has no marker.
        self._logger.log_pattern_event(time.time(), None, "SUT (Main Aircraft)", kind_label, dims_text, "started")

    def _update_sut_pattern_guidance(self, sample: TelemetrySample) -> None:
        """Called from _on_sample every telemetry sample while
        self._sut_pattern is active - pursuit-guidance tracking of the
        pattern's exact curve, replacing the old polygon/waypoint-queue
        approach (see _on_pattern_fly_with_sut_requested's docstring for
        that earlier story).

        REAL BUG found live (session 36, user report: "figure 8 pattern
        not working on sut its going circles"): the first version of this
        method tracked progress by WALL-CLOCK elapsed time, converted to a
        path position via position_at_elapsed_time's own speed_kt-based
        timing model - which silently assumed the real aircraft flies at
        exactly the pattern's configured speed_kt (Patterns tab default:
        80kt). A Jaguar flown at, say, 250kt covers the path over 3x
        faster than the nominal model expects, so the lookahead point
        (only _SUT_PATTERN_LOOKAHEAD_KM ahead on that slow-crawling
        nominal timeline) barely moves at all in real terms - confirmed
        numerically: at 250kt vs an 80kt nominal model, the gap between
        where the real aircraft would be and where the model thinks it
        should be grows to several km within two minutes. The aircraft
        just orbits tightly near the front of a point that's barely
        advancing - for a figure-8 specifically, this reads as "stuck
        going in circles" because it can spend its entire flight looping
        near the very front of the FIRST loop, never getting far enough
        along the nominal timeline to reach the second one.

        Fixed by tracking progress via ACTUAL DISTANCE FLOWN (accumulated
        from real consecutive position fixes, self._sut_pattern's own
        distance_flown_km/last_lat/last_lon) instead of wall-clock time -
        converted to an equivalent elapsed_sec via distance_km / speed_kmh
        * 3600 purely so position_at_elapsed_time's existing speed_kt-based
        segment-duration math can be reused unchanged; this is NOT assumed
        to correlate with real wall-clock time at all anymore, so however
        fast or slow the real aircraft actually flies relative to the
        pattern's configured speed_kt, the model always represents exactly
        how far the aircraft has REALLY traveled - no assumption to
        violate, no gap to accumulate.

        Lookahead is now a fixed DISTANCE (_SUT_PATTERN_LOOKAHEAD_KM) ahead
        of that real progress, not a time - a real aircraft has to be
        steered into a curve, not snapped onto it, and aiming a bit further
        down the path than the aircraft has actually gotten is what makes
        that steering converge onto the path instead of chasing where it
        should already be (classic pursuit/lookahead guidance).

        Session 37, second real bug found and fixed - this one via a
        closed-loop simulation (a turn-rate-limited aircraft model actually
        steering off the commanded heading bug, unlike every earlier test
        here which fed the guidance a "perfect tracker" already exactly on
        the curve): even at a perfectly MATCHED configured/real speed, this
        method's own progress metric (raw cumulative distance_flown_km,
        with NO feedback about whether that distance was actually flown
        ALONG the curve) let the aircraft settle onto a circle measurably
        SMALLER than the one actually configured - simulated at ~3.4km
        actual vs 5.0km configured, converged and stable, not still
        drifting - classic "pure pursuit cuts the corner" behavior. Once
        cutting the corner, the odometer-based progress kept crediting full
        distance credit for that shorter, tighter path, which is exactly
        what let the aircraft keep flying a smaller, self-consistent (but
        WRONG) circle indefinitely instead of ever correcting back out to
        the true one. Root cause: progress was answering "how far has it
        driven", not "how far along the INTENDED curve is it" - those two
        only agree if the aircraft is already exactly ON the curve, which a
        pursuit controller never gets exactly right.

        Fixed by computing progress via project_onto_path_km (fgcore/
        mapping/emitters.py) instead - the arc-length position of the point
        on the TRUE curve nearest the aircraft's actual position, not raw
        odometry. This closes the feedback loop: cutting the corner now
        measurably advances progress SLOWER (a lot of that motion is
        sideways, not along-track), which widens the lookahead point back
        toward the true curve instead of reinforcing the cut - the
        self-correcting behavior real pure-pursuit path tracking is
        supposed to have. distance_flown_km itself is left as the plain
        raw-odometer total (still useful as its own "how far has it really
        flown" figure) - only the value fed into the curve-position lookups
        below changed.

        One consequence had to be handled explicitly: project_onto_path_km
        is periodic for a CLOSED loop (circle/figure-8 return to their own
        start point), so position alone can't distinguish "just started"
        from "just wrapped into another lap" - a non-repeating pattern's
        "has it actually finished" check can no longer rely on raw
        odometry for this (that's exactly the uncorrected signal being
        removed), but pure position isn't enough either. Fixed by detecting
        the wrap itself: whenever this tick's path_progress_km drops by
        more than half the total path length from the last tick's (i.e. it
        jumped from near-the-end back to near-the-start), laps_completed
        increments - total_progress_km (laps_completed full laps plus the
        current lap's own corrected position) is what actually feeds the
        curve lookups below, so a repeating pattern behaves identically to
        using path_progress_km alone (position_at_elapsed_time re-mods it
        by the total path length anyway), while a non-repeating pattern's
        completion is still answered from real position, not raw odometry."""
        pattern = self._sut_pattern
        pattern["distance_flown_km"] += haversine_distance_km(
            pattern["last_lat"], pattern["last_lon"], sample.latitude_deg, sample.longitude_deg
        )
        pattern["last_lat"], pattern["last_lon"] = sample.latitude_deg, sample.longitude_deg
        speed_kmh = max(pattern["speed_kt"], 1.0) * 1.852  # 1 kt = 1.852 km/h
        # Session 51, real live bug ("figure 8 has issues... almost did 8
        # but next half it circled around") - see project_onto_path_
        # tracked_km's own docstring for the full mechanism: a stateless
        # "nearest segment overall" search (project_onto_path_km) can get
        # permanently stuck re-attributing progress to a figure-8's FIRST
        # loop forever, since both loops are full 360-degree arcs that
        # touch at one shared point, and a full loop has no "past the end"
        # of its own to signal "you've left me now". Tracking an explicit
        # current-segment pointer (pattern["current_segment_index"]) AND
        # how far along that one specific segment the aircraft is
        # (pattern["current_segment_along_km"]) across ticks - the same
        # way a real flight computer tracks "which leg of the route", not
        # re-derived from position alone every time - fixes it; harmless
        # no-op for circle/racetrack (confirmed via simulation), which
        # never had this ambiguity to begin with.
        (
            path_progress_km,
            cross_track_km,
            pattern["current_segment_index"],
            pattern["current_segment_along_km"],
        ) = project_onto_path_tracked_km(
            sample.latitude_deg, sample.longitude_deg,
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"], pattern["segments"],
            pattern["current_segment_index"], pattern["current_segment_along_km"],
        )
        pattern["cross_track_km"] = cross_track_km
        total_path_length_km = sum(segment_length_km(s) for s in pattern["segments"])
        if total_path_length_km > 0 and pattern["last_path_progress_km"] - path_progress_km > total_path_length_km / 2.0:
            pattern["laps_completed"] += 1
        pattern["last_path_progress_km"] = path_progress_km
        total_progress_km = pattern["laps_completed"] * total_path_length_km + path_progress_km
        effective_elapsed_sec = total_progress_km / speed_kmh * 3600.0
        _lat0, _lon0, _hdg0, _idx0, finished = position_at_elapsed_time(
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"],
            pattern["segments"], pattern["speed_kt"], effective_elapsed_sec, pattern["repeat"],
        )
        if finished and not pattern["repeat"]:
            self.statusBar().showMessage(f"{pattern['kind_label']} pattern complete", 6000)
            self._on_clear_sut_pattern()
            return
        # Session 41, user ask: "its very inaccurate its takes long time to
        # stabalize the aircraft... need to make something that it
        # transitons well when entering a new pattern... it should be
        # smooth". _SUT_PATTERN_LOOKAHEAD_KM's own fixed 0.5km was tuned
        # around the Patterns tab's 80kt default - at a real fast-jet
        # speed (250-450kt), that same fixed DISTANCE is only a couple of
        # SECONDS ahead, far too short a look-ahead horizon for stable
        # pursuit tracking (classic pure-pursuit tuning fact: lookahead
        # needs to scale with speed - a too-short lookahead at high speed
        # causes exactly this "aggressive, oscillatory, slow to settle"
        # symptom, since the commanded bearing has to swing harder and
        # more often to keep chasing a near point that's moving fast
        # relative to how tightly the aircraft can actually turn).
        # Lookahead is now the LARGER of the original fixed floor (keeps
        # slow/GA aircraft behaving exactly as before) and a fixed TIME
        # headway at the aircraft's REAL current speed - the standard fix
        # for this exact class of symptom.
        real_speed_kmh = max(sample.groundspeed_kt, 1.0) * 1.852
        lookahead_km = max(_SUT_PATTERN_LOOKAHEAD_KM, real_speed_kmh * _SUT_PATTERN_LOOKAHEAD_SEC / 3600.0)
        # Session 46 - see _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG's own comment
        # for the live-diagnosed oscillation this caps: capping the speed-
        # scaled lookahead above at whatever distance sweeps at most
        # _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG of arc around the pattern's
        # own TIGHTEST turn - a no-op for a pattern whose radius already
        # dwarfs the speed-scaled lookahead (the normal case), but stops a
        # fast aircraft on a small/tight pattern from being aimed so far
        # around the curve that the required bearing sweeps unevenly and
        # fast enough to hunt instead of tracking smoothly.
        tightest_radius_km = _tightest_arc_radius_km(pattern["segments"])
        if tightest_radius_km is not None:
            # Never cap below the numerical-stability floor above (a near-
            # zero lookahead on a truly tiny pattern would just trade one
            # bad symptom for another - a noisy, ill-defined bearing).
            max_lookahead_km = max(
                tightest_radius_km * math.radians(_SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG), _SUT_PATTERN_LOOKAHEAD_KM
            )
            lookahead_km = min(lookahead_km, max_lookahead_km)
        lookahead_elapsed_sec = (total_progress_km + lookahead_km) / speed_kmh * 3600.0
        lookahead_lat, lookahead_lon, _hdg, _idx, _fin = position_at_elapsed_time(
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"],
            pattern["segments"], pattern["speed_kt"], lookahead_elapsed_sec, pattern["repeat"],
        )
        bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, lookahead_lat, lookahead_lon)
        # Session 46 follow-up, user ask: "make the transition when getting
        # into a pattern smoooth it should know and be ready when it gets
        # in the pattern... how would u do it". Simulation showed the
        # nearest-point+lookahead aim point above, while itself smooth and
        # non-oscillating (session 46's own fix), can still demand an
        # unnecessarily large initial turn when starting far from the
        # curve - its aim point is always "wherever the aircraft currently
        # projects onto the path", which has no particular relationship to
        # a GOOD intercept geometry. While genuinely far from the curve
        # (cross-track bigger than the tracking lookahead itself even
        # covers - beyond that, "nearest point + lookahead" is operating
        # outside the regime it was tuned for anyway), aim at the TRUE
        # TANGENT POINT onto whichever full-loop arc (a circle, or one
        # loop of a figure-8) is closest to entering instead - see
        # tangent_intercept_point_km's own docstring for why that's the
        # textbook-smoothest possible join.
        #
        # TWO real bugs caught before shipping, via the SAME closed-loop
        # simulation discipline session 37's own lesson established (never
        # trust "should work" without running it):
        #
        # 1. Recomputing the tangent point fresh every tick, from the
        # aircraft's own constantly-moving position, is NOT the same
        # problem as ordinary pursuit and can be badly UNSTABLE for a
        # small/tight loop - a small change in position shifts a small
        # circle's own tangent point by a much bigger ANGLE than the same
        # shift would on a large one (the same "small circle exaggerates
        # angular effects" principle session 46's own lookahead-arc-cap
        # fix already had to account for). Fixed by computing the tangent
        # point ONCE per capture phase and flying a genuinely straight
        # line at that FIXED point (pattern["capture_tangent_point"]) -
        # exactly the textbook Dubins "straight-then-curve" join, not a
        # continuously-re-aimed pursuit target.
        #
        # 2. Even with a fixed target point, deciding "close enough to
        # switch back to normal tracking" via the ordinary path-wide
        # cross_track_km (how far from ANY part of the curve) rather than
        # distance to the SPECIFIC point being flown to is wrong while
        # still approaching it from an angle: the aircraft's own turning
        # arc en route can pass close enough to some OTHER part of the
        # circle to trip that threshold well before actually reaching the
        # intended tangent point, handing back to a normal-tracking bearing
        # that can be wildly different from the one just being flown -
        # reproduced directly: a 2km-radius circle at 540kt (this session's
        # own stress case) hunted at up to 70 deg/s from exactly this
        # premature handback, not from the tangent math itself. Fixed by
        # measuring proximity to the CACHED point specifically instead.
        #
        # Re-arms for a later touch-and-go/overshoot the same way the
        # on-ground heading-disengage flag does (sessions 43/44). Falls
        # back to the plain lookahead aim point whenever no full-loop arc
        # applies (a racetrack's turns are partial, not full loops; a
        # custom route has no arcs) or the aircraft is already inside it.
        joining_pattern = False
        if pattern["capture_tangent_point"] is not None:
            distance_to_tangent_km = haversine_distance_km(
                sample.latitude_deg, sample.longitude_deg, *pattern["capture_tangent_point"]
            )
            if distance_to_tangent_km > lookahead_km:
                bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, *pattern["capture_tangent_point"])
                joining_pattern = True
            else:
                pattern["capture_tangent_point"] = None
        elif cross_track_km > lookahead_km:
            tangent_point = nearest_full_loop_tangent_km(
                sample.latitude_deg, sample.longitude_deg,
                pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"], pattern["segments"],
            )
            if tangent_point is not None:
                pattern["capture_tangent_point"] = tangent_point
                bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, *tangent_point)
                joining_pattern = True
        # Session 43, second real live bug from the same report ("heading
        # to it randomly going around map") - live read-only telnet
        # diagnosis (same technique as session 41, against the user's own
        # running session) showed the real heading cycling through the
        # ENTIRE compass roughly every 4-5 seconds (a near-perfectly
        # uniform ~80 deg/s rotation) while roll stayed near level (-1 to
        # -2 degrees) and weight-on-wheels stayed true throughout - not a
        # banked turn at all, a ground spin. Root cause: Heading Bug
        # ("dg-heading-hold") steers by BANKING the aircraft, which is
        # meaningless while the wheels are on the ground (real weight-on-
        # wheels structurally prevents any real bank) - pushing it anyway
        # apparently drives this aircraft's ground-handling model (rudder/
        # nosewheel authority, a control channel this app's autopilot
        # abstraction never touches at all) into a runaway, continuously-
        # saturated turn instead, since the heading error a bank-based
        # mode expects to resolve by rolling never actually resolves while
        # grounded.
        #
        # Session 44 correction, found via a SECOND live telnet read after
        # session 43's fix shipped: merely not PUSHING a new heading-bug
        # value while grounded wasn't enough - if Heading Bug had already
        # been engaged (e.g. the pattern was started while briefly
        # airborne, or a bounce/touch-and-go re-grounds mid-pattern), the
        # MODE stayed active, still continuously commanding aileron toward
        # whatever bearing was last pushed before touchdown. The live data
        # showed exactly that: `hdg_lock` stuck on `dg-heading-hold` and
        # `hdg_bug` frozen at one value for 20+ seconds on the ground, real
        # heading still swinging +-25 degrees the whole time - the same
        # ground-handling fight as before, just against a stale target
        # instead of a continuously-advancing one. Not commanding a NEW
        # value isn't the same as not commanding at all.
        #
        # Fixed by actually DISENGAGING the heading axis (mode "") the
        # moment the aircraft is found on the ground, not just freezing
        # it - done once per grounded stretch (pattern["heading_disengaged_
        # for_ground"]) rather than every tick, resetting the moment
        # telemetry reports airborne again so a later touch-and-go
        # re-disengages too. Speed Hold/Altitude Hold (engaged at pattern
        # start, session 42) are enough on their own to accelerate and
        # climb the aircraft off the runway on whatever heading it already
        # has, same as a real takeoff roll, with the ailerons left
        # completely neutral until there's something for them to actually
        # do - pursuit steering re-engages fresh once telemetry confirms
        # the aircraft is genuinely airborne.
        #
        # Session 48 correction, found via a THIRD live telnet read - this
        # time an actual crash: "genuinely airborne" needs more than a bare
        # on_ground==False for one sample - see _SUT_PATTERN_SAFE_AGL_FT's
        # own comment for the live sequence (a marginal ~7-8ft-AGL bounce,
        # Heading Bug re-engaging into a hard bank the instant weight-on-
        # wheels blipped false, crashing outright before ever gaining real
        # altitude). Held to the same "not safely airborne yet" state (and
        # the same status message) until altitude_agl_ft clears a real
        # margin too, not just until the gear sensor's own single noisy
        # sample says so.
        if sample.on_ground or sample.altitude_agl_ft < _SUT_PATTERN_SAFE_AGL_FT:
            if not pattern["heading_disengaged_for_ground"]:
                self._autopilot.set_axis_mode(HEADING_LOCK_PATH, "", None, None)
                self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Off", 0.0)
                pattern["heading_disengaged_for_ground"] = True
            self._patterns_panel.set_sut_pattern_status(
                f"Flying {pattern['kind_label']} with SUT - accelerating for takeoff before steering into the pattern..."
            )
            return
        pattern["heading_disengaged_for_ground"] = False
        # Same ~1/sec throttle and same full-reengage-sequence rationale as
        # the plain Fly-To case (_engage_fly_to_heading's own docstring) -
        # the heading bug itself tracks continuously between pushes via the
        # aircraft's own autopilot/physics, this just keeps nudging the
        # commanded value forward as the lead point advances along the curve.
        if time.monotonic() - self._last_heading_bug_push_time >= 1.0:
            self._engage_fly_to_heading(bearing)
        self._map_panel.map_view.set_active_target(lookahead_lat, lookahead_lon, f"{pattern['kind_label']} (SUT)")
        # Live cross-track readout (session 37) - the direct, human-visible
        # confirmation that the corner-cutting fix above is actually
        # holding: how far the aircraft is from the TRUE curve right now,
        # not just "a pattern is running" with no way to see whether it's
        # tracking well or badly.
        speed_status = f"Speed Hold {pattern['speed_kt']:.0f} kt" if pattern["speed_hold_engaged"] else "your own throttle"
        # "it should know and be ready when it gets in the pattern" - the
        # status line now says so explicitly during the tangent-intercept
        # capture phase above, instead of using the same "tracking N m off
        # the true curve" wording a smoothly-converging capture and a
        # genuinely bad tracking problem would otherwise share.
        progress_status = (
            f"joining - intercepting the curve ({cross_track_km * 1000.0:.0f} m out)"
            if joining_pattern
            else f"tracking {cross_track_km * 1000.0:.0f} m off the true curve"
        )
        # Session 54, user ask: "add accurate pattern timing... When a
        # repeating pattern starts another cycle, do not hide the timing
        # information" - laps_completed (session 51) was already tracked
        # but never actually surfaced anywhere in the UI until now.
        cycle_status = pattern_cycle_status(
            pattern["laps_completed"], path_progress_km, total_path_length_km, pattern["speed_kt"], pattern["repeat"],
        )
        cycle_status_text = (
            f"Cycle {cycle_status.cycle_number}" + (" (repeating)" if cycle_status.repeating else " (single pass)")
            + f" - Elapsed {format_cycle_duration(cycle_status.elapsed_in_cycle_sec)}"
            + f" - Last {format_cycle_duration(cycle_status.last_cycle_duration_sec)}"
            + f" - Completed {cycle_status.completed_cycles}"
        )
        self._patterns_panel.set_sut_pattern_status(
            f"Flying {pattern['kind_label']} with SUT - {pattern['dims_text']} - {speed_status} - "
            f"{progress_status} - {cycle_status_text}"
        )

    def _on_clear_sut_pattern(self) -> None:
        """The dedicated "Stop SUT Pattern" button (session 33, user ask:
        "we should have a clear button for the pattern for only emitters
        and sut separately") - also called on natural pattern completion
        and from _set_active_target/_on_clear_target for mutual exclusivity
        (see self._sut_pattern's own comment)."""
        if self._sut_pattern is None:
            return
        # Session 60 - durable start/stop record, logged before the state
        # dict is dropped below (it's the only place kind_label/dims_text
        # for THIS run still exist).
        self._logger.log_pattern_event(
            time.time(), None, "SUT (Main Aircraft)",
            self._sut_pattern["kind_label"], self._sut_pattern["dims_text"], "stopped",
        )
        self._sut_pattern = None
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()
        self._map_panel.clear_sut_pattern_preview()
        self._patterns_panel.clear_sut_pattern_status()

    def _on_pattern_context_requested(self, lat: float, lon: float, kind: str, fly_with_sut: bool) -> None:
        """The map's right-click "Fly Pattern Here" (session 16,
        MapView.contextMenuEvent) - "right-click and go", for whoever
        just wants a pattern here without a trip to the Patterns tab.
        Routes to the exact same two handlers the Patterns tab's own two
        buttons per card use, so there's no behavior difference between
        "the tab" and "the map shortcut" beyond how the center/dimensions
        were chosen.

        Session 36, user ask: "make an option where can set how big the
        pattern should be for both sut and airborne emitters" - this used
        to always use _DEFAULT_PATTERN_PARAMS verbatim with no way to
        change anything short of the Patterns tab's fuller form. Now pops
        a small MapPatternParamsDialog (pre-filled from those same
        defaults) so size/altitude/speed/repeat can be set right here,
        for either "who flies it" choice - Cancel starts nothing, same as
        dismissing the right-click menu itself would.

        Session 51 addition, user ask: "the speed depends on each flight
        what it will do at that speed... like for other flight should be
        able to know whats its optimal speed" - there's no real way to
        know a given aircraft's "optimal" pattern speed in the abstract
        (no performance database this app can reach), but if you're
        flying this SUT pattern with the main aircraft and it's already
        genuinely airborne, the speed IT IS ALREADY FLYING AT is a far
        better default than a fixed generic number - you already found
        that speed by flying it, which is exactly what "know its optimal
        speed" is really asking for. Pre-fills the dialog's Speed field
        with the aircraft's own current groundspeed instead of the static
        default whenever that applies (fly_with_sut, and genuinely
        airborne - see _SUT_PATTERN_STATIONARY_SPEED_KT's own threshold);
        still fully editable, and untouched for a brand-new airborne
        emitter (which has no "current speed" of its own to borrow) or a
        stationary/not-yet-connected aircraft."""
        default_params = _DEFAULT_PATTERN_PARAMS[kind]
        if (
            fly_with_sut
            and self._last_aircraft_groundspeed_kt is not None
            and self._last_aircraft_groundspeed_kt >= _SUT_PATTERN_STATIONARY_SPEED_KT
        ):
            default_params = dict(default_params)
            default_params["speed_kt"] = round(self._last_aircraft_groundspeed_kt)
        dialog = MapPatternParamsDialog(kind, default_params, self)
        if dialog.exec() != QDialog.Accepted:
            return
        params = dialog.dimensions()
        params["center_lat"] = lat
        params["center_lon"] = lon
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested(kind, params)
        else:
            self._on_pattern_start_requested(kind, params)

    def _on_airborne_emitter_edited(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float
    ) -> None:
        self._marker_store.update_position(marker_id, lat, lon)
        if marker_id in self._airborne_emitter_state:
            state = self._airborne_emitter_state[marker_id]
            # Session 62, user ask: "i want it to be realistic like [SUT]
            # for emitters" - altitude is no longer snapped instantly to
            # the requested value here; only the TARGET changes, so
            # _on_airborne_emitter_tick's own climb-rate-limited ramp
            # (step_altitude_ft_toward) carries it there realistically
            # over the next several ticks, the same way a real aircraft
            # climbs/descends to a newly-commanded altitude rather than
            # teleporting to it. lat/lon/heading stay instant repositioning
            # - an established, separate design decision (direct manual
            # input overrides automation immediately), unrelated to this
            # ask about realistic MOTION, not instant placement.
            #
            # Session 63 bug found by review: that ramp only ever runs
            # inside _on_airborne_emitter_tick's per-tick loop, which
            # skips a speed_kt<=0 emitter ENTIRELY (`continue`, before
            # ever reaching the altitude/bank/pitch code) - so an edit
            # that leaves this emitter stopped would set target_altitude_
            # ft and then never actually get another tick to act on it,
            # silently doing nothing forever (no error, "Airborne emitter
            # updated" still shows). Applied instantly instead, same
            # "manual reposition, not a maneuver" treatment lat/lon/
            # heading already get - correct anyway, since a genuinely
            # stopped/parked emitter has no airspeed to climb with in the
            # first place. Also explicitly levels bank/pitch/vertical
            # speed for the same reason _on_airborne_route_stop does: no
            # further ticks are coming to ease them down on their own.
            if speed_kt > 0:
                state.update(
                    lat=lat, lon=lon, target_altitude_ft=altitude_ft, heading_deg=heading_deg,
                    speed_kt=speed_kt, segments=None,
                )
            else:
                state.update(
                    lat=lat, lon=lon, altitude_ft=altitude_ft, target_altitude_ft=altitude_ft,
                    heading_deg=heading_deg, speed_kt=speed_kt, segments=None,
                    bank_deg=0.0, pitch_deg=0.0, vertical_speed_fps=0.0,
                )
            slot = state["slot"]
            # The CURRENT (pre-ramp) altitude, not the new target - this
            # emitter genuinely hasn't climbed/descended yet, so the
            # one-shot push below should say where it actually is right
            # now; the regular tick loop's own next push (within
            # _AIRBORNE_EMITTER_TICK_INTERVAL_MS) carries the real,
            # ramped value from there. Same reasoning for bank/pitch
            # (session 63) - segments=None above will ramp them back to
            # level over the next few ticks, but AT THIS EXACT MOMENT the
            # emitter may genuinely still be banked/climbing from before
            # the edit, so this one-shot push should say so truthfully
            # rather than silently reporting a level flight that hasn't
            # actually happened yet. (For the speed_kt<=0 branch above,
            # these already ARE the final values - nothing left to ramp.)
            push_altitude_ft = state["altitude_ft"]
            push_bank_deg = state.get("bank_deg", 0.0)
            push_pitch_deg = state.get("pitch_deg", 0.0)
        else:
            self._register_airborne_emitter(marker_id, lat, lon, altitude_ft, heading_deg, speed_kt)
            slot = self._airborne_emitter_state[marker_id]["slot"]
            push_altitude_ft = altitude_ft
            push_bank_deg = 0.0
            push_pitch_deg = 0.0
        self._refresh_markers()
        if self._autopilot is not None:
            self._autopilot.set_airborne_emitter_position(
                slot, lat, lon, push_altitude_ft, heading_deg, roll_deg=push_bank_deg, pitch_deg=push_pitch_deg
            )
        self.statusBar().showMessage(f"Airborne emitter updated - slot {slot}", 5000)

    def _on_airborne_route_set(self, marker_id: int, waypoints: list, repeat: bool, speed_kt: float) -> None:
        """Route table Apply, from the control dialog's "Start Route"
        button (which always emits this immediately followed by
        airborne_route_start - see AirborneEmitterControlDialog._on_start_route).
        Stored as plain waypoints, not yet turned into Segments - the
        path's actual start point (needed to build the very first leg) is
        wherever the emitter happens to be at the moment the route is
        actually started (_on_airborne_route_start), which is only "now"
        by coincidence, not by guarantee."""
        if marker_id not in self._airborne_emitter_state:
            return
        state = self._airborne_emitter_state[marker_id]
        state.update(pending_route_waypoints=waypoints, route_repeat=repeat, route_speed_kt=speed_kt, segments=None)
        self.statusBar().showMessage(f"Route set - {len(waypoints)} waypoint(s), click Start Route to fly it", 5000)

    def _on_airborne_route_start(self, marker_id: int) -> None:
        """Builds the actual flight path (session 22 - see
        fgcore/mapping/emitters.py's Segment/waypoints_to_segments) from
        wherever the emitter currently sits through every waypoint in
        _on_airborne_route_set's table, in order - the exact same
        current-position-plus-table-waypoints route the old tick-based
        advance_along_route flew, just evaluated as a closed-form path now
        instead of accumulated tick by tick."""
        state = self._airborne_emitter_state.get(marker_id)
        if state is None or not state.get("pending_route_waypoints"):
            return
        waypoints = state["pending_route_waypoints"]
        start_lat, start_lon = state["lat"], state["lon"]
        start_heading_deg = initial_bearing_deg(start_lat, start_lon, waypoints[0][0], waypoints[0][1])
        segments = waypoints_to_segments([(start_lat, start_lon)] + list(waypoints))
        state.update(
            segments=segments,
            route_index=0,
            path_start_lat=start_lat,
            path_start_lon=start_lon,
            path_start_heading_deg=start_heading_deg,
            path_start_time=time.monotonic(),
            speed_kt=state.get("route_speed_kt", 80.0),
        )

    def _on_airborne_route_stop(self, marker_id: int) -> None:
        state = self._airborne_emitter_state.get(marker_id)
        if state is not None:
            state["speed_kt"] = 0.0
            # Session 63 bug found by review: the tick loop's own
            # `if state["speed_kt"] <= 0: continue` guard means a stopped
            # emitter never gets another tick to run - so bank_deg/
            # pitch_deg/vertical_speed_fps used to stay frozen at
            # whatever partial value they held the instant Stop was
            # clicked (e.g. mid-turn bank, a climb in progress), forever
            # after - contradicting compute_pitch_deg's own "0 for a
            # stopped emitter" contract, and showing a fictitious bank/
            # climb for an emitter the map, the Emitters tab, the fast UDP
            # feed, and the logged data all agree has stopped. Snapped
            # directly to level here instead of left to ease down over
            # ticks that will never come.
            state["bank_deg"] = 0.0
            state["pitch_deg"] = 0.0
            state["vertical_speed_fps"] = 0.0
            # Also cancels any pending climb/descent target - otherwise a
            # manual altitude edit still converging when Stop is clicked
            # would leave target_altitude_ft != altitude_ft, and this
            # emitter will never tick again to finish (or even continue)
            # that climb once speed_kt is 0.
            state["target_altitude_ft"] = state["altitude_ft"]
            # Session 60 - durable start/stop record, only for an actual
            # tagged pattern (pattern_kind_label - see
            # _on_pattern_start_requested), not a plain hand-built custom
            # route with no defining shape (those were never tagged/shown
            # in the Patterns tab's live table either, for the same
            # reason - see that state key's own comment in
            # _on_pattern_start_requested).
            #
            # Session 61 bug fix - also gated on pattern_running (not just
            # pattern_kind_label, which is never cleared once a pattern is
            # tagged) so this can't log a SECOND "stopped" row if Stop is
            # invoked twice (e.g. once here, then again via
            # _on_marker_remove_requested removing the same, already-
            # stopped emitter) - see _register_airborne_emitter's own
            # "pattern_running" comment for the full story.
            if state.get("pattern_kind_label") and state.get("pattern_running"):
                self._logger.log_pattern_event(
                    time.time(), marker_id, self._marker_name(marker_id),
                    state["pattern_kind_label"], state.get("pattern_dims_text"), "stopped",
                )
                state["pattern_running"] = False
        self._map_panel.clear_emitter_pattern_preview(marker_id)

    def _on_airborne_emitter_view_requested(self, marker_id: int) -> None:
        """"View This Emitter (3rd Person)" (session 33/34, user ask: "can
        we view the airborne emitter 3d person view") - experimental, see
        AutopilotController.view_airborne_emitter's own docstring for the
        full mechanism and why it's opt-in."""
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        state = self._airborne_emitter_state.get(marker_id)
        if state is None:
            return
        self._autopilot.view_airborne_emitter(state["slot"])
        # Session 54 - remembered so _on_marker_remove_requested can reset
        # the view automatically if THIS specific emitter gets removed
        # while still being chased (see that method's own docstring for
        # the bug this closes).
        self._chased_emitter_marker_id = marker_id
        self.statusBar().showMessage(
            "Switched FlightGear's view - requires \"Enable emitter chase view\" to actually take effect "
            "(Emitters panel setup); otherwise this is a no-op.",
            8000,
        )

    def _on_airborne_emitter_view_stop_requested(self) -> None:
        self._chased_emitter_marker_id = None
        if self._autopilot is not None:
            self._autopilot.stop_viewing_airborne_emitter()

    def _on_clear_all_emitter_patterns(self) -> None:
        """"Clear All Emitter Patterns" button (session 33, user ask: "a
        clear button for the pattern for only emitters and sut
        separately") - stops every currently-pattern-following airborne
        emitter at once via the same "stop, don't delete" mechanism
        _on_airborne_route_stop already uses for one at a time (sets
        speed to 0; the emitter marker itself stays on the map, same as
        stopping one manually)."""
        stopped = 0
        for marker_id, state in self._airborne_emitter_state.items():
            if state.get("segments") and state["speed_kt"] > 0:
                self._on_airborne_route_stop(marker_id)
                stopped += 1
        if stopped:
            self.statusBar().showMessage(f"Stopped {stopped} emitter pattern(s)", 5000)
        else:
            self.statusBar().showMessage("No emitter patterns are currently active", 5000)

    def _on_airborne_emitter_tick(self) -> None:
        """Session 22 rewrite: a route/pattern-following emitter
        (state["segments"] set) now evaluates its exact position directly
        from elapsed time via position_at_elapsed_time - not accumulated
        tick by tick like advance_along_route used to - so however often
        this timer fires, the result is exact, and however long a
        repeating pattern loops for, it can't drift. A manually-driven
        emitter (constant heading/speed, no route - state["segments"] is
        None) still uses the simpler tick-based advance_airborne_position,
        since there's no waypoint/turn to lose accuracy around there.

        This is also what makes _AIRBORNE_EMITTER_TICK_INTERVAL_MS safe to
        run faster than 1Hz for local map smoothness (see its own
        constant comment) - a higher call rate here just means more, still
        exact, samples of the same fixed path, not faster accumulation of
        error."""
        moved = False
        active_routes = []
        active_patterns = []
        marker_names = {m.id: m.name for m in self._emitter_markers}
        now = time.monotonic()
        manual_tick_elapsed_sec = _AIRBORNE_EMITTER_TICK_INTERVAL_MS / 1000.0
        for marker_id, state in self._airborne_emitter_state.items():
            if state["speed_kt"] <= 0:
                continue
            segments = state.get("segments")
            if segments:
                elapsed_sec = now - state["path_start_time"]
                speed_kt_for_cycle = state["speed_kt"]
                new_lat, new_lon, new_heading, new_index, reached_final = position_at_elapsed_time(
                    state["path_start_lat"], state["path_start_lon"], state["path_start_heading_deg"],
                    segments, state["speed_kt"], elapsed_sec, repeat=state["route_repeat"],
                )
                state["route_index"] = new_index
                state["heading_deg"] = new_heading
                # Session 54 - pattern cycle/timing info (see
                # pattern_cycle_status's own docstring for the full
                # rationale) - derived purely from elapsed_sec/segments/
                # speed_kt_for_cycle (captured above, before reached_final
                # can zero state["speed_kt"] below), no new persisted
                # "when did this cycle start" clock of its own. An
                # airborne emitter's path is flown as an exact elapsed-
                # time evaluation (position_at_elapsed_time), so
                # laps_completed here is an exact floor-division, not an
                # accumulated/estimated count.
                total_length_km = sum(segment_length_km(s) for s in segments)
                cycle_duration_sec = sum(segment_duration_sec(s, speed_kt_for_cycle) for s in segments)
                if state["route_repeat"] and 0 < cycle_duration_sec < float("inf"):
                    laps_completed = int(elapsed_sec // cycle_duration_sec)
                    elapsed_in_cycle_sec = elapsed_sec % cycle_duration_sec
                else:
                    laps_completed = 1 if reached_final else 0
                    elapsed_in_cycle_sec = cycle_duration_sec if reached_final else elapsed_sec
                path_progress_km = (
                    total_length_km * (elapsed_in_cycle_sec / cycle_duration_sec)
                    if 0 < cycle_duration_sec < float("inf") else 0.0
                )
                state["cycle_status"] = pattern_cycle_status(
                    laps_completed, path_progress_km, total_length_km, speed_kt_for_cycle, state["route_repeat"],
                )
                if reached_final:
                    state["speed_kt"] = 0.0
                    # Session 63 bug found by review - same reasoning as
                    # _on_airborne_route_stop's own identical fix: once
                    # speed_kt hits 0 here, the tick loop's own speed<=0
                    # guard means this emitter never runs again to finish
                    # easing bank/pitch/vertical-speed down to level -
                    # snapped directly to it instead of left frozen
                    # partway through whatever ramp was in progress.
                    state["bank_deg"] = 0.0
                    state["pitch_deg"] = 0.0
                    state["vertical_speed_fps"] = 0.0
                    state["target_altitude_ft"] = state["altitude_ft"]
                    # Session 61 bug fix - a non-repeating tagged pattern
                    # reaching the end of its path on its own (never
                    # Stopped or removed by the user) used to log NO
                    # "stopped" pattern_events row at all - only
                    # _on_airborne_route_stop and _on_marker_remove_
                    # requested did, so this specific path was the one gap
                    # session 60's own "otherwise its history would show
                    # started and nothing else, forever" reasoning was
                    # actually trying to close, but missed. Guarded on
                    # pattern_running (see _register_airborne_emitter's own
                    # comment) so this can't double-log if some other path
                    # already logged the stop first.
                    if state.get("pattern_kind_label") and state.get("pattern_running"):
                        self._logger.log_pattern_event(
                            time.time(), marker_id, marker_names.get(marker_id, self._marker_name(marker_id)),
                            state["pattern_kind_label"], state.get("pattern_dims_text"), "stopped",
                        )
                        state["pattern_running"] = False
                # Coordinated-turn TARGET bank angle for whichever segment
                # it's currently on (0 on a straight leg) - session 33,
                # user ask: the emitter "should be like real aircraft...
                # how it turns... roll". See compute_bank_deg's own
                # docstring. Session 62: this is the target the roll-rate
                # ramp below eases TOWARD, not the value used directly
                # anymore - see step_bank_deg_toward's own docstring for
                # the "snapped instantly" bug this replaces.
                target_bank_deg = compute_bank_deg(segments[new_index], state["speed_kt"])
            else:
                new_lat, new_lon = advance_airborne_position(
                    state["lat"], state["lon"], state["heading_deg"], state["speed_kt"], manual_tick_elapsed_sec,
                )
                # A manually-driven emitter flies a constant heading, not a
                # turn - level is its TARGET bank (ramped toward below,
                # same as any other target - session 62: if this emitter
                # was mid-turn a moment ago and just switched to manual
                # control, it now rolls back out to level instead of
                # snapping flat instantly).
                target_bank_deg = 0.0
            # Session 62, user ask: "see how sut is giving data i want it
            # to be realistic like that for emitters" - SUT's own roll
            # comes from FlightGear's real flight-dynamics model, so a
            # turn rolls in/out smoothly over a couple seconds; an
            # emitter's bank used to jump straight to compute_bank_deg's
            # exact value the instant a turn segment started (and back to
            # 0 the instant it ended). Ramped at a realistic bounded roll
            # rate instead - see step_bank_deg_toward's own docstring.
            # This is purely a display/logged/networked value (same as
            # compute_bank_deg's own docstring already establishes) - it
            # never feeds back into the exact lat/lon path math above, so
            # ramping it here can't introduce any position drift.
            bank_deg = step_bank_deg_toward(state.get("bank_deg", 0.0), target_bank_deg, manual_tick_elapsed_sec)
            state["lat"], state["lon"] = new_lat, new_lon
            state["bank_deg"] = bank_deg
            # Session 62 - same realism ask, for altitude/pitch: altitude
            # used to jump straight to whatever value was requested
            # (a manual edit, or a new pattern's own configured altitude)
            # with no climb/descend concept at all - pitch was hardcoded
            # 0.0 everywhere as a result (see emitters_panel.py's own old
            # "Pitch (deg)" column comment). Now ramps at a bounded,
            # realistic climb/descent rate toward target_altitude_ft
            # (set equal to altitude_ft unless _on_airborne_emitter_edited
            # actually requested a different one), with a genuinely
            # derived vertical_speed_fps/pitch_deg instead of fabricated
            # zeros. Also purely display/logged - the horizontal path math
            # above never reads altitude at all.
            new_altitude_ft, vertical_speed_fps = step_altitude_ft_toward(
                state["altitude_ft"], state.get("target_altitude_ft", state["altitude_ft"]), manual_tick_elapsed_sec
            )
            state["altitude_ft"] = new_altitude_ft
            state["vertical_speed_fps"] = vertical_speed_fps
            state["pitch_deg"] = compute_pitch_deg(vertical_speed_fps, state["speed_kt"])
            self._marker_store.update_position(marker_id, new_lat, new_lon)
            self._map_panel.map_view.record_emitter_position(marker_id, new_lat, new_lon)
            # Session 57 - when the fast UDP feed is enabled, it (sent once
            # below, after this loop, covering every registered emitter in
            # one packet) is the ONLY channel emitter positions travel
            # over - no telnet traffic for emitters at all in that mode,
            # so the two paths never fight over the same property. See
            # fgcore/network/udp_emitter_feed.py's own module docstring
            # for why this gets meaningfully lower latency than telnet
            # ever could (no round trip, not just a faster one).
            if self._autopilot is not None and self._emitter_feed_sender is None:
                self._autopilot.set_airborne_emitter_position(
                    state["slot"], new_lat, new_lon, state["altitude_ft"], state["heading_deg"],
                    roll_deg=bank_deg, pitch_deg=state["pitch_deg"],
                )
            moved = True
            distance_to_next_km = None
            if segments:
                distance_to_next_km = _segment_remaining_distance_km(
                    new_lat, new_lon, state["path_start_lat"], state["path_start_lon"], state["path_start_heading_deg"],
                    segments, state["speed_kt"], state["route_index"],
                )
                active_routes.append({
                    "marker_id": marker_id,
                    "name": marker_names.get(marker_id, f"Emitter {marker_id}"),
                    "route_index": state["route_index"],
                    "route_len": len(segments),
                    "speed_kt": state["speed_kt"],
                    "repeat": state["route_repeat"],
                    "distance_to_next_km": distance_to_next_km,
                    "bank_deg": bank_deg,
                })
                # Only routes started from the Patterns tab carry this
                # metadata (see _on_pattern_start_requested) - a route
                # built by hand in the Emitters tab's control dialog has no
                # single defining "kind", so it stays out of this list
                # rather than showing up with blank dimensions.
                if state.get("pattern_kind_label"):
                    pattern_params = state.get("pattern_params") or {}
                    active_patterns.append({
                        "marker_id": marker_id,
                        "name": marker_names.get(marker_id, f"Emitter {marker_id}"),
                        "kind_label": state["pattern_kind_label"],
                        "center_lat": state["pattern_center_lat"],
                        "center_lon": state["pattern_center_lon"],
                        "altitude_ft": state["altitude_ft"],
                        "dimensions_text": state["pattern_dims_text"],
                        # Session 37, user ask: "we should be able to see
                        # the height, width and diameter of all the
                        # patterns" as their own separate fields - a
                        # circle/figure-8 only ever has diameter_km,
                        # racetrack additionally has length_km/
                        # orientation_deg; .get() leaves the ones that
                        # don't apply to this kind as None (shown blank),
                        # matching DIMENSION_FIELD_SPECS's own per-kind
                        # field lists rather than guessing a shared shape.
                        "diameter_km": pattern_params.get("diameter_km") or pattern_params.get("loop_diameter_km"),
                        "length_km": pattern_params.get("length_km"),
                        "orientation_deg": pattern_params.get("orientation_deg"),
                        "speed_kt": state["speed_kt"],
                        "route_index": state["route_index"],
                        "route_len": len(segments),
                        "distance_to_next_km": distance_to_next_km,
                        "bank_deg": bank_deg,
                        "cycle_status": state.get("cycle_status"),
                    })
            last_update_wall_time = state.get("last_update_wall_time")
            self._emitters_panel.push_live_update(
                marker_id, new_lat, new_lon, state["altitude_ft"], state["heading_deg"], state["speed_kt"],
                state["route_index"] if segments else None, len(segments) if segments else 0, distance_to_next_km,
                bank_deg,
                last_update_rtt_ms=state.get("last_update_rtt_ms"),
                data_age_sec=(time.time() - last_update_wall_time) if last_update_wall_time is not None else None,
            )
        self._emitters_panel.refresh_active_routes(active_routes)
        self._patterns_panel.refresh_active_patterns(active_patterns)
        # Emitter-to-emitter (not involving the main aircraft) range/
        # bearing/AOA - see compute_emitter_cross_readings' docstring.
        # Recomputed every tick regardless of `moved` since a static
        # emitter's cross-reading to a moving one still changes even
        # though the static one itself never triggers `moved = True`.
        airborne_headings = {marker_id: state["heading_deg"] for marker_id, state in self._airborne_emitter_state.items()}
        self._emitters_panel.refresh_cross_readings(
            compute_emitter_cross_readings(self._emitter_markers, airborne_headings)
        )
        if moved:
            self._refresh_markers()
        if self._emitter_feed_sender is not None:
            # Session 57 - sends EVERY registered emitter's current
            # position, not just the ones that actually moved this tick
            # (state["speed_kt"] <= 0 skips the movement loop above
            # entirely for a stationary one) - a stationary airborne
            # emitter still needs its position pushed at least once, and
            # resending the same value every tick over a fire-and-forget
            # UDP channel costs nothing extra worth avoiding (no round
            # trip to skip, unlike the telnet path this replaces).
            #
            # REAL BUG found live (session 59, user report: Update RTT
            # still reading 1000ms+ after enabling and correctly installing
            # the fast feed): last_update_rtt_ms/last_update_wall_time were
            # ONLY ever written by _on_command_timed, which only fires for
            # telnet commands - the whole point of the fast feed is to stop
            # sending those for emitters, so enabling it silently froze
            # both columns at whatever they last showed before the switch
            # (Data Age then climbing forever after) - LOOKING exactly like
            # "still slow", even once positions were actually arriving
            # over UDP in single-digit milliseconds. Fixed by timing this
            # send() call itself (a real sendto() syscall, not a fabricated
            # number) and stamping every emitter it covered, so the
            # Emitters tab reflects whichever channel is actually live.
            send_started_at = time.perf_counter()
            self._emitter_feed_sender.send({
                state["slot"]: (
                    state["lat"], state["lon"], state["altitude_ft"], state["heading_deg"],
                    state.get("bank_deg", 0.0), state.get("pitch_deg", 0.0),
                )
                for state in self._airborne_emitter_state.values()
            })
            send_elapsed_ms = (time.perf_counter() - send_started_at) * 1000.0
            now = time.time()
            for state in self._airborne_emitter_state.values():
                state["last_update_rtt_ms"] = send_elapsed_ms
                state["last_update_wall_time"] = now
        self._log_emitter_snapshot()

    def _log_emitter_snapshot(self) -> None:
        """Records every currently-placed emitter's position/heading/speed
        that's actually CHANGED since its last logged snapshot (session
        28, user's own ask: "it should automatically place the emitters
        that were played... everything should be shown in replay") -
        called unconditionally every airborne-emitter tick, same as
        _on_sample already logs ordinary telemetry unconditionally every
        sample; FlightLogger silently drops it below if no session is
        actually being logged right now, so this never needs to check that
        itself. Static/Marine/Ship emitters (never in
        self._airborne_emitter_state, no heading/speed concept) still get
        logged - "everything" means every emitter kind, not just airborne
        ones, even though only airborne ones actually move tick to tick.

        Skips a marker once its (lat, lon, altitude_ft, heading_deg,
        speed_kt) tuple matches the last one actually logged for it
        (efficiency finding, code review: logging every emitter
        unconditionally at up to 4Hz meant a long session with several
        idle/static emitters wrote a full unchanging row per emitter per
        tick, unbounded by anything actually happening on the map) -
        UNLESS more than _EMITTER_SNAPSHOT_KEEPALIVE_SEC has passed since
        that last log, in which case it's re-logged anyway even though
        nothing changed (real bug found via code review, session after
        the throttle first shipped: without this, an emitter that goes
        idle then later resumes moving only ever gets exactly 2 logged
        points bracketing the WHOLE idle span - the tick it stopped and
        the tick it started again - and interpolate_recorded_trajectory
        linearly interpolates between them, drawing a slow spurious drift
        across the idle time instead of holding position exactly. The
        periodic keepalive bounds that drift window to at most
        _EMITTER_SNAPSHOT_KEEPALIVE_SEC instead of the whole idle
        duration - and costs nothing extra for an emitter that's
        genuinely static for the entire session, since two identical
        points anywhere still interpolate to that same constant value). A
        moving emitter's position/heading/speed keeps differing every real
        tick regardless, so none of this ever throttles anything that's
        actually in motion."""
        if not self._emitter_markers:
            return
        now = time.time()
        entries = []
        for marker in self._emitter_markers:
            if marker.id is None:
                continue
            state = self._airborne_emitter_state.get(marker.id)
            altitude_ft = state["altitude_ft"] if state else 0.0
            heading_deg = state["heading_deg"] if state else 0.0
            speed_kt = state["speed_kt"] if state else 0.0
            bank_deg = state.get("bank_deg", 0.0) if state else 0.0
            # Session 62 - genuinely derived now (see compute_pitch_deg's
            # own docstring), not the hardcoded 0.0 every emitter's pitch
            # used to log - included in the unchanged-check tuple for the
            # same reason bank_deg already is: a climbing/descending
            # emitter's pitch changes even on ticks where lat/lon/heading/
            # speed happen not to (e.g. mid-climb at a constant heading).
            pitch_deg = state.get("pitch_deg", 0.0) if state else 0.0
            # Session 63 follow-up, user ask: "is the data logger updated
            # accordingly" - pitch_deg's own SOURCE value
            # (step_altitude_ft_toward's real climb/descent rate) was
            # being derived every tick but never itself logged, unlike
            # the SUT's own vertical_speed_fps (telemetry_samples has
            # always recorded it) - a real parity gap, now closed.
            vertical_speed_fps = state.get("vertical_speed_fps", 0.0) if state else 0.0
            current = (
                marker.lat, marker.lon, altitude_ft, heading_deg, speed_kt, bank_deg, pitch_deg, vertical_speed_fps,
            )
            unchanged = self._last_logged_emitter_state.get(marker.id) == current
            fresh = now - self._last_logged_emitter_time.get(marker.id, 0.0) < _EMITTER_SNAPSHOT_KEEPALIVE_SEC
            if unchanged and fresh:
                continue
            self._last_logged_emitter_state[marker.id] = current
            self._last_logged_emitter_time[marker.id] = now
            entries.append({
                "marker_id": marker.id,
                "kind": marker.kind.value,
                "name": marker.name,
                "lat": marker.lat,
                "lon": marker.lon,
                "altitude_ft": altitude_ft,
                "heading_deg": heading_deg,
                "speed_kt": speed_kt,
                "bank_deg": bank_deg,
                "pitch_deg": pitch_deg,
                "vertical_speed_fps": vertical_speed_fps,
            })
        if entries:
            self._logger.log_emitter_snapshot(now, entries)

    def _on_time_of_day_requested(self, time_of_day: str) -> None:
        if self._autopilot is None:
            return
        longitude_deg = (
            self._last_aircraft_position[1]
            if self._last_aircraft_position is not None
            else DEFAULT_TIME_OF_DAY_LONGITUDE_DEG
        )
        self._autopilot.set_time_of_day(time_of_day, longitude_deg)

    # -- FlightGear setup (airborne emitter control script) -------------------

    def _on_fg_home_path_changed(self, path: str) -> None:
        self._settings_store.set_fg_home_path(path)

    def _on_emitter_model_path_changed(self, path: str) -> None:
        self._settings_store.set_emitter_model_path(path)

    def _on_emitter_chase_view_enabled_changed(self, enabled: bool) -> None:
        self._settings_store.set_emitter_chase_view_enabled(enabled)

    def _on_emitter_feed_enabled_changed(self, enabled: bool) -> None:
        self._settings_store.set_emitter_feed_enabled(enabled)

    def _on_install_emitter_script_requested(self) -> None:
        fg_home = self._settings_store.get_fg_home_path()
        if not fg_home:
            QMessageBox.warning(
                self, "Install Emitter Control Script", "Set FlightGear's home directory first (see Browse above)."
            )
            return
        source = Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitters.nas"
        dest_dir = Path(fg_home) / "Nasal"
        dest = dest_dir / "flightcore_emitters.nas"
        # Session 33, user ask: "can we use the jaguar model itself or any
        # other custom model" - the .nas script's FLIGHTCORE_EMITTER_MODEL_
        # PATH constant isn't a live-settable telnet property (see that
        # constant's own comment), so the only way to change it is
        # templating the chosen path into the file at install time, same
        # as this step already is a one-time "regenerate and reinstall"
        # action for any other change to the script.
        model_path = self._settings_store.get_emitter_model_path().replace('"', '\\"')
        content = source.read_text(encoding="utf-8")
        content, substitutions = re.subn(
            r'var FLIGHTCORE_EMITTER_MODEL_PATH = "[^"]*";',
            f'var FLIGHTCORE_EMITTER_MODEL_PATH = "{model_path}";',
            content,
        )
        if substitutions != 1:
            # Defensive - only reachable if flightcore_emitters.nas's own
            # source is ever edited in a way that changes this line's
            # exact shape without updating this regex to match. Fails
            # loudly rather than silently installing the wrong model path.
            QMessageBox.critical(
                self, "Install Emitter Control Script",
                "Could not find the model-path line in flightcore_emitters.nas to customize - "
                "installing was aborted rather than risk installing the wrong model.",
            )
            return
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Install Emitter Control Script", f"Could not install to {dest}:\n{exc}")
            return

        # Session 57 - also installs the fast/experimental UDP position-
        # feed protocol (see fgcore/protocol/flightcore_emitter_feed.xml's
        # own header comment) into FG_ROOT/Protocol/, same one-time-setup
        # step as the Nasal script above. Best-effort: FG_ROOT might not
        # be set yet (it's not required for the Nasal script above, which
        # only needs FG_HOME), and the feed itself is off by default
        # anyway (see "Enable fast emitter position feed") - so a missing
        # FG_ROOT here just skips this half rather than failing the whole
        # install the Nasal script part of which just succeeded.
        feed_note = ""
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        if fg_root:
            feed_source = Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitter_feed.xml"
            feed_dest_dir = Path(fg_root) / "Protocol"
            feed_dest = feed_dest_dir / "flightcore_emitter_feed.xml"
            try:
                feed_dest_dir.mkdir(parents=True, exist_ok=True)
                feed_dest.write_text(feed_source.read_text(encoding="utf-8"), encoding="utf-8")
                feed_note = f"\n\nAlso installed the fast emitter feed protocol to:\n{feed_dest}"
            except OSError as exc:
                feed_note = f"\n\nCould NOT install the fast emitter feed protocol to {feed_dest}:\n{exc}"
        else:
            feed_note = (
                "\n\nFG_ROOT isn't set (Flight tab -> FlightGear launch setup) - skipped installing "
                "the fast emitter feed protocol. Only needed if you enable \"Enable fast emitter "
                "position feed\" below."
            )

        QMessageBox.information(
            self,
            "Install Emitter Control Script",
            f"Installed to:\n{dest}\n(model: {self._settings_store.get_emitter_model_path()})\n\n"
            f"Restart FlightGear if it's already running - it loads this on startup.{feed_note}",
        )

    # -- FlightGear launch/stop -------------------------------------------------

    def _refresh_available_aircraft(self) -> None:
        """Re-scans FG_ROOT/the custom aircraft folder for *-set.xml files
        and repopulates the launcher panel's picker - called on startup and
        whenever either path changes (see the wiring above). Preserves
        whatever's currently selected in the combo (falls back to the
        persisted setting only the very first time, before the combo has
        ever been populated) rather than resetting to blank on every scan."""
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        custom_dir = self._flightgear_launcher_panel.custom_aircraft_dir()
        aircraft_ids = discover_aircraft(fg_root, custom_dir)
        selected = self._flightgear_launcher_panel.aircraft() or self._settings_store.get_aircraft_id()
        self._flightgear_launcher_panel.set_available_aircraft(aircraft_ids, selected)

    def _on_flightgear_launch_requested(self) -> None:
        fgfs_path = self._flightgear_launcher_panel.fgfs_path()
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        terrasync_dir = self._flightgear_launcher_panel.terrasync_dir_path()
        airport = self._flightgear_launcher_panel.airport() or self._settings_store.get_default_airport()
        aircraft = self._flightgear_launcher_panel.aircraft()
        aircraft_dir = self._flightgear_launcher_panel.custom_aircraft_dir()
        if not fgfs_path or not fg_root:
            QMessageBox.warning(
                self, "Launch FlightGear", "Set fgfs.exe and the FG_ROOT data folder first (see Browse above)."
            )
            return
        # Same checks scripts\Launch-FlightGear-India.ps1 does (Test-Path)
        # before launching - fails fast with a specific message instead of
        # a generic QProcess "FailedToStart" once launch() is already
        # under way.
        if not Path(fgfs_path).is_file():
            QMessageBox.warning(self, "Launch FlightGear", f"fgfs.exe not found at:\n{fgfs_path}")
            return
        if not Path(fg_root).is_dir():
            QMessageBox.warning(self, "Launch FlightGear", f"FG_ROOT data folder not found at:\n{fg_root}")
            return
        if terrasync_dir:
            try:
                Path(terrasync_dir).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.critical(self, "Launch FlightGear", f"Could not create TerraSync folder {terrasync_dir}:\n{exc}")
                return
        chase_view_config_path = ""
        if self._settings_store.get_emitter_chase_view_enabled():
            chase_view_config_path = str(Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitter_view.xml")
        self._flightgear_launcher.launch(
            fgfs_path, fg_root, airport, terrasync_dir, DEFAULT_SETTINGS, aircraft, aircraft_dir,
            emitter_chase_view_config_path=chase_view_config_path,
            auto_start_engine=self._flightgear_launcher_panel.auto_start_engine_enabled(),
            emitter_feed_enabled=self._settings_store.get_emitter_feed_enabled(),
        )

    def _on_flightgear_render_window_found(self, hwnd: int) -> None:
        self._flightgear_view_container.set_render_window(hwnd)
        # "we should be able to see it working live" reads as wanting this
        # to just appear once ready, not require a manual extra click -
        # setChecked(True) here also drives the stack switch via
        # _on_view_toggle_changed (connected to the button group, not this
        # button specifically).
        self._flightgear_view_button.setChecked(True)

    def _on_flightgear_status_changed(self, status: str) -> None:
        if status not in ("Running", "Starting"):
            self._flightgear_view_container.clear()
        # Keeps the Flight tab's own launch bar (session 19) in sync with
        # the same status FlightGearLauncherPanel's own label already
        # shows - two displays of one status_changed signal, not two
        # independent states that could disagree.
        self._flight_tab_status_label.setText(status)
        running_or_starting = status in ("Running", "Starting")
        self._flight_tab_launch_button.setEnabled(not running_or_starting)
        self._flight_tab_stop_button.setEnabled(running_or_starting)

    def _on_view_toggle_changed(self, button, checked: bool) -> None:
        if not checked:
            return
        # Session 43 cursor-glitch fix: leaving the FlightGear pane for
        # either other pane needs the same cleanup (see
        # FlightGearViewContainer.deactivate's own docstring) - checked
        # unconditionally rather than per-branch since this handler only
        # ever fires for the pane being switched TO, not away from.
        if button is not self._flightgear_view_button:
            self._flightgear_view_container.deactivate()
        if button is self._map_view_button:
            self._flight_view_stack.setCurrentWidget(self._map_panel)
        elif button is self._flightgear_view_button:
            self._flight_view_stack.setCurrentWidget(self._flightgear_view_container)
            self._flightgear_view_container.activate()
        elif button is self._replay_view_button:
            self._flight_view_stack.setCurrentWidget(self._replay_panel)

    def _set_active_target(self, lat: float, lon: float, name: str, marker_id: int | None = None) -> None:
        """Sets the target the Navigation panel tracks progress toward -
        and, since session 16, actually the target the aircraft flies
        toward. Before session 16 this only updated the map/Navigation
        panel's *display* (bearing/distance/ETA) - real bug, found live:
        setting a waypoint never actually commanded the autopilot, so the
        aircraft just kept flying whatever heading it already had. Fixed
        by engaging Heading Bug mode here with an initial bearing (same
        set_axis_mode/engage_kap140_heading call AutopilotPanel's own
        "Apply" button makes - see _on_heading_apply), then _on_sample
        keeps nudging the heading bug toward the live bearing every ~1s as
        the aircraft (and, for a queued route, the target itself) moves -
        the same dead-reckoning "pursue a moving bearing" pattern already
        used for airborne emitters chasing their own route waypoints,
        applied here to the real aircraft's own autopilot instead.

        marker_id (session 18) is the target's own map marker, if it has
        one (a Route Manager airport destination doesn't) - lets
        _on_marker_remove_requested recognize when the marker being
        removed is the one currently active and clear it, instead of
        leaving a stale target line/state pointing at a marker that no
        longer exists.

        Session 50, real live bug report: "even adding waypoint doesnt
        work its doesnt go to waypoint or do anything" - the exact same
        gap sessions 39/40/42 already closed for SUT patterns (Heading
        Bug alone commands ROLL only - it has never touched throttle or
        elevator, so a stationary aircraft correctly never went anywhere
        no matter how correct the heading math was) was never ported to
        this, the OTHER place the real aircraft gets steered. A plain
        waypoint has no speed/altitude field of its own the way a pattern
        does (nothing here to honor if the aircraft is already flying), so
        Speed Hold/Altitude Hold are only engaged, at the same generic
        defaults the Patterns tab itself defaults to, when the aircraft is
        genuinely stationary/taxiing - mirroring session 40's exact
        stationary-speed gate. An aircraft already flying somewhere keeps
        its own real speed/altitude entirely untouched; only its heading
        changes, same as before this fix.

        Also gated the same way _on_sample's own recurring heading push
        already is (sessions 43/44/48) - this method's OWN one-time
        initial engage was never covered by those fixes, since they only
        ever touched the per-tick push, leaving this call site free to
        immediately bank a grounded/too-low aircraft the instant a
        waypoint is set, the exact same hazard those sessions closed
        everywhere else. Actively disengages (not just skips) when unsafe,
        for the same reason session 44 does: a stale prior engagement left
        armed would keep fighting for a bank on its own even without a new
        push."""
        # Mutual exclusivity with a SUT pattern (session 33) - see
        # self._sut_pattern's own comment for why these two guidance
        # mechanisms must never both be trying to steer the heading bug
        # at once.
        self._on_clear_sut_pattern()
        self._active_target = (lat, lon, name, marker_id)
        self._target_arrived_notified = False
        self._map_panel.map_view.set_active_target(lat, lon, name)
        self._navigation_panel.set_target(name)
        if self._autopilot is not None and self._last_aircraft_position is not None:
            bearing = initial_bearing_deg(*self._last_aircraft_position, lat, lon)
            safe_to_steer = (
                self._last_aircraft_on_ground is False
                and self._last_aircraft_agl_ft is not None
                and self._last_aircraft_agl_ft >= _SUT_PATTERN_SAFE_AGL_FT
            )
            if safe_to_steer:
                self._engage_fly_to_heading(bearing)
                self._flyto_heading_disengaged_for_ground = False
            else:
                self._autopilot.set_axis_mode(HEADING_LOCK_PATH, "", None, None)
                self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Off", 0.0)
                self._flyto_heading_disengaged_for_ground = True
            current_groundspeed_kt = self._last_aircraft_groundspeed_kt
            if current_groundspeed_kt is None or current_groundspeed_kt < _SUT_PATTERN_STATIONARY_SPEED_KT:
                speed_mode_value, speed_target_path = SPEED_MODES["Speed (Throttle)"]
                self._autopilot.set_axis_mode(SPEED_LOCK_PATH, speed_mode_value, speed_target_path, DEFAULT_PATTERN_SPEED_KT)
                self._autopilot_panel.set_mode_selection(SPEED_LOCK_PATH, "Speed (Throttle)", DEFAULT_PATTERN_SPEED_KT)
                altitude_mode_value, altitude_target_path = ALTITUDE_MODES["Altitude Hold"]
                self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, altitude_mode_value, altitude_target_path, DEFAULT_PATTERN_ALTITUDE_FT)
                self._autopilot.engage_kap140_altitude(DEFAULT_PATTERN_ALTITUDE_FT)
                self._autopilot_panel.set_mode_selection(ALTITUDE_LOCK_PATH, "Altitude Hold", DEFAULT_PATTERN_ALTITUDE_FT)
                self.statusBar().showMessage(
                    f"{name}: also engaging Speed Hold ({DEFAULT_PATTERN_SPEED_KT:.0f} kt) and Altitude Hold "
                    f"({DEFAULT_PATTERN_ALTITUDE_FT:.0f} ft) to get the stationary aircraft moving",
                    8000,
                )

    def _engage_fly_to_heading(self, bearing_deg: float) -> None:
        """Heading Bug mode is what actually makes a generic-autopilot
        aircraft turn - see HEADING_MODES in controller.py. Also attempts
        the KAP 140-specific engage sequence unconditionally (harmless on
        aircraft without one - see _on_heading_apply's identical comment),
        since the c172p's KAP 140 overlay may not read the generic lock at
        all.

        Session 41, user ask: "set it up everything in the autopilot for
        the sut so people dont get confused with whats happening" - this
        is the single choke point every Heading Bug engagement already
        goes through (plain Fly-To, the waypoint queue, AND every SUT
        pattern - see _update_sut_pattern_guidance), so syncing the
        Autopilot tab's own Heading row here covers all of them in one
        place: the dropdown now shows "Heading Bug" and the target value
        whenever any of those engage it, instead of silently commanding
        FlightGear while the tab's own controls kept showing whatever a
        human last left them at (often "Off") - a real, confirmed source
        of confusion, not just a cosmetic nicety."""
        mode_value = HEADING_MODES["Heading Bug"][0]
        self._autopilot.set_axis_mode(HEADING_LOCK_PATH, mode_value, HEADING_BUG_PATH, bearing_deg)
        self._autopilot.engage_kap140_heading(bearing_deg)
        self._last_heading_bug_push_time = time.monotonic()
        self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Heading Bug", bearing_deg)

    def _on_clear_target(self) -> None:
        self._active_target = None
        self._waypoint_queue = []
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()
        # Mutual exclusivity with a SUT pattern (session 33) - the general
        # "Clear Target" button must also stop a pattern the SUT is
        # flying, not just leave it silently fighting whatever the user
        # actually meant by clicking Clear - see self._sut_pattern's own
        # comment.
        self._on_clear_sut_pattern()

    def _lookup_airport_coords(self, icao: str) -> tuple[float, float] | None:
        icao = icao.strip().upper()
        if not icao:
            return None
        for marker in self._marker_store.load_all():
            if marker.kind is MarkerKind.AIRPORT and marker.name.split(" ", 1)[0].upper() == icao:
                return marker.lat, marker.lon
        for marker in self._major_airports:
            if marker.name.split(" ", 1)[0].upper() == icao:
                return marker.lat, marker.lon
        return None

    # -- map background --------------------------------------------------------

    def _load_persisted_background(self) -> None:
        background = self._background_store.load()
        if background is not None:
            if self._map_panel.load_background(background):
                return
            # The persisted image is gone/unreadable (e.g. moved or
            # deleted since it was loaded) - clear the stale record and
            # fall through to the tile-cache/India-image auto-detect
            # below instead of leaving the map blank for this run (a real
            # bug found in session 31 code review: this used to `return`
            # unconditionally here, skipping that fallback entirely).
            self._background_store.clear()
        self._apply_default_map_background()

    def _apply_default_map_background(self) -> None:
        """Picks whatever real map source is actually available, in
        priority order, with no user-chosen custom image in the way -
        shared by _load_persisted_background() (startup) and
        _on_background_changed(None) (the map's own "Clear Map" button).

        REAL BUG found live (session 33, user report: "clear map doesn't
        work correctly"): "Clear Map" used to only call
        MapView.clear_background_image() - which resets the CUSTOM single-
        image background, but does nothing when the tile cache is what's
        actually rendering (the common case now that a real tile cache is
        fetched), and even after clearing a custom image, never restored
        the tile cache it had overridden - either way "Clear Map" visibly
        did nothing, or left a blank map instead of the tile cache
        reappearing. Re-running this same auto-detect after any clear
        fixes both: it puts the map back in its natural default state
        (tile cache + label overlay if fetched, else the bundled India
        image, else genuinely blank if nothing has ever been fetched)."""
        # Prefer the real-world tile cache (scripts/fetch_map_tiles.py,
        # session 13) if it's been fetched, since that's real
        # high-resolution imagery covering wherever it was fetched for,
        # not just India.
        if _dir_has_content(DEFAULT_TILE_CACHE_DIR):
            self._map_panel.set_tile_cache_dir(str(DEFAULT_TILE_CACHE_DIR))
            # Overlay is optional - only set when it actually has content,
            # so an unfetched label cache just means unlabeled imagery
            # rather than a dir full of misses being checked every tile.
            if _dir_has_content(DEFAULT_LABEL_TILE_CACHE_DIR):
                self._map_panel.set_label_tile_cache_dir(str(DEFAULT_LABEL_TILE_CACHE_DIR))
            return

        # Falls back to the older bundled India satellite image if
        # scripts/fetch_india_map.py has been run instead. Both scripts
        # need internet; the app itself never does - it only reads
        # whichever local file(s) those scripts produced, if any.
        if DEFAULT_INDIA_MAP_PATH.exists():
            self._map_panel.load_background(MapBackground(image_path=str(DEFAULT_INDIA_MAP_PATH), **INDIA_BOUNDS))
            return

        # Nothing has ever been fetched - explicitly clear the tile-cache
        # dirs too (not just the single-image background MapPanel already
        # cleared before emitting background_changed(None)), so a prior
        # session's tile cache doesn't linger active if this machine's
        # cache directories are genuinely empty at this exact moment.
        self._map_panel.set_tile_cache_dir(None)
        self._map_panel.set_label_tile_cache_dir(None)

    def _on_background_changed(self, background: MapBackground | None) -> None:
        if background is None:
            self._background_store.clear()
            self._apply_default_map_background()
        else:
            self._background_store.save(background)

    # -- screenshot --------------------------------------------------------------

    def _on_screenshot_clicked(self) -> None:
        default_name = f"flightgear_screenshot_{datetime.now():%Y%m%d_%H%M%S}.png"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Screenshot", default_name, "PNG images (*.png)")
        if not out_path:
            return
        if not out_path.lower().endswith(".png"):
            out_path += ".png"

        # grab() rasterizes this window's own Qt content (whichever screen
        # is active, status bar included) - it can't capture the native OS
        # title bar/borders, since those aren't part of the Qt widget tree.
        if self.grab().save(out_path, "PNG"):
            self.statusBar().showMessage(f"Screenshot saved to {out_path}", 5000)
        else:
            QMessageBox.critical(self, "Screenshot failed", f"Could not save screenshot to:\n{out_path}")

    # -- shutdown --------------------------------------------------------------

    def closeEvent(self, event) -> None:
        self._disconnect()
        self._logger.stop()
        # Session 56 - MarkerStore now keeps one persistent connection open
        # for its whole lifetime instead of one per call (see its own
        # module docstring) - closed explicitly here for hygiene, though
        # process exit would reclaim it either way.
        self._marker_store.close()
        # Real live bug ("doesnt exit correctly") - this never stopped
        # FlightGear itself at all; see FlightGearLauncher.force_stop's
        # own docstring for why it's specifically that method (not the
        # in-app Stop button's graceful stop()) that belongs here.
        self._flightgear_launcher.force_stop()
        super().closeEvent(event)
