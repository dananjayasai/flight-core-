# Coverage Figures of Merit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a single live, flight-centric exposure stat to the Emitters tab — the fraction of flown time (manually start/stop/reset-controlled) during which the SUT was detected by ANY emitter via ANY of the three existing detection mechanisms (radar Detection %, SUT RWR, EOIR %).

**Architecture:** A new pure-Python accumulator class (`CoverageTracker`, no Qt) owned by `MainWindow`, fed one `record_tick(covered, elapsed_sec)` call per 1Hz LOS check from inside the existing `_update_los_readings()`. A small new UI row (Start/Stop + Reset buttons, a text readout) on the Emitters tab panel drives it via three new Qt signals.

**Tech Stack:** Python, PySide6 (Qt widgets/signals), no new dependencies.

**Spec:** `docs/superpowers/specs/2026-10-07-coverage-figures-of-merit-design.md`

## Global Constraints

- No automated test suite exists in this project — verification is a real, throwaway Python script per task (`assert` + a final `print("ALL_CHECKS_PASSED")`), matching every prior plan's pattern. Delete each script after it passes; nothing under test gets committed.
- Qt-touching scripts set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` **before** importing `PySide6`, and construct `QApplication.instance() or QApplication(sys.argv)` once at the top — the exact pattern already used by every prior plan's GUI tests in this project (e.g. `docs/superpowers/plans/2026-09-30-rwr-scope-widget.md`'s Task 3 test).
- A `MainWindow`-constructing test redirects the database first: `mw.DB_PATH = Path(tempfile.mktemp(suffix=".sqlite3"))` before `window = mw.MainWindow()` — never touches the real app database.
- The "covered" threshold for the two probability-based mechanisms (radar, EOIR) is exactly `0.5`, reusing `fgcore/los/eoir.py`'s own existing `detected = probability >= 0.5` convention (see spec's "Semantics" section) — do not invent a different number.
- `CoverageTracker` itself has no Qt import and no knowledge of emitters/markers/detection mechanisms — `MainWindow` resolves the single `covered: bool` before calling it. Keep that boundary; it's what makes Task 1 testable in isolation.
- Start/Stop is pause/resume (Start continues the same total; only `reset()` zeroes it) — this is a deliberate, user-confirmed choice, not the more common "Start always begins fresh" stopwatch pattern. Get this right in Task 1's tests particularly.

---

### Task 1: `CoverageTracker` — the pure accumulator

**Files:**
- Create: `fgcore/los/coverage.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Produces: `CoverageTracker` class with `start()`, `stop()`, `reset()`, `record_tick(covered: bool, elapsed_sec: float) -> None`, and read-only properties `is_running: bool`, `total_elapsed_sec: float`, `covered_sec: float`, `coverage_fraction: float`. Task 3 constructs one instance and calls every one of these.

- [ ] **Step 1: Write the failing test**

Create `test_coverage_tracker.py` in the repo root:

```python
from fgcore.los.coverage import CoverageTracker

t = CoverageTracker()
assert t.is_running is False
assert t.total_elapsed_sec == 0.0
assert t.covered_sec == 0.0
assert t.coverage_fraction == 0.0
print("Case 1: fresh tracker starts at zero, not running, 0.0 fraction (no divide-by-zero): OK")

t.record_tick(covered=True, elapsed_sec=5.0)
assert t.total_elapsed_sec == 0.0 and t.covered_sec == 0.0
print("Case 2: record_tick while stopped is a no-op: OK")

t.start()
t.record_tick(covered=True, elapsed_sec=2.0)
t.record_tick(covered=False, elapsed_sec=3.0)
assert t.total_elapsed_sec == 5.0, t.total_elapsed_sec
assert t.covered_sec == 2.0, t.covered_sec
assert abs(t.coverage_fraction - 0.4) < 1e-12, t.coverage_fraction
print("Case 3: running accumulates both totals correctly, fraction == 0.4: OK")

t.stop()
t.record_tick(covered=True, elapsed_sec=100.0)
assert t.total_elapsed_sec == 5.0 and t.covered_sec == 2.0
print("Case 4: stop() freezes totals - a record_tick call afterward changes nothing: OK")

t.start()
t.record_tick(covered=True, elapsed_sec=1.0)
assert t.total_elapsed_sec == 6.0, t.total_elapsed_sec
assert t.covered_sec == 3.0, t.covered_sec
print("Case 5: start() after stop() resumes adding to the SAME total (pause/resume, not a stopwatch reset): OK")

t.reset()
assert t.total_elapsed_sec == 0.0 and t.covered_sec == 0.0
assert t.is_running is True, "reset() must not change running state"
print("Case 6: reset() zeroes both totals without changing is_running (reset while running keeps running): OK")

t.record_tick(covered=False, elapsed_sec=10.0)
assert t.total_elapsed_sec == 10.0 and t.covered_sec == 0.0
t.stop()
t.reset()
assert t.total_elapsed_sec == 0.0 and t.is_running is False
print("Case 7: reset() also works while stopped, and leaves is_running stopped: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_coverage_tracker.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.coverage'`

- [ ] **Step 3: Write the implementation**

Create `fgcore/los/coverage.py`:

```python
"""Live, in-memory accumulator for the Coverage Figures of Merit stat -
see docs/superpowers/specs/2026-10-07-coverage-figures-of-merit-design.md.
Pure Python, no Qt: MainWindow owns one CoverageTracker instance and
feeds it one record_tick() call per LOS check; this module has no
knowledge of emitters, markers, or detection mechanisms - MainWindow
computes the single "covered" boolean and hands it over already
resolved."""


class CoverageTracker:
    """Tracks, across a manually start/stop-controlled window, how much
    of the elapsed wall-clock time the SUT was "covered" (as determined
    by the caller) versus not. Start/Stop is pause/resume - stopping and
    starting again continues adding to the same total; reset() is the
    only way to zero it. See the design spec's "Semantics" section for
    the full reasoning."""

    def __init__(self) -> None:
        self._running = False
        self._total_elapsed_sec = 0.0
        self._covered_sec = 0.0

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def total_elapsed_sec(self) -> float:
        return self._total_elapsed_sec

    @property
    def covered_sec(self) -> float:
        return self._covered_sec

    @property
    def coverage_fraction(self) -> float:
        """0.0 when total_elapsed_sec==0 (nothing recorded yet) rather
        than raising a divide-by-zero - there's no meaningful fraction
        of zero elapsed time, and "not covered" is a more honest
        default than "fully covered" for a stat nobody has started."""
        if self._total_elapsed_sec == 0.0:
            return 0.0
        return self._covered_sec / self._total_elapsed_sec

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def reset(self) -> None:
        self._total_elapsed_sec = 0.0
        self._covered_sec = 0.0

    def record_tick(self, covered: bool, elapsed_sec: float) -> None:
        """A no-op while stopped, so callers never need to guard this
        call themselves - this is what makes a FlightGear disconnect
        (no new ticks arrive at all) and the manual Stop button behave
        identically from this class's point of view."""
        if not self._running:
            return
        self._total_elapsed_sec += elapsed_sec
        if covered:
            self._covered_sec += elapsed_sec
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python test_coverage_tracker.py`
Expected: prints Cases 1-7 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Delete the throwaway test and commit**

```bash
rm test_coverage_tracker.py
git add fgcore/los/coverage.py
git commit -m "feat: CoverageTracker - the pure accumulator for Coverage Figures of Merit"
```

---

### Task 2: Start/Stop/Reset UI on the Emitters tab

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: nothing from Task 1 — this task only touches the panel widget, not `CoverageTracker`.
- Produces: `EmittersPanel` gains three new Qt signals (`coverage_start_requested = Signal()`, `coverage_stop_requested = Signal()`, `coverage_reset_requested = Signal()`) and one new method, `set_coverage_readout(self, text: str, is_running: bool) -> None`. Task 3 connects the three signals and calls the new method.

- [ ] **Step 1: Write the failing test**

Create `test_emitters_panel_coverage_ui.py` in the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.emitters_panel import EmittersPanel

panel = EmittersPanel()

# Case 1: the three new signals exist.
assert hasattr(panel, "coverage_start_requested")
assert hasattr(panel, "coverage_stop_requested")
assert hasattr(panel, "coverage_reset_requested")
print("Case 1: the three new coverage signals exist: OK")

# Case 2: before any set_coverage_readout call, the toggle button reads
# "Start" (its __init__ default) and clicking it emits
# coverage_start_requested, not coverage_stop_requested.
start_signals = []
stop_signals = []
reset_signals = []
panel.coverage_start_requested.connect(lambda: start_signals.append(1))
panel.coverage_stop_requested.connect(lambda: stop_signals.append(1))
panel.coverage_reset_requested.connect(lambda: reset_signals.append(1))

assert panel._coverage_toggle_btn.text() == "Start", f"expected the default button text to be Start, got {panel._coverage_toggle_btn.text()!r}"
panel._coverage_toggle_btn.click()
assert start_signals == [1] and stop_signals == [], "expected clicking the default Start button to emit coverage_start_requested only"
print("Case 2: the toggle button defaults to Start and emits coverage_start_requested when clicked: OK")

# Case 3: set_coverage_readout(..., is_running=True) flips both the
# label text and the button's own text/behavior - clicking it now
# emits coverage_stop_requested instead.
panel.set_coverage_readout("Covered: 38% (4m 32s / 11m 58s)", is_running=True)
assert panel._coverage_readout_label.text() == "Covered: 38% (4m 32s / 11m 58s)"
assert panel._coverage_toggle_btn.text() == "Stop"
panel._coverage_toggle_btn.click()
assert stop_signals == [1] and start_signals == [1], "expected clicking the now-Stop button to emit coverage_stop_requested, not a second coverage_start_requested"
print("Case 3: set_coverage_readout(is_running=True) flips the label and the button to Stop, and the button now emits the stop signal: OK")

# Case 4: set_coverage_readout(..., is_running=False) flips it back.
panel.set_coverage_readout("Covered: -- (not started)", is_running=False)
assert panel._coverage_readout_label.text() == "Covered: -- (not started)"
assert panel._coverage_toggle_btn.text() == "Start"
print("Case 4: set_coverage_readout(is_running=False) flips the label and button back to Start: OK")

# Case 5: the Reset button always emits coverage_reset_requested,
# regardless of the toggle button's current state.
panel._coverage_reset_btn.click()
assert reset_signals == [1]
print("Case 5: the Reset button emits coverage_reset_requested: OK")

panel.deleteLater()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_emitters_panel_coverage_ui.py`
Expected: `AttributeError` on `panel.coverage_start_requested` (the signal doesn't exist yet)

- [ ] **Step 3: Add the three signals**

In `fgcore/gui/widgets/emitters_panel.py`, find this block (the end of `EmittersPanel`'s class-level signal declarations, right before `def __init__`):

```python
    # Relayed straight through from whichever control dialog's own
    # view_requested/stop_viewing_requested fired.
    airborne_emitter_view_requested = Signal(int)
    airborne_emitter_view_stop_requested = Signal()

    def __init__(self, parent=None):
```

Replace it with:

```python
    # Relayed straight through from whichever control dialog's own
    # view_requested/stop_viewing_requested fired.
    airborne_emitter_view_requested = Signal(int)
    airborne_emitter_view_stop_requested = Signal()
    # Coverage Figures of Merit (see docs/superpowers/specs/
    # 2026-10-07-coverage-figures-of-merit-design.md) - this panel never
    # tracks CoverageTracker's real state itself, only which signal its
    # own toggle button should emit next; MainWindow is the only source
    # of truth, pushed back via set_coverage_readout below.
    coverage_start_requested = Signal()
    coverage_stop_requested = Signal()
    coverage_reset_requested = Signal()

    def __init__(self, parent=None):
```

- [ ] **Step 4: Add the toggle/reset buttons and readout label**

In the same file, find this block (right after `self._identity_registry: EmitterIdentityRegistry | None = None`, still early in `__init__`):

```python
        self._identity_registry: EmitterIdentityRegistry | None = None

        # -- FlightGear setup (needed once, for the airborne emitter
        # script) --------------------------------------------------------
```

Replace it with:

```python
        self._identity_registry: EmitterIdentityRegistry | None = None
        # Purely local UI state: which signal the toggle button should
        # emit next. MainWindow's set_coverage_readout call below is the
        # only thing that ever changes this - this panel does not own or
        # guess CoverageTracker's real running state.
        self._coverage_is_running = False

        # -- FlightGear setup (needed once, for the airborne emitter
        # script) --------------------------------------------------------
```

Then find this block (the end of `__init__`, where the main layout is assembled):

```python
        layout = QVBoxLayout(self)
        layout.addWidget(setup_group)
        layout.addWidget(self._hint)
        layout.addWidget(self._table)
        layout.addWidget(active_routes_group)
        layout.addWidget(cross_group)
```

Replace it with:

```python
        # -- Coverage Figures of Merit - see docs/superpowers/specs/
        # 2026-10-07-coverage-figures-of-merit-design.md. A live,
        # manually start/stop/reset-controlled stat: fraction of flown
        # time the SUT was detected by ANY emitter via ANY of radar/RWR/
        # EOIR. Sits directly above the main table, same as the hint
        # label above it.
        self._coverage_toggle_btn = QPushButton("Start")
        self._coverage_toggle_btn.clicked.connect(self._on_coverage_toggle_clicked)
        self._coverage_reset_btn = QPushButton("Reset")
        self._coverage_reset_btn.clicked.connect(self.coverage_reset_requested)
        self._coverage_readout_label = QLabel("Covered: -- (not started)")
        coverage_row = QHBoxLayout()
        coverage_row.addWidget(self._coverage_toggle_btn)
        coverage_row.addWidget(self._coverage_reset_btn)
        coverage_row.addWidget(self._coverage_readout_label, stretch=1)

        layout = QVBoxLayout(self)
        layout.addWidget(setup_group)
        layout.addWidget(self._hint)
        layout.addLayout(coverage_row)
        layout.addWidget(self._table)
        layout.addWidget(active_routes_group)
        layout.addWidget(cross_group)
```

- [ ] **Step 5: Add the click handler and the setter**

In the same file, find this block (right after `set_identity_registry`, before `def refresh`):

```python
    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        """Called once by MainWindow right after constructing both this
        panel and its shared EmitterIdentityRegistry - see that class's own
        module docstring for why one shared instance, not a color this
        panel would otherwise compute independently from map_view.py."""
        self._identity_registry = registry

    def refresh(
```

Replace it with:

```python
    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        """Called once by MainWindow right after constructing both this
        panel and its shared EmitterIdentityRegistry - see that class's own
        module docstring for why one shared instance, not a color this
        panel would otherwise compute independently from map_view.py."""
        self._identity_registry = registry

    # -- Coverage Figures of Merit ------------------------------------------

    def _on_coverage_toggle_clicked(self) -> None:
        if self._coverage_is_running:
            self.coverage_stop_requested.emit()
        else:
            self.coverage_start_requested.emit()

    def set_coverage_readout(self, text: str, is_running: bool) -> None:
        """MainWindow calls this immediately after Start/Stop/Reset (not
        waiting for the next 1Hz tick, so the button/label feel instant)
        and once per LOS check thereafter. text is MainWindow's own
        already-formatted readout, e.g. "Covered: 38% (4m 32s / 11m 58s)"
        or "Covered: -- (not started)" - this panel does no formatting of
        its own."""
        self._coverage_is_running = is_running
        self._coverage_readout_label.setText(text)
        self._coverage_toggle_btn.setText("Stop" if is_running else "Start")

    def refresh(
```

- [ ] **Step 6: Run test to verify it passes**

Run: `python test_emitters_panel_coverage_ui.py`
Expected: prints Cases 1-5 then `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the throwaway test and commit**

```bash
rm test_emitters_panel_coverage_ui.py
git add fgcore/gui/widgets/emitters_panel.py
git commit -m "feat: Start/Stop/Reset UI for Coverage Figures of Merit on the Emitters tab"
```

---

### Task 3: Wire `CoverageTracker` into `MainWindow`'s 1Hz LOS loop

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: `CoverageTracker` from Task 1 (`fgcore.los.coverage.CoverageTracker`, `start()`/`stop()`/`reset()`/`record_tick(covered, elapsed_sec)`/`is_running`/`total_elapsed_sec`/`covered_sec`/`coverage_fraction`); `EmittersPanel`'s three signals and `set_coverage_readout(text, is_running)` from Task 2.
- Produces: `MainWindow._coverage_tracker: CoverageTracker`, `MainWindow._coverage_last_tick_mono: float | None`, and handler methods `_on_coverage_start_requested`, `_on_coverage_stop_requested`, `_on_coverage_reset_requested`, `_refresh_coverage_readout` — nothing later in this plan consumes these (this is the last task), but they're the names a future sub-project would need to know.

- [ ] **Step 1: Write the failing test**

Create `test_coverage_wiring.py` in the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

tmp_db = Path(tempfile.mktemp(suffix=".sqlite3"))
import fgcore.gui.main_window as mw
mw.DB_PATH = tmp_db

window = mw.MainWindow()

# Case 1: MainWindow owns a fresh, stopped tracker and a None last-tick
# timestamp.
assert hasattr(window, "_coverage_tracker"), "expected MainWindow to own a CoverageTracker"
assert window._coverage_tracker.is_running is False
assert window._coverage_tracker.total_elapsed_sec == 0.0
assert window._coverage_last_tick_mono is None
print("Case 1: MainWindow owns a fresh, stopped CoverageTracker and a None last-tick timestamp: OK")

# Real scenario: SUT within strong radar range of one emitter (10km,
# well inside "Short-range acquisition radar"'s 50km reference range,
# against the default "Large aircraft" SUT RCS preset) - same shape as
# the RWR scope widget plan's own "near" scenario
# (docs/superpowers/plans/2026-09-30-rwr-scope-widget.md).
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.geo import destination_point_deg

sut_lat, sut_lon = 0.0, 0.0
sut_height_m = 5000.0
window._last_aircraft_position = (sut_lat, sut_lon)
window._last_aircraft_altitude_ft = sut_height_m / 0.3048
window._last_aircraft_heading_deg = 0.0

near_lat, near_lon = destination_point_deg(sut_lat, sut_lon, 0.0, 10.0)
near_marker = window._marker_store.add(
    MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name="near", lat=near_lat, lon=near_lon,
              radar_preset_id="Short-range acquisition radar")
)
window._emitter_markers = [near_marker]
window._airborne_emitter_state[near_marker.id] = {
    "lat": near_lat, "lon": near_lon, "altitude_ft": sut_height_m / 0.3048, "heading_deg": 180.0,
}

# Case 2: a real tick through _update_los_readings() while stopped does
# not advance the tracker at all, even though the SUT is genuinely
# within range (record_tick's own no-op-while-stopped, exercised
# through the real tick method, not called directly).
window._update_los_readings()
assert window._coverage_tracker.total_elapsed_sec == 0.0, "expected no accumulation before Start"
assert window._sut_detection_by_marker_id.get(near_marker.id, 0.0) >= 0.5, "expected the near emitter to be a strong radar detection at 10km - test setup problem, not the thing under test"
print("Case 2: _update_los_readings() while stopped does not advance the tracker, even with a genuinely-covered emitter present: OK")

# Case 3: after Start, the FIRST tick contributes exactly 0.0 elapsed
# (nothing to diff the very first timestamp against), and a second real
# tick ~0.05s later accumulates roughly that gap, correctly marked
# covered throughout (the near emitter never stops being detected).
window._on_coverage_start_requested()
assert window._coverage_tracker.is_running is True
assert window._coverage_last_tick_mono is None, "expected Start to reset the last-tick timestamp"

window._update_los_readings()
assert window._coverage_tracker.total_elapsed_sec == 0.0, f"expected the FIRST tick after Start to contribute 0.0 elapsed, got {window._coverage_tracker.total_elapsed_sec}"

time.sleep(0.05)
window._update_los_readings()
second_total = window._coverage_tracker.total_elapsed_sec
assert 0.02 < second_total < 0.5, f"expected roughly a 0.05s gap recorded, got {second_total}"
assert window._coverage_tracker.covered_sec == second_total, "expected the whole elapsed window to count as covered, since the near emitter stayed detected throughout"
print(f"Case 3: Start resets the timestamp, the first tick contributes 0.0s, and a real ~0.05s gap between two live ticks is accumulated and correctly marked covered ({second_total:.3f}s): OK")

# Case 4: Stop freezes the total even though more real ticks keep
# arriving afterward.
window._on_coverage_stop_requested()
frozen_total = window._coverage_tracker.total_elapsed_sec
time.sleep(0.05)
window._update_los_readings()
assert window._coverage_tracker.total_elapsed_sec == frozen_total, "expected Stop to freeze the total against further ticks"
print("Case 4: Stop freezes the tracker against further real ticks through the actual tick method: OK")

# Case 5: Reset zeroes it, and the next tick after a resumed Start again
# contributes 0.0 - not a gap measured back through the stopped period.
window._on_coverage_reset_requested()
assert window._coverage_tracker.total_elapsed_sec == 0.0
window._on_coverage_start_requested()
window._update_los_readings()
assert window._coverage_tracker.total_elapsed_sec == 0.0, "expected the tick right after Reset+Start to contribute 0.0, not the stopped/reset gap"
print("Case 5: Reset zeroes the total, and the next real tick after resuming contributes 0.0 rather than the paused gap: OK")

# Case 6: a FlightGear disconnect resets the last-tick timestamp too -
# otherwise the first tick after reconnecting would wrongly count the
# entire disconnected duration as elapsed (covered or not).
time.sleep(0.05)
window._update_los_readings()
assert window._coverage_tracker.total_elapsed_sec > 0.0, "sanity check: some real time should have accumulated before disconnecting"
window._disconnect()
assert window._coverage_last_tick_mono is None, "expected _disconnect to reset the last-tick timestamp, the same way Start/Reset do"
print("Case 6: _disconnect() resets the last-tick timestamp so a reconnect's first tick won't count the disconnected gap: OK")

# Case 7: the readout label/button were actually pushed to the panel
# (not just the tracker's own internal numbers) - sanity check that
# _refresh_coverage_readout is really wired into the handlers above.
assert "Covered:" in window._emitters_panel._coverage_readout_label.text()
print("Case 7: the Emitters panel's own readout label was actually updated through the real handlers: OK")

window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_coverage_wiring.py`
Expected: `AttributeError: 'MainWindow' object has no attribute '_coverage_tracker'`

- [ ] **Step 3: Add the import and the two new instance fields**

In `fgcore/gui/main_window.py`, find this line:

```python
from fgcore.los.detection import compute_detection_probability, radar_equation_constant
```

Replace it with:

```python
from fgcore.los.coverage import CoverageTracker
from fgcore.los.detection import compute_detection_probability, radar_equation_constant
```

Then find this block (in `__init__`, right after the existing EOIR dict):

```python
        self._eoir_by_marker_id: dict[int, float | None] = {}
        self._sut_rwr_octant_by_marker_id: dict[int, int] = {}
```

Replace it with:

```python
        self._eoir_by_marker_id: dict[int, float | None] = {}
        self._sut_rwr_octant_by_marker_id: dict[int, int] = {}
        # Coverage Figures of Merit (see docs/superpowers/specs/
        # 2026-10-07-coverage-figures-of-merit-design.md) - a live,
        # manually start/stop/reset-controlled stat, not persisted.
        self._coverage_tracker = CoverageTracker()
        # The time.monotonic() of the last tick actually fed to
        # self._coverage_tracker, or None right after construction/
        # Start/Reset/disconnect - None means "the next tick should
        # contribute 0.0 elapsed seconds" rather than measuring a gap
        # back to a stale/meaningless timestamp (see
        # _on_coverage_start_requested's own comment for why this
        # matters specifically across a pause).
        self._coverage_last_tick_mono: float | None = None
```

- [ ] **Step 4: Add the `_format_mm_ss` helper**

Find this block (the end of the small `_DockableWindow`-style helper class, just before `class MainWindow(QMainWindow):`):

```python
    def _apply_button_text(self) -> None:
        self._toggle_button.setText("Pop Out" if self._docked else "Dock to Main Window")


class MainWindow(QMainWindow):
```

Replace it with:

```python
    def _apply_button_text(self) -> None:
        self._toggle_button.setText("Pop Out" if self._docked else "Dock to Main Window")


def _format_mm_ss(total_sec: float) -> str:
    """"4m 32s"-style formatting for the Coverage Figures of Merit
    readout. Minutes can exceed 59 (e.g. "72m 03s") - there's no hour
    rollover, since a single flight session running that long is
    already an edge case better shown as a plain minute count than
    hidden behind an hour digit most of this project's own sessions
    will never reach."""
    total_sec = max(0.0, total_sec)
    minutes = int(total_sec // 60)
    seconds = int(total_sec % 60)
    return f"{minutes}m {seconds:02d}s"


class MainWindow(QMainWindow):
```

- [ ] **Step 5: Connect the three panel signals**

Find this block (the end of the existing `EmittersPanel` signal connections):

```python
        self._emitters_panel.airborne_route_start.connect(self._on_airborne_route_start)
        self._emitters_panel.airborne_route_stop.connect(self._on_airborne_route_stop)
```

Replace it with:

```python
        self._emitters_panel.airborne_route_start.connect(self._on_airborne_route_start)
        self._emitters_panel.airborne_route_stop.connect(self._on_airborne_route_stop)
        self._emitters_panel.coverage_start_requested.connect(self._on_coverage_start_requested)
        self._emitters_panel.coverage_stop_requested.connect(self._on_coverage_stop_requested)
        self._emitters_panel.coverage_reset_requested.connect(self._on_coverage_reset_requested)
```

- [ ] **Step 6: Add the handler methods and the readout refresher**

Find this block (the end of `_build_rwr_octant_labels`, right before `_update_los_readings`):

```python
            octant_labels.setdefault(octant_index, []).append(identity.label)
        return octant_labels

    def _update_los_readings(self) -> None:
```

Replace it with:

```python
            octant_labels.setdefault(octant_index, []).append(identity.label)
        return octant_labels

    # -- Coverage Figures of Merit -------------------------------------------

    def _on_coverage_start_requested(self) -> None:
        self._coverage_tracker.start()
        # Always None on (re)start, whether this is the very first Start
        # ever or a resume after Stop - a stale timestamp here would
        # measure the paused wall-clock gap as elapsed time on the very
        # next tick, wrongly counting however long the pause lasted.
        self._coverage_last_tick_mono = None
        self._refresh_coverage_readout()

    def _on_coverage_stop_requested(self) -> None:
        self._coverage_tracker.stop()
        self._refresh_coverage_readout()

    def _on_coverage_reset_requested(self) -> None:
        self._coverage_tracker.reset()
        self._coverage_last_tick_mono = None
        self._refresh_coverage_readout()

    def _refresh_coverage_readout(self) -> None:
        tracker = self._coverage_tracker
        if tracker.total_elapsed_sec == 0.0 and not tracker.is_running:
            text = "Covered: -- (not started)"
        else:
            pct = round(tracker.coverage_fraction * 100.0)
            text = (
                f"Covered: {pct}% "
                f"({_format_mm_ss(tracker.covered_sec)} / {_format_mm_ss(tracker.total_elapsed_sec)})"
            )
        self._emitters_panel.set_coverage_readout(text, tracker.is_running)

    def _update_los_readings(self) -> None:
```

- [ ] **Step 7: Feed real ticks from inside `_update_los_readings`**

Find this block (the end of the SUT-vs-each-emitter `for` loop, still inside the `if self._last_aircraft_position is not None and self._last_aircraft_altitude_ft is not None:` block — note the indentation: 12 spaces, matching the `for marker in self._emitter_markers:` line just above it, NOT the 16-space indentation of the loop body itself):

```python
                self._scene3d_panel.bridge.access_updated.emit(
                    "sut", f"emitter_{marker.id}", reading.visible, reading.elevation_deg,
                    reading.azimuth_deg, reading.slant_range_km,
                )

        for i, marker_a in enumerate(self._emitter_markers):
```

Replace it with:

```python
                self._scene3d_panel.bridge.access_updated.emit(
                    "sut", f"emitter_{marker.id}", reading.visible, reading.elevation_deg,
                    reading.azimuth_deg, reading.slant_range_km,
                )

            # Coverage Figures of Merit: "covered" if ANY emitter marker
            # currently reads as detected by ANY of the three mechanisms
            # just computed above, in this same pass. Deliberately still
            # inside the aircraft-position guard above (NOT after it) -
            # that's what makes a FlightGear disconnect pause
            # accumulation for free, since no tick reaches here at all
            # once self._last_aircraft_position goes back to None (see
            # _disconnect).
            sut_covered = any(
                (self._sut_detection_by_marker_id.get(marker.id) or 0.0) >= 0.5
                or self._sut_rwr_by_marker_id.get(marker.id, False)
                or (self._eoir_by_marker_id.get(marker.id) or 0.0) >= 0.5
                for marker in self._emitter_markers
                if marker.id is not None
            )
            now = time.monotonic()
            elapsed_sec = 0.0 if self._coverage_last_tick_mono is None else now - self._coverage_last_tick_mono
            self._coverage_tracker.record_tick(sut_covered, elapsed_sec)
            self._coverage_last_tick_mono = now
            self._refresh_coverage_readout()

        for i, marker_a in enumerate(self._emitter_markers):
```

- [ ] **Step 8: Reset the last-tick timestamp on disconnect**

Find this block (in `_disconnect`, among the other `_last_aircraft_*` resets):

```python
        self._last_aircraft_position = None
        self._last_aircraft_groundspeed_kt = None
```

Replace it with:

```python
        self._last_aircraft_position = None
        self._last_aircraft_groundspeed_kt = None
        # Otherwise the first tick after a reconnect would measure the
        # entire disconnected duration as elapsed time (covered or not) -
        # same reasoning as _on_coverage_start_requested's own reset,
        # applied here since a disconnect is also a kind of pause. The
        # tracker's own running/stopped state and accumulated totals are
        # untouched - only this timestamp.
        self._coverage_last_tick_mono = None
```

- [ ] **Step 9: Run test to verify it passes**

Run: `python test_coverage_wiring.py`
Expected: prints Cases 1-7 then `ALL_CHECKS_PASSED`

- [ ] **Step 10: Delete the throwaway test and commit**

```bash
rm test_coverage_wiring.py
git add fgcore/gui/main_window.py
git commit -m "feat: wire Coverage Figures of Merit into the 1Hz LOS loop"
```

---

## Final Notes for Whoever Executes This Plan

- **Not yet visually confirmed live.** Every test above exercises the real `_update_los_readings`/`_disconnect` methods directly, not a reimplementation of their logic - but nobody will have watched the Start/Stop/Reset buttons and the readout behave correctly against an actual running FlightGear session until the person who approved this plan tries it. Please specifically check: the readout updates roughly once a second while connected and flying near a configured emitter, Stop genuinely freezes it, Start resumes (not resets), Reset zeroes it, and disconnecting/reconnecting doesn't produce a huge bogus jump in either the covered or total time.
- After all three tasks land, update `progress/PROGRESS_LOG.md` and `progress/HOW_TO_USE.md` (this project's standing "always update docs without being asked" convention) and run `graphify update .` to refresh the knowledge graph - matching exactly what was done after EOIR shipped.
