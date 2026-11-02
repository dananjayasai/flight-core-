# Scenario Setup Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace FlightCore's cluttered single-screen startup with a dedicated setup window (mode choice + a drag-and-drop options tree next to the map), auto-launch FlightGear paused-in-air on startup, and add three new flight patterns (Straight-Line Run, Standoff Orbit, S-Turn).

**Architecture:** A new `ScenarioSetupWindow` is shown instead of `MainWindow` at app startup. It auto-launches FlightGear and freezes it, lets the user pick Live/Simulation and (in Simulation) build a scenario via a new `ScenarioOptionsTree` next to the existing `MapPanel` (reused wholesale), then hands off to `MainWindow` (unchanged for Live Mode; pre-populated for Simulation). Two new pattern kinds slot into the existing data-driven pattern dictionaries in `patterns_panel.py`; a third (Straight-Line Run) needs no new pattern kind at all.

**Tech Stack:** PySide6/Qt (QTreeWidget, QDrag, QMainWindow), existing telnet-based `AutopilotController`/`FlightGearLauncher`.

**Spec:** `docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md`

## Global Constraints

- No automated test suite in this project - verification is real, throwaway Python scripts (assert + pass marker) run via `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 <script>` for anything touching Qt widgets, deleted after use. Non-Qt pure functions can run with plain `py -3.14 <script>`.
- Reuse, never rebuild: `MapPanel` wholesale; `fgcore/mapping/scenario.py`'s save/load/validate as-is plus two new `_VALID_PATTERN_KINDS` entries; `EmitterPalettePanel`'s drag (`QDrag`/`EMITTER_DRAG_MIME_TYPE`) and click-to-arm mechanisms, generalized onto tree items; `PatternsPanel`'s existing `_PatternCard`/`MapPatternParamsDialog`/`DIMENSION_FIELD_SPECS`/`DEFAULT_PATTERN_DIMENSIONS`/`PATTERN_KIND_TITLES` machinery (already data-driven per kind - confirmed by reading the code, not guessed); `circle_flight_path()`/`waypoints_to_segments()` unchanged; `FlightGearLauncher.launch()`/`AutopilotController.reposition_aircraft()`'s freeze-bracket pattern; `MainWindow._on_scenario_load_requested`'s existing code path as the only way a built/loaded scenario reaches the live map.
- `/sim/freeze/master` is confirmed unused anywhere else in this project (only `/sim/freeze/position` and `/sim/freeze/fuel` are currently toggled) - safe to adopt for the new full-pause feature.
- `MainWindow._live_mode_button`/`_simulation_mode_button` are confirmed used only inside `_build_mode_toggle_row`/`_on_app_mode_toggled` (verified by grep) - safe to delete both methods wholesale once their logic moves.
- Every new pattern-kind formula must be verified against a hand-worked example before trusting it (same standard `compute_aoa_deg`/`circle_flight_path` already document) - this plan's S-Turn task includes the worked example.
- End every commit message with `Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>`.
- Update `progress/PROGRESS_LOG.md` (newest entry at top) and `progress/HOW_TO_USE.md` (current-behavior only) as part of the final task - standing project rule, not optional.

---

### Task 1: `s_turn_flight_path()` + new pattern kinds in `scenario.py`'s allow-list

**Files:**
- Modify: `fgcore/mapping/emitters.py` (add function after `figure8_flight_path`, ~line 1200)
- Modify: `fgcore/mapping/scenario.py:35` (`_VALID_PATTERN_KINDS`)
- Test: throwaway script in the scratchpad directory

**Interfaces:**
- Produces: `s_turn_flight_path(start_lat: float, start_lon: float, base_heading_deg: float, sweep_deg: float, radius_km: float, repeat_count: int) -> tuple[float, float, float, list[Segment]]` - same return shape as `circle_flight_path`/`racetrack_flight_path`/`figure8_flight_path`.
- Consumes: `Segment` dataclass (`fgcore/mapping/emitters.py`, fields `kind: str`, `heading_deg: float`, `distance_km: float = 0.0`, `radius_km: float = 0.0`, `turn_deg: float = 0.0`; positive `turn_deg` = right/clockwise, negative = left/counter-clockwise).

- [ ] **Step 1: Write the failing test**

Create `s_turn_test.py` in the scratchpad directory (get the exact path from your `Environment` block's "Scratchpad directory" line):

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from fgcore.mapping.emitters import s_turn_flight_path, sample_flight_path

# Hand-worked: base=0, sweep=30, one cycle is 4 arcs [+30, -60, +60, -30],
# heading trace 0 -> 30 -> -30 -> 30 -> 0 - returns exactly to base, so a
# second cycle must repeat the identical trace with zero net drift.
start_lat, start_lon, start_heading, segments = s_turn_flight_path(
    10.0, 77.0, base_heading_deg=0.0, sweep_deg=30.0, radius_km=5.0, repeat_count=2,
)
assert start_lat == 10.0 and start_lon == 77.0
assert start_heading == 0.0
assert len(segments) == 8, f"expected 4 arcs per cycle x 2 cycles = 8, got {len(segments)}"

expected_turns = [30.0, -60.0, 60.0, -30.0, 30.0, -60.0, 60.0, -30.0]
actual_turns = [seg.turn_deg for seg in segments]
assert actual_turns == expected_turns, f"{actual_turns} != {expected_turns}"

expected_headings_at_start = [0.0, 30.0, -30.0, 30.0, 0.0, 30.0, -30.0, 30.0]
actual_headings = [seg.heading_deg for seg in segments]
assert actual_headings == expected_headings_at_start, f"{actual_headings} != {expected_headings_at_start}"

# Every arc shares the same radius - a weave, not a spiral.
assert all(seg.kind == "arc" and seg.radius_km == 5.0 for seg in segments)

# sample_flight_path must actually trace it without raising (real
# downstream consumer every other pattern kind already uses for
# rendering/live-table display).
points = sample_flight_path(start_lat, start_lon, start_heading, segments)
assert len(points) > 8

print("S_TURN_HAND_VERIFIED_OK")
```

- [ ] **Step 2: Run it to confirm it fails**

Run: `py -3.14 "<scratchpad>/s_turn_test.py"`
Expected: `ImportError: cannot import name 's_turn_flight_path'`

- [ ] **Step 3: Implement `s_turn_flight_path`**

Add to `fgcore/mapping/emitters.py` immediately after `figure8_flight_path` (after its closing `return` around line 1199):

```python
def s_turn_flight_path(
    start_lat: float, start_lon: float, base_heading_deg: float,
    sweep_deg: float, radius_km: float, repeat_count: int,
) -> tuple[float, float, float, list[Segment]]:
    """Weaves left and right of base_heading_deg by +/-sweep_deg and back,
    repeat_count times - a continuous aspect-angle sweep against a target,
    unlike Circle/Racetrack/Figure-8 which all return to one fixed
    geometric center. Each cycle is 4 equal-radius arcs that start and end
    exactly at base_heading_deg, so repeat_count cycles chain with zero
    net heading drift between them: base -> base+sweep -> base-sweep ->
    base+sweep -> base (one cycle's turn_deg sequence is
    [+sweep, -2*sweep, +2*sweep, -sweep]).

    Verified by hand (base=0, sweep=30): turn_deg sequence [+30, -60,
    +60, -30], heading trace 0 -> 30 -> -30 -> 30 -> 0 - back to exactly
    0, so N cycles chain without drift, same "verify by hand" standard
    compute_aoa_deg/circle_flight_path already document.

    Satisfies: new pattern kind "s_turn" (docs/superpowers/specs/
    2026-11-02-scenario-setup-window-design.md).
    """
    segments: list[Segment] = []
    heading = base_heading_deg
    for _ in range(repeat_count):
        for turn_deg in (sweep_deg, -2 * sweep_deg, 2 * sweep_deg, -sweep_deg):
            segments.append(Segment(kind="arc", heading_deg=heading, radius_km=radius_km, turn_deg=turn_deg))
            heading += turn_deg
    return start_lat, start_lon, base_heading_deg, segments
```

- [ ] **Step 4: Run it to confirm it passes**

Run: `py -3.14 "<scratchpad>/s_turn_test.py"`
Expected: `S_TURN_HAND_VERIFIED_OK`

- [ ] **Step 5: Add the two new pattern kinds to `scenario.py`'s allow-list**

In `fgcore/mapping/scenario.py`, change line 35:

```python
_VALID_PATTERN_KINDS = {"circle", "racetrack", "figure8", "custom", "standoff_orbit", "s_turn"}
```

- [ ] **Step 6: Delete the throwaway test file**

Run: `rm "<scratchpad>/s_turn_test.py"`

- [ ] **Step 7: Commit**

```bash
git add fgcore/mapping/emitters.py fgcore/mapping/scenario.py
git commit -m "feat: add s_turn_flight_path and new pattern kinds to scenario allow-list

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 2: Wire Standoff Orbit + S-Turn into the shared pattern dictionaries, generation branches, and the Patterns tab

**Files:**
- Modify: `fgcore/gui/widgets/patterns_panel.py` (shared dicts near top, `PatternsPanel.__init__`)
- Modify: `fgcore/gui/main_window.py` (`_pattern_waypoints`, `_pattern_flight_path`)
- Test: throwaway script

**Interfaces:**
- Consumes: `s_turn_flight_path` (Task 1), `circle_flight_path` (existing), `generate_circle_waypoints` (existing, `fgcore/mapping/emitters.py:1271`), `sample_flight_path` (existing).
- Produces: `DIMENSION_FIELD_SPECS["standoff_orbit"]`, `DIMENSION_FIELD_SPECS["s_turn"]`, `DEFAULT_PATTERN_DIMENSIONS["standoff_orbit"]`, `DEFAULT_PATTERN_DIMENSIONS["s_turn"]`, `PATTERN_KIND_TITLES["standoff_orbit"]`, `PATTERN_KIND_TITLES["s_turn"]` - later tasks (the setup-window tree, Task 6) rely on these three dicts covering both new kinds, since `MapPatternParamsDialog` and `_DEFAULT_PATTERN_PARAMS` are both already data-driven from them (confirmed by reading the code).

- [ ] **Step 1: Add the three shared dict entries**

In `fgcore/gui/widgets/patterns_panel.py`, extend the three dicts near the top of the file:

```python
DEFAULT_PATTERN_DIMENSIONS: dict[str, dict[str, float]] = {
    "circle": {"diameter_km": 10.0},
    "racetrack": {"length_km": 15.0, "diameter_km": 8.0, "orientation_deg": 0.0},
    "figure8": {"loop_diameter_km": 8.0, "orientation_deg": 0.0},
    "standoff_orbit": {"radius_km": 10.0},
    "s_turn": {"base_heading_deg": 0.0, "sweep_deg": 30.0, "radius_km": 5.0, "repeat_count": 4.0},
}
```

```python
PATTERN_KIND_TITLES = {
    "circle": "Circle", "racetrack": "Racetrack", "figure8": "Figure-8",
    "standoff_orbit": "Standoff Orbit", "s_turn": "S-Turn",
}
```

```python
DIMENSION_FIELD_SPECS: dict[str, list[tuple[str, str, float, float, int]]] = {
    "circle": [("diameter_km", "Diameter (km):", 0.1, 500.0, 2)],
    "racetrack": [
        ("length_km", "Length (km):", 0.1, 500.0, 2),
        ("diameter_km", "Diameter (km):", 0.1, 200.0, 2),
        ("orientation_deg", "Orientation (deg):", 0.0, 359.9, 1),
    ],
    "figure8": [
        ("loop_diameter_km", "Loop diameter (km):", 0.1, 200.0, 2),
        ("orientation_deg", "Orientation (deg):", 0.0, 359.9, 1),
    ],
    "standoff_orbit": [("radius_km", "Standoff radius (km):", 0.1, 500.0, 2)],
    "s_turn": [
        ("base_heading_deg", "Base heading (deg):", 0.0, 359.9, 1),
        ("sweep_deg", "Sweep (deg):", 1.0, 90.0, 1),
        ("radius_km", "Turn radius (km):", 0.1, 200.0, 2),
        ("repeat_count", "Weave cycles:", 1.0, 50.0, 0),
    ],
}
```

(`repeat_count` is a `QDoubleSpinBox` like every other dimension field here, just with 0 decimals - `_dimension_fields_for` has no integer-spinbox path, and adding one would touch shared infra every existing pattern kind uses for no real benefit; `int(spin.value())` at the generation call site, Step 3 below, is the only place that needs to know it's conceptually an integer.)

- [ ] **Step 2: Add the two new generation branches in `main_window.py`**

In `fgcore/gui/main_window.py`, in `_pattern_waypoints` (around line 428), replace:

```python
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
```

with:

```python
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
    if kind == "figure8":
        loop_diameter_km = params["loop_diameter_km"]
        waypoints = generate_figure8_waypoints(center_lat, center_lon, params["orientation_deg"], loop_diameter_km / 2.0)
        return waypoints, center_lat, center_lon, "Figure-8", f"Loop diameter {loop_diameter_km:.2f} km"
    if kind == "standoff_orbit":
        radius_km = params["radius_km"]
        waypoints = generate_circle_waypoints(center_lat, center_lon, radius_km)
        return waypoints, center_lat, center_lon, "Standoff Orbit", f"Standoff radius {radius_km:.2f} km"
    # s_turn: no legacy polygon-approximation generator exists for this
    # kind (it's new, not a replacement of an older one) - derive the
    # display waypoints directly from the same real flight path
    # _pattern_flight_path below would build, rather than writing a
    # second, separately-approximated shape generator that could drift
    # out of sync with the real one.
    start_lat, start_lon, start_heading, segments = s_turn_flight_path(
        center_lat, center_lon, params["base_heading_deg"], params["sweep_deg"],
        params["radius_km"], int(params["repeat_count"]),
    )
    waypoints = sample_flight_path(start_lat, start_lon, start_heading, segments)
    return waypoints, center_lat, center_lon, "S-Turn", f"Sweep {params['sweep_deg']:.1f} deg x {int(params['repeat_count'])} cycles"
```

(`center_lat`/`center_lon` for `s_turn` is set by the caller the same way as every other kind - see Task 6 for how the setup-window tree supplies it from a map click.)

In `_pattern_flight_path` (around line 476), replace:

```python
    center_lat = params["center_lat"]
    center_lon = params["center_lon"]
    if kind == "circle":
        return circle_flight_path(center_lat, center_lon, params["diameter_km"] / 2.0)
    if kind == "racetrack":
        return racetrack_flight_path(
            center_lat, center_lon, params["orientation_deg"], params["length_km"], params["diameter_km"]
        )
    return figure8_flight_path(center_lat, center_lon, params["orientation_deg"], params["loop_diameter_km"] / 2.0)
```

with:

```python
    center_lat = params["center_lat"]
    center_lon = params["center_lon"]
    if kind == "circle":
        return circle_flight_path(center_lat, center_lon, params["diameter_km"] / 2.0)
    if kind == "racetrack":
        return racetrack_flight_path(
            center_lat, center_lon, params["orientation_deg"], params["length_km"], params["diameter_km"]
        )
    if kind == "figure8":
        return figure8_flight_path(center_lat, center_lon, params["orientation_deg"], params["loop_diameter_km"] / 2.0)
    if kind == "standoff_orbit":
        return circle_flight_path(center_lat, center_lon, params["radius_km"])
    return s_turn_flight_path(
        center_lat, center_lon, params["base_heading_deg"], params["sweep_deg"],
        params["radius_km"], int(params["repeat_count"]),
    )
```

Add `s_turn_flight_path` to this file's existing `from fgcore.mapping.emitters import (...)` block (find it near the top of `main_window.py` alongside `circle_flight_path`/`racetrack_flight_path`/`figure8_flight_path`/`sample_flight_path` and add it to that same import tuple).

- [ ] **Step 3: Add the two new cards to the Patterns tab**

In `fgcore/gui/widgets/patterns_panel.py`, `PatternsPanel.__init__` (around line 428), replace:

```python
        circle_card = _PatternCard("Circle", "circle", _dimension_fields_for("circle"))
        racetrack_card = _PatternCard("Racetrack", "racetrack", _dimension_fields_for("racetrack"))
        figure8_card = _PatternCard("Figure-8", "figure8", _dimension_fields_for("figure8"))

        self._custom_card = _CustomWaypointsCard()

        self._cards = (circle_card, racetrack_card, figure8_card)
```

with:

```python
        circle_card = _PatternCard("Circle", "circle", _dimension_fields_for("circle"))
        racetrack_card = _PatternCard("Racetrack", "racetrack", _dimension_fields_for("racetrack"))
        figure8_card = _PatternCard("Figure-8", "figure8", _dimension_fields_for("figure8"))
        standoff_orbit_card = _PatternCard("Standoff Orbit", "standoff_orbit", _dimension_fields_for("standoff_orbit"))
        s_turn_card = _PatternCard("S-Turn", "s_turn", _dimension_fields_for("s_turn"))

        self._custom_card = _CustomWaypointsCard()

        self._cards = (circle_card, racetrack_card, figure8_card, standoff_orbit_card, s_turn_card)
```

The existing `for card in self._cards:` wiring loop right below (connecting `start_requested`/`fly_with_sut_requested`) and the `cards_column.addWidget(card)` loop further down both already iterate `self._cards`, so both new cards are wired and laid out automatically - no further edits needed there.

- [ ] **Step 4: Write and run a throwaway verification script**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from fgcore.gui.widgets.patterns_panel import (
    DEFAULT_PATTERN_DIMENSIONS, DIMENSION_FIELD_SPECS, PATTERN_KIND_TITLES, _dimension_fields_for,
)

for kind in ("standoff_orbit", "s_turn"):
    assert kind in DEFAULT_PATTERN_DIMENSIONS
    assert kind in DIMENSION_FIELD_SPECS
    assert kind in PATTERN_KIND_TITLES
    fields = _dimension_fields_for(kind)
    assert len(fields) == len(DIMENSION_FIELD_SPECS[kind])

from fgcore.gui.main_window import _pattern_flight_path, _pattern_waypoints

standoff_params = {"center_lat": 10.0, "center_lon": 77.0, "radius_km": 12.0}
start_lat, start_lon, start_heading, segments = _pattern_flight_path("standoff_orbit", standoff_params)
assert len(segments) == 1 and segments[0].radius_km == 12.0
waypoints, c_lat, c_lon, label, dims_text = _pattern_waypoints("standoff_orbit", standoff_params)
assert label == "Standoff Orbit" and len(waypoints) > 4

s_turn_params = {"center_lat": 10.0, "center_lon": 77.0, "base_heading_deg": 90.0, "sweep_deg": 20.0, "radius_km": 4.0, "repeat_count": 3}
start_lat, start_lon, start_heading, segments = _pattern_flight_path("s_turn", s_turn_params)
assert len(segments) == 12 and start_heading == 90.0
waypoints, c_lat, c_lon, label, dims_text = _pattern_waypoints("s_turn", s_turn_params)
assert label == "S-Turn" and len(waypoints) > 12

print("PATTERN_WIRING_OK")
```

Run: `py -3.14 "<scratchpad>/pattern_wiring_test.py"`
Expected: `PATTERN_WIRING_OK`

- [ ] **Step 5: Delete the throwaway script, commit**

```bash
git add fgcore/gui/widgets/patterns_panel.py fgcore/gui/main_window.py
git commit -m "feat: wire Standoff Orbit and S-Turn into the Patterns tab and pattern generation

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 3: `AutopilotController.set_full_freeze()`

**Files:**
- Modify: `fgcore/autopilot/controller.py` (new constant near `FUEL_FREEZE_PATH:232`, new method near `set_unlimited_fuel:728`)
- Test: throwaway script using a fake client object (same style the module's own docstring at `controller.py:34-39` already describes for `reposition_aircraft`)

**Interfaces:**
- Produces: `AutopilotController.set_full_freeze(self, frozen: bool) -> None` - submits one property write, same `_submit` pattern as `set_unlimited_fuel`.

- [ ] **Step 1: Write the failing test**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from fgcore.autopilot.controller import AutopilotController, FULL_FREEZE_PATH

class _FakeClient:
    def __init__(self):
        self.calls = []
    def set(self, path, value):
        self.calls.append((path, value))

# set_full_freeze's real body is `self._submit(lambda client: ..., "full_freeze")`,
# same shape as set_unlimited_fuel - call the lambda directly against a fake
# client rather than spinning up a real telnet worker thread, same test
# style the module's own reposition_aircraft tests already use.
fake = _FakeClient()
controller = AutopilotController.__new__(AutopilotController)  # skip __init__'s real socket setup
captured = {}
def fake_submit(action, name):
    captured["action"] = action
    captured["name"] = name
controller._submit = fake_submit

controller.set_full_freeze(True)
captured["action"](fake)
assert fake.calls == [(FULL_FREEZE_PATH, True)], fake.calls
assert captured["name"] == "full_freeze"

fake.calls.clear()
controller.set_full_freeze(False)
captured["action"](fake)
assert fake.calls == [(FULL_FREEZE_PATH, False)], fake.calls

print("SET_FULL_FREEZE_OK")
```

- [ ] **Step 2: Run it to confirm it fails**

Run: `py -3.14 "<scratchpad>/set_full_freeze_test.py"`
Expected: `ImportError: cannot import name 'FULL_FREEZE_PATH'`

- [ ] **Step 3: Implement**

In `fgcore/autopilot/controller.py`, add the constant next to `FUEL_FREEZE_PATH` (around line 236):

```python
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
```

Add the method next to `set_unlimited_fuel` (around line 731):

```python
    def set_full_freeze(self, frozen: bool) -> None:
        self._submit(lambda client: client.set(FULL_FREEZE_PATH, frozen), "full_freeze")
```

- [ ] **Step 4: Run it to confirm it passes**

Run: `py -3.14 "<scratchpad>/set_full_freeze_test.py"`
Expected: `SET_FULL_FREEZE_OK`

- [ ] **Step 5: Delete the throwaway script, commit**

```bash
git add fgcore/autopilot/controller.py
git commit -m "feat: add AutopilotController.set_full_freeze for the setup window's pause

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 4: `MapView` - generalize pattern arming so the new tree can trigger the existing `pattern_context_requested` flow

**Files:**
- Modify: `fgcore/gui/widgets/map_view.py`

**Interfaces:**
- Consumes: existing `pattern_context_requested = Signal(float, float, str, bool)` (already emitted by `contextMenuEvent`'s "Fly Pattern Here" submenu), existing `_armed_emitter_kind`/`set_armed_emitter_kind`/`armed_kind_consumed` pattern this task mirrors.
- Produces: `MapView.set_armed_pattern(kind: str | None, fly_with_sut: bool = False) -> None`; a left-click while armed this way emits the same `pattern_context_requested(lat, lon, kind, fly_with_sut)` signal `MainWindow._on_pattern_context_requested` (unchanged - already reads `kind`/`fly_with_sut` generically) already handles.

- [ ] **Step 1: Add the armed-pattern state and setter**

In `fgcore/gui/widgets/map_view.py`, in `__init__` (near where `self._armed_emitter_kind: MarkerKind | None = None` is set), add:

```python
        # (kind, fly_with_sut) while a Pattern tree leaf is armed - None
        # means nothing armed. Mutually exclusive with
        # _armed_emitter_kind (arming one disarms the other, same single-
        # "thing you're about to place" rule the tree enforces visually
        # by unchecking its own other items).
        self._armed_pattern: tuple[str, bool] | None = None
```

Add the setter next to `set_armed_emitter_kind`:

```python
    def set_armed_pattern(self, kind: str | None, fly_with_sut: bool = False) -> None:
        """Arms/disarms click-to-place for one pattern kind - the tree's
        equivalent of set_armed_emitter_kind, routed to the exact same
        pattern_context_requested signal contextMenuEvent's "Fly Pattern
        Here" submenu already emits, so MainWindow._on_pattern_context_
        requested needs no changes to handle this new entry point."""
        self._armed_pattern = (kind, fly_with_sut) if kind is not None else None
        if kind is not None:
            self._armed_emitter_kind = None
            self.setCursor(Qt.CrossCursor)
        elif self._armed_emitter_kind is None:
            self.setCursor(Qt.ArrowCursor)
```

- [ ] **Step 2: Handle it in `mousePressEvent` and `keyPressEvent`**

In `mousePressEvent`, add a new branch before the existing `_armed_emitter_kind` check:

```python
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._armed_pattern is not None:
            lat, lon = self._to_latlon(event.position())
            kind, fly_with_sut = self._armed_pattern
            self.pattern_context_requested.emit(lat, lon, kind, fly_with_sut)
            self.set_armed_pattern(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._armed_emitter_kind is not None:
            lat, lon = self._to_latlon(event.position())
            self.emitter_context_requested.emit(lat, lon, self._armed_emitter_kind)
            self.set_armed_emitter_kind(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and not self._locked:
            self._drag_anchor_pos = event.position()
```

In `keyPressEvent`, extend the Escape branch to also disarm a pattern:

```python
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            if self._armed_emitter_kind is not None or self._armed_pattern is not None:
                self.set_armed_emitter_kind(None)
                self.set_armed_pattern(None)
                self.armed_kind_consumed.emit()
            else:
                self.escape_pressed.emit()
        else:
            super().keyPressEvent(event)
```

Also make `set_armed_emitter_kind` disarm `_armed_pattern` symmetrically (so arming an emitter kind while a pattern is armed cleanly swaps, matching Step 1's reverse direction):

```python
    def set_armed_emitter_kind(self, kind: MarkerKind | None) -> None:
        self._armed_emitter_kind = kind
        if kind is not None:
            self._armed_pattern = None
        self.setCursor(Qt.CrossCursor if (kind is not None or self._armed_pattern is not None) else Qt.ArrowCursor)
```

- [ ] **Step 3: Write and run a throwaway offscreen test**

Same style as session 98's `test_emitter_palette4.py` (bare `MapView()`, not `MapPanel()`, to avoid the real `AddEmitterDialog`/pattern-dialog modal hang):

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from fgcore.gui.widgets.map_view import MapView

app = QApplication.instance() or QApplication(sys.argv)
view = MapView()
view.resize(400, 300)

received = []
view.pattern_context_requested.connect(lambda lat, lon, kind, fly_with_sut: received.append((kind, fly_with_sut)))

view.set_armed_pattern("standoff_orbit", True)
assert view._armed_pattern == ("standoff_orbit", True)
assert view._armed_emitter_kind is None

press = QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(100, 100), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
view.mousePressEvent(press)
assert received == [("standoff_orbit", True)], received
assert view._armed_pattern is None, "should auto-disarm after one placement"

# Arming an emitter kind while idle leaves pattern state alone (None already).
from fgcore.mapping.models import MarkerKind
view.set_armed_emitter_kind(MarkerKind.EMITTER_STATIC)
assert view._armed_pattern is None
view.set_armed_pattern("circle", False)
assert view._armed_emitter_kind is None, "arming a pattern must disarm any armed emitter kind"

print("MAPVIEW_PATTERN_ARM_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/mapview_pattern_arm_test.py"`
Expected: `MAPVIEW_PATTERN_ARM_OK`

- [ ] **Step 4: Delete the throwaway script, commit**

```bash
git add fgcore/gui/widgets/map_view.py
git commit -m "feat: generalize MapView pattern arming for the scenario options tree

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 5: `MapView` - Standoff Orbit target-click and Straight-Line Run two-click capture

**Files:**
- Modify: `fgcore/gui/widgets/map_view.py`

**Interfaces:**
- Consumes: `_marker_at(pos: QPointF) -> MapMarker | None` (existing, used today by `contextMenuEvent` for right-click-on-a-marker detection).
- Produces: two new signals - `standoff_orbit_target_requested = Signal(int, bool)` (marker_id, fly_with_sut) and `straight_line_run_requested = Signal(float, float, float, float, bool)` (lat_a, lon_a, lat_b, lon_b, fly_with_sut); `set_armed_standoff_orbit(fly_with_sut: bool | None) -> None` and `set_armed_straight_line_run(fly_with_sut: bool | None) -> None` (passing `None` disarms, matching `set_armed_pattern`'s None-disarms convention; a plain bool arms).

- [ ] **Step 1: Add the two new signals and arming state**

Near the other `Signal(...)` class attributes in `MapView` (alongside `pattern_context_requested`):

```python
    # Standoff Orbit needs an existing emitter MARKER as its center, not
    # an arbitrary click point - MainWindow resolves marker_id to a live
    # position and opens the same MapPatternParamsDialog every other
    # pattern kind uses (see _on_standoff_orbit_target_requested).
    standoff_orbit_target_requested = Signal(int, bool)  # marker_id, fly_with_sut
    # Straight-Line Run needs two points, not one - MainWindow builds a
    # 2-waypoint "custom" route directly, no dialog (see spec: "no new
    # pattern_kind needed").
    straight_line_run_requested = Signal(float, float, float, float, bool)  # lat_a, lon_a, lat_b, lon_b, fly_with_sut
```

In `__init__`, alongside `self._armed_pattern`:

```python
        # bool (fly_with_sut) while armed, None otherwise - see
        # set_armed_standoff_orbit.
        self._armed_standoff_orbit: bool | None = None
        # (lat_a, lon_a, fly_with_sut) once the first of the two clicks has
        # landed; None before the first click or once disarmed/completed.
        self._straight_line_run_fly_with_sut: bool | None = None
        self._straight_line_run_first_point: tuple[float, float] | None = None
```

Add the two setters next to `set_armed_pattern`:

```python
    def set_armed_standoff_orbit(self, fly_with_sut: bool | None) -> None:
        """Arms "click an existing emitter marker to orbit it" mode -
        None disarms. Mutually exclusive with every other armed state,
        same rule set_armed_pattern already follows."""
        self._armed_standoff_orbit = fly_with_sut
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_pattern = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def set_armed_straight_line_run(self, fly_with_sut: bool | None) -> None:
        """Arms "click point A, then click point B" mode - None disarms
        and discards any already-captured first point."""
        self._straight_line_run_fly_with_sut = fly_with_sut
        self._straight_line_run_first_point = None
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def _any_armed(self) -> bool:
        return (
            self._armed_emitter_kind is not None
            or self._armed_pattern is not None
            or self._armed_standoff_orbit is not None
            or self._straight_line_run_fly_with_sut is not None
        )
```

(`_any_armed` also simplifies the existing cursor-reset checks in `set_armed_emitter_kind`/`set_armed_pattern` from Task 4 - replace their `elif self._armed_emitter_kind is None:` / `elif kind is not None or self._armed_pattern is not None` checks with `elif not self._any_armed():` for consistency, now that all four armed states exist side by side. Also set each of the *other* three armed fields to their disarmed value at the top of `set_armed_emitter_kind`'s and `set_armed_pattern`'s "arming" branches, mirroring the two setters above, so arming any one of the four always clears the other three.)

- [ ] **Step 2: Handle both in `mousePressEvent`**

Add two more branches, before the `_armed_pattern` branch Task 4 added:

```python
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._armed_standoff_orbit is not None:
            marker = self._marker_at(event.position())
            if marker is None or marker.id is None or not marker.kind.is_emitter:
                self.hover_position_changed.emit(*self._to_latlon(event.position()))
                return  # stays armed - nudge the user to click an actual emitter marker
            self.standoff_orbit_target_requested.emit(marker.id, self._armed_standoff_orbit)
            self.set_armed_standoff_orbit(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._straight_line_run_fly_with_sut is not None:
            lat, lon = self._to_latlon(event.position())
            if self._straight_line_run_first_point is None:
                self._straight_line_run_first_point = (lat, lon)
                return  # stays armed - waiting for the second click
            lat_a, lon_a = self._straight_line_run_first_point
            self.straight_line_run_requested.emit(lat_a, lon_a, lat, lon, self._straight_line_run_fly_with_sut)
            self.set_armed_straight_line_run(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._armed_pattern is not None:
            ...  # unchanged from Task 4
```

(Leave the rest of `mousePressEvent` - the `_armed_pattern`, `_armed_emitter_kind`, and plain-drag branches Task 4 and earlier sessions already added - exactly as they are; this step only adds the two new branches above them.)

- [ ] **Step 3: Extend `keyPressEvent`'s Escape handling**

```python
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            if self._any_armed():
                self.set_armed_emitter_kind(None)
                self.set_armed_pattern(None)
                self.set_armed_standoff_orbit(None)
                self.set_armed_straight_line_run(None)
                self.armed_kind_consumed.emit()
            else:
                self.escape_pressed.emit()
        else:
            super().keyPressEvent(event)
```

- [ ] **Step 4: Write and run a throwaway offscreen test**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from fgcore.gui.widgets.map_view import MapView
from fgcore.mapping.models import MapMarker, MarkerKind

app = QApplication.instance() or QApplication(sys.argv)
view = MapView()
view.resize(400, 300)
view.center_on_latlon = getattr(view, "center_on_latlon", None)  # no-op guard if method name differs

def click(x, y):
    view.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(x, y), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))

# -- Straight-Line Run: two clicks, one signal --
captured = []
view.straight_line_run_requested.connect(lambda a, b, c, d, e: captured.append((a, b, c, d, e)))
view.set_armed_straight_line_run(False)
click(50, 50)
assert view._straight_line_run_first_point is not None, "first click must not fire the signal yet"
assert captured == []
click(150, 150)
assert len(captured) == 1
assert captured[0][4] is False
assert view._straight_line_run_fly_with_sut is None, "must auto-disarm after the second click"

# -- Standoff Orbit: clicking empty space stays armed, no signal --
orbit_captured = []
view.standoff_orbit_target_requested.connect(lambda marker_id, fly: orbit_captured.append((marker_id, fly)))
view.set_armed_standoff_orbit(True)
click(10, 10)  # nothing placed on the map yet - no marker there
assert orbit_captured == [], "clicking empty space must not fire the signal"
assert view._armed_standoff_orbit is True, "must stay armed until a real marker is clicked"

print("MAPVIEW_STANDOFF_AND_SLR_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/mapview_standoff_slr_test.py"`
Expected: `MAPVIEW_STANDOFF_AND_SLR_OK`

(This test doesn't exercise the "clicked directly on a real marker" path for Standoff Orbit, since that needs `view._markers` populated the same way `MapPanel` does, which pulls in more than a bare `MapView` test should - the full-flow whole-branch review's final trace, Task 10, covers that path for real.)

- [ ] **Step 5: Delete the throwaway script, commit**

```bash
git add fgcore/gui/widgets/map_view.py
git commit -m "feat: add Standoff Orbit target-click and Straight-Line Run two-click capture to MapView

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 6: `MainWindow` - handlers for the two new MapView signals

**Files:**
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `standoff_orbit_target_requested`/`straight_line_run_requested` (Task 5), `MapPatternParamsDialog` (existing), `self._emitter_markers: list[MapMarker]` (existing, refreshed on every marker change per its own docstring), `_on_pattern_start_requested`/`_on_pattern_fly_with_sut_requested` (existing).

- [ ] **Step 1: Connect the two new signals**

Find where `self._map_panel.map_view.pattern_context_requested.connect(self._on_pattern_context_requested)` is already connected (search for that exact line) and add two more connections right after it:

```python
        self._map_panel.map_view.standoff_orbit_target_requested.connect(self._on_standoff_orbit_target_requested)
        self._map_panel.map_view.straight_line_run_requested.connect(self._on_straight_line_run_requested)
```

- [ ] **Step 2: Implement `_on_standoff_orbit_target_requested`**

Add next to `_on_pattern_context_requested`:

```python
    def _on_standoff_orbit_target_requested(self, marker_id: int, fly_with_sut: bool) -> None:
        """Standoff Orbit's target-click (MapView.standoff_orbit_target_
        requested) - resolves the clicked marker's own live position as
        the orbit center, then pops the exact same MapPatternParamsDialog
        every other pattern kind's map-shortcut uses (see
        _on_pattern_context_requested), just with the center already
        fixed to this emitter instead of asking for a fresh click."""
        target = next((m for m in self._emitter_markers if m.id == marker_id), None)
        if target is None:
            self.statusBar().showMessage("That emitter is gone - pick another to orbit.", 5000)
            return
        default_params = dict(_DEFAULT_PATTERN_PARAMS["standoff_orbit"])
        dialog = MapPatternParamsDialog("standoff_orbit", default_params, self, fly_with_sut=fly_with_sut)
        if dialog.exec() != QDialog.Accepted:
            return
        params = dialog.dimensions()
        params["center_lat"] = target.lat
        params["center_lon"] = target.lon
        # Carried along for scenario save/load fidelity only (see
        # docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md's
        # "New pattern math" section) - not read by _pattern_flight_path/
        # _pattern_waypoints, which only need center_lat/center_lon above.
        params["target_marker_id"] = marker_id
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested("standoff_orbit", params)
        else:
            self._on_pattern_start_requested("standoff_orbit", params)
```

- [ ] **Step 3: Implement `_on_straight_line_run_requested`**

```python
    def _on_straight_line_run_requested(
        self, lat_a: float, lon_a: float, lat_b: float, lon_b: float, fly_with_sut: bool
    ) -> None:
        """Straight-Line Run's two-click capture (MapView.straight_line_
        run_requested) - no dialog, no new pattern_kind: builds the exact
        2-waypoint "custom" route _CustomWaypointsCard already produces by
        hand, just from two map clicks instead of typed lat/lon rows (see
        the design spec's "Straight-Line Run interaction" section)."""
        params = {
            "waypoints": [(lat_a, lon_a), (lat_b, lon_b)],
            "altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT,
            "speed_kt": DEFAULT_PATTERN_SPEED_KT,
            "repeat": False,
        }
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested("custom", params)
        else:
            self._on_pattern_start_requested("custom", params)
```

Add `DEFAULT_PATTERN_ALTITUDE_FT, DEFAULT_PATTERN_SPEED_KT` to this file's existing `from fgcore.gui.widgets.patterns_panel import (...)` block if they aren't already imported there (check first - `_DEFAULT_PATTERN_PARAMS` already derives from `DEFAULT_PATTERN_DIMENSIONS` in this same file per line 584-587, so at least some names from that module are already imported; add only what's missing).

- [ ] **Step 4: Write and run a throwaway verification script**

Mirrors the "bare MapView, not MapPanel" rule from Task 5 (a real `MainWindow()` would hang on the real dialog's `.exec()`), so this test calls the two new handlers directly with a fake `self`-like object instead of constructing a real `MainWindow`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
import fgcore.gui.main_window as mw
from fgcore.mapping.models import MapMarker, MarkerKind

# _on_straight_line_run_requested has no dialog and no self._emitter_markers
# dependency - safe to call against a minimal stand-in.
class _Stub:
    def __init__(self):
        self.calls = []
    def _on_pattern_start_requested(self, kind, params):
        self.calls.append(("start", kind, params))
    def _on_pattern_fly_with_sut_requested(self, kind, params):
        self.calls.append(("fly_sut", kind, params))

stub = _Stub()
mw.MainWindow._on_straight_line_run_requested(stub, 10.0, 77.0, 10.5, 77.5, False)
assert stub.calls == [("start", "custom", {
    "waypoints": [(10.0, 77.0), (10.5, 77.5)],
    "altitude_ft": mw.DEFAULT_PATTERN_ALTITUDE_FT,
    "speed_kt": mw.DEFAULT_PATTERN_SPEED_KT,
    "repeat": False,
})], stub.calls

print("MAINWINDOW_SLR_HANDLER_OK")
```

Run: `py -3.14 "<scratchpad>/mainwindow_slr_handler_test.py"`
Expected: `MAINWINDOW_SLR_HANDLER_OK`

(`_on_standoff_orbit_target_requested` opens a real `QDialog` via `.exec()`, so it isn't exercised by this throwaway script the same way - Task 10's full-flow trace covers it live.)

- [ ] **Step 5: Delete the throwaway script, commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: add MainWindow handlers for Standoff Orbit target-click and Straight-Line Run

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 7: `ScenarioOptionsTree` widget

**Files:**
- Create: `fgcore/gui/widgets/scenario_options_tree.py`
- Modify: `fgcore/gui/widgets/map_panel.py` (replace `EmitterPalettePanel` usage with this new widget)

**Interfaces:**
- Consumes: `EMITTER_MENU_KINDS`, `EMITTER_DRAG_MIME_TYPE` (`map_view.py`, existing), `MarkerKind` (existing), `PATTERN_KIND_TITLES` (Task 2).
- Produces: `ScenarioOptionsTree` with the same four signals `MapPanel` needs to wire to `MapView`: `armed_kind_changed = Signal(object)` (MarkerKind | None, same as `EmitterPalettePanel`), `armed_pattern_changed = Signal(object, bool)` (str | None, fly_with_sut), `armed_standoff_orbit_changed = Signal(object)` (bool | None), `armed_straight_line_run_changed = Signal(object)` (bool | None); and `clear_armed() -> None` (same name/role as `EmitterPalettePanel.clear_armed`).

- [ ] **Step 1: Write the widget**

```python
"""ScenarioOptionsTree - the setup window's left-hand panel: a
categorized, collapsible tree of everything placeable on the map
(Emitters, Waypoints, Patterns), replacing EmitterPalettePanel's flat row
of buttons (session 98) now that there are enough kinds across three
categories that a single horizontal row no longer fits comfortably.

Keeps EmitterPalettePanel's exact two interactions, generalized from
buttons to tree items:
- Drag a leaf onto the map and drop it where you want it.
- Click a leaf to "arm" it (it stays highlighted), then click the map to
  place one and auto-disarm - MapView.armed_kind_consumed (shared across
  all four armed states; see MapView's own docstrings) tells this tree
  when that happened, via MapPanel wiring it to clear_armed().

Each Pattern leaf is really two leaves ("<Name> (New Emitter)"/
"<Name> (Fly SUT)") since a pattern always needs that choice, same split
the map's own right-click "Fly Pattern Here" submenu already uses - see
docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md.
"""

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QTreeWidget, QTreeWidgetItem, QWidget

from fgcore.gui.widgets.map_view import EMITTER_DRAG_MIME_TYPE, EMITTER_MENU_KINDS
from fgcore.gui.widgets.patterns_panel import PATTERN_KIND_TITLES
from fgcore.mapping.models import MarkerKind

_WAYPOINT_MENU_KINDS = (
    ("Waypoint", MarkerKind.WAYPOINT),
    ("Destination", MarkerKind.DESTINATION),
)

# (label, pattern kind) - every kind PATTERN_KIND_TITLES knows about (so
# a label change there can't drift out of sync with the tree), in a fixed
# display order, plus "straight_line_run" which isn't a real pattern_kind
# at all (see _on_leaf_clicked) so it isn't in PATTERN_KIND_TITLES.
_PATTERN_TREE_ORDER = ("circle", "racetrack", "figure8", "straight_line_run", "standoff_orbit", "s_turn")
_PATTERN_TREE_LABELS = {**PATTERN_KIND_TITLES, "straight_line_run": "Straight-Line Run"}
_PATTERN_TREE_KINDS = tuple((_PATTERN_TREE_LABELS[kind], kind) for kind in _PATTERN_TREE_ORDER)

# Role used on every leaf item to recover what it places - either a
# MarkerKind (emitter/waypoint leaves) or (pattern_kind: str, fly_with_sut: bool)
# (pattern leaves). Qt.UserRole + 1 (not +0) to leave +0 free for any
# future use the same way map_view.py's own _PATH_ROLE/_FETCHED_ROLE
# convention (property_tree_panel.py) reserves adjacent-but-distinct roles.
_PAYLOAD_ROLE = Qt.UserRole + 1


class ScenarioOptionsTree(QTreeWidget):
    armed_kind_changed = Signal(object)  # MarkerKind | None
    armed_pattern_changed = Signal(object, bool)  # str | None, fly_with_sut
    armed_standoff_orbit_changed = Signal(object)  # bool | None (fly_with_sut)
    armed_straight_line_run_changed = Signal(object)  # bool | None (fly_with_sut)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self._armed_item: QTreeWidgetItem | None = None

        emitters_root = QTreeWidgetItem(self, ["Emitters"])
        for label, kind in EMITTER_MENU_KINDS:
            item = QTreeWidgetItem(emitters_root, [label])
            item.setData(0, _PAYLOAD_ROLE, kind)

        waypoints_root = QTreeWidgetItem(self, ["Waypoints / Destinations"])
        for label, kind in _WAYPOINT_MENU_KINDS:
            item = QTreeWidgetItem(waypoints_root, [label])
            item.setData(0, _PAYLOAD_ROLE, kind)

        patterns_root = QTreeWidgetItem(self, ["Patterns"])
        for label, kind in _PATTERN_TREE_KINDS:
            for suffix, fly_with_sut in ((" (New Emitter)", False), (" (Fly SUT)", True)):
                item = QTreeWidgetItem(patterns_root, [label + suffix])
                item.setData(0, _PAYLOAD_ROLE, (kind, fly_with_sut))

        self.expandAll()
        self.itemClicked.connect(self._on_leaf_clicked)

    def _on_leaf_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        payload = item.data(0, _PAYLOAD_ROLE)
        if payload is None:
            return  # a category root, not a leaf
        if item is self._armed_item:
            self._disarm_current()
            # Must also tell MapView, not just the tree - every
            # MapView.set_armed_* setter only clears its own field when
            # actually called with None, so without this, re-clicking an
            # armed leaf would deselect it here while MapView stayed
            # armed, and the next plain map click would silently place
            # whatever was "cancelled".
            if isinstance(payload, MarkerKind):
                self.armed_kind_changed.emit(None)
            else:
                kind, _fly_with_sut = payload
                if kind == "straight_line_run":
                    self.armed_straight_line_run_changed.emit(None)
                elif kind == "standoff_orbit":
                    self.armed_standoff_orbit_changed.emit(None)
                else:
                    self.armed_pattern_changed.emit(None, False)
            return
        self._disarm_current()
        self._armed_item = item
        item.setSelected(True)
        if isinstance(payload, MarkerKind):
            self.armed_kind_changed.emit(payload)
        else:
            kind, fly_with_sut = payload
            if kind == "straight_line_run":
                self.armed_straight_line_run_changed.emit(fly_with_sut)
            elif kind == "standoff_orbit":
                self.armed_standoff_orbit_changed.emit(fly_with_sut)
            else:
                self.armed_pattern_changed.emit(kind, fly_with_sut)

    def _disarm_current(self) -> None:
        if self._armed_item is not None:
            self._armed_item.setSelected(False)
        self._armed_item = None

    def clear_armed(self) -> None:
        """Deselects whichever leaf is armed, without re-emitting any
        armed_*_changed signal - called after MapView has already
        consumed a one-shot placement (or Escape), same role
        EmitterPalettePanel.clear_armed already played."""
        self._disarm_current()

    def startDrag(self, supportedActions) -> None:
        item = self.currentItem()
        if item is None:
            return
        payload = item.data(0, _PAYLOAD_ROLE)
        if not isinstance(payload, MarkerKind):
            return  # only emitter/waypoint leaves support drag - patterns need a param form, not a drop
        mime = QMimeData()
        mime.setData(EMITTER_DRAG_MIME_TYPE, payload.name.encode("ascii"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)
```

(`EMITTER_DRAG_MIME_TYPE`'s existing `MapView.dropEvent` only ever decodes a `MarkerKind` payload - see `map_view.py`'s `dropEvent`, read in an earlier session - so drag only makes sense for Emitter/Waypoint leaves; Pattern leaves use click-to-arm exclusively, enforced by `startDrag`'s early return above.)

- [ ] **Step 2: Wire it into `MapPanel`, replacing `EmitterPalettePanel`**

In `fgcore/gui/widgets/map_panel.py`, replace the existing:

```python
        self._emitter_palette_panel = EmitterPalettePanel()
        self._emitter_palette_panel.armed_kind_changed.connect(self.map_view.set_armed_emitter_kind)
        self.map_view.armed_kind_consumed.connect(self._emitter_palette_panel.clear_armed)
```

with:

```python
        self._scenario_options_tree = ScenarioOptionsTree()
        self._scenario_options_tree.armed_kind_changed.connect(self.map_view.set_armed_emitter_kind)
        self._scenario_options_tree.armed_pattern_changed.connect(self.map_view.set_armed_pattern)
        self._scenario_options_tree.armed_standoff_orbit_changed.connect(self.map_view.set_armed_standoff_orbit)
        self._scenario_options_tree.armed_straight_line_run_changed.connect(self.map_view.set_armed_straight_line_run)
        self.map_view.armed_kind_consumed.connect(self._scenario_options_tree.clear_armed)
```

Update the import line (`from fgcore.gui.widgets.emitter_palette_panel import EmitterPalettePanel`) to `from fgcore.gui.widgets.scenario_options_tree import ScenarioOptionsTree`, and the `map_column.addWidget(self._emitter_palette_panel)` line to `map_column.addWidget(self._scenario_options_tree)`.

Delete `fgcore/gui/widgets/emitter_palette_panel.py` - confirmed fully superseded (grep the rest of the project for `emitter_palette_panel`/`EmitterPalettePanel` first to be sure nothing else still imports it before deleting).

- [ ] **Step 3: Write and run a throwaway offscreen test**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2"); sys.path.insert(0, ".")
from PySide6.QtWidgets import QApplication
from fgcore.gui.widgets.scenario_options_tree import ScenarioOptionsTree
from fgcore.mapping.models import MarkerKind

app = QApplication.instance() or QApplication(sys.argv)
tree = ScenarioOptionsTree()

# Find the "Static Emitter" leaf and simulate a click-to-arm.
static_item = None
for i in range(tree.topLevelItemCount()):
    root = tree.topLevelItem(i)
    for j in range(root.childCount()):
        child = root.child(j)
        if child.text(0) == "Static Emitter":
            static_item = child
armed = []
tree.armed_kind_changed.connect(lambda k: armed.append(k))
tree._on_leaf_clicked(static_item, 0)
assert armed == [MarkerKind.EMITTER_STATIC], armed
tree._on_leaf_clicked(static_item, 0)  # click again must ALSO tell MapView to disarm
assert armed == [MarkerKind.EMITTER_STATIC, None], armed
assert tree._armed_item is None

# Pattern leaf: "Standoff Orbit (Fly SUT)"
standoff_item = None
for i in range(tree.topLevelItemCount()):
    root = tree.topLevelItem(i)
    for j in range(root.childCount()):
        child = root.child(j)
        if child.text(0) == "Standoff Orbit (Fly SUT)":
            standoff_item = child
standoff_armed = []
tree.armed_standoff_orbit_changed.connect(lambda fly: standoff_armed.append(fly))
tree._on_leaf_clicked(standoff_item, 0)
assert standoff_armed == [True], standoff_armed

print("SCENARIO_OPTIONS_TREE_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/scenario_options_tree_test.py"`
Expected: `SCENARIO_OPTIONS_TREE_OK`

- [ ] **Step 4: Smoke-test `MapPanel` still constructs cleanly**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from fgcore.gui.widgets.map_panel import MapPanel

app = QApplication.instance() or QApplication(sys.argv)
panel = MapPanel()
panel.resize(800, 600)
panel.repaint()
print("MAPPANEL_WITH_TREE_SMOKE_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/mappanel_tree_smoke_test.py"`
Expected: `MAPPANEL_WITH_TREE_SMOKE_OK`

- [ ] **Step 5: Delete the throwaway scripts, commit**

```bash
git add fgcore/gui/widgets/scenario_options_tree.py fgcore/gui/widgets/map_panel.py
git rm fgcore/gui/widgets/emitter_palette_panel.py
git commit -m "feat: replace EmitterPalettePanel with a categorized ScenarioOptionsTree

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 8: `MainWindow` - accept an externally-built launcher/settings store, extract `set_app_mode`, add `auto_connect`

**Files:**
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Produces: `MainWindow.__init__(self, parent=None, flightgear_launcher: FlightGearLauncher | None = None, settings_store: AppSettingsStore | None = None)`; `MainWindow.set_app_mode(self, mode: str) -> None` (replaces the deleted `_build_mode_toggle_row`/`_on_app_mode_toggled`); `MainWindow.auto_connect(self) -> None`.
- Consumes: `FlightGearLauncher`, `AppSettingsStore` (existing classes, unchanged).

- [ ] **Step 1: Accept optional pre-built launcher/settings store**

In `fgcore/gui/main_window.py`, change the `__init__` signature (currently `def __init__(self, parent=None) -> None:`, line 739) to:

```python
    def __init__(
        self, parent=None, flightgear_launcher: FlightGearLauncher | None = None,
        settings_store: AppSettingsStore | None = None,
    ) -> None:
```

Change the two construction sites:

```python
        self._flightgear_launcher = FlightGearLauncher(self)
```
to:
```python
        self._flightgear_launcher = flightgear_launcher if flightgear_launcher is not None else FlightGearLauncher(self)
```

and:

```python
        self._settings_store = AppSettingsStore(DB_PATH)
```
to:
```python
        self._settings_store = settings_store if settings_store is not None else AppSettingsStore(DB_PATH)
```

(Both default branches preserve today's exact behavior for anyone constructing a bare `MainWindow()` directly, e.g. any existing throwaway test script from earlier sessions - this is purely additive.)

- [ ] **Step 2: Remove `_build_mode_toggle_row`/`_on_app_mode_toggled`, add `set_app_mode`**

Delete `_build_mode_toggle_row` and `_on_app_mode_toggled` entirely (lines 1528-1570, confirmed by grep to have no other callers of `_live_mode_button`/`_simulation_mode_button` anywhere else in this file).

Change `_build_central_widget`'s:
```python
        layout.addWidget(self._build_mode_toggle_row(), stretch=0)
```
to nothing (delete the line) - the mode row no longer lives in `MainWindow` at all.

Add a new method near where `_on_app_mode_toggled` used to be:

```python
    def set_app_mode(self, mode: str) -> None:
        """Sets live/simulation mode from outside - called once by
        ScenarioSetupWindow right before showing this window, replacing
        the old pinned Live Mode/Simulation Mode button row (moved into
        the setup window - see docs/superpowers/specs/2026-11-02-
        scenario-setup-window-design.md). Same effect the old row's
        _on_app_mode_toggled had: enables the map's "Start Scenario Here"
        right-click action in Simulation Mode."""
        self._app_mode = mode
        self._map_panel.set_simulation_mode_active(mode == "simulation")
        self.statusBar().showMessage(
            "Simulation Mode: right-click the map and choose \"Start Scenario Here\" to begin "
            "without a takeoff." if mode == "simulation" else "Live Mode.",
            6000,
        )
```

Leave `self._app_mode = "live"` (line 1026, in `__init__`) exactly as-is - it's still the right default for a bare `MainWindow()` with no setup window in front of it (e.g. an existing throwaway test), and `ScenarioSetupWindow` will call `set_app_mode` explicitly either way once Task 9 exists.

- [ ] **Step 3: Add `auto_connect`**

Add next to `_on_connect_clicked`:

```python
    def auto_connect(self) -> None:
        """Connects using whatever host/ports the connection bar already
        shows (DEFAULT_SETTINGS' own defaults, unless the user edits the
        fields first) without requiring a manual Connect click - called
        once by ScenarioSetupWindow right after this window is shown, so
        FlightGear launched by the setup window is immediately live
        instead of needing a second manual step (user ask: "it should
        auto connect to flight gear we don't have to do it all time").
        No-op if already connected."""
        if self._telemetry_receiver is None:
            self._connect()
```

- [ ] **Step 4: Write and run a throwaway smoke test**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from fgcore.gui.main_window import MainWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.settings_store import AppSettingsStore
from pathlib import Path
import tempfile

app = QApplication.instance() or QApplication(sys.argv)

# Default-construction path (no injected launcher/store) must still work,
# same as every prior session's smoke tests already relied on.
window1 = MainWindow()
assert window1._app_mode == "live"
window1.set_app_mode("simulation")
assert window1._app_mode == "simulation"
window1.set_app_mode("live")

# Injected-dependency path.
db_path = Path(tempfile.gettempdir()) / "flightcore_di_smoke_test.sqlite3"
launcher = FlightGearLauncher()
store = AppSettingsStore(str(db_path))
window2 = MainWindow(flightgear_launcher=launcher, settings_store=store)
assert window2._flightgear_launcher is launcher
assert window2._settings_store is store
db_path.unlink(missing_ok=True)

print("MAINWINDOW_DI_SMOKE_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/mainwindow_di_smoke_test.py"`
Expected: `MAINWINDOW_DI_SMOKE_OK`

- [ ] **Step 5: Delete the throwaway script, commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: let MainWindow accept a pre-built launcher/settings store, add set_app_mode and auto_connect

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 9: `ScenarioSetupWindow`

**Files:**
- Create: `fgcore/gui/widgets/scenario_setup_window.py`

**Interfaces:**
- Consumes: `ScenarioOptionsTree` (Task 7), `MapPanel` (existing), `MainWindow` (Task 8's new constructor params + `set_app_mode`/`auto_connect`), `FlightGearLauncher` (existing), `AppSettingsStore` (existing, including its existing getters used by `MainWindow._on_flightgear_launch_requested` - `get_default_airport()` etc., confirmed by reading that handler), `AutopilotController.set_full_freeze` (Task 3), `AutopilotController.reposition_aircraft` (existing).
- Produces: `ScenarioSetupWindow(QMainWindow)` with no public API beyond construction/`show()` - it is a self-contained top-level window `fgcore/gui/app.py` shows instead of `MainWindow` (Task 11 wires that up).

- [ ] **Step 1: Write the window**

```python
"""ScenarioSetupWindow - shown at app startup instead of going straight
to MainWindow (see docs/superpowers/specs/2026-11-02-scenario-setup-
window-design.md). Auto-launches and freezes FlightGear so it's ready
and sitting still in the air by the time the user finishes picking a
mode/building a scenario, then hands off to MainWindow:

- Live Mode: closes immediately, MainWindow opens exactly as before
  (unfrozen first - Live Mode was never meant to sit paused).
- Simulation Mode: stays open. The user builds a scenario using the
  ScenarioOptionsTree (left) next to the real MapPanel (right, reused
  wholesale - not a copy, so whatever gets placed here is already on the
  exact map MainWindow will show). "Start Scenario" repositions the
  aircraft to the chosen point, unfreezes, and opens MainWindow with the
  scenario already live.

This window owns the FlightGearLauncher/AppSettingsStore instances for
the whole app's lifetime - MainWindow is handed them (see MainWindow.
__init__'s flightgear_launcher/settings_store params) rather than each
constructing its own, so there is exactly one running FlightGear process
and one settings connection, never two independently-launched ones.
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.autopilot.controller import AutopilotController
from fgcore.config import DEFAULT_SETTINGS
from fgcore.gui.main_window import DB_PATH, MainWindow
from fgcore.gui.widgets.map_panel import MapPanel
from fgcore.launcher.flightgear_launcher import (
    DEFAULT_START_ALTITUDE_FT, DEFAULT_START_HEADING_DEG, DEFAULT_START_SPEED_KT, FlightGearLauncher,
)
from fgcore.settings_store import AppSettingsStore


class ScenarioSetupWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FlightCore - Scenario Setup")

        self._flightgear_launcher = FlightGearLauncher(self)
        self._settings_store = AppSettingsStore(DB_PATH)
        self._autopilot: AutopilotController | None = None
        self._main_window: MainWindow | None = None

        self._live_mode_button = QPushButton("Live Mode")
        self._live_mode_button.setCheckable(True)
        self._live_mode_button.setChecked(True)
        self._simulation_mode_button = QPushButton("Simulation Mode")
        self._simulation_mode_button.setCheckable(True)
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        mode_group.addButton(self._live_mode_button)
        mode_group.addButton(self._simulation_mode_button)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        mode_row.addWidget(self._live_mode_button)
        mode_row.addWidget(self._simulation_mode_button)
        mode_row.addStretch(1)

        self._map_panel = MapPanel()
        # Task 7 already made MapPanel construct and fully wire its OWN
        # internal ScenarioOptionsTree (self._map_panel._scenario_options_
        # tree) - alias to that one rather than constructing a second,
        # separate, unwired tree here. Only MapPanel goes in the layout.
        self._scenario_options_tree = self._map_panel._scenario_options_tree

        body_row = QHBoxLayout()
        body_row.addWidget(self._map_panel, stretch=1)

        self._status_label = QLabel("Launching FlightGear...")

        self._start_button = QPushButton("Start Scenario")
        self._start_button.setObjectName("primaryButton")
        self._start_button.setEnabled(False)
        self._start_button.clicked.connect(self._on_start_scenario_clicked)

        self._live_mode_button.clicked.connect(self._on_live_mode_clicked)
        self._simulation_mode_button.clicked.connect(self._on_simulation_mode_clicked)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(mode_row)
        layout.addLayout(body_row, stretch=1)
        layout.addWidget(self._status_label)
        layout.addWidget(self._start_button)
        self.setCentralWidget(central)
        self.resize(1100, 750)

        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)
        self._auto_launch_flightgear()

    # -- FlightGear auto-launch + freeze ---------------------------------

    def _auto_launch_flightgear(self) -> None:
        # Exact same four persisted settings MainWindow._on_flightgear_
        # launch_requested already reads from the real, visible
        # FlightGearLauncherPanel (whose own fields are themselves just a
        # read/write mirror of these same AppSettingsStore getters/
        # setters - see MainWindow.__init__'s fgfs_path_changed/
        # fg_root_path_changed/terrasync_dir_path_changed wiring) - read
        # directly here instead of needing a second, hidden
        # FlightGearLauncherPanel just to get at them.
        fgfs_path = self._settings_store.get_fgfs_exe_path()
        fg_root = self._settings_store.get_fg_root_path()
        terrasync_dir = self._settings_store.get_terrasync_dir_path()
        airport = self._settings_store.get_default_airport()
        if not fgfs_path or not fg_root or not Path(fgfs_path).is_file() or not Path(fg_root).is_dir():
            self._status_label.setText(
                "FlightGear isn't configured yet (fgfs.exe/FG_ROOT) - you can still build a scenario "
                "and launch it later from the Flight tab."
            )
            self._start_button.setEnabled(True)
            return
        if terrasync_dir:
            Path(terrasync_dir).mkdir(parents=True, exist_ok=True)
        self._flightgear_launcher.launch(fgfs_path, fg_root, airport, terrasync_dir, DEFAULT_SETTINGS)

    def _on_flightgear_status_changed(self, status: str) -> None:
        self._status_label.setText(f"FlightGear: {status}")
        if status == "Running":
            self._autopilot = AutopilotController(
                DEFAULT_SETTINGS.fg_host, DEFAULT_SETTINGS.telnet_port, DEFAULT_SETTINGS.telnet_timeout_sec
            )
            self._autopilot.start()
            self._autopilot.set_full_freeze(True)
            self._start_button.setEnabled(True)
        elif status == "Error":
            self._status_label.setText("FlightGear failed to launch - you can still build a scenario here.")
            self._start_button.setEnabled(True)

    # -- mode selection ---------------------------------------------------

    def _on_live_mode_clicked(self) -> None:
        if self._autopilot is not None:
            self._autopilot.set_full_freeze(False)
            self._autopilot.stop()
        self._open_main_window("live")

    def _on_simulation_mode_clicked(self) -> None:
        pass  # window stays open - Start Scenario (below) is the only way forward from here

    def _on_start_scenario_clicked(self) -> None:
        if self._autopilot is not None:
            lat, lon = self._map_panel.map_view.center_latlon()
            self._autopilot.reposition_aircraft(
                lat, lon, DEFAULT_START_ALTITUDE_FT, DEFAULT_START_HEADING_DEG, DEFAULT_START_SPEED_KT,
            )
            self._autopilot.set_full_freeze(False)
            # Deliberately NOT stopped here (unlike _on_live_mode_clicked) -
            # this connection stays alive so reopening this same setup
            # window later (Task 10's "Scenario > Setup Window..." menu
            # action, Simulation Mode only) can re-freeze FlightGear via
            # the same self._autopilot without a fresh connection. Live
            # Mode has no reopen path, so stopping there is correct.
        self._open_main_window("simulation")

    def _open_main_window(self, mode: str) -> None:
        self._main_window = MainWindow(flightgear_launcher=self._flightgear_launcher, settings_store=self._settings_store)
        self._main_window.set_app_mode(mode)
        self._main_window.show()
        self._main_window.auto_connect()
        self.close()
```

(`AppSettingsStore.get_fgfs_exe_path`/`get_fg_root_path`/`get_terrasync_dir_path`/`get_default_airport` and `fgcore.launcher.flightgear_launcher.DEFAULT_START_ALTITUDE_FT`/`DEFAULT_START_HEADING_DEG`/`DEFAULT_START_SPEED_KT` above are all confirmed-exact names, read directly from `fgcore/settings_store.py` and `fgcore/launcher/flightgear_launcher.py` - not guessed.)

- [ ] **Step 2: Add `MapView.center_latlon()`**

Confirmed by grep: no existing accessor returns the map's current center. Add one next to `center_on_aircraft` in `fgcore/gui/widgets/map_view.py`:

```python
    def center_latlon(self) -> tuple[float, float]:
        return self._center_lat, self._center_lon
```

- [ ] **Step 3: Write and run a throwaway offscreen smoke test**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from fgcore.gui.widgets.scenario_setup_window import ScenarioSetupWindow

app = QApplication.instance() or QApplication(sys.argv)
window = ScenarioSetupWindow()
window.resize(1100, 750)
window.repaint()
assert window._scenario_options_tree is not None
assert window._map_panel is not None
print("SCENARIO_SETUP_WINDOW_SMOKE_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/scenario_setup_window_smoke_test.py"`
Expected: `SCENARIO_SETUP_WINDOW_SMOKE_OK` (FlightGear itself won't actually launch in this offscreen/no-fgfs-configured environment - `_auto_launch_flightgear`'s own early-return path for "not configured" is exactly what keeps this test from hanging or erroring).

- [ ] **Step 4: Delete the throwaway script, commit**

```bash
git add fgcore/gui/widgets/scenario_setup_window.py fgcore/gui/widgets/map_view.py
git commit -m "feat: add ScenarioSetupWindow with FlightGear auto-launch and freeze

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 10: Wire `app.py` to show the setup window, add a reopen action to `MainWindow`

**Files:**
- Modify: `fgcore/gui/app.py`
- Modify: `fgcore/gui/main_window.py` (one menu action, one new constructor param)
- Modify: `fgcore/gui/widgets/scenario_setup_window.py` (pass itself to `MainWindow`, re-freeze on reopen)

**Interfaces:**
- Consumes: `ScenarioSetupWindow` (Task 9).
- Produces: `MainWindow.__init__`'s `setup_window: "ScenarioSetupWindow | None" = None` param (stored as `self._setup_window`), consumed only by `_on_reopen_setup_window` below.

- [ ] **Step 1: Change `app.py`'s startup**

In `fgcore/gui/app.py`, replace:

```python
    window = MainWindow()
    window.show()
```

with:

```python
    setup_window = ScenarioSetupWindow()
    setup_window.show()
```

Add `from fgcore.gui.widgets.scenario_setup_window import ScenarioSetupWindow` to its imports, and keep whatever variable the function returns/keeps alive consistent with how `main()` currently prevents the window from being garbage-collected (check the existing `main()` body for how `window` is kept alive - e.g. returned, or kept as a local the event loop call blocks on - and mirror that exact mechanism for `setup_window`).

- [ ] **Step 2: Add a reopen action to `MainWindow`**

Find `MainWindow`'s existing menu-bar construction (search for `self.menuBar()` or `addMenu(`) and add one new action, enabled only in Simulation Mode:

```python
        scenario_menu = self.menuBar().addMenu("Scenario")
        self._reopen_setup_action = scenario_menu.addAction("Setup Window...")
        self._reopen_setup_action.triggered.connect(self._on_reopen_setup_window)
        self._reopen_setup_action.setEnabled(self._app_mode == "simulation")
```

and, inside `set_app_mode` (Task 8), add one line keeping it in sync as the mode changes:

```python
        self._reopen_setup_action.setEnabled(mode == "simulation")
```

Add the handler:

```python
    def _on_reopen_setup_window(self) -> None:
        """Re-shows the SAME ScenarioSetupWindow instance this MainWindow
        was opened from (not a fresh one - see docs/superpowers/specs/
        2026-11-02-scenario-setup-window-design.md's "Reopening later"
        section), passed in once at construction time."""
        if self._setup_window is not None:
            self._setup_window.show()
            self._setup_window.raise_()
```

In `fgcore/gui/main_window.py`, add a `setup_window` parameter to the `__init__` signature Task 8 already modified:

```python
    def __init__(
        self, parent=None, flightgear_launcher: FlightGearLauncher | None = None,
        settings_store: AppSettingsStore | None = None, setup_window=None,
    ) -> None:
```

and store it early in `__init__`, next to where `self._flightgear_launcher`/`self._settings_store` are set:

```python
        self._setup_window = setup_window
```

(Typed as a plain `setup_window=None` with no type annotation, rather than importing `ScenarioSetupWindow` into `main_window.py`, to avoid a circular import - `scenario_setup_window.py` already imports `MainWindow` from this module, so the reverse import would be circular.)

In `fgcore/gui/widgets/scenario_setup_window.py`, change `_open_main_window` (Task 9) to pass itself through:

```python
    def _open_main_window(self, mode: str) -> None:
        self._main_window = MainWindow(
            flightgear_launcher=self._flightgear_launcher, settings_store=self._settings_store, setup_window=self,
        )
        self._main_window.set_app_mode(mode)
        self._main_window.show()
        self._main_window.auto_connect()
        self.close()
```

Add a `showEvent` override to the same class, so reopening via the menu action re-freezes an already-running session (it must NOT try to relaunch FlightGear a second time - `FlightGearLauncher.launch()` already no-ops while `is_running`, per `flightgear_launcher.py:215-216`, but freezing is a separate, idempotent property write that's safe to repeat):

```python
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._autopilot is not None:
            self._autopilot.set_full_freeze(True)
```

- [ ] **Step 3: Write and run a throwaway smoke test**

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from fgcore.gui.main_window import MainWindow

app = QApplication.instance() or QApplication(sys.argv)
window = MainWindow()
window.set_app_mode("simulation")
assert window._reopen_setup_action.isEnabled()
window.set_app_mode("live")
assert not window._reopen_setup_action.isEnabled()
print("REOPEN_ACTION_OK")
```

Run: `PYTHONPATH=".venv/Lib/site-packages" QT_QPA_PLATFORM=offscreen py -3.14 "<scratchpad>/reopen_action_test.py"`
Expected: `REOPEN_ACTION_OK`

- [ ] **Step 4: Delete the throwaway script, commit**

```bash
git add fgcore/gui/app.py fgcore/gui/main_window.py fgcore/gui/widgets/scenario_setup_window.py
git commit -m "feat: show ScenarioSetupWindow at startup, add a menu action to reopen it

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```

---

### Task 11: Final whole-branch trace + docs

This task has no code changes of its own - it is the explicit "must be traced/simulated, not just read from the diff" requirement both the spec and this plan's Global Constraints call out for the full startup flow.

**Files:**
- Modify: `progress/PROGRESS_LOG.md` (new entry, newest at top)
- Modify: `progress/HOW_TO_USE.md` (describe the new startup flow, tree, and three patterns under current behavior)

- [ ] **Step 1: Trace the full flow live, end to end**

With a real, configured FlightGear install (fgfs.exe/FG_ROOT actually set in settings), run the real app (`py -3.14 main.py`) and walk through, noting the result of each step:
1. `ScenarioSetupWindow` appears; FlightGear auto-launches; status reaches "Running"; `/sim/freeze/master` is set (confirm via FlightGear's own property browser or a quick telnet `get /sim/freeze/master` - should read `true`).
2. Drag an Emitter leaf onto the map; click an empty Waypoint leaf then click the map; arm "Circle (New Emitter)" and click the map - confirm `MapPatternParamsDialog` opens pre-filled, and accepting it creates a circling airborne emitter.
3. Place a Static Emitter, then arm "Standoff Orbit (Fly SUT)" and click directly on that emitter's marker - confirm the dialog opens, and accepting it starts the SUT orbiting that emitter.
4. Arm "Straight-Line Run (New Emitter)", click point A, click point B - confirm a new airborne emitter immediately starts flying the straight line with no dialog.
5. Click "Start Scenario" - confirm the aircraft repositions to wherever the map was centered, `/sim/freeze/master` clears, and `MainWindow` opens already connected (no manual Connect click needed) with every emitter/pattern placed in steps 2-4 already live on its map.
6. In `MainWindow`, open "Scenario > Setup Window..." - confirm the same tree/map state from before is still there (not reset), and FlightGear re-freezes.
7. Pick Live Mode from a fresh app launch instead - confirm it skips straight to the unchanged `MainWindow`, unfrozen, with no scenario-building step.

Record the actual outcome of each numbered step (pass/fail/unexpected behavior) - if any step fails, fix the root cause (not a workaround) before closing this task, consistent with the project's systematic-debugging convention for any bug found at this stage.

- [ ] **Step 2: Update `progress/PROGRESS_LOG.md`**

Add a new entry at the very top (after the `---` separator, before the most recent existing entry), following this project's existing entry format (see any recent entry for the exact header/section style), covering: the user's original "feels cluttered" request, the setup-window design, the three new patterns, the FlightGear auto-launch+freeze+auto-connect mechanism, and the Step 1 trace results (including anything that needed a real fix, per this project's standing convention of never claiming success without evidence).

- [ ] **Step 3: Update `progress/HOW_TO_USE.md`**

Update the sections describing app startup, the map toolbar/palette (now the setup window + tree instead of the old pinned mode row + flat palette), and the Patterns tab (now five cards instead of three) to reflect only current behavior - remove any now-stale description of `_build_mode_toggle_row`/`EmitterPalettePanel` if either is still mentioned there.

- [ ] **Step 4: Commit**

```bash
git add progress/PROGRESS_LOG.md progress/HOW_TO_USE.md
git commit -m "docs: record scenario setup window feature and live-flow trace results

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"
```
