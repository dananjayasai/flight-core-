"""Autopilot control over FlightGear's telnet property-tree interface.

Property names below match the default FlightGear autopilot (as shipped
with the c172p and most GA aircraft, defined in
$FG_ROOT/Aircraft/Generic/generic-autopilot.xml). If the loaded aircraft
ships its own autopilot config with different property paths, these calls
will silently set properties that autopilot logic doesn't read - use
get_property()/set_property() with the aircraft's real paths instead.

All telnet I/O happens on a dedicated worker thread (commands are queued
via `submit`) so GUI button clicks never block on network round-trips.
"""

import queue
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal

from fgcore.network.telnet_client import TelnetPropertyClient, TelnetError

HEADING_LOCK_PATH = "/autopilot/locks/heading"
HEADING_BUG_PATH = "/autopilot/settings/heading-bug-deg"
ALTITUDE_LOCK_PATH = "/autopilot/locks/altitude"
TARGET_ALTITUDE_PATH = "/autopilot/settings/target-altitude-ft"
TARGET_AGL_PATH = "/autopilot/settings/target-agl-ft"
SPEED_LOCK_PATH = "/autopilot/locks/speed"
TARGET_SPEED_PATH = "/autopilot/settings/target-speed-kt"
TARGET_MACH_PATH = "/autopilot/settings/target-speed-mach"
TARGET_VERTICAL_SPEED_PATH = "/autopilot/settings/vertical-speed-fpm"

# Every mode below is a value the corresponding LOCK_PATH gets set to - only
# one mode per axis can be active at a time (confirmed against FlightGear's
# own Aircraft/Generic/generic-autopilot.xml, which is what aircraft that
# don't ship a custom autopilot fall back to - includes the Jaguar, whose
# own autopilot block is commented out in its Systems file). Each entry is
# (display label, lock value, target property or None if that mode has no
# separate numeric target). "Off" (empty lock value) is not listed here -
# add it in the UI layer instead, since "" is the same for every axis.
#
# NOTE: all target properties except Pitch/FPA hold's are confirmed
# straight from generic-autopilot.xml. Pitch Hold and FPA Hold's target
# properties were not found by name in that file (they likely derive from
# /autopilot/internal/target-fpm-fpa-raw internally rather than taking a
# simple direct target-property input) - left with no target field for now;
# if you need those specifically, use the Custom Property panel until this
# is confirmed against a live session.
HEADING_MODES: dict[str, tuple[str, str | None]] = {
    "Wings Level": ("wing-leveler", None),
    "Heading Bug": ("dg-heading-hold", HEADING_BUG_PATH),
    "True Heading": ("true-heading-hold", HEADING_BUG_PATH),
    "NAV1 CDI Course": ("nav1-hold", None),
}
ALTITUDE_MODES: dict[str, tuple[str, str | None]] = {
    "Vertical Speed": ("vertical-speed-hold", TARGET_VERTICAL_SPEED_PATH),
    "Pitch Hold": ("pitch-hold", None),
    "FPA Hold": ("fpa-hold", None),
    "Altitude Hold": ("altitude-hold", TARGET_ALTITUDE_PATH),
    "AGL Hold": ("agl-hold", TARGET_AGL_PATH),
    "NAV1 Glideslope": ("gs1-hold", None),
}
SPEED_MODES: dict[str, tuple[str, str | None]] = {
    "Speed (Throttle)": ("speed-with-throttle", TARGET_SPEED_PATH),
    "Speed (Pitch)": ("speed-with-pitch-trim", TARGET_SPEED_PATH),
    "Mach (Throttle)": ("mach-with-throttle", TARGET_MACH_PATH),
    "Mach (Pitch)": ("mach-with-pitch-trim", TARGET_MACH_PATH),
}

# Route Manager - unlike the KAP 140, this is core FlightGear, documented
# right in the dialog's own XML comment (gui/dialogs/route-manager.xml):
# ROUTE_MANAGER_INPUT_PATH takes a tiny command language, no Nasal or
# dialog required:
#   @clear             clear the route
#   @pop               remove the first entry
#   @deleteN           delete the Nth entry
#   @insertN:wp        insert wp as the Nth entry
#   wp                 append wp ("KSFO@900", "12.3,-45.6@2000", ...)
ROUTE_MANAGER_INPUT_PATH = "/autopilot/route-manager/input"
ROUTE_MANAGER_ACTIVE_PATH = "/autopilot/route-manager/active"
ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH = "/autopilot/route-manager/departure/airport"
ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH = "/autopilot/route-manager/departure/runway"
ROUTE_MANAGER_DESTINATION_AIRPORT_PATH = "/autopilot/route-manager/destination/airport"
ROUTE_MANAGER_DESTINATION_RUNWAY_PATH = "/autopilot/route-manager/destination/runway"
ROUTE_MANAGER_CRUISE_SPEED_PATH = "/autopilot/route-manager/cruise/speed-kts"
ROUTE_MANAGER_CRUISE_ALTITUDE_PATH = "/autopilot/route-manager/cruise/altitude-ft"
ROUTE_MANAGER_TOTAL_DISTANCE_PATH = "/autopilot/route-manager/total-distance"
ROUTE_MANAGER_DISTANCE_REMAINING_PATH = "/autopilot/route-manager/distance-remaining-nm"
ROUTE_MANAGER_ETE_PATH = "/autopilot/route-manager/ete-string"
ROUTE_MANAGER_FLIGHT_TIME_PATH = "/autopilot/route-manager/flight-time-string"
ROUTE_MANAGER_NEXT_WP_ID_PATH = "/autopilot/route-manager/wp[0]/id"
ROUTE_MANAGER_NEXT_WP_DIST_PATH = "/autopilot/route-manager/wp[0]/dist"
ROUTE_MANAGER_NEXT_WP_ETA_PATH = "/autopilot/route-manager/wp[0]/eta"
# Not confirmed against a live session - the dialog only ever reads wp[0]
# (the next/active waypoint) as a plain property; the full list is rendered
# in the dialog from the Nasal flightplan object directly, not properties.
# FlightGear's route/wp[N] tree (all waypoints, not just the next one) is
# widely documented for recent versions, so this is a reasonable bet, but
# treat the waypoint TABLE in our Route Manager panel as best-effort until
# checked live - wp[0] above (next waypoint only) is the confirmed part.
ROUTE_MANAGER_ROUTE_WP_PATH_FMT = "/autopilot/route-manager/route/wp[{index}]/{field}"
ROUTE_MANAGER_MAX_WAYPOINTS_PROBED = 30

# ILS approach coupling ("Fly To" for an airport, stopping short of
# touchdown - see fly_ils_approach()). The generic autopilot's NAV1
# CDI Course + NAV1 Glideslope modes will fly a coupled ILS approach, but
# have no flare/touchdown logic of their own for most aircraft - they'd
# fly the glideslope straight into the runway. MainWindow disengages this
# once telemetry reports altitude AGL below this floor.
ILS_APPROACH_DECISION_HEIGHT_AGL_FT = 200.0

# Bendix/King KAP 140 (bundled with FlightGear's c172p) - a stateful overlay
# autopilot, not the plain lock-property system above. Reverse-engineered
# from Aircraft/c172p/Models/Interior/Panel/Instruments/kap140/{kap140-dlg.xml,
# kap140-proprules.xml}: the aileron/elevator servos are gated by derived
# "logic/roll-active" etc. flags (see kap140-proprules.xml's <logic> blocks),
# which require panel/state == 6 (the panel's "active", post-self-test
# state) plus the relevant mode property, plus a few idle/false flags. There
# was no live FlightGear session available to verify this against - if it
# doesn't actually move the control surfaces, check panel/state and the
# logic/*-active properties via the Custom Property panel to see which
# precondition isn't holding.
KAP140_STATE_PATH = "/autopilot/kap140/panel/state"
KAP140_BUTTON_AP_PATH = "/autopilot/kap140/panel/button-ap"
# Session 16 addition - see _kap140_activate's docstring for the real bug
# this closes: on this aircraft's specific KAP 140 config, the panel gets
# stuck at state 4 (waiting for a barometric-setting confirmation) forever
# unless this button is pressed once, which nothing did before.
KAP140_BUTTON_BARO_PATH = "/autopilot/kap140/panel/button-baro"
KAP140_CWS_PATH = "/autopilot/kap140/settings/cws"
KAP140_LATERAL_MODE_PATH = "/autopilot/kap140/settings/lateral-mode"
KAP140_FROM_HDG_PATH = "/autopilot/kap140/settings/from-hdg"
KAP140_HDG_TIMER_PATH = "/autopilot/kap140/panel/hdg-timer"
KAP140_VERTICAL_MODE_PATH = "/autopilot/kap140/settings/vertical-mode"
KAP140_TARGET_ALTITUDE_PATH = "/autopilot/internal/target-altitude"
KAP140_HDG_MODE = 2
KAP140_ALT_MODE = 2
_KAP140_BARO_CONFIRM_STATE = 4
_KAP140_STANDBY_STATE = 5
_KAP140_ACTIVE_STATE = 6
_KAP140_ACTIVATE_SETTLE_SEC = 0.4  # must exceed the 0.25s debounce in kap140-proprules.xml
# The state4->5 transition (kap140-proprules.xml's "state5" filter) only
# checks button-baro > 0, no debounce delay required (unlike the AP
# button's 0.25s) - this is just a short settle so the immediately-
# following re-check of KAP140_STATE_PATH reflects FlightGear's own
# property-rules recalculation, not a protocol requirement.
_KAP140_BARO_CONFIRM_SETTLE_SEC = 0.3

# Airborne emitter live control - drives fgcore/protocol/flightcore_emitters.nas
# (installed into FlightGear's $FG_HOME/Nasal/, not FG_ROOT - see that
# file's own header comment and certification/requirements/
# BASELINE_REQUIREMENTS.md's REQ-EM-100..130). That script pre-allocates
# this many slots at FlightGear startup; slot properties below are the
# *only* thing that ever writes their /models/model[n] position, so
# writing here is exactly equivalent to moving the model - same
# self-owned-property technique FlightGear's own Nasal/tanker.nas uses.
# Live-verified rendering/movement session 15 (real screenshot, model
# actually moves) - see progress/NOTES.md.
#
# This number, not GPU/CPU headroom, is what actually caps "how many
# emitters can I add" - the F-15-lowpoly model each slot uses is tiny
# (~139KB geometry, one texture), so on any remotely modern GPU the render
# cost of even a few dozen instances is trivial; this cap exists only
# because the Nasal script pre-allocates exactly this many /models/model[n]
# entries once at startup (session 15's investigation: no dynamic "add a
# slot on demand" path exists, so both sides - this constant and
# FLIGHTCORE_EMITTER_SLOT_COUNT in flightcore_emitters.nas - must be raised
# together, and the .nas file re-installed into $FG_HOME/Nasal/, restarting
# FlightGear, for a change here to take effect). Raised from 8 to 32
# (session 16) on request - go higher freely if needed, just keep both
# constants in sync.
AIRBORNE_EMITTER_SLOT_COUNT = 32
_AIRBORNE_EMITTER_BASE_PATH = "/ai/models/flightcore-emitter"
# Must match flightcore_emitter_view.xml's <view n="101"> - see that
# file's own header comment for the whole chase-view mechanism.
_EMITTER_CHASE_VIEW_NUMBER = 101


def _airborne_emitter_path(slot: int, field: str) -> str:
    return f"{_AIRBORNE_EMITTER_BASE_PATH}[{slot}]/{field}"


# Fuel/weather (session 18) - core FlightGear properties, not aircraft- or
# autopilot-specific like the KAP140/generic-lock paths above, so these are
# far more portable across different aircraft than most of this file.
#
# FUEL_FREEZE_PATH: one of FlightGear's own built-in freeze categories
# (siblings of /sim/freeze/master, which this project's own live-testing
# scripts already used to hold an aircraft still - see progress/NOTES.md).
# Freezing just fuel, not the whole aircraft, stops consumption without
# stopping flight - the real "unlimited fuel" cheat every flight sim has.
FUEL_FREEZE_PATH = "/sim/freeze/fuel"
_FUEL_TANK_MAX_PROBED = 8  # generous - real GA aircraft have 1-4 tanks

# Disabling all three of these is FlightGear's own documented way to take
# full manual control of the weather - matches the "Disabled" scenario in
# FlightGear's own Nasal/weather_scenario.nas exactly (its "Manual input"
# scenario, which looked like the obvious match by name, actually leaves
# metar-updates-environment ON - it still interpolates continuously from
# whatever METAR string is active, just without live-fetching a new one;
# session 18 found this live, the hard way: with only realwx/enabled
# turned off, directly-set wind/visibility/cloud/temperature values kept
# drifting away from what was just written within seconds). With all
# three off, nothing recomputes environment/* automatically at all, so
# the individual properties below become the sole authority over the
# weather, same "nothing else writes here" principle as the airborne
# emitter slots.
METAR_UPDATES_ENVIRONMENT_PATH = "/environment/params/metar-updates-environment"
REALWX_ENABLED_PATH = "/environment/realwx/enabled"
ENVIRONMENT_CONFIG_ENABLED_PATH = "/environment/config/enabled"

WIND_SPEED_KT_PATH = "/environment/wind-speed-kt"
WIND_FROM_HEADING_DEG_PATH = "/environment/wind-from-heading-deg"
VISIBILITY_M_PATH = "/environment/visibility-m"
TEMPERATURE_SEA_LEVEL_DEGC_PATH = "/environment/temperature-sea-level-degc"
PRESSURE_SEA_LEVEL_INHG_PATH = "/environment/pressure-sea-level-inhg"
TURBULENCE_MAGNITUDE_NORM_PATH = "/environment/turbulence/magnitude-norm"
# {index} is 0-2 (this app supports 3 simultaneous layers - low/mid/high -
# FlightGear itself allows more, but 3 covers the practical cases without
# turning the UI into a per-layer editor). {field} is one of coverage
# ("clear"/"few"/"scattered"/"broken"/"overcast"), elevation-ft, thickness-ft.
CLOUD_LAYER_PATH_FMT = "/environment/clouds/layer[{index}]/{field}"
CLOUD_LAYER_COUNT = 3
CLOUD_COVERAGE_CLEAR = "clear"

# Session 39 - session 37's original approach (writing a colon-separated
# date/time string directly to /sim/time/gmt) was reported live as not
# working at all ("timing is not working like its not changing") -
# re-researched properly rather than re-guessing at the same property.
# /sim/time/warp is the actual, confirmed mechanism: a plain integer/float
# OFFSET IN SECONDS added to the real system clock to produce the
# simulated time (simulated_time = real_system_time + warp) - this is
# what FlightGear's OWN "Environment > Time Settings" menu presets and
# its Shift+</Shift+> time-warp keyboard shortcuts are themselves built
# on (confirmed via FlightGear's own devs' mailing-list description and
# wiki: "the offset between local time and clock time is represented by
# /sim/time/warp"). Unlike /sim/time/warp-delta (an incremental value
# added to warp every second while active - for continuous fast-forward/
# reverse, not a one-shot jump), writing /sim/time/warp directly sets an
# absolute offset immediately - exactly the "jump straight to this time"
# behavior these presets need.
TIME_WARP_PATH = "/sim/time/warp"

# Approximate local hour of day each preset represents - deliberately
# simple (not tied to actual sunrise/sunset tables, which vary by season
# and latitude) since the ask was "morning noon evening night options",
# not an exact astronomical calculator.
TIME_OF_DAY_LOCAL_HOURS = {"morning": 8, "noon": 12, "evening": 18, "night": 0}

# Used when no live aircraft position is available yet (e.g. before the
# first telemetry sample arrives) - Greenwich itself, i.e. local time ==
# GMT, a neutral fallback rather than guessing a specific airport. Public
# (not a leading-underscore local) so MainWindow can reuse the exact same
# fallback instead of hardcoding its own copy of "0.0" elsewhere.
DEFAULT_TIME_OF_DAY_LONGITUDE_DEG = 0.0


def compute_time_warp_seconds(time_of_day: str, longitude_deg: float, now: datetime | None = None) -> float:
    """Pure function of its inputs (mirrors build_launch_args's own "pure,
    so directly testable" approach) - converts a "morning"/"noon"/"evening"/
    "night" local-time preset plus the aircraft's longitude into the
    /sim/time/warp value (seconds to ADD to the real system clock) that
    makes FlightGear's simulated GMT land on that target. Longitude->GMT
    offset is the standard rough approximation (15 degrees of longitude
    per hour of solar time), not real time-zone boundaries - good enough
    for "make it roughly that time of day at the aircraft's location", not
    an exact clock. Keeps today's real-world calendar date (season/date
    doesn't matter much for a simple day-part preset like this) and only
    changes the hour - the resulting warp can be negative (target earlier
    today than right now) or positive (later today), both are exactly as
    valid a warp offset as the other; there's no "must be in the future"
    requirement for this mechanism."""
    if now is None:
        now = datetime.now(timezone.utc)
    local_hour = TIME_OF_DAY_LOCAL_HOURS[time_of_day]
    gmt_hour_float = (local_hour - longitude_deg / 15.0) % 24.0
    hour = int(gmt_hour_float)
    minute = round((gmt_hour_float - hour) * 60.0)
    if minute == 60:
        minute = 0
        hour = (hour + 1) % 24
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return (target - now).total_seconds()


_STOP = object()


@dataclass
class _Command:
    fn: Callable[[TelnetPropertyClient], object]
    label: str


class AutopilotController(QObject):
    connected = Signal()
    disconnected = Signal()
    error = Signal(str)
    property_result = Signal(str, object)  # label, result
    command_timed = Signal(str, float)  # label, elapsed seconds (real round trip)

    def __init__(self, host: str, port: int, timeout: float = 3.0):
        # No QObject parent: moveToThread() below requires this object to
        # be parentless, since Qt won't move parented objects across threads.
        super().__init__()
        self._host = host
        self._port = port
        self._timeout = timeout
        # Coalescing command queue (real bug found live, session 21 - see
        # _submit's docstring for the full story): self._queue only ever
        # carries wakeup tokens (labels, or _STOP), never more than one per
        # label at a time - the actual command to run for that label lives
        # in self._pending, so a label resubmitted while its previous
        # submission is still waiting in line overwrites that entry in
        # place instead of piling up a second one behind it.
        self._queue: "queue.Queue[str | object]" = queue.Queue()
        self._pending: dict[str, "_Command"] = {}
        self._pending_lock = threading.Lock()
        # Per-slot memo of the last (active, lat, lon, alt, heading, roll)
        # tuple actually included in a submitted set_airborne_emitter_
        # position() action - see that method's own docstring (session 33
        # fix, "emitter going start-stop-start-stop") for why this exists.
        self._last_sent_emitter_state: dict[int, tuple] = {}
        self._thread = QThread()
        self.moveToThread(self._thread)
        self._thread.started.connect(self._run)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(_STOP)
        self._thread.quit()
        if not self._thread.wait(2000):
            # Defensive hardening, same session as the "doesnt exit
            # correctly" fix in flightgear_launcher.py - _run's loop only
            # sees the _STOP sentinel between commands; if the worker was
            # genuinely still blocked inside a telnet round trip (a slow/
            # unresponsive FlightGear - see this module's own notes on
            # real round-trip latency) when asked to stop, this wait can
            # time out with the thread still actually running. Leaving a
            # live, non-daemon QThread behind is exactly the kind of thing
            # that stops the whole process from exiting cleanly.
            # terminate() is normally unsafe mid-execution, but by this
            # point the app is exiting either way - a hard stop here beats
            # hanging on shutdown.
            self._thread.terminate()
            self._thread.wait(1000)

    # -- high level autopilot actions -----------------------------------------

    def set_heading_bug(self, heading_deg: float) -> None:
        """Sets only the heading bug, without touching the lock property.

        Aircraft with their own autopilot overlay (e.g. the Bendix/King
        KAP 140) run their own mode state machine on top of the shared
        heading-bug property; forcing HEADING_LOCK_PATH directly can fight
        that overlay for control and produce erratic behaviour (observed:
        the aircraft turning continuously instead of leveling on the new
        heading). Setting just the bug is always safe - it only moves the
        heading-bug marker - and lets the aircraft's own autopilot (via its
        real panel, or the Heading Hold row's Apply for aircraft that do
        use the generic lock) decide whether to actually engage on it.
        """
        self._submit(lambda client: client.set(HEADING_BUG_PATH, heading_deg), "heading_bug")

    def set_axis_mode(
        self, lock_path: str, mode_value: str, target_path: str | None = None, target_value: float | None = None
    ) -> None:
        """Engages one autopilot axis mode, or disengages that axis if
        mode_value is "". lock_path is one of HEADING_LOCK_PATH/
        ALTITUDE_LOCK_PATH/SPEED_LOCK_PATH; mode_value/target_path normally
        come straight from the HEADING_MODES/ALTITUDE_MODES/SPEED_MODES
        dicts above - see AutopilotPanel for how the UI drives this.

        Replaces the old fixed set_altitude_hold()/set_speed_hold()/
        set_vertical_speed_hold() (one hardcoded mode per axis, and
        set_vertical_speed_hold had a real bug - it wrote to
        /autopilot/locks/vertical-speed, which doesn't exist in
        FlightGear's actual generic autopilot; vertical-speed-hold is one
        of several mutually-exclusive modes on ALTITUDE_LOCK_PATH, same as
        altitude-hold/agl-hold/etc, confirmed against
        Aircraft/Generic/generic-autopilot.xml).
        """
        def action(client: TelnetPropertyClient):
            if mode_value and target_path is not None and target_value is not None:
                client.set(target_path, target_value)
            client.set(lock_path, mode_value)
        self._submit(action, f"axis_mode:{lock_path}")

    # -- route manager -----------------------------------------------------

    def route_manager_input(self, command: str) -> None:
        """Drives FlightGear's Route Manager via its documented property
        command interface - see ROUTE_MANAGER_INPUT_PATH's comment for the
        syntax. Examples: route_manager_input("KJFK@900") to append a
        waypoint, route_manager_input("@clear") to clear the route."""
        self._submit(lambda client: client.set(ROUTE_MANAGER_INPUT_PATH, command), f"route_input:{command}")

    def set_route_active(self, active: bool) -> None:
        self._submit(
            lambda client: client.set(ROUTE_MANAGER_ACTIVE_PATH, "1" if active else "0"), "route_active"
        )

    # -- airborne emitters ---------------------------------------------------

    def set_airborne_emitter_position(
        self, slot: int, lat_deg: float, lon_deg: float, altitude_ft: float, heading_deg: float,
        roll_deg: float = 0.0, pitch_deg: float = 0.0,
    ) -> None:
        """Moves airborne emitter slot (0..AIRBORNE_EMITTER_SLOT_COUNT-1) to
        the given position/heading/bank/pitch - requires flightcore_
        emitters.nas installed in FlightGear's $FG_HOME/Nasal/ (see that
        file's header comment). A no-op set of property writes if it
        isn't installed, same as the KAP 140 methods on an aircraft
        without one.

        roll_deg (session 33, user ask: the emitter "should be like real
        aircraft... how it turns... roll") - fgcore.mapping.emitters.
        compute_bank_deg's coordinated-turn bank angle, so a turning
        emitter visibly banks into the curve in FlightGear's own 3D view
        instead of sliding around it flat.

        pitch_deg (session 63, user ask: "see how sut is giving data i
        want it to be realistic like that for emitters") -
        fgcore.mapping.emitters.compute_pitch_deg's genuinely-derived
        climb/descent pitch angle - this docstring used to say "add it
        here if a climb-capable pattern is ever built" (session 33, back
        when emitters flew at constant altitude with no climb concept at
        all); session 62 built exactly that (a manual altitude edit now
        climbs/descends realistically instead of snapping), so this
        parameter now exists. Same "skip when unchanged" change-detection
        as roll_deg below - 0.0 (level) most of the time, a real value
        only while actually climbing/descending.

        REAL BUG found live (session 33, user report: emitter motion
        "going like start stop start stop" after roll_deg was added):
        client.set() blocks on its own drain for each call (telnet_client.
        py's TelnetPropertyClient.set/_drain_pending - a real per-call
        round trip against FlightGear's own per-frame telnet servicing,
        same ~0.3-0.4s figure _submit's docstring already measured), and
        this action used to issue FIVE of them sequentially every single
        tick (six once roll_deg was added) - "active" needlessly resent
        every tick forever after the first (it never changes once true),
        and altitude/heading/roll are very often IDENTICAL to the
        previous tick too (constant-altitude flight; a coordinated-turn
        bank angle is exactly constant for the whole time a segment's
        radius/speed don't change, i.e. an entire arc, not just one
        instant). Six real round trips in a row can easily exceed
        flightcore_emitters.nas's own 0.4s interpolation window
        (FLIGHTCORE_EMITTER_INTERP_DURATION_SEC) - the model finishes
        easing to the last position and sits frozen for however much
        longer the rest of that tick's round trips take, then jumps/eases
        again the instant the next one lands: exactly a start-stop-start-
        stop stutter, not smooth motion.

        Fixed by only including the fields that actually changed since
        the last call for this slot (memoized in
        self._last_sent_emitter_state) - lat/lon still go out every real
        tick (a moving emitter's position always changes), but "active"
        now goes out exactly once per activation, and altitude/heading/
        roll are skipped whenever they're unchanged, which is most ticks
        for a level, constant-radius-turn (or straight-line) emitter."""
        desired = {
            "active": True, "lat": lat_deg, "lon": lon_deg,
            "alt": altitude_ft, "heading": heading_deg, "roll": roll_deg, "pitch": pitch_deg,
        }
        last = self._last_sent_emitter_state.get(slot)
        # Session 61 bug found by review: fields used to be a plain
        # (path, value) list, with self._last_sent_emitter_state[slot] set
        # to `desired` (ALL fields, unconditionally) right here, before
        # `action` even runs - let alone succeeds. `action` executes later,
        # asynchronously, on the worker thread; if client.set() raises
        # partway through the loop (a network hiccup, or a telnet_client
        # timeout), whichever fields hadn't been sent yet were still
        # memoized as sent. The most damaging case: a turn's bank angle
        # changes once (0deg->15deg) and then holds constant for the whole
        # arc - if that one roll write fails, the memo wrongly believes
        # roll=15 already reached FlightGear, so every later tick of the
        # SAME arc sees "roll unchanged from memo" and never resends it -
        # the emitter never actually banks for the rest of that turn.
        # Fixed by keying each pending field to which desired[] entry it
        # corresponds to, and only committing that entry into the memo
        # from inside `action` itself, one at a time, immediately after
        # each individual client.set() actually succeeds - so a failure
        # partway through leaves exactly the unset fields un-memoized too,
        # and next tick's change-detection correctly tries them again.
        # .get(key), not last[key]: since a failed write can now leave the
        # memo PARTIALLY populated (see comment above - only successfully
        # sent fields get committed), a key can genuinely be absent from
        # an otherwise-non-None `last` too, not just when it's None
        # outright. .get() returns None for a missing key, which never
        # equals a real value/True, so a not-yet-confirmed field is always
        # correctly treated as "changed" and retried.
        fields: list[tuple[str, str, object]] = []
        if last is None or last.get("active") is not True:
            fields.append(("active", _airborne_emitter_path(slot, "active"), "1"))
        if last is None or last.get("lat") != lat_deg:
            fields.append(("lat", _airborne_emitter_path(slot, "position/latitude-deg"), lat_deg))
        if last is None or last.get("lon") != lon_deg:
            fields.append(("lon", _airborne_emitter_path(slot, "position/longitude-deg"), lon_deg))
        if last is None or last.get("alt") != altitude_ft:
            fields.append(("alt", _airborne_emitter_path(slot, "position/altitude-ft"), altitude_ft))
        if last is None or last.get("heading") != heading_deg:
            fields.append(("heading", _airborne_emitter_path(slot, "orientation/true-heading-deg"), heading_deg))
        if last is None or last.get("roll") != roll_deg:
            fields.append(("roll", _airborne_emitter_path(slot, "orientation/roll-deg"), roll_deg))
        if last is None or last.get("pitch") != pitch_deg:
            fields.append(("pitch", _airborne_emitter_path(slot, "orientation/pitch-deg"), pitch_deg))
        if not fields:
            return

        def action(client: TelnetPropertyClient):
            memo = self._last_sent_emitter_state.setdefault(slot, {})
            for key, path, value in fields:
                client.set(path, value)
                memo[key] = desired[key]
        self._submit(action, f"airborne_emitter_set:{slot}")

    def clear_airborne_emitter(self, slot: int) -> None:
        """Parks a slot back at 0,0 (mid-ocean - the model's own range
        animation hides anything that far away, per flightcore_emitters.
        nas's header comment) and marks it inactive - the exact reverse of
        what flightcore_init_emitters() sets up at startup.

        REAL BUG found live (session 21, user report: "removing it takes
        long time" / "now its just stuck"): this used to only set the
        "active" bookkeeping property to 0. flightcore_emitters.nas sets
        that property once at init and never reads it again anywhere -
        nothing in FlightGear reacts to it - so a "removed" emitter's
        model was left sitting at its last real position forever, only
        ever fading out if the aircraft happened to fly more than the
        model's own ~15km visibility range away from that spot. Now
        actually reverses the registration (position back to 0,0, not
        just the property FlightCore itself was the only thing reading).

        Also invalidates this slot's set_airborne_emitter_position()
        change-detection memo (session 33) - without this, a later
        reactivation of the same slot would see its memoized "active" as
        still True from before the clear and wrongly skip resending
        "active"=1, leaving the emitter stuck invisible in FlightGear
        despite FlightCore itself believing it's active."""
        self._last_sent_emitter_state.pop(slot, None)

        def action(client: TelnetPropertyClient) -> None:
            client.set(_airborne_emitter_path(slot, "position/latitude-deg"), 0.0)
            client.set(_airborne_emitter_path(slot, "position/longitude-deg"), 0.0)
            client.set(_airborne_emitter_path(slot, "active"), "0")
        self._submit(action, f"airborne_emitter_clear:{slot}")

    def view_airborne_emitter(self, slot: int) -> None:
        """Switches FlightGear's active view to a chase view of airborne
        emitter slot (session 33/34, user ask: "can we view the airborne
        emitter 3d person view") - requires BOTH flightcore_emitters.nas
        (already required for airborne emitters generally) AND
        flightcore_emitter_view.xml loaded via --config= (the "Enable
        emitter chase view" setting, off by default - see that file's own
        header comment for the full mechanism and why this is opt-in/
        experimental unlike everything else this project's FlightGear
        side does). A no-op if either piece isn't present, same as every
        other airborne-emitter telnet command on an aircraft/setup without
        the Nasal script installed.

        /sim/current-view/view-number is the same property FlightGear's
        own view-cycling keys (e.g. Shift+V) already use - 101 matches
        flightcore_emitter_view.xml's <view n="101">."""
        def action(client: TelnetPropertyClient) -> None:
            client.set("/sim/flightcore/chase-target/slot", slot)
            client.set("/sim/current-view/view-number", _EMITTER_CHASE_VIEW_NUMBER)
        self._submit(action, "airborne_emitter_view")

    def stop_viewing_airborne_emitter(self) -> None:
        """Switches back to the default view (0 - the aircraft's own main/
        cockpit view, same as pressing Shift+V back around) and clears the
        chase-target selection."""
        def action(client: TelnetPropertyClient) -> None:
            client.set("/sim/flightcore/chase-target/slot", -1)
            client.set("/sim/current-view/view-number", 0)
        self._submit(action, "airborne_emitter_view")

    def fly_ils_approach(self, enabled: bool) -> None:
        """Couples the generic autopilot to the tuned ILS (NAV1 CDI Course
        for lateral, NAV1 Glideslope for vertical) - engages a full coupled
        approach. Does NOT flare or land: MainWindow watches telemetry and
        calls this again with enabled=False once altitude AGL drops below
        ILS_APPROACH_DECISION_HEIGHT_AGL_FT, handing control back before
        the aircraft would otherwise fly the glideslope into the runway -
        most aircraft (the Jaguar included) have no autoland/flare logic of
        their own. NAV1 must already be tuned to the destination's ILS
        frequency and course for this to do anything meaningful; this
        method doesn't tune radios itself."""
        def action(client: TelnetPropertyClient):
            client.set(HEADING_LOCK_PATH, "nav1-hold" if enabled else "")
            client.set(ALTITUDE_LOCK_PATH, "gs1-hold" if enabled else "")
        self._submit(action, "ils_approach")

    def engage_kap140_heading(self, heading_deg: float) -> None:
        """Sets the heading bug and engages the KAP 140's HDG mode, if the
        connected aircraft has one - a no-op set of property writes on any
        aircraft that doesn't. See the KAP140_* constants' comment."""
        def action(client: TelnetPropertyClient):
            client.set(HEADING_BUG_PATH, heading_deg)
            self._kap140_activate(client)
            client.set(KAP140_FROM_HDG_PATH, 0)
            client.set(KAP140_HDG_TIMER_PATH, 0)
            client.set(KAP140_LATERAL_MODE_PATH, KAP140_HDG_MODE)
        self._submit(action, "kap140_engage_heading")

    def engage_kap140_altitude(self, altitude_ft: float) -> None:
        """Sets the altitude target and engages the KAP 140's ALT mode, if
        the connected aircraft has one - see engage_kap140_heading."""
        def action(client: TelnetPropertyClient):
            client.set(KAP140_TARGET_ALTITUDE_PATH, altitude_ft)
            self._kap140_activate(client)
            client.set(KAP140_VERTICAL_MODE_PATH, KAP140_ALT_MODE)
        self._submit(action, "kap140_engage_altitude")

    @staticmethod
    def _kap140_activate(client: TelnetPropertyClient) -> None:
        """Gets the KAP 140 panel from STBY (state 5) to ACTIVE (state 6) -
        every mode needs this. Mirrors the real AP button: kap140-proprules.xml
        only makes that transition once panel/button-ap holds a timestamp
        more than 0.25 simulated seconds in the past, so this sets it to the
        current sim time and then waits past that debounce window. On an
        aircraft without a KAP 140 this path won't exist as a meaningful
        property and get_float will raise, which we treat as "not this
        aircraft" and just move on.

        State 4 handling (found live, session 16): between power-on and
        STBY (5), the panel runs a ~10-real-second self-test sequence
        (states 0->1->2->3, ~4s/4s/2s - see kap140-proprules.xml's
        state1-timer/state2-timer/state3-timer), then lands on either 5
        directly or, on this specific KAP 140 model/config (confirmed:
        c172p's - `state4-5` filter's condition is `params/model == 3 and
        not baro-tied`), state 4 - a "waiting for the barometric setting to
        be confirmed" state that's otherwise invisible from the cockpit
        panel description this project's own KAP140_* constants were
        reverse-engineered from. Real bug this caused: this method never
        pressed that button, so on this aircraft the panel got stuck at
        state 4 forever, engage_kap140_heading/_altitude silently did
        nothing (the `state == _KAP140_STANDBY_STATE` check below never
        matched), and - critically - *nothing else was flying the
        aircraft either* (see set_axis_mode's HEADING_LOCK_PATH docstring
        caveat: this aircraft's own autopilot config may not read that
        generic property at all), so the aircraft was genuinely
        unautomated the whole time - confirmed live via a diagnostic
        telnet poll showing panel/state stuck at 4 for 30+ seconds while
        roll grew to -42 degrees (an uncommanded, worsening spiral - not a
        controlled turn). Fixed the same way as the AP button: press
        panel/button-baro (kap140-proprules.xml's "state5" filter only
        checks `button-baro > 0`, no debounce delay unlike the AP button),
        then re-check state.
        """
        try:
            state = client.get_float(KAP140_STATE_PATH)
        except (TelnetError, ValueError):
            return
        if state == _KAP140_BARO_CONFIRM_STATE:
            try:
                now = client.get_float("/sim/time/elapsed-sec")
            except (TelnetError, ValueError):
                return
            client.set(KAP140_BUTTON_BARO_PATH, now)
            time.sleep(_KAP140_BARO_CONFIRM_SETTLE_SEC)
            try:
                state = client.get_float(KAP140_STATE_PATH)
            except (TelnetError, ValueError):
                return
        if state == _KAP140_STANDBY_STATE:
            try:
                now = client.get_float("/sim/time/elapsed-sec")
            except (TelnetError, ValueError):
                return
            client.set(KAP140_BUTTON_AP_PATH, now)
            time.sleep(_KAP140_ACTIVATE_SETTLE_SEC)
        client.set(KAP140_CWS_PATH, 0)

    # -- fuel/weather (session 18) --------------------------------------------

    def set_unlimited_fuel(self, enabled: bool) -> None:
        self._submit(
            lambda client: client.set(FUEL_FREEZE_PATH, "1" if enabled else "0"), "unlimited_fuel"
        )

    def refuel_all_tanks(self) -> None:
        """Tops off every fuel tank the aircraft actually has, to its own
        capacity - a real, aircraft-agnostic "top off the tanks" rather
        than a fixed value, since capacity varies aircraft to aircraft
        (and tank to tank - some GA aircraft have unequal-sized tanks).
        Reads then writes each tank within one action closure (one worker-
        thread round trip per tank, but all in a single submitted job) -
        same "sequential get-then-set is fine inside one action" pattern
        _kap140_activate already uses. Stops at the first tank index that
        doesn't exist (capacity read fails) - FlightGear numbers tanks
        contiguously from 0, so a gap means there are no more."""
        def action(client: TelnetPropertyClient) -> None:
            for tank in range(_FUEL_TANK_MAX_PROBED):
                capacity_path = f"/consumables/fuel/tank[{tank}]/capacity-gal_us"
                level_path = f"/consumables/fuel/tank[{tank}]/level-gal_us"
                try:
                    capacity = client.get_float(capacity_path)
                except (TelnetError, ValueError):
                    break
                client.set(level_path, capacity)
        self._submit(action, "refuel_all_tanks")

    def set_manual_weather(self, enabled: bool) -> None:
        """Disables FlightGear's own weather interpolation/live-fetch when
        enabled, so the individual environment/* properties set by the
        methods below become the sole authority over the weather instead
        of being silently overwritten - see METAR_UPDATES_ENVIRONMENT_PATH's
        comment for the confirmed-live reasoning (all three properties
        need to be off, not just realwx - found live, session 18).
        Re-enabling all three hands control back to FlightGear's own
        weather system (real weather / a scenario / a typed METAR string
        via its own Weather dialog)."""
        def action(client: TelnetPropertyClient) -> None:
            client.set(METAR_UPDATES_ENVIRONMENT_PATH, "0" if enabled else "1")
            client.set(REALWX_ENABLED_PATH, "0" if enabled else "1")
            client.set(ENVIRONMENT_CONFIG_ENABLED_PATH, "0" if enabled else "1")
        self._submit(action, "manual_weather")

    def set_wind(self, speed_kt: float, from_heading_deg: float) -> None:
        def action(client: TelnetPropertyClient) -> None:
            client.set(WIND_SPEED_KT_PATH, speed_kt)
            client.set(WIND_FROM_HEADING_DEG_PATH, from_heading_deg)
        self._submit(action, "set_wind")

    def set_visibility(self, visibility_m: float) -> None:
        self._submit(lambda client: client.set(VISIBILITY_M_PATH, visibility_m), "set_visibility")

    def set_atmosphere(self, temperature_degc: float, pressure_inhg: float) -> None:
        def action(client: TelnetPropertyClient) -> None:
            client.set(TEMPERATURE_SEA_LEVEL_DEGC_PATH, temperature_degc)
            client.set(PRESSURE_SEA_LEVEL_INHG_PATH, pressure_inhg)
        self._submit(action, "set_atmosphere")

    def set_turbulence(self, magnitude_norm: float) -> None:
        self._submit(
            lambda client: client.set(TURBULENCE_MAGNITUDE_NORM_PATH, magnitude_norm), "set_turbulence"
        )

    def set_cloud_layers(self, layers: list[tuple[str, float, float]]) -> None:
        """layers is up to CLOUD_LAYER_COUNT (coverage, elevation_ft,
        thickness_ft) tuples, index 0 = lowest layer by convention (not
        enforced by FlightGear itself, just the sensible order to enter
        them in) - any layer beyond len(layers) is set to
        CLOUD_COVERAGE_CLEAR so a shorter list actually clears the unused
        layers instead of leaving stale clouds from a previous Apply."""
        def action(client: TelnetPropertyClient) -> None:
            for index in range(CLOUD_LAYER_COUNT):
                if index < len(layers):
                    coverage, elevation_ft, thickness_ft = layers[index]
                else:
                    coverage, elevation_ft, thickness_ft = CLOUD_COVERAGE_CLEAR, 0.0, 0.0
                client.set(CLOUD_LAYER_PATH_FMT.format(index=index, field="coverage"), coverage)
                client.set(CLOUD_LAYER_PATH_FMT.format(index=index, field="elevation-ft"), elevation_ft)
                client.set(CLOUD_LAYER_PATH_FMT.format(index=index, field="thickness-ft"), thickness_ft)
        self._submit(action, "set_cloud_layers")

    def clear_all_clouds(self) -> None:
        self.set_cloud_layers([])

    def set_time_of_day(self, time_of_day: str, longitude_deg: float) -> None:
        """time_of_day is one of TIME_OF_DAY_LOCAL_HOURS's keys ("morning"/
        "noon"/"evening"/"night"). See TIME_WARP_PATH's own comment for the
        confirmed mechanism this drives (session 39 - replaced session 37's
        /sim/time/gmt string-write attempt, reported live as not working)."""
        warp_seconds = compute_time_warp_seconds(time_of_day, longitude_deg)
        self._submit(lambda client: client.set(TIME_WARP_PATH, warp_seconds), f"time_of_day:{time_of_day}")

    def set_property(self, path: str, value) -> None:
        self._submit(lambda client: client.set(path, value), f"set:{path}")

    def get_property(self, path: str) -> None:
        """Result arrives asynchronously via property_result(label, value)."""
        self._submit(lambda client: client.get(path), f"get:{path}")

    def list_property_children(self, path: str) -> None:
        """Lists path's direct children (PropertyTreePanel's lazy-expand).
        Result arrives asynchronously via property_result("ls:{path}",
        list[PropertyNode]) - same label-prefix routing convention as
        get_property's "get:" prefix, see MainWindow._on_autopilot_property_result."""
        self._submit(lambda client: client.list_children(path), f"ls:{path}")

    # -- worker thread ------------------------------------------------------

    def _submit(self, fn: Callable[[TelnetPropertyClient], object], label: str) -> None:
        """Queues fn to run on the worker thread under label - coalesced
        with any earlier submission under the same label that the worker
        hasn't gotten to yet (replaces its fn instead of queuing a second
        entry).

        REAL BUG found live (session 21, user report: "a lot of delay
        while adding airborne emitter and it showing up... takes long
        time" and, worse a few minutes later, "now its just stuck"): every
        real telnet round-trip against the user's actual running
        FlightGear measured ~0.3-0.4s (not the near-instant a local socket
        suggests - FlightGear only flushes its telnet reply, including the
        bare prompt a `set` gets, roughly once its own per-frame property-
        server servicing gets to it - see telnet_client.py's
        _drain_pending). Meanwhile _ap_poll_timer (3 gets), the airborne-
        emitter tick (5 sets per moving emitter), and the Fly-To heading-
        bug re-engage all resubmit on their own ~1Hz timers regardless of
        whether the previous round of work has actually finished. With
        even one moving emitter that's already ~8 round trips/sec needed
        against a queue that can only sustain ~2-3/sec for real - a
        genuine unbounded backlog, not a one-off slow command, which is
        exactly why it got *worse* over time instead of just being
        consistently a bit laggy. Nearly all of that backlog was stale by
        the time the worker reached it (only the latest heading/position/
        poll value for a given label is ever useful once a newer
        submission superseded it), so coalescing by label collapses
        however many times something was resubmitted while the worker was
        busy down to exactly one real round trip - the queue can now
        actually drain instead of growing forever. A genuinely new/
        distinct command (a different slot, a different property path, a
        one-shot route input) still gets its own label and queues/runs in
        full, same as before - only same-label resubmission is affected.
        """
        with self._pending_lock:
            is_new_wakeup = label not in self._pending
            self._pending[label] = _Command(fn, label)
        if is_new_wakeup:
            self._queue.put(label)

    def _run(self) -> None:
        try:
            client = TelnetPropertyClient(self._host, self._port, self._timeout)
            client.connect()
        except OSError as exc:
            self.error.emit(f"Could not connect to telnet {self._host}:{self._port} - {exc}")
            return

        self.connected.emit()

        while True:
            label = self._queue.get()
            if label is _STOP:
                break
            assert isinstance(label, str)
            # Session 56, user report: one emitter's update latency
            # measured 3000-4000ms with several emitters active - real
            # numbers off command_timed, not a guess. Root cause: every
            # DIFFERENT emitter (and every other in-flight command) is its
            # own label/round trip - with N pending at once, the queue is
            # strictly one-at-a-time, so the Nth one waits for the other
            # N-1 to each get their own turn first. Fixed by draining every
            # OTHER label that's ALREADY sitting in the queue right now
            # (get_nowait never waits for more to arrive, so a single
            # pending command is never delayed hoping others show up) and
            # running them as one batch - see TelnetPropertyClient.batch's
            # own docstring for how that collapses N round trips into one.
            stop_after = False
            labels = [label]
            while True:
                try:
                    more = self._queue.get_nowait()
                except queue.Empty:
                    break
                if more is _STOP:
                    stop_after = True
                    break
                labels.append(more)

            items: list[_Command] = []
            with self._pending_lock:
                for lbl in labels:
                    item = self._pending.pop(lbl, None)
                    if item is not None:
                        items.append(item)

            # get:/ls: need to read back a specific reply tied to their own
            # request - batch() doesn't attempt to demultiplex that out of
            # a shared burst (see its own docstring), so those always run
            # solo with their own drain, same as before this session.
            # Everything else (every flavor of set()) is batchable.
            solo_items: list[_Command] = []
            batch_items: list[_Command] = []
            for item in items:
                (solo_items if item.label.startswith(("get:", "ls:")) else batch_items).append(item)

            for item in solo_items:
                self._run_one(client, item)

            if len(batch_items) > 1:
                started_at = time.perf_counter()
                with client.batch():
                    for item in batch_items:
                        self._run_one(client, item, emit_timing=False)
                elapsed = time.perf_counter() - started_at
                for item in batch_items:
                    self.command_timed.emit(item.label, elapsed)
            else:
                for item in batch_items:
                    self._run_one(client, item)

            if stop_after:
                break

        client.close()
        self.disconnected.emit()

    def _run_one(self, client: TelnetPropertyClient, item: "_Command", emit_timing: bool = True) -> None:
        """Runs one already-dequeued command and emits property_result -
        factored out of _run so a batched burst (see _run's own comment)
        and a lone command share the exact same execution/error handling,
        differing only in whether command_timed fires per-command (a lone
        command's own real round trip) or once for the whole batch it was
        part of (emit_timing=False - _run emits that shared number itself,
        once, after the batch finishes)."""
        started_at = time.perf_counter()
        try:
            result = item.fn(client)
            self.property_result.emit(item.label, result)
        except (TelnetError, OSError) as exc:
            self.error.emit(f"Autopilot command '{item.label}' failed: {exc}")
            return
        # Real round-trip time for this exact command - deliberately
        # measured here (wrapping the actual socket call) rather than
        # estimated, so it reflects whatever really happened: network,
        # FlightGear's own processing, and any fixed waits of our own
        # (e.g. set()'s drain in telnet_client.py) all show up in this
        # number.
        if emit_timing:
            self.command_timed.emit(item.label, time.perf_counter() - started_at)
