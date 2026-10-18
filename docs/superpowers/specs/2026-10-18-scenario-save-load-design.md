# Scenario Save/Load - Design Spec

**Sub-project 1 of 5** in the Live/Simulation Mode roadmap (the other
four, in order: body masking, map drag-and-drop + tree Object Browser,
expanded pattern library, built-in scenario templates). This sub-project
is scoped to save/load only - none of the others are prerequisites for
it, and it unblocks built-in scenario templates later.

## Why

STK (the user's reference point for this whole roadmap) organizes a
simulation session as a named, reloadable "Scenario" - everything
placed, its behavior over time, saveable and shareable as a file.
FlightCore has no equivalent: `MainWindow` explicitly wipes every marker
at startup ([main_window.py:1252-1258](../../../fgcore/gui/main_window.py#L1252))
so every launch starts from a clean map. This sub-project adds the
missing capability without building a parallel simulation engine -
loading a scenario drives the exact same live code paths live mode
already uses (emitter placement, route/pattern starting, SUT teleport),
so it automatically gets the same real LOS/detection math live mode has,
for free.

## Scope

**In scope:**
- Save the current map state (emitters + their presets, each airborne
  emitter's route/pattern, the SUT's starting state, the loaded
  background image) to a named JSON file.
- Load a previously-saved scenario file, fully reconstructing that state
  by driving live mode's own existing entry points.
- Save/Load Scenario buttons in the map panel toolbar.

**Out of scope (explicitly deferred to later sub-projects or YAGNI for
now):**
- Drag-and-drop editing, a tree-style Object Browser (sub-project 3).
- Body masking (sub-project 2) - a scenario file's emitter block doesn't
  need a body-mask field until that sub-project defines one; adding it
  retroactively later is a small, additive schema change, not a
  redesign.
- Built-in/bundled scenario templates (sub-project 5) - this sub-project
  only needs the save/load mechanism and format to exist; shipping
  actual example scenarios is separate work.
- Saving/restoring static/marine/ship emitter "activity" beyond position
  and presets - those kinds are map-only today (no live route-following
  - see `MarkerKind`'s own docstring), so there's nothing further to
  capture for them.
- Autosave, scenario versioning/history, or multi-scenario diffing.

## Data model: the scenario file

One JSON file per scenario, saved under a new `scenarios/` directory at
the repo root, named after what the user types in the Save dialog
(sanitized to a safe filename - strip/replace characters that aren't
valid in a Windows path, since this is a Windows-first app).

```json
{
  "schema_version": 1,
  "name": "Karnataka patrol demo",
  "background": {
    "image_path": "C:/path/to/karnataka.tif",
    "min_lat": 11.5, "max_lat": 18.5,
    "min_lon": 74.0, "max_lon": 78.6
  },
  "sut": {
    "lat": 12.97, "lon": 77.59,
    "altitude_ft": 5000.0, "heading_deg": 90.0, "speed_kt": 180.0,
    "teleport": true
  },
  "emitters": [
    {
      "kind": "emitter_airborne",
      "name": "E1",
      "lat": 12.9, "lon": 77.5,
      "range_km": 40.0,
      "mast_height_agl_m": null,
      "radar_preset_id": "generic_search_radar",
      "eoir_sensor_preset_id": null,
      "route": {
        "mode": "pattern",
        "pattern_kind": "circle",
        "params": {
          "diameter_km": 20.0, "center_lat": 12.9, "center_lon": 77.5,
          "altitude_ft": 8000.0, "speed_kt": 220.0, "repeat": true, "teleport": false
        }
      }
    },
    {
      "kind": "emitter_static",
      "name": "E2",
      "lat": 13.1, "lon": 77.3,
      "range_km": 25.0,
      "mast_height_agl_m": 30.0,
      "radar_preset_id": null,
      "eoir_sensor_preset_id": "generic_eo_sensor",
      "route": null
    }
  ]
}
```

`background` is omitted (not just null) when no custom image is loaded.
`sut` is always present - a scenario with no recorded SUT state simply
omits `teleport: true`, so loading it doesn't move the real aircraft. An
emitter's `route` is `null` for every non-airborne kind, and for an
airborne emitter that's placed but not currently following any
route/pattern (manually controlled). For one that is, `route.mode` is
either:
- `"pattern"` - `pattern_kind` (`"circle"`/`"racetrack"`/`"figure8"`/
  `"custom"`) and `params`: exactly the flat dict
  `_on_pattern_start_requested` actually receives and stores verbatim
  (`state["pattern_params"]`) - `MapPatternParamsDialog.dimensions()`'s
  size/altitude/speed/repeat/teleport fields (named per kind - a circle
  uses `diameter_km`, confirmed against `_pattern_waypoints`'s real
  code, not guessed) PLUS `center_lat`/`center_lon` merged in by the
  caller before the pattern starts (required INSIDE `params`, not a
  sibling field - `_pattern_waypoints`/`_pattern_flight_path` read
  `params["center_lat"]` directly). `"custom"` is the one exception:
  `params["waypoints"]` carries the hand-built point list instead of a
  center + size.
- `"waypoints"` - `points` (an ordered `[[lat, lon], ...]` list),
  `altitude_ft`, `speed_kt`, `repeat`.

## A real gap this sub-project has to close first

`MainWindow._airborne_emitter_state[marker_id]` (the live, in-memory,
per-tick state every registered airborne emitter has) stores the
*expanded* flight path (`segments`, built once via
`waypoints_to_segments`/pattern geometry and evaluated by elapsed time
from then on - see that dict's own definition starting around
[main_window.py:3294](../../../fgcore/gui/main_window.py#L3294)), not
the pattern-kind-plus-params or waypoint list that produced it. There is
currently nothing to read "what route/pattern is this emitter actually
running, in saveable form" from.

This sub-project adds that tracking: wherever a route or pattern
actually starts for an emitter (the handlers behind
`PatternsPanel.pattern_fly_with_sut_requested`/`pattern_start_requested`
and `EmittersPanel.airborne_route_set`/`airborne_route_start` - read
their current bodies at plan-writing time, since this spec doesn't
pin down their exact current line numbers), record the same
serializable intent shape described above (either the pattern
kind+params+center, or the waypoint list) under a new
`"route_intent"` key in the SAME `_airborne_emitter_state[marker_id]`
dict, alongside the existing `segments`. Cleared (set back to `None`)
wherever `segments` itself is already cleared (manual control
overriding automation, `_on_airborne_route_stop`, etc.) - same
lifecycle, new field.

## Save flow

1. User clicks **Save Scenario...** in the map panel toolbar.
2. A name prompt (`QInputDialog.getText` or similar - a full custom
   dialog isn't needed for just a name) asks for the scenario's name.
   Empty/cancelled input aborts with no file written.
3. Build the JSON structure above by reading:
   - `self._marker_store.load_all()` (or the in-memory marker list
     already held, whichever this plan's implementer finds is the
     current source of truth) for every emitter's base fields.
   - `self._airborne_emitter_state[marker.id]["route_intent"]` (the new
     field from the previous section) for each airborne emitter's
     route/pattern, if any.
   - The current background (`MapBackgroundStore.load()` or whatever
     in-memory value `MainWindow` already tracks for it).
   - The SUT's last known telemetry position/heading/speed for `sut`,
     with `teleport` defaulting to `true` on save - the whole point of
     saving a scenario is reproducing the same setup on load, so
     defaulting to NOT moving the SUT back would work against that.
     If no telemetry has ever arrived this session (no live FlightGear
     connection yet), omit `sut` entirely rather than writing a
     fabricated position - the same "don't guess" principle the Route
     Manager's own airport lookup already follows elsewhere in this
     app.
4. Sanitize the name into a filename, write to
   `scenarios/<sanitized-name>.json`, confirm success/failure to the
   user (a message box, matching this panel's existing
   `QMessageBox.critical`/`information` pattern from the Load Map Image
   flow).

## Load flow

1. User clicks **Load Scenario...**, picks a `.json` file from
   `scenarios/` via a file dialog.
2. **Validate the whole file before touching the live map at all**:
   JSON parses; `schema_version` is a version this code understands;
   every emitter has a `kind` that maps to a real `MarkerKind`; lat/lon
   values are numeric and in a sane range (-90..90 / -180..180). On any
   validation failure, show a clear error and leave the current map
   completely untouched - a bad scenario file must never leave the user
   with a half-wiped blank map.
3. Once validated, clear the current map the same way startup already
   does (`self._marker_store.remove_all()` + whatever else
   `_refresh_markers()`/equivalent already does for a clean wipe -
   reuse that exact mechanism, don't reimplement it).
4. Re-create everything by calling live mode's own existing entry
   points, not new parallel logic:
   - Each emitter via whatever `_on_emitter_added` (or the lower-level
     function it calls) already does for a right-click-placed emitter -
     same identity/color assignment, same 3D model spawn, same
     everything.
   - A `route.mode == "pattern"` emitter via
     `_on_pattern_fly_with_sut_requested`-equivalent (or whichever
     signal handler the previous section's `route_intent` writer
     listens on) with the exact kind params read back.
   - A `route.mode == "waypoints"` emitter via the same mechanism
     `_on_airborne_route_set`/`_on_airborne_route_start` already use for
     a manually-built route.
   - A referenced preset ID that no longer exists in
     `RADAR_PRESETS`/`EOIR_SENSOR_PRESETS`: skip just that one
     assignment (leave the field `None` on the recreated marker), keep
     everything else about that emitter - never fail the whole load over
     one stale preset reference.
   - The background image via `set_background_image` +
     `MapBackgroundStore.save`, if `background` was present.
   - The SUT via the existing `reposition_aircraft` teleport mechanism,
     only if `sut.teleport` is `true`.
5. Confirm success to the user.

## UI

Two new buttons, **Save Scenario...** / **Load Scenario...**, in the map
panel toolbar next to the existing **Load Map...** / **Clear Map**
buttons - same visual home as the closest existing analogue to this
feature. No new panel for this sub-project; sub-project 3's tree-style
Object Browser can give scenarios a more prominent home later if that
turns out to matter once it exists.

## Error handling

- Invalid/corrupted JSON, unsupported `schema_version`, or missing
  required fields: reject before any live-map mutation, clear message,
  current map untouched (see Load flow step 2).
- A stale preset ID: skip that one field, keep the rest of the emitter
  (see Load flow step 4).
- Saving with nothing placed (empty map): allowed - a scenario with an
  empty `emitters` list is valid, useful as a reusable blank starting
  point (e.g. "just the right background map, no emitters yet").
- Filename collision on save (a scenario with that sanitized name
  already exists): ask before overwriting, same courtesy any "Save As"
  flow should give.

## Testing approach

Matches this project's existing convention (no test framework,
throwaway `assert`-based scripts, deleted after verifying - see every
other `docs/superpowers/plans/*.md` in this repo for the established
style):

- The pure serialization/deserialization logic (build the JSON structure
  from a list of `MapMarker`s + route intents; parse it back into the
  same shape) is testable with zero Qt/GUI dependency - a real script,
  not reasoning about it, covering: an emitter with a pattern route, one
  with a waypoint route, one with no route, a missing/stale preset ID, a
  present vs. absent `background` block.
  - Validation testable the same way: malformed JSON, an unknown
  `schema_version`, an out-of-range lat/lon, a `kind` that isn't a real
  `MarkerKind` - each must be rejected with the live map state
  (simulated by a stand-in list) completely unchanged.
- The GUI-wiring half (buttons, file dialogs, actually driving
  `_on_emitter_added` and friends) is harder to script-test without a
  live running app. Verify this the same way the SUT pattern teleport
  feature's own race-condition bug was actually caught - the final
  whole-branch review needs to trace or simulate the real save-then-load
  round trip end to end (place a few emitters with a mix of pattern and
  waypoint routes, save, clear, load, confirm the live state matches),
  not just read the diff.

## Open questions for the implementation plan to resolve

(Deliberately left here rather than guessed at, since they need a fresh
read of current code at plan-writing time, not assumptions baked into
this spec:)

- The exact current signal/handler names behind "a route/pattern just
  started for this emitter" (named approximately above -
  `pattern_fly_with_sut_requested`/`airborne_route_set`/
  `airborne_route_start` - confirm exact names and bodies).
- Whether `scenarios/` should be gitignored for now (user-authored
  scenarios aren't meant to be committed) or left untracked-but-not-
  ignored - sub-project 5 will need to commit specific *built-in*
  scenario files there later regardless of this choice, so the directory
  itself must exist and be creatable, but individual user-saved files
  don't need to be tracked by this sub-project.
- Exactly which in-memory field already holds "the current background,"
  if `MainWindow` tracks one separately from `MapBackgroundStore`
  itself, to avoid a redundant DB read during save.
