# Pattern UX Fixes + Multi-Point Route Builder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the confirmed center-vs-start placement bug for every click-to-place pattern, expose the already-existing `clockwise`/`clockwise_first` geometry parameters in the UI, add S-Turn/Standoff Orbit/Straight-Line Run to the right-click menu, and add a new click-to-build multi-point route (New Airborne Emitter or Main Aircraft (SUT)) available in both Live and Simulation Mode.

**Architecture:** A new helper in `main_window.py` computes the real pattern center from a click treated as the desired start point, by calling the existing path math once with the click as a trial center and shifting by the measured gap - no change to the core geometry functions or the scenario JSON schema. `clockwise`/`clockwise_first` get threaded through `_pattern_flight_path`'s existing branches from a `params.get("clockwise", True)` read, defaulting to today's exact behavior when absent. The multi-point route builder generalizes the existing, already-shipped Straight-Line Run two-click mechanism to an unbounded number of clicks, finishing through the identical `"custom"` route path Straight-Line Run already uses - zero new downstream flight-path logic.

**Tech Stack:** Python, PySide6 (Qt), no automated test framework - verification is real, throwaway `QT_QPA_PLATFORM=offscreen` Python scripts (assert + `print("PASS")`, deleted after use).

**Spec:** docs/superpowers/specs/2026-11-03-pattern-ux-and-route-builder-design.md

## Global Constraints

- No change to `scenario.py`'s JSON schema. `clockwise` joins `pattern_params` the same way every other dimension key already does; the center fix changes the *value* computed for `center_lat`/`center_lon`, never the shape of what's stored.
- `clockwise`/`clockwise_first` are always read with `.get("clockwise", True)`, never `params["clockwise"]` - a scenario saved before this change, or any other params dict that never set it, must reproduce today's exact existing segments bit-for-bit.
- Standoff Orbit's target-click (`MainWindow._on_standoff_orbit_target_requested`) is explicitly excluded from the center-vs-start fix - its center is deliberately the clicked emitter's own position, not a point to start from, and must not change.
- The multi-point route builder reuses `_on_straight_line_run_requested`'s existing `"custom"`-kind params shape and both of `_on_pattern_start_requested`/`_on_pattern_fly_with_sut_requested` completely unchanged - no new flight-path logic, no dialog step (matches Straight-Line Run's own no-dialog precedent exactly: fixed `DEFAULT_PATTERN_ALTITUDE_FT`/`DEFAULT_PATTERN_SPEED_KT`, `"repeat": False`).
- Every new armed state (`_route_builder_fly_with_sut`) follows the exact mutual-exclusion pattern `set_armed_straight_line_run` already uses: arming it clears every other armed state, and it is itself cleared by every other `set_armed_*` setter and added to `_any_armed()`/`keyPressEvent`'s Escape branch.
- No mode-gating: the new right-click entries and the route builder must work in both Live and Simulation Mode, since `MapPanel`/`MapView` are the same shared instance in both (confirmed: `MapView.contextMenuEvent`'s only mode-gated entry is the unrelated "Start Scenario Here", gated on `self._simulation_mode_active` - nothing new in this plan reads that flag).

---

### Task 1: Center-vs-start fix + clockwise/anticlockwise threading (`main_window.py`)

**Files:**
- Modify: `fgcore/gui/main_window.py` (`_pattern_flight_path` at line 470, `_on_pattern_context_requested` at line 4362)

**Interfaces:**
- Produces: `_center_for_click_as_start(kind: str, click_lat: float, click_lon: float, params: dict) -> tuple[float, float]` - a new module-level function in `main_window.py`, placed immediately before `_pattern_flight_path`. `params` must NOT yet contain `center_lat`/`center_lon` (this function supplies them for the trial call internally) but must contain every other key `_pattern_flight_path(kind, ...)` needs for that kind (e.g. `diameter_km` for circle).
- Consumes: the existing `_pattern_flight_path(kind, params) -> (start_lat, start_lon, start_heading_deg, segments)`.

- [ ] **Step 1: Add the helper function**

In `fgcore/gui/main_window.py`, immediately before this exact existing line:

```python
def _pattern_flight_path(kind: str, params: dict) -> tuple[float, float, float, list]:
```

insert:

```python
def _center_for_click_as_start(kind: str, click_lat: float, click_lon: float, params: dict) -> tuple[float, float]:
    """Given the point the user actually clicked and the params a pattern
    needs (minus center_lat/center_lon, which this computes), returns the
    center value that makes the pattern's own real start point land
    exactly on click_lat/click_lon - the fix for a confirmed bug where
    center_lat/center_lon were set directly to the click, so the actual
    flight start ended up offset by the pattern's own radius/half-length
    instead of landing where the user clicked.

    Works generically for every center-based kind (circle/racetrack/
    figure8/standoff_orbit/s_turn all translate rigidly with their
    center - shifting the center by some delta shifts the computed start
    point by the exact same delta, since none of their geometry depends
    on absolute position, only on the offset from center) by computing
    the path ONCE with the click used as a trial center, measuring how
    far that lands the start point from the actual click, and shifting
    the trial center by the opposite of that gap - rather than inverting
    each kind's own center-to-start formula by hand. "custom" (a plain
    waypoint list, used by Straight-Line Run and the multi-point route
    builder) has no center concept at all and never calls this - its
    start is just waypoints[0] directly."""
    trial_params = dict(params)
    trial_params["center_lat"] = click_lat
    trial_params["center_lon"] = click_lon
    trial_start_lat, trial_start_lon, _start_heading, _segments = _pattern_flight_path(kind, trial_params)
    return click_lat + (click_lat - trial_start_lat), click_lon + (click_lon - trial_start_lon)


```

- [ ] **Step 2: Thread `clockwise`/`clockwise_first` through `_pattern_flight_path`**

In the same file, find this exact block:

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

Replace it with:

```python
    center_lat = params["center_lat"]
    center_lon = params["center_lon"]
    if kind == "circle":
        return circle_flight_path(center_lat, center_lon, params["diameter_km"] / 2.0, clockwise=params.get("clockwise", True))
    if kind == "racetrack":
        return racetrack_flight_path(
            center_lat, center_lon, params["orientation_deg"], params["length_km"], params["diameter_km"],
            clockwise=params.get("clockwise", True),
        )
    if kind == "figure8":
        return figure8_flight_path(
            center_lat, center_lon, params["orientation_deg"], params["loop_diameter_km"] / 2.0,
            clockwise_first=params.get("clockwise", True),
        )
    if kind == "standoff_orbit":
        return circle_flight_path(center_lat, center_lon, params["radius_km"], clockwise=params.get("clockwise", True))
    return s_turn_flight_path(
        center_lat, center_lon, params["base_heading_deg"], params["sweep_deg"],
        params["radius_km"], int(params["repeat_count"]),
    )
```

(S-Turn's own direction is the sign of `sweep_deg`, already fully supported - no change needed on this line, Task 2 handles exposing it.)

- [ ] **Step 3: Use the new helper in the right-click handler**

In the same file, find this exact block (inside `_on_pattern_context_requested`):

```python
        dialog = MapPatternParamsDialog(kind, default_params, self, fly_with_sut=fly_with_sut)
        if dialog.exec() != QDialog.Accepted:
            return
        params = dialog.dimensions()
        params["center_lat"] = lat
        params["center_lon"] = lon
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested(kind, params)
        else:
            self._on_pattern_start_requested(kind, params)
```

Replace it with:

```python
        dialog = MapPatternParamsDialog(kind, default_params, self, fly_with_sut=fly_with_sut)
        if dialog.exec() != QDialog.Accepted:
            return
        params = dialog.dimensions()
        center_lat, center_lon = _center_for_click_as_start(kind, lat, lon, params)
        params["center_lat"] = center_lat
        params["center_lon"] = center_lon
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested(kind, params)
        else:
            self._on_pattern_start_requested(kind, params)
```

- [ ] **Step 4: Write a throwaway verification script**

Create `pattern_center_fix_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fgcore.gui.main_window import _center_for_click_as_start, _pattern_flight_path
from fgcore.mapping.geo import haversine_distance_km

# Circle: click should become the pattern's real start point (within a
# few meters, allowing for floating point / great-circle rounding).
click_lat, click_lon = 28.6, 77.2
params = {"diameter_km": 10.0}
center_lat, center_lon = _center_for_click_as_start("circle", click_lat, click_lon, params)
real_params = dict(params)
real_params["center_lat"] = center_lat
real_params["center_lon"] = center_lon
start_lat, start_lon, _heading, _segments = _pattern_flight_path("circle", real_params)
gap_km = haversine_distance_km(click_lat, click_lon, start_lat, start_lon)
assert gap_km < 0.01, gap_km  # well under 10 meters

# Racetrack: same check, different geometry (a straight-leg start, not a
# circle's edge) - confirms the fix is generic, not circle-specific.
params = {"orientation_deg": 45.0, "length_km": 15.0, "diameter_km": 8.0}
center_lat, center_lon = _center_for_click_as_start("racetrack", click_lat, click_lon, params)
real_params = dict(params)
real_params["center_lat"] = center_lat
real_params["center_lon"] = center_lon
start_lat, start_lon, _heading, _segments = _pattern_flight_path("racetrack", real_params)
gap_km = haversine_distance_km(click_lat, click_lon, start_lat, start_lon)
assert gap_km < 0.01, gap_km

# clockwise=False must change the geometry (not silently ignored) - a
# circle's single arc Segment's turn_deg sign flips between the two.
cw_params = {"diameter_km": 10.0, "center_lat": 28.6, "center_lon": 77.2, "clockwise": True}
ccw_params = {**cw_params, "clockwise": False}
_s1, _s2, _h1, cw_segments = _pattern_flight_path("circle", cw_params)
_s3, _s4, _h2, ccw_segments = _pattern_flight_path("circle", ccw_params)
assert cw_segments[0].turn_deg != ccw_segments[0].turn_deg, (cw_segments[0].turn_deg, ccw_segments[0].turn_deg)

# Backward compatibility: omitting "clockwise" entirely must reproduce
# today's exact existing behavior (clockwise=True), bit-for-bit.
no_key_params = {"diameter_km": 10.0, "center_lat": 28.6, "center_lon": 77.2}
_s5, _s6, _h3, no_key_segments = _pattern_flight_path("circle", no_key_params)
assert no_key_segments[0].turn_deg == cw_segments[0].turn_deg, (no_key_segments[0].turn_deg, cw_segments[0].turn_deg)

print("PASS")
```

- [ ] **Step 5: Run it**

Run: `python pattern_center_fix_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 6: Delete the throwaway script**

```bash
rm pattern_center_fix_test.py
```

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "fix: make the clicked point a pattern's real start, and thread clockwise through"
```

---

### Task 2: Expose `clockwise`/sweep-direction in `MapPatternParamsDialog` (`patterns_panel.py`)

**Files:**
- Modify: `fgcore/gui/widgets/patterns_panel.py` (`MapPatternParamsDialog`, lines 357-433)

**Interfaces:**
- Consumes: nothing new from Task 1 at the Python level (this task's dialog just needs to return a `"clockwise"` key in the dict Task 1's `_on_pattern_context_requested` already passes straight through as `params`).
- Produces: `MapPatternParamsDialog.dimensions()`'s returned dict gains a `"clockwise": bool` key for circle/racetrack/figure8/standoff_orbit (not present for s_turn), and `s_turn`'s `"sweep_deg"` value in that same dict is signed (negative when the new "Sweep left first" checkbox is checked) instead of always positive.

- [ ] **Step 1: Add the new checkboxes to `__init__`**

In `fgcore/gui/widgets/patterns_panel.py`, find this exact block:

```python
        # Only meaningful for the main aircraft (SUT) - a new airborne
        # emitter has no real flight dynamics to teleport in the first
        # place; its position is just wherever this dialog's own center
        # point already says. See docs/superpowers/specs/2026-10-08-sut-
        # pattern-teleport-design.md.
        if fly_with_sut:
            self.teleport_checkbox = QCheckBox("Teleport aircraft to start")
            self.teleport_checkbox.setChecked(bool(initial.get("teleport", False)))
            self.teleport_checkbox.setToolTip(
                "Instantly place the aircraft at this pattern's own start "
                "position, altitude, heading, and speed, instead of "
                "flying over and intercepting it from wherever it "
                "currently is."
            )
        else:
            self.teleport_checkbox = None
```

Replace it with:

```python
        # Only meaningful for the main aircraft (SUT) - a new airborne
        # emitter has no real flight dynamics to teleport in the first
        # place; its position is just wherever this dialog's own center
        # point already says. See docs/superpowers/specs/2026-10-08-sut-
        # pattern-teleport-design.md.
        if fly_with_sut:
            self.teleport_checkbox = QCheckBox("Teleport aircraft to start")
            self.teleport_checkbox.setChecked(bool(initial.get("teleport", False)))
            self.teleport_checkbox.setToolTip(
                "Instantly place the aircraft at this pattern's own start "
                "position, altitude, heading, and speed, instead of "
                "flying over and intercepting it from wherever it "
                "currently is."
            )
        else:
            self.teleport_checkbox = None

        # Direction - circle/racetrack/figure8/standoff_orbit already
        # support a real clockwise/clockwise_first parameter in
        # fgcore/mapping/emitters.py; this is the first UI that exposes
        # it (see docs/superpowers/specs/2026-11-03-pattern-ux-and-route-
        # builder-design.md). Checked (clockwise) by default, matching
        # every existing saved scenario's implicit behavior.
        if kind in ("circle", "racetrack", "figure8", "standoff_orbit"):
            self.clockwise_checkbox = QCheckBox("Clockwise")
            self.clockwise_checkbox.setChecked(bool(initial.get("clockwise", True)))
        else:
            self.clockwise_checkbox = None

        # S-Turn's own direction is the SIGN of sweep_deg (see
        # fgcore.mapping.emitters.s_turn_flight_path's own docstring: a
        # positive sweep bends right-then-left-then-right, negative is
        # the mirror image) - DIMENSION_FIELD_SPECS' sweep_deg spinbox
        # only ever holds a positive magnitude (range 1.0-90.0), so this
        # checkbox is what actually supplies the sign in dimensions()
        # below, not a separate stored key.
        if kind == "s_turn":
            self.sweep_left_first_checkbox = QCheckBox("Sweep left first")
            self.sweep_left_first_checkbox.setChecked(float(initial.get("sweep_deg", 1.0)) < 0.0)
        else:
            self.sweep_left_first_checkbox = None
```

- [ ] **Step 2: Add the new rows to the form**

In the same file, find this exact block:

```python
        if self._repeat_offered:
            form.addRow("Repeat:", self.repeat_checkbox)
        if self.teleport_checkbox is not None:
            form.addRow("", self.teleport_checkbox)
```

Replace it with:

```python
        if self._repeat_offered:
            form.addRow("Repeat:", self.repeat_checkbox)
        if self.teleport_checkbox is not None:
            form.addRow("", self.teleport_checkbox)
        if self.clockwise_checkbox is not None:
            form.addRow("Direction:", self.clockwise_checkbox)
        if self.sweep_left_first_checkbox is not None:
            form.addRow("", self.sweep_left_first_checkbox)
```

- [ ] **Step 3: Return the new values from `dimensions()`**

In the same file, find this exact method:

```python
    def dimensions(self) -> dict:
        """Just the size/shape fields (params still needs center_lat/lon
        merged in by the caller, same as DEFAULT_PATTERN_DIMENSIONS[kind]
        already required) plus altitude/speed/repeat/teleport."""
        return {
            **{key: spin.value() for key, _label, spin in self._dimension_fields},
            "altitude_ft": self.altitude_spin.value(),
            "speed_kt": self.speed_spin.value(),
            "repeat": self.repeat_checkbox.isChecked() and self._repeat_offered,
            "teleport": self.teleport_checkbox.isChecked() if self.teleport_checkbox is not None else False,
        }
```

Replace it with:

```python
    def dimensions(self) -> dict:
        """Just the size/shape fields (params still needs center_lat/lon
        merged in by the caller, same as DEFAULT_PATTERN_DIMENSIONS[kind]
        already required) plus altitude/speed/repeat/teleport/clockwise.
        For s_turn, sweep_deg's sign is set here from the "Sweep left
        first" checkbox rather than stored as its own key - the spinbox
        itself only ever holds a positive magnitude."""
        dims = {key: spin.value() for key, _label, spin in self._dimension_fields}
        if self.sweep_left_first_checkbox is not None:
            dims["sweep_deg"] = -abs(dims["sweep_deg"]) if self.sweep_left_first_checkbox.isChecked() else abs(dims["sweep_deg"])
        return {
            **dims,
            "altitude_ft": self.altitude_spin.value(),
            "speed_kt": self.speed_spin.value(),
            "repeat": self.repeat_checkbox.isChecked() and self._repeat_offered,
            "teleport": self.teleport_checkbox.isChecked() if self.teleport_checkbox is not None else False,
            "clockwise": self.clockwise_checkbox.isChecked() if self.clockwise_checkbox is not None else True,
        }
```

- [ ] **Step 4: Write a throwaway verification script**

Create `map_pattern_dialog_direction_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets.patterns_panel import MapPatternParamsDialog

app = QApplication.instance() or QApplication([])

# Circle: clockwise checkbox exists, defaults checked, flips the dict.
dialog = MapPatternParamsDialog("circle", {}, fly_with_sut=False)
assert dialog.clockwise_checkbox is not None
assert dialog.dimensions()["clockwise"] is True
dialog.clockwise_checkbox.setChecked(False)
assert dialog.dimensions()["clockwise"] is False
assert dialog.sweep_left_first_checkbox is None

# S-Turn: no clockwise checkbox, but a sweep-direction one that signs
# sweep_deg - default unchecked (right first) keeps sweep_deg positive.
dialog = MapPatternParamsDialog("s_turn", {}, fly_with_sut=False)
assert dialog.clockwise_checkbox is None
assert dialog.sweep_left_first_checkbox is not None
dims = dialog.dimensions()
assert dims["sweep_deg"] > 0, dims["sweep_deg"]
assert "clockwise" not in dims or dims["clockwise"] is True  # dims() always includes the key, but s_turn never reads it

dialog.sweep_left_first_checkbox.setChecked(True)
dims = dialog.dimensions()
assert dims["sweep_deg"] < 0, dims["sweep_deg"]

# Pre-filling from initial={"sweep_deg": -30.0} should pre-check the box.
dialog = MapPatternParamsDialog("s_turn", {"sweep_deg": -30.0}, fly_with_sut=False)
assert dialog.sweep_left_first_checkbox.isChecked()

print("PASS")
```

- [ ] **Step 5: Run it**

Run: `python map_pattern_dialog_direction_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 6: Delete the throwaway script**

```bash
rm map_pattern_dialog_direction_test.py
```

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/widgets/patterns_panel.py
git commit -m "feat: expose clockwise/anticlockwise direction in the map pattern dialog"
```

---

### Task 3: Right-click menu additions + multi-point route builder (`map_view.py`)

**Files:**
- Modify: `fgcore/gui/widgets/map_view.py`

**Interfaces:**
- Consumes: the existing `standoff_orbit_target_requested = Signal(int, bool)` and `straight_line_run_requested = Signal(float, float, float, float, bool)` signals (already declared in this file) - this task adds new emit call sites for both, no signature change to either.
- Produces: new signal `multi_point_route_requested = Signal(list, bool)` - `list` of `(lat, lon)` float tuples, then `fly_with_sut: bool`. New method `set_armed_route_builder(fly_with_sut: bool | None) -> None`. Task 4 connects to `multi_point_route_requested` from `MapPanel`.

- [ ] **Step 1: Add S-Turn to the right-click pattern list**

Find this exact block:

```python
_PATTERN_MENU_KINDS = (
    ("Circle", "circle"),
    ("Racetrack", "racetrack"),
    ("Figure-8", "figure8"),
)
```

Replace it with:

```python
_PATTERN_MENU_KINDS = (
    ("Circle", "circle"),
    ("Racetrack", "racetrack"),
    ("Figure-8", "figure8"),
    ("S-Turn", "s_turn"),
)
```

- [ ] **Step 2: Add the new signal and armed-route-builder state**

Find this exact line (the existing `straight_line_run_requested` declaration):

```python
    straight_line_run_requested = Signal(float, float, float, float, bool)  # lat_a, lon_a, lat_b, lon_b, fly_with_sut
```

Add immediately after it:

```python
    multi_point_route_requested = Signal(list, bool)  # [(lat, lon), ...], fly_with_sut
```

Find this exact line (in `__init__`, the existing straight-line-run state):

```python
        self._straight_line_run_first_point: tuple[float, float] | None = None
```

Add immediately after it:

```python
        self._route_builder_fly_with_sut: bool | None = None
        self._route_builder_points: list[tuple[float, float]] = []
```

- [ ] **Step 3: Add `set_armed_route_builder` and wire it into every existing armed-state method**

Find this exact method:

```python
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
```

Replace it with:

```python
    def set_armed_straight_line_run(self, fly_with_sut: bool | None) -> None:
        """Arms "click point A, then click point B" mode - None disarms
        and discards any already-captured first point."""
        self._straight_line_run_fly_with_sut = fly_with_sut
        self._straight_line_run_first_point = None
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._route_builder_fly_with_sut = None
            self._route_builder_points = []
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def set_armed_route_builder(self, fly_with_sut: bool | None) -> None:
        """Arms "click to add a point, right-click to finish" multi-point
        route mode - None disarms and discards any points captured so
        far. Mutually exclusive with every other armed state, same rule
        every other set_armed_* method already follows. Unlike every
        other armed mode, a left-click while this is armed does NOT
        disarm or emit anything by itself - see mousePressEvent and
        contextMenuEvent, which is where this mode actually finishes or
        cancels."""
        self._route_builder_fly_with_sut = fly_with_sut
        self._route_builder_points = []
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)
```

Now find these three other exact occurrences of the same four-line disarm block (each inside a different `set_armed_*` method) and add `self._route_builder_fly_with_sut = None` and `self._route_builder_points = []` to each, exactly as already done for `set_armed_straight_line_run` above:

In `set_armed_emitter_kind`, find:

```python
        if kind is not None:
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self.setCursor(Qt.CrossCursor)
```

Replace with:

```python
        if kind is not None:
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self._route_builder_fly_with_sut = None
            self._route_builder_points = []
            self.setCursor(Qt.CrossCursor)
```

In `set_armed_pattern`, find:

```python
        if kind is not None:
            self._armed_emitter_kind = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self.setCursor(Qt.CrossCursor)
```

Replace with:

```python
        if kind is not None:
            self._armed_emitter_kind = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self._route_builder_fly_with_sut = None
            self._route_builder_points = []
            self.setCursor(Qt.CrossCursor)
```

In `set_armed_standoff_orbit`, find:

```python
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_pattern = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self.setCursor(Qt.CrossCursor)
```

Replace with:

```python
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_pattern = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self._route_builder_fly_with_sut = None
            self._route_builder_points = []
            self.setCursor(Qt.CrossCursor)
```

- [ ] **Step 4: Update `_any_armed` and `keyPressEvent`'s Escape branch**

Find this exact method:

```python
    def _any_armed(self) -> bool:
        return (
            self._armed_emitter_kind is not None
            or self._armed_pattern is not None
            or self._armed_standoff_orbit is not None
            or self._straight_line_run_fly_with_sut is not None
        )
```

Replace it with:

```python
    def _any_armed(self) -> bool:
        return (
            self._armed_emitter_kind is not None
            or self._armed_pattern is not None
            or self._armed_standoff_orbit is not None
            or self._straight_line_run_fly_with_sut is not None
            or self._route_builder_fly_with_sut is not None
        )
```

Find this exact block (in `keyPressEvent`):

```python
                self.set_armed_emitter_kind(None)
                self.set_armed_pattern(None)
                self.set_armed_standoff_orbit(None)
                self.set_armed_straight_line_run(None)
                self.armed_kind_consumed.emit()
```

Replace it with:

```python
                self.set_armed_emitter_kind(None)
                self.set_armed_pattern(None)
                self.set_armed_standoff_orbit(None)
                self.set_armed_straight_line_run(None)
                self.set_armed_route_builder(None)
                self.armed_kind_consumed.emit()
```

- [ ] **Step 5: Handle left-clicks while the route builder is armed**

Find this exact block (in `mousePressEvent`, the existing Straight-Line Run left-click handling):

```python
        if event.button() == Qt.LeftButton and self._straight_line_run_fly_with_sut is not None:
```

Read the full `if` block that follows it (ending with `self.armed_kind_consumed.emit()` and a `return`, or falling through to the next `elif` - read the surrounding ~15 lines in the actual file before editing, since the exact end of this block was not quoted verbatim in this brief). Immediately **after** that whole Straight-Line Run `if` block ends (before whatever check comes next), insert:

```python
        if event.button() == Qt.LeftButton and self._route_builder_fly_with_sut is not None:
            lat, lon = self._to_latlon(event.pos())
            self._route_builder_points.append((lat, lon))
            self._invalidate_static()
            return
```

- [ ] **Step 6: Add the route-builder branch to `contextMenuEvent`, and the two new menu entries**

Read `contextMenuEvent` in full first (it is reproduced in this plan's spec, section "Multi-point route builder" and "Right-click menu additions" - cross-check against the real current file, since Tasks 1-2 did not touch this method, so it should match the spec's quoted form exactly). Make these three changes:

1. At the very start of the method (right after `lat, lon = self._to_latlon(event.pos())` and `marker = self._marker_at(event.pos())`, before `menu = QMenu(self)`), insert the route-builder interception:

```python
        if self._route_builder_fly_with_sut is not None:
            builder_menu = QMenu(self)
            finish_action = None
            if len(self._route_builder_points) >= 2:
                finish_action = builder_menu.addAction(f"Finish Route ({len(self._route_builder_points)} points)")
            cancel_action = builder_menu.addAction("Cancel Route")
            chosen = builder_menu.exec(event.globalPos())
            if chosen is finish_action:
                self.multi_point_route_requested.emit(list(self._route_builder_points), self._route_builder_fly_with_sut)
                self.set_armed_route_builder(None)
                self.armed_kind_consumed.emit()
            elif chosen is cancel_action:
                self.set_armed_route_builder(None)
                self.armed_kind_consumed.emit()
            return
```

2. Immediately after the existing `pattern_menu`/`new_emitter_menu`/`fly_sut_menu`/`pattern_actions` block (the "Fly Pattern Here" submenu construction), add the two new always-available submenus:

```python
        straight_line_menu = menu.addMenu("Straight-Line Run From Here")
        straight_line_new_emitter_action = straight_line_menu.addAction("New Airborne Emitter")
        straight_line_fly_sut_action = straight_line_menu.addAction("Main Aircraft (SUT)")

        route_builder_menu = menu.addMenu("Start Multi-Point Route Here")
        route_builder_new_emitter_action = route_builder_menu.addAction("New Airborne Emitter")
        route_builder_fly_sut_action = route_builder_menu.addAction("Main Aircraft (SUT)")
```

3. Inside the existing `if marker is not None and marker.id is not None:` block (the one that already offers Remove/Stop Pattern), after its existing `menu.addSeparator()` line but still inside that `if`, add the Standoff Orbit entry (only reachable by right-clicking an existing marker) - but only for an emitter-kind marker:

```python
        standoff_new_emitter_action = None
        standoff_fly_sut_action = None
        if marker is not None and marker.id is not None and marker.kind.is_emitter:
            standoff_menu = menu.addMenu("Standoff Orbit Around This")
            standoff_new_emitter_action = standoff_menu.addAction("New Airborne Emitter")
            standoff_fly_sut_action = standoff_menu.addAction("Main Aircraft (SUT)")
```

(Place this new `if` block right after the existing `remove_action`/`stop_emitter_pattern_action` block, still before `chosen = menu.exec(event.globalPos())`.)

4. In the `chosen = menu.exec(...)` dispatch chain at the bottom of the method, add handling for all six new actions. Find this exact line (the last `elif` before the method ends):

```python
        elif chosen in waypoint_target_actions:
            self.emitter_waypoint_context_requested.emit(waypoint_target_actions[chosen], lat, lon)
```

Replace it with:

```python
        elif chosen in waypoint_target_actions:
            self.emitter_waypoint_context_requested.emit(waypoint_target_actions[chosen], lat, lon)
        elif chosen is straight_line_new_emitter_action or chosen is straight_line_fly_sut_action:
            fly_with_sut = chosen is straight_line_fly_sut_action
            self.set_armed_straight_line_run(fly_with_sut)
            self._straight_line_run_first_point = (lat, lon)
        elif chosen is route_builder_new_emitter_action or chosen is route_builder_fly_sut_action:
            fly_with_sut = chosen is route_builder_fly_sut_action
            self.set_armed_route_builder(fly_with_sut)
            self._route_builder_points = [(lat, lon)]
            self._invalidate_static()
        elif standoff_new_emitter_action is not None and (chosen is standoff_new_emitter_action or chosen is standoff_fly_sut_action):
            self.standoff_orbit_target_requested.emit(marker.id, chosen is standoff_fly_sut_action)
```

- [ ] **Step 7: Add the live preview paint method**

Find this exact line (the call to `_paint_pattern_previews` inside `_rebuild_static_layer`'s `paintEvent`-feeding method - search for `if self._show_pattern_previews:` followed by `self._paint_pattern_previews(painter)`):

```python
        if self._show_pattern_previews:
            self._paint_pattern_previews(painter)
```

Replace it with:

```python
        if self._show_pattern_previews:
            self._paint_pattern_previews(painter)
            self._paint_route_builder_preview(painter)
```

Then add the new method immediately after `_paint_pattern_previews`'s own definition ends (find where that method ends - its closing line is followed by a blank line and the next `def`; insert the new method in that gap):

```python
    def _paint_route_builder_preview(self, painter: QPainter) -> None:
        """Dashed polyline + small numbered dots for the multi-point
        route currently being built (self._route_builder_points) - the
        live feedback this feature depends on, since the user clicks
        several points before confirming anything. A no-op with 0 or 1
        points (nothing to connect yet)."""
        if len(self._route_builder_points) < 1:
            return
        pen = QPen(QColor(255, 210, 90), 2, Qt.DashLine)
        painter.setPen(pen)
        points_px = [self._to_pixel(lat, lon) for lat, lon in self._route_builder_points]
        for a, b in zip(points_px, points_px[1:]):
            painter.drawLine(a, b)
        painter.setBrush(QBrush(QColor(255, 210, 90)))
        for i, pos in enumerate(points_px, start=1):
            painter.drawEllipse(pos, 4, 4)
            painter.drawText(pos + QPointF(6, -6), str(i))
```

(If `QPointF` is not already imported in this file's `from PySide6.QtCore import ...` line, add it there.)

- [ ] **Step 8: Write a throwaway verification script**

Create `route_builder_and_menu_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets.map_view import MapView, _PATTERN_MENU_KINDS

app = QApplication.instance() or QApplication([])

assert ("S-Turn", "s_turn") in _PATTERN_MENU_KINDS

view = MapView()
view.resize(400, 300)

# Arming clears every other armed state (mutual exclusion).
view.set_armed_emitter_kind.__self__  # sanity: method exists
from fgcore.mapping.models import MarkerKind
view.set_armed_emitter_kind(MarkerKind.WAYPOINT)
assert view._armed_emitter_kind is not None
view.set_armed_route_builder(False)
assert view._armed_emitter_kind is None
assert view._route_builder_fly_with_sut is False
assert view._route_builder_points == []

# Simulate left-clicks adding points (direct state manipulation, same
# style this project's other map_view tests already use rather than
# fabricating real QMouseEvent objects).
view._route_builder_points.append((28.6, 77.2))
view._route_builder_points.append((28.7, 77.3))
assert len(view._route_builder_points) == 2

# Finish/cancel via the signal and setter directly (contextMenuEvent
# itself needs a real QMenu.exec() event loop, not exercised here -
# verified instead by reading the dispatch chain in the diff).
captured = []
view.multi_point_route_requested.connect(lambda points, fly_with_sut: captured.append((points, fly_with_sut)))
view.multi_point_route_requested.emit(list(view._route_builder_points), False)
assert captured == [([(28.6, 77.2), (28.7, 77.3)], False)]

view.set_armed_route_builder(None)
assert view._route_builder_fly_with_sut is None
assert view._route_builder_points == []
assert not view._any_armed()

# Render with points queued - must not crash (the new paint method).
view.set_armed_route_builder(True)
view._route_builder_points = [(28.6, 77.2), (28.7, 77.3), (28.75, 77.35)]
view._rebuild_static_layer()
assert view._static_pixmap is not None

print("PASS")
```

- [ ] **Step 9: Run it**

Run: `python route_builder_and_menu_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 10: Delete the throwaway script**

```bash
rm route_builder_and_menu_test.py
```

- [ ] **Step 11: Commit**

```bash
git add fgcore/gui/widgets/map_view.py
git commit -m "feat: add S-Turn/Standoff Orbit/Straight-Line Run to right-click, and a multi-point route builder"
```

---

### Task 4: Forward the new signal and handle it in `MainWindow`

**Files:**
- Modify: `fgcore/gui/widgets/map_panel.py`
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `MapView.multi_point_route_requested` (Task 3). `MainWindow._on_pattern_start_requested`/`_on_pattern_fly_with_sut_requested` (both already exist, unchanged - see `_on_straight_line_run_requested` for the exact precedent this task's new handler copies).
- Produces: `MapPanel.multi_point_route_requested = Signal(list, bool)`, forwarded straight through. `MainWindow._on_multi_point_route_requested(points, fly_with_sut)`.

- [ ] **Step 1: Forward the signal in `MapPanel`**

In `fgcore/gui/widgets/map_panel.py`, find this exact line:

```python
    straight_line_run_requested = Signal(float, float, float, float, bool)  # lat_a, lon_a, lat_b, lon_b, fly_with_sut
```

Add immediately after it:

```python
    multi_point_route_requested = Signal(list, bool)  # [(lat, lon), ...], fly_with_sut
```

Find this exact line:

```python
        self.map_view.straight_line_run_requested.connect(self.straight_line_run_requested)
```

Add immediately after it:

```python
        self.map_view.multi_point_route_requested.connect(self.multi_point_route_requested)
```

- [ ] **Step 2: Connect and handle it in `MainWindow`**

In `fgcore/gui/main_window.py`, find this exact line:

```python
        self._map_panel.straight_line_run_requested.connect(self._on_straight_line_run_requested)
```

Add immediately after it:

```python
        self._map_panel.multi_point_route_requested.connect(self._on_multi_point_route_requested)
```

Find this exact method (`_on_straight_line_run_requested`, shown here through its closing lines):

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

Add immediately after it:

```python

    def _on_multi_point_route_requested(self, points: list[tuple[float, float]], fly_with_sut: bool) -> None:
        """Multi-Point Route's click-to-build capture (MapView.multi_
        point_route_requested) - the same "custom" route _on_straight_
        line_run_requested already builds from exactly 2 clicks,
        generalized to any number >= 2 (enforced by MapView.
        contextMenuEvent's own route-builder branch, which only offers
        "Finish Route" at 2+ points, so this method is never reached
        with fewer)."""
        params = {
            "waypoints": points,
            "altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT,
            "speed_kt": DEFAULT_PATTERN_SPEED_KT,
            "repeat": False,
        }
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested("custom", params)
        else:
            self._on_pattern_start_requested("custom", params)
```

- [ ] **Step 3: Write a throwaway verification script**

Create `multi_point_route_handler_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from fgcore.gui.main_window import MainWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher

app = QApplication.instance() or QApplication([])

with patch.object(FlightGearLauncher, "launch", lambda self, *a, **k: None):
    window = MainWindow()

    captured = []
    with patch.object(window, "_on_pattern_start_requested", side_effect=lambda k, p: captured.append((k, p))):
        window._on_multi_point_route_requested([(28.6, 77.2), (28.7, 77.3), (28.75, 77.35)], False)
    assert len(captured) == 1
    kind, params = captured[0]
    assert kind == "custom"
    assert params["waypoints"] == [(28.6, 77.2), (28.7, 77.3), (28.75, 77.35)]
    assert params["repeat"] is False

    captured_sut = []
    with patch.object(window, "_on_pattern_fly_with_sut_requested", side_effect=lambda k, p: captured_sut.append((k, p))):
        window._on_multi_point_route_requested([(28.6, 77.2), (28.7, 77.3)], True)
    assert len(captured_sut) == 1
    assert captured_sut[0][0] == "custom"

    # The connection itself is live (not just the method existing).
    assert window._map_panel.receivers(window._map_panel.multi_point_route_requested) >= 1

    window.close()

print("PASS")
```

- [ ] **Step 4: Run it**

Run: `python multi_point_route_handler_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 5: Delete the throwaway script**

```bash
rm multi_point_route_handler_test.py
```

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py
git commit -m "feat: wire the multi-point route builder's signal to MainWindow"
```

---

### Task 5: Documentation

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`

- [ ] **Step 1: Document the pattern fixes and new right-click entries**

Read the current "The scenario options tree" section of `progress/HOW_TO_USE.md` (it documents Circle/Racetrack/Figure-8/S-Turn/Standoff Orbit dialogs and the right-click equivalents) and the map's own tooltip-adjacent prose. Add:
- A note that clicking (right-click or the tree) now places a pattern so its real flight **start** lands exactly on the clicked point (previously it was the center, which could be far away for a large pattern) - this is a behavior change worth calling out explicitly since it affects every pattern kind.
- A note on the new **Direction: Clockwise** checkbox (Circle/Racetrack/Figure-8/Standoff Orbit) and S-Turn's **Sweep left first** checkbox in the map pattern dialog.
- The right-click menu now also offers **S-Turn** (same list as Circle/Racetrack/Figure-8), **Standoff Orbit Around This** (right-click directly on an existing emitter marker), and **Straight-Line Run From Here** (arms the existing two-click mechanism, this click being point A).
- A new **Start Multi-Point Route Here** entry (New Airborne Emitter / Main Aircraft (SUT)): that click is point 1; left-click to add more points (a live dashed preview connects them); right-click again for **Finish Route (N points)** (shown once at least 2 points exist) or **Cancel Route**; Escape also cancels. Available in both Live and Simulation Mode. No dialog step - uses the same default altitude/speed, non-repeating, as Straight-Line Run.

Write the exact prose additions yourself, matching this file's existing voice/structure (see the surrounding sections for tone) - there is no single verbatim block prescribed here since the surrounding document's current exact text may have shifted since this plan was written; read it fresh before editing.

- [ ] **Step 2: Add a `PROGRESS_LOG.md` entry**

Find the current top-most session entry (the most recent one) and add a new entry above it, dated today, covering everything in this plan: the center-vs-start bug fix (what it affected, why it happened), the new clockwise/anticlockwise exposure, the three new right-click menu entries, and the new multi-point route builder (how it works, that it required zero new flight-path logic since it reuses the existing Straight-Line Run "custom" route path generalized from 2 to N points). Match the existing log's established format (a `## YYYY-MM-DD (session N) - <title>` heading, a verbatim user-report quote where applicable, then prose).

- [ ] **Step 3: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "docs: document pattern UX fixes and the multi-point route builder"
```

## Final whole-branch review notes (for the reviewer, not a task)

- Trace the full right-click-to-flying sequence for at least one newly-added pattern (e.g. right-click empty map -> S-Turn -> New Airborne Emitter -> dialog OK -> confirm via `_center_for_click_as_start` + `_pattern_flight_path` that the resulting marker's position is the clicked point, not offset) and for the multi-point route builder (arm -> several left-clicks -> Finish Route -> confirm the resulting `_sut_pattern`/`_airborne_emitter_state` route matches exactly what was clicked, in order).
- Confirm `clockwise=False` genuinely changes a real, already-placed emitter's flown path direction, not just the returned `Segment.turn_deg` sign in isolation - trace through `position_at_elapsed_time`/`_on_airborne_emitter_tick` far enough to be confident the sign is respected end to end, since no individual task's test drives a real tick loop.
- Confirm the new right-click entries and the route builder are reachable and behave identically in both Live Mode and Simulation Mode (per this plan's Global Constraints) - no task's own test constructs both modes side by side.
- Confirm `_PatternCard` (the Patterns tab's own cards, deliberately NOT touched by this plan) still behaves exactly as before - Task 2 only changed `MapPatternParamsDialog`, a separate class.
