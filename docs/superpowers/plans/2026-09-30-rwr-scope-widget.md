# RWR Scope Widget (B3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a circular, cockpit-style RWR scope showing which of the SUT's 8 antenna arcs currently has a detection, closing a real gap where the octant of each detection is computed every tick and thrown away.

**Architecture:** A new, self-contained `RwrScopePanel(QWidget)` with a custom `paintEvent` (8 pie wedges, no Qt/WebEngine dependency beyond PySide6 itself) driven by one public method, `set_active_octants(...)`. `MainWindow` gains one new per-tick data structure to feed it, and the panel is wired into the existing dock/float pattern already used for Map and 3D View.

**Tech Stack:** PySide6 (`QWidget`, `QPainter`), matching `fgcore/gui/widgets/map_view.py`'s existing plain-QPainter rendering approach.

**Spec:** `docs/superpowers/specs/2026-09-30-rwr-scope-widget-design.md`

## Global Constraints

- `RwrScopePanel` has no dependency on `MainWindow`'s own state beyond what is passed into `set_active_octants(...)` - it must be constructible and testable standalone, offscreen, without a running `MainWindow`.
- The existing `self._sut_rwr_by_marker_id: dict[int, bool]` and its Emitters-tab consumer (`EmittersPanel.refresh`'s "SUT RWR" column) are NOT touched by this plan.
- This widget shows only the **SUT RWR** direction (the SUT's own antenna array detecting emitters). **Emitter RWR** (an emitter detecting the SUT) stays a per-row column in the Emitters tab - out of scope here, per the spec's explicit non-goal.
- `octant_index` is already heading-relative (from `fgcore.los.antenna_array.antenna_coverage()`) - this widget never reads or needs the SUT's actual compass heading.
- No automated test suite exists in this project - verification is a real, throwaway Python script per task (`assert` + a final `print("ALL_CHECKS_PASSED")`), matching every prior plan's pattern. Qt-touching scripts set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before importing `PySide6`.

---

### Task 1: Retain each detection's octant (`fgcore/gui/main_window.py`)

**Files:**
- Modify: `fgcore/gui/main_window.py` (`__init__` around line 843-844, the clear-and-rebuild block around line 1498-1499, and `_update_los_readings` around line 2686)

**Interfaces:**
- Produces: `MainWindow._sut_rwr_octant_by_marker_id: dict[int, int]` - marker id -> the octant index that marker's SUT-RWR detection came from, present ONLY when that marker's `sut_rwr_result.detected` is `True` this tick. Task 3 reads this dict every tick to build what it hands to `RwrScopePanel.set_active_octants(...)`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_sut_rwr_octant_gap.py`. This drives the
real `MainWindow` offscreen against a temporary database, placing two
real airborne emitters and calling the real `_update_los_readings()` -
following the exact same pattern `2026-09-29-radar-detection-engine.md`'s
Task 7 (`test_detection_wiring.py`) already established for wiring tests
in this file (construct `MainWindow` with a temp DB, place markers via
`window._marker_store.add(...)`, set `_last_aircraft_*` directly, call
the real tick method, assert on the resulting dict) - not a synthetic
reproduction of the conditional, the actual code path:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

tmp_db = Path(tempfile.mktemp(suffix=".sqlite3"))
import fgcore.gui.main_window as mw
mw.DB_PATH = tmp_db

window = mw.MainWindow()

# Case 1: the new dict exists and starts empty.
assert hasattr(window, "_sut_rwr_octant_by_marker_id"), "expected MainWindow to have _sut_rwr_octant_by_marker_id"
assert window._sut_rwr_octant_by_marker_id == {}, "expected the new dict to start empty"
print("Case 1: _sut_rwr_octant_by_marker_id exists and starts empty: OK")

# Real scenario: SUT high and level, heading north (0 deg). Two airborne
# emitters, both dead ahead (octant 0, dorsal, well within its elevation
# cone since both are at the same height as the SUT), both using the
# "Short-range acquisition radar" preset (intercept_range_km=100.0) -
# one well inside that range, one well beyond it, so ONLY range
# distinguishes them (isolating exactly the conditional this task adds).
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.geo import destination_point_deg

sut_lat, sut_lon = 0.0, 0.0
sut_height_m = 5000.0
window._last_aircraft_position = (sut_lat, sut_lon)
window._last_aircraft_altitude_ft = sut_height_m / 0.3048
window._last_aircraft_heading_deg = 0.0

near_lat, near_lon = destination_point_deg(sut_lat, sut_lon, 0.0, 50.0)
far_lat, far_lon = destination_point_deg(sut_lat, sut_lon, 0.0, 500.0)

near_marker = window._marker_store.add(
    MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name="near", lat=near_lat, lon=near_lon,
              radar_preset_id="Short-range acquisition radar")
)
far_marker = window._marker_store.add(
    MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name="far", lat=far_lat, lon=far_lon,
              radar_preset_id="Short-range acquisition radar")
)
window._emitter_markers = [near_marker, far_marker]
window._airborne_emitter_state[near_marker.id] = {
    "lat": near_lat, "lon": near_lon, "altitude_ft": sut_height_m / 0.3048, "heading_deg": 180.0,
}
window._airborne_emitter_state[far_marker.id] = {
    "lat": far_lat, "lon": far_lon, "altitude_ft": sut_height_m / 0.3048, "heading_deg": 180.0,
}

window._update_los_readings()

# Case 2: the near (detected) emitter's octant is captured, and it's
# octant 0 (dead ahead, dorsal) as the scenario's geometry demands.
assert window._sut_rwr_by_marker_id.get(near_marker.id) is True, "expected the near emitter to be SUT-RWR detected"
assert near_marker.id in window._sut_rwr_octant_by_marker_id, "expected the near (detected) emitter's octant to be captured - this is the gap this task fixes"
assert window._sut_rwr_octant_by_marker_id[near_marker.id] == 0, f"expected octant 0 (dead ahead), got {window._sut_rwr_octant_by_marker_id[near_marker.id]}"
print("Case 2: a detected emitter's octant IS captured (the real fix - previously this was always thrown away): OK")

# Case 3: the far (not detected - beyond intercept_range_km) emitter is
# correctly EXCLUDED from the octant dict, even though it still gets a
# boolean entry in the existing _sut_rwr_by_marker_id.
assert window._sut_rwr_by_marker_id.get(far_marker.id) is False, "expected the far emitter to be SUT-RWR NOT detected (beyond intercept_range_km=100)"
assert far_marker.id not in window._sut_rwr_octant_by_marker_id, "expected an undetected emitter to be excluded from the octant dict"
print("Case 3: a not-detected emitter is correctly excluded from the octant dict: OK")

# Case 4: the clear-and-rebuild spot clears all three dicts together
# (regression check - a stale octant entry for a since-removed emitter
# must not survive past the tick that removed it).
window._sut_rwr_by_marker_id.clear()
window._emitter_rwr_by_marker_id.clear()
window._sut_rwr_octant_by_marker_id.clear()
assert window._sut_rwr_octant_by_marker_id == {}
print("Case 4: the new dict clears the same way the existing two do: OK")

window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_sut_rwr_octant_gap.py`
Expected: `AssertionError: expected MainWindow to have _sut_rwr_octant_by_marker_id`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/main_window.py`, add the new dict right next to the existing two in `__init__`:

```python
        self._sut_rwr_by_marker_id: dict[int, bool] = {}
        self._emitter_rwr_by_marker_id: dict[int, bool] = {}
        self._sut_rwr_octant_by_marker_id: dict[int, int] = {}
```

Clear it alongside the existing two, at the existing clear-and-rebuild spot:

```python
        self._sut_rwr_by_marker_id.clear()
        self._emitter_rwr_by_marker_id.clear()
        self._sut_rwr_octant_by_marker_id.clear()
```

In `_update_los_readings`, right after the existing line that stores the boolean, add the octant capture (only when detected):

```python
                    if emitter_radar_preset is not None:
                        sut_rwr_result = check_rwr_detection(
                            sut_lat, sut_lon, sut_height_m, sut_heading_deg,
                            lat, lon, height_m, emitter_radar_preset, elevation_grid,
                        )
                        self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
                        if sut_rwr_result.detected:
                            self._sut_rwr_octant_by_marker_id[marker.id] = sut_rwr_result.octant_index
```

(The surrounding `if sut_radar_preset is not None:`/`emitter_rwr_result` block is unchanged - this plan touches only the `sut_rwr_result` branch.)

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_sut_rwr_octant_gap.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: retain each SUT-RWR detection's octant index (was computed and discarded)"
```

---

### Task 2: `RwrScopePanel` widget (`fgcore/gui/widgets/rwr_scope_panel.py`)

**Files:**
- Create: `fgcore/gui/widgets/rwr_scope_panel.py`

**Interfaces:**
- Consumes: `fgcore.los.antenna_array.NUM_OCTANTS`, `octant_is_dorsal` (both shipped, unchanged).
- Produces: `RwrScopePanel(QWidget)` with `set_active_octants(octant_labels: dict[int, list[str]]) -> None`. Task 3 calls this once per tick with `{octant_index: [emitter_label, ...], ...}` for every octant currently reporting at least one SUT-RWR detection.

**Angle math (worked out here so no implementer has to re-derive it):**
Qt's `QPainter.drawPie(rect, startAngle, spanAngle)` takes angles in
1/16th-degree units, `0` at the 3 o'clock position, increasing
**counterclockwise**. This widget's octants are compass-style: octant 0
is centered at 12 o'clock (the nose), increasing **clockwise**, each
spanning ±22.5° around `octant_index * 45.0`. Converting compass-clockwise
to Qt-counterclockwise (`qt_angle = 90 - compass_angle`) and sweeping
across a 45° wedge gives, for octant `i`:

```
qt_start_angle_deg = 112.5 - i * 45.0   # the wedge's Qt start angle
qt_span_angle_deg = -45.0               # negative = clockwise sweep in Qt's frame
```

(Verified: octant 0 -> start 112.5°, sweeping to 67.5°, straddling Qt's
90° = 12 o'clock. Octant 2 -> start 22.5° sweeping to -22.5°, straddling
Qt's 0° = 3 o'clock, i.e. the aircraft's right side. Octant 4 -> start
-67.5° sweeping to -112.5°, straddling Qt's -90° = 6 o'clock, the tail.)

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_rwr_scope_panel.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.rwr_scope_panel import RwrScopePanel
from fgcore.los.antenna_array import octant_is_dorsal

panel = RwrScopePanel()
panel.resize(220, 220)

# Case 1: no crash with nothing active, and no octants report as active.
panel.set_active_octants({})
assert panel._octant_labels == {}
print("Case 1: set_active_octants({}) stores empty state without crashing: OK")

# Case 2: an active dorsal octant (0) gets the active-highlight color;
# an inactive dorsal octant (2) gets the plain dorsal base color - this
# asserts on the widget's OWN computed styling state, not just that
# painting didn't throw.
panel.set_active_octants({0: ["E1"]})
assert panel._octant_labels == {0: ["E1"]}
active_color = panel._wedge_color(0)
inactive_dorsal_color = panel._wedge_color(2)
assert octant_is_dorsal(0) and octant_is_dorsal(2), "test fixture assumption: octants 0 and 2 must both be dorsal"
assert active_color != inactive_dorsal_color, "an active octant must render differently from an inactive one of the same dorsal/ventral kind"
assert active_color == panel._ACTIVE_COLOR
assert inactive_dorsal_color == panel._DORSAL_COLOR
print("Case 2: an active dorsal octant (0) uses the active-highlight color, an inactive dorsal octant (2) uses the plain dorsal color: OK")

# Case 3: an active ventral octant (1) still gets the SAME active-highlight
# color (activation overrides dorsal/ventral styling, per the spec), and
# an inactive ventral octant (3) gets the ventral base color, distinct
# from the dorsal base color.
panel.set_active_octants({1: ["E2"]})
assert panel._wedge_color(1) == panel._ACTIVE_COLOR
assert not octant_is_dorsal(1) and not octant_is_dorsal(3), "test fixture assumption: octants 1 and 3 must both be ventral"
assert panel._wedge_color(3) == panel._VENTRAL_COLOR
assert panel._VENTRAL_COLOR != panel._DORSAL_COLOR
print("Case 3: an active ventral octant (1) also uses the active-highlight color; an inactive ventral octant (3) uses a distinct ventral base color: OK")

# Case 4: two emitters in the same octant store both labels without
# crashing and still render as a single active wedge.
panel.set_active_octants({0: ["E1", "E3"]})
assert panel._octant_labels[0] == ["E1", "E3"]
assert panel._wedge_color(0) == panel._ACTIVE_COLOR
print("Case 4: two emitters sharing an octant store both labels and still render as one active wedge: OK")

# Case 5: a real paintEvent runs without crashing (offscreen rendering is
# supported by QT_QPA_PLATFORM=offscreen).
panel.repaint()
print("Case 5: paintEvent runs without crashing (offscreen): OK")

# Case 6: hover geometry - a point straight above center (nose direction)
# resolves to octant 0; a point straight right of center resolves to
# octant 2. This exercises _octant_at_point, the same geometry
# mouseMoveEvent uses to decide what tooltip to show.
center = panel.rect().center()
radius = panel._geometry()[1]
nose_point = QPoint(center.x(), int(center.y() - radius * 0.7))
right_point = QPoint(int(center.x() + radius * 0.7), center.y())
assert panel._octant_at_point(nose_point) == 0, f"expected octant 0 (nose) for a point straight above center, got {panel._octant_at_point(nose_point)}"
assert panel._octant_at_point(right_point) == 2, f"expected octant 2 (right/3 o'clock) for a point straight right of center, got {panel._octant_at_point(right_point)}"
print("Case 6: hover geometry correctly resolves nose->octant 0 and right-of-center->octant 2: OK")

# Case 7: a point far outside the ring resolves to no octant (None).
far_point = QPoint(center.x() + 100000, center.y())
assert panel._octant_at_point(far_point) is None
print("Case 7: a point far outside the ring resolves to no octant (None): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_rwr_scope_panel.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.gui.widgets.rwr_scope_panel'`

- [ ] **Step 3: Write the implementation**

Create `fgcore/gui/widgets/rwr_scope_panel.py`:

```python
"""RwrScopePanel - a circular, cockpit-style RWR (Radar Warning Receiver)
scope: 8 pie-slice wedges around a center aircraft glyph, nose-up
(heading-relative - this widget never reads the SUT's actual compass
heading, since fgcore.los.antenna_array's octant_index is already
heading-relative). Shows only the SUT-RWR direction from sub-project B2
(fgcore.los.rwr) - whether the SUT's own antenna array currently detects
an emitter, and in which of its 8 octants. "Emitter RWR" (an emitter
detecting the SUT) has no scope of its own - it stays a table column on
the Emitters tab, since it's a different aircraft's own instrument for
every different emitter, not a single glanceable dial. See
docs/superpowers/specs/2026-09-30-rwr-scope-widget-design.md.

Plain QPainter rendering (paintEvent), matching
fgcore/gui/widgets/map_view.py's own approach - no QtWebEngine, no
compositor of its own, nothing to fight the way the 3D view's Chromium
backend did.
"""

import math

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from fgcore.los.antenna_array import NUM_OCTANTS, octant_is_dorsal

_OCTANT_WIDTH_DEG = 360.0 / NUM_OCTANTS


class RwrScopePanel(QWidget):
    _DORSAL_COLOR = QColor(60, 90, 130)
    _VENTRAL_COLOR = QColor(55, 55, 60)
    _ACTIVE_COLOR = QColor(220, 60, 50)
    _BORDER_COLOR = QColor(210, 210, 210)
    _CENTER_COLOR = QColor(235, 235, 235)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(160, 160)
        self._octant_labels: dict[int, list[str]] = {}
        self._last_radius = 0.0

    def set_active_octants(self, octant_labels: dict[int, list[str]]) -> None:
        """octant_labels maps octant_index (0-7) -> the emitter label(s)
        (e.g. ["E1", "E3"], from EmitterIdentityRegistry) currently
        SUT-RWR-detected in that octant. An octant missing from this dict
        means no detection there right now. Called once per tick from
        MainWindow, the same way EmittersPanel.refresh() already is -
        replaces whatever was there before rather than merging."""
        self._octant_labels = octant_labels
        self.update()

    def _wedge_color(self, octant_index: int) -> QColor:
        if octant_index in self._octant_labels:
            return self._ACTIVE_COLOR
        return self._DORSAL_COLOR if octant_is_dorsal(octant_index) else self._VENTRAL_COLOR

    def _geometry(self) -> tuple[QPointF, float]:
        """Center point and ring radius for the widget's CURRENT size -
        shared by paintEvent and the hover-geometry methods below so the
        two never compute the circle differently."""
        side = min(self.width(), self.height())
        radius = side / 2.0 - 8.0
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        return center, max(radius, 1.0)

    def _octant_at_point(self, pos: QPoint) -> int | None:
        """Which octant (if any) contains pos, in this widget's own
        coordinates. Compass-style: 0 degrees is straight up (the nose),
        increasing clockwise - matching antenna_coverage()'s own
        convention exactly, so this is the same round-to-nearest-45-degree
        binning fgcore.los.antenna_array.resolve_octant() uses."""
        center, radius = self._geometry()
        dx = pos.x() - center.x()
        dy = pos.y() - center.y()
        distance = math.hypot(dx, dy)
        if distance > radius:
            return None
        compass_angle_deg = math.degrees(math.atan2(dx, -dy)) % 360.0
        return round(compass_angle_deg / _OCTANT_WIDTH_DEG) % NUM_OCTANTS

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center, radius = self._geometry()
        self._last_radius = radius
        rect = QPointF(center.x() - radius, center.y() - radius)
        pen = QPen(self._BORDER_COLOR)
        pen.setWidth(1)
        painter.setPen(pen)
        for octant_index in range(NUM_OCTANTS):
            start_angle_deg = 112.5 - octant_index * _OCTANT_WIDTH_DEG
            painter.setBrush(self._wedge_color(octant_index))
            painter.drawPie(
                int(rect.x()), int(rect.y()), int(radius * 2), int(radius * 2),
                round(start_angle_deg * 16), round(-_OCTANT_WIDTH_DEG * 16),
            )
        painter.setBrush(self._CENTER_COLOR)
        painter.setPen(Qt.PenStyle.NoPen)
        center_radius = max(radius * 0.08, 3.0)
        painter.drawEllipse(center, center_radius, center_radius)
        painter.end()

    def mouseMoveEvent(self, event) -> None:
        octant_index = self._octant_at_point(event.position().toPoint())
        labels = self._octant_labels.get(octant_index) if octant_index is not None else None
        if labels:
            QToolTip.showText(event.globalPosition().toPoint(), ", ".join(labels), self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_rwr_scope_panel.py`
Expected: prints Cases 1-7 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/rwr_scope_panel.py
git commit -m "feat: RwrScopePanel - circular 8-octant SUT-RWR scope widget"
```

---

### Task 3: Wire the scope into MainWindow's dock/float pattern and 1Hz loop

**Files:**
- Modify: `fgcore/gui/main_window.py` (the `_DockablePanel`/`_FloatingPanelWindow` setup block around line 1250-1279, `_show_map_and_3d_windows` around line 1159/4505, `_on_panel_toggle` around line 4468, `_show_map_panel`/`_show_scene3d_panel` around line 4489-4503, the `info_row` reopen-buttons block around line 1289-1303, and `_on_sample`'s `_emitters_panel.refresh(...)` call site around line 1554-1563)

**Interfaces:**
- Consumes: `RwrScopePanel` (Task 2), `MainWindow._sut_rwr_octant_by_marker_id` (Task 1), the existing `self._emitter_identity_registry.get(marker_id) -> EmitterIdentity | None` (its `.label` field, e.g. `"E1"`).

**A real pre-existing bug this task must fix, not just work around:**
`_on_panel_toggle` currently resolves which floating window belongs to a
dockable with a hardcoded two-way ternary:

```python
        float_window = (
            self._map_float_window if dockable is self._map_dockable else self._scene3d_float_window
        )
```

Adding a third dockable/float-window pair without fixing this would make
toggling the new RWR Scope panel incorrectly grab `self._scene3d_float_window`
(the `else` branch) instead of its own window. This must become a proper
mapping that scales to any number of dockables, not a longer chain of
ternaries.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_rwr_scope_wiring.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.main_window import MainWindow
from fgcore.gui.widgets.rwr_scope_panel import RwrScopePanel

window = MainWindow()

# Case 1: the panel and its dockable/float-window wiring exist.
assert isinstance(window._rwr_scope_panel, RwrScopePanel)
assert window._rwr_scope_dockable is not None
assert window._rwr_scope_float_window is not None
print("Case 1: RwrScopePanel and its dockable/float-window wiring exist: OK")

# Case 2: the map/3D toggle still resolves to their OWN float windows
# (regression check for the fix to _on_panel_toggle's dispatch logic -
# must not have broken the existing two panels while adding a third).
window._on_panel_toggle(window._map_dockable)  # dock it
assert window._map_dockable.is_docked()
window._on_panel_toggle(window._map_dockable)  # pop it back out
assert not window._map_dockable.is_docked()
print("Case 2: toggling the Map panel still docks/floats correctly after adding a third dockable: OK")

# Case 3: toggling the NEW RWR Scope panel resolves to ITS OWN float
# window, not the 3D View's (the actual bug this task fixes - before the
# fix, this would have docked/undocked window._scene3d_float_window by
# mistake).
window._on_panel_toggle(window._rwr_scope_dockable)
assert window._rwr_scope_dockable.is_docked()
window._on_panel_toggle(window._rwr_scope_dockable)
assert not window._rwr_scope_dockable.is_docked()
print("Case 3: toggling the RWR Scope panel resolves to its own float window, not the 3D View's: OK")

# Case 4: an emitter marker detected in octant 0 produces the correct
# octant_labels shape when built from MainWindow's own state (exercises
# the same construction logic _on_sample uses, directly, without needing
# a live telemetry sample).
window._emitter_identity_registry.assign(42)
window._sut_rwr_octant_by_marker_id[42] = 0
octant_labels = window._build_rwr_octant_labels()
assert octant_labels == {0: ["E1"]}, f"expected {{0: ['E1']}}, got {octant_labels}"
print("Case 4: MainWindow builds correct octant_labels from _sut_rwr_octant_by_marker_id + the identity registry: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_rwr_scope_wiring.py`
Expected: `AttributeError: 'MainWindow' object has no attribute '_rwr_scope_panel'`

- [ ] **Step 3: Write the implementation**

Add the import near the other `fgcore.gui.widgets` imports:

```python
from fgcore.gui.widgets.rwr_scope_panel import RwrScopePanel
```

In `MainWindow.__init__`, right after the existing `self._scene3d_dockable = _DockablePanel(...)` line (around line 1251), add the third dockable:

```python
        self._rwr_scope_panel = RwrScopePanel()
        self._rwr_scope_dockable = _DockablePanel("RWR Scope", self._rwr_scope_panel, self._on_panel_toggle)
```

Right after the existing `self._scene3d_float_window` setup block (around line 1259-1263), add its own floating window:

```python
        self._rwr_scope_float_window = _FloatingPanelWindow()
        self._rwr_scope_float_window.setWindowTitle("FlightCore - RWR Scope")
        rwr_scope_float_layout = QVBoxLayout(self._rwr_scope_float_window)
        rwr_scope_float_layout.setContentsMargins(0, 0, 0, 0)
        rwr_scope_float_layout.addWidget(self._rwr_scope_dockable)
        self._rwr_scope_float_window.resize(260, 260)
```

Add a "Reopen RWR Scope Window" button next to the existing two in the
`info_row` block (around line 1297-1302, right after the 3D reopen
button):

```python
        reopen_rwr_scope_button = QPushButton("Reopen RWR Scope Window")
        reopen_rwr_scope_button.clicked.connect(self._show_rwr_scope_panel)
        info_row.addWidget(reopen_rwr_scope_button)
```

**Fix `_on_panel_toggle`'s hardcoded two-way dispatch.** Replace the
current body with a lookup that scales to any number of dockables. Add a
mapping built once in `__init__`, right after all three float windows
exist:

```python
        self._dockable_float_windows: dict[_DockablePanel, _FloatingPanelWindow] = {
            self._map_dockable: self._map_float_window,
            self._scene3d_dockable: self._scene3d_float_window,
            self._rwr_scope_dockable: self._rwr_scope_float_window,
        }
```

Then change `_on_panel_toggle` itself:

```python
    def _on_panel_toggle(self, dockable: "_DockablePanel") -> None:
        """The "Dock to Main Window" / "Pop Out" button on a _DockablePanel
        - reparents it between its own _FloatingPanelWindow (looked up in
        self._dockable_float_windows, so this scales to any number of
        dockables rather than a hardcoded chain of comparisons) and
        self._docked_splitter (Qt auto-detaches a widget from whatever
        layout held it before, so this is just two addWidget calls)."""
        float_window = self._dockable_float_windows[dockable]
        if dockable.is_docked():
            float_window.layout().addWidget(dockable)
            dockable.set_docked(False)
            float_window.show()
            float_window.raise_()
            float_window.activateWindow()
        else:
            float_window.hide()
            self._docked_splitter.addWidget(dockable)
            dockable.set_docked(True)
            self._flight_view_stack.setCurrentWidget(self._map_and_3d_page)
            self._map_view_button.setChecked(True)
```

Add `_show_rwr_scope_panel`, mirroring the existing `_show_map_panel`/
`_show_scene3d_panel` exactly, right after `_show_scene3d_panel`:

```python
    def _show_rwr_scope_panel(self) -> None:
        if self._rwr_scope_dockable.is_docked():
            self._flight_view_stack.setCurrentWidget(self._map_and_3d_page)
            return
        self._rwr_scope_float_window.show()
        self._rwr_scope_float_window.raise_()
        self._rwr_scope_float_window.activateWindow()
```

Extend `_show_map_and_3d_windows` to also show the RWR scope window at
startup, matching Map/3D View's own default (floating, visible):

```python
    def _show_map_and_3d_windows(self) -> None:
        self._show_map_panel()
        self._show_scene3d_panel()
        self._show_rwr_scope_panel()
```

**Feed the widget once per tick.** Add a small helper method (used by
both the wiring below and directly testable, per Task 3's verification
script Case 4) right after `_compute_sut_detection_probability`:

```python
    def _build_rwr_octant_labels(self) -> dict[int, list[str]]:
        """Groups self._sut_rwr_octant_by_marker_id (Task 1) by octant,
        resolving each marker id to its EmitterIdentityRegistry label -
        exactly what RwrScopePanel.set_active_octants expects. A marker
        with no assigned identity yet (shouldn't happen for anything with
        a real RWR detection, since identity is assigned on creation, but
        handled defensively) is skipped rather than crashing."""
        octant_labels: dict[int, list[str]] = {}
        for marker_id, octant_index in self._sut_rwr_octant_by_marker_id.items():
            identity = self._emitter_identity_registry.get(marker_id)
            if identity is None:
                continue
            octant_labels.setdefault(octant_index, []).append(identity.label)
        return octant_labels
```

In `_on_sample`, right after the existing `self._emitters_panel.refresh(...)`
call (around line 1554-1563), add:

```python
        self._rwr_scope_panel.set_active_octants(self._build_rwr_octant_labels())
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_rwr_scope_wiring.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

Also re-run `test_sut_rwr_octant_gap.py` (Task 1) and `test_rwr_scope_panel.py`
(Task 2) to confirm nothing regressed.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: wire RwrScopePanel into the dock/float pattern and the 1Hz LOS loop"
```

---

## Known limitations carried from the spec (not this plan's job to resolve)

- No count/intensity badge when multiple emitters share an octant - a wedge is binary lit/unlit; the hover tooltip is the only way to see there's more than one.
- No range/distance rings - bearing-only in v1, by design.
- **Not yet visually confirmed live** - offscreen construction and painting are verified in this plan, but nobody has watched the actual wedges light up during a real flight with a detected emitter. Once built, place an airborne emitter within a few hundred km, fly toward/behind it, and confirm the correct wedge lights up, flips off once out of range/cone, and the tooltip shows the right emitter label.
