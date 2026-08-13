# Baseline Requirements — In-Scope Algorithmic Components

**Status: reverse-documented.** These requirements were written by reading
existing, already-implemented code (see `PSAC.md` §7 OI-7) — the normal
requirements-first order (write requirement → design → code → verify) was
not followed for this baseline, because the code predates this process. This
is disclosed here rather than hidden. New in-scope work is expected to
reverse this order: requirement written first, `CODING_STANDARD.md` §1's
traceability tag added when the implementing function is written, entry
added to `TRACEABILITY.md` at the same time.

ID scheme: `REQ-IF` (interface contract), `REQ-TLM` (telemetry
interpretation), `REQ-NAV` (navigation math), `REQ-AP` (autopilot command
logic), `REQ-EM` (emitter range/AOA math and airborne emitter live control).

**REQ-EM-* is written requirements-first** (session 12), unlike the
baseline above — the implementing function (`fgcore/mapping/emitters.py`)
did not exist yet when these were written. This is the pattern
`CODING_STANDARD.md` §1 expects going forward.

---

## Interface contract — `fgcore/protocol/telemetry_protocol.xml`

**REQ-IF-010**: The system shall define an external telemetry interface
consisting of exactly 15 fields, in the fixed order: `sim_time_sec`,
`latitude_deg`, `longitude_deg`, `altitude_ft`, `altitude_agl_ft`,
`airspeed_kt`, `groundspeed_kt`, `vertical_speed_fps`, `heading_deg`,
`pitch_deg`, `roll_deg`, `throttle`, `rpm`, `fuel_lbs`, `on_ground`.

**REQ-IF-020**: Each field shall carry an explicit type: `double` for all
fields except `on_ground`, which is `int` (0 or 1).

**REQ-IF-030**: The field order declared in this interface and the field
order consumed by the telemetry parser (`fgcore/models/telemetry.py::FIELD_ORDER`)
shall be kept identical — position is the only thing that ties a
transmitted value to its meaning (the wire format carries no field names).

## Telemetry interpretation — `fgcore/models/telemetry.py`

**REQ-TLM-010**: The system shall parse an inbound telemetry line as
comma-separated values matching `FIELD_ORDER` (REQ-IF-010) positionally.

**REQ-TLM-020**: The system shall reject (raise `ValueError`) any inbound
telemetry line whose field count does not equal the expected 15.

**REQ-TLM-030**: All fields shall be parsed as `float`, except `on_ground`,
which shall be parsed as an integer 0/1 and converted to `bool`.

**REQ-TLM-040**: The system shall compute a derived coordinated-turn radius
from `roll_deg` and `airspeed_kt`, using the standard formula
`R = V^2 / (g * tan(bank))`, where `g = 32.174 ft/s^2` and airspeed is
converted from knots to feet/second via a factor of `1.68781`.

**REQ-TLM-050**: When the absolute bank angle is below `1.0` degree, turn
radius shall be reported as undefined (`None`) rather than a
near-infinite/unstable value, since `tan(bank)` approaches zero in that
range.

**REQ-TLM-060**: Turn radius shall be computed from the magnitude of bank
angle only; it does not indicate turn direction (left/right).

## Navigation math — `fgcore/mapping/geo.py`

**REQ-NAV-010**: The system shall compute the initial great-circle bearing
from one geodetic point to another, using the standard spherical bearing
formula, normalized to the range 0–360 degrees where 0 is true north.

**REQ-NAV-020**: The system shall compute great-circle distance between two
geodetic points in kilometers, using the haversine formula with Earth
radius `6371.0 km`.

**REQ-NAV-030** *(written requirements-first, session 12, same as REQ-EM-*
below)*: The system shall compute a destination point given a starting
geodetic point, an initial bearing (degrees), and a great-circle distance
(kilometers), using the standard direct spherical geodetic formula (the
complement of REQ-NAV-010/REQ-NAV-020's inverse-problem formulas) and the
same Earth radius as REQ-NAV-020.

## Autopilot command logic — `fgcore/autopilot/controller.py`

**REQ-AP-010**: The system shall support engaging exactly one mode per
autopilot axis (heading, altitude, speed) by writing a mode value to that
axis's lock property, optionally preceded by writing a numeric target value
to a target property when the selected mode has one.

**REQ-AP-020**: The system shall support setting the heading bug value
independently of engaging any heading lock, so that aircraft running their
own autopilot overlay (e.g. the Bendix/King KAP 140) are not forced into the
generic FlightGear autopilot's heading-lock state, which has been observed
to conflict with an overlay's own control-surface commands.

**REQ-AP-030**: The system shall support coupling the generic autopilot to a
tuned ILS approach by simultaneously engaging NAV1 CDI Course (lateral) and
NAV1 Glideslope (vertical) lock modes, and disengaging both by clearing the
corresponding lock properties.

**REQ-AP-031** *(cross-boundary — see `TRACEABILITY.md` coverage note)*: The
system shall automatically disengage ILS approach coupling once radio
altitude drops below a decision height of 200 ft AGL, to prevent flying the
glideslope into the runway on aircraft with no flare/autoland logic of their
own. (The disengage *trigger* — watching telemetry and calling back into
REQ-AP-030's toggle — is implemented in `fgcore/gui/main_window.py`, which is
out of scope per `PSAC.md` §1.2; only the toggle itself, REQ-AP-030, is
in-scope code.)

**REQ-AP-040**: The system shall provide a KAP 140 panel activation sequence
that transitions the panel from standby (state 5) to active (state 6) by
writing the current simulation time to the panel's AP button property and
waiting past a debounce window longer than the panel's own 0.25-second
debounce, before any KAP 140 mode-engage command is issued.

**REQ-AP-041**: If the connected aircraft has no KAP 140 (the relevant
property read fails), the activation sequence shall be treated as a no-op
rather than an error.

**REQ-AP-050**: The system shall provide a KAP 140 heading-engage action
that sets the heading bug, performs the activation sequence (REQ-AP-040),
resets the FROM-heading and heading-timer properties, and sets lateral mode
to HDG (mode value 2).

**REQ-AP-060**: The system shall provide a KAP 140 altitude-engage action
that sets the target altitude, performs the activation sequence
(REQ-AP-040), and sets vertical mode to ALT (mode value 2).

**REQ-AP-070**: The system shall provide a pass-through command interface to
FlightGear's Route Manager accepting its native command syntax
(`@clear`, `@pop`, `@deleteN`, `@insertN:wp`, or a bare waypoint to append),
without independently validating or interpreting that syntax.

**REQ-AP-080**: The system shall support activating/deactivating the Route
Manager via a boolean write to its `active` property.

## Emitter range/AOA math — `fgcore/mapping/emitters.py`

**REQ-EM-010**: The system shall compute the range from the main
(user-controlled) aircraft to an emitter as the great-circle distance
between them in kilometers, using the existing `haversine_distance_km`
(REQ-NAV-020) — no new distance formula.

**REQ-EM-020**: The system shall compute the Angle of Arrival (AOA) of an
emitter relative to the main aircraft as the initial great-circle bearing
from the aircraft to the emitter (via `initial_bearing_deg`, REQ-NAV-010),
expressed relative to the aircraft's own heading and normalized to the
range −180 to +180 degrees, where 0 is directly ahead, positive is to the
right (clockwise), and negative is to the left (counter-clockwise) — the
same convention already used for Navigation panel heading error in
`fgcore/gui/main_window.py::_on_sample`, applied here to emitters instead
of a route target.

**REQ-EM-030**: The system shall compute range and AOA for every marker
whose kind is one of the four emitter kinds (`MarkerKind.EMITTER_STATIC`,
`EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP` — see
`fgcore/mapping/models.py`), and shall not attempt this computation for any
other marker kind (waypoints, destinations, airports are not emitters and
have no range/AOA meaning in this context).

**REQ-EM-040**: Range and AOA shall be computed fresh from the aircraft's
current position and heading each time it's requested (not cached from a
prior position), since both the aircraft and — for `EMITTER_AIRBORNE` in
particular — the emitter itself may be moving.

**REQ-EM-050**: The system shall compute an airborne emitter's advanced
position given its current lat/lon, heading, ground speed (kt), and
elapsed time (seconds), via REQ-NAV-030's destination-point formula with
distance = speed_kt × 1.852 (km/h per kt) × elapsed_sec / 3600.

**REQ-EM-060**: The system shall advance an airborne emitter one tick
along a list of waypoints by: computing the initial bearing (REQ-NAV-010)
from its current position to the current target waypoint; dead-reckoning
one step along that bearing (REQ-EM-050); and, once within a configurable
arrival threshold (great-circle distance, REQ-NAV-020) of the target
waypoint, advancing to the next waypoint in the list. If the route is
configured to repeat, advancing past the last waypoint shall wrap to the
first; if not, the emitter shall hold at the last waypoint and the advance
function shall report that the final waypoint has been reached. An empty
waypoint list shall be a no-op (position unchanged).

**REQ-EM-070**: The system shall generate a set of waypoints approximating
a circle of a given radius (km) around a given center point, evenly spaced
by bearing, for use as an airborne emitter route (REQ-EM-060) - i.e. a
"circle" flight pattern is represented purely as generated waypoints, not
a separate flight mode.

**REQ-EM-080**: The system shall generate a set of waypoints approximating
a racetrack pattern (two straight legs of a given length, joined by two
semicircular turns of a given radius, at a given center point and
orientation) around a given center point, for use as an airborne emitter
route (REQ-EM-060).

**REQ-EM-090**: The system shall generate a set of waypoints approximating
a figure-eight pattern (two tangent circular loops of a given radius,
traced in opposite rotational directions so the flown path crosses through
their shared point) around a given center point and orientation, for use
as an airborne emitter route (REQ-EM-060).

Note on REQ-EM-070/080/090: all three are approximations built from
straight-line dead reckoning between generated waypoints (REQ-EM-060/050),
the same as every other route in this app - not continuous-arc flight.
Waypoint density controls how smooth the flown path reads; this is a
disclosed design choice, not an unstated limitation.

## Airborne emitter live control — `fgcore/autopilot/controller.py` (Python side) + `fgcore/protocol/flightcore_emitters.nas` (FlightGear side)

Mirrors the existing autopilot command-logic pattern (REQ-AP-*): named
property-path constants, telnet `set()` calls, no independent validation
of what FlightGear does with the value. The FlightGear-side half
(`flightcore_emitters.nas`) is not Python and not itself in the DO-178C
sense "code" in the same way — it's a requirements-bearing configuration/
control script, the same category as `telemetry_protocol.xml`
(REQ-IF-010..030). It has **not been tested against a live FlightGear
session** (no live session available while writing it) — see
`TRACEABILITY.md`'s coverage note on this, same disclosure pattern already
used for the KAP 140 sequence (REQ-AP-040..060) and ILS coupling
(REQ-AP-030) in the session-11 baseline.

**REQ-EM-100**: The system shall provide up to 8 pre-allocated "airborne
emitter slots", each independently identified by a slot index 0–7.

**REQ-EM-110**: The system shall support writing a slot's active state,
latitude, longitude, altitude, and true heading via telnet `set()` calls
against a fixed, named property path per slot
(`/ai/models/flightcore-emitter[N]/...`), mirroring the property-writing
pattern already used for autopilot commands (REQ-AP-010).

**REQ-EM-120**: The FlightGear-side script shall create, at FlightGear
startup, one `/models/model[n]` entry per slot whose position/orientation
property-pointers reference that slot's own `/ai/models/flightcore-emitter[N]`
properties exclusively — no other FlightGear subsystem shall write to
those properties, so that external telnet writes are the sole authority
over the model's position (the same "self-owned property" technique
FlightGear's own `Nasal/tanker.nas` uses for its refueling tankers, per
session 12's FlightGear add-on/Nasal research). Creating the entry shall
also trigger FlightGear's model manager to actually instantiate it into
the 3D scene (a create-then-remove of a `load` child node on the model
entry, mirroring `Nasal/tanker.nas`'s own equivalent step exactly) — real
bug found live session 13: setting the `path`/`*-deg-prop` properties
alone does not trigger instantiation on its own; the model entry existed
correctly in the property tree the whole time (confirmed via telnet
readback) but nothing was ever rendered until this trigger was added.

**REQ-EM-130**: The FlightGear-side script shall load automatically on
every FlightGear startup, for any aircraft, without modifying `$FG_ROOT`
or any aircraft file — achieved by placing the script in `$FG_HOME/Nasal/`,
which FlightGear's own core engine (`Nasal/globals.nas`) loads
unconditionally at startup. This requires a one-time install step (copying
the script into the user's `$FG_HOME/Nasal/` directory), not a launch flag.

---

## Known coverage gaps in this baseline

- REQ-AP-031 spans the scope boundary (§ above) — flagged, not silently
  merged into REQ-AP-030.
- Property-path constants in `controller.py` for Route Manager waypoint
  table entries (`ROUTE_MANAGER_ROUTE_WP_PATH_FMT`) are explicitly marked
  unconfirmed against live FlightGear in the source comments — no
  requirement is written for the waypoint table's full contents here
  because the underlying behavior itself isn't confirmed yet. Add a
  requirement once confirmed live, not before.
- ~~REQ-EM-100..130 (airborne emitter live control) are, like the KAP 140
  sequence before them, written and implemented but not yet confirmed
  against a live FlightGear session~~ **Resolved 2026-08-05, same session**:
  live-verified against real FlightGear 2024.1.3 - script auto-loaded from
  `$FG_HOME/Nasal/` with no launch flag, all 8 slots created, all 8 linked
  `/models/model[n]` entries confirmed correctly pointed at their own slot,
  writes stick and hold steady. See `TRACEABILITY.md`'s REQ-EM-110/120/130
  rows for the exact evidence. Not yet confirmed: actual visual rendering
  of the model in FlightGear's 3D view (this test only confirmed the
  property tree/model-linking layer over telnet, not a screenshot) - worth
  a quick visual check next time FlightGear is open with the aircraft near
  a live emitter's coordinates.
