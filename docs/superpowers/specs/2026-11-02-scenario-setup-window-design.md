# Scenario Setup Window - Design Spec

**Date:** 2026-11-02
**Status:** Approved by user in chat (sectioned walkthrough), pending written review before planning.

## Problem

The user's own words: "all of it feels so cluttered in one screen." Today,
`fgcore/gui/app.py`'s `main()` constructs `MainWindow` directly and shows it -
a single window with a pinned Live/Simulation mode-toggle row, five tabs
(Flight/Aircraft/Emitters/Fuel & Weather/System) each bundling several
panels, plus a map with a flat row of emitter-placement buttons
(`EmitterPalettePanel`, added last session) and a right-click context menu.
Everything - mode choice, scenario building, live monitoring - lives in one
window from the moment the app starts.

The user wants:
1. Mode choice (Live/Simulation) to happen in its own window at startup, not
   a pinned row buried under five tabs.
2. A categorized, drag-and-drop tree of placeable things (emitters,
   waypoints, patterns) next to a map, replacing the flat palette row, as
   the primary way to build a Simulation Mode scenario.
3. FlightGear to be running and ready (airborne, paused) by the time the
   user finishes setting up, so starting the scenario is instant - no
   taxi/takeoff wait.
4. Three new flight patterns: Straight-Line Run (point A to point B),
   Standoff Orbit (circle a target emitter at a fixed range), S-Turn
   (weave along a heading) - chosen because they map onto real EW/RWR
   flight-test concepts (range/aspect-angle characterization, stand-off
   ESM orbits, continuous aspect sweeps) that this app's existing
   RWR/LOS/radar-detection engine already measures.

Live Mode is explicitly unchanged - the user confirmed "whatever we have
built is good and can be used for live."

## Scope

**In scope:** a new `ScenarioSetupWindow`, a new `ScenarioOptionsTree`
widget, auto-launching and freezing FlightGear on startup, wiring "Start
Scenario" to unfreeze + reposition, and three new pattern types.

**Out of scope (separate follow-ups the user already flagged, tracked
elsewhere, not touched by this spec or its plan):** more realistic
airborne-emitter flight dynamics; computing AOA from each emitter's own
nose/heading (today's `compute_aoa_deg` is SUT-nose-relative only); any
UXG/signal-generator integration.

## Architecture

### Startup flow

```
fgcore/gui/app.py: main()
  -> ScenarioSetupWindow() constructed and shown (modal-ish: blocks
     opening MainWindow, but is itself a normal QMainWindow/QWidget, not
     a QDialog, so its own map/tree are fully interactive, not shrunk
     into a dialog's fixed-size constraints)
  -> on open, if FlightGear is not already running/connected, auto-calls
     the existing FlightGearLauncher.launch() (same call
     FlightGearLauncherPanel's button already makes - see "Reuse" below)
     with today's existing default args (DEFAULT_START_ALTITUDE_FT/
     DEFAULT_START_SPEED_KT/DEFAULT_START_HEADING_DEG - already airborne
     by default, nothing new needed there)
  -> once FlightGearLauncher.status_changed fires "Running", submit
     client.set("/sim/freeze/master", True) through AutopilotController
     (new thin method, same _submit pattern every other controller write
     already uses) - full pause, held open
  -> user picks Live or Simulation:
     - Live: close ScenarioSetupWindow immediately, construct and show
       MainWindow exactly as today (unfreeze /sim/freeze/master first -
       Live Mode was never meant to sit frozen)
     - Simulation: window stays open; user builds the scenario (tree +
       map + Save/Load Scenario, all below). Hitting "Start Scenario"
       calls AutopilotController.reposition_aircraft(...) with the
       chosen point (which already brackets its own
       /sim/freeze/position True/False around the move - see
       controller.py:449), then clears /sim/freeze/master, then closes
       the setup window and shows MainWindow with the scenario already
       loaded (reusing the exact same scenario-load code path
       MainWindow._on_scenario_load_requested already has - no parallel
       "apply setup window state" implementation)
```

If FlightGear auto-launch fails (no FG_ROOT configured, process error),
the setup window must not block on it - show the existing
FlightGearLauncherPanel's own status/error reporting inline (reused, not
duplicated) and let the user fix the config and retry, or proceed to
Simulation Mode's scenario-building anyway (building/saving a scenario
doesn't require a live FlightGear connection today - `scenario.py` has no
such dependency - only *starting* it does).

### Reopening later

A new menu action in `MainWindow` ("Scenario > Setup Window...") re-shows
the same `ScenarioSetupWindow` instance (not a fresh one - it keeps
whatever was in its tree/map from the initial setup, so reopening to add
one more emitter doesn't lose anything). Reopening re-freezes
`/sim/freeze/master` for consistency with the initial flow; closing it
again (via its own Start/Close action) unfreezes. This only applies in
Simulation Mode - the menu action is disabled/hidden in Live Mode.

## Components

### `ScenarioSetupWindow` (new file: `fgcore/gui/widgets/scenario_setup_window.py`)

A `QMainWindow` (or plain `QWidget` window) with:
- Top: Live Mode / Simulation Mode buttons (moved out of
  `MainWindow._build_mode_toggle_row` - that method goes away, its
  `QButtonGroup` logic moves here unchanged).
- Left: `ScenarioOptionsTree` (new, below).
- Right: one `MapPanel` instance, reused wholesale - same Satellite/
  Standard/Terrain toggle, zoom, Save/Load Scenario toolbar buttons it
  already has. This `MapPanel` instance is NOT thrown away - `MainWindow`
  keeps using it after the setup window closes, so markers/patterns
  placed here are already on the exact map the main window will show,
  not copied/re-created.
- Bottom: "Start Scenario" button (Simulation Mode only; disabled until
  at least one emitter/pattern/waypoint is placed, or scenario is
  loaded).

### `ScenarioOptionsTree` (new file: `fgcore/gui/widgets/scenario_options_tree.py`)

Generalizes `EmitterPalettePanel` (session 98) from a flat `QHBoxLayout`
of buttons into a `QTreeWidget` with three top-level, collapsible
categories:
- **Emitters**: one leaf per `MarkerKind` where `.is_emitter` is true
  (Static/Airborne/Marine/Ship) - same four kinds
  `EMITTER_MENU_KINDS`/`EMITTER_DRAG_MIME_TYPE` already cover.
- **Waypoints / Destinations**: `MarkerKind.WAYPOINT`,
  `MarkerKind.DESTINATION`.
- **Patterns**: Circle, Racetrack, Figure-8, Straight-Line Run, Standoff
  Orbit, S-Turn, Custom Waypoints.

Each leaf keeps the exact same two interactions session 98 already built
(`_PaletteButton`'s `QDrag` on mouse-move-past-threshold, or click-to-arm
then click-the-map): a tree item starts a `QDrag` with
`EMITTER_DRAG_MIME_TYPE` the same way, or an "arm" click sets
`MapView._armed_emitter_kind`/an equivalent armed-pattern-kind, consumed
on the next map click. Dropping/placing a Pattern leaf (rather than an
Emitter/Waypoint leaf) does not immediately drop a marker - it opens the
same small parameter widgets `PatternsPanel`'s three existing cards
already have (radius/length/altitude/speed spinboxes), reused as a
popover/inline form, before committing the placement.

### Straight-Line Run interaction

Distinct from the other patterns: needs two points, not one. Dragging/
arming "Straight-Line Run" puts `MapView` into a two-click capture mode
(click point A, click point B) instead of the single-click-commits flow
every other leaf uses. On the second click, it builds a `MapMarker` +
a `waypoints_to_segments([A, B], speed_kt)` route exactly the way the
existing "Custom Waypoints" card's 2-row case already would - no new
pattern_kind, no new validation in `scenario.py` (`"custom"` already
covers it).

## New pattern math

### Standoff Orbit

No new geometry - it is `circle_flight_path(target_lat, target_lon,
standoff_radius_km, clockwise)` (already exists,
`fgcore/mapping/emitters.py:1114`), called with the *target emitter's*
current position as the center instead of an arbitrary map-click point.
The only new code is in the UI layer: selecting a target emitter (click
an existing emitter marker, or pick from a short list of currently-placed
emitters) before the radius/altitude/speed form, then calling the exact
same `circle_flight_path` the "Circle" pattern already calls. Like every
other pattern in this app, geometry is computed once at pattern-start
time from the target's position then - it does not continuously re-center
if the target emitter is itself moving (consistent with how Circle/
Racetrack/Figure-8 already behave; dynamic re-centering is a materially
bigger problem the user has not asked for).

New `pattern_kind` string: `"standoff_orbit"`, added to `scenario.py`'s
`_VALID_PATTERN_KINDS` with saved params `{"target_marker_id": int,
"radius_km": float, "clockwise": bool}` (`target_marker_id` resolved back
to that marker's position on load, same "resolve by ID, skip gracefully
if stale" pattern the design spec for scenario save/load already
established for presets).

### S-Turn

New generator, same shape/signature convention as the three existing
ones:

```python
def s_turn_flight_path(
    start_lat: float, start_lon: float, base_heading_deg: float,
    sweep_deg: float, radius_km: float, repeat_count: int,
) -> tuple[float, float, float, list[Segment]]:
    """Weaves left/right of base_heading_deg by +/-sweep_deg, net forward
    progress each cycle - a continuous aspect-angle sweep against a
    target, unlike Circle/Racetrack/Figure-8 which all return to a fixed
    geometric center. First arc turns +sweep_deg (heading now
    base+sweep), then -2*sweep_deg (heading now base-sweep), then
    +2*sweep_deg (back to base+sweep), alternating - same "arc Segment,
    constant radius_km" building block every existing pattern already
    uses, just a different turn_deg sequence. repeat_count full left-
    right-left cycles."""
    segments = [Segment(kind="arc", heading_deg=base_heading_deg, radius_km=radius_km, turn_deg=sweep_deg)]
    heading = base_heading_deg + sweep_deg
    turn = -2 * sweep_deg
    for _ in range(repeat_count * 2 - 1):
        segments.append(Segment(kind="arc", heading_deg=heading, radius_km=radius_km, turn_deg=turn))
        heading += turn
        turn = -turn
    return start_lat, start_lon, base_heading_deg, segments
```

(Exact step count/sign handling to be verified against hand-worked
examples at implementation time, same as `compute_aoa_deg`'s own verified-
by-hand convention - this spec fixes the *shape* of the solution, not a
guarantee the above loop is bug-free as written.)

New `pattern_kind` string: `"s_turn"`, added to `_VALID_PATTERN_KINDS`
with saved params `{"base_heading_deg", "sweep_deg", "radius_km",
"repeat_count"}`.

## Error handling

- Scenario file validation is unchanged (`scenario.py` already validates
  the entire file before any live-map mutation - this spec adds two new
  valid `pattern_kind` strings to that existing allow-list, nothing else
  about the validate-before-mutate guarantee changes).
- FlightGear auto-launch failing at startup must not prevent the setup
  window from being usable for scenario building/saving (see "Startup
  flow" above).
- `target_marker_id` for a Standoff Orbit resolving to nothing (marker
  removed before Start Scenario) fails that one pattern placement only,
  same "skip the one bad field/entry, don't fail the whole scenario"
  rule the existing scenario-load error handling already follows for
  stale preset IDs.

## Reuse (explicit, so the plan does not rebuild any of this)

- `MapPanel`, wholesale, as the setup window's right-hand side.
- `fgcore/mapping/scenario.py`'s save/load/validate, as-is, plus two new
  `_VALID_PATTERN_KINDS` entries.
- `EmitterPalettePanel`'s drag (`QDrag`/`EMITTER_DRAG_MIME_TYPE`) and
  click-to-arm (`MapView.set_armed_emitter_kind`/`armed_kind_consumed`)
  mechanisms, generalized onto tree items instead of row buttons.
- `PatternsPanel`'s three existing parameter-input widgets (radius/
  length/altitude/speed spinboxes), reused as the pattern-leaf popover
  form rather than rebuilt.
- `circle_flight_path()`, reused unchanged for Standoff Orbit.
- `waypoints_to_segments()`, reused unchanged for Straight-Line Run.
- `FlightGearLauncher.launch()` / `AutopilotController.reposition_aircraft()`
  /`_reposition_sut_action`'s freeze-bracket pattern, reused unchanged;
  only one new controller method (`set_full_freeze(frozen: bool)` or
  similar, writing `/sim/freeze/master`) is new.
- `MainWindow._on_scenario_load_requested`'s existing code path, reused
  unchanged as the only way a loaded/built scenario actually reaches the
  live map - no parallel "setup window applies its own state" path.

## Testing approach

No automated test suite in this project (see every prior plan in
`docs/superpowers/plans/`). Per that convention:
- `s_turn_flight_path` and the Standoff Orbit wiring: throwaway scripts
  with hand-worked expected headings/positions (same verification
  standard `compute_aoa_deg` and `circle_flight_path` already document),
  asserting against `sample_flight_path`'s output.
- `ScenarioOptionsTree`'s drag/arm mechanics: throwaway offscreen Qt
  scripts against the tree widget directly, same style as session 98's
  `test_emitter_palette4.py`.
- `scenario.py`'s two new pattern kinds: throwaway scripts extending the
  existing save/load validation test matrix (one more "valid pattern
  kind" case each).
- The full startup flow (auto-launch, freeze, Start Scenario ->
  reposition -> unfreeze -> MainWindow opens with the scenario already
  live) is the kind of thing that must be traced/simulated by the final
  whole-branch review, not just read from the diff - same explicit
  requirement the scenario-save-load spec already carried for its own
  GUI-wiring half. The plan's final task or its own notes must not skip
  this.

## Open questions for the implementation plan to resolve

1. Exact current signature/behavior of `FlightGearLauncherPanel`'s
   launch button handler (so the setup window's auto-launch calls the
   identical sequence, not a near-duplicate) - needs a fresh read of
   `flightgear_launcher_panel.py` at plan-writing time.
2. Whether `_build_mode_toggle_row`'s removal from `MainWindow` leaves
   any other code reading `self._live_mode_button`/
   `self._simulation_mode_button` directly (vs. only `self._app_mode`) -
   needs a fresh grep at plan-writing time before deleting it.
3. Exact telnet property FlightGear expects for a full pause -
   `/sim/freeze/master` is the standard property, but confirm no other
   code in this project already relies on toggling it for a different
   reason (would conflict with holding it open across the whole setup
   window).
