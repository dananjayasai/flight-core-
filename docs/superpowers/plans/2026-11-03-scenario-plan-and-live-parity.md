# Scenario Plan Window + Live-Mode Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a one-time "Scenario Plan" form (how many of each emitter type) between picking Simulation Mode and the existing map/tree builder, keep Live Mode's existing straight-into-`MainWindow` behavior untouched, make unlimited fuel default to on once connected, and confirm (no code) that telemetry/emitter data is already visible in both modes.

**Architecture:** `ScenarioSetupWindow`'s body (the borrowed `MapPanel`) starts hidden. Clicking Simulation Mode opens a new modal `ScenarioPlanDialog`; accepting it stores a `dict[MarkerKind, int]` plan, reveals the body, and shows a checklist label that counts down as `MapPanel.emitter_added_requested` fires (the existing, single choke-point signal every emitter-placement path already funnels through). Cancelling reverts to Live Mode. `MainWindow._on_autopilot_connected` gains two calls to make unlimited fuel the default on every connect, following the exact pattern its existing airborne-emitter/replay/route resync-on-connect code already uses.

**Tech Stack:** Python, PySide6 (Qt), no automated test framework - verification is real, throwaway `QT_QPA_PLATFORM=offscreen` Python scripts (assert + `print("PASS")`, deleted after use), matching every other plan in `docs/superpowers/plans/`.

**Spec:** docs/superpowers/specs/2026-11-03-scenario-plan-and-live-parity-design.md

## Global Constraints

- The Scenario Plan is never persisted into `scenario.py`'s JSON schema - it lives only in `ScenarioSetupWindow`'s own runtime attributes for this app session.
- The checklist is informational only - Start Scenario is gated on the plan being *confirmed* (the dialog was accepted), never on the counts being *fully placed*.
- Only the four real `MarkerKind` emitter kinds are used (`EMITTER_STATIC`, `EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP` - `fgcore/mapping/models.py:5-18`). No new emitter taxonomy, no sub-typing.
- Confirmed by reading the current code (resolving the spec's three open questions) before writing this plan:
  1. `MapPanel._on_emitter_context` (`map_panel.py:354-362`) is the single place `emitter_added_requested` is emitted, and only after its `AddEmitterDialog` returns `QDialog.Accepted` - never on cancel, never per drag-hover. Every placement path (right-click "Add Emitter", drag from the tree, arm-then-click) reaches it through `MapView._request_marker_kind_placement` emitting the same `emitter_context_requested` signal (`map_view.py:1205,1296`), for all four emitter kinds uniformly (one dialog, parameterized only by `kind.display_name`). The checklist decrement in Task 2 can rely on this.
  2. `self._simulation_mode_button`/`self._live_mode_button` are read or connected only inside `fgcore/gui/widgets/scenario_setup_window.py` itself (confirmed via project-wide grep) - adding a second connection to `_simulation_mode_button` in Task 2 is safe.
  3. `_body_row` is a `QHBoxLayout` holding exactly one widget, `self._map_panel`. Hiding/showing it is done with `self._map_panel.setVisible(...)`, a widget-level call independent of `reclaim_map_panel_into_setup_window`/`_reclaim_map_panel_into_main_window`'s `removeWidget`/`addWidget` reparenting - the two mechanisms don't interact, so Task 2 can toggle visibility freely.
- Reuse, not rebuild: `MarkerKind.display_name`, `AutopilotController.set_unlimited_fuel`, `EnvironmentPanel.set_unlimited_fuel_checked`, the existing drag/arm/click-to-place pipeline, and `MainWindow._on_autopilot_connected`'s existing resync-on-connect pattern. None of these are modified in a way that changes their existing behavior for existing callers.

---

### Task 1: `ScenarioPlanDialog` widget

**Files:**
- Create: `fgcore/gui/widgets/scenario_plan_dialog.py`

**Interfaces:**
- Produces: `ScenarioPlanDialog(QDialog)` with `__init__(self, parent=None)` and `.plan(self) -> dict[MarkerKind, int]`. Later tasks construct it as `ScenarioPlanDialog(self)`, call `.exec()` (inherited from `QDialog`, returns `QDialog.Accepted`/`QDialog.Rejected`), and on acceptance call `.plan()`.

- [ ] **Step 1: Write the widget**

```python
"""ScenarioPlanDialog - shown once, right after picking Simulation Mode in
ScenarioSetupWindow, before the map/tree builder is revealed. Asks "how
many of each emitter type will this scenario use" as a quick planning aid
(see docs/superpowers/specs/2026-11-03-scenario-plan-and-live-parity-
design.md). This is not validation: ScenarioSetupWindow never blocks Start
Scenario on the counts entered here, it only shows them as a checklist
while the user places emitters through the existing drag/click mechanism.
Uses the four real emitter MarkerKind values (fgcore/mapping/models.py) -
there is no sub-typing (e.g. "SAM" vs "AEW") in the data model, so this
dialog doesn't invent one.
"""

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from fgcore.mapping.models import MarkerKind

# The four emitter kinds a scenario can plan for, in the same order
# MarkerKind.display_name lists them in models.py - kept as an explicit
# tuple (not a comprehension over MarkerKind) so the combo box's order
# never silently changes if non-emitter kinds are ever added to the enum.
EMITTER_KINDS = (
    MarkerKind.EMITTER_STATIC,
    MarkerKind.EMITTER_AIRBORNE,
    MarkerKind.EMITTER_MARINE,
    MarkerKind.EMITTER_SHIP,
)


class ScenarioPlanDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Scenario Plan")

        self._rows: list[tuple[QComboBox, QSpinBox]] = []
        self._rows_layout = QVBoxLayout()

        add_row_button = QPushButton("Add Row")
        add_row_button.clicked.connect(self._add_row)
        self._remove_row_button = QPushButton("Remove Row")
        self._remove_row_button.clicked.connect(self._remove_row)

        row_buttons = QHBoxLayout()
        row_buttons.addWidget(add_row_button)
        row_buttons.addWidget(self._remove_row_button)
        row_buttons.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("How many of each emitter type will this scenario use?"))
        layout.addLayout(self._rows_layout)
        layout.addLayout(row_buttons)
        layout.addWidget(buttons)

        # One default row so the dialog never opens empty.
        self._add_row()

    def _add_row(self) -> None:
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        kind_combo = QComboBox()
        for kind in EMITTER_KINDS:
            kind_combo.addItem(kind.display_name, kind)
        count_spin = QSpinBox()
        count_spin.setRange(0, 20)
        count_spin.setValue(1)
        row_layout.addWidget(kind_combo)
        row_layout.addWidget(count_spin)
        self._rows_layout.addWidget(row_widget)
        self._rows.append((kind_combo, count_spin))
        self._update_remove_row_enabled()

    def _remove_row(self) -> None:
        if len(self._rows) <= 1:
            return
        kind_combo, _count_spin = self._rows.pop()
        row_widget = kind_combo.parentWidget()
        self._rows_layout.removeWidget(row_widget)
        row_widget.deleteLater()
        self._update_remove_row_enabled()

    def _update_remove_row_enabled(self) -> None:
        self._remove_row_button.setEnabled(len(self._rows) > 1)

    def plan(self) -> dict[MarkerKind, int]:
        """Sums counts per kind across all rows (two rows with the same
        kind add together) and omits any kind left at a count of 0."""
        totals: dict[MarkerKind, int] = {}
        for kind_combo, count_spin in self._rows:
            kind = kind_combo.currentData()
            count = count_spin.value()
            if count <= 0:
                continue
            totals[kind] = totals.get(kind, 0) + count
        return totals
```

- [ ] **Step 2: Write a throwaway verification script**

Create `scenario_plan_dialog_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets.scenario_plan_dialog import ScenarioPlanDialog
from fgcore.mapping.models import MarkerKind

app = QApplication.instance() or QApplication([])

dialog = ScenarioPlanDialog()
assert dialog.plan() == {MarkerKind.EMITTER_STATIC: 1}, dialog.plan()

dialog._add_row()
kind_combo, count_spin = dialog._rows[1]
kind_combo.setCurrentIndex(1)  # Airborne Emitter
count_spin.setValue(3)
assert dialog.plan() == {MarkerKind.EMITTER_STATIC: 1, MarkerKind.EMITTER_AIRBORNE: 3}, dialog.plan()

dialog._add_row()
kind_combo2, count_spin2 = dialog._rows[2]
kind_combo2.setCurrentIndex(0)  # Static Emitter again - should sum, not overwrite
count_spin2.setValue(2)
assert dialog.plan() == {MarkerKind.EMITTER_STATIC: 3, MarkerKind.EMITTER_AIRBORNE: 3}, dialog.plan()

dialog._rows[2][1].setValue(0)  # zero count is omitted
assert dialog.plan() == {MarkerKind.EMITTER_STATIC: 1, MarkerKind.EMITTER_AIRBORNE: 3}, dialog.plan()

while len(dialog._rows) > 1:
    dialog._remove_row()
assert not dialog._remove_row_button.isEnabled()
dialog._remove_row()  # no-op at one row
assert len(dialog._rows) == 1

print("PASS")
```

- [ ] **Step 3: Run it**

Run: `python scenario_plan_dialog_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 4: Delete the throwaway script**

```bash
rm scenario_plan_dialog_test.py
```

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/scenario_plan_dialog.py
git commit -m "feat: add ScenarioPlanDialog for upfront emitter-count planning"
```

---

### Task 2: Restructure `ScenarioSetupWindow` into mode-choice -> plan -> builder

**Files:**
- Modify: `fgcore/gui/widgets/scenario_setup_window.py`

**Interfaces:**
- Consumes: `ScenarioPlanDialog` (Task 1) - `ScenarioPlanDialog(self)`, `.exec()`, `.plan() -> dict[MarkerKind, int]`. `MarkerKind.display_name` (`fgcore/mapping/models.py`). `MapPanel.emitter_added_requested` signal, already declared as `Signal(float, float, object, str, object, float, object, object)` (`map_panel.py:84`) - the third positional value is the `MarkerKind` of the emitter that was just placed.
- Produces: `ScenarioSetupWindow._scenario_plan: dict[MarkerKind, int]`, `._scenario_plan_placed: dict[MarkerKind, int]`, `._scenario_plan_confirmed: bool` - no other task reads these, they exist for this window's own logic and its test.

- [ ] **Step 1: Add the new imports**

In `fgcore/gui/widgets/scenario_setup_window.py`, change:

```python
from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget,
)
```

to:

```python
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget,
)
```

and add, alongside the other `fgcore` imports near the top of the file:

```python
from fgcore.gui.widgets.scenario_plan_dialog import ScenarioPlanDialog
from fgcore.mapping.models import MarkerKind
```

- [ ] **Step 2: Add the Scenario Plan state and label in `__init__`**

Immediately after the line `self._body_row = QHBoxLayout()` (and before the `self._map_panel_borrowed = False` line right after it), add:

```python
        # Scenario Plan state - see this module's "Scenario Plan" section
        # below and docs/superpowers/specs/2026-11-03-scenario-plan-and-
        # live-parity-design.md. Never persisted to scenario.py's JSON -
        # this is a session-only planning aid, same lifetime as the rest
        # of this window's setup-phase state.
        self._scenario_plan: dict[MarkerKind, int] = {}
        self._scenario_plan_placed: dict[MarkerKind, int] = {}
        self._scenario_plan_confirmed = False
        self._scenario_plan_label = QLabel("")
        self._scenario_plan_label.setVisible(False)
```

Then find where `central`/`layout` is built (the block starting `central = QWidget()`), and change:

```python
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(mode_row)
        layout.addLayout(self._body_row, stretch=1)
        layout.addWidget(self._status_label)
        layout.addWidget(self._start_button)
```

to:

```python
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(mode_row)
        layout.addWidget(self._scenario_plan_label)
        layout.addLayout(self._body_row, stretch=1)
        layout.addWidget(self._status_label)
        layout.addWidget(self._start_button)
```

- [ ] **Step 3: Hide the builder body by default and wire the new Simulation-click handler**

Find:

```python
        self.reclaim_map_panel_into_setup_window()
```

and add immediately after it:

```python
        # The map/tree builder only appears once Simulation Mode's
        # Scenario Plan dialog has been accepted (see
        # _on_simulation_mode_clicked) - Live Mode never needs it, and
        # Simulation Mode shouldn't show it before the plan question is
        # answered. reclaim_map_panel_into_setup_window above still runs
        # unconditionally at startup: it's what makes self._map_panel a
        # child of this window at all, regardless of whether it's shown.
        self._map_panel.setVisible(False)
```

Then find:

```python
        self._live_mode_button.clicked.connect(self._on_live_mode_clicked)
        # toggled (not clicked) so the Start button follows the checked
        # mode however it changes - see _update_start_button_enabled.
        self._simulation_mode_button.toggled.connect(self._update_start_button_enabled)
```

and change it to:

```python
        self._live_mode_button.clicked.connect(self._on_live_mode_clicked)
        # toggled (not clicked) so the Start button follows the checked
        # mode however it changes - see _update_start_button_enabled.
        self._simulation_mode_button.toggled.connect(self._update_start_button_enabled)
        # clicked (in addition to the toggled connection above) - opens
        # the Scenario Plan dialog the first time Simulation Mode is
        # picked. See _on_simulation_mode_clicked.
        self._simulation_mode_button.clicked.connect(self._on_simulation_mode_clicked)
        self._map_panel.emitter_added_requested.connect(self._on_emitter_placed_for_plan)
```

- [ ] **Step 4: Add the new methods**

Add these methods to the class, placed right after `_update_start_button_enabled` (which Step 5 below also edits):

```python
    def _on_simulation_mode_clicked(self) -> None:
        """Simulation Mode's click handler. Asks for a Scenario Plan once
        per session: if one was already confirmed (this click, or an
        earlier one before the user switched back to Live Mode and
        returned here), the builder is already visible and there's
        nothing more to ask."""
        if self._scenario_plan_confirmed:
            return
        dialog = ScenarioPlanDialog(self)
        if dialog.exec() != QDialog.Accepted:
            # Leaves the window in an unambiguous state rather than
            # "Simulation Mode selected, builder still hidden".
            self._live_mode_button.setChecked(True)
            return
        self._scenario_plan = dialog.plan()
        self._scenario_plan_confirmed = True
        self._refresh_scenario_plan_label()
        self._scenario_plan_label.setVisible(True)
        self._map_panel.setVisible(True)
        self._update_start_button_enabled()

    def _on_emitter_placed_for_plan(
        self, lat, lon, kind, name, range_km, mast_height_agl_m, radar_preset_id, eoir_sensor_preset_id,
    ) -> None:
        """MapPanel.emitter_added_requested fires once per completed
        placement - map_panel.py's _on_emitter_context only emits it
        after its AddEmitterDialog is accepted - for every placement
        path (right-click, drag from the tree, arm-then-click), since
        all of them funnel through MapView._request_marker_kind_
        placement's single emitter_context_requested signal. This is
        purely an informational counter: an emitter placed beyond, or
        outside, the plan is never blocked, just reflected in the label."""
        self._scenario_plan_placed[kind] = self._scenario_plan_placed.get(kind, 0) + 1
        self._refresh_scenario_plan_label()

    def _refresh_scenario_plan_label(self) -> None:
        if not self._scenario_plan:
            self._scenario_plan_label.setText("Scenario Plan: (none planned)")
            return
        parts = [
            f"{kind.display_name} {self._scenario_plan_placed.get(kind, 0)}/{count} placed"
            for kind, count in self._scenario_plan.items()
        ]
        self._scenario_plan_label.setText("Scenario Plan: " + " · ".join(parts))
```

- [ ] **Step 5: Gate Start Scenario on plan confirmation too**

Change:

```python
    def _update_start_button_enabled(self, *_args) -> None:
        """Start Scenario is enabled only when Simulation Mode is the
        checked mode AND the FlightGear readiness question is settled.
        Before, it was enabled by readiness alone, and clicking it with
        the default Live Mode still checked silently entered Simulation
        Mode. "Settled" includes "FlightGear won't be available" (not
        configured, didn't start, gave up): the spec lets the user build
        and start a scenario without FlightGear. Only the still-waiting
        state keeps it disabled, so a click can't race the freeze."""
        self._start_button.setEnabled(self._flightgear_settled and self._simulation_mode_button.isChecked())
```

to:

```python
    def _update_start_button_enabled(self, *_args) -> None:
        """Start Scenario is enabled only when Simulation Mode is the
        checked mode, the FlightGear readiness question is settled, AND
        a Scenario Plan has been confirmed (see _on_simulation_mode_
        clicked) - without the third condition, Start Scenario could be
        clicked while the plan dialog is still open or was cancelled,
        since the dialog is modal but this method can still be invoked
        by the toggled signal while it's up. "Settled" includes
        "FlightGear won't be available" (not configured, didn't start,
        gave up): the spec lets the user build and start a scenario
        without FlightGear. Only the still-waiting state keeps it
        disabled, so a click can't race the freeze."""
        self._start_button.setEnabled(
            self._flightgear_settled
            and self._simulation_mode_button.isChecked()
            and self._scenario_plan_confirmed
        )
```

- [ ] **Step 6: Write a throwaway verification script**

Create `scenario_setup_window_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog

from fgcore.gui.widgets.scenario_setup_window import ScenarioSetupWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.mapping.models import MarkerKind

app = QApplication.instance() or QApplication([])

with patch.object(FlightGearLauncher, "launch", lambda self, *a, **k: None):
    window = ScenarioSetupWindow()

    assert not window._map_panel.isVisible()
    assert not window._scenario_plan_confirmed

    with patch(
        "fgcore.gui.widgets.scenario_setup_window.ScenarioPlanDialog.exec",
        return_value=QDialog.Rejected,
    ):
        window._simulation_mode_button.setChecked(True)
        window._on_simulation_mode_clicked()
    assert window._live_mode_button.isChecked()
    assert not window._map_panel.isVisible()
    assert not window._scenario_plan_confirmed

    with patch(
        "fgcore.gui.widgets.scenario_setup_window.ScenarioPlanDialog.exec",
        return_value=QDialog.Accepted,
    ), patch(
        "fgcore.gui.widgets.scenario_setup_window.ScenarioPlanDialog.plan",
        return_value={MarkerKind.EMITTER_STATIC: 2},
    ):
        window._simulation_mode_button.setChecked(True)
        window._on_simulation_mode_clicked()
    assert window._scenario_plan_confirmed
    assert window._map_panel.isVisible()
    assert window._scenario_plan_label.isVisible()
    assert window._scenario_plan_label.text() == "Scenario Plan: Static Emitter 0/2 placed", window._scenario_plan_label.text()

    window._on_emitter_placed_for_plan(1.0, 2.0, MarkerKind.EMITTER_STATIC, "E1", None, 10.0, None, None)
    assert window._scenario_plan_label.text() == "Scenario Plan: Static Emitter 1/2 placed", window._scenario_plan_label.text()

    window._on_emitter_placed_for_plan(1.0, 2.0, MarkerKind.EMITTER_SHIP, "E2", None, 10.0, None, None)
    assert "Ship Emitter 1/0 placed" in window._scenario_plan_label.text(), window._scenario_plan_label.text()

    window._flightgear_settled = True
    window._update_start_button_enabled()
    assert window._start_button.isEnabled()

    window.cancel_flightgear_readiness_wait()
    window._main_window.close()
    window.close()

print("PASS")
```

- [ ] **Step 7: Run it**

Run: `python scenario_setup_window_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 8: Delete the throwaway script**

```bash
rm scenario_setup_window_test.py
```

- [ ] **Step 9: Commit**

```bash
git add fgcore/gui/widgets/scenario_setup_window.py
git commit -m "feat: gate the scenario builder on a one-time Scenario Plan dialog"
```

---

### Task 3: Unlimited fuel default on connect

**Files:**
- Modify: `fgcore/gui/main_window.py:2662` (start of `_on_autopilot_connected`)

**Interfaces:**
- Consumes: `AutopilotController.set_unlimited_fuel(self, enabled: bool) -> None` (`fgcore/autopilot/controller.py:738`, already sends `"1"`/`"0"`), `EnvironmentPanel.set_unlimited_fuel_checked(self, checked: bool) -> None` (`fgcore/gui/widgets/environment_panel.py:249`, already blocks signals so this doesn't re-trigger `unlimited_fuel_toggled`).

- [ ] **Step 1: Add the two calls**

In `fgcore/gui/main_window.py`, change:

```python
    def _on_autopilot_connected(self) -> None:
        self.statusBar().showMessage("Autopilot telnet connected", 5000)
        self._ap_poll_timer.start()
        # Airborne emitters registered (or moved) while disconnected must
```

to:

```python
    def _on_autopilot_connected(self) -> None:
        self.statusBar().showMessage("Autopilot telnet connected", 5000)
        self._ap_poll_timer.start()
        # Unlimited fuel is the app's default from here on, resent on
        # every connect (not only when the checkbox is toggled) for the
        # same reason the airborne-emitter/replay/route resync just below
        # runs on every connect: a toggle made while disconnected, or
        # FlightGear's own fuel state after a relaunch, must not silently
        # diverge from what the checkbox shows. The user can still
        # uncheck it manually afterwards - this only changes the
        # default, not the existing manual control.
        self._autopilot.set_unlimited_fuel(True)
        self._environment_panel.set_unlimited_fuel_checked(True)
        # Airborne emitters registered (or moved) while disconnected must
```

- [ ] **Step 2: Write a throwaway verification script**

Create `unlimited_fuel_default_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QApplication

from fgcore.gui.main_window import MainWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher

app = QApplication.instance() or QApplication([])

with patch.object(FlightGearLauncher, "launch", lambda self, *a, **k: None):
    window = MainWindow()
    window._autopilot = MagicMock()
    window._environment_panel.set_unlimited_fuel_checked(False)
    assert not window._environment_panel._unlimited_fuel_check.isChecked()

    window._on_autopilot_connected()

    window._autopilot.set_unlimited_fuel.assert_called_once_with(True)
    assert window._environment_panel._unlimited_fuel_check.isChecked()

    window.close()

print("PASS")
```

- [ ] **Step 3: Run it**

Run: `python unlimited_fuel_default_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 4: Delete the throwaway script**

```bash
rm unlimited_fuel_default_test.py
```

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: default unlimited fuel to on once connected"
```

---

## Final whole-branch review notes (for the reviewer, not a task)

- Trace the full new sequence end to end: app launch -> mode-choice window (body hidden) -> Simulation Mode click -> `ScenarioPlanDialog` -> Accept -> body + checklist revealed -> place emitters (checklist counts down) -> Start Scenario (gated on plan confirmation, not on counts reaching zero) -> `MainWindow` opens. Also trace Cancel (reverts to Live, body stays hidden, can retry) and Live Mode (completely bypasses the dialog and body, exactly as before this plan).
- Confirm the telemetry/Emitters tabs are visible in `MainWindow` regardless of `_app_mode` (no task in this plan touches this - it was already true, see Global Constraints context in the spec). Note this explicitly in the final report so the user can confirm it live rather than treat it as new work.
- Confirm reopening the setup window later ("Scenario > Setup Window...") after a plan was already confirmed shows the already-revealed body/checklist with no re-prompt, and that unlimited fuel being re-sent on every connect doesn't fight with a user who manually unchecked it earlier in the *same* connected session (it should only be forced back on at connect time, never outside of a connect event - confirm `set_unlimited_fuel(True)` only appears in `_on_autopilot_connected`, not anywhere else newly added).
