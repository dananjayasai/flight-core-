# FlightCore - Progress Log

Running log of what's been built, fixed, and found during development.
Newest entries at the top. Kept up to date automatically as work happens -
you shouldn't need to ask for this to be updated. (Named "FlightGear Live
Link" through session 9; renamed to FlightCore in session 10.)

---

## 2026-08-05 (session 12, increment 6) - Emitters table shows full state; purged 120 stale legacy airport markers from the real database

- **Emitters table extended**: `EmittersPanel`'s table gained Lat, Lon,
  Altitude, Heading, and Speed columns (was just Type/Name/Range/AOA) -
  "track everything about it" per the user's ask. Lat/Lon come straight
  from the marker (always available); Altitude/Heading/Speed only exist
  for airborne emitters with live state registered
  (`MainWindow._airborne_emitter_state`) - shown as `--` otherwise (Static/
  Marine/Ship, or an airborne emitter that hasn't been edited yet).
  `refresh()` takes an optional `airborne_state` dict now;
  `main_window.py`'s `_on_sample` passes `self._airborne_emitter_state`
  through.
- **Found and fixed real stale data while testing this**: the real
  `flightgear_logs.sqlite3` still had all 120 `AIRPORT`-kind markers left
  over from *before* this session's changes (`Load FG Airports` used to
  bulk-load them; that button was removed in increment 1, but the already-
  persisted rows were never purged). They'd have kept rendering on the map
  even though there's no more UI to load or manage them - contradicting
  `HOW_TO_USE.md`'s own updated claim that the map only ever shows
  user-added points now. Purged all 120 directly against the real
  database (same category of cleanup as session 9's original stale-marker
  purge, just for a different removed feature). Real marker count
  confirmed 0 afterward.
- Also cleaned up two `__verify_gui_test_*` markers that had leaked into
  the real database from earlier debugging runs of the offscreen
  verification script that crashed before reaching their own cleanup code
  - a reminder that test scripts touching the real DB need to actually
  finish for their cleanup to run; added a one-off check-and-purge pass
  rather than assuming every prior run cleaned up after itself.
- **Verified**: offscreen test extended to confirm the new columns
  populate correctly for a registered airborne emitter (altitude/heading/
  speed show the real edited values, not placeholders) and re-run
  end-to-end against the now-clean real database. Byte-compiled cleanly.

---

## 2026-08-05 (session 12, increment 5) - Live-verified the airborne emitter script against real FlightGear

Immediately following increment 4, the user pointed at the real FlightGear
install (`G:\Flight gear`) and asked whether source/data access was needed
and offered to let this actually be tested live. It was - real
verification, not just review, closing out increment 4's biggest open item
same session:

- Installed `flightcore_emitters.nas` into the real `$FG_HOME`
  (`C:\Users\...\AppData\Roaming\flightgear.org\Nasal\` - confirmed to
  exist and match the location predicted from the session-3 fgfs.log path
  already on record in `NOTES.md`).
- Launched real FlightGear via the existing `scripts\Launch-FlightGear-India.ps1`
  (backgrounded; confirmed the `fgfs` process genuinely running, not just
  the launcher script exiting).
- Connected directly over telnet (bypassing the GUI, using
  `fgcore.network.telnet_client.TelnetPropertyClient` from a one-off
  script) and confirmed, against the real running sim:
  - All 8 `/ai/models/flightcore-emitter[N]` slots exist (script loaded
    and ran correctly, no launch flag needed).
  - Writing lat/lon/altitude/heading to slot 0 over telnet sticks exactly,
    and holds steady 2 seconds later - nothing else in FlightGear
    overwrites it (the core "self-owned property" claim, confirmed for
    real rather than just by analogy to `tanker.nas`).
  - All 8 `/models/model[n]` entries are correctly linked to their own
    slot's position properties (`latitude-deg-prop` etc. point at the
    right path for every slot).
- `certification/TRACEABILITY.md`'s REQ-EM-110/120/130 rows, `PSAC.md`
  section 1.1's `flightcore_emitters.nas` entry, and
  `BASELINE_REQUIREMENTS.md`'s coverage-gaps note all updated from "Not
  Yet Verified" to verified with the actual evidence, dated - this is a
  correction to real status, not just paperwork.
- **Two real, reusable findings written up in `NOTES.md`** while debugging
  the verification script itself (not app bugs, but genuine gotchas worth
  remembering):
  - `telnet_client.py`'s `set()` 150ms drain can still be too short when
    several `set()` calls fire back-to-back under real FlightGear load
    (reproduced right after launch, TerraSync/weather still initializing)
    - a `get()` immediately after can read a stray reply from an earlier
      `set()` instead of its own answer. Not fixed in the shipped client
      this session; flagged for whoever next writes code that fires
      several rapid `set()`s.
  - SimGear property paths: index `[0]` of a repeated node is optional in
    `getPath()`'s output (`name` and `name[0]` are the same node) - a
    naive string-equality check against the literal `[0]` form looks like
    a missing/broken link when it isn't.
- **Not yet confirmed**: actual visual rendering of the model in
  FlightGear's 3D view - this pass verified the property-tree/model-link
  layer over telnet only, not a screenshot. Worth a quick look next time
  the aircraft is flown near a live emitter's coordinates.

---

## 2026-08-05 (session 12, increment 4) - Airborne emitter live control: Nasal companion script + dead-reckoning + edit dialog

The piece deferred at the end of every prior increment this session: making
`EMITTER_AIRBORNE` actually move in FlightGear instead of being a plain map
marker like the other three emitter kinds - "the airborne should be
controlled by the user" via lat/long/altitude/speed.

**Research first** (background agent, grounded in FlightGear's own shipped
data at `G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1`, not
guessed): confirmed `Nasal/globals.nas` unconditionally loads and runs
every `.nas` file under `$FG_HOME/Nasal/` on every FlightGear startup, for
any aircraft, with **no launch flag and no FG_ROOT/aircraft modification**
- the per-user analog of how FlightGear's own `Nasal/tanker.nas` gets
loaded from `$FG_ROOT/Nasal/`. Read `tanker.nas` directly afterward to
confirm the exact self-owned-property technique syntax (`getChild("model",
i, 1)`, `.getNode("latitude-deg-prop", 1).setValue(latNode.getPath())`,
etc.) rather than paraphrase it, then searched FlightGear's own `Models/`
tree for a small, dependency-free model to use -
`Models/Maritime/Misc/MarkerBuoy.xml` (13-line XML, just a `<path>` and a
range animation, no external property dependencies that could silently
break rendering).

DO-178C requirements written first (REQ-NAV-030, REQ-EM-050,
REQ-EM-100..130 in `certification/requirements/BASELINE_REQUIREMENTS.md`,
rows added to `TRACEABILITY.md`, `PSAC.md` section 1.1 updated) - same
discipline as increment 3's emitters.py.

- **`fgcore/mapping/geo.py`**: new `destination_point_deg` (REQ-NAV-030) -
  the direct geodetic problem (given start point/bearing/distance, find
  the destination), complementing the existing inverse-problem functions.
- **`fgcore/mapping/emitters.py`**: new `advance_airborne_position`
  (REQ-EM-050) - dead-reckons a position forward by elapsed time at a
  constant heading/speed, built on `destination_point_deg`.
- **`fgcore/protocol/flightcore_emitters.nas`** (new): pre-allocates 8
  slots at FlightGear startup, each a `/models/model[n]` entry pointed at
  its own `/ai/models/flightcore-emitter[N]/...` properties (REQ-EM-100..120)
  - external telnet writes to those are the only thing that ever moves the
  model. **Not yet verified against a live FlightGear session** (REQ-EM-130)
  - disclosed explicitly in both `BASELINE_REQUIREMENTS.md` and
  `TRACEABILITY.md`, same pattern as the session-11 KAP 140 sequence.
- **`fgcore/autopilot/controller.py`**: `AIRBORNE_EMITTER_SLOT_COUNT` (8),
  `set_airborne_emitter_position`/`clear_airborne_emitter` - same
  named-constant-property-path-plus-`_submit` pattern as every other
  controller method.
- **Settings + one-time install flow**: new `app_settings` table
  (`fgcore/flightlog/database.py`) and `fgcore/settings_store.py`
  (`AppSettingsStore`, same pattern as `MapBackgroundStore`) persist
  FlightGear's `$FG_HOME` path - defaults to the Windows convention
  (`%APPDATA%\flightgear.org`, already confirmed accurate via the fgfs.log
  path cited in `progress/NOTES.md`'s session-3 root-cause writeup) but is
  always user-editable via Browse, since installs vary machine to machine
  - this is exactly the path-configurability question raised earlier this
  session, now actually needed. `EmittersPanel` gained the FG_HOME field +
  "Install Emitter Control Script" button, which copies the `.nas` file
  into `<FG_HOME>\Nasal\`.
- **Live control UI**: double-clicking an Airborne Emitter row in the
  Emitters table opens a Lat/Lon/Altitude/Heading/Speed dialog. Also added
  `MarkerStore.update_position`/`database.update_marker` (previously
  markers could only be added/removed, never moved). `MainWindow` tracks
  per-emitter live state (`_airborne_emitter_state`, slot/position/heading/
  speed - not persisted in `MapMarker`, disclosed as a known v1 limitation)
  and a new 1 Hz `_airborne_emitter_timer` dead-reckons any emitter with
  speed > 0 forward each tick, updating both the marker store (so the map
  glyph moves) and pushing the new position over telnet while connected.
  Slots wrap past 8 concurrent live airborne emitters - a known,
  documented cap, not a silent bug.
- **Verified**: known-value and round-trip checks for
  `destination_point_deg` (against `initial_bearing_deg`/
  `haversine_distance_km`, the existing inverse-problem functions) and
  `advance_airborne_position`; `AppSettingsStore` persist/restore round
  trip (restores the real original value afterward); and a full
  register-edit-tick flow through the real `MainWindow` wiring, confirming
  a dead-reckoning tick actually moves the stored position (test data
  cleaned up, same pattern as every prior increment's checks). All touched
  files byte-compiled cleanly. The Nasal script itself obviously can't be
  byte-compiled by Python - reviewed by hand against the confirmed
  `tanker.nas` syntax instead.

**Still not live-verified** (disclosed, not hidden): whether
`flightcore_emitters.nas` actually loads and moves a visible model in a
real FlightGear session - next test is exactly what
`certification/requirements/BASELINE_REQUIREMENTS.md`'s coverage-gaps
section says: install it, launch FlightGear, and check
`/ai/models/flightcore-emitter[0]/...` via the Custom Property panel.

**Still deferred**: the FlightGear launch/stop/status screen, Excel export
extension, and Phase 2 (flight patterns, offline packaging).

---

## 2026-08-05 (session 12, increment 3) - Emitters tab: live range/AOA table

Third piece of the emitters feature (increment 2 added the four `MarkerKind`
values and the right-click "Add Emitter" menu, map-only) - now the readout
side: a table showing, for every emitter added, its range and Angle of
Arrival relative to the main aircraft, updating live each telemetry sample.

Followed the DO-178C process set up in session 11 properly this time -
requirements written *before* the implementing module, not after:

- **`certification/requirements/BASELINE_REQUIREMENTS.md`** gained REQ-EM-010
  through REQ-EM-040 (range via the existing haversine formula, AOA as
  bearing-to-emitter relative to the aircraft's own heading normalized to
  -180..+180 - same convention as the Navigation panel's existing heading-
  error calc, just applied to an emitter instead of a route target;
  computed only for the four emitter kinds; always fresh, never cached).
  `certification/TRACEABILITY.md` and `PSAC.md` section 1.1's in-scope
  table updated to match (also fixed a stale `fgcore/perf/` mention in
  section 1.2 - that package was deleted in increment 1).
- **`fgcore/mapping/emitters.py`** (new, in-scope): `compute_range_km`
  (thin wrapper over `geo.py::haversine_distance_km`), `compute_aoa_deg`,
  and `compute_emitter_readings` (filters a marker list down to emitter
  kinds and computes both for each) - each function carries a `Satisfies:`
  tag per `CODING_STANDARD.md` section 1.
- **`fgcore/gui/widgets/emitters_panel.py`** (new): read-only table
  (#/Type/Name/Range (km)/AOA (deg)) - adding an emitter still only
  happens via the map's right-click menu (increment 2), this panel is
  purely the live readout, refreshed every telemetry sample.
- **`main_window.py` wiring**: new "Emitters" collapsible section on the
  Panels tab. `_refresh_markers` now also caches the emitter-kind subset
  (`_emitter_markers`) so `_on_sample` doesn't re-query the marker database
  every telemetry tick (10 Hz) just to filter it - only recomputed when
  markers actually change. `_disconnect` clears the table like the other
  live panels.
- **Verified**: known-value checks for both `compute_range_km` (1 degree of
  longitude at the equator = ~111.19 km) and `compute_aoa_deg` (emitter due
  north with heading 0 = 0 deg AOA; due east = +90 deg), plus an end-to-end
  check through the real `MainWindow` wiring - add an emitter via
  `_on_emitter_added`, confirm it lands in the `_emitter_markers` cache,
  feed a synthetic `TelemetrySample` through `compute_emitter_readings`,
  confirm it reaches `EmittersPanel.refresh()` (test emitter cleaned up
  from the real database afterward, same pattern as prior increments). All
  touched files also byte-compiled cleanly.

**Still deferred**: the airborne emitter's actual Nasal-driven live control
(so far all four emitter kinds are map-only, including airborne), the
FlightGear launch/stop/status screen, Excel export extension, and Phase 2
(flight patterns, offline packaging).

---

## 2026-08-05 (session 12, increment 2) - Flight+FlightGear combined into one tab, Points-on-Map table removed, right-click add-waypoint/emitter, four emitter kinds, auto-activated routes

Immediate follow-up to increment 1, responding to two corrections/additions
from the user right after seeing that plan: (1) FlightGear and the 2D map
should share one screen, with everything else (Telemetry/Autopilot/
Navigation/Route Manager/Data Logging/Console) in a separate tab, not a
second "FlightGear" screen; (2) the "Points on Map" list/table is redundant
and should be removed outright; (3) right-click on the map should offer
"Add Waypoint Here" (with the aircraft responding on its own, not waiting
for a manual Activate click) and "Add Emitter" (static/airborne/marine/
ship, airborne user-controlled).

- **Layout**: `main_window.py`'s central widget is now a real `QTabWidget`
  with two tabs - "Flight" (a compact `_FlightGearStatusStrip` placeholder
  above the full-width `MapPanel`, no more side-by-side split) and "Panels"
  (the collapsible-section column, now full tab width instead of squeezed
  into a 380-520px `QSplitter` pane). Replaces the button-pair/
  `QStackedWidget` switcher from increment 1's first pass - reuses the
  `QTabBar` styling `style.qss` already had (now actually in use again),
  removing the now-dead `screenSwitchButton` CSS.
- **"Points on Map" table removed entirely** from `MapPanel`: the
  `QTableWidget`, Fly To/Add to Route/Remove Selected/Clear All buttons,
  and their signals (`remove_marker_requested`, `clear_markers_requested`,
  `fly_to_requested`, `add_to_route_requested`) are gone, along with
  `MainWindow._on_remove_marker`/`_on_clear_markers`/`_on_fly_to`. Markers
  still render on the map itself (`map_view.set_markers`) - only the side
  list/management UI is gone. `MainWindow._last_position` (write-only once
  Fly To was removed) was also cleaned up as dead state.
- **Right-click replaces the toggle-button "Add Point" flow**: `MapView`
  gained `contextMenuEvent` building a `QMenu` with "Add Waypoint Here" and
  an "Add Emitter" submenu (Static/Airborne/Marine/Ship), emitting
  `waypoint_context_requested(lat, lon)` / `emitter_context_requested(lat,
  lon, MarkerKind)`. The old toggle-button-then-click machinery
  (`arm_add_point`, `point_clicked`, the click-vs-drag manhattan-distance
  threshold, the `_add_point_btn` toolbar button) was removed entirely
  rather than kept alongside it - two ways to do the same thing was more
  clutter than the earlier version was trying to reduce.
- **"The flight should respond on its own"**: `MainWindow._on_point_added`
  (now specifically the right-click "Add Waypoint Here" handler) appends
  the waypoint to the route as before, but now also calls
  `AutopilotController.set_route_active(True)` immediately - no separate
  manual "Activate Route" click needed. `RouteManagerPanel` gained
  `set_route_active_ui(bool)` (mirrors the existing
  `set_ils_approach_active` pattern) so the Activate button's checked state
  stays honest without re-emitting `activate_requested` and causing a
  double-activate. The added waypoint is also set as the active Navigation
  target, so bearing/distance/ETA track it live.
- **Four emitter kinds**: `MarkerKind` gained `EMITTER_STATIC`,
  `EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP` (replacing the
  previous generic `SHIP`/`BOAT`/`EMITTER` - this app has no prior real
  marker data to migrate, per session 11's fresh git baseline) plus an
  `is_emitter` property. `map_view.py`'s marker color table and
  `_draw_marker_glyph` updated for all four (airborne gets a new distinct
  diamond/chevron glyph). `MainWindow._on_emitter_added` stores whichever
  kind was chosen as a marker - all four are map-only for now; airborne's
  live FlightGear presence (the Nasal-driven control from increment 1's
  plan) is still the next piece, not built this round.
- **Verified**: offscreen construction test rewritten for the new
  structure - confirms the Flight/Panels tab pair, that the old Add Point
  button/table/machinery are fully gone, `MarkerKind`'s four emitter kinds
  and `is_emitter`, and exercises `_on_point_added`/`_on_emitter_added`
  directly against the real `flightgear_logs.sqlite3` (test markers/target
  cleaned up immediately after each check). All touched files also
  byte-compiled cleanly, and a final grep swept for any leftover references
  to everything removed this round (none found).

**Still deferred, unchanged from increment 1**: the Emitters tab itself
(range/AOA table), the airborne emitter's actual Nasal-driven live control,
the FlightGear launch/stop/status screen, Excel export extension, and Phase
2 (flight patterns, offline packaging).

---

## 2026-08-05 (session 12, increment 1) - Two-screen GUI overhaul: collapsible sidebar, map click-to-add-point, Route Manager airport picker, Performance tab removed

Responding to a large combined ask: two-screen layout (Map + FlightGear),
collapsible panels replacing the 5-tab layout, remove the Performance tab,
move preloaded airports out of the map into Route Manager, click-to-add
custom map points the aircraft can actually fly to, zoom buttons/lock/
fullscreen for the map, plus a much bigger set of asks (emitters, an
FlightGear launcher, custom flight patterns, offline packaging) that were
explicitly scoped into later increments/phases after research - see the
plan context below and "Deferred" note at the end of this entry.

Before implementing, three research passes (spawned as background agents)
grounded what's actually possible/what exists today:
- **GUI architecture**: confirmed the pre-existing structure was a 5-tab
  `QTabWidget` with Telemetry+Autopilot+Navigation stacked in one
  scrollable side panel; no dock widgets or collapsible sections existed
  anywhere; the map had wheel-only zoom, no fullscreen, no click-to-add-
  point; "Add to Route" from the marker table already worked end-to-end
  through `AutopilotController.route_manager_input()`, which already
  accepts `lon,lat@altitude` waypoints - confirmed this was the mechanism
  to reuse for custom points rather than building new flight-following logic.
- **FlightGear AI control** (for a later "emitters" feature): stock
  AI-scenario aircraft are start-up-configured only, no live-steering
  property interface; a real alternative exists via FlightGear's own
  tanker Nasal script (`Nasal/tanker.nas`) pattern - deferred to a later
  increment, not built this pass.
- **Offline packaging**: `.venv` is 895MB with unrelated packages beyond
  `requirements.txt`; PyInstaller packaging is doc-only, never built -
  deferred to Phase 2.

User locked in three architecture decisions before implementation: FlightGear
launches as a subprocess with its own native window (no window embedding -
no supporting evidence it's even possible); the airborne emitter will get
real Nasal-driven live control when built (not a placeholder); the two-
screen layout is Map (collapsible side panels) + FlightGear, not a slim tab
strip.

**What was actually built this increment:**

- **`fgcore/gui/widgets/collapsible_section.py`** (new) - a reusable
  `CollapsibleSection` widget (QToolButton header + hideable body), since
  Qt has no built-in for this. Styled in `style.qss`
  (`collapsibleSectionHeader`).
- **Two-screen top-level layout**: `main_window.py`'s central widget is now
  a `QStackedWidget` with two pages (Map, FlightGear) switched by a pair of
  checkable buttons (`screenSwitchButton` style, `QButtonGroup`-exclusive),
  with the connection bar pinned above both screens since connect/
  disconnect status matters regardless of which screen is showing. The
  FlightGear screen is a placeholder this increment (`_FlightGearScreenPlaceholder`)
  - real launch/stop/status controls are a separate, larger follow-up (see
  Deferred below) - kept honest rather than half-wiring it.
- **Map screen sidebar**: Telemetry/Autopilot/Navigation/Route
  Manager/Data Logging/Console are now `CollapsibleSection`-wrapped
  entries in one scrollable column (Telemetry/Autopilot/Navigation start
  expanded, the rest start collapsed) instead of a mix of one side panel
  plus separate tabs - existing panel widgets themselves weren't rewritten,
  just re-homed.
- **Map zoom/lock/fullscreen** (`map_view.py`/`map_panel.py`): `MapView`
  gained a shared `zoom_by(factor)` (wheelEvent now calls the same scale-
  clamping logic as the new +/- buttons instead of duplicating it),
  `set_locked(bool)` (disables wheel-zoom and drag-pan while active -
  "Lock Map" toggle - deliberate actions like the +/- buttons/Reset
  View/Center on Aircraft still work), and a fullscreen toggle
  (`MapPanel._enter_fullscreen`/`_exit_fullscreen` reparents just
  `map_view` + its toolbar into a frameless top-level window and back,
  not the whole app - Esc or the button exits, via a new
  `MapView.escape_pressed` signal).
- **Click-to-add-point, and "the flight should take that path"**:
  `MapView` gained a `point_clicked` signal, armed by a new "Add Point"
  toggle button (a plain click vs. a drag is told apart by a small
  manhattan-distance threshold between press and release). `MapPanel`
  prompts for a name and emits `point_added_requested(lat, lon, name)` -
  `MainWindow._on_point_added` stores it as a `MarkerKind.WAYPOINT` marker
  and calls the *existing* `_on_add_marker_to_route` logic (no new flight-
  following code needed - Route Manager's already-functional "Activate
  Route" button flies the resulting path).
- **Route Manager absorbs airports**: `RouteManagerPanel` gained a search-
  as-you-type airport picker (`QLineEdit` + `QCompleter`, `Qt.MatchContains`,
  backed by the existing bundled 120-airport India list) with "Add to
  Route"/"Set as Destination" buttons, reusing the panel's existing
  `waypoint_command_requested`/`destination_set_requested` signals - no new
  signals needed for this part. `MapPanel`'s "Load FG Airports" button, the
  `load_airports_requested` signal, and `MainWindow._on_load_airports` were
  removed entirely; the map's marker table is now scoped to user-added
  points and (future) emitters, with a hint label saying so.
- **Performance tab removed**: `fgcore/gui/widgets/performance_panel.py`
  and the entire `fgcore/perf/` package (`process_metrics.py`, `stats.py`)
  deleted - nothing else referenced them. Cleaned up every call site in
  `main_window.py`: `_perf_refresh_timer`, the `command_timed` connection,
  `FG_PERF_PATHS` (removed from `autopilot/controller.py` entirely, both
  the constant and the frame-rate/frame-latency property-path constants it
  bundled - nothing else used them), `record_telemetry_arrival()`/
  `clear_fg_perf()` call sites, `_on_perf_refresh_tick`, `_process_metrics`,
  and the tab registration itself.
- **Verified**: an offscreen construction test (`QT_QPA_PLATFORM=offscreen`,
  matching prior sessions' pattern) confirmed the two-screen stack builds
  with both pages, the new map controls exist and behave correctly
  (`zoom_by` changes scale and is a no-op while locked, `arm_add_point`
  arms correctly), the Route Manager airport picker loads all 120 bundled
  airports, the Performance tab and every piece of its wiring is fully
  gone from `MainWindow`, `CollapsibleSection` expand/collapse works, and
  `_on_point_added` correctly writes a new marker to the real
  `flightgear_logs.sqlite3` (test marker removed again immediately after
  to leave real data untouched). All touched files also byte-compiled
  cleanly (`py_compile`).

**Deferred to later increments/phases** (named explicitly per the plan, not
dropped): emitters (static/marine/ship/airborne, the airborne one needing a
real companion Nasal script) + a new Emitters tab with range/AOA; the
FlightGear launch/stop/status screen (subprocess-based, own window - real
window embedding was ruled out, no supporting evidence it's possible); Excel
export extended to markers/emitters/routes. Phase 2 (separate from this
overhaul): custom flight patterns (figure-8/race track/circle) and offline
PyInstaller packaging.

---

## 2026-08-05 (session 11) - DO-178C Level C foundation + repo placed under git for the first time

Responding to: "we have to apply do 178 and its a level c probably so" -
real certification track, not a discipline exercise. Before writing
anything, surfaced a hard technical fact that reshaped scope: Python/
PySide6/Windows is not a certifiable airborne execution environment (no
RTOS, CPython/Qt were never developed under a DO-178C process) - asked the
user directly how FlightCore relates to the certified system. Confirmed:
**FlightCore is ground-side prototyping/simulation tooling** - the
DO-178C-governed deliverable is the algorithmic content inside it, captured
as design/requirements artifacts for a future qualified reimplementation
(C/Ada on a real RTOS), not the Python app itself.

- **New `certification/` directory**, scoped (per PSAC §1.1) to four
  in-scope algorithmic components - the actual "requirements-bearing" logic
  as opposed to GUI/persistence plumbing:
  - `fgcore/autopilot/controller.py` (autopilot axis-mode + KAP 140 engage
    logic)
  - `fgcore/mapping/geo.py` (great-circle bearing/distance)
  - `fgcore/models/telemetry.py` (telemetry model + turn-radius derivation)
  - `fgcore/protocol/telemetry_protocol.xml` (the 15-field telemetry
    interface contract)
- **`certification/PSAC.md`** - Plan for Software Aspects of Certification,
  Level C. States the ground-tooling scope up front; states Level C as a
  *working assumption per stakeholder direction*, explicitly flagged as
  pending a real Functional Hazard Assessment/PSSA (a systems-safety
  deliverable this software plan can't produce itself); names SDP/SVP/
  SCMP/SQAP as not-yet-written companion plans rather than implying they
  exist; carries an open-items register (7 items: DAL unconfirmed, no
  qualified target chosen, no authority engagement, no independent SQA,
  companion plans missing, no verification infra, baseline requirements
  reverse-documented).
- **`certification/CODING_STANDARD.md`** - rules for the four in-scope
  modules only (existing code not retrofitted this pass, per earlier scope
  decision): mandatory `Satisfies: REQ-...` traceability tags, full type
  hints, no `eval`/`exec`/dynamic dispatch, no global mutable state, no
  reliance on non-deterministic ordering, exceptions reserved for real I/O
  failure (not in-band computation results), bounded function size, named
  constants with sourced comments, external property paths kept as named
  constants (both of the last two patterns already present in the existing
  code - documented as the standard to continue, not a change).
- **`certification/requirements/BASELINE_REQUIREMENTS.md`** - 20
  requirements (REQ-IF/REQ-TLM/REQ-NAV/REQ-AP) reverse-documented from the
  four in-scope modules' actual current behavior, explicitly labeled as
  reverse-documented (a disclosed process deviation, not requirements-first)
  - contrasted with new work going forward, which is expected to go
  requirements-first per the coding standard's tag convention. Flagged
  REQ-AP-031 (ILS decision-height auto-disengage) as a scope-boundary case:
  the requirement's trigger logic lives in `main_window.py` (out of scope),
  only the toggle it calls (REQ-AP-030) is in-scope code. Deliberately did
  *not* write a requirement for the Route Manager waypoint table's full
  contents, since the underlying behavior itself is marked unconfirmed
  against live FlightGear in the source comments already (session 8) - a
  requirement shouldn't get written for behavior nobody's confirmed exists
  as described.
- **`certification/TRACEABILITY.md`** - one row per baseline requirement
  (source function -> planned verification method -> status), all
  correctly "Not Yet Verified" since no test suite exists yet - this is a
  structure to extend, not a claim of coverage. Cross-referenced against
  this log's own "Known open items / not yet verified live" section
  (sessions 4 and 8) instead of re-investigating the same gaps separately.
- **Repo placed under git version control for the first time** (`git
  init` + one baseline commit, "Rev 0" per PSAC §6) - Configuration
  Management is one of DO-178C's five integral processes; there was no
  baseline to reference from any of the above docs without this. Existing
  `.gitignore` already anticipated git (excluded `.venv/`, `__pycache__/`,
  `*.pyc`, the runtime SQLite log) - extended it to also exclude
  `.claude/settings.local.json` (local tool-permission config, not source)
  and `.vscode/` (local editor config) before the baseline commit, so
  neither ends up in the CM baseline.
- **Explicitly not done this pass** (named as open items in the PSAC, not
  silently skipped): SDP/SVP/SCMP/SQAP, an automated test suite, statement-
  coverage tooling (Level C's structural coverage requirement), retrofitting
  requirements/tests for anything outside the four in-scope modules, formal
  DAL confirmation, any actual certification-authority engagement.

---

## 2026-08-04 (session 10) - Renamed to FlightCore, logo, India map fetched for real, automated India launcher + TerraSync

- **Renamed the app to FlightCore** (was "FlightGear Live Link"): window
  title (`main_window.py`), `main.py`'s docstring, `style.qss`'s header
  comment, and `README.md`'s title all updated.
- **Logo:** `fgcore/gui/icons/flightcore_logo.png` (512x512 master) and
  `flightcore_logo.ico` (multi-resolution - 16 through 256px - for a
  future PyInstaller `--icon=` build, not just one scaled-up size). Built
  with Pillow + numpy (both already present in the venv as transitive
  deps of matplotlib/pandas - not added to requirements.txt since nothing
  in the running app imports them, only this one-off generation script)
  at `scratchpad/make_flightcore_logo.py`: a radial teal "core glow"
  gradient, a compass-tick ring, and the same aircraft silhouette used
  elsewhere in the app, supersampled 2x and downscaled for antialiasing.
  Wired into `app.py` via `QApplication.setWindowIcon` (title bar,
  taskbar, alt-tab). Superseded and deleted the earlier plain
  aircraft-in-circle `app_icon.png` from session 9.
- **India map image fetched for real:** session 9 built
  `scripts/fetch_india_map.py` but couldn't run it (no internet in that
  sandbox). This session, general internet access turned out to be
  available (confirmed - the earlier NASA endpoint specifically was
  unreachable, but `google.com` and Esri's ArcGIS REST service both
  responded), so the script was actually run:
  `fgcore/data/india_map.jpg` (1.1MB, real Esri World Imagery satellite
  photo of India - Himalayas, coastline, Sri Lanka all visible) now
  exists and is confirmed auto-loading as the map's default background on
  startup (offscreen construction test: `_background_pixmap` loaded,
  bounds match `INDIA_BOUNDS`). The app still never fetches this itself
  at runtime - it only reads the local file.
- **Automated India launcher:** `scripts\Launch-FlightGear-India.ps1` -
  starts `fgfs.exe` already positioned at an Indian airport (VABB/Mumbai
  by default, `-Airport` param to override) with `--enable-terrasync`
  (real scenery downloads on demand as you fly, cached in
  `G:\Flight gear\TerraSync`) plus the same telemetry/telnet flags
  README.md already documented for manual entry into the FlightGear
  Launcher. Live-tested end to end: launched for real, confirmed in
  FlightGear's own log output -
  `[INFO]:terrasync  Starting automatic scenery download/synchronization
  to 'G:/Flight gear/TerraSync'` - and the aircraft (c172p) loaded and
  initialized normally with no errors from any of the added flags.
  `$FgfsPath`/`$FgRoot` are hardcoded to this machine's install paths at
  the top of the script (`G:\Flight gear\folder 1\FlightGear
  2024.1\bin\fgfs.exe` / `G:\Flight gear\FlightGear-2024.1.3-data\
  fgdata_2024_1`) - edit them if FlightGear gets reinstalled elsewhere.
  Does not pre-download all of India's scenery (would be tens of GB) -
  TerraSync fetches tiles on demand as the aircraft approaches them, same
  as it would if `--enable-terrasync` were typed into the Launcher by
  hand.
  README.md's "Launching FlightGear" section gained a subsection pointing
  at this script as the recommended path, with the manual-flags version
  kept below it for anyone who wants to add flags to their own launcher
  profile instead.
- **New docs:** `progress/INSTALL.md` (clean-machine setup, step by step -
  venv, protocol file copy, the two optional one-time internet-needing
  scripts, launching FlightGear, running FlightCore, verifying the
  install, a note on building a future `.exe` with the new `.ico`) and
  `progress/HOW_TO_USE.md` (every tab/button, what it does, and the
  known limitations worth knowing about) - requested directly, kept
  separate from `README.md` (still the technical/architecture reference)
  and `NOTES.md` (still the investigation-log/gotchas file).

---

## 2026-08-04 (session 9) - India-scoped map, live navigation readout, trail/layout fixes, offline map background

Prompted by: the map showing every major airport worldwide instead of just
India, no way to tell whether the autopilot was actually flying toward a
target, a trail that looked broken, the autopilot rows needing the
splitter dragged wider to see Apply/the live status, and a general "make
it feel more finished" polish ask - plus an explicit requirement that the
running app must work with **zero network access**, confirmed mid-session
when this sandbox turned out to have no internet at all.

- **Airports scoped to India:** `scripts/build_airport_list.py` gained an
  `--icao-prefix` filter (India's four ICAO regions are VA/VE/VI/VO - no
  geocoding needed, ICAO's own regional prefixes already encode this).
  Re-ran it against the user's local `apt.dat.gz`
  (`G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1\Airports\`) to
  regenerate `fgcore/data/major_airports.csv` with exactly 120 real Indian
  airports instead of the previous worldwide ~5,800.
  `map_view.py`'s default view bounds (`INDIA_BOUNDS`, now a public
  constant) changed from the whole world to India's real extent, so the
  map opens already framed correctly instead of zoomed out to a scale
  where every marker overlaps.
- **Purged stale markers:** the persisted marker database
  (`flightgear_logs.sqlite3`) had ~2,068 markers left over from testing
  before the India scoping existed. Removed everything not matching the
  VA/VE/VI/VO ICAO prefixes. First attempt also used a lat/lon bounding-box
  fallback for non-ICAO-named markers - dropped that after it let a
  Bagram, Afghanistan marker (`OAIX`, which geographically overlaps the
  rectangle) survive; ICAO prefix alone is authoritative since every
  airport marker this app creates is named "ICAO ..." by
  `fgcore/mapping/airports.py`. Final count: 120 kept, matching the CSV
  exactly.
  - Side note on tooling, not the app: the first purge pass called
    `MarkerStore.remove()` once per row, and each call reopens a
    connection via `database.connect()`, which re-runs the full schema
    script + migration check every time - fine for occasional UI clicks,
    but pathological for a few thousand sequential deletes (it was still
    running 20+ minutes later). Redid it as one connection + one batched
    `executemany()` DELETE, which finished instantly. Not a change to the
    app itself - `MarkerStore`'s per-call-connect pattern is left as is,
    since real usage (removing one marker at a time from the UI) never
    hits this cost.
- **Navigation panel (new):** `fgcore/gui/widgets/navigation_panel.py`,
  added to the Flight tab's side panel below Autopilot. Shows live Target
  name, Bearing to Target, Distance Remaining (nm and km), ETA, and
  Heading Error - this is the direct answer to "how do we know it's
  actually heading to the destination": bearing/distance/ETA are computed
  client-side every telemetry sample from the aircraft's real position vs.
  whatever was last targeted, not just trusted from autopilot mode state.
  Added `haversine_distance_km` to `fgcore/mapping/geo.py` alongside the
  existing `initial_bearing_deg`. A target is set by either "Fly To" (map
  marker) or setting a Route Manager destination (looked up by ICAO via
  `_lookup_airport_coords`, checking loaded markers first then the
  bundled India airport list); "Clear Target" stops tracking. Reaching
  within 1.5 km posts a one-time "Reached {target name}" status message.
- **Target line on the map:** `MapView.set_active_target`/
  `clear_active_target` draw a dashed green line + label from the aircraft
  to the current Navigation target, redrawn every sample alongside the
  existing trail - so "is it actually going the right way" is visible at
  a glance, not just in the numbers. Verified live: bearing/distance/ETA/
  heading-error all compute correctly and the line renders as expected
  (see verification note below).
- **Trail rendering fixed and optimized:** the trail itself was already
  drawing correctly (confirmed by direct observation, not just code
  reading) - the real problem was performance and a default view too
  zoomed-out to see it meaningfully. Fixes:
  - Retained history raised from 3,000 to 36,000 points (~1 hour at the
    ~10Hz telemetry rate) since storage is cheap.
  - Draw calls capped at 400 segments via decimation (evenly-spaced
    stride, always keeping the most recent point so the trail's leading
    edge never lags the aircraft icon) - previously every retained point
    was drawn individually every paintEvent, which was the map's main
    source of stutter on a long flight.
  - The decimation itself was first written as `list(raw_points)[::stride]`,
    which still copied all 36,000 points before throwing most away -
    caught in review and switched to `itertools.islice` so only the
    strided subset is ever materialized.
  - Trail now clears on disconnect, so reconnecting doesn't draw a
    straight line jump between the old and new session's positions.
- **Autopilot panel width fixed:** each axis row (Heading/Altitude/Speed)
  was one long horizontal line - label, mode dropdown, target spinbox,
  Apply, live status - which needed more width than the side panel had,
  forcing the splitter to be dragged wider just to see Apply/the status.
  Rewrote `_AxisModeRow` in `autopilot_panel.py` as two lines (mode
  dropdown on its own line, target/Apply/status below) - fits the panel's
  normal width with nothing to drag into view. Live-verified.
- **Offline India map background:** since this sandbox has no internet
  access, real satellite imagery can't be fetched or bundled here. Built
  `scripts/fetch_india_map.py` - a one-time offline tool (same pattern as
  `build_airport_list.py`) using Esri's free World Imagery ArcGIS REST
  export endpoint, stdlib `urllib` only - meant to be run once by the user
  on a machine that has internet. `main_window.py`'s
  `_load_persisted_background` now auto-loads
  `fgcore/data/india_map.jpg` with `INDIA_BOUNDS` if that file exists and
  no user background is already saved. **The app itself never touches the
  network for this** - it only ever reads that local file if present.
  Not run yet; the map will keep showing "No map loaded" until someone
  runs the script.
- **GUI polish:** dark-themed spin-box and combo-box dropdown arrows
  (CSS-triangle technique, no new icon assets) replacing the default
  OS-native light arrows that clashed with the dark theme; table
  row-selection highlight color; a generated app icon
  (`fgcore/gui/icons/app_icon.png`, QPainter-drawn, same technique as the
  earlier checkbox checkmark icon) wired into the title bar/taskbar via
  `QApplication.setWindowIcon`; Route Manager's placeholder examples
  changed from US airports (KSFO/KLAX) to Indian ones (VABB/VIDP) to
  match the new India focus.
- **Code review pass:** spawned an independent review of every file
  touched this session for bugs, signal/slot mismatches, and offline-
  safety regressions. Result: no bugs found; one legitimate perf note
  (the trail decimation's full-list-copy, described above) which was
  fixed.
- **Live verification:** ran the real app against `scripts/simulate_fg.py`
  (which already centers on Nagpur, India). Confirmed via screenshot: the
  India-scoped airport markers, the compact two-line autopilot rows with
  no dragging needed, the app icon, and - after selecting a marker and
  clicking Fly To - the dashed green target line rendering correctly on
  the map with the Navigation panel showing live "Bearing to Target: 278
  deg", "Distance Remaining: 515.9 nm (955.5 km)", "ETA: 137.6 min".
  Screen-coordinate GUI automation proved unreliable in this environment
  (a DPI-scaling mismatch between `MoveWindow`'s logical-pixel arguments
  and `GetWindowRect`/UI Automation's physical-pixel results made early
  click attempts land on the wrong element) - cross-checked the actual
  Fly To/Clear Target logic deterministically instead, by constructing
  `MainWindow` offscreen and emitting the real Qt signals directly
  (bypassing screen coordinates entirely), which confirmed the
  bearing/distance/ETA/heading-error math and target-line wiring are all
  correct independent of the flaky screenshot tooling.

---

## 2026-08-04 (session 8) - Route Manager, full autopilot mode set, ILS approach coupling

Responding to: two screenshots of FlightGear's real "Autopilot Settings"
and "Route Manager" dialogs, asking for Route Manager in our GUI,
auto-land on any airport, map markers that feed the route, and
confirmation the autopilot approach generalizes past the c172p/KAP 140 to
fighter jets (Jaguar specifically mentioned).

**Grounded everything in FlightGear's actual source before writing code**
(`Aircraft/Generic/generic-autopilot.xml`, `gui/dialogs/route-manager.xml`,
`Nasal/route_manager.nas`, `Aircraft/Jaguar/Systems/jaguar-base.xml`):

- The Autopilot Settings dialog shown *is* `generic-autopilot.xml` - the
  default FlightGear falls back to for any aircraft that doesn't ship its
  own autopilot. Confirmed the Jaguar is exactly this case: its own
  autopilot block in `jaguar-base.xml` is entirely commented out. So this
  generalizes to any aircraft without a custom autopilot, not just the
  Jaguar - real news, not a guess.
- **Found and fixed a real bug**: `set_vertical_speed_hold()` wrote to
  `/autopilot/locks/vertical-speed`, which doesn't exist in the real
  generic autopilot. Vertical Speed is actually one of six mutually
  exclusive modes sharing `/autopilot/locks/altitude` (vertical-speed-hold/
  pitch-hold/fpa-hold/altitude-hold/agl-hold/gs1-hold) - confirmed by
  grepping the actual `<property>` tags in generic-autopilot.xml.
- **Route Manager**: found `/autopilot/route-manager/input` is a
  documented, purely property-based command interface (append/@clear/
  @insertN:/@deleteN/@pop - literally spelled out in a comment at the top
  of route-manager.xml) - no Nasal, no dialog dependency. Built
  `RouteManagerPanel` (departure/destination/runway, cruise speed/altitude,
  status readouts, waypoint entry+table, Activate) driving it entirely
  through this and the confirmed department/destination/cruise/distance/
  ETE/next-waypoint properties.
- **Autoland - scoped honestly rather than overpromised**: the generic
  autopilot's NAV1 CDI Course + NAV1 Glideslope modes will fly a coupled
  ILS approach, but have no flare/touchdown logic for most aircraft
  (fighters included) - unchecked, it would fly the glideslope into the
  runway. Asked the user directly; built `fly_ils_approach()` as "couple
  to the approach, hand control back automatically once altitude AGL drops
  below a decision height" (`ILS_APPROACH_DECISION_HEIGHT_AGL_FT`, 200ft) -
  `_on_sample` in main_window.py watches every telemetry sample for this
  and disengages automatically, updating the Route Manager panel's button
  state to match.
- **Autopilot panel redesign**: replaced the old one-hardcoded-mode-per-
  axis checkboxes with a dropdown per axis (Heading/Altitude/Speed) listing
  every real mode for that axis, matching the actual dialog - verified via
  UI Automation that the Heading dropdown's exact contents (Off/Wings
  Level/Heading Bug/True Heading/NAV1 CDI Course) match. `AutopilotController.
  set_axis_mode()` replaces the four old fixed set_*_hold() methods.
- **Map -> Route integration**: "Add to Route" button next to Fly To in the
  marker table - airports (named "ICAO Full Name" by the loader) get added
  by ICAO identifier, everything else by lon,lat coordinates (the route
  manager input format's expected order, not lat,lon - easy to get backwards).
- No new dependencies - everything here is telnet property get/set/input,
  same as everything else in the app.
- Verified: full app construction (offscreen), the three mode dropdowns'
  exact contents against generic-autopilot.xml, Route Manager tab and
  Flight tab both rendering correctly with the new Autopilot layout and
  Add to Route button, via live screenshots against the simulator.

**Not yet verified against real FlightGear** (no live session this
session): the Route Manager's full waypoint table
(`ROUTE_MANAGER_ROUTE_WP_PATH_FMT` - only wp[0], the *next* waypoint, is
confirmed for certain; the full per-index route/wp[N] tree is a reasonable
bet, not confirmed), and the ILS approach's actual in-sim behavior end to
end. Also still outstanding from session 4: the KAP 140 engage sequence.

## 2026-08-04 (session 7) - GUI polish pass (real, screenshot-verified this time)

Previous polish passes were mostly QSS guesses without actually looking at
the running app. This time: launched the app, screenshotted each tab,
fixed exactly what was visibly wrong, re-verified with another screenshot.

- **Checkboxes were broken-looking**: `QCheckBox::indicator:checked` had
  only a solid color fill, no checkmark - looked like a missing icon, not
  an intentional toggle. Generated a real checkmark PNG
  (`fgcore/gui/icons/checkbox_check.png`) and wired it in via QSS
  `image: url(...)`. Had to make `app.py` substitute an absolute path for
  a `{ICONS_DIR}` placeholder in `style.qss` first - QSS `url()` resolves
  relative to the process's cwd, not the .qss file's location, so a
  hardcoded relative path would silently show blank icons depending on how
  main.py gets launched.
- **Connection bar fields ran off the window edge**: the Host `QLineEdit`'s
  default Expanding size policy let it claim all leftover horizontal
  space, pushing the port fields/Connect button past the window's right
  edge at normal widths. Capped it (`setMaximumWidth(220)`).
- **Side panel (Telemetry+Autopilot) needed scrolling to reach the bottom
  of Autopilot** - fixed by compacting, not by relying on an ever-taller
  default window (that doesn't scale to smaller screens):
  - Telemetry rewritten from one 15-row column to a 2-column grid
    (`QGridLayout`) - halved its height.
  - Each Autopilot hold row (checkbox/value/Apply/live-status) rewritten
    from two stacked lines to one inline row.
  - Custom Property's Path/Value fields combined onto one row instead of
    two stacked form rows.
  - Default window size bumped from 950x750 to 1000x860 on top of the
    above (not instead of it).
- Then asked to make Telemetry's *values* bigger/more readable, which
  reintroduced horizontal-scroll risk in the now-2-column grid at the old
  380px panel width - widened the side panel (max 420px -> 520px),
  bumped `telemetryValue` to 13pt and gave row titles their own slightly
  larger style (`telemetryTitle`, 11pt), and explicitly turned off the
  scroll area's horizontal scrollbar (`Qt.ScrollBarAlwaysOff`) since the
  wider panel means it's genuinely not needed rather than just hidden.
- **Performance tab's latency table had a large dead-space gap** below its
  3 real rows - `QTableWidget`'s sizeHint doesn't shrink-wrap to actual row
  count by default. Fixed with an explicit `setFixedHeight()` computed
  from the real header + row heights after population.
- All of the above re-verified visually via screenshot after the fix, not
  just written and assumed correct.

## 2026-08-04 (session 6) - Performance tab shipped + progress log started

Responding to: "make a text folder to track progress and keep it updated",
"I need 0ms latency", "add a performance tab showing all the latencies -
GUI<->FlightGear, CPU, GPU, whatever's needed".

- Started this file. Written retrospectively for sessions 1-5 from the
  actual current code (not purely from memory - some context had already
  been compacted by this point), then will be kept current going forward.
- Was upfront that literal 0ms isn't physically achievable (every socket
  round trip costs something, even on loopback) - reframed as: eliminate
  every bit of delay that's actually *ours* to remove, and make the real
  numbers visible so decisions aren't guesswork.
- **New Performance tab**, added for real (not simulated) data:
  - `fgcore/perf/stats.py` - `RollingStats`/`StatsSnapshot`: bounded rolling
    window (last 200 samples), reports count/last/min/mean/p95/max in ms.
  - `AutopilotController` now times every single telnet command for real
    (wraps the actual socket call in `_run()`, `time.perf_counter()` before
    and after) and emits it via a new `command_timed` signal - bucketed in
    the UI by get vs. set, which is exactly where the fixed 150ms shows up
    live, not just in the standalone benchmark script.
  - UDP telemetry inter-arrival time tracked the same way (delta between
    consecutive `sample_received` deliveries).
  - FlightGear's own self-reported `/sim/frame-rate`, `/sim/frame-rate-worst`,
    `/sim/frame-latency-max-ms` polled alongside the existing autopilot
    live-state poll (reuses that timer, only while connected).
  - `fgcore/perf/process_metrics.py` (`psutil`, already present in the venv
    - no new install needed) - this app's own CPU%/memory, plus
    FlightGear's `fgfs` process by name match, best-effort.
  - No GPU utilization number - there's no simple cross-platform way to
    read that without a vendor-specific library (e.g. NVIDIA-only
    `pynvml`). Used FlightGear's own frame rate/frame time instead, labeled
    explicitly in the tab as the practical stand-in, since that's what
    "is the graphics pipeline keeping up" actually cashes out to.
  - Latency table refreshes every 1s regardless of connection state (so
    e.g. this app's idle CPU is visible before ever clicking Connect); FG
    perf properties only poll while connected.
- Verified via an offscreen construction test: tab builds, `RollingStats`
  computes correctly (count/min/mean/p95/max), `ProcessMetricsReader` finds
  this app's own process and correctly reports "not found" for fgfs when
  FlightGear isn't running.
- **Not yet visually verified live** (no FlightGear running this session) -
  next time it's open, check the Performance tab renders sensibly and the
  numbers move.

## 2026-08-04 (session 5) - Latency investigation + Performance tab

**Context:** asked whether raw sockets would be faster than telnet, and for
precise latency numbers to base testing decisions on.

- Clarified: `telnet_client.py` already opens a plain TCP socket directly
  (`socket.create_connection`) - "telnet" is just FlightGear's name for this
  line-based property protocol, not the OS telnet client. There's no
  transport to swap out.
- Found a **real, deterministic delay in our own code**:
  `TelnetPropertyClient.set()` always waits a fixed 150ms
  (`_drain_pending(quiet_for=0.15)`) after every set, regardless of how fast
  FlightGear responds. `get()` has no such padding.
- Built `scripts/benchmark_telnet.py` - measures real get()/set() round-trip
  time using the actual production `TelnetPropertyClient` class.
- While validating the benchmark against `scripts/simulate_fg.py`, found and
  fixed an unrelated bug in the fake server: it didn't strip the telnet IAC
  negotiation-reply bytes our client sends back, which corrupted the next
  line it tried to read and silently dropped it (no reply, which looked
  exactly like a timeout). This only affected the dev simulator, not real
  FlightGear (whose real telnet server handles this correctly) - but it was
  breaking the benchmark tool, so fixed it (`_strip_incoming_iac` in
  `scripts/simulate_fg.py`).
- Benchmark results against the (now-fixed) simulator: `get()` ~0.1ms,
  `set()` ~155ms (matches the 150ms drain prediction almost exactly).
- **Not yet measured against real FlightGear** - the simulator's `get()`
  number isn't representative (no real per-frame processing on FlightGear's
  side). Run `python scripts/benchmark_telnet.py 127.0.0.1 5501 30` with
  FlightGear running to get that.
- Told the user directly: literal 0ms latency isn't physically achievable
  (any socket round trip costs something, even on loopback) - framed the
  goal instead as removing every bit of *artificial* delay we control and
  showing exactly where real time is actually going.
- In progress: a Performance tab surfacing telnet round-trip latency (get
  vs. set, separately), UDP telemetry inter-arrival jitter, and our own
  process's CPU/memory - see below for what's actually feasible re: "GPU
  latency" (there's no simple cross-platform way to read GPU usage without
  a vendor-specific library; FlightGear's own self-reported frame rate/frame
  time is the meaningful equivalent for "is FlightGear's rendering keeping
  up" and is what we're using instead).

## 2026-08-04 (session 4) - Aircraft icon + Fly To autopilot conflict

- Replaced the placeholder dart/triangle aircraft glyph on the map with a
  proper top-down airplane silhouette (`_AIRCRAFT_ICON` in `map_view.py`).
- **Fixed a real bug:** Fly To was calling `set_heading_hold()`, which
  force-writes the *generic* FlightGear autopilot lock
  (`/autopilot/locks/heading`). On aircraft running an overlay autopilot
  (the user's c172p has a KAP 140 - see below), that generic lock isn't
  necessarily what the aircraft's control loops actually read, or worse, can
  conflict with the overlay's own state machine for control of the same
  surfaces - this was the cause of the aircraft turning continuously
  instead of leveling on the commanded heading.
- Added `AutopilotController.set_heading_bug()` (bug only, no lock write)
  and `AutopilotPanel.display_heading_bug()` (UI reflects the value without
  implying a hold engaged). Fly To now uses these.
- Later in the same session: added `AutopilotController.engage_kap140_heading()`
  / `engage_kap140_altitude()` - a real attempt at driving the KAP 140's own
  state machine (panel/state -> ACTIVE, lateral-mode/vertical-mode, the
  button-ap debounce timing) reverse-engineered from
  `Aircraft/c172p/Models/Interior/Panel/Instruments/kap140/{kap140-dlg.xml,
  kap140-proprules.xml}` in the user's FlightGear data. **Not yet confirmed
  against a live FlightGear session** - needs the user to test and report
  back which precondition (if any) isn't holding, checked via the Custom
  Property panel (`/autopilot/kap140/panel/state`,
  `/autopilot/internal/logic/*-active`).
- Heading Hold / Altitude Hold "Apply" now fires both the generic lock set
  *and* the KAP 140 engage sequence unconditionally - harmless (just extra
  property writes) on aircraft without a KAP 140.

## 2026-08-04 (session 3) - Real FlightGear connectivity: root-caused and fixed

**The big one.** User reported telemetry never showing and "nothing working
at all" with real FlightGear (simulator-based testing had worked throughout
development). Root-caused precisely using the user's own FlightGear log
(`%APPDATA%\flightgear.org\fgfs.log`):

```
Unable to load the protocol configuration file: not well-formed (invalid token)
at .../Protocol/telemetry.xml, line 12, column 6
```

**Root cause:** `fgcore/protocol/telemetry_protocol.xml`'s header comment
contained the literal launch flag `--generic=socket,out,...` - but a double
hyphen (`--`) is illegal anywhere inside an XML comment per the XML spec.
FlightGear's strict parser (expat) rejected the entire file, so the UDP
generic-protocol channel was never created - FlightGear never sent a single
telemetry packet. That's also why the aircraft never appeared on the map
(same root cause, not a separate bug) and why our app never logged a bind
or parse error (there was nothing to receive at all).

**Fixed:** reworded the comment to avoid any `--` sequence, verified with
Python's expat parser, and copied the corrected file directly into the
user's live FlightGear install
(`G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1\Protocol\telemetry.xml`).
User confirmed telemetry works after restarting FlightGear.

**Also investigated (same session):** the aircraft's Bendix/King KAP 140
autopilot showing "FAIL" on its panel. Traced through
`kap140-proprules.xml`'s `bad-condition` logic to the real cause: the panel
only completes its self-test once `/autopilot/kap140/powered` is true,
which needs the aircraft's battery/avionics master on - a cold-and-dark
start leaves it permanently failed, unrelated to our app. Found that
`Aircraft/c172p/Nasal/c172p.nas` auto-runs the aircraft's full startup
sequence (battery/alternator/avionics/magnetos/engine) automatically
whenever FlightGear starts airborne (`/sim/presets/onground` false) - so
added `--altitude=3000 --vc=100 --heading=270` to the README's recommended
launch flags, which sidesteps the whole problem by never starting cold in
the first place.

## 2026-08-04 (session 2) - GUI overhaul, performance, turn radius, Fly To

Responding to: "make it more professional", "map is laggy", "select an
airport and fly to it", "make live data more readable", "add turning
radius, recorded and live and in export formats".

- **Map performance fix:** the map was redrawing all markers (up to 5,807
  once airports are loaded) on every single telemetry tick (10Hz). Now
  caches the static layer (background/graticule/markers) as a `QPixmap`,
  only rebuilt on pan/zoom/marker changes; trail/aircraft/scale bar redraw
  every tick since they're cheap and do change. Dragging translates the
  cached pixmap instead of re-rendering it.
- **Turn radius:** added as a computed field on `TelemetrySample`
  (`R = V^2 / (g * tan(bank))`, from roll + airspeed) - shown live, added a
  DB column with an automatic migration for the existing database, and
  added to all three export formats (CSV/Excel/Text).
- **Fly To (v1):** added `fgcore/mapping/geo.py` (great-circle bearing),
  wired a "Fly To" button in the marker table. (Superseded in session 4 -
  see above - by the discovery that force-engaging the generic lock
  conflicts with overlay autopilots.)
- **GUI polish:** styled the (then-new) tabs, dialogs, checkboxes,
  scrollbars, and console output, which were previously unstyled default Qt
  widgets clashing with the app's dark theme. Bolded/monospaced the live
  telemetry values for readability.
- **Layout bug fix:** the connection bar (Host/ports/Connect row) was
  stretching to claim a share of leftover vertical space in tall windows
  (a plain `QWidget`'s default size policy is `Preferred`, not `Fixed`),
  leaving big dead gaps above and below it. Pinned it to `Fixed` vertical
  policy and made the flight-tab layout's stretch factors explicit.
- Marker table column widths fixed (Lat/Lon were being pushed off the
  right edge of the window; Name now gets the stretch instead).

## 2026-08-03/04 (session 1) - Initial feature build-out

Responding to the original ask: read/write real autopilot settings, a
console/log tab, map marker toggles, preloaded test coordinates, tabs
instead of one long scrolling panel.

- **Airport preload:** `scripts/build_airport_list.py` parses FlightGear's
  own `apt.dat` (X-Plane 1000 format) offline, filtering to land airports
  with a hard-surface runway >= 1500m (~5,807 for the user's install).
  Output bundled as `fgcore/data/major_airports.csv`, loaded via
  `fgcore/mapping/airports.py`. Added `AIRPORT` marker kind, viewport
  culling + zoom-gated labels in `map_view.py` so thousands of markers
  don't tank performance or turn into unreadable text soup when zoomed out.
- **Map panel:** removed the old manual add-point form (no longer needed
  once airports could be bulk-loaded); added "Load FG Airports", "Clear
  All" (with confirmation), and later "Aircraft & Trail" / "Points on Map"
  visibility toggle checkboxes.
- **Console tab:** captures Python logging output, stdout/stderr, and
  uncaught exceptions into a persistent, scrollable log - so errors that
  used to only flash in the status bar for a few seconds are now visible
  and kept.
- **Data Logging tab:** split out of the side-panel scroll area into its
  own tab (was making the sidebar require scrolling just to reach it).
- **Autopilot live-state polling:** each hold row now shows what
  FlightGear's autopilot is *actually* doing (polled every second over
  telnet), not just the last command sent.
- **Custom Property panel:** raw get/set against any FlightGear property
  path - the escape hatch for anything without a dedicated control, and
  useful for diagnosing exactly what an aircraft-specific autopilot
  actually reads/writes.
- **Whole-window screenshot button** in the status bar.
- Simulator (`scripts/simulate_fg.py`) made stateful for autopilot
  properties (tracks set values, replies to get with them) so the live
  autopilot polling has something real to reflect during dev testing
  without needing FlightGear running.

---

## Known open items / not yet verified live

- `engage_kap140_heading`/`engage_kap140_altitude` (session 4) reverse-
  engineered from FlightGear's own XML/property-rule files, but never
  confirmed against a running FlightGear session actually moving the
  control surfaces. Next test: watch `/autopilot/kap140/panel/state` and
  the `/autopilot/internal/logic/*-active` properties via Custom Property
  right after Fly To / Apply.
- Real-FlightGear `get()` telnet latency not yet measured (only the
  simulator's near-zero number exists so far) - run
  `scripts/benchmark_telnet.py` against real FlightGear.
- The `_drain_pending` 150ms fixed wait in every `set()` call is a
  candidate for shortening (e.g. to ~20-30ms) once we've confirmed no real
  FlightGear version replies late enough for that to matter - not changed
  yet, pending a decision.
- **New:** Performance tab (session 6) not yet seen running against a live
  FlightGear session - only offscreen-construction tested so far. Check
  next session that the numbers look sane and update.
- **New:** possible future addition - the deeper per-subsystem FlightGear
  timing breakdown (`/sim/performance-monitor/subsystems/*`, ms-precision
  per internal subsystem) needs a property-tree "list children" capability
  (telnet's `ls` command) that `TelnetPropertyClient` doesn't support yet.
  Not built this session; flagged here in case it's wanted later.
- ~~`scripts/fetch_india_map.py` hasn't actually been run yet~~ **Resolved
  session 10:** internet turned out to be reachable after all: script ran
  for real, `fgcore/data/india_map.jpg` exists and auto-loads.
- **New (session 9):** Navigation panel's target-to-destination lookup for
  a Route Manager destination (`_lookup_airport_coords`) only checks
  loaded markers and the bundled 120-airport India CSV - an ICAO not in
  either (e.g. typo, or a real airport below the >=1500m hard-runway
  cutoff `build_airport_list.py` filters on) won't get a target line or
  live readout, just a status-bar note that it can't be tracked. Not a
  bug, just a coverage limit worth knowing about.
- **New (session 9):** the Route Manager's full waypoint table and ILS
  approach coupling (both session 8) are still unverified against a real
  FlightGear session - no live FlightGear was available this session
  either, only the simulator.
