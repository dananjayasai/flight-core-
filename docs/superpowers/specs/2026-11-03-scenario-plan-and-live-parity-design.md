# Scenario Plan Window + Live-Mode Parity - Design Spec

## Context

The scenario setup window shipped last session (`docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md`) auto-launches and freezes FlightGear, then lets the user pick Live or Simulation Mode in the same window that already shows the map + drag/drop options tree. The user now wants:

1. The initial window to be a pure mode choice. Live Mode should still drop straight into the fully built app (`MainWindow`), unchanged. Simulation Mode should first open a second, dedicated setup window that asks "basic things" - specifically, how many of each emitter type the scenario will use - before the existing map + tree builder appears.
2. Unlimited fuel should be on by default once connected, not something the user has to remember to toggle.
3. Telemetry and emitter data should be visible in both Live and Simulation Mode. Investigation during brainstorming found this is already true: `MainWindow` builds the "Telemetry" and "Emitters" tabs unconditionally (`main_window.py:1831,1841`); `_app_mode` only gates the map's "Start Scenario Here" context-menu entry and the Scenario menu's "Setup Window..." enablement. This spec treats item 3 as **already satisfied** - no task implements it. The final review should still note it explicitly so the user can confirm live.

## Goals

- Restructure the setup window into three stages: mode choice -> (Simulation only) Scenario Plan form -> map/tree builder. Live Mode bypasses stages 2 and 3 entirely, exactly as today.
- Add a Scenario Plan form: repeatable rows of emitter type x count, using the four real `MarkerKind` emitter kinds (`EMITTER_STATIC`, `EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP` - see `fgcore/mapping/models.py:5-18`). There is no sub-typing (e.g. "SAM" vs "AEW") in the data model, so the form does not invent one.
- Once the plan is confirmed, reveal the existing map/tree builder (unchanged) plus a small checklist showing how many of each planned emitter type have been placed, counting down live as the user places them through the existing drag/click mechanism.
- Make unlimited fuel automatic on connect.

## Non-goals

- No enforcement: Start Scenario works whether or not the checklist reached zero. The checklist is guidance, not validation. (Matches the user's phrasing - "ask basic things" - not "require placing exactly N".)
- No persistence: the plan (counts, remaining) is not saved into `scenario.py`'s JSON schema. It lives only in `ScenarioSetupWindow`'s own runtime state for this app session, like the rest of that window's setup-phase state.
- No change to patterns/waypoints planning - only emitters, matching what was actually asked for.
- No change to the existing map/tree builder's own mechanics (drag, arm, click-to-place, dialogs) - the checklist only observes the signal that already fires when a placement completes.

## Architecture

### Stage 1: mode choice (existing `ScenarioSetupWindow`, trimmed)

`ScenarioSetupWindow` keeps everything it already does (FlightGear auto-launch, telnet-readiness probe, freeze-on-ready, owning the one `MainWindow`/`AutopilotController`/borrowed `MapPanel`) but the body row (map + tree) starts hidden. Only the mode row and status label are visible at first.

- **Live Mode click**: unchanged (`_on_live_mode_clicked` -> unfreeze -> `_open_main_window("live")`). Body visibility is irrelevant on this path since the window closes.
- **Simulation Mode click** (new handler, added alongside the existing `toggled` -> `_update_start_button_enabled` connection, which stays as-is so switching back to Live still disables Start Scenario): if the Scenario Plan has not yet been confirmed this session, open `ScenarioPlanDialog` (new, modal, see below).
  - **Accepted**: store the returned `dict[MarkerKind, int]` as `self._scenario_plan`, set `self._scenario_plan_confirmed = True`, reveal the body row, build/show the checklist label, re-run `_update_start_button_enabled`.
  - **Rejected (Cancel/closed)**: revert the mode selection to Live Mode (`self._live_mode_button.setChecked(True)`) so the window is left in a consistent, unambiguous state; body stays hidden; the user can click Simulation again to retry.
  - If the plan was already confirmed earlier this session (e.g. the user toggled to Live and back, or reopened the window via "Scenario > Setup Window..."), clicking Simulation just re-shows the already-revealed body - the dialog is a one-time-per-session gate, not a repeated prompt.

`_update_start_button_enabled` gains a third condition: `self._scenario_plan_confirmed` (in addition to the existing `_flightgear_settled` and `_simulation_mode_button.isChecked()`). Without this, Start Scenario could otherwise be clicked while the plan dialog is still open or was cancelled.

### Stage 2: `ScenarioPlanDialog` (new file: `fgcore/gui/widgets/scenario_plan_dialog.py`)

A modal `QDialog`. Contents:
- A `QVBoxLayout` of rows, each: a `QComboBox` populated from the four emitter `MarkerKind.display_name` values, and a `QSpinBox` (range 0-20) for count.
- "Add Row" button appends another combo+spinbox row (default count 1).
- "Remove Row" removes the last row (disabled when only one row remains).
- One default row shown on open (first emitter kind, count 1), so an empty dialog isn't the first thing the user sees.
- Standard OK/Cancel buttons (`QDialogButtonBox`).

Public method: `plan(self) -> dict[MarkerKind, int]` - reads all rows, sums counts per kind (two rows with the same kind add together), skips rows with count 0. Called by `ScenarioSetupWindow` only after `exec()` returns `QDialog.Accepted`.

This is a new, small, self-contained widget - it does not touch `ScenarioOptionsTree` or any existing placement mechanism.

### Stage 3: map/tree builder + checklist (existing body, plus one addition)

The existing `_body_row` (borrowed `MapPanel`, which already owns `ScenarioOptionsTree` internally) is unchanged. `ScenarioSetupWindow` adds:
- `self._scenario_plan_label` (a `QLabel`, placed above `_body_row`), e.g.:
  `Scenario Plan: Static Emitter 0/2 placed - Airborne Emitter 1/1 placed`
  Built from `self._scenario_plan` and a parallel `self._scenario_plan_placed: dict[MarkerKind, int]` (all zero initially). Kinds with a planned count of 0 are omitted from the label. An empty plan (user clicked OK with every row at 0, or removed all rows before, which is impossible since Remove Row is disabled at one row - still handle the empty-dict case) shows "Scenario Plan: (none planned)".
- `self._map_panel.emitter_added_requested.connect(self._on_emitter_placed_for_plan)` - this is the existing signal `MapPanel` already emits once an emitter placement actually completes (after any naming/parameter dialog, not on cancel - see `map_panel.py:84` and its emit site). Its third positional argument is the placed `MarkerKind`. The handler increments `self._scenario_plan_placed[kind]` (creating the key at 0 first if the kind wasn't planned at all - an unplanned placement still counts, it just means the label will show e.g. "Ship Emitter 1/0 placed", which is informational, not an error) and refreshes the label text. This connection is additive - `MainWindow`'s own handler for the same signal (`_on_emitter_added`) is untouched and keeps doing exactly what it does today.

No other part of the builder stage changes. The implementation plan must confirm, by reading the current `_on_emitter_context`/`emitter_added_requested` emit path in `map_view.py`/`map_panel.py`, that the signal truly fires once per completed placement (not per drag, not on cancel) before wiring the decrement - the design assumes this based on the signal's existing docstring but the plan-writing read should verify it against the real code, the same way last session's spec flagged its own open questions.

### Unlimited fuel, always on

`MainWindow._on_autopilot_connected` (`main_window.py:2662`) already resyncs airborne emitters, replay ghosts, and the active Fly-To target once a connection comes up - each with a comment explaining why resync-on-connect, not just resync-on-change, is necessary. Unlimited fuel joins that list:

```python
self._autopilot.set_unlimited_fuel(True)
self._environment_panel.set_unlimited_fuel_checked(True)
```

placed at the top of `_on_autopilot_connected`, before the existing resync blocks. `set_unlimited_fuel` already sends `"1"`/`"0"` correctly (fixed last session); `set_unlimited_fuel_checked` already exists and just updates the checkbox display without re-emitting `toggled` (it blocks signals - `environment_panel.py:249-252`). The user can still manually uncheck it later via the existing checkbox/signal path; this only changes the default-on-connect behavior, it does not remove manual control.

## Error handling

- Scenario Plan dialog Cancel: handled above (revert to Live Mode, body stays hidden).
- Reopening the setup window (`MainWindow._on_reopen_setup_window` -> `ScenarioSetupWindow.reclaim_map_panel_into_setup_window`) after a plan was already confirmed: body and checklist are already visible/populated from this session's state and need no special handling - this is the same "same instance, same state" principle the window already relies on for the map/tree contents.
- An emitter placed of a kind that was never planned (or beyond the planned count): purely informational in the label, never blocks or warns.

## Testing approach

No automated test suite in this project - verification is real, throwaway Python scripts (assert + pass marker, deleted after use), matching the existing plans in `docs/superpowers/plans/`. For this feature:
- `ScenarioPlanDialog.plan()` tested headless (`QT_QPA_PLATFORM=offscreen`): add rows, set counts, confirm the returned dict sums same-kind rows and omits zero-count rows.
- `ScenarioSetupWindow`'s stage transitions (body hidden at construction; Simulation click with no prior plan opens the dialog; Accepted reveals body and sets the label; Cancelled reverts to Live Mode and keeps body hidden) tested the same way last session's `ScenarioOptionsTree`/`ScenarioSetupWindow` tests were - by monkeypatching `FlightGearLauncher.launch` so no real `fgfs.exe` is spawned.
- The checklist decrement: simulate `emitter_added_requested.emit(...)` directly and assert the label text updates and `self._scenario_plan_placed` increments.
- `_on_autopilot_connected`'s new unlimited-fuel calls: covered by whatever throwaway script already exercises that method's resync behavior (extend it, matching the style of the existing airborne-emitter/replay/route assertions there), plus a read-back assertion that `set_unlimited_fuel_checked` was called with `True`.
- The final whole-branch review must trace the full stage sequence (mode choice -> plan dialog -> builder -> Start Scenario) the same way last session's review traced auto-launch -> freeze -> Start Scenario -> reposition -> unfreeze, since stage transitions are exactly the kind of thing individual task tests stub out.

## Reuse (binding - the plan must not rebuild any of this)

- `ScenarioSetupWindow`'s existing auto-launch/readiness-probe/freeze machinery, borrowed-`MapPanel` mechanism, and single-`MainWindow`/single-`AutopilotController` ownership - untouched.
- `MapPanel`'s existing `ScenarioOptionsTree` + `MapView` drag/arm/click-to-place pipeline, and its existing `emitter_added_requested` signal - only a new listener is added, nothing about how placement works changes.
- `MarkerKind` and its `display_name` property, used as-is for the dialog's combo box and the checklist label - no new enum, no new emitter taxonomy.
- `EnvironmentPanel.set_unlimited_fuel_checked` and `AutopilotController.set_unlimited_fuel` - both already exist and already handle the bool-vs-string serialization correctly; only a new call site is added.
- `MainWindow._on_autopilot_connected`'s existing resync-on-connect pattern - the new unlimited-fuel calls follow the same placement/style as the emitter/replay/route resync already there, no new mechanism invented.

## Open questions for the implementation plan to resolve

1. Confirm by reading current code that `MapPanel.emitter_added_requested` fires exactly once per completed placement (not per drag-hover, not on a cancelled naming dialog) for all four emitter kinds, including `EMITTER_AIRBORNE` (which may involve an extra speed/altitude dialog) - the checklist decrement depends on this.
2. Confirm nothing else currently reads `self._simulation_mode_button.toggled` directly (grep before changing its connection to a `clicked`-based handler) so the retargeted wiring doesn't silently drop an existing effect.
3. Confirm `_body_row`'s hide/show (`QWidget.setVisible` on the `MapPanel`, or hiding `_body_row`'s container) doesn't fight with `reclaim_map_panel_into_setup_window`/`_reclaim_map_panel_into_main_window`'s existing reparenting - the body must still be the thing that gets reparented on hand-off regardless of its visibility at the time.
