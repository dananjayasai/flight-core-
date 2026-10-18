# Scenario Save/Load Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user save the current map (emitters + presets, each airborne
emitter's route/pattern, the SUT's starting state, the loaded background) to a
named JSON file, and reload it later - driving the exact same live code paths
live mode already uses, so a loaded scenario gets the same real LOS/detection
math live mode has, for free.

**Architecture:** A pure-Python `fgcore/mapping/scenario.py` (no Qt) owns the
scenario JSON schema, validation, and file I/O. `MainWindow` owns the glue:
gathering live state into that schema on Save, and reconstructing it by
calling its own existing entry points (`_on_emitter_added`,
`_on_pattern_start_requested`, `_on_airborne_route_set`/`_start`,
`reposition_aircraft`, `set_background_image`) on Load - never a parallel
"scenario replay" implementation.

**Tech Stack:** Python, PySide6, the project's existing `MarkerStore`/
`MapBackgroundStore`/`AutopilotController` - no new dependencies.

**Spec:** `docs/superpowers/specs/2026-10-18-scenario-save-load-design.md`

## Global Constraints

- No automated test framework in this project - verification is real,
  throwaway Python scripts (`assert` + a final `print("...passed")`),
  deleted after confirming they pass. Match the style of
  `docs/superpowers/plans/2026-10-08-sut-pattern-teleport.md`'s own tasks.
- `scenario.py` must have zero Qt/PySide6 import, same as
  `fgcore/mapping/emitter_identity.py` and `fgcore/mapping/background.py` -
  testable without a `QApplication`.
- Loading a scenario must drive `MainWindow`'s own existing entry points
  (`_on_emitter_added`, `_on_pattern_start_requested`,
  `_on_airborne_route_set`/`_on_airborne_route_start`, `reposition_aircraft`,
  `set_background_image`) - never reimplement emitter placement, route
  building, or SUT repositioning separately.
- A scenario file must be fully validated BEFORE any live-map mutation. A bad
  file leaves the current map completely untouched.
- A stale radar/EOIR preset ID on load skips just that one field - never
  fails the whole load.
- `schema_version` field on every scenario dict, starting at `1`.

---

### Task 1: Scenario data model, validation, and file I/O (pure Python)

**Files:**
- Create: `fgcore/mapping/scenario.py`
- Test: throwaway script, deleted after passing (see Step 2/4 below)

**Interfaces:**
- Produces:
  - `SCHEMA_VERSION: int = 1`
  - `build_scenario_dict(name: str, emitters: list[dict], sut: dict | None, background: dict | None) -> dict`
  - `validate_scenario_dict(data: object) -> list[str]` - returns a list of
    human-readable error strings; empty list means valid.
  - `save_scenario_file(path: str, data: dict) -> None`
  - `load_scenario_file(path: str) -> dict` - raises `json.JSONDecodeError`
    or `OSError` on a read/parse failure (the caller, Task 4, is
    responsible for catching these and showing a message - this function
    doesn't swallow errors).
  - `sanitize_scenario_name(name: str) -> str` - turns a user-typed name
    into a safe filename stem (no extension), e.g. stripping/replacing
    characters invalid in a Windows path.

Each `emitters` entry (already-plain-dict, built by the caller from a
`MapMarker` plus an optional route block) has this shape - `validate_scenario_dict`
checks these fields:

```python
{
    "kind": "emitter_airborne",  # one of MarkerKind's .value strings
    "name": "E1",
    "lat": 12.9, "lon": 77.5,
    "range_km": 40.0,  # or None
    "mast_height_agl_m": None,  # or a float
    "radar_preset_id": "generic_search_radar",  # or None
    "eoir_sensor_preset_id": None,
    "route": {  # or None
        "mode": "pattern",  # or "waypoints"
        # mode == "pattern":
        "pattern_kind": "circle",  # "circle"/"racetrack"/"figure8"/"custom"
        "params": {...},  # the EXACT flat dict _on_pattern_start_requested
                           # was called with, passed straight back into it
                           # on load. For circle/racetrack/figure8 this
                           # MUST include "center_lat"/"center_lon" (read
                           # directly by _pattern_waypoints/_pattern_flight_path
                           # - confirmed against their real code, not
                           # guessed) alongside the per-kind size field
                           # (a circle uses "diameter_km", NOT "radius_km")
                           # plus altitude_ft/speed_kt/repeat/teleport. For
                           # "custom" it's params["waypoints"] instead of a
                           # center+size. route_intent_from_state (Task 2)
                           # already produces this correctly since it's
                           # exactly state["pattern_params"] verbatim - no
                           # separate center/size handling needed here.
        # mode == "waypoints":
        "points": [[12.9, 77.5], [13.0, 77.6]],
        "repeat": True,
        "speed_kt": 180.0,
    },
}
```

- [ ] **Step 1: Write the failing test**

Create `scratch_test_scenario_model.py` at the repo root (throwaway, not
committed):

```python
"""Throwaway verification for fgcore/mapping/scenario.py - deleted after
passing. Run: python scratch_test_scenario_model.py"""
import json
import os
import tempfile

from fgcore.mapping.scenario import (
    SCHEMA_VERSION,
    build_scenario_dict,
    sanitize_scenario_name,
    save_scenario_file,
    load_scenario_file,
    validate_scenario_dict,
)

# -- build_scenario_dict: the four pieces from the spec's example ----------
emitter_pattern = {
    "kind": "emitter_airborne", "name": "E1", "lat": 12.9, "lon": 77.5,
    "range_km": 40.0, "mast_height_agl_m": None,
    "radar_preset_id": "generic_search_radar", "eoir_sensor_preset_id": None,
    "route": {
        "mode": "pattern", "pattern_kind": "circle",
        "params": {
            "diameter_km": 20.0, "center_lat": 12.9, "center_lon": 77.5,
            "altitude_ft": 8000.0, "speed_kt": 220.0, "repeat": True, "teleport": False,
        },
    },
}
emitter_waypoints = {
    "kind": "emitter_airborne", "name": "E2", "lat": 13.0, "lon": 77.6,
    "range_km": None, "mast_height_agl_m": None,
    "radar_preset_id": None, "eoir_sensor_preset_id": "generic_eo_sensor",
    "route": {"mode": "waypoints", "points": [[13.1, 77.7], [13.2, 77.8]], "repeat": False, "speed_kt": 150.0},
}
emitter_static = {
    "kind": "emitter_static", "name": "E3", "lat": 13.1, "lon": 77.3,
    "range_km": 25.0, "mast_height_agl_m": 30.0,
    "radar_preset_id": None, "eoir_sensor_preset_id": None, "route": None,
}
sut = {"lat": 12.97, "lon": 77.59, "altitude_ft": 5000.0, "heading_deg": 90.0, "speed_kt": 180.0, "teleport": True}
background = {"image_path": "C:/maps/karnataka.tif", "min_lat": 11.5, "max_lat": 18.5, "min_lon": 74.0, "max_lon": 78.6}

data = build_scenario_dict("Karnataka patrol demo", [emitter_pattern, emitter_waypoints, emitter_static], sut, background)
assert data["schema_version"] == SCHEMA_VERSION
assert data["name"] == "Karnataka patrol demo"
assert len(data["emitters"]) == 3
assert data["sut"] == sut
assert data["background"] == background
assert validate_scenario_dict(data) == [], validate_scenario_dict(data)

# background/sut omitted entirely, not null
data_no_extras = build_scenario_dict("Blank", [], None, None)
assert "background" not in data_no_extras
assert "sut" not in data_no_extras
assert validate_scenario_dict(data_no_extras) == []

# -- validate_scenario_dict: every rejection case the spec calls out -------
assert validate_scenario_dict("not a dict")  # non-dict input
assert validate_scenario_dict({"schema_version": 999, "name": "x", "emitters": []})  # unknown schema_version
assert validate_scenario_dict({"schema_version": 1, "name": "x"})  # missing "emitters"
assert validate_scenario_dict({"schema_version": 1, "name": "x", "emitters": [{"kind": "not_a_real_kind", "name": "e", "lat": 0, "lon": 0}]})
assert validate_scenario_dict({"schema_version": 1, "name": "x", "emitters": [{"kind": "emitter_static", "name": "e", "lat": 999, "lon": 0}]})  # out-of-range lat
assert validate_scenario_dict({"schema_version": 1, "name": "x", "emitters": [{"kind": "emitter_static", "name": "e", "lat": 0, "lon": -999}]})  # out-of-range lon

# -- sanitize_scenario_name -------------------------------------------------
assert sanitize_scenario_name("Karnataka patrol demo") == "Karnataka patrol demo"
assert ":" not in sanitize_scenario_name("bad:name?.json")
assert "/" not in sanitize_scenario_name("a/b\\c")

# -- save/load round trip, including a stale-preset load scenario ----------
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "test.json")
    save_scenario_file(path, data)
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    assert raw["name"] == "Karnataka patrol demo"
    loaded = load_scenario_file(path)
    assert loaded == data

    # malformed JSON
    bad_path = os.path.join(tmp, "bad.json")
    with open(bad_path, "w", encoding="utf-8") as f:
        f.write("{not valid json")
    try:
        load_scenario_file(bad_path)
        assert False, "should have raised on malformed JSON"
    except json.JSONDecodeError:
        pass

print("scenario.py: ALL CHECKS PASSED")
```

- [ ] **Step 2: Run it to confirm it fails**

Run: `python scratch_test_scenario_model.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.mapping.scenario'`
(the module doesn't exist yet).

- [ ] **Step 3: Implement `fgcore/mapping/scenario.py`**

```python
"""Scenario save/load: a scenario is a named, reloadable snapshot of the
map's current state (emitters + presets, each airborne emitter's route/
pattern, the SUT's starting state, the loaded background) saved as one
JSON file under scenarios/.

Deliberately plain Python with no Qt/PySide6 import - this module owns
the schema, validation, and file I/O only. fgcore/gui/main_window.py owns
gathering live state into this shape on Save and reconstructing it by
calling its own existing entry points on Load (see this project's design
spec, docs/superpowers/specs/2026-10-18-scenario-save-load-design.md,
for why loading must drive those same live code paths rather than a
parallel "scenario replay" implementation - that's what makes a loaded
scenario automatically get the same real LOS/detection math live mode
has).
"""

import json
import re

from fgcore.mapping.models import MarkerKind

SCHEMA_VERSION = 1

_VALID_KINDS = {kind.value for kind in MarkerKind}
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]')


def sanitize_scenario_name(name: str) -> str:
    """A user-typed scenario name -> a safe filename stem (no extension).
    Strips characters Windows path components can't contain; collapses
    to "scenario" if nothing printable survives, so a save never silently
    produces an empty filename."""
    cleaned = _INVALID_FILENAME_CHARS.sub("", name).strip()
    return cleaned or "scenario"


def build_scenario_dict(name: str, emitters: list[dict], sut: dict | None, background: dict | None) -> dict:
    """emitters is already a list of plain dicts (see this module's own
    docstring for the shape) - building MapMarker-to-dict conversion is
    the caller's (MainWindow's) job, since it needs live app state this
    module deliberately doesn't depend on. sut/background are omitted
    entirely (not stored as null) when there's nothing to save - see the
    design spec's own "sut is always present... simply omits teleport"
    vs. background being entirely absent distinction."""
    data: dict = {"schema_version": SCHEMA_VERSION, "name": name, "emitters": emitters}
    if sut is not None:
        data["sut"] = sut
    if background is not None:
        data["background"] = background
    return data


def validate_scenario_dict(data: object) -> list[str]:
    """Returns every validation error found (not just the first), so a
    single bad scenario file's report is useful in one pass. Empty list
    means data is safe to act on. Never raises - a malformed/wrong-typed
    value anywhere just becomes one more entry in the returned list."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["scenario file is not a JSON object"]

    schema_version = data.get("schema_version")
    if schema_version != SCHEMA_VERSION:
        errors.append(f"unsupported schema_version: {schema_version!r} (this version of FlightCore understands {SCHEMA_VERSION})")

    if not isinstance(data.get("name"), str):
        errors.append("missing or non-string 'name'")

    emitters = data.get("emitters")
    if not isinstance(emitters, list):
        errors.append("missing or non-list 'emitters'")
        emitters = []
    for index, emitter in enumerate(emitters):
        errors.extend(_validate_emitter(emitter, index))

    sut = data.get("sut")
    if sut is not None:
        errors.extend(_validate_latlon(sut, "sut"))

    background = data.get("background")
    if background is not None and not isinstance(background, dict):
        errors.append("'background' must be an object")

    return errors


def _validate_emitter(emitter: object, index: int) -> list[str]:
    prefix = f"emitters[{index}]"
    if not isinstance(emitter, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    kind = emitter.get("kind")
    if kind not in _VALID_KINDS:
        errors.append(f"{prefix}: unknown kind {kind!r}")
    errors.extend(_validate_latlon(emitter, prefix))
    return errors


def _validate_latlon(obj: dict, prefix: str) -> list[str]:
    errors = []
    lat = obj.get("lat")
    lon = obj.get("lon")
    if not isinstance(lat, (int, float)) or not (-90.0 <= lat <= 90.0):
        errors.append(f"{prefix}: lat out of range or missing: {lat!r}")
    if not isinstance(lon, (int, float)) or not (-180.0 <= lon <= 180.0):
        errors.append(f"{prefix}: lon out of range or missing: {lon!r}")
    return errors


def save_scenario_file(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_scenario_file(path: str) -> dict:
    """Raises json.JSONDecodeError on malformed JSON, OSError if the file
    can't be read - the caller (MainWindow's load handler) is responsible
    for catching these and showing a message, not this function."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)
```

- [ ] **Step 4: Run it again to confirm it passes**

Run: `python scratch_test_scenario_model.py`
Expected: `scenario.py: ALL CHECKS PASSED`

- [ ] **Step 5: Delete the throwaway script and commit**

```bash
rm scratch_test_scenario_model.py
git add fgcore/mapping/scenario.py
git commit -m "feat: scenario save/load data model, validation, and file I/O"
```

---

### Task 2: Route-intent extraction from live airborne-emitter state

**Files:**
- Modify: `fgcore/gui/main_window.py:3379-3439` (`_on_pattern_start_requested`)
- Create: pure function in `fgcore/mapping/scenario.py` (same file as Task 1)
- Test: throwaway script, deleted after passing

**Interfaces:**
- Consumes: nothing from Task 1 beyond the file existing.
- Produces: `route_intent_from_state(state: dict) -> dict | None` - added
  to `fgcore/mapping/scenario.py`. Later tasks (3) call this once per
  airborne emitter's `_airborne_emitter_state[marker_id]` entry to build
  that emitter's `route` block.

**Why this task exists:** `_airborne_emitter_state[marker_id]` already
stores almost everything needed to describe "what route/pattern is this
emitter flying" in saveable form - `pattern_params` (the raw dict passed
to `_pattern_start_requested`, including the full waypoint list for
`kind == "custom"` - see `_pattern_waypoints`'s own docstring at
`main_window.py:401`) and `pending_route_waypoints`/`route_repeat`/
`route_speed_kt` for an Emitters-tab-built custom route. The ONE missing
piece: `_on_pattern_start_requested` never stores the raw `kind` string
("circle"/"racetrack"/"figure8"/"custom") it was called with, only
`pattern_kind_label` (a display string). Fixed by storing it under a new
key, `pattern_kind`.

- [ ] **Step 1: Add the one missing field**

In `fgcore/gui/main_window.py`, find `_on_pattern_start_requested`'s
`state.update(...)` call (around line 3421). Add `pattern_kind=kind` to
it:

```python
        state.update(
            segments=segments, route_index=0, route_repeat=repeat, route_speed_kt=speed_kt, speed_kt=speed_kt,
            path_start_lat=start_lat, path_start_lon=start_lon, path_start_heading_deg=start_heading_deg,
            path_start_time=time.monotonic(),
            pattern_kind_label=kind_label, pattern_center_lat=center_lat, pattern_center_lon=center_lon,
            pattern_dims_text=dims_text,
            pattern_kind=kind,  # <-- new: the raw kind string, needed to
                                 # reconstruct this route on scenario load
                                 # (pattern_kind_label is a display string,
                                 # not necessarily the same text).
            pattern_params=dict(params),
            pattern_running=True,
        )
```

- [ ] **Step 2: Write the failing test**

Create `scratch_test_route_intent.py` at the repo root:

```python
"""Throwaway verification for route_intent_from_state - deleted after
passing. Run: python scratch_test_route_intent.py"""
from fgcore.mapping.scenario import route_intent_from_state

# A pattern-flying emitter's state (the shape _on_pattern_start_requested
# now produces after Task 2's one-line fix).
pattern_state = {
    "segments": ["<opaque Segment objects, not relevant here>"],
    "pattern_running": True,
    "pattern_kind": "circle",
    "pattern_kind_label": "Circle",
    "pattern_params": {
        "diameter_km": 20.0, "center_lat": 12.9, "center_lon": 77.5,
        "altitude_ft": 8000.0, "speed_kt": 220.0, "repeat": True, "teleport": False,
    },
}
intent = route_intent_from_state(pattern_state)
assert intent == {"mode": "pattern", "pattern_kind": "circle", "params": pattern_state["pattern_params"]}, intent

# A custom-waypoint-route emitter's state (_on_airborne_route_set/_start's shape).
waypoint_state = {
    "segments": ["<opaque>"],
    "pattern_running": False,
    "pending_route_waypoints": [(13.1, 77.7), (13.2, 77.8)],
    "route_repeat": False,
    "route_speed_kt": 150.0,
}
intent = route_intent_from_state(waypoint_state)
assert intent == {"mode": "waypoints", "points": [[13.1, 77.7], [13.2, 77.8]], "repeat": False, "speed_kt": 150.0}, intent

# A manually-controlled emitter (no route/pattern at all) - segments is
# None, nothing else set.
manual_state = {"segments": None, "pattern_running": False}
assert route_intent_from_state(manual_state) is None

# A STOPPED pattern (segments cleared by _on_airborne_route_stop, but
# pattern_kind/pattern_params never cleared - see that function's own
# "pattern_kind_label is never cleared" comment) must NOT be reported as
# an active route - segments is the real "is this flying right now" signal.
stopped_state = {
    "segments": None, "pattern_running": False,
    "pattern_kind": "circle", "pattern_params": {"radius_km": 10.0},
}
assert route_intent_from_state(stopped_state) is None

print("route_intent_from_state: ALL CHECKS PASSED")
```

- [ ] **Step 3: Run it to confirm it fails**

Run: `python scratch_test_route_intent.py`
Expected: `ImportError: cannot import name 'route_intent_from_state'`

- [ ] **Step 4: Implement `route_intent_from_state`**

Append to `fgcore/mapping/scenario.py`:

```python
def route_intent_from_state(state: dict) -> dict | None:
    """Reads one airborne emitter's live _airborne_emitter_state entry
    (fgcore/gui/main_window.py) and returns its route/pattern in
    saveable form, or None if it isn't currently flying one.

    segments is the "is this actually flying right now" signal (not
    pattern_running/pattern_kind - see _on_airborne_route_stop's own
    comment: pattern_kind/pattern_params are never cleared when a
    pattern stops, so checking them alone would report a stopped
    pattern as still active)."""
    if state.get("segments") is None:
        return None
    if state.get("pattern_running") and state.get("pattern_kind") is not None:
        return {"mode": "pattern", "pattern_kind": state["pattern_kind"], "params": state.get("pattern_params") or {}}
    waypoints = state.get("pending_route_waypoints")
    if waypoints:
        return {
            "mode": "waypoints",
            "points": [[lat, lon] for lat, lon in waypoints],
            "repeat": bool(state.get("route_repeat", False)),
            "speed_kt": float(state.get("route_speed_kt", 0.0)),
        }
    return None
```

- [ ] **Step 5: Run it again to confirm it passes**

Run: `python scratch_test_route_intent.py`
Expected: `route_intent_from_state: ALL CHECKS PASSED`

- [ ] **Step 6: Delete the throwaway script and commit**

```bash
rm scratch_test_route_intent.py
git add fgcore/mapping/scenario.py fgcore/gui/main_window.py
git commit -m "feat: track raw pattern kind + extract route intent for scenario save"
```

---

### Task 3: Save Scenario - UI button and MainWindow wiring

**Files:**
- Modify: `fgcore/gui/widgets/map_panel.py` (toolbar button + name prompt + new signal)
- Modify: `fgcore/gui/main_window.py` (handler that gathers state and writes the file)

**Interfaces:**
- Consumes: `fgcore.mapping.scenario.build_scenario_dict`,
  `save_scenario_file`, `sanitize_scenario_name` (Task 1);
  `route_intent_from_state` (Task 2).
- Produces: `MapPanel.scenario_save_requested` signal (`str`, the
  user-typed name) - `MainWindow._on_scenario_save_requested` connects to
  it.

- [ ] **Step 1: Add the button + signal to `MapPanel`**

In `fgcore/gui/widgets/map_panel.py`, near the existing `Load Map...`/
`Clear Map` buttons (the same toolbar section - read that code first to
match its exact construction pattern), add:

```python
    scenario_save_requested = Signal(str)  # scenario name, as typed
    scenario_load_requested = Signal(str)  # absolute path to the chosen .json file
```

as class-level signals alongside `background_changed` and friends, and in
the toolbar construction (find where `self._load_map_btn`/
`self._clear_map_btn` are built and added):

```python
        self._save_scenario_btn = QPushButton("Save Scenario...")
        self._save_scenario_btn.clicked.connect(self._on_save_scenario_clicked)
        self._load_scenario_btn = QPushButton("Load Scenario...")
        self._load_scenario_btn.clicked.connect(self._on_load_scenario_clicked)
```

and add both to the same toolbar layout the Load Map/Clear Map buttons
are added to (match the exact `map_toolbar.addWidget(...)` pattern
already there).

Add the two handlers (near `_on_load_map_clicked`):

```python
    def _on_save_scenario_clicked(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Scenario", "Scenario name:")
        if not ok or not name.strip():
            return
        self.scenario_save_requested.emit(name.strip())

    def _on_load_scenario_clicked(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load Scenario", "scenarios", "Scenario files (*.json)")
        if not path:
            return
        self.scenario_load_requested.emit(path)
```

`QInputDialog` is already imported in this file (confirmed by direct
grep - it's already used the same way at line 251's "Add Waypoint" name
prompt, `QInputDialog.getText(self, "Add Waypoint", "Name this
waypoint:", text="Waypoint")` - match that exact calling convention).

- [ ] **Step 2: Connect the signal in `MainWindow`**

In `fgcore/gui/main_window.py`, find where other `self._map_panel.*`
signals are connected (e.g. `self._map_panel.background_changed.connect(...)`
around line 1120) and add:

```python
        self._map_panel.scenario_save_requested.connect(self._on_scenario_save_requested)
        self._map_panel.scenario_load_requested.connect(self._on_scenario_load_requested)
```

- [ ] **Step 3: Implement `_on_scenario_save_requested`**

Add near `_on_background_changed`:

```python
    def _on_scenario_save_requested(self, name: str) -> None:
        emitters = []
        for marker in self._marker_store.load_all():
            route = None
            if marker.kind is MarkerKind.EMITTER_AIRBORNE and marker.id is not None:
                state = self._airborne_emitter_state.get(marker.id)
                if state is not None:
                    route = route_intent_from_state(state)
            emitters.append({
                "kind": marker.kind.value, "name": marker.name, "lat": marker.lat, "lon": marker.lon,
                "range_km": marker.range_km, "mast_height_agl_m": marker.mast_height_agl_m,
                "radar_preset_id": marker.radar_preset_id, "eoir_sensor_preset_id": marker.eoir_sensor_preset_id,
                "route": route,
            })

        sut = None
        if self._last_aircraft_position is not None:
            lat, lon = self._last_aircraft_position
            sut = {
                "lat": lat, "lon": lon,
                "altitude_ft": self._last_aircraft_altitude_ft or 0.0,
                "heading_deg": self._last_aircraft_heading_deg or 0.0,
                "speed_kt": self._last_aircraft_groundspeed_kt or 0.0,
                "teleport": True,
            }

        background_row = self._background_store.load()
        background = None
        if background_row is not None:
            background = {
                "image_path": background_row.image_path, "min_lat": background_row.min_lat,
                "max_lat": background_row.max_lat, "min_lon": background_row.min_lon, "max_lon": background_row.max_lon,
            }

        data = build_scenario_dict(name, emitters, sut, background)
        os.makedirs("scenarios", exist_ok=True)
        filename = sanitize_scenario_name(name)
        path = os.path.join("scenarios", f"{filename}.json")
        if os.path.exists(path):
            reply = QMessageBox.question(
                self, "Overwrite scenario?", f'A scenario named "{filename}" already exists. Overwrite it?',
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        try:
            save_scenario_file(path, data)
        except OSError as exc:
            QMessageBox.critical(self, "Save Scenario failed", str(exc))
            return
        self.statusBar().showMessage(f"Scenario saved to {path}", 5000)
```

Add these imports at the top of `main_window.py` - confirmed by direct
grep that NEITHER `os` nor `fgcore.mapping.scenario` is already imported
there (don't assume `os` is already pulled in by a large file like this
one - it genuinely isn't):

```python
import os
from fgcore.mapping.scenario import build_scenario_dict, route_intent_from_state, sanitize_scenario_name, save_scenario_file
```

- [ ] **Step 4: Manual smoke test**

This step is GUI-driven (a button click + a name dialog), not
script-testable in isolation - run the actual app
(`python main.py`), place at least one static emitter and one
pattern-flying airborne emitter, click **Save Scenario...**, type a name,
confirm `scenarios/<name>.json` is created and its content (open it in a
text editor) matches what's on the map - the emitter list, the pattern's
`route` block with real `pattern_kind`/`params`.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py
git commit -m "feat: Save Scenario button writes the current map state to a JSON file"
```

---

### Task 4: Load Scenario - validate first, then drive live entry points

**Files:**
- Modify: `fgcore/gui/main_window.py` (handler that validates, clears, and reconstructs)

**Interfaces:**
- Consumes: `fgcore.mapping.scenario.load_scenario_file`,
  `validate_scenario_dict` (Task 1); `MarkerKind` (already imported in
  `main_window.py`).

- [ ] **Step 1: Implement `_on_scenario_load_requested`**

Add near `_on_scenario_save_requested`:

```python
    def _on_scenario_load_requested(self, path: str) -> None:
        try:
            data = load_scenario_file(path)
        except (OSError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Load Scenario failed", f"Could not read {path}:\n{exc}")
            return

        errors = validate_scenario_dict(data)
        if errors:
            QMessageBox.critical(self, "Load Scenario failed", "This scenario file is invalid:\n\n" + "\n".join(errors))
            return

        # Validated - safe to mutate the live map now. Same wipe startup
        # already does (see MainWindow.__init__'s own comment on
        # self._marker_store.remove_all()).
        self._marker_store.remove_all()
        self._refresh_markers()

        for emitter in data["emitters"]:
            kind = MarkerKind(emitter["kind"])
            route = emitter.get("route")

            # A "pattern" route is reconstructed by _on_pattern_start_requested
            # alone, the SAME entry point a live "Fly Pattern Here" uses -
            # it creates its OWN marker (name "<Kind> Pattern", position at
            # the pattern's own start point, computed from route["params"]),
            # not one built from this emitter's saved lat/lon/name. Calling
            # _on_emitter_added here too would create a stray SECOND marker
            # for the same scenario entry. This loses nothing real:
            # _on_pattern_start_requested's marker never carries a radar/
            # EOIR preset or range/mast-height in LIVE mode either (read
            # its body - MapMarker(...) there sets neither) - a pattern-
            # flown emitter's saved preset/range fields are already always
            # None by construction, on both the save and load side, so
            # skipping them here matches live mode exactly rather than
            # losing data.
            if route is not None and route["mode"] == "pattern":
                self._on_pattern_start_requested(route["pattern_kind"], route["params"])
                continue

            radar_preset_id = emitter.get("radar_preset_id")
            if radar_preset_id is not None and radar_preset_id not in RADAR_PRESETS:
                radar_preset_id = None  # stale reference - skip just this field, keep the emitter
            eoir_sensor_preset_id = emitter.get("eoir_sensor_preset_id")
            if eoir_sensor_preset_id is not None and eoir_sensor_preset_id not in EOIR_SENSOR_PRESETS:
                eoir_sensor_preset_id = None

            self._on_emitter_added(
                emitter["lat"], emitter["lon"], kind, emitter["name"],
                emitter.get("range_km"), emitter.get("mast_height_agl_m"),
                radar_preset_id, eoir_sensor_preset_id,
            )

            if route is None or kind is not MarkerKind.EMITTER_AIRBORNE:
                continue
            # The marker _on_emitter_added just created is the most
            # recently added one - re-read it from the store rather than
            # guessing an id, since _on_emitter_added doesn't return the
            # marker it created.
            marker_id = self._marker_store.load_all()[-1].id
            if marker_id is None:
                continue
            if route["mode"] == "waypoints":
                points = [tuple(p) for p in route["points"]]
                self._on_airborne_route_set(marker_id, points, route["repeat"], route["speed_kt"])
                self._on_airborne_route_start(marker_id)

        background = data.get("background")
        if background is not None:
            bounds = {k: background[k] for k in ("min_lat", "max_lat", "min_lon", "max_lon")}
            try:
                self._map_panel.map_view.set_background_image(background["image_path"], bounds)
                self._background_store.save(MapBackground(image_path=background["image_path"], **bounds))
            except ValueError as exc:
                QMessageBox.warning(self, "Scenario loaded with a warning", f"Could not load the scenario's background image:\n{exc}")

        sut = data.get("sut")
        if sut is not None and sut.get("teleport") and self._autopilot is not None:
            self._autopilot.reposition_aircraft(sut["lat"], sut["lon"], sut["altitude_ft"], sut["heading_deg"], sut["speed_kt"])

        self.statusBar().showMessage(f"Scenario loaded from {path}", 5000)
```

Add these imports at the top of `main_window.py`. Confirmed by direct
grep: `RADAR_PRESETS`/`EOIR_SENSOR_PRESETS` (line 98/101) and
`MapBackground` (line 105) are ALREADY imported - don't duplicate them.
`json` is NOT already imported anywhere in this file - it genuinely
needs adding, same as `os` did in Task 3:

```python
import json
from fgcore.mapping.scenario import load_scenario_file, validate_scenario_dict
```

- [ ] **Step 2: Manual smoke test**

Run the app, load the scenario file saved in Task 3's smoke test, confirm
the static emitter and the pattern-flying emitter both reappear at the
correct position with the correct preset, and the pattern-flying one is
actually flying (visible motion on the map / RWR-relevant state) rather
than sitting still.

- [ ] **Step 3: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: Load Scenario validates then reconstructs via live entry points"
```

---

### Task 5: Real save-then-load round-trip verification

**Files:**
- Test: throwaway script, deleted after passing

**Interfaces:**
- Consumes: everything from Tasks 1-4.

This is the test the design spec calls out explicitly: the GUI-wiring
half is hard to script in isolation, but a real save-then-load round
trip through `MainWindow` itself is exactly what must be traced/
simulated before this sub-project is considered done - not just reading
the diff.

- [ ] **Step 1: Write and run a real round-trip script**

Create `scratch_test_scenario_roundtrip.py` at the repo root. This drives
a real `MainWindow` instance (under a real `QApplication`, no live
FlightGear connection - `self._autopilot is None` is already handled
throughout the methods this touches):

```python
"""Real save-then-load round trip through MainWindow itself - throwaway,
deleted after passing. Run: python scratch_test_scenario_roundtrip.py"""
import os
import sys
import tempfile

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from fgcore.gui.main_window import MainWindow
from fgcore.mapping.models import MarkerKind

with tempfile.TemporaryDirectory() as tmp:
    db_path = os.path.join(tmp, "test.sqlite3")
    win = MainWindow(db_path=db_path)  # check the real constructor signature first - adjust if it differs

    # Place a static emitter, an airborne emitter flying a circle pattern,
    # and an airborne emitter flying a custom waypoint route.
    win._on_emitter_added(13.1, 77.3, MarkerKind.EMITTER_STATIC, "StaticOne", 25.0, 30.0, None, None)
    win._on_pattern_start_requested("circle", {
        "diameter_km": 20.0, "center_lat": 13.1, "center_lon": 77.3,
        "altitude_ft": 8000.0, "speed_kt": 220.0, "repeat": True, "teleport": False,
    })
    win._on_emitter_added(13.0, 77.6, MarkerKind.EMITTER_AIRBORNE, "RouteOne", None, None, None, None)
    route_marker_id = win._marker_store.load_all()[-1].id
    win._on_airborne_route_set(route_marker_id, [(13.1, 77.7), (13.2, 77.8)], False, 150.0)
    win._on_airborne_route_start(route_marker_id)

    before = sorted((m.kind.value, m.name, round(m.lat, 4), round(m.lon, 4)) for m in win._marker_store.load_all())
    assert len(before) == 3, before

    os.chdir(tmp)  # scenarios/ is created relative to cwd - isolate this test's writes
    win._on_scenario_save_requested("roundtrip-test")
    saved_path = os.path.join(tmp, "scenarios", "roundtrip-test.json")
    assert os.path.exists(saved_path), "scenario file was not written"

    win._on_scenario_load_requested(saved_path)
    after = sorted((m.kind.value, m.name, round(m.lat, 4), round(m.lon, 4)) for m in win._marker_store.load_all())

    # The pattern-mode emitter is recreated by _on_pattern_start_requested
    # under its own generated name ("Circle Pattern"), not "StaticOne"'s
    # sibling - compare kind+position sets, not exact name-for-name, since
    # Task 4's note about the pattern path creating its own marker means
    # names for that one emitter won't round-trip identically. Static and
    # waypoint-route emitters' names DO round-trip exactly.
    before_kinds = sorted(k for k, _, _, _ in before)
    after_kinds = sorted(k for k, _, _, _ in after)
    assert before_kinds == after_kinds, (before_kinds, after_kinds)
    assert len(after) == 3, after

    # Confirm the pattern-flying emitter is actually flying again after
    # load, not just present as a static marker.
    pattern_marker = next(m for m in win._marker_store.load_all() if m.name == "Circle Pattern")
    pattern_state = win._airborne_emitter_state[pattern_marker.id]
    assert pattern_state["segments"] is not None, "loaded pattern emitter is not flying"

    # Confirm the waypoint-route emitter's route survived the round trip.
    route_marker = next(m for m in win._marker_store.load_all() if m.name == "RouteOne")
    route_state = win._airborne_emitter_state[route_marker.id]
    assert route_state["segments"] is not None, "loaded waypoint-route emitter is not flying"
    assert route_state.get("pending_route_waypoints") == [(13.1, 77.7), (13.2, 77.8)], route_state.get("pending_route_waypoints")

print("scenario save/load round trip: ALL CHECKS PASSED")
```

Run it, and if `MainWindow`'s real constructor signature doesn't match
the placeholder call above (it almost certainly takes different/more
arguments - check `fgcore/gui/main_window.py`'s actual `__init__` and
whatever existing throwaway scripts in this project's git history
already show how to stand one up headlessly), fix the script to match
reality before trusting its result - this script's whole job is to catch
real integration bugs, so it must actually construct a real, working
`MainWindow`, not a guess.

Run: `python scratch_test_scenario_roundtrip.py`
Expected: `scenario save/load round trip: ALL CHECKS PASSED`

If anything fails, that's a real bug in Tasks 3/4's wiring - fix it there
(not by weakening this test) and re-run until it genuinely passes.

- [ ] **Step 2: Delete the throwaway script**

```bash
rm scratch_test_scenario_roundtrip.py
```

(Nothing to commit - this step verifies Tasks 1-4's own commits are
correct; it doesn't introduce new production code of its own.)

---

## Final Notes

- `scenarios/` needs to exist (created on first save via `os.makedirs(...,
  exist_ok=True)` in Task 3) but user-saved scenario files themselves
  aren't meant to be committed - add `scenarios/` to `.gitignore` with a
  comment matching this project's existing style for similar "local data,
  not source" entries (see `fgcore/models3d/custom/`'s own entry).
  Sub-project 5 (built-in scenario templates) will need to commit
  SPECIFIC scenario files later despite this - resolve that overlap when
  that sub-project actually starts (e.g. a `scenarios/templates/`
  subfolder exception), not now.
- Update `progress/PROGRESS_LOG.md` and `progress/HOW_TO_USE.md` once this
  plan's tasks are all complete and reviewed, per this project's standing
  "always update docs" convention - not a separate task here, folded into
  wrap-up the same way every other sub-project in this project has done it.
