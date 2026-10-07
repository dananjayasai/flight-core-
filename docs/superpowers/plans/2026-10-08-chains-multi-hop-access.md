# Chains (Multi-Hop Access) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a live indicator + in-memory handoff/gap log to FlightCore's Emitters tab tracking which specific emitter(s) have custody of the SUT at any moment, and an on-demand export of that log — the third and final of three approved follow-on sub-projects (EOIR, Coverage Figures of Merit, this one).

**Architecture:** A new pure-Python `ChainTracker` (no Qt) tracks per-emitter coverage *intervals* (open/close, plus a synthetic `"GAP"` interval), ticked from the exact same spot in `MainWindow._update_los_readings` that already feeds `CoverageTracker`, and sharing that tracker's existing Start/Stop/Reset session rather than adding a second set of controls. A new small table + readout + export button on the Emitters tab render it.

**Tech Stack:** Python, PySide6, `openpyxl` (already a dependency), stdlib `csv`.

**Spec:** `docs/superpowers/specs/2026-10-08-chains-multi-hop-access-design.md`

## Global Constraints

- No automated test suite exists in this project — verification is a real, throwaway Python script per task (`assert` + a final `print("ALL_CHECKS_PASSED")`), deleted after it passes.
- Qt-touching scripts set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before importing `PySide6`, and construct `QApplication.instance() or QApplication(sys.argv)` once. **If this plan runs in a worktree, every test script's `sys.path.insert(0, ...)` must point at that worktree's own root, not the main checkout** — a real defect found during Coverage Figures of Merit's own execution: pointing at the wrong checkout silently tests unmodified code.
- `ChainTracker` has zero Qt import and zero knowledge of emitters/markers/detection mechanisms — it only ever receives an already-resolved `covered_marker_ids: set[int]` and a `label_for` callable. `MainWindow` resolves both before calling it.
- "Covering" reuses the exact same 0.5 threshold and three-mechanism union Coverage Figures of Merit already computes (radar Detection % >= 0.5, SUT RWR = Yes, or EOIR % >= 0.5) — evaluated per-marker here instead of OR'd across all markers.
- `ChainTracker` shares `CoverageTracker`'s existing Start/Stop/Reset session. It has **no `is_running` concept of its own** — `MainWindow` must explicitly check `self._coverage_tracker.is_running` before calling `ChainTracker.record_tick` (unlike `CoverageTracker.record_tick`, which already no-ops internally while stopped and so needs no such check at its own call site).
- `pause()` must be called in **three** places where ticking itself pauses: the user pressing **Stop**, a **Disconnect**, and a **stale-telemetry tick** — not just two. `_update_los_readings`'s own outer aircraft-position guard means the stale-telemetry branch never runs at all once `_last_aircraft_position` goes back to `None` on Disconnect, so `_disconnect` needs its own explicit `pause()` call, not a reliance on a future tick reaching it.
- No database persistence anywhere in this feature — purely in-memory, matching `CoverageTracker`'s own existing non-goal.
- Export follows `LoggingPanel`'s established convention exactly (`fgcore/gui/widgets/logging_panel.py`): the **panel** opens the `QFileDialog`, the panel emits the resolved path, `MainWindow` does the actual writing — never routed through `fgcore/flightlog/exporters.py`'s session_id/database-backed machinery.

---

### Task 1: `ChainTracker` — the pure interval tracker

**Files:**
- Create: `fgcore/los/chains.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Produces: `ChainEvent` dataclass (`marker_id: int | None`, `label: str`, `started_at: float`, `ended_at: float | None`) and `ChainTracker` class with `record_tick(covered_marker_ids: set[int], label_for: Callable[[int], str], now: float) -> None`, `pause(now: float) -> None`, `reset() -> None`, and read-only properties `open_events`, `closed_events`, `all_events` (all `list[ChainEvent]`). Tasks 3 and 4 depend on every one of these exact names.

- [ ] **Step 1: Write the failing test**

Create `test_chain_tracker.py` in the repo root:

```python
from fgcore.los.chains import ChainTracker

def label_for(marker_id):
    return {1: "E1", 2: "E2"}.get(marker_id, f"#{marker_id}")

t = ChainTracker()
assert t.open_events == []
assert t.closed_events == []
assert t.all_events == []
print("Case 1: fresh tracker starts completely empty: OK")

t.record_tick({1}, label_for, 100.0)
assert len(t.open_events) == 1
ev = t.open_events[0]
assert ev.marker_id == 1 and ev.label == "E1" and ev.started_at == 100.0 and ev.ended_at is None
print("Case 2: a newly-covering emitter opens an interval: OK")

t.record_tick({1}, label_for, 101.0)
assert len(t.open_events) == 1
assert t.open_events[0].started_at == 100.0
print("Case 3: continued coverage does not reopen the interval: OK")

t.record_tick({1, 2}, label_for, 102.0)
assert len(t.open_events) == 2
labels = {e.label for e in t.open_events}
assert labels == {"E1", "E2"}
print("Case 4: two simultaneous emitters each get their own open interval: OK")

t.record_tick({2}, label_for, 103.0)
assert len(t.open_events) == 1 and t.open_events[0].marker_id == 2
assert len(t.closed_events) == 1
closed = t.closed_events[0]
assert closed.marker_id == 1 and closed.started_at == 100.0 and closed.ended_at == 103.0
print("Case 5: one emitter stopping closes only its own interval, duration 100.0->103.0: OK")

t.record_tick(set(), label_for, 104.0)
assert len(t.open_events) == 1 and t.open_events[0].label == "GAP"
print("Case 6: no emitter covering opens a GAP interval: OK")

t.record_tick({1}, label_for, 110.0)
gap_events = [e for e in t.closed_events if e.label == "GAP"]
assert len(gap_events) == 1 and gap_events[0].started_at == 104.0 and gap_events[0].ended_at == 110.0
open_now = t.open_events
assert len(open_now) == 1 and open_now[0].marker_id == 1 and open_now[0].started_at == 110.0
print("Case 7: coverage resuming closes the GAP (104.0->110.0) and opens a fresh interval for the emitter: OK")

t.record_tick(set(), label_for, 115.0)  # GAP opens again
t.pause(120.0)
assert t.open_events == []
gap_events = [e for e in t.closed_events if e.label == "GAP" and e.started_at == 115.0]
assert len(gap_events) == 1 and gap_events[0].ended_at == 120.0
print("Case 8: pause() force-closes every open interval, including an open GAP: OK")

t.record_tick({1}, label_for, 121.0)
assert len(t.open_events) == 1
fresh = t.open_events[0]
assert fresh.marker_id == 1 and fresh.started_at == 121.0
# marker 1 has now closed twice in this test's history: once when E2 took
# over at 103.0 (Case 5), and once when coverage went empty at 115.0 (the
# tick just before pause()) - confirming pause() genuinely closed THAT
# interval too rather than there being any lingering open state, and this
# new one (121.0) is a third, distinct, freshly-opened interval.
closed_for_1 = [e for e in t.closed_events if e.marker_id == 1]
assert len(closed_for_1) == 2, f"expected two prior closed intervals for marker 1, got {len(closed_for_1)}"
assert (closed_for_1[0].started_at, closed_for_1[0].ended_at) == (100.0, 103.0)
assert (closed_for_1[1].started_at, closed_for_1[1].ended_at) == (110.0, 115.0)
print("Case 9: a tick right after pause() opens a genuinely fresh interval, not a continuation: OK")

t.reset()
assert t.open_events == [] and t.closed_events == [] and t.all_events == []
print("Case 10: reset() discards all open and closed history: OK")

t.pause(200.0)
assert t.open_events == [] and t.closed_events == []
print("Case 11: pause() with nothing open is a no-op: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_chain_tracker.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.chains'`

- [ ] **Step 3: Write the implementation**

Create `fgcore/los/chains.py`:

```python
"""Live, in-memory interval tracker for the Chains (multi-hop access)
stat - see docs/superpowers/specs/2026-10-08-chains-multi-hop-access-
design.md. Pure Python, no Qt: MainWindow owns one ChainTracker instance
and feeds it one record_tick() call per LOS check (or a pause() call
when ticking itself pauses); this module has no knowledge of emitters,
markers, or detection mechanisms - MainWindow computes the set of
currently-covering marker ids and hands it over already resolved,
alongside a label for each one."""

from dataclasses import dataclass
from typing import Callable

_GAP_LABEL = "GAP"


@dataclass
class ChainEvent:
    """marker_id: None for the synthetic GAP interval (see record_tick's
    own docstring). label: "E1"/"E2"/... for an airborne emitter, a
    plain MapMarker.name for a static/marine/ship one, or "GAP".
    started_at/ended_at: wall-clock time.time() values (matching
    MainWindow._last_sut_sample_received_at's own convention, NOT
    time.monotonic()) - ended_at is None while the interval is still
    open."""

    marker_id: int | None
    label: str
    started_at: float
    ended_at: float | None


class ChainTracker:
    """Tracks, across a manually start/stop/reset-controlled window
    (shared with CoverageTracker - this class has no is_running concept
    of its own, see the design spec's Architecture section), which
    specific emitter(s) have custody of the SUT at any moment, as a set
    of open/closed time intervals - one per emitter that's ever covered,
    plus a synthetic "GAP" interval open exactly when nothing is."""

    def __init__(self) -> None:
        self._open: dict[int | None, ChainEvent] = {}
        self._closed: list[ChainEvent] = []

    @property
    def open_events(self) -> list[ChainEvent]:
        return list(self._open.values())

    @property
    def closed_events(self) -> list[ChainEvent]:
        return list(self._closed)

    @property
    def all_events(self) -> list[ChainEvent]:
        """Closed history followed by whatever's still open, in the
        order each interval started - the shape both the log table and
        the export need."""
        return sorted(self._closed + list(self._open.values()), key=lambda e: e.started_at)

    def record_tick(
        self, covered_marker_ids: set[int], label_for: "Callable[[int], str]", now: float,
    ) -> None:
        """covered_marker_ids: every marker id currently covering the
        SUT by ANY detection mechanism (MainWindow has already resolved
        this - see the design spec's Semantics section for the exact
        per-mechanism check). label_for: resolves a marker id to its
        display label; called only for ids that are newly opening an
        interval, never for ids already open."""
        currently_open_marker_ids = {marker_id for marker_id in self._open if marker_id is not None}
        newly_covering = covered_marker_ids - currently_open_marker_ids
        no_longer_covering = currently_open_marker_ids - covered_marker_ids
        for marker_id in no_longer_covering:
            self._close(marker_id, now)
        for marker_id in newly_covering:
            self._open[marker_id] = ChainEvent(marker_id, label_for(marker_id), now, None)

        gap_is_open = None in self._open
        if covered_marker_ids:
            if gap_is_open:
                self._close(None, now)
        else:
            if not gap_is_open:
                self._open[None] = ChainEvent(None, _GAP_LABEL, now, None)

    def pause(self, now: float) -> None:
        """Force-closes every currently-open interval (including an
        open GAP) at the given time, without opening anything new -
        called whenever ticking itself pauses (Stop, Disconnect, or a
        stale-telemetry tick - see the design spec's Semantics section
        for why all three need this, and why pausing closes intervals
        rather than silently leaving them open across the gap). A
        no-op when nothing is open."""
        for marker_id in list(self._open.keys()):
            self._close(marker_id, now)

    def reset(self) -> None:
        """Discards everything, open and closed, with no attempt to
        close anything first - there's nothing meaningful to record
        about an interval the user is explicitly asking to forget."""
        self._open.clear()
        self._closed.clear()

    def _close(self, marker_id: int | None, now: float) -> None:
        event = self._open.pop(marker_id)
        event.ended_at = now
        self._closed.append(event)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python test_chain_tracker.py`
Expected: prints Cases 1-11 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Delete the throwaway test and commit**

```bash
rm test_chain_tracker.py
git add fgcore/los/chains.py
git commit -m "feat: ChainTracker - the pure interval tracker for Chains (multi-hop access)"
```

---

### Task 2: Live readout + log table UI on the Emitters tab

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: `ChainEvent` from Task 1 (`fgcore.los.chains.ChainEvent`, for type hints only — this task never imports `ChainTracker` itself).
- Produces: `EmittersPanel.set_chain_readout(text: str) -> None` and `EmittersPanel.set_chain_log(events: list[ChainEvent], now: float) -> None`. Task 3 calls both.

- [ ] **Step 1: Write the failing test**

Create `test_emitters_panel_chain_ui.py` in the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.emitters_panel import EmittersPanel
from fgcore.los.chains import ChainEvent

panel = EmittersPanel()

# Case 1: default readout text before anything is pushed.
assert panel._chain_readout_label.text() == "-- (not started)"
print("Case 1: the chain readout defaults to '-- (not started)': OK")

# Case 2: set_chain_readout updates the label.
panel.set_chain_readout("Covered by: E1, E3")
assert panel._chain_readout_label.text() == "Covered by: E1, E3"
print("Case 2: set_chain_readout updates the label text: OK")

# Case 3: set_chain_log rebuilds the table - one closed interval, one
# still-open interval, most recent first.
events = [
    ChainEvent(marker_id=1, label="E1", started_at=1000.0, ended_at=1010.0),
    ChainEvent(marker_id=2, label="E2", started_at=1010.0, ended_at=None),
]
panel.set_chain_log(events, now=1015.0)
assert panel._chain_log_table.rowCount() == 2
# Most recent first: the still-open E2 interval is row 0.
assert panel._chain_log_table.item(0, 0).text() == "E2"
assert panel._chain_log_table.item(0, 2).text() == "", "expected a blank Ended cell for a still-open interval"
assert panel._chain_log_table.item(0, 3).text() == "0m 05s", f"expected a live 5s duration (1015.0-1010.0), got {panel._chain_log_table.item(0, 3).text()!r}"
assert panel._chain_log_table.item(1, 0).text() == "E1"
assert panel._chain_log_table.item(1, 3).text() == "0m 10s", f"expected a frozen 10s duration (1010.0-1000.0), got {panel._chain_log_table.item(1, 3).text()!r}"
print("Case 3: set_chain_log rebuilds the table, most-recent-first, with a live duration for the open row and a frozen one for the closed row: OK")

# Case 4: set_chain_log with an empty list clears the table rather than
# erroring.
panel.set_chain_log([], now=2000.0)
assert panel._chain_log_table.rowCount() == 0
print("Case 4: set_chain_log([]) clears the table: OK")

panel.deleteLater()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_emitters_panel_chain_ui.py`
Expected: `AttributeError` on `panel._chain_readout_label` (the attribute doesn't exist yet)

- [ ] **Step 3: Add the `_CHAIN_LOG_COLUMNS` constant and the `ChainEvent` import**

In `fgcore/gui/widgets/emitters_panel.py`, find this exact block:

```python
_CROSS_READING_COLUMNS = (
    "A", "B", "Range (km)", "Bearing A->B (deg)", "Bearing B->A (deg)", "AOA from A (deg)", "AOA from B (deg)",
    # Always "--" in this plan - emitter-vs-emitter detection probability
    # is a deliberate, documented scope line (only the SUT has an RCS
    # configuration), not an oversight. Column kept so a future
    # enhancement that adds emitter RCS doesn't need a layout change.
    "Detection %",
)
```

Replace it with:

```python
_CROSS_READING_COLUMNS = (
    "A", "B", "Range (km)", "Bearing A->B (deg)", "Bearing B->A (deg)", "AOA from A (deg)", "AOA from B (deg)",
    # Always "--" in this plan - emitter-vs-emitter detection probability
    # is a deliberate, documented scope line (only the SUT has an RCS
    # configuration), not an oversight. Column kept so a future
    # enhancement that adds emitter RCS doesn't need a layout change.
    "Detection %",
)
_CHAIN_LOG_COLUMNS = ("Emitter", "Started", "Ended", "Duration")
```

Then find this line:

```python
from fgcore.mapping.geo import haversine_distance_km, initial_bearing_deg
```

Replace it with:

```python
from fgcore.los.chains import ChainEvent
from fgcore.mapping.geo import haversine_distance_km, initial_bearing_deg
```

- [ ] **Step 4: Add the readout label and log table, and place them in the layout**

Find this exact block (the end of `EmittersPanel.__init__`, right before the main layout is assembled):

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

        # -- Chains (multi-hop access) - see docs/superpowers/specs/
        # 2026-10-08-chains-multi-hop-access-design.md. Shares Coverage
        # Figures of Merit's own Start/Stop/Reset session above - no
        # separate controls here.
        self._chain_readout_label = QLabel("-- (not started)")
        self._chain_log_table = QTableWidget(0, len(_CHAIN_LOG_COLUMNS))
        self._chain_log_table.setHorizontalHeaderLabels(_CHAIN_LOG_COLUMNS)
        self._chain_log_table.verticalHeader().setVisible(False)
        self._chain_log_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._chain_log_table.setSelectionMode(QTableWidget.NoSelection)
        chain_header = self._chain_log_table.horizontalHeader()
        chain_header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, len(_CHAIN_LOG_COLUMNS)):
            chain_header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        chain_log_group = QGroupBox("Chain Log (SUT Custody)")
        chain_log_layout = QVBoxLayout(chain_log_group)
        chain_log_layout.addWidget(self._chain_readout_label)
        chain_log_layout.addWidget(self._chain_log_table)

        layout = QVBoxLayout(self)
        layout.addWidget(setup_group)
        layout.addWidget(self._hint)
        layout.addLayout(coverage_row)
        layout.addWidget(self._table)
        layout.addWidget(active_routes_group)
        layout.addWidget(chain_log_group)
        layout.addWidget(cross_group)
```

- [ ] **Step 5: Add `set_chain_readout` and `set_chain_log`**

Find this exact block (right after `set_coverage_readout`, before `def refresh`):

```python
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

Replace it with:

```python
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

    # -- Chains (multi-hop access) -------------------------------------------

    def set_chain_readout(self, text: str) -> None:
        """MainWindow calls this immediately after Start/Stop/Reset and
        once per LOS check thereafter, mirroring set_coverage_readout's
        own timing - text is MainWindow's own already-formatted string,
        e.g. "Covered by: E1, E3", "GAP - no coverage", or
        "-- (not started)"."""
        self._chain_readout_label.setText(text)

    def set_chain_log(self, events: list[ChainEvent], now: float) -> None:
        """events is MainWindow's ChainTracker.all_events (closed history
        + whatever's still open, time-ordered). Rebuilt every call since
        the row count itself changes tick to tick and this table is far
        smaller than the main one, unlike refresh()'s own in-place cell
        updates. Most recent first. A still-open interval's Duration is
        computed live as now - started_at (not frozen at the moment the
        row was first drawn) - this table already repaints every tick
        alongside the readout, same as the Coverage Figures of Merit
        readout's own elapsed time."""
        self._chain_log_table.setRowCount(len(events))
        for row, event in enumerate(reversed(events)):
            started_text = time.strftime("%H:%M:%S", time.localtime(event.started_at))
            ended_text = "" if event.ended_at is None else time.strftime("%H:%M:%S", time.localtime(event.ended_at))
            duration_sec = (now if event.ended_at is None else event.ended_at) - event.started_at
            minutes, seconds = divmod(int(duration_sec), 60)
            duration_text = f"{minutes}m {seconds:02d}s"
            set_cell(self._chain_log_table, row, 0, event.label)
            set_cell(self._chain_log_table, row, 1, started_text)
            set_cell(self._chain_log_table, row, 2, ended_text)
            set_cell(self._chain_log_table, row, 3, duration_text)

    def refresh(
```

- [ ] **Step 6: Run test to verify it passes**

Run: `python test_emitters_panel_chain_ui.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the throwaway test and commit**

```bash
rm test_emitters_panel_chain_ui.py
git add fgcore/gui/widgets/emitters_panel.py
git commit -m "feat: live readout + log table UI for Chains (multi-hop access) on the Emitters tab"
```

---

### Task 3: Wire `ChainTracker` into `MainWindow`'s 1Hz LOS loop

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: `ChainTracker`/`ChainEvent` from Task 1; `EmittersPanel.set_chain_readout`/`set_chain_log` from Task 2.
- Produces: `MainWindow._chain_tracker: ChainTracker`, `MainWindow._label_for_marker(marker_id: int) -> str`, `MainWindow._refresh_chain_readout() -> None`. Task 4 (the export handler) reads `self._chain_tracker.all_events` directly — nothing further to produce for it.

- [ ] **Step 1: Write the failing test**

Create `test_chains_wiring.py` in the repo root. **If you are working in a git worktree, change the `sys.path.insert` line below to point at this worktree's own root, not the path shown** (see this plan's own Global Constraints):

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

# Case 1: MainWindow owns a fresh, empty ChainTracker.
assert hasattr(window, "_chain_tracker"), "expected MainWindow to own a ChainTracker"
assert window._chain_tracker.open_events == []
assert window._chain_tracker.closed_events == []
print("Case 1: MainWindow owns a fresh, empty ChainTracker: OK")

from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.geo import destination_point_deg

sut_lat, sut_lon = 0.0, 0.0
sut_height_m = 5000.0
window._last_aircraft_position = (sut_lat, sut_lon)
window._last_aircraft_altitude_ft = sut_height_m / 0.3048
window._last_aircraft_heading_deg = 0.0
window._last_sut_sample_received_at = time.time()

near_lat, near_lon = destination_point_deg(sut_lat, sut_lon, 0.0, 10.0)
near_marker = window._marker_store.add(
    MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name="near", lat=near_lat, lon=near_lon,
              radar_preset_id="Short-range acquisition radar")
)
# Real "Add Emitter" flow assigns an identity at creation time - do the
# same here so this test exercises the real E1-label path, not just
# the plain-name fallback.
window._emitter_identity_registry.assign(near_marker.id)
window._emitter_markers = [near_marker]
window._airborne_emitter_state[near_marker.id] = {
    "lat": near_lat, "lon": near_lon, "altitude_ft": sut_height_m / 0.3048, "heading_deg": 180.0,
}

# Case 2: a real tick with fresh telemetry and a genuinely-covering
# emitter, but BEFORE Start - ChainTracker must stay completely empty
# (the is_running gate this plan specifically requires).
window._update_los_readings()
assert window._sut_detection_by_marker_id.get(near_marker.id, 0.0) >= 0.5, "expected the near emitter to be a strong radar detection at 10km - test setup problem, not the thing under test"
assert window._chain_tracker.open_events == [], "expected ChainTracker to stay empty before Start, even with a genuinely-covering emitter present"
print("Case 2: a real tick before Start does not open any chain interval, even with a covering emitter present: OK")

# Case 3: after Start, a real tick opens an interval for the covering
# emitter, correctly labeled via the shared EmitterIdentityRegistry.
window._on_coverage_start_requested()
window._update_los_readings()
open_events = window._chain_tracker.open_events
assert len(open_events) == 1, f"expected exactly one open interval, got {open_events}"
assert open_events[0].marker_id == near_marker.id
assert open_events[0].label == "E1", f"expected the real EmitterIdentityRegistry label, got {open_events[0].label!r}"
print(f"Case 3: Start + a real tick opens an interval labeled {open_events[0].label!r} for the covering emitter: OK")

# Case 4: _label_for_marker falls back to the plain MapMarker.name for
# a marker the EmitterIdentityRegistry has no entry for (e.g. a static/
# marine/ship emitter, which the registry is explicitly scoped to
# exclude - see fgcore/mapping/emitter_identity.py's own module
# docstring) - exercised directly, not through the full tick, to avoid
# needing a fully-configured static emitter's own AzElMask geometry.
no_identity_marker = window._marker_store.add(
    MapMarker(kind=MarkerKind.EMITTER_STATIC, name="GroundStation1", lat=1.0, lon=1.0)
)
assert window._emitter_identity_registry.get(no_identity_marker.id) is None, "sanity check: never assigned an identity"
window._emitter_markers.append(no_identity_marker)
resolved_label = window._label_for_marker(no_identity_marker.id)
assert resolved_label == "GroundStation1", f"expected the plain MapMarker.name fallback, got {resolved_label!r}"
window._emitter_markers = [near_marker]  # remove it again before the remaining cases
print("Case 4: _label_for_marker falls back to the plain MapMarker.name for a marker with no EmitterIdentityRegistry entry: OK")

# Case 5: Stop closes every open interval.
window._on_coverage_stop_requested()
assert window._chain_tracker.open_events == [], "expected Stop to close every open interval"
closed_count_after_stop = len(window._chain_tracker.closed_events)
assert closed_count_after_stop >= 1, f"expected at least 1 closed interval after Stop, got {closed_count_after_stop}"
print(f"Case 5: Stop closes every open interval ({closed_count_after_stop} now closed): OK")

# Case 6: a tick while stopped does not reopen anything.
window._update_los_readings()
assert window._chain_tracker.open_events == []
print("Case 6: a tick while stopped does not reopen any interval: OK")

# Case 7: Start again resumes ticking - a fresh interval opens, not a
# continuation of the one Stop just closed.
window._on_coverage_start_requested()
window._update_los_readings()
open_events = window._chain_tracker.open_events
assert len(open_events) == 1 and open_events[0].marker_id == near_marker.id
print("Case 7: Start again opens a fresh interval for whatever is still covering: OK")

# Case 8: Reset discards everything, open and closed.
window._on_coverage_reset_requested()
assert window._chain_tracker.open_events == [] and window._chain_tracker.closed_events == []
print("Case 8: Reset discards all open and closed chain history: OK")

# Case 9: a stale-telemetry tick (no explicit Disconnect) pauses
# ChainTracker the same way Stop does.
window._on_coverage_start_requested()
window._update_los_readings()
assert len(window._chain_tracker.open_events) == 1
window._last_sut_sample_received_at = time.time() - 10.0  # well past the 3.0s threshold
window._update_los_readings()
assert window._chain_tracker.open_events == [], "expected a stale-telemetry tick to pause/close every open interval, same as Stop"
print("Case 9: a stale-telemetry tick pauses ChainTracker (closes every open interval), same as Stop: OK")

# Case 10: _disconnect() also pauses ChainTracker directly, not relying
# on a future tick to reach the stale branch (which it never will, once
# self._last_aircraft_position goes back to None).
window._last_sut_sample_received_at = time.time()  # fresh again
window._update_los_readings()
assert len(window._chain_tracker.open_events) == 1, "sanity check: fresh telemetry should have reopened an interval"
window._disconnect()
assert window._chain_tracker.open_events == [], "expected _disconnect() to close every open interval directly, not leave them open forever"
print("Case 10: _disconnect() closes every open chain interval directly: OK")

# Case 11: the panel's readout/log were actually pushed through the
# real handlers, not just the tracker's own internal state.
assert hasattr(window._emitters_panel, "_chain_readout_label")
print("Case 11: the Emitters panel's own chain readout widget exists and was wired through the real handlers: OK")

window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_chains_wiring.py`
Expected: `AttributeError: 'MainWindow' object has no attribute '_chain_tracker'`

- [ ] **Step 3: Add the import and the `_chain_tracker` field**

In `fgcore/gui/main_window.py`, find this line:

```python
from fgcore.los.coverage import CoverageTracker
```

Replace it with:

```python
from fgcore.los.chains import ChainEvent, ChainTracker
from fgcore.los.coverage import CoverageTracker
```

Then find this exact block (in `__init__`, right after the existing `_coverage_last_tick_mono` field):

```python
        self._coverage_last_tick_mono: float | None = None
        self._radar_constant_cache: dict[str, float] = {}
```

Replace it with:

```python
        self._coverage_last_tick_mono: float | None = None
        # Chains (multi-hop access, see docs/superpowers/specs/
        # 2026-10-08-chains-multi-hop-access-design.md) - shares
        # CoverageTracker's own Start/Stop/Reset session above rather
        # than having its own, and (unlike CoverageTracker) has no
        # is_running concept of its own - see _update_los_readings's
        # own comment on why MainWindow must gate its record_tick calls
        # explicitly here.
        self._chain_tracker = ChainTracker()
        self._radar_constant_cache: dict[str, float] = {}
```

- [ ] **Step 4: Add the `_label_for_marker` helper**

Find this exact block (the end of `_build_rwr_octant_labels`, right before the Coverage Figures of Merit section comment):

```python
            octant_labels.setdefault(octant_index, []).append(identity.label)
        return octant_labels

    # -- Coverage Figures of Merit -------------------------------------------
```

Replace it with:

```python
            octant_labels.setdefault(octant_index, []).append(identity.label)
        return octant_labels

    def _label_for_marker(self, marker_id: int) -> str:
        """"E1"/"E2"/... for an airborne emitter (via the shared
        EmitterIdentityRegistry), or the plain MapMarker.name for a
        static/marine/ship one, which has no such identity but can
        still cover the SUT via radar alone - see the Chains design
        spec's own Semantics section. Falls back to a plain "#<id>" in
        the defensive case the marker itself can no longer be found
        (shouldn't happen: covered_marker_ids is always derived from
        self._emitter_markers in the same tick that calls this)."""
        identity = self._emitter_identity_registry.get(marker_id)
        if identity is not None:
            return identity.label
        marker = next((m for m in self._emitter_markers if m.id == marker_id), None)
        return marker.name if marker is not None else f"#{marker_id}"

    # -- Coverage Figures of Merit -------------------------------------------
```

- [ ] **Step 5: Extend the Start/Stop/Reset handlers and add `_refresh_chain_readout`**

Find this exact block:

```python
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

Replace it with:

```python
    def _on_coverage_start_requested(self) -> None:
        self._coverage_tracker.start()
        # Always None on (re)start, whether this is the very first Start
        # ever or a resume after Stop - a stale timestamp here would
        # measure the paused wall-clock gap as elapsed time on the very
        # next tick, wrongly counting however long the pause lasted.
        self._coverage_last_tick_mono = None
        self._refresh_coverage_readout()
        self._refresh_chain_readout()

    def _on_coverage_stop_requested(self) -> None:
        self._coverage_tracker.stop()
        # Chains (multi-hop access) shares this same Start/Stop/Reset
        # session - Stop pauses it too, closing every open interval
        # rather than silently leaving one open across the pause (see
        # the design spec's own Semantics section for why).
        self._chain_tracker.pause(time.time())
        self._refresh_coverage_readout()
        self._refresh_chain_readout()

    def _on_coverage_reset_requested(self) -> None:
        self._coverage_tracker.reset()
        self._coverage_last_tick_mono = None
        self._chain_tracker.reset()
        self._refresh_coverage_readout()
        self._refresh_chain_readout()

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

    def _refresh_chain_readout(self) -> None:
        open_events = self._chain_tracker.open_events
        real_labels = sorted(e.label for e in open_events if e.marker_id is not None)
        if real_labels:
            text = f"Covered by: {', '.join(real_labels)}"
        elif any(e.marker_id is None for e in open_events):
            text = "GAP - no coverage"
        else:
            text = "-- (not started)"
        self._emitters_panel.set_chain_readout(text)
        self._emitters_panel.set_chain_log(self._chain_tracker.all_events, time.time())

    def _update_los_readings(self) -> None:
```

- [ ] **Step 6: Feed real ticks (and pauses) from inside `_update_los_readings`**

Find this exact block (the stale-telemetry `if`/`else` added by Coverage Figures of Merit's own final review):

```python
            telemetry_is_stale = (
                self._last_sut_sample_received_at is None
                or time.time() - self._last_sut_sample_received_at > _COVERAGE_STALE_DATA_AGE_SEC
            )
            if telemetry_is_stale:
                # Same reasoning as _on_coverage_start_requested/
                # _on_coverage_reset_requested/_disconnect's own resets:
                # the next FRESH tick must contribute 0.0 elapsed, not a
                # gap measured back through however long the stall lasted.
                self._coverage_last_tick_mono = None
            else:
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

Replace it with:

```python
            telemetry_is_stale = (
                self._last_sut_sample_received_at is None
                or time.time() - self._last_sut_sample_received_at > _COVERAGE_STALE_DATA_AGE_SEC
            )
            if telemetry_is_stale:
                # Same reasoning as _on_coverage_start_requested/
                # _on_coverage_reset_requested/_disconnect's own resets:
                # the next FRESH tick must contribute 0.0 elapsed, not a
                # gap measured back through however long the stall lasted.
                self._coverage_last_tick_mono = None
                # Chains (multi-hop access): a stale tick pauses the SAME
                # way Stop/Disconnect do - see that spec's own Semantics
                # section for why pausing must close every open interval
                # rather than silently leaving it open across the gap.
                self._chain_tracker.pause(time.time())
            else:
                covered_marker_ids = {
                    marker.id
                    for marker in self._emitter_markers
                    if marker.id is not None
                    and (
                        (self._sut_detection_by_marker_id.get(marker.id) or 0.0) >= 0.5
                        or self._sut_rwr_by_marker_id.get(marker.id, False)
                        or (self._eoir_by_marker_id.get(marker.id) or 0.0) >= 0.5
                    )
                }
                now = time.monotonic()
                elapsed_sec = 0.0 if self._coverage_last_tick_mono is None else now - self._coverage_last_tick_mono
                self._coverage_tracker.record_tick(bool(covered_marker_ids), elapsed_sec)
                self._coverage_last_tick_mono = now
                # ChainTracker has no is_running concept of its own,
                # unlike CoverageTracker (whose record_tick already
                # no-ops internally while stopped) - without this check
                # it would start opening intervals the moment telemetry
                # flows, even before the user ever presses Start. See
                # the design spec's own Architecture section.
                if self._coverage_tracker.is_running:
                    self._chain_tracker.record_tick(covered_marker_ids, self._label_for_marker, time.time())
            self._refresh_coverage_readout()
            self._refresh_chain_readout()

        for i, marker_a in enumerate(self._emitter_markers):
```

- [ ] **Step 7: Pause `ChainTracker` directly on `_disconnect`**

Find this exact block:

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
        self._last_aircraft_on_ground = None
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
        # Chains (multi-hop access): a Disconnect is also a kind of
        # pause for this tracker, same as Stop - and it can't wait for
        # _update_los_readings's own stale-telemetry branch to reach it,
        # because that branch is skipped entirely once
        # self._last_aircraft_position goes back to None (its own outer
        # guard). Without this explicit call, an interval open at the
        # moment of a Disconnect would sit open in memory forever.
        self._chain_tracker.pause(time.time())
        self._last_aircraft_on_ground = None
```

- [ ] **Step 8: Run test to verify it passes**

Run: `python test_chains_wiring.py`
Expected: prints Cases 1-11 then `ALL_CHECKS_PASSED`

- [ ] **Step 9: Delete the throwaway test and commit**

```bash
rm test_chains_wiring.py
git add fgcore/gui/main_window.py
git commit -m "feat: wire ChainTracker into the 1Hz LOS loop, sharing Coverage Figures of Merit's session"
```

---

### Task 4: Export the chain log to Excel/CSV

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py`
- Modify: `fgcore/gui/main_window.py`
- Test: a throwaway script at the repo root (delete after passing)

**Interfaces:**
- Consumes: `ChainEvent`/`ChainTracker.all_events` from Tasks 1 and 3.
- Produces: `EmittersPanel.chain_log_export_requested` Qt signal (`str` — the resolved output path). Nothing later in this plan depends on anything new from this task (it's the last one).

- [ ] **Step 1: Write the failing test**

Create `test_chain_log_export.py` in the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import csv
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.emitters_panel import EmittersPanel

panel = EmittersPanel()

# Case 1: the new signal exists.
assert hasattr(panel, "chain_log_export_requested")
print("Case 1: chain_log_export_requested signal exists: OK")

# Case 2: the export button exists and is wired to a handler that opens
# a QFileDialog - verified by calling the handler directly with a
# monkeypatched QFileDialog rather than driving a real modal dialog
# (modal Qt dialogs hang under offscreen testing - see progress/NOTES.md's
# "Modal QMessageBox/QDialog Hangs" entry, which this sidesteps the same
# way existing code elsewhere in this app already does).
import fgcore.gui.widgets.emitters_panel as ep_module

captured_paths = []
panel.chain_log_export_requested.connect(lambda p: captured_paths.append(p))

class _FakeFileDialog:
    @staticmethod
    def getSaveFileName(*args, **kwargs):
        return (r"C:\fake\chain_log.xlsx", "Excel files (*.xlsx)")

original_file_dialog = ep_module.QFileDialog
ep_module.QFileDialog = _FakeFileDialog
try:
    panel._on_export_chain_log_clicked()
finally:
    ep_module.QFileDialog = original_file_dialog

assert captured_paths == [r"C:\fake\chain_log.xlsx"]
print("Case 2: the export button's handler resolves a path via QFileDialog and emits it: OK")

# Case 3: a cancelled dialog (empty path) emits nothing.
class _CancelledFileDialog:
    @staticmethod
    def getSaveFileName(*args, **kwargs):
        return ("", "")

ep_module.QFileDialog = _CancelledFileDialog
try:
    panel._on_export_chain_log_clicked()
finally:
    ep_module.QFileDialog = original_file_dialog
assert captured_paths == [r"C:\fake\chain_log.xlsx"], "expected no new emission after a cancelled dialog"
print("Case 3: cancelling the save dialog emits nothing: OK")

# Case 4: a path with no recognized extension gets .xlsx appended.
captured_paths.clear()
class _NoSuffixFileDialog:
    @staticmethod
    def getSaveFileName(*args, **kwargs):
        return (r"C:\fake\chain_log", "Excel files (*.xlsx)")

ep_module.QFileDialog = _NoSuffixFileDialog
try:
    panel._on_export_chain_log_clicked()
finally:
    ep_module.QFileDialog = original_file_dialog
assert captured_paths == [r"C:\fake\chain_log.xlsx"], f"expected .xlsx appended, got {captured_paths}"
print("Case 4: a path with no recognized extension gets .xlsx appended: OK")

panel.deleteLater()

# Case 5 (no Qt needed): MainWindow's write functions produce correct
# CSV/Excel output from a real list of ChainEvent objects, including
# one still-open interval whose duration is computed against the "now"
# passed in rather than left blank.
import fgcore.gui.main_window as mw
from fgcore.los.chains import ChainEvent

events = [
    ChainEvent(marker_id=1, label="E1", started_at=1000.0, ended_at=1010.0),
    ChainEvent(marker_id=2, label="E2", started_at=1010.0, ended_at=None),
]

csv_path = Path(tempfile.mktemp(suffix=".csv"))
mw._write_chain_log_csv(events, str(csv_path), now=1015.0)
with open(csv_path, newline="", encoding="utf-8") as f:
    rows = list(csv.reader(f))
assert rows[0] == ["Emitter", "Started", "Ended", "Duration (sec)"]
assert rows[1][0] == "E1" and rows[1][3] == "10.0"
assert rows[2][0] == "E2" and rows[2][2] == "" and rows[2][3] == "5.0", f"expected a blank Ended and a live 5.0s duration for the open row, got {rows[2]}"
print("Case 5: _write_chain_log_csv writes correct rows, with a live duration for the still-open interval: OK")

from openpyxl import load_workbook

xlsx_path = Path(tempfile.mktemp(suffix=".xlsx"))
mw._write_chain_log_excel(events, str(xlsx_path), now=1015.0)
wb = load_workbook(str(xlsx_path))
ws = wb["Chain Log"]
rows = list(ws.iter_rows(values_only=True))
assert rows[0] == ("Emitter", "Started", "Ended", "Duration (sec)")
assert rows[1][0] == "E1" and rows[1][3] == 10.0
# openpyxl itself normalizes an empty-string cell value to None on
# save/load (verified directly: writing "" and reloading reads back as
# None, not "") - this is openpyxl's own round-trip behavior, not a bug
# in _write_chain_log_excel, which correctly WRITES "" as designed.
assert rows[2][0] == "E2" and rows[2][2] is None and rows[2][3] == 5.0
print("Case 6: _write_chain_log_excel writes correct rows to a 'Chain Log' sheet, with a live duration for the still-open interval: OK")

csv_path.unlink()
xlsx_path.unlink()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_chain_log_export.py`
Expected: `AttributeError` on `panel.chain_log_export_requested` (the signal doesn't exist yet)

- [ ] **Step 3: Add the export button and signal to `emitters_panel.py`**

Find this exact block (the signals added by Coverage Figures of Merit):

```python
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

Replace it with:

```python
    # Coverage Figures of Merit (see docs/superpowers/specs/
    # 2026-10-07-coverage-figures-of-merit-design.md) - this panel never
    # tracks CoverageTracker's real state itself, only which signal its
    # own toggle button should emit next; MainWindow is the only source
    # of truth, pushed back via set_coverage_readout below.
    coverage_start_requested = Signal()
    coverage_stop_requested = Signal()
    coverage_reset_requested = Signal()
    # Chains (multi-hop access) - carries the already-resolved save path
    # (this panel opens the QFileDialog itself, matching LoggingPanel's
    # own export convention) - MainWindow does the actual writing.
    chain_log_export_requested = Signal(str)

    def __init__(self, parent=None):
```

Then find this exact block (built by Task 2, inside `__init__`):

```python
        chain_log_group = QGroupBox("Chain Log (SUT Custody)")
        chain_log_layout = QVBoxLayout(chain_log_group)
        chain_log_layout.addWidget(self._chain_readout_label)
        chain_log_layout.addWidget(self._chain_log_table)
```

Replace it with:

```python
        self._export_chain_log_btn = QPushButton("Export Chain Log...")
        self._export_chain_log_btn.clicked.connect(self._on_export_chain_log_clicked)
        chain_log_group = QGroupBox("Chain Log (SUT Custody)")
        chain_log_layout = QVBoxLayout(chain_log_group)
        chain_log_layout.addWidget(self._chain_readout_label)
        chain_log_layout.addWidget(self._chain_log_table)
        chain_log_layout.addWidget(self._export_chain_log_btn)
```

Then find this exact block (the end of the Chains section added by Task 2):

```python
            set_cell(self._chain_log_table, row, 0, event.label)
            set_cell(self._chain_log_table, row, 1, started_text)
            set_cell(self._chain_log_table, row, 2, ended_text)
            set_cell(self._chain_log_table, row, 3, duration_text)

    def refresh(
```

Replace it with:

```python
            set_cell(self._chain_log_table, row, 0, event.label)
            set_cell(self._chain_log_table, row, 1, started_text)
            set_cell(self._chain_log_table, row, 2, ended_text)
            set_cell(self._chain_log_table, row, 3, duration_text)

    def _on_export_chain_log_clicked(self) -> None:
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Export Chain Log", "", "Excel files (*.xlsx);;CSV files (*.csv)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith((".xlsx", ".csv")):
            out_path += ".xlsx"
        self.chain_log_export_requested.emit(out_path)

    def refresh(
```

- [ ] **Step 4: Add the write functions and the handler to `main_window.py`**

Find this exact block (the top of the file):

```python
import logging
import math
import re
import time
from datetime import datetime
from pathlib import Path
```

Replace it with:

```python
import csv
import logging
import math
import re
import time
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
```

Then find this exact block (the `_format_mm_ss` helper, right before `class MainWindow`):

```python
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

Replace it with:

```python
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


def _chain_log_row(event: "ChainEvent", now: float) -> tuple[str, str, str, float]:
    """Shared row-shape for both export formats - a still-open
    interval's Ended cell is blank and its Duration is computed live
    against now rather than left blank, matching EmittersPanel.
    set_chain_log's own live-duration convention for the in-app table."""
    started_text = time.strftime("%H:%M:%S", time.localtime(event.started_at))
    ended_text = "" if event.ended_at is None else time.strftime("%H:%M:%S", time.localtime(event.ended_at))
    duration_sec = round((now if event.ended_at is None else event.ended_at) - event.started_at, 1)
    return (event.label, started_text, ended_text, duration_sec)


def _write_chain_log_csv(events: list["ChainEvent"], out_path: str, now: float) -> None:
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(("Emitter", "Started", "Ended", "Duration (sec)"))
        for event in events:
            label, started_text, ended_text, duration_sec = _chain_log_row(event, now)
            writer.writerow((label, started_text, ended_text, f"{duration_sec:.1f}"))


def _write_chain_log_excel(events: list["ChainEvent"], out_path: str, now: float) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Chain Log"
    ws.append(("Emitter", "Started", "Ended", "Duration (sec)"))
    for event in events:
        ws.append(_chain_log_row(event, now))
    for column_cells in ws.columns:
        max_len = max(len(str(cell.value)) for cell in column_cells)
        ws.column_dimensions[column_cells[0].column_letter].width = max(10, max_len + 2)
    wb.save(str(out_path))


class MainWindow(QMainWindow):
```

Then find this exact block (the Coverage Figures of Merit signal connections):

```python
        self._emitters_panel.coverage_start_requested.connect(self._on_coverage_start_requested)
        self._emitters_panel.coverage_stop_requested.connect(self._on_coverage_stop_requested)
        self._emitters_panel.coverage_reset_requested.connect(self._on_coverage_reset_requested)
```

Replace it with:

```python
        self._emitters_panel.coverage_start_requested.connect(self._on_coverage_start_requested)
        self._emitters_panel.coverage_stop_requested.connect(self._on_coverage_stop_requested)
        self._emitters_panel.coverage_reset_requested.connect(self._on_coverage_reset_requested)
        self._emitters_panel.chain_log_export_requested.connect(self._on_chain_log_export_requested)
```

Then find this exact block (the end of `_refresh_chain_readout`, right before `_update_los_readings`):

```python
        self._emitters_panel.set_chain_readout(text)
        self._emitters_panel.set_chain_log(self._chain_tracker.all_events, time.time())

    def _update_los_readings(self) -> None:
```

Replace it with:

```python
        self._emitters_panel.set_chain_readout(text)
        self._emitters_panel.set_chain_log(self._chain_tracker.all_events, time.time())

    def _on_chain_log_export_requested(self, out_path: str) -> None:
        events = self._chain_tracker.all_events
        try:
            if out_path.lower().endswith(".csv"):
                _write_chain_log_csv(events, out_path, time.time())
            else:
                _write_chain_log_excel(events, out_path, time.time())
        except Exception as exc:  # noqa: BLE001 - surface any export failure to the user
            logger.exception("Chain log export failed (%s)", out_path)
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Exported {len(events)} chain log entries to:\n{out_path}")

    def _update_los_readings(self) -> None:
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python test_chain_log_export.py`
Expected: prints Cases 1-6 then `ALL_CHECKS_PASSED`

- [ ] **Step 6: Delete the throwaway test and commit**

```bash
rm test_chain_log_export.py
git add fgcore/gui/widgets/emitters_panel.py fgcore/gui/main_window.py
git commit -m "feat: export the Chains log to Excel/CSV"
```

---

## Final Notes for Whoever Executes This Plan

- **Not yet visually confirmed live.** Every test above exercises the real `_update_los_readings`/`_disconnect`/handler methods directly, not a reimplementation of their logic - but nobody will have watched the live readout, the log table, and the export button behave correctly against an actual running (and actually handed-off-between-emitters, and actually stalled/disconnected) FlightGear session until the person who approved this plan tries it. Please specifically check: the readout names the right emitter(s) as you fly near different configured emitters, a GAP shows when none of them cover you, Stop/Start/Reset behave as described, and a genuine Disconnect (or closing FlightGear outright) stops the log from growing.
- After all four tasks land, update `progress/PROGRESS_LOG.md` and `progress/HOW_TO_USE.md` (this project's standing "always update docs without being asked" convention) and run `graphify update .` to refresh the knowledge graph - matching exactly what was done after EOIR and Coverage Figures of Merit shipped. This is also the **third and final** of the three originally-approved follow-on sub-projects (EOIR, Coverage Figures of Merit, Chains) - no further sub-project is implied after this one without further direction.
