# SUT Pattern Teleport + Start Marker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an explicit "Teleport aircraft to start" option to the map's right-click "Fly Pattern Here" dialog for the main aircraft (SUT), repositioning the real FlightGear-simulated aircraft directly onto the pattern's own start state, plus a persistent, distinctive map marker showing where any SUT pattern began (teleported or not), visible through every lap of a repeating loop.

**Architecture:** A new `AutopilotController.reposition_aircraft` method writes position/orientation/velocity properties to the real aircraft in one batched telnet burst, bookended by a brief `/sim/freeze/position` freeze/unfreeze (the standard FlightGear mechanism for safely injecting a new state into a running JSBSim simulation). A new checkbox in the existing `MapPatternParamsDialog` opts in per-click. `MapView`/`MapPanel` gain a small start-marker pair mirroring the existing pattern-preview pair exactly.

**Tech Stack:** Python, PySide6, the existing `TelnetPropertyClient`/`AutopilotController` telnet layer.

**Spec:** `docs/superpowers/specs/2026-10-08-sut-pattern-teleport-design.md`

## Global Constraints

- No automated test suite exists in this project — verification is a real, throwaway Python script per task (`assert` + a final print of "ALL_CHECKS_PASSED"), deleted after it passes.
- Qt-touching scripts set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before importing PySide6, and construct `QApplication.instance() or QApplication(sys.argv)` once.
- **This feature cannot be fully verified by a throwaway Python script.** Task 1's reposition logic is tested against a fake telnet client (verifying the exact property/value pairs and batching), but whether the real aircraft actually settles smoothly in a live FlightGear session cannot be confirmed without you trying it — flag this prominently in the final report, same as the spec's own Known Limitations.
- The reposition write MUST happen inside one `client.batch()` block, bookended by `/sim/freeze/position` True then False, matching the project's own established reasoning for why a live, JSBSim-simulated aircraft's position/orientation/velocity properties can't just be written unfrozen (unlike a synthetic airborne emitter, which has no real flight dynamics fighting the write).
- Today's existing "fly over and intercept" SUT pattern behavior must be completely unchanged when the new checkbox is unchecked (the default) — this is an explicit opt-in, not a behavior change to the existing path.
- The checkbox only appears when `fly_with_sut` is true for a given "Fly Pattern Here" invocation — a new airborne emitter has no real flight dynamics to teleport.

---

### Task 1: `AutopilotController.reposition_aircraft`

**Files:**
- Modify: `fgcore/autopilot/controller.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Produces: `AutopilotController.reposition_aircraft(lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float) -> None`, and a free function `_reposition_sut_action(client, lat, lon, altitude_ft, heading_deg, speed_kt) -> None` (the actual property-write sequence, extracted so it can be tested directly against a fake client without a real telnet connection/worker thread). Task 4 calls `reposition_aircraft` with the pattern's own start state.

- [ ] **Step 1: Write the failing test**

Create `test_reposition_aircraft.py` in the repo root:

```python
from contextlib import contextmanager

from fgcore.autopilot.controller import _reposition_sut_action, _KT_TO_FPS


class _FakeClient:
    """Records every set() call in order, and tracks whether batch()
    was actually used (mirroring TelnetPropertyClient's own batch()
    context manager shape, not its real telnet behavior)."""

    def __init__(self):
        self.calls: list[tuple[str, object]] = []
        self.batched = False

    @contextmanager
    def batch(self):
        self.batched = True
        yield

    def set(self, path: str, value) -> None:
        self.calls.append((path, value))


client = _FakeClient()
_reposition_sut_action(client, 12.5, 77.6, 5000.0, 90.0, 120.0)

assert client.batched, "expected the whole write to happen inside one batch() block"
print("Case 1: the write happens inside a single batch() block: OK")

assert client.calls[0] == ("/sim/freeze/position", True), f"expected the first call to freeze position, got {client.calls[0]}"
assert client.calls[-1] == ("/sim/freeze/position", False), f"expected the last call to unfreeze position, got {client.calls[-1]}"
print("Case 2: /sim/freeze/position is set True first and False last: OK")

by_path = dict(client.calls)
assert by_path["/position/latitude-deg"] == 12.5
assert by_path["/position/longitude-deg"] == 77.6
assert by_path["/position/altitude-ft"] == 5000.0
assert by_path["/orientation/heading-deg"] == 90.0
assert by_path["/orientation/pitch-deg"] == 0.0
assert by_path["/orientation/roll-deg"] == 0.0
print("Case 3: position/orientation properties match the given lat/lon/altitude/heading, leveled pitch/roll: OK")

expected_uBody_fps = 120.0 * _KT_TO_FPS
assert abs(by_path["/velocities/uBody-fps"] - expected_uBody_fps) < 1e-9, (
    f"expected {expected_uBody_fps} ft/s (120kt converted), got {by_path['/velocities/uBody-fps']}"
)
assert by_path["/velocities/vBody-fps"] == 0.0
assert by_path["/velocities/wBody-fps"] == 0.0
assert by_path["/velocities/vertical-speed-fps"] == 0.0
print("Case 4: velocity properties set a clean forward speed (120kt converted to ft/s) with zero sideslip/climb/roll rates: OK")

# Case 5: zero speed is a valid input (e.g. a pattern configured with
# speed_kt=0) and must not raise or produce a nonsensical value.
client2 = _FakeClient()
_reposition_sut_action(client2, 0.0, 0.0, 1000.0, 0.0, 0.0)
assert dict(client2.calls)["/velocities/uBody-fps"] == 0.0
print("Case 5: speed_kt=0.0 is handled without error, producing zero forward velocity: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_reposition_aircraft.py`
Expected: `ImportError: cannot import name '_reposition_sut_action' from 'fgcore.autopilot.controller'`

- [ ] **Step 3: Write the implementation**

In `fgcore/autopilot/controller.py`, find this exact block:

```python
from fgcore.network.telnet_client import TelnetPropertyClient, TelnetError

HEADING_LOCK_PATH = "/autopilot/locks/heading"
```

Replace it with:

```python
from fgcore.network.telnet_client import TelnetPropertyClient, TelnetError

# 1 knot = 1.68781 ft/s - the real aircraft's velocity properties below
# are body-axis feet/second, not knots.
_KT_TO_FPS = 1.68781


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
```

Then find this exact block:

```python
    def set_route_active(self, active: bool) -> None:
        self._submit(
            lambda client: client.set(ROUTE_MANAGER_ACTIVE_PATH, "1" if active else "0"), "route_active"
        )

    # -- airborne emitters ---------------------------------------------------
```

Replace it with:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python test_reposition_aircraft.py`
Expected: prints Cases 1-5 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Delete the throwaway test and commit**

```bash
rm test_reposition_aircraft.py
git add fgcore/autopilot/controller.py
git commit -m "feat: AutopilotController.reposition_aircraft - instantly place the real SUT at a given state"
```

---

### Task 2: "Teleport aircraft to start" checkbox on `MapPatternParamsDialog`

**Files:**
- Modify: `fgcore/gui/widgets/patterns_panel.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: nothing from Task 1 — this task only touches the dialog widget.
- Produces: `MapPatternParamsDialog.__init__` gains a new keyword-only parameter `fly_with_sut: bool = False`; `dimensions()`'s returned dict gains a `"teleport": bool` key (always present, `False` when the checkbox doesn't exist). Task 4 reads both.

- [ ] **Step 1: Write the failing test**

Create `test_pattern_teleport_checkbox.py` in the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.patterns_panel import MapPatternParamsDialog

# Case 1: fly_with_sut=False (new-airborne-emitter branch) - no
# checkbox at all, teleport always reads False.
dialog_emitter = MapPatternParamsDialog("circle", {}, fly_with_sut=False)
assert dialog_emitter.teleport_checkbox is None, "expected no teleport checkbox for a new-emitter dialog"
assert dialog_emitter.dimensions()["teleport"] is False
print("Case 1: fly_with_sut=False gives no checkbox, dimensions()['teleport'] is False: OK")

# Case 2: fly_with_sut=True (main aircraft branch) - checkbox exists,
# defaults unchecked.
dialog_sut = MapPatternParamsDialog("circle", {}, fly_with_sut=True)
assert dialog_sut.teleport_checkbox is not None, "expected a teleport checkbox for the SUT dialog"
assert dialog_sut.teleport_checkbox.isChecked() is False, "expected the teleport checkbox to default unchecked"
assert dialog_sut.dimensions()["teleport"] is False
print("Case 2: fly_with_sut=True gives a teleport checkbox, defaulting unchecked: OK")

# Case 3: checking it flips dimensions()['teleport'] to True.
dialog_sut.teleport_checkbox.setChecked(True)
assert dialog_sut.dimensions()["teleport"] is True
print("Case 3: checking the teleport checkbox flips dimensions()['teleport'] to True: OK")

# Case 4: every existing field (size/altitude/speed/repeat) still
# works exactly as before - this task must not disturb them.
assert "altitude_ft" in dialog_sut.dimensions()
assert "speed_kt" in dialog_sut.dimensions()
assert "repeat" in dialog_sut.dimensions()
assert "diameter_km" in dialog_sut.dimensions()  # circle's own dimension field
print("Case 4: every pre-existing dimension/altitude/speed/repeat field is still present: OK")

dialog_emitter.deleteLater()
dialog_sut.deleteLater()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_pattern_teleport_checkbox.py`
Expected: `TypeError: MapPatternParamsDialog.__init__() got an unexpected keyword argument 'fly_with_sut'`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/patterns_panel.py`, find this exact block:

```python
    def __init__(self, kind: str, initial: dict | None = None, parent=None):
        super().__init__(parent)
        self._kind = kind
        title = PATTERN_KIND_TITLES[kind]
        self.setWindowTitle(f"Fly {title} Pattern Here - set size")
        initial = initial or {}

        self._dimension_fields = _dimension_fields_for(kind, initial)
        self.altitude_spin = _spin(0.0, 60000.0, 0, initial.get("altitude_ft", DEFAULT_PATTERN_ALTITUDE_FT))
        self.speed_spin = _spin(0.0, 2000.0, 0, initial.get("speed_kt", DEFAULT_PATTERN_SPEED_KT))
        self.repeat_checkbox = QCheckBox("Repeat")
        self.repeat_checkbox.setChecked(bool(initial.get("repeat", True)))
        self.repeat_checkbox.setToolTip("Repeat the pattern indefinitely, or fly it once and stop.")

        form = QFormLayout()
        for _key, label, spin in self._dimension_fields:
            form.addRow(label, spin)
        form.addRow("Height / altitude (ft):", self.altitude_spin)
        form.addRow("Speed (kt):", self.speed_spin)
        form.addRow("Repeat:", self.repeat_checkbox)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def dimensions(self) -> dict:
        """Just the size/shape fields (params still needs center_lat/lon
        merged in by the caller, same as DEFAULT_PATTERN_DIMENSIONS[kind]
        already required) plus altitude/speed/repeat."""
        return {
            **{key: spin.value() for key, _label, spin in self._dimension_fields},
            "altitude_ft": self.altitude_spin.value(),
            "speed_kt": self.speed_spin.value(),
            "repeat": self.repeat_checkbox.isChecked(),
        }
```

Replace it with:

```python
    def __init__(self, kind: str, initial: dict | None = None, parent=None, *, fly_with_sut: bool = False):
        super().__init__(parent)
        self._kind = kind
        title = PATTERN_KIND_TITLES[kind]
        self.setWindowTitle(f"Fly {title} Pattern Here - set size")
        initial = initial or {}

        self._dimension_fields = _dimension_fields_for(kind, initial)
        self.altitude_spin = _spin(0.0, 60000.0, 0, initial.get("altitude_ft", DEFAULT_PATTERN_ALTITUDE_FT))
        self.speed_spin = _spin(0.0, 2000.0, 0, initial.get("speed_kt", DEFAULT_PATTERN_SPEED_KT))
        self.repeat_checkbox = QCheckBox("Repeat")
        self.repeat_checkbox.setChecked(bool(initial.get("repeat", True)))
        self.repeat_checkbox.setToolTip("Repeat the pattern indefinitely, or fly it once and stop.")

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

        form = QFormLayout()
        for _key, label, spin in self._dimension_fields:
            form.addRow(label, spin)
        form.addRow("Height / altitude (ft):", self.altitude_spin)
        form.addRow("Speed (kt):", self.speed_spin)
        form.addRow("Repeat:", self.repeat_checkbox)
        if self.teleport_checkbox is not None:
            form.addRow("", self.teleport_checkbox)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def dimensions(self) -> dict:
        """Just the size/shape fields (params still needs center_lat/lon
        merged in by the caller, same as DEFAULT_PATTERN_DIMENSIONS[kind]
        already required) plus altitude/speed/repeat/teleport."""
        return {
            **{key: spin.value() for key, _label, spin in self._dimension_fields},
            "altitude_ft": self.altitude_spin.value(),
            "speed_kt": self.speed_spin.value(),
            "repeat": self.repeat_checkbox.isChecked(),
            "teleport": self.teleport_checkbox.isChecked() if self.teleport_checkbox is not None else False,
        }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python test_pattern_teleport_checkbox.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Delete the throwaway test and commit**

```bash
rm test_pattern_teleport_checkbox.py
git add fgcore/gui/widgets/patterns_panel.py
git commit -m "feat: Teleport aircraft to start checkbox on the Fly Pattern Here dialog"
```

---

### Task 3: Pattern-start marker on the map

**Files:**
- Modify: `fgcore/gui/widgets/map_view.py`
- Modify: `fgcore/gui/widgets/map_panel.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: nothing from Tasks 1/2.
- Produces: `MapView.set_sut_pattern_start(lat: float, lon: float) -> None` / `MapView.clear_sut_pattern_start() -> None`, and matching `MapPanel.set_sut_pattern_start`/`clear_sut_pattern_start` passthroughs. Task 4 calls the `MapPanel` versions.

- [ ] **Step 1: Write the failing test**

Create `test_sut_pattern_start_marker.py` in the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.map_view import MapView

view = MapView()
view.resize(400, 300)

# Case 1: starts unset.
assert view._sut_pattern_start is None
print("Case 1: the start marker is unset by default: OK")

# Case 2: set_sut_pattern_start stores the point and marks the static
# layer dirty (so it actually gets repainted).
view._static_dirty = False
view.set_sut_pattern_start(12.5, 77.6)
assert view._sut_pattern_start == (12.5, 77.6)
assert view._static_dirty is True, "expected setting the start marker to invalidate the static layer"
print("Case 2: set_sut_pattern_start stores the point and invalidates the static layer: OK")

# Case 3: the real paint path (not a reimplementation) runs without
# error with the marker set - exercises _rebuild_static_layer, which
# calls _paint_pattern_previews, which now also paints the start marker.
view._rebuild_static_layer()
print("Case 3: _rebuild_static_layer() runs without error with the start marker set: OK")

# Case 4: clear_sut_pattern_start removes it and invalidates again.
view._static_dirty = False
view.clear_sut_pattern_start()
assert view._sut_pattern_start is None
assert view._static_dirty is True
view._rebuild_static_layer()
print("Case 4: clear_sut_pattern_start removes the marker, invalidates, and still paints cleanly: OK")

# Case 5: MapPanel's passthroughs reach the same MapView state.
from fgcore.gui.widgets.map_panel import MapPanel
panel = MapPanel()
panel.set_sut_pattern_start(1.0, 2.0)
assert panel.map_view._sut_pattern_start == (1.0, 2.0)
panel.clear_sut_pattern_start()
assert panel.map_view._sut_pattern_start is None
print("Case 5: MapPanel.set_sut_pattern_start/clear_sut_pattern_start reach the real MapView: OK")

view.deleteLater()
panel.deleteLater()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_sut_pattern_start_marker.py`
Expected: `AttributeError: 'MapView' object has no attribute '_sut_pattern_start'`

- [ ] **Step 3: Add the field, setter/clearer, and paint code to `map_view.py`**

Find this exact block:

```python
        self._sut_pattern_preview: list[tuple[float, float]] = []
        self._emitter_pattern_previews: dict[int, list[tuple[float, float]]] = {}
```

Replace it with:

```python
        self._sut_pattern_preview: list[tuple[float, float]] = []
        # Where the current SUT pattern began - a fixed point, distinct
        # from the aircraft's own live position which moves around the
        # loop. See docs/superpowers/specs/2026-10-08-sut-pattern-
        # teleport-design.md. None whenever no SUT pattern is active.
        self._sut_pattern_start: tuple[float, float] | None = None
        self._emitter_pattern_previews: dict[int, list[tuple[float, float]]] = {}
```

Then find this exact block:

```python
    def set_sut_pattern_preview(self, points: list[tuple[float, float]]) -> None:
        self._sut_pattern_preview = points
        self._invalidate_static()

    def clear_sut_pattern_preview(self) -> None:
        self.set_sut_pattern_preview([])
```

Replace it with:

```python
    def set_sut_pattern_preview(self, points: list[tuple[float, float]]) -> None:
        self._sut_pattern_preview = points
        self._invalidate_static()

    def clear_sut_pattern_preview(self) -> None:
        self.set_sut_pattern_preview([])

    def set_sut_pattern_start(self, lat: float, lon: float) -> None:
        self._sut_pattern_start = (lat, lon)
        self._invalidate_static()

    def clear_sut_pattern_start(self) -> None:
        self._sut_pattern_start = None
        self._invalidate_static()
```

Then find this exact block:

```python
        if self._sut_pattern_preview:
            self._paint_pattern_outline(painter, self._sut_pattern_preview, QColor(255, 210, 90))
        # Each emitter's planned-pattern preview paints in a color tied to
        # that emitter's own stable assigned identity
        # (_pattern_preview_color) rather than one shared color for every
        # emitter's preview, so "which dashed line belongs to which
        # emitter" is answerable at a glance with several patterns running
        # at once. See _pattern_preview_color's own docstring for why it's
        # lightened relative to the emitter's own solid trail/marker color
        # (_emitter_color) instead of reusing it exactly.
        for marker_id, points in self._emitter_pattern_previews.items():
            self._paint_pattern_outline(painter, points, self._pattern_preview_color(marker_id))
```

Replace it with:

```python
        if self._sut_pattern_preview:
            self._paint_pattern_outline(painter, self._sut_pattern_preview, QColor(255, 210, 90))
        if self._sut_pattern_start is not None:
            self._paint_sut_pattern_start(painter)
        # Each emitter's planned-pattern preview paints in a color tied to
        # that emitter's own stable assigned identity
        # (_pattern_preview_color) rather than one shared color for every
        # emitter's preview, so "which dashed line belongs to which
        # emitter" is answerable at a glance with several patterns running
        # at once. See _pattern_preview_color's own docstring for why it's
        # lightened relative to the emitter's own solid trail/marker color
        # (_emitter_color) instead of reusing it exactly.
        for marker_id, points in self._emitter_pattern_previews.items():
            self._paint_pattern_outline(painter, points, self._pattern_preview_color(marker_id))

    def _paint_sut_pattern_start(self, painter: QPainter) -> None:
        """A small flag glyph at the SUT pattern's own fixed start
        point - distinct from the amber pattern-outline color above and
        from every existing marker color (see _MARKER_COLORS and
        EmitterIdentityRegistry's own palette), so "where did this loop
        begin" reads clearly at a glance even while the aircraft itself
        is elsewhere on the loop."""
        start_color = QColor(255, 20, 147)
        center = self._to_pixel(*self._sut_pattern_start)
        pole_top = QPointF(center.x(), center.y() - 16)
        painter.setPen(QPen(start_color, 2))
        painter.drawLine(center, pole_top)
        flag = QPolygonF([
            pole_top,
            QPointF(pole_top.x() + 12, pole_top.y() + 4),
            QPointF(pole_top.x(), pole_top.y() + 8),
        ])
        painter.setBrush(QBrush(start_color))
        painter.drawPolygon(flag)
```

`QPolygonF`, `QBrush`, `QPointF`, and `QPen` are all already imported at the top of this file (`fgcore/gui/widgets/map_view.py:22-23`) — no import changes needed for this task.

- [ ] **Step 4: Add the `MapPanel` passthroughs**

In `fgcore/gui/widgets/map_panel.py`, find this exact block:

```python
    def set_sut_pattern_preview(self, points: list[tuple[float, float]]) -> None:
        self.map_view.set_sut_pattern_preview(points)

    def clear_sut_pattern_preview(self) -> None:
        self.map_view.clear_sut_pattern_preview()
```

Replace it with:

```python
    def set_sut_pattern_preview(self, points: list[tuple[float, float]]) -> None:
        self.map_view.set_sut_pattern_preview(points)

    def clear_sut_pattern_preview(self) -> None:
        self.map_view.clear_sut_pattern_preview()

    def set_sut_pattern_start(self, lat: float, lon: float) -> None:
        self.map_view.set_sut_pattern_start(lat, lon)

    def clear_sut_pattern_start(self) -> None:
        self.map_view.clear_sut_pattern_start()
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python test_sut_pattern_start_marker.py`
Expected: prints Cases 1-5 then `ALL_CHECKS_PASSED`

- [ ] **Step 6: Delete the throwaway test and commit**

```bash
rm test_sut_pattern_start_marker.py
git add fgcore/gui/widgets/map_view.py fgcore/gui/widgets/map_panel.py
git commit -m "feat: distinctive, persistent start marker for SUT patterns on the map"
```

---

### Task 4: Wire Teleport + the start marker into the SUT pattern flow

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: `AutopilotController.reposition_aircraft` (Task 1); `MapPatternParamsDialog`'s `fly_with_sut` param and `"teleport"` dict key (Task 2); `MapPanel.set_sut_pattern_start`/`clear_sut_pattern_start` (Task 3).
- Produces: nothing further — this is the last task.

- [ ] **Step 1: Write the failing test**

Create `test_sut_pattern_teleport_wiring.py` in the repo root. **If you are working in a git worktree, change the `sys.path.insert` line below to point at that worktree's own root, not the path shown** (a real defect found in an earlier sub-project this session — pointing at the wrong checkout silently tests unmodified code):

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

# A real autopilot connection is needed for _on_pattern_fly_with_sut_requested
# to do anything (it bails out early with "Connect to FlightGear first."
# otherwise) - construct a real AutopilotController pointed at nothing
# listening, which is fine: reposition_aircraft only ever QUEUES a command
# on its worker thread (this test asserts on what got queued, not on a
# real telnet round trip actually completing).
from fgcore.autopilot.controller import AutopilotController
window._autopilot = AutopilotController("127.0.0.1", 1, 0.01)

captured_repositions = []
window._autopilot.reposition_aircraft = lambda *args, **kwargs: captured_repositions.append(args)

window._last_aircraft_position = (10.0, 20.0)  # a position FAR from any pattern's start
window._last_aircraft_altitude_ft = 3000.0
window._last_aircraft_groundspeed_kt = 250.0  # genuinely cruising BEFORE the teleport

# Case 1: teleport=False (today's existing behavior) - no reposition
# call, and last_lat/last_lon seed from the (pre-existing, far-away)
# aircraft position exactly as before.
params_no_teleport = {
    "center_lat": 1.0, "center_lon": 2.0, "diameter_km": 2.0,
    "altitude_ft": 5000.0, "speed_kt": 80.0, "repeat": True, "teleport": False,
}
window._on_pattern_fly_with_sut_requested("circle", params_no_teleport)
assert captured_repositions == [], "expected no reposition call when teleport=False"
assert window._sut_pattern["last_lat"] == 10.0 and window._sut_pattern["last_lon"] == 20.0, (
    "expected last_lat/last_lon to seed from the pre-existing aircraft position when not teleporting"
)
assert window._sut_pattern["speed_hold_engaged"] is False, (
    "expected Speed Hold to stay disengaged for a genuinely-cruising aircraft when not teleporting - "
    "unchanged existing behavior"
)
print("Case 1: teleport=False reproduces today's exact existing behavior (no reposition, speed hold ungated change): OK")

window._on_clear_sut_pattern()

# Case 2: teleport=True - reposition_aircraft is called with the
# PATTERN's own start state (not the far-away pre-teleport position),
# last_lat/last_lon seed from the pattern's own start point, and Speed
# Hold is engaged unconditionally (overriding the stale pre-teleport
# cruise speed).
params_teleport = dict(params_no_teleport)
params_teleport["teleport"] = True
window._on_pattern_fly_with_sut_requested("circle", params_teleport)
assert len(captured_repositions) == 1, f"expected exactly one reposition_aircraft call, got {len(captured_repositions)}"
reposition_args = captured_repositions[0]
expected_start_lat, expected_start_lon = window._sut_pattern["start_lat"], window._sut_pattern["start_lon"]
assert reposition_args[0] == expected_start_lat and reposition_args[1] == expected_start_lon, (
    f"expected reposition_aircraft called with the pattern's own start point, got {reposition_args[:2]}"
)
assert window._sut_pattern["last_lat"] == expected_start_lat and window._sut_pattern["last_lon"] == expected_start_lon, (
    "expected last_lat/last_lon to seed from the pattern's own start point when teleporting, not the stale pre-teleport position"
)
assert window._sut_pattern["speed_hold_engaged"] is True, (
    "expected Speed Hold to be engaged unconditionally when teleporting, even though the aircraft "
    "was genuinely cruising beforehand - the pre-teleport speed is stale/irrelevant after a teleport"
)
print("Case 2: teleport=True calls reposition_aircraft with the pattern's own start state, seeds last_lat/last_lon from it, and engages Speed Hold unconditionally: OK")

# Case 3: the start marker is set for BOTH teleported and non-teleported
# SUT patterns (per the approved scope - every SUT pattern gets one).
assert window._map_panel.map_view._sut_pattern_start == (expected_start_lat, expected_start_lon)
print("Case 3: the start marker is set to the pattern's own start point after a teleported flight: OK")

window._on_clear_sut_pattern()
window._on_pattern_fly_with_sut_requested("circle", params_no_teleport)
assert window._map_panel.map_view._sut_pattern_start is not None, (
    "expected the start marker to be set for a NON-teleported SUT pattern too, per the approved 'applies to every SUT pattern' scope"
)
print("Case 4: the start marker is also set for a non-teleported SUT pattern flight: OK")

# Case 5: stopping the pattern clears the start marker.
window._on_clear_sut_pattern()
assert window._map_panel.map_view._sut_pattern_start is None, "expected _on_clear_sut_pattern to clear the start marker"
print("Case 5: _on_clear_sut_pattern clears the start marker: OK")

# Case 6: MapPatternParamsDialog is constructed with fly_with_sut=True
# for the SUT branch of the right-click menu, and fly_with_sut=False
# for the new-emitter branch - exercised through the real
# _on_pattern_context_requested method with a monkeypatched dialog
# class (a real QDialog.exec() would hang under offscreen testing -
# see progress/NOTES.md's "Modal QMessageBox/QDialog Hangs" entry).
import fgcore.gui.main_window as mw_module

captured_fly_with_sut_values = []

class _FakeAcceptedDialog:
    def __init__(self, kind, initial, parent=None, *, fly_with_sut=False):
        captured_fly_with_sut_values.append(fly_with_sut)
        self._fly_with_sut = fly_with_sut
    def exec(self):
        from PySide6.QtWidgets import QDialog
        return QDialog.Accepted
    def dimensions(self):
        return dict(params_no_teleport)

original_dialog_class = mw_module.MapPatternParamsDialog
mw_module.MapPatternParamsDialog = _FakeAcceptedDialog
try:
    window._on_pattern_context_requested(5.0, 6.0, "circle", True)  # fly_with_sut=True
    window._on_pattern_context_requested(5.0, 6.0, "circle", False)  # fly_with_sut=False (new emitter)
finally:
    mw_module.MapPatternParamsDialog = original_dialog_class

assert captured_fly_with_sut_values == [True, False], (
    f"expected MapPatternParamsDialog constructed with fly_with_sut=True then False, got {captured_fly_with_sut_values}"
)
print("Case 6: _on_pattern_context_requested constructs the dialog with the correct fly_with_sut for each branch: OK")

window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_sut_pattern_teleport_wiring.py`
Expected: `KeyError: 'teleport'` (the dict built in `_on_pattern_fly_with_sut_requested` doesn't look for this key yet) — or, if that line hasn't been reached yet, a `TypeError` on `_on_pattern_context_requested` not yet passing `fly_with_sut` through to the dialog constructor. Either failure is expected at this stage; the key point is that it fails before this task's edits exist.

- [ ] **Step 3: Rewrite the start of `_on_pattern_fly_with_sut_requested` (the `last_lat`/`last_lon` seeding and the reposition call)**

Find this exact block:

```python
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._on_clear_target()
        start_lat, start_lon, start_heading_deg, segments = _pattern_flight_path(kind, params)
        _waypoints, center_lat, center_lon, kind_label, dims_text = _pattern_waypoints(kind, params)
        self._sut_pattern = {
            "start_lat": start_lat, "start_lon": start_lon, "start_heading_deg": start_heading_deg,
            "segments": segments, "speed_kt": params["speed_kt"], "repeat": bool(params["repeat"]),
            "kind_label": kind_label, "center_lat": center_lat, "center_lon": center_lon, "dims_text": dims_text,
            # Progress is tracked by actual distance flown (see
            # _update_sut_pattern_guidance's own docstring for why), not
            # wall-clock time - starts at the aircraft's own current
            # position if known, else the path's own start point (only
            # reachable if a pattern is somehow requested before the very
            # first telemetry sample arrives).
            "distance_flown_km": 0.0,
            "last_lat": (self._last_aircraft_position or (start_lat, start_lon))[0],
            "last_lon": (self._last_aircraft_position or (start_lat, start_lon))[1],
```

Replace it with:

```python
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._on_clear_target()
        start_lat, start_lon, start_heading_deg, segments = _pattern_flight_path(kind, params)
        _waypoints, center_lat, center_lon, kind_label, dims_text = _pattern_waypoints(kind, params)
        teleporting = bool(params.get("teleport"))
        # self._last_aircraft_position at this instant is the PRE-
        # teleport position - the telnet write reposition_aircraft
        # queues below hasn't reached FlightGear yet, let alone been
        # reflected back in a telemetry sample (see docs/superpowers/
        # specs/2026-10-08-sut-pattern-teleport-design.md's own
        # Architecture section for why this can't just fall out of the
        # existing default). When teleporting, the aircraft is ABOUT to
        # be placed exactly at the pattern's own start point, so that's
        # the correct value to seed here up front - not whatever stale
        # position telemetry last reported.
        if teleporting:
            last_lat, last_lon = start_lat, start_lon
        else:
            last_lat, last_lon = self._last_aircraft_position or (start_lat, start_lon)
        self._sut_pattern = {
            "start_lat": start_lat, "start_lon": start_lon, "start_heading_deg": start_heading_deg,
            "segments": segments, "speed_kt": params["speed_kt"], "repeat": bool(params["repeat"]),
            "kind_label": kind_label, "center_lat": center_lat, "center_lon": center_lon, "dims_text": dims_text,
            # Progress is tracked by actual distance flown (see
            # _update_sut_pattern_guidance's own docstring for why), not
            # wall-clock time - starts at the aircraft's own current
            # position if known, else the path's own start point (only
            # reachable if a pattern is somehow requested before the very
            # first telemetry sample arrives) - or, when teleporting, the
            # pattern's own start point directly (see comment above).
            "distance_flown_km": 0.0,
            "last_lat": last_lat,
            "last_lon": last_lon,
```

- [ ] **Step 4: Engage Speed Hold unconditionally when teleporting, and call `reposition_aircraft`**

Find this exact block:

```python
        current_groundspeed_kt = self._last_aircraft_groundspeed_kt
        engaging_speed_hold = current_groundspeed_kt is None or current_groundspeed_kt < _SUT_PATTERN_STATIONARY_SPEED_KT
        if engaging_speed_hold:
```

Replace it with:

```python
        current_groundspeed_kt = self._last_aircraft_groundspeed_kt
        # self._last_aircraft_groundspeed_kt here is also the PRE-
        # teleport speed (same staleness source as last_lat/last_lon
        # above) - the existing gate below exists specifically to avoid
        # yanking the throttle on an aircraft already stably flying at
        # some OTHER real speed, which doesn't apply after a teleport:
        # the real velocity has just been set directly to
        # params["speed_kt"] via reposition_aircraft's own write, so
        # Speed Hold must engage unconditionally here, the same way it
        # already would for a genuinely stationary aircraft.
        engaging_speed_hold = (
            teleporting
            or current_groundspeed_kt is None
            or current_groundspeed_kt < _SUT_PATTERN_STATIONARY_SPEED_KT
        )
        if teleporting:
            self._autopilot.reposition_aircraft(
                start_lat, start_lon, params["altitude_ft"], start_heading_deg, params["speed_kt"],
            )
        if engaging_speed_hold:
```

- [ ] **Step 5: Set the start marker for every SUT pattern (teleported or not)**

Find this exact block:

```python
        self._map_panel.set_sut_pattern_preview(sample_flight_path(start_lat, start_lon, start_heading_deg, segments))
```

Replace it with:

```python
        self._map_panel.set_sut_pattern_preview(sample_flight_path(start_lat, start_lon, start_heading_deg, segments))
        # Every SUT pattern gets a start marker, teleported or not (per
        # the approved scope) - a fixed point distinct from the
        # aircraft's own live position as it moves around the loop.
        self._map_panel.set_sut_pattern_start(start_lat, start_lon)
```

- [ ] **Step 6: Clear the start marker when the SUT pattern stops**

Find this exact block:

```python
        self._sut_pattern = None
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()
        self._map_panel.clear_sut_pattern_preview()
        self._patterns_panel.clear_sut_pattern_status()
```

Replace it with:

```python
        self._sut_pattern = None
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()
        self._map_panel.clear_sut_pattern_preview()
        self._map_panel.clear_sut_pattern_start()
        self._patterns_panel.clear_sut_pattern_status()
```

- [ ] **Step 7: Pass `fly_with_sut` through to the dialog constructor**

Find this exact block:

```python
        dialog = MapPatternParamsDialog(kind, default_params, self)
        if dialog.exec() != QDialog.Accepted:
            return
```

Replace it with:

```python
        dialog = MapPatternParamsDialog(kind, default_params, self, fly_with_sut=fly_with_sut)
        if dialog.exec() != QDialog.Accepted:
            return
```

- [ ] **Step 8: Run test to verify it passes**

Run: `python test_sut_pattern_teleport_wiring.py`
Expected: prints Cases 1-6 then `ALL_CHECKS_PASSED`

- [ ] **Step 9: Delete the throwaway test and commit**

```bash
rm test_sut_pattern_teleport_wiring.py
git add fgcore/gui/main_window.py
git commit -m "feat: wire Teleport and the start marker into the SUT pattern flow"
```

---

## Final Notes for Whoever Executes This Plan

- **This cannot be fully verified by a throwaway Python script, more so than any other feature built in this project's recent history.** Every test above exercises the real methods directly (not a reimplementation of their logic), including the exact property/value pairs and freeze/unfreeze bookending `reposition_aircraft` sends — but whether the real aircraft actually settles smoothly in a live FlightGear session, rather than snapping, tumbling, or silently not moving at all, absolutely needs your own live test before this is trusted. Please specifically: right-click the map, choose a pattern kind under "Main Aircraft (SUT)", check "Teleport aircraft to start", and watch what the aircraft actually does at the moment it teleports — not just whether the pattern subsequently flies correctly. Also confirm the start-marker flag appears at the right spot and stays there (teleported or not) through at least one full lap of a repeating pattern, and disappears when you press Stop SUT Pattern.
- After this lands, update `progress/PROGRESS_LOG.md` and `progress/HOW_TO_USE.md` (this project's standing "always update docs without being asked" convention).
