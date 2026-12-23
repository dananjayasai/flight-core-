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

import logging
import queue
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal

from fgcore.network.telnet_client import TelnetConnectionLost, TelnetPropertyClient, TelnetError
from fgcore.platform_models.emitter_script import PLACED_KIND_KEYS
from fgcore.scenario_clock import SPEED_STEPS

logger = logging.getLogger(__name__)


def is_connection_lost(exc: BaseException) -> bool:
    """True for a command error that means the telnet connection itself is
    gone: FlightGear closed it (TelnetConnectionLost), or the socket was
    reset or aborted (any OSError except a timeout). A timeout only means
    FlightGear was slow to answer, and the connection is still usable."""
    if isinstance(exc, TelnetConnectionLost):
        return True
    return isinstance(exc, OSError) and not isinstance(exc, TimeoutError)

# 1 knot = 1.68781 ft/s - the real aircraft's velocity properties below
# are body-axis feet/second, not knots.
_KT_TO_FPS = 1.68781

# The initial telnet connect is retried this many times (with this delay
# between attempts) before giving up. Needed because WelcomeWindow's
# own readiness probe (a separate, short-lived socket - see
# welcome_window.py's _start_telnet_probe) connects to the same
# host:port just before this controller's own connect runs, to confirm
# FlightGear is answering at all. FlightGear's telnet property server
# appears to only accept one connection at a time: the probe's close and
# this controller's own connect attempt can land close enough together
# that the server hasn't yet released the probe's slot, so the very first
# attempt here can fail with a real OSError even though the server is up
# and otherwise healthy. Before this retry existed, that one failure was
# permanent for the rest of the session (_run returned immediately, never
# tried again) - this was the root cause of "Could not connect to telnet"
# firing every time in practice, not a sign FlightGear wasn't ready.
_CONNECT_RETRY_ATTEMPTS = 4
_CONNECT_RETRY_DELAY_SEC = 0.5


def _reposition_sut_action(
    client: TelnetPropertyClient, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float,
) -> None:
    """The actual property-write sequence for AutopilotController.
    reposition_aircraft, extracted to a free function so it can be
    tested directly against a fake client object without needing a
    real telnet connection/worker thread - unlike most of this
    controller's other property writes, the exact property set, the
    freeze/unfreeze bookending, and the kt->ft/s unit conversion all
    need to be exactly right here, not just "probably fine" (see the
    design spec's own Known Limitations on why this specifically needs
    live verification before being trusted).

    Freezes /sim/freeze/position before writing and unfreezes it after,
    inside one batch() block, so the whole sequence reaches FlightGear
    as one fast burst (see TelnetPropertyClient.batch's own docstring)
    rather than several seconds of individual round trips. The real
    aircraft's JSBSim-driven position/orientation/velocity are
    continuously recomputed every frame while running - writing to them
    unfrozen risks the FDM overwriting the write on its very next
    integration step (unlike an airborne emitter, which has no real
    flight dynamics fighting the write - its position always just
    sticks immediately). Pitch/roll are leveled to 0 and sideslip/climb
    to 0 - this assumes a level pattern start, matching the "exact
    match" design choice (position, altitude, heading, AND speed all
    set to the pattern's own start state, so there's no gap for the
    existing capture-phase guidance logic to close)."""
    with client.batch():
        client.set("/sim/freeze/position", True)
        client.set("/position/latitude-deg", lat)
        client.set("/position/longitude-deg", lon)
        client.set("/position/altitude-ft", altitude_ft)
        client.set("/orientation/heading-deg", heading_deg)
        client.set("/orientation/pitch-deg", 0.0)
        client.set("/orientation/roll-deg", 0.0)
        client.set("/velocities/uBody-fps", speed_kt * _KT_TO_FPS)
        client.set("/velocities/vBody-fps", 0.0)
        client.set("/velocities/wBody-fps", 0.0)
        client.set("/velocities/vertical-speed-fps", 0.0)
        client.set("/sim/freeze/position", False)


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
# one mode per axis can be active at a time, per FlightGear's own
# Aircraft/Generic/generic-autopilot.xml, which is what aircraft that
# don't ship a custom autopilot fall back to (this includes the Jaguar,
# whose own autopilot block is commented out in its Systems file). Each
# entry is (display label, lock value, target property or None if that
# mode has no separate numeric target). "Off" (empty lock value) is not
# listed here - add it in the UI layer instead, since "" is the same for
# every axis.
#
# All target properties except Pitch/FPA hold's come straight from
# generic-autopilot.xml. Pitch Hold and FPA Hold have no named target
# property in that file - they likely derive from
# /autopilot/internal/target-fpm-fpa-raw internally rather than taking a
# simple direct target input - so they're left with no target field for
# now; use the Custom Property panel for those specifically.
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
# The dialog only ever reads wp[0] (the next/active waypoint) as a plain
# property; the full list is rendered in the dialog from the Nasal
# flightplan object directly, not properties. FlightGear's route/wp[N]
# tree (all waypoints, not just the next one) is widely documented for
# recent versions, so this is a reasonable basis for the waypoint TABLE in
# the Route Manager panel, though wp[0] above (next waypoint only) is the
# more certain part of the interface.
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
# state) plus the relevant mode property, plus a few idle/false flags. If
# it doesn't actually move the control surfaces, check panel/state and the
# logic/*-active properties via the Custom Property panel to see which
# precondition isn't holding.
KAP140_STATE_PATH = "/autopilot/kap140/panel/state"
KAP140_BUTTON_AP_PATH = "/autopilot/kap140/panel/button-ap"
# On this aircraft's specific KAP 140 config, the panel gets stuck at
# state 4 (waiting for a barometric-setting confirmation) forever unless
# this button is pressed once - see _kap140_activate.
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
#
# This number, not GPU/CPU headroom, is what actually caps "how many
# emitters can I add" - the F-15-lowpoly model each slot uses is tiny
# (~139KB geometry, one texture), so on any remotely modern GPU the render
# cost of even a few dozen instances is trivial; this cap exists only
# because the Nasal script pre-allocates exactly this many /models/model[n]
# entries once at startup, and no dynamic "add a slot on demand" path
# exists. Both sides - this constant and FLIGHTCORE_EMITTER_SLOT_COUNT in
# flightcore_emitters.nas - must be raised together, and the .nas file
# re-installed into $FG_HOME/Nasal/ with FlightGear restarted, for a
# change here to take effect. Go higher freely if needed, just keep both
# constants in sync.
AIRBORNE_EMITTER_SLOT_COUNT = 32
_AIRBORNE_EMITTER_BASE_PATH = "/ai/models/flightcore-emitter"
# Must match flightcore_emitter_view.xml's <view n="101"> - see that
# file's own header comment for the whole chase-view mechanism.
_EMITTER_CHASE_VIEW_NUMBER = 101


def _airborne_emitter_path(slot: int, field: str) -> str:
    return f"{_AIRBORNE_EMITTER_BASE_PATH}[{slot}]/{field}"


# Placed objects - fixed-position FlightGear models for Static/Marine/Ship
# emitters (see flightcore_emitters.nas's flightcore_init_placed_pool).
# One pool per kind key ("static"/"marine"/"ship" - fgcore.platform_models.
# emitter_script.PLACED_KIND_KEYS), each this many slots. Must match the
# Nasal script's FLIGHTCORE_PLACED_SLOTS_PER_KIND; raising it needs both
# changed together plus a re-install + FlightGear restart, the same rule as
# AIRBORNE_EMITTER_SLOT_COUNT above.
PLACED_OBJECT_SLOTS_PER_KIND = 8


def _placed_object_path(kind_key: str, slot: int, field: str) -> str:
    """Property path of one field of one placed-object slot. Raises
    ValueError for a pool key the emitter script doesn't define or a slot
    outside 0..PLACED_OBJECT_SLOTS_PER_KIND-1: a negative index would
    otherwise build a path like [-1] that FlightGear rejects silently, so
    the write would vanish without an error."""
    if kind_key not in PLACED_KIND_KEYS:
        raise ValueError(f"unknown placed-object pool {kind_key!r}")
    if not 0 <= slot < PLACED_OBJECT_SLOTS_PER_KIND:
        raise ValueError(f"placed-object slot {slot} outside 0..{PLACED_OBJECT_SLOTS_PER_KIND - 1}")
    return f"/ai/models/flightcore-placed-{kind_key}[{slot}]/{field}"


# Fuel/weather - core FlightGear properties, not aircraft- or
# autopilot-specific like the KAP140/generic-lock paths above, so these are
# far more portable across different aircraft than most of this file.
#
# FUEL_FREEZE_PATH: one of FlightGear's own built-in freeze categories
# (siblings of /sim/freeze/master, which this project's own live-testing
# scripts already use to hold an aircraft still). Freezing just fuel, not
# the whole aircraft, stops consumption without stopping flight - the real
# "unlimited fuel" cheat every flight sim has.
FUEL_FREEZE_PATH = "/sim/freeze/fuel"
# Full simulation pause (position, physics, clock - everything), unlike
# FUEL_FREEZE_PATH above (one subsystem only) or reposition_aircraft's own
# transient /sim/freeze/position bracket (held only for the instant of a
# teleport). Held open for the whole scenario-setup-window lifetime (see
# docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md) so
# the aircraft sits still in the air while the user builds a scenario,
# instead of drifting away on whatever heading it launched at. Confirmed
# unused anywhere else in this project before adopting it (grepped for
# "freeze/master" project-wide) - nothing else will fight over this flag.
FULL_FREEZE_PATH = "/sim/freeze/master"
_FUEL_TANK_MAX_PROBED = 8  # generous - real GA aircraft have 1-4 tanks

# Disabling all three of these is FlightGear's own documented way to take
# full manual control of the weather - matches the "Disabled" scenario in
# FlightGear's own Nasal/weather_scenario.nas exactly (its "Manual input"
# scenario, which looks like the obvious match by name, actually leaves
# metar-updates-environment ON - it still interpolates continuously from
# whatever METAR string is active, just without live-fetching a new one,
# so with only realwx/enabled turned off, directly-set wind/visibility/
# cloud/temperature values keep drifting away from what was just written
# within seconds). With all three off, nothing recomputes environment/*
# automatically at all, so the individual properties below become the
# sole authority over the weather, same "nothing else writes here"
# principle as the airborne emitter slots.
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

# /sim/time/warp is the confirmed mechanism for jumping to a time of day:
# a plain integer/float OFFSET IN SECONDS added to the real system clock
# to produce the simulated time (simulated_time = real_system_time +
# warp) - this is what FlightGear's OWN "Environment > Time Settings"
# menu presets and its Shift+</Shift+> time-warp keyboard shortcuts are
# themselves built on (per FlightGear's own devs' mailing-list
# description and wiki: "the offset between local time and clock time is
# represented by /sim/time/warp"). Unlike /sim/time/warp-delta (an
# incremental value added to warp every second while active - for
# continuous fast-forward/reverse, not a one-shot jump), writing
# /sim/time/warp directly sets an absolute offset immediately - exactly
# the "jump straight to this time" behavior these presets need. Writing a
# colon-separated date/time string directly to /sim/time/gmt does not
# achieve this.
TIME_WARP_PATH = "/sim/time/warp"

# Scenario clock and speed (animation toolbar, see fgcore/scenario_clock.py).
# /sim/speed-up multiplies FlightGear's simulation rate (flight dynamics and
# clock); FlightCore only ever writes one of fgcore.scenario_clock.
# SPEED_STEPS. /sim/freeze/clock stops the simulated clock (/sim/time/gmt)
# in the same way /sim/freeze/master stops the flight dynamics, so a paused
# scenario's time stands still too. /sim/time/gmt is read once a second for
# the toolbar clock.
SPEED_UP_PATH = "/sim/speed-up"
CLOCK_FREEZE_PATH = "/sim/freeze/clock"
FG_GMT_PATH = "/sim/time/gmt"

# Approximate local hour of day each preset represents - deliberately
# simple (not tied to actual sunrise/sunset tables, which vary by season
# and latitude), covering morning/noon/evening/night options rather than
# an exact astronomical calculator.
TIME_OF_DAY_LOCAL_HOURS = {"morning": 8, "noon": 12, "evening": 18, "night": 0}

# Used when no live aircraft position is available yet (e.g. before the
# first telemetry sample arrives) - Greenwich itself, i.e. local time ==
# GMT, a neutral fallback rather than guessing a specific airport. Public
# (not a leading-underscore local) so MainWindow can reuse the exact same
# fallback instead of hardcoding its own copy of "0.0" elsewhere.
DEFAULT_TIME_OF_DAY_LONGITUDE_DEG = 0.0


def time_of_day_target_utc(time_of_day: str, longitude_deg: float, on: datetime) -> datetime:
    """Pure function of its inputs (mirrors build_launch_args's own "pure,
    so directly testable" approach) - converts a "morning"/"noon"/"evening"/
    "night" local-time preset plus the aircraft's longitude into the UTC
    time on the calendar date of `on` that is that local time of day there.
    Longitude->GMT offset is the standard rough approximation (15 degrees
    of longitude per hour of solar time), not real time-zone boundaries -
    good enough for "make it roughly that time of day at the aircraft's
    location", not an exact clock. Only the hour and minute change: the
    date (and so the season) stays that of `on`, which is the scenario
    clock when a scenario is open. The result can be earlier or later than
    `on`; there's no "must be in the future" requirement."""
    local_hour = TIME_OF_DAY_LOCAL_HOURS[time_of_day]
    gmt_hour_float = (local_hour - longitude_deg / 15.0) % 24.0
    hour = int(gmt_hour_float)
    minute = round((gmt_hour_float - hour) * 60.0)
    if minute == 60:
        minute = 0
        hour = (hour + 1) % 24
    return on.replace(hour=hour, minute=minute, second=0, microsecond=0)


def compute_time_warp_seconds(time_of_day: str, longitude_deg: float, now: datetime | None = None) -> float:
    """The /sim/time/warp value (seconds to ADD to the real system clock)
    that puts FlightGear's simulated GMT at time_of_day_target_utc on
    today's real-world date. Negative when the target is earlier today
    than now."""
    if now is None:
        now = datetime.now(timezone.utc)
    return (time_of_day_target_utc(time_of_day, longitude_deg, now) - now).total_seconds()


def compute_time_warp_for_utc(target_utc: datetime, now: datetime | None = None) -> float:
    """The /sim/time/warp value (seconds added to the real system clock,
    see TIME_WARP_PATH) that puts FlightGear's simulated GMT at target_utc
    right now. Negative when target_utc is in the past."""
    if now is None:
        now = datetime.now(timezone.utc)
    return (target_utc - now).total_seconds()


def _set_manual_weather_action(client: TelnetPropertyClient, enabled: bool) -> None:
    """Turns FlightGear's own weather updating off (enabled=True, manual
    weather) or back on, by writing all three flags described at
    METAR_UPDATES_ENVIRONMENT_PATH: "0" for off, "1" for on."""
    flag = "0" if enabled else "1"
    client.set(METAR_UPDATES_ENVIRONMENT_PATH, flag)
    client.set(REALWX_ENABLED_PATH, flag)
    client.set(ENVIRONMENT_CONFIG_ENABLED_PATH, flag)


def _set_paused_action(client: TelnetPropertyClient, paused: bool) -> None:
    """Freezes or releases both the flight dynamics (/sim/freeze/master)
    and the simulated clock (/sim/freeze/clock) in one burst. The flags go
    out as "1"/"0", same as set_unlimited_fuel, never as Python bools:
    TelnetPropertyClient.set formats the value with an f-string, so a bool
    would go out as "True"/"False", and FlightGear turns text into a bool
    property as true only for exactly "true" or a non-zero number, so
    "True" would set the freeze to false and FlightGear would never pause."""
    flag = "1" if paused else "0"
    with client.batch():
        client.set(FULL_FREEZE_PATH, flag)
        client.set(CLOCK_FREEZE_PATH, flag)


def _reposition_to_airport_action(client: TelnetPropertyClient, icao: str, runway: str) -> None:
    """Puts the SUT on the ground on a runway at icao using FlightGear's own
    start-position logic: it writes the /sim/presets/* fields the way
    FlightGear's own airport dialog does, then runs the `reposition`
    command, which re-reads them. A blank runway lets FlightGear pick the
    active runway for the current wind. The lat/lon/altitude presets are
    set to -9999 and the heading preset to 9999 ("not given") so the
    airport and runway decide the position and heading. Raises TelnetError if FlightGear reports that the command
    failed, so the controller's error signal reaches the UI."""
    with client.batch():
        client.set("/sim/presets/airport-id", icao)
        client.set("/sim/presets/runway", runway)
        client.set("/sim/presets/runway-requested", "1" if runway else "0")
        client.set("/sim/presets/parkpos", "")
        client.set("/sim/presets/latitude-deg", -9999)
        client.set("/sim/presets/longitude-deg", -9999)
        client.set("/sim/presets/altitude-ft", -9999)
        client.set("/sim/presets/airspeed-kt", 0)
        client.set("/sim/presets/offset-distance-nm", 0)
        client.set("/sim/presets/offset-azimuth-deg", 0)
        client.set("/sim/presets/glideslope-deg", 0)
        # 9999 = "not given", as FlightGear's own airport dialog writes it,
        # so the runway decides the heading. Left alone, the heading preset
        # still held the launch --heading or an earlier move's heading and
        # the aircraft sat on the runway pointing that way (live,
        # 2026-12-09: KSFO 28L kept KOAK's 310 deg).
        client.set("/sim/presets/heading-deg", 9999)
        client.set("/sim/presets/onground", "1")
    reply = client.run("reposition")
    if "completed" not in reply:
        raise TelnetError(f"FlightGear couldn't move the aircraft to {icao} {runway}".strip() + f": {reply!r}")


def _reposition_in_air_action(
    client: TelnetPropertyClient, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float,
) -> None:
    """Puts the SUT in the air at lat/lon, altitude_ft, heading_deg and
    speed_kt the way FlightGear's own "Position Aircraft In Air" dialog
    does: it writes the /sim/presets/* fields (no airport, runway, carrier
    or navaid; on-ground off; speed-set "knots" so airspeed-kt is used)
    and runs `reposition`, which rebuilds the flight model at that state.
    Writing /position/* and the body velocities directly
    (_reposition_sut_action) leaves the flight model's velocity where it
    was: moved from the ground into the air that way, a c172p pitched 70
    deg nose-down and hit the ground within 15 s of Play, while this
    route left it flying at the new altitude (live, 2026-12-09). Raises
    TelnetError if FlightGear reports the command failed."""
    with client.batch():
        for path, value in (
            ("/sim/presets/airport-id", ""), ("/sim/presets/runway", ""), ("/sim/presets/runway-requested", "0"),
            ("/sim/presets/parkpos", ""), ("/sim/presets/carrier", ""), ("/sim/presets/vor-id", ""),
            ("/sim/presets/ndb-id", ""), ("/sim/presets/fix", ""),
            ("/sim/presets/latitude-deg", lat), ("/sim/presets/longitude-deg", lon),
            ("/sim/presets/altitude-ft", altitude_ft), ("/sim/presets/heading-deg", heading_deg),
            ("/sim/presets/airspeed-kt", speed_kt), ("/sim/presets/speed-set", "knots"),
            ("/sim/presets/offset-distance-nm", 0), ("/sim/presets/offset-azimuth-deg", 0),
            ("/sim/presets/glideslope-deg", 0), ("/sim/presets/onground", "0"),
        ):
            client.set(path, value)
    reply = client.run("reposition")
    if "completed" not in reply:
        raise TelnetError(f"FlightGear couldn't move the aircraft to {lat:.5f}, {lon:.5f}: {reply!r}")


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
    # FlightGear closed the connection (or it was reset) while running
    # commands: the worker has stopped. Emitted just before disconnected.
    connection_lost = Signal()
    command_timed = Signal(str, float)  # label, elapsed seconds (real round trip)

    def __init__(self, host: str, port: int, timeout: float = 3.0):
        # No QObject parent: moveToThread() below requires this object to
        # be parentless, since Qt won't move parented objects across threads.
        super().__init__()
        self._host = host
        self._port = port
        self._timeout = timeout
        # Coalescing command queue: self._queue only ever carries wakeup
        # tokens (labels, or _STOP), never more than one per label at a
        # time - the actual command to run for that label lives in
        # self._pending, so a label resubmitted while its previous
        # submission is still waiting in line overwrites that entry in
        # place instead of piling up a second one behind it. See
        # _submit's docstring for why this coalescing matters.
        self._queue: "queue.Queue[str | object]" = queue.Queue()
        self._pending: dict[str, "_Command"] = {}
        self._pending_lock = threading.Lock()
        # Per-slot memo of the last (active, lat, lon, alt, heading, roll)
        # dict actually included in a submitted set_airborne_emitter_
        # position() action - see that method's own docstring for why
        # this exists. Read on the calling (GUI) thread, written from
        # inside `action` on the worker thread - guarded by its own lock
        # (not `_pending_lock`, which only protects `_pending`/`_queue`)
        # since the two happen fully independently: a slot's memo can be
        # read again well before that slot's own in-flight `action`
        # finishes writing to it.
        self._last_sent_emitter_state: dict[int, dict] = {}
        self._last_sent_emitter_state_lock = threading.Lock()
        # Set by _run_one when a command finds the connection gone; the
        # worker loop then stops instead of failing every later command.
        self._connection_lost = False
        self._thread = QThread()
        self.moveToThread(self._thread)
        self._thread.started.connect(self._run)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(_STOP)
        self._thread.quit()
        if not self._thread.wait(2000):
            # _run's loop only sees the _STOP sentinel between commands;
            # if the worker is genuinely still blocked inside a telnet
            # round trip (a slow/unresponsive FlightGear - see this
            # module's own notes on real round-trip latency) when asked
            # to stop, this wait can time out with the thread still
            # actually running. Leaving a live, non-daemon QThread behind
            # would stop the whole process from exiting cleanly.
            # terminate() is normally unsafe mid-execution, but by this
            # point the app is exiting either way - a hard stop here beats
            # hanging on shutdown.
            logger.warning("FlightGear telnet thread didn't stop within 2 s; terminating it")
            self._thread.terminate()
            if not self._thread.wait(1000):
                logger.error("FlightGear telnet thread still running after terminate")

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

        vertical-speed-hold is one of several mutually-exclusive modes on
        ALTITUDE_LOCK_PATH, same as altitude-hold/agl-hold/etc (per
        Aircraft/Generic/generic-autopilot.xml) - there is no separate
        /autopilot/locks/vertical-speed property in FlightGear's actual
        generic autopilot.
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

    # -- main aircraft (SUT) reposition --------------------------------------

    def reposition_aircraft(
        self, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float,
    ) -> None:
        """Instantly places the real, live FlightGear-simulated main
        aircraft at the given position/altitude/heading/speed - used by
        the map's "Fly Pattern Here" Teleport option so testing a
        pattern doesn't require actually flying/taxiing there first.
        See _reposition_sut_action's own docstring for the actual
        property sequence and why it needs a freeze/unfreeze bracket
        (unlike this class's airborne-emitter position writes, which
        never need one)."""
        self._submit(
            lambda client: _reposition_sut_action(client, lat, lon, altitude_ft, heading_deg, speed_kt),
            "reposition_sut",
        )

    # -- airborne emitters ---------------------------------------------------

    def reposition_in_air(
        self, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float,
    ) -> None:
        """Scenario in-air start and the map's Start Simulation Here: puts
        the SUT in the air through FlightGear's own reposition (see
        _reposition_in_air_action). Slower than reposition_aircraft (the
        flight model is rebuilt) but never leaves the aircraft flying
        with its old velocity."""
        self._submit(
            lambda client: _reposition_in_air_action(client, lat, lon, altitude_ft, heading_deg, speed_kt),
            "reposition_in_air",
        )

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

        roll_deg is fgcore.mapping.emitters.compute_bank_deg's
        coordinated-turn bank angle, so a turning emitter visibly banks
        into the curve in FlightGear's own 3D view instead of sliding
        around it flat.

        pitch_deg is fgcore.mapping.emitters.compute_pitch_deg's derived
        climb/descent pitch angle. Same "skip when unchanged"
        change-detection as roll_deg below - 0.0 (level) most of the
        time, a real value only while actually climbing/descending.

        Only fields that actually changed since the last call for this
        slot (memoized in self._last_sent_emitter_state) are included.
        client.set() blocks on its own drain for each call
        (telnet_client.py's TelnetPropertyClient.set/_drain_pending - a
        real per-call round trip against FlightGear's own per-frame
        telnet servicing, ~0.3-0.4s per call, see _submit's docstring),
        and "active" never changes once true, while altitude/heading/
        roll/pitch are very often IDENTICAL to the previous tick too
        (constant-altitude flight; a coordinated-turn bank angle is
        exactly constant for the whole time a segment's radius/speed
        don't change, i.e. an entire arc, not just one instant). Sending
        every field on every tick regardless can add up to several real
        round trips in a row, which can exceed flightcore_emitters.nas's
        own 0.4s interpolation window (FLIGHTCORE_EMITTER_INTERP_DURATION_SEC)
        - the model would finish easing to the last position and sit
        frozen for however much longer the rest of that tick's round
        trips take, then jump/ease again the instant the next one lands:
        a start-stop stutter instead of smooth motion. lat/lon still go
        out every real tick (a moving emitter's position always
        changes), but "active" goes out exactly once per activation, and
        altitude/heading/roll/pitch are skipped whenever they're
        unchanged, which is most ticks for a level, constant-radius-turn
        (or straight-line) emitter."""
        desired = {
            "active": True, "lat": lat_deg, "lon": lon_deg,
            "alt": altitude_ft, "heading": heading_deg, "roll": roll_deg, "pitch": pitch_deg,
        }
        # Snapshotted under the lock, then read from the local copy for
        # every comparison below - the real dict object can be mutated
        # key-by-key by the worker thread (inside `action`, for a
        # previous tick's still-in-flight submission) at any point during
        # this method's own execution on the GUI thread; without a
        # single-point-in-time copy, the several `last.get(...)` checks
        # below could each observe a different, partially-updated memo
        # for the same slot.
        with self._last_sent_emitter_state_lock:
            last = self._last_sent_emitter_state.get(slot)
            last = dict(last) if last is not None else None
        # Each pending field is keyed to which desired[] entry it
        # corresponds to; the memo is only updated from inside `action`
        # itself, one entry at a time, immediately after each individual
        # client.set() actually succeeds. `action` executes later,
        # asynchronously, on the worker thread, so if client.set() raises
        # partway through the loop (a network hiccup, or a telnet_client
        # timeout), this leaves exactly the unset fields un-memoized, and
        # next tick's change-detection correctly retries only those -
        # rather than marking every field as sent regardless of whether it
        # actually reached FlightGear. The case this specifically guards
        # against: a turn's bank angle changes once (0deg->15deg) and then
        # holds constant for the whole arc - if that one roll write failed
        # but got memoized anyway, every later tick of the same arc would
        # see "roll unchanged from memo" and never resend it, so the
        # emitter would never actually bank for the rest of that turn.
        # .get(key), not last[key]: since a failed write can leave the
        # memo partially populated (only successfully sent fields get
        # committed), a key can be absent from an otherwise-non-None
        # `last` too, not just when it's None outright. .get() returns
        # None for a missing key, which never equals a real value/True,
        # so a not-yet-confirmed field is always correctly treated as
        # "changed" and retried.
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
            with self._last_sent_emitter_state_lock:
                memo = self._last_sent_emitter_state.setdefault(slot, {})
            for key, path, value in fields:
                client.set(path, value)
                with self._last_sent_emitter_state_lock:
                    memo[key] = desired[key]
        self._submit(action, f"airborne_emitter_set:{slot}")

    def clear_airborne_emitter(self, slot: int) -> None:
        """Parks a slot back at 0,0 (mid-ocean - the model's own range
        animation hides anything that far away, per flightcore_emitters.
        nas's header comment) and marks it inactive - the exact reverse of
        what flightcore_init_emitters() sets up at startup.

        Actually reverses the registration (position back to 0,0), not
        just the "active" bookkeeping property: flightcore_emitters.nas
        sets that property once at init and never reads it again
        anywhere, so nothing in FlightGear reacts to it on its own - a
        "removed" emitter's model would otherwise be left sitting at its
        last real position forever, only fading out once the aircraft
        happened to fly more than the model's own ~15km visibility range
        away from that spot.

        Also invalidates this slot's set_airborne_emitter_position()
        change-detection memo - without this, a later reactivation of the
        same slot would see its memoized "active" as still True from
        before the clear and wrongly skip resending "active"=1, leaving
        the emitter stuck invisible in FlightGear despite FlightCore
        itself believing it's active."""
        self._last_sent_emitter_state.pop(slot, None)

        def action(client: TelnetPropertyClient) -> None:
            client.set(_airborne_emitter_path(slot, "position/latitude-deg"), 0.0)
            client.set(_airborne_emitter_path(slot, "position/longitude-deg"), 0.0)
            client.set(_airborne_emitter_path(slot, "active"), "0")
        self._submit(action, f"airborne_emitter_clear:{slot}")

    # -- placed objects (Static/Marine/Ship emitters) ------------------------

    def set_placed_object(self, kind_key: str, slot: int, lat_deg: float, lon_deg: float, heading_deg: float) -> None:
        """Places one fixed-position model (pool kind_key, slot
        0..PLACED_OBJECT_SLOTS_PER_KIND-1) at lat/lon, rotated to
        heading_deg - a one-shot push, not a stream: placed objects don't
        move, so unlike set_airborne_emitter_position there's no per-tick
        memo/diffing. Ground elevation is not sent at all - the Nasal
        script resolves it from FlightGear's own terrain (see its
        flightcore_placed_ground_tick), so a newly placed or reused slot may
        show at its previous elevation for up to about a second. "active"
        is a bookkeeping flag only - the Nasal placed slots never read it;
        visibility is purely the lat/lon (0,0 = parked). A no-op set of
        property writes if the script (or that kind's pool, for a kind
        with no model path) isn't installed, same as every other emitter
        command.

        Submitted under one label per slot, shared with
        clear_placed_object, so a set and a clear for the same slot queued
        before the worker gets to them coalesce to whichever came last."""
        def action(client: TelnetPropertyClient) -> None:
            client.set(_placed_object_path(kind_key, slot, "position/latitude-deg"), lat_deg)
            client.set(_placed_object_path(kind_key, slot, "position/longitude-deg"), lon_deg)
            client.set(_placed_object_path(kind_key, slot, "orientation/true-heading-deg"), heading_deg)
            client.set(_placed_object_path(kind_key, slot, "active"), "1")
        self._submit(action, f"placed_object:{kind_key}:{slot}")

    def clear_placed_object(self, kind_key: str, slot: int) -> None:
        """Parks a placed-object slot back at 0,0 (mid-ocean, out of sight -
        the same parking clear_airborne_emitter uses) and marks it
        inactive, freeing it for the next marker of that kind."""
        def action(client: TelnetPropertyClient) -> None:
            client.set(_placed_object_path(kind_key, slot, "position/latitude-deg"), 0.0)
            client.set(_placed_object_path(kind_key, slot, "position/longitude-deg"), 0.0)
            client.set(_placed_object_path(kind_key, slot, "active"), "0")
        self._submit(action, f"placed_object:{kind_key}:{slot}")

    def view_airborne_emitter(self, slot: int) -> None:
        """Switches FlightGear's active view to a chase view of airborne
        emitter slot - requires BOTH flightcore_emitters.nas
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

        Between power-on and STBY (5), the panel runs a ~10-real-second
        self-test sequence (states 0->1->2->3, ~4s/4s/2s - see
        kap140-proprules.xml's state1-timer/state2-timer/state3-timer),
        then lands on either 5 directly or, on this specific KAP 140
        model/config (c172p's - `state4-5` filter's condition is
        `params/model == 3 and not baro-tied`), state 4 - a "waiting for
        the barometric setting to be confirmed" state that's otherwise
        invisible from the cockpit panel description this project's own
        KAP140_* constants were reverse-engineered from. Without pressing
        that button, the panel would get stuck at state 4 forever,
        engage_kap140_heading/_altitude would silently do nothing (the
        `state == _KAP140_STANDBY_STATE` check below would never match),
        and - critically - nothing else would be flying the aircraft
        either (see set_axis_mode's HEADING_LOCK_PATH docstring caveat:
        this aircraft's own autopilot config may not read that generic
        property at all), leaving the aircraft genuinely unautomated. The
        fix mirrors the AP button: press panel/button-baro
        (kap140-proprules.xml's "state5" filter only checks
        `button-baro > 0`, no debounce delay unlike the AP button), then
        re-check state.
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

    # -- fuel/weather ---------------------------------------------------------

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
        comment for why all three properties need to be off, not just
        realwx. Re-enabling all three hands control back to FlightGear's
        own weather system (real weather / a scenario / a typed METAR
        string via its own Weather dialog)."""
        self._submit(lambda client: _set_manual_weather_action(client, enabled), "manual_weather")

    # Every weather setter below first switches FlightGear to manual
    # weather in the same job (_set_manual_weather_action). Without that,
    # FlightGear's own weather system overwrites the written value within
    # about 3 seconds (measured live 2026-12-09) whenever manual weather is
    # off - including after a FlightGear restart while the panel's Manual
    # Weather box was still ticked.
    def set_wind(self, speed_kt: float, from_heading_deg: float) -> None:
        def action(client: TelnetPropertyClient) -> None:
            _set_manual_weather_action(client, True)
            client.set(WIND_SPEED_KT_PATH, speed_kt)
            client.set(WIND_FROM_HEADING_DEG_PATH, from_heading_deg)
        self._submit(action, "set_wind")

    def set_visibility(self, visibility_m: float) -> None:
        def action(client: TelnetPropertyClient) -> None:
            _set_manual_weather_action(client, True)
            client.set(VISIBILITY_M_PATH, visibility_m)
        self._submit(action, "set_visibility")

    def set_atmosphere(self, temperature_degc: float, pressure_inhg: float) -> None:
        def action(client: TelnetPropertyClient) -> None:
            _set_manual_weather_action(client, True)
            client.set(TEMPERATURE_SEA_LEVEL_DEGC_PATH, temperature_degc)
            client.set(PRESSURE_SEA_LEVEL_INHG_PATH, pressure_inhg)
        self._submit(action, "set_atmosphere")

    def set_turbulence(self, magnitude_norm: float) -> None:
        def action(client: TelnetPropertyClient) -> None:
            _set_manual_weather_action(client, True)
            client.set(TURBULENCE_MAGNITUDE_NORM_PATH, magnitude_norm)
        self._submit(action, "set_turbulence")

    def set_cloud_layers(self, layers: list[tuple[str, float, float]]) -> None:
        """layers is up to CLOUD_LAYER_COUNT (coverage, elevation_ft,
        thickness_ft) tuples, index 0 = lowest layer by convention (not
        enforced by FlightGear itself, just the sensible order to enter
        them in) - any layer beyond len(layers) is set to
        CLOUD_COVERAGE_CLEAR so a shorter list actually clears the unused
        layers instead of leaving stale clouds from a previous Apply."""
        def action(client: TelnetPropertyClient) -> None:
            _set_manual_weather_action(client, True)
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

    def set_utc_time(self, target_utc: datetime) -> None:
        """Jumps FlightGear's simulated clock to target_utc through
        /sim/time/warp; sun position and lighting follow. Used when a
        scenario starts or is reset to its start time."""
        warp_seconds = compute_time_warp_for_utc(target_utc)
        self._submit(lambda client: client.set(TIME_WARP_PATH, warp_seconds), "scenario_utc")

    def set_sim_speed(self, multiplier: int) -> None:
        """Sets FlightGear's simulation speed. multiplier must be one of
        fgcore.scenario_clock.SPEED_STEPS; anything else raises ValueError
        before anything reaches FlightGear."""
        if multiplier not in SPEED_STEPS:
            raise ValueError(f"speed {multiplier} not in {SPEED_STEPS}")
        self._submit(lambda client: client.set(SPEED_UP_PATH, multiplier), "sim_speed")

    def set_paused(self, paused: bool) -> None:
        """Animation toolbar Play/Pause: freezes or releases FlightGear's
        flight dynamics and clock together (see _set_paused_action)."""
        self._submit(lambda client: _set_paused_action(client, paused), "scenario_pause")

    def reposition_to_airport(self, icao: str, runway: str) -> None:
        """Puts the SUT on a runway at icao (a blank runway means
        FlightGear chooses). See _reposition_to_airport_action."""
        self._submit(lambda client: _reposition_to_airport_action(client, icao, runway), "reposition_airport")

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

        Every real telnet round trip against a running FlightGear
        measures roughly 0.3-0.4s (not the near-instant a local socket
        suggests - FlightGear only flushes its telnet reply, including
        the bare prompt a `set` gets, roughly once its own per-frame
        property-server servicing gets to it - see telnet_client.py's
        _drain_pending). Meanwhile _ap_poll_timer (3 gets), the
        airborne-emitter tick (several sets per moving emitter), and the
        Fly-To heading-bug re-engage all resubmit on their own ~1Hz
        timers regardless of whether the previous round of work has
        actually finished. With even one moving emitter that adds up to
        several round trips/sec needed against a queue that can only
        sustain ~2-3/sec for real, so an unbounded backlog can build up
        rather than staying a one-off slow command - this is why delay
        under load gets worse over time instead of remaining a constant,
        mild lag. Nearly all of that backlog is stale by the time the
        worker reaches it (only the latest heading/position/poll value
        for a given label is ever useful once a newer submission
        superseded it), so coalescing by label collapses however many
        times something was resubmitted while the worker was busy down to
        exactly one real round trip - the queue can actually drain
        instead of growing forever. A genuinely new/distinct command (a
        different slot, a different property path, a one-shot route
        input) still gets its own label and queues/runs in full, same as
        before - only same-label resubmission is affected.
        """
        with self._pending_lock:
            is_new_wakeup = label not in self._pending
            self._pending[label] = _Command(fn, label)
        if is_new_wakeup:
            self._queue.put(label)

    def _run(self) -> None:
        client = TelnetPropertyClient(self._host, self._port, self._timeout)
        last_exc: OSError | None = None
        for attempt in range(_CONNECT_RETRY_ATTEMPTS):
            try:
                client.connect()
                last_exc = None
                break
            except OSError as exc:
                last_exc = exc
                if attempt < _CONNECT_RETRY_ATTEMPTS - 1:
                    time.sleep(_CONNECT_RETRY_DELAY_SEC)
        if last_exc is not None:
            self.error.emit(f"Could not connect to telnet {self._host}:{self._port} - {last_exc}")
            return

        self.connected.emit()

        while True:
            label = self._queue.get()
            if label is _STOP:
                break
            assert isinstance(label, str)
            # Every DIFFERENT emitter (and every other in-flight command)
            # is its own label/round trip - with N pending at once, the
            # queue is strictly one-at-a-time, so the Nth one would wait
            # for the other N-1 to each get their own turn first. Draining
            # every OTHER label that's ALREADY sitting in the queue right
            # now (get_nowait never waits for more to arrive, so a single
            # pending command is never delayed hoping others show up) and
            # running them as one batch collapses N round trips into one -
            # see TelnetPropertyClient.batch's own docstring for how.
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
            # solo with their own drain. Everything else (every flavor of
            # set()) is batchable.
            solo_items: list[_Command] = []
            batch_items: list[_Command] = []
            for item in items:
                (solo_items if item.label.startswith(("get:", "ls:")) else batch_items).append(item)

            for item in solo_items:
                self._run_one(client, item)

            if len(batch_items) > 1:
                started_at = time.perf_counter()
                try:
                    with client.batch():
                        for item in batch_items:
                            self._run_one(client, item, emit_timing=False)
                except (TelnetError, OSError) as exc:
                    # The batch's closing drain (_settle) reads from the
                    # socket too, outside _run_one's own error handling.
                    self._note_command_error("batch", exc)
                elapsed = time.perf_counter() - started_at
                for item in batch_items:
                    self.command_timed.emit(item.label, elapsed)
            else:
                for item in batch_items:
                    self._run_one(client, item)

            if stop_after or self._connection_lost:
                break

        client.close()
        if self._connection_lost:
            logger.warning("FlightGear closed the telnet connection; stopping the telnet thread")
            self.connection_lost.emit()
        self.disconnected.emit()

    def _note_command_error(self, label: str, exc: BaseException) -> None:
        """Reports a failed command and remembers a lost connection, so
        the worker loop stops after the current burst."""
        self.error.emit(f"Autopilot command '{label}' failed: {exc}")
        if is_connection_lost(exc):
            self._connection_lost = True

    def _run_one(self, client: TelnetPropertyClient, item: "_Command", emit_timing: bool = True) -> None:
        """Runs one already-dequeued command and emits property_result -
        factored out of _run so a batched burst (see _run's own comment)
        and a lone command share the exact same execution/error handling,
        differing only in whether command_timed fires per-command (a lone
        command's own real round trip) or once for the whole batch it was
        part of (emit_timing=False - _run emits that shared number itself,
        once, after the batch finishes).

        A rejected value (ValueError), such as an unsafe telnet string
        from telnet_client's control-character guard or an invalid
        placed-object slot, fails only that one command: it is reported
        like any other failed command and never reaches the worker loop,
        so later commands keep running."""
        if self._connection_lost:
            return  # the connection is gone: the rest of this burst is dropped
        started_at = time.perf_counter()
        try:
            result = item.fn(client)
            self.property_result.emit(item.label, result)
        except (TelnetError, OSError, ValueError) as exc:
            self._note_command_error(item.label, exc)
            return
        # Real round-trip time for this exact command - deliberately
        # measured here (wrapping the actual socket call) rather than
        # estimated, so it reflects whatever really happened: network,
        # FlightGear's own processing, and any fixed waits of our own
        # (e.g. set()'s drain in telnet_client.py) all show up in this
        # number.
        if emit_timing:
            self.command_timed.emit(item.label, time.perf_counter() - started_at)
