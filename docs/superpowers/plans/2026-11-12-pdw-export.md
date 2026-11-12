# PDW Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Export a PDW-compatible CSV (importable into Jaitra RF Studio's PDW Studio, for streaming to a real Keysight N5193A UXG) from one emitter's recorded Flight Log session, with received power correctly varying as range varies throughout that recording.

**Architecture:** A new pure-function module (`fgcore/pdw_export.py`) turns a session's already-logged SUT/emitter positions into a one-way link-budget power timeline, then resamples that coarse (~1Hz) timeline up to the emitter's own real PRI to produce an actual pulse train. A new small dialog (modeled on the existing `ReplayPanel` session-picker) collects which session to export from; `MainWindow` does the DB fetch and file write, following the exact same pattern `_on_replay_session_load_requested`/`_on_chain_log_export_requested` already use. No schema changes - every table this reads already exists with every column needed.

**Tech Stack:** Python 3, PySide6, SQLite (`sqlite3` stdlib, via this project's existing `fgcore/flightlog/database.py`).

**Spec:** `docs/superpowers/specs/2026-11-12-pdw-export-design.md`

## Global Constraints

- This is a one-way link budget (no RCS term, R² free-space path loss), a genuinely different physics model from sub-project 2's monostatic `received_power_dbm` - do not reuse or modify that function.
- No schema migration, no change to the live detection tick, no change to `fgcore/los/rwr.py` or anything from the dBm-link-budget plan - this sub-project only reads already-persisted data and writes a file.
- The export action is only enabled for an emitter whose `transmit_power_dbm` is not `None` (the real-RF path from the dBm plan) - a legacy-path emitter has no real Pt/frequency/PRI/pulse-width to export.
- CSV header text must exactly match Jaitra RF Studio's own `pdw_import.py` alias/example strings (`"TOA (us)"`, `"Frequency (MHz)"`, `"PW (us)"`, `"Amp (dBm)"`) so its import needs no manual column-mapping.
- This project has no automated test framework - verification happens via throwaway scripts (written, run, deleted), same convention as every prior plan.

---

### Task 1: One-way link budget math and the PDW-export module

**Files:**
- Modify: `fgcore/los/detection.py` (additions only, after `compute_detection_probability_from_rf`)
- Create: `fgcore/pdw_export.py`

**Interfaces:**
- Produces: `fgcore.los.detection.free_space_path_loss_db(range_km, frequency_mhz) -> float`, `fgcore.los.detection.received_power_dbm_one_way(transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, system_losses_db, receiver_gain_dbi=0.0) -> float`, `fgcore.pdw_export.build_power_timeline(sut_rows, emitter_rows, transmit_power_dbm, antenna_gain_dbi, frequency_mhz, system_losses_db) -> list[tuple[float, float]]`, `fgcore.pdw_export.resample_to_pulses(timeline, pri_us) -> list[tuple[float, float]]`, `fgcore.pdw_export.write_pdw_csv(path, pulses, frequency_mhz, pulse_width_us) -> None` - all four read by Task 3.
- Consumes: nothing from other tasks (foundational).

- [ ] **Step 1: Add the one-way link budget functions to `detection.py`**

Append to the end of `fgcore/los/detection.py` (after `compute_detection_probability_from_rf`):

```python


# --------------------------------------------------------------------------
# One-way link budget (opt-in - see docs/superpowers/specs/2026-11-12-pdw-
# export-design.md). A PDW represents a pulse the SUT's receiver intercepts
# DIRECTLY from the emitter - no RCS term, no round trip, R^2 free-space
# falloff instead of the monostatic equation's R^4. A genuinely different
# physical mechanism from received_power_dbm above - do not conflate them.

def free_space_path_loss_db(range_km: float, frequency_mhz: float) -> float:
    """Standard free-space path loss, range in km and frequency in MHz:
    FSPL[dB] = 20*log10(range_km) + 20*log10(frequency_mhz) + 32.44
    (the well-known constant for these specific units - independently
    re-derivable from FSPL[dB] = 20*log10(4*pi*d/lambda)). range_km is
    floored the same way received_power_dbm already floors range (a
    same-row zero-range read must not raise ValueError from log10(0))."""
    range_km = max(range_km, 0.001)  # 1m floor, in km
    return 20 * math.log10(range_km) + 20 * math.log10(frequency_mhz) + 32.44


def received_power_dbm_one_way(
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    range_km: float, system_losses_db: float, receiver_gain_dbi: float = 0.0,
) -> float:
    """One-way link budget (emitter transmits, SUT's receiver intercepts
    directly) - the physical mechanism a PDW represents, distinct from
    received_power_dbm's monostatic round-trip reflection equation above.
    Pr[dBm] = Pt + Gt + Gr - FSPL - L. receiver_gain_dbi defaults to 0.0
    (omnidirectional) - no SUT receive-antenna gain setting exists
    anywhere in this app today; a documented simplification, not an
    oversight (see the spec's own scope section)."""
    return (
        transmit_power_dbm + antenna_gain_dbi + receiver_gain_dbi
        - free_space_path_loss_db(range_km, frequency_mhz) - system_losses_db
    )
```

- [ ] **Step 2: Verify the one-way math with a throwaway script**

Write `verify_one_way_math.py` (repo root, delete after running):

```python
from fgcore.los.detection import received_power_dbm_one_way, free_space_path_loss_db

# Sanity: FSPL should match the textbook worked example - 100 MHz at 1 km
# is a commonly cited reference point, FSPL ~= 32.44 + 20log10(1) +
# 20log10(100) = 32.44 + 0 + 40 = 72.44 dB.
fspl = free_space_path_loss_db(1.0, 100.0)
print(f"FSPL(1km, 100MHz) = {fspl:.2f} dB (expect 72.44)")
assert abs(fspl - 72.44) < 0.01

# A one-way link with no gain/loss at all should just be Pt - FSPL.
pr = received_power_dbm_one_way(80.0, 0.0, 9500.0, 57.0, 0.0)
expected = 80.0 - free_space_path_loss_db(57.0, 9500.0)
print(f"Pr = {pr:.2f} dBm (expect {expected:.2f})")
assert abs(pr - expected) < 1e-9

# Doubling range should cost ~6 dB (R^2 falloff -> 20log10(2) = 6.02).
pr_far = received_power_dbm_one_way(80.0, 0.0, 9500.0, 114.0, 0.0)
print(f"Pr at 2x range = {pr_far:.2f} dBm (expect ~6 dB less than {pr:.2f})")
assert abs((pr - pr_far) - 6.02) < 0.1

print("PASS")
```

Run: `python verify_one_way_math.py`
Expected: `PASS`, no assertion errors. Delete the script after it passes.

- [ ] **Step 3: Create `fgcore/pdw_export.py`**

```python
"""Builds a PDW-compatible CSV (importable into Jaitra RF Studio's PDW
Studio - see docs/superpowers/specs/2026-11-12-pdw-export-design.md) from
a recorded Flight Log session: one chosen emitter's real transmit
parameters (from its MapMarker, see docs/superpowers/plans/2026-11-11-
dbm-radar-link-budget.md) plus that session's already-logged SUT/emitter
positions over time, resampled from the ~1Hz logging rate up to the
emitter's own real PRI.
"""
import csv
import math

from fgcore.los.detection import received_power_dbm_one_way
from fgcore.mapping.geo import haversine_distance_km


def _slant_range_km(lat1: float, lon1: float, alt1_m: float, lat2: float, lon2: float, alt2_m: float) -> float:
    horizontal_km = haversine_distance_km(lat1, lon1, lat2, lon2)
    vertical_km = abs(alt1_m - alt2_m) / 1000.0
    return math.hypot(horizontal_km, vertical_km)


def build_power_timeline(
    sut_rows: list, emitter_rows: list,
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float, system_losses_db: float,
) -> list[tuple[float, float]]:
    """Returns [(wall_time, received_power_dbm), ...] - one point per
    emitter_rows entry (each matched to the SUT row with the CLOSEST
    wall_time - a nearest-neighbor match, not interpolated; the SUT's own
    position between logged ticks isn't recorded, so this is the best
    available match), in time order. Empty if either input is empty.
    sut_rows are sqlite3.Row from fgcore.flightlog.database.
    fetch_session_samples (columns: wall_time, latitude_deg,
    longitude_deg, altitude_ft, ...). emitter_rows are sqlite3.Row from
    fetch_session_emitter_samples, already filtered by the caller to one
    marker_id (columns: wall_time, lat, lon, altitude_ft, ...)."""
    if not sut_rows or not emitter_rows:
        return []
    timeline = []
    for erow in emitter_rows:
        srow = min(sut_rows, key=lambda s: abs(s["wall_time"] - erow["wall_time"]))
        range_km = _slant_range_km(
            erow["lat"], erow["lon"], (erow["altitude_ft"] or 0.0) * 0.3048,
            srow["latitude_deg"], srow["longitude_deg"], (srow["altitude_ft"] or 0.0) * 0.3048,
        )
        power_dbm = received_power_dbm_one_way(
            transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, system_losses_db,
        )
        timeline.append((erow["wall_time"], power_dbm))
    return timeline


def resample_to_pulses(timeline: list[tuple[float, float]], pri_us: float) -> list[tuple[float, float]]:
    """Expands a coarse (wall_time, power_dbm) timeline into individual
    pulses spaced pri_us microseconds apart, linearly interpolating power
    between the two surrounding timeline points for each pulse's exact
    moment. Returns [(toa_us, power_dbm), ...] with toa_us relative to
    the timeline's own first point (0 at the first pulse). A timeline
    with fewer than 2 points (nothing to interpolate between) returns an
    empty list rather than guessing."""
    if len(timeline) < 2:
        return []
    t0 = timeline[0][0]
    t_end = timeline[-1][0]
    pri_s = pri_us / 1e6
    pulses = []
    t = t0
    idx = 0
    while t <= t_end:
        while idx < len(timeline) - 2 and timeline[idx + 1][0] < t:
            idx += 1
        (ta, pa), (tb, pb) = timeline[idx], timeline[idx + 1]
        frac = 0.0 if tb == ta else (t - ta) / (tb - ta)
        frac = max(0.0, min(1.0, frac))
        power = pa + frac * (pb - pa)
        pulses.append(((t - t0) * 1e6, power))
        t += pri_s
    return pulses


def write_pdw_csv(path: str, pulses: list[tuple[float, float]], frequency_mhz: float, pulse_width_us: float) -> None:
    """Writes the CSV Jaitra RF Studio's pdw_import.py reads: TOA (us),
    Frequency (MHz), PW (us), Amp (dBm) - header text matches that
    module's own README-quoted examples exactly, so its alias matching
    needs no manual column-mapping confirmation on import."""
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)"])
        for toa_us, power_dbm in pulses:
            writer.writerow([f"{toa_us:.3f}", frequency_mhz, pulse_width_us, f"{power_dbm:.2f}"])
```

- [ ] **Step 4: Verify the module end to end with a throwaway script**

Write `verify_pdw_export.py` (repo root, delete after running):

```python
import tempfile
import csv
from fgcore.pdw_export import build_power_timeline, resample_to_pulses, write_pdw_csv


class FakeRow(dict):
    """A dict that also supports row["key"] like sqlite3.Row does."""
    def __getitem__(self, key):
        return dict.get(self, key)


# A SUT flying away from a fixed emitter over 3 seconds (1Hz logging).
sut_rows = [
    FakeRow(wall_time=0.0, latitude_deg=13.00, longitude_deg=77.60, altitude_ft=5000.0),
    FakeRow(wall_time=1.0, latitude_deg=13.10, longitude_deg=77.60, altitude_ft=5000.0),
    FakeRow(wall_time=2.0, latitude_deg=13.20, longitude_deg=77.60, altitude_ft=5000.0),
]
emitter_rows = [
    FakeRow(wall_time=0.0, lat=12.90, lon=77.60, altitude_ft=0.0),
    FakeRow(wall_time=1.0, lat=12.90, lon=77.60, altitude_ft=0.0),
    FakeRow(wall_time=2.0, lat=12.90, lon=77.60, altitude_ft=0.0),
]

timeline = build_power_timeline(sut_rows, emitter_rows, 80.0, 38.0, 9500.0, 0.0)
assert len(timeline) == 3
# Power must DECREASE over time (SUT moving farther away).
assert timeline[0][1] > timeline[1][1] > timeline[2][1], timeline

pulses = resample_to_pulses(timeline, pri_us=500.0)
# 2 seconds of coverage at 500us PRI = ~4000 pulses.
assert 3900 < len(pulses) < 4100, len(pulses)
assert pulses[0][0] == 0.0
# Interpolated power should also decrease monotonically pulse to pulse
# near the start (same physical trend as the coarse timeline).
assert pulses[0][1] > pulses[-1][1]

out_path = tempfile.mktemp(suffix=".csv")
write_pdw_csv(out_path, pulses, frequency_mhz=9500.0, pulse_width_us=1.0)
with open(out_path, newline="") as f:
    rows = list(csv.reader(f))
assert rows[0] == ["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)"]
assert len(rows) == len(pulses) + 1

print(f"timeline={len(timeline)} pulses={len(pulses)}")
print("PASS")
```

Run: `python verify_pdw_export.py`
Expected: prints the counts and `PASS`. Delete the script after it passes.

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/detection.py fgcore/pdw_export.py
git commit -m "feat: one-way link budget and PDW CSV export module"
```

---

### Task 2: Export dialog and Emitters-tab trigger

**Files:**
- Create: `fgcore/gui/widgets/export_pdw_dialog.py`
- Modify: `fgcore/gui/widgets/emitters_panel.py` (imports at the top, `_table` setup around line 697-712, new context-menu handler)

**Interfaces:**
- Produces: `ExportPdwDialog(emitter_name: str, sessions: list[tuple[int, str]], parent=None)` with `.exec()` returning `QDialog.Accepted`/`Rejected`, `.selected_session_id() -> int | None`, `.selected_save_path() -> str | None` (both read by Task 3's handler after `.exec()` returns Accepted). `EmittersPanel.pdw_export_requested = Signal(int, int, str)` (marker_id, session_id, save_path) - emitted once the dialog's own internal "Export" click has collected all three.
- Consumes: nothing from Task 1 directly (this task is UI-only; Task 3 wires the two together).

- [ ] **Step 1: Create the export dialog**

```python
"""ExportPdwDialog - picks which recorded Flight Log session to export
one emitter's PDW list from, then asks for a save path. Modeled on
ReplayPanel's existing session-picker (fgcore/gui/widgets/replay_panel.py)
- same QComboBox-of-sessions shape - but this dialog is short-lived
(opened fresh each time from the Emitters tab's context menu, not kept
alive like ReplayPanel), so it has no separate Refresh button: the
session list it's given at construction is already current."""

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QLabel, QVBoxLayout,
)


class ExportPdwDialog(QDialog):
    def __init__(self, emitter_name: str, sessions: list[tuple[int, str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export PDW List")
        self._save_path: str | None = None

        self._session_combo = QComboBox()
        for session_id, label in sessions:
            self._session_combo.addItem(label, session_id)

        form = QFormLayout()
        form.addRow("Emitter:", QLabel(emitter_name))
        form.addRow("Session:", self._session_combo)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Export...")
        buttons.accepted.connect(self._on_export_clicked)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _on_export_clicked(self) -> None:
        if self._session_combo.count() == 0:
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Export PDW List", "", "CSV files (*.csv)")
        if not out_path:
            return
        if not out_path.lower().endswith(".csv"):
            out_path += ".csv"
        self._save_path = out_path
        self.accept()

    def selected_session_id(self) -> int | None:
        data = self._session_combo.currentData()
        return int(data) if data is not None else None

    def selected_save_path(self) -> str | None:
        return self._save_path
```

- [ ] **Step 2: Add the signal and a row context menu to `EmittersPanel`**

In `fgcore/gui/widgets/emitters_panel.py`, add `QMenu` to the existing `PySide6.QtWidgets` import block (alongside `QMessageBox`, etc.), and add this import near the other `fgcore` imports (next to the existing `from fgcore.mapping.models import MapMarker, MarkerKind` line):

```python
from fgcore.gui.widgets.export_pdw_dialog import ExportPdwDialog
```

Add the new signal next to the existing `chain_log_export_requested = Signal(str)` line:

```python
    pdw_export_requested = Signal(int, int, str)  # marker_id, session_id, save_path
```

Change the table setup (right after the existing `self._table.cellDoubleClicked.connect(self._on_row_double_clicked)` line) to also wire a context menu:

```python
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self._table.setContextMenuPolicy(Qt.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_table_context_menu)
```

Add the handler (near `_on_row_double_clicked`'s own definition):

```python
    def _on_table_context_menu(self, pos) -> None:
        row = self._table.rowAt(pos.y())
        if row < 0 or row >= len(self._readings):
            return
        marker = self._readings[row].marker
        menu = QMenu(self)
        export_action = menu.addAction("Export PDW list...")
        export_action.setEnabled(marker.transmit_power_dbm is not None)
        if marker.transmit_power_dbm is None:
            export_action.setToolTip(
                "This emitter isn't using real-RF parameters - check \"Enable real-RF "
                "parameters\" in its Add Emitter dialog (or re-place it with that box "
                "checked) before exporting a PDW list."
            )
        chosen = menu.exec(self._table.viewport().mapToGlobal(pos))
        if chosen is export_action and marker.id is not None:
            self._open_pdw_export_dialog(marker)

    def _open_pdw_export_dialog(self, marker: MapMarker) -> None:
        dialog = ExportPdwDialog(marker.name, self._available_sessions, self)
        if dialog.exec() != QDialog.Accepted:
            return
        session_id = dialog.selected_session_id()
        save_path = dialog.selected_save_path()
        if session_id is None or save_path is None:
            return
        self.pdw_export_requested.emit(marker.id, session_id, save_path)
```

`_open_pdw_export_dialog` reads `self._available_sessions` - a new attribute Task 3 populates (MainWindow calls a new setter, same pattern as `ReplayPanel.set_sessions`). Add the setter and the attribute's initialization right after the existing `self._readings: list[EmitterReading] = []` initialization (search for where that's set in `__init__`):

```python
        self._available_sessions: list[tuple[int, str]] = []
```

And add this method near `set_chain_log`:

```python
    def set_available_sessions(self, sessions: list[tuple[int, str]]) -> None:
        """MainWindow calls this the same places it already refreshes
        ReplayPanel/LoggingPanel's own session combos (_refresh_sessions)
        - one query serves all three, same as the existing two already
        share it."""
        self._available_sessions = sessions
```

- [ ] **Step 3: Verify offscreen**

Write `verify_export_dialog.py` (repo root, delete after running):

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
from PySide6.QtWidgets import QApplication, QDialog
from fgcore.gui.widgets.export_pdw_dialog import ExportPdwDialog
from fgcore.gui.widgets.emitters_panel import EmittersPanel
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.emitters import EmitterReading

app = QApplication(sys.argv)

dialog = ExportPdwDialog("Test Radar", [(1, "#1  First"), (2, "#2  Second")])
assert dialog.selected_session_id() == 1  # first item selected by default
dialog._session_combo.setCurrentIndex(1)
assert dialog.selected_session_id() == 2

panel = EmittersPanel()
panel.set_available_sessions([(5, "#5  Test Session")])
assert panel._available_sessions == [(5, "#5  Test Session")]

rf_marker = MapMarker(id=1, kind=MarkerKind.EMITTER_STATIC, name="RF", lat=12.9, lon=77.6, transmit_power_dbm=80.0)
legacy_marker = MapMarker(id=2, kind=MarkerKind.EMITTER_STATIC, name="Legacy", lat=12.9, lon=77.7)
panel.refresh([EmitterReading(marker=rf_marker, range_km=1.0, aoa_deg=0.0)])
# Just confirm the context-menu handler doesn't crash on a real row -
# the menu itself needs a real click to open interactively, not
# exercised headlessly here.
panel._on_table_context_menu

print("PASS")
```

Run: `python verify_export_dialog.py`
Expected: `PASS`, no assertion errors. Delete the script after it passes.

- [ ] **Step 4: Commit**

```bash
git add fgcore/gui/widgets/export_pdw_dialog.py fgcore/gui/widgets/emitters_panel.py
git commit -m "feat: PDW export dialog and Emitters-tab row context menu"
```

---

### Task 3: MainWindow wiring and documentation

**Files:**
- Modify: `fgcore/gui/main_window.py` (`_refresh_sessions` around line 2248-2263, signal connections around line 1497, new handler)
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`

**Interfaces:**
- Consumes: `EmittersPanel.pdw_export_requested` (Task 2), `EmittersPanel.set_available_sessions` (Task 2), `fgcore.pdw_export.build_power_timeline`/`resample_to_pulses`/`write_pdw_csv` (Task 1), `database.fetch_session_samples`/`fetch_session_emitter_samples` (already exist, unmodified).

- [ ] **Step 1: Feed the Emitters tab the same session list `_refresh_sessions` already builds**

In `fgcore/gui/main_window.py`'s `_refresh_sessions`, change:

```python
    def _refresh_sessions(self) -> None:
        if not DB_PATH.exists():
            self._logging_panel.set_sessions([])
            self._replay_panel.set_sessions([])
            return
        conn = database.connect(DB_PATH)
        try:
            sessions = database.list_sessions(conn)
        finally:
            conn.close()
        labeled = [(row["id"], f"#{row['id']}  {row['name']}") for row in sessions]
        self._logging_panel.set_sessions(labeled)
        # Same session list feeds Replay's own picker - one query serves
        # both rather than each panel re-fetching the same rows
        # independently.
        self._replay_panel.set_sessions(labeled)
```

to:

```python
    def _refresh_sessions(self) -> None:
        if not DB_PATH.exists():
            self._logging_panel.set_sessions([])
            self._replay_panel.set_sessions([])
            self._emitters_panel.set_available_sessions([])
            return
        conn = database.connect(DB_PATH)
        try:
            sessions = database.list_sessions(conn)
        finally:
            conn.close()
        labeled = [(row["id"], f"#{row['id']}  {row['name']}") for row in sessions]
        self._logging_panel.set_sessions(labeled)
        # Same session list feeds Replay's own picker - one query serves
        # both rather than each panel re-fetching the same rows
        # independently. As of the PDW export feature, the Emitters tab's
        # own "Export PDW list..." row action reuses it too.
        self._replay_panel.set_sessions(labeled)
        self._emitters_panel.set_available_sessions(labeled)
```

- [ ] **Step 2: Connect the new signal and write the handler**

In `fgcore/gui/main_window.py`, add this line right after the existing `self._emitters_panel.chain_log_export_requested.connect(self._on_chain_log_export_requested)` line:

```python
        self._emitters_panel.pdw_export_requested.connect(self._on_pdw_export_requested)
```

Add the handler near `_on_chain_log_export_requested`'s own definition:

```python
    def _on_pdw_export_requested(self, marker_id: int, session_id: int, save_path: str) -> None:
        """Builds and writes a PDW CSV for marker_id from session_id's
        recorded SUT/emitter positions - see docs/superpowers/specs/
        2026-11-12-pdw-export-design.md. Read-only against the log
        database (never writes a telemetry_samples/emitter_samples row),
        same convention as _on_replay_session_load_requested."""
        marker = next((m for m in self._marker_store.load_all() if m.id == marker_id), None)
        if marker is None or marker.transmit_power_dbm is None:
            self.statusBar().showMessage("Can't export: this emitter has no real-RF parameters set.", 8000)
            return
        conn = database.connect(DB_PATH)
        try:
            sut_rows = database.fetch_session_samples(conn, session_id)
            all_emitter_rows = database.fetch_session_emitter_samples(conn, session_id)
        finally:
            conn.close()
        emitter_rows = [row for row in all_emitter_rows if row["marker_id"] == marker_id]
        timeline = build_power_timeline(
            sut_rows, emitter_rows,
            marker.transmit_power_dbm, marker.antenna_gain_dbi, marker.frequency_mhz, marker.system_losses_db,
        )
        pulses = resample_to_pulses(timeline, marker.pri_us)
        if not pulses:
            self.statusBar().showMessage(
                f"Can't export: session #{session_id} has fewer than 2 logged positions for this emitter.", 8000,
            )
            return
        write_pdw_csv(save_path, pulses, marker.frequency_mhz, marker.pulse_width_us)
        self.statusBar().showMessage(f"Exported {len(pulses):,} PDWs to {save_path}", 8000)
```

Add the import, alongside the existing `from fgcore.los.detection import ...` line:

```python
from fgcore.pdw_export import build_power_timeline, resample_to_pulses, write_pdw_csv
```

- [ ] **Step 3: Verify offscreen**

Write `verify_pdw_e2e.py` (repo root, delete after running) - exercises the real `MainWindow` handler against a temp DB with a real logged session.

**Critical: `MainWindow.__init__` hardcodes `self._marker_store = MarkerStore(DB_PATH)` and `self._logger = FlightLogger(str(DB_PATH))` - there is no constructor parameter to redirect either one.** A verify script that constructs a real `MainWindow` and then touches anything that writes through `_marker_store`/`_logger` (placing an emitter, starting a session, logging samples) **writes into the real project database** (`flightgear_logs.sqlite3`) unless `fgcore.gui.main_window.DB_PATH` is reassigned to a temp path *before* construction - a real, previously-undiscovered gotcha that left 141 stray `TEST_*` sessions and one stray marker in this exact project's database across earlier work this session (since cleaned up). Every script below patches `DB_PATH` first and restores it after, every time, no exceptions:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
import time
from pathlib import Path
from PySide6.QtWidgets import QApplication
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.settings_store import AppSettingsStore
import fgcore.gui.main_window as main_window_module
from fgcore.mapping.models import MarkerKind
from fgcore.flightlog import database

app = QApplication(sys.argv)
tmpdb = tempfile.mktemp(suffix=".sqlite3")
real_db_path = main_window_module.DB_PATH
# MUST stay a Path (DB_PATH.exists() is called on it, e.g. by
# _refresh_sessions during __init__) and MUST happen before MainWindow()
# - see this step's own note above.
main_window_module.DB_PATH = Path(tmpdb)
try:
    mw = main_window_module.MainWindow(
        flightgear_launcher=FlightGearLauncher(), settings_store=AppSettingsStore(tmpdb),
    )

    mw._on_emitter_added(
        12.90, 77.60, MarkerKind.EMITTER_STATIC, "E2E Radar", 50.0, 10.0,
        "Fire-control radar", None, None, None,
        {
            "transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0,
            "pulse_width_us": 1.0, "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0,
            "noise_figure_db": 4.0, "system_losses_db": 0.0,
        },
    )
    marker_id = [m for m in mw._marker_store.load_all() if m.name == "E2E Radar"][0].id

    conn = database.connect(tmpdb)
    session_id = database.start_session(conn, "e2e test session", time.time())
    from fgcore.models.telemetry import TelemetrySample
    base_t = time.time()
    samples = []
    for i in range(3):
        s = TelemetrySample(
            sim_time_sec=float(i), latitude_deg=13.0 + i * 0.1, longitude_deg=77.6, altitude_ft=5000.0,
            altitude_agl_ft=5000.0, airspeed_kt=150.0, groundspeed_kt=150.0, vertical_speed_fps=0.0,
            heading_deg=0.0, pitch_deg=0.0, roll_deg=0.0, throttle=0.5, rpm=2000.0, fuel_lbs=500.0, on_ground=False,
        )
        s.received_at = base_t + i
        samples.append(s)
    database.insert_samples(conn, session_id, samples)
    database.insert_emitter_samples(conn, session_id, [
        (base_t + i, marker_id, "emitter_static", "E2E Radar", 12.90, 77.60, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        for i in range(3)
    ])
    conn.close()

    out_path = tempfile.mktemp(suffix=".csv")
    # _on_pdw_export_requested reads the module-level DB_PATH global
    # directly (same pattern as the existing _on_replay_session_load_
    # requested) - this call MUST stay inside the patched block, or it
    # would reconnect to the real database instead of tmpdb.
    mw._on_pdw_export_requested(marker_id, session_id, out_path)
finally:
    main_window_module.DB_PATH = real_db_path  # restore ONLY after every DB_PATH-reading call above has run

import csv
with open(out_path, newline="") as f:
    rows = list(csv.reader(f))
assert rows[0] == ["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)"]
assert len(rows) > 1000, f"expected thousands of PDW rows for a 2s/500us-PRI session, got {len(rows) - 1}"
print(f"wrote {len(rows) - 1} PDW rows")
print("PASS")
```

Run: `python verify_pdw_e2e.py`
Expected: prints a row count in the thousands and `PASS`. Delete the script after it passes.

- [ ] **Step 4: Document in `HOW_TO_USE.md`**

Read the Emitters tab section (search for "Detection %"/"Signal (dBm)" - the dBm-link-budget plan's own addition) and add a new bullet right after it describing: right-click a row with real-RF parameters enabled → "Export PDW list..." → pick a recorded session → pick a save path → writes a CSV importable into Jaitra RF Studio's PDW Studio. Note that row counts in the thousands are expected (real PRI rates), and that the exported power only accounts for free-space path loss by range (no terrain blocking during replay) - a documented limitation, not a bug.

- [ ] **Step 5: Add a `PROGRESS_LOG.md` entry**

Read the file's most recent entry first to get today's real session number (do not guess). Add a new entry above it summarizing: what "UXG" turned out to be (Jaitra RF Studio, a real hardware-control app, not guessed), the one-way-vs-monostatic physics distinction, the coarse-to-fine PRI resampling algorithm, and the new Emitters-tab trigger.

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/main_window.py progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "feat: wire PDW export into MainWindow; document the feature"
```
