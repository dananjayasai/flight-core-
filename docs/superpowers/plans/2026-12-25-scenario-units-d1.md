# Scenario units (group D1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Per-scenario display units (distance, altitude, speed, position) applied everywhere a person reads or types a number, with stored values unchanged.

**Architecture:** `fgcore/units.py` (pure) holds the units, conversions and `fmt()`; `fgcore/gui/unit_widgets.py` holds `UNITS_NOTIFIER`, `UnitSpin` and `unit_label()`. Forms swap spin boxes for `UnitSpin` (stored value in, stored value out), readouts call `fmt()`. The scenario stores a `units` block (schema 9); MainWindow pushes it into `units.set_current()` whenever its scenario info changes.

**Tech Stack:** Python 3.14, PySide6. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-25-scenario-settings-design.md` (sections 3, 7, 8, 9 - D1 only).

## Global Constraints

- Offline only; nothing downloaded; no new dependencies.
- Stored values and their units never change: distance km, flight altitude ft, ground height m, speed kt, positions degrees.
- Defaults reproduce today's screen: km, "Feet in the air, metres on the ground", kt, decimal degrees.
- Quantities: distance (km/nmi/mi), altitude (ft or m), height (m or ft), climb (ft/min or m/s), short (m or ft), speed (kt/km/h/m/s/mph), position (decimal/dms/mgrs).
- 1 nmi = 1.852 km, 1 mi = 1.609344 km, 1 ft = 0.3048 m, 1 kt = 1.852 km/h = 0.514444 m/s = 1.150779 mph, 1 ft/min = 0.00508 m/s.
- Not switched: dB, dBm, dBi, MHz/GHz, µs, degrees of angle, m² RCS, time; PDW CSV, flight-log/Excel exports and the FlightGear property tree keep fixed units.
- A units switch never changes a stored number (UnitSpin keeps its exact stored value until the user edits it).
- Comments say what the code does and how. Tests build MainWindow only with a temporary db_path. Plain `python`.
- Scenario schema 9; files 1-8 still open.

---

### Task 1: Units core, storage and the Units page

**Files:**
- Create: `fgcore/units.py`, `fgcore/gui/unit_widgets.py`, `tests/check_units.py`
- Modify: `fgcore/mapping/scenario_info.py` (field `units`), `fgcore/mapping/scenario.py` (schema 9, validate meta `units`), `fgcore/gui/widgets/scenario_property_pages.py` (Basic > Units page), `fgcore/gui/main_window.py` (`_scenario_info` property pushes units), `tests/check_property_pages.py` (page list, schema), `tests/check_object_graphics.py` if it pins the schema

**Interfaces:**
- Produces (`fgcore.units`): `Units(distance="km", altitude="mixed", speed="kt", position="decimal")` frozen dataclass with `to_dict()` / `from_dict(d)`; `DEFAULT_UNITS`; `CHOICES: dict[str, tuple[str, ...]]`; `units_errors(d) -> dict[str, str]`; `unit_of(quantity, units=None) -> str`; `convert(value, from_unit, to_unit) -> float`; `to_display(value, quantity, stored_in, units=None)`; `from_display(value, quantity, stored_in, units=None)`; `decimals(unit) -> int`; `fmt(value, quantity, stored_in, units=None, decimals=None) -> str`; `current() -> Units`; `set_current(units: Units) -> None`.
- Produces (`fgcore.gui.unit_widgets`): `UNITS_NOTIFIER.changed(object)`; `apply_units(units)` (set_current + emit); `UnitSpin(quantity, stored_in, minimum, maximum, decimals=None, parent=None)` with `value_stored() -> float`, `set_value_stored(v)`, signal `stored_changed(float)`; `unit_label(text, quantity) -> QLabel` (text without unit; appends " (unit)" and follows changes); `UnitsBox(QWidget)` with `value() -> dict | None`, `set_value(dict | None)`, signal `changed`.

- [ ] **Step 1: Write the failing test** `tests/check_units.py` (sections 1-4 now; later tasks append):

```python
"""Check: scenario display units (group D1, spec section 3).
1. Conversions both ways for every unit pair; fmt and decimals.
2. units_errors and Units.from_dict / to_dict.
3. UnitSpin keeps its exact stored value across unit switches.
4. Units page saves and reloads; schema 9 round trip; schema 8 opens with defaults.
Prints UNITS_OK."""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
app = QApplication([])
from fgcore import units as u
from fgcore.gui.unit_widgets import UnitSpin, apply_units, UnitsBox

# 1. conversions
pairs = [("km", "nmi", 1.852, 1.0), ("km", "mi", 1.609344, 1.0), ("m", "ft", 0.3048, 1.0),
         ("kt", "km/h", 1.0, 1.852), ("kt", "m/s", 1.0, 0.514444), ("kt", "mph", 1.0, 1.150779),
         ("ft/min", "m/s", 1.0, 0.00508)]
for a, b, va, vb in pairs:
    assert abs(u.convert(va, a, b) - vb) < 1e-6, (a, b)
    assert abs(u.convert(vb, b, a) - va) < 1e-6, (b, a)
    assert abs(u.convert(u.convert(123.456, a, b), b, a) - 123.456) < 1e-9
nm = u.Units(distance="nmi", altitude="metres", speed="km/h")
assert u.unit_of("distance", nm) == "nmi" and u.unit_of("altitude", nm) == "m" and u.unit_of("height", nm) == "m"
assert u.unit_of("climb", nm) == "m/s" and u.unit_of("short", nm) == "ft"
assert u.unit_of("altitude") == "ft" and u.unit_of("height") == "m" and u.unit_of("short") == "m"   # defaults
assert u.unit_of("height", u.Units(altitude="feet")) == "ft"
assert u.fmt(1.852, "distance", "km", nm) == "1.00 nmi"
assert u.fmt(1000.0, "altitude", "ft", nm) == "305 m"
assert u.fmt(100.0, "speed", "kt") == "100 kt"
assert u.fmt(None, "speed", "kt") == "--"
# 2. validation
assert u.units_errors(None) == {} and u.units_errors({"distance": "nmi"}) == {}
assert "distance" in u.units_errors({"distance": "furlong"})
assert "units" in u.units_errors("km")
assert u.Units.from_dict({"distance": "mi", "bogus": 1}) == u.Units(distance="mi")
assert u.Units.from_dict(None) == u.DEFAULT_UNITS and u.Units.from_dict({"speed": "warp"}) == u.DEFAULT_UNITS
assert u.Units.from_dict(nm.to_dict()) == nm
# 3. UnitSpin keeps the exact stored value
spin = UnitSpin("distance", "km", 0.1, 2000.0)
spin.set_value_stored(12.3456789)
apply_units(nm)
assert spin.suffix() == " nmi" and abs(spin.value() - 12.3456789 / 1.852) < 0.01
apply_units(u.DEFAULT_UNITS)
assert spin.value_stored() == 12.3456789 and spin.suffix() == " km"
apply_units(nm)
spin.setValue(10.0)                      # a user edit in nmi
assert abs(spin.value_stored() - 18.52) < 1e-9
apply_units(u.DEFAULT_UNITS)
# 4. Units page box
box = UnitsBox()
box.set_value(None)
assert box.value() is None                # defaults stay "never set"
box.set_value({"distance": "nmi", "altitude": "metres", "speed": "km/h", "position": "dms"})
assert box.value() == {"distance": "nmi", "altitude": "metres", "speed": "km/h", "position": "dms"}
from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_to_meta, scenario_info_from_dict
from fgcore.mapping import scenario
assert scenario.SCHEMA_VERSION == 9 and 8 in scenario.SUPPORTED_SCHEMA_VERSIONS
print("UNITS_OK")
```

(Adjust the two scenario_info helper names to the module's real ones when writing the test - read `fgcore/mapping/scenario_info.py` first; add a full save/load round trip through `scenario.py`'s writer and loader with `units={"distance": "nmi"}` and a schema-8 dict without `units`.)

- [ ] **Step 2: Run it, expect `ModuleNotFoundError: fgcore.units`.** `python tests/check_units.py`

- [ ] **Step 3: Implement `fgcore/units.py`:**

```python
"""Display units for one scenario (group D spec section 3)... (module docstring: what each quantity is, the stored units, the conversions)."""
from __future__ import annotations
from dataclasses import asdict, dataclass

CHOICES = {"distance": ("km", "nmi", "mi"), "altitude": ("mixed", "metres", "feet"),
           "speed": ("kt", "km/h", "m/s", "mph"), "position": ("decimal", "dms", "mgrs")}
# Each unit as a factor to its base: distance km, height m, speed kt, climb m/s.
_TO_BASE = {"km": 1.0, "nmi": 1.852, "mi": 1.609344, "m": 1.0, "ft": 0.3048,
            "kt": 1.0, "km/h": 1 / 1.852, "m/s": 1 / 0.514444, "mph": 1 / 1.150779,
            "m/s climb": 1.0, "ft/min": 0.00508}
_DECIMALS = {"km": 2, "nmi": 2, "mi": 2, "m": 0, "ft": 0, "kt": 0, "km/h": 0, "m/s": 1, "mph": 0, "ft/min": 0}

@dataclass(frozen=True)
class Units:
    distance: str = "km"; altitude: str = "mixed"; speed: str = "kt"; position: str = "decimal"
    def to_dict(self) -> dict: return asdict(self)
    @classmethod
    def from_dict(cls, data) -> "Units":
        """Defaults for None or anything units_errors rejects; unknown keys ignored."""
        if not isinstance(data, dict) or units_errors(data):
            return DEFAULT_UNITS
        return cls(**{k: data[k] for k in CHOICES if k in data})

DEFAULT_UNITS = Units()
_current = DEFAULT_UNITS

def units_errors(data) -> dict[str, str]: ...   # None -> {}; non-dict -> {"units": ...}; bad choice -> {key: ...}
def unit_of(quantity: str, units: Units | None = None) -> str: ...
    # distance -> units.distance; altitude -> "m" if altitude == "metres" else "ft";
    # height -> "ft" if altitude == "feet" else "m"; climb -> "m/s" if altitude unit is m else "ft/min";
    # short -> "m" if distance == "km" else "ft"; speed -> units.speed; position -> units.position
def convert(value: float, from_unit: str, to_unit: str) -> float: ...
    # climb's m/s shares the speed name: callers pass "ft/min"/"m/s" with quantity "climb";
    # convert() treats ("ft/min","m/s") and ("m/s","ft/min") through the climb table.
def to_display(value, quantity, stored_in, units=None) -> float: ...
def from_display(value, quantity, stored_in, units=None) -> float: ...
def decimals(unit: str) -> int: return _DECIMALS.get(unit, 2)
def fmt(value, quantity, stored_in, units=None, decimals=None) -> str: ...   # None -> "--"
def current() -> Units: return _current
def set_current(units: Units) -> None: global _current; _current = units
```

Write it out fully (the `...` bodies are the comments under them). Keep the climb case explicit: `convert(v, "ft/min", "m/s") == v * 0.00508`.

- [ ] **Step 4: Implement `fgcore/gui/unit_widgets.py`:** `_Notifier(QObject)` with `changed = Signal(object)`, `UNITS_NOTIFIER = _Notifier()`, `apply_units(units)` calls `set_current` then emits. `UnitSpin(QDoubleSpinBox)`: holds `_stored`, `_quantity`, `_stored_in`, stored-unit `_min/_max`; `_render()` sets suffix `" " + unit`, decimals (`decimals` arg or `units.decimals(unit)`), range `to_display(min/max)` and value `to_display(_stored)` with signals blocked; `valueChanged` (not blocked) sets `_stored = from_display(value)` and emits `stored_changed`; connects `UNITS_NOTIFIER.changed` to `_render`. `unit_label(text, quantity)` returns a QLabel that sets `f"{text} ({unit_of(quantity)})"` now and on every change. `UnitsBox(QWidget)`: a QFormLayout of four QComboBoxes (labels "Distance", "Altitude", "Speed", "Position"; altitude items "Feet in the air, metres on the ground" / "All metres" / "All feet"; position "Decimal degrees" / "Degrees, minutes, seconds" / "MGRS"), userData = the CHOICES value; `value()` returns None when every combo is at its default and the box was loaded with None, else the dict; `changed` on any combo change.

- [ ] **Step 5: Storage.** `ScenarioInfo.units: dict | None = None` (comment like rf_environment's); meta writer `**({"units": dict(info.units)} if info.units is not None else {})`; reader `units=dict(meta["units"]) if isinstance(meta.get("units"), dict) else None`; `scenario.py`: `SCHEMA_VERSION = 9`, `SUPPORTED_SCHEMA_VERSIONS = (1, ..., 9)`, comment the schema-9 addition, and `errors.extend(f"meta: units: {m}" for m in units_errors(meta.get("units")).values())` beside the rf_environment line.

- [ ] **Step 6: Page and apply.** `scenario_property_pages.py`: `_UnitsBinding(EditBinding)` exactly like `_RfEnvironmentBinding` but on `units`; add `PropertyPage(("Basic", "Units"), units_box, units_binding, note="How distances, altitudes, speeds and positions are shown and typed everywhere. Stored values don't change.")` after Basic > Time. `main_window.py`: turn `_scenario_info` into a property whose setter stores `self.__scenario_info` and calls `apply_units(Units.from_dict(info.units if info else None))` when the resulting Units differ from `units.current()`. Initialise the backing attribute before the first assignment.

- [ ] **Step 7: Run** `python tests/check_units.py` -> UNITS_OK; update `tests/check_property_pages.py` (page list gains ("Basic","Units"); SCHEMA_VERSION == 9) and any check pinning schema 8, run them.

- [ ] **Step 8: Commit** `feat(units): per-scenario display units core, storage and Units page`.

### Task 2: Property pages and attachment forms

**Files:** Modify `fgcore/gui/widgets/emitter_form.py`, `object_property_pages.py`, `attachment_forms.py`, `comm_forms.py`, `rf_widgets.py`, `body_mask_page.py`, `graphics_form.py`, `scenario_forms.py`, `insert_object_dialog.py`, `sut_signature_form.py`, `terrain_widgets.py`, `terrain_editor_panel.py`, `fgcore/gui/terrain_import_dialog.py`; Test: append section 5 to `tests/check_units.py`.

**Interfaces:** Consumes `UnitSpin`, `unit_label`, `UNITS_NOTIFIER` from Task 1.

**Recipe for every field** (read each file; every distance, altitude, height, speed or climb spin box and its label):

```python
# before
self.range_spin = make_spin(0.1, 2000.0, 1, 50.0, "...")
form.addRow("Max range (km):", self.range_spin)
...self.range_spin.value()... / ...self.range_spin.setValue(x)...
# after
self.range_spin = UnitSpin("distance", "km", 0.1, 2000.0)
self.range_spin.setToolTip("...")
form.addRow(unit_label("Max range", "distance"), self.range_spin)
...self.range_spin.value_stored()... / ...self.range_spin.set_value_stored(x)...
```

Use `stored_in` = the unit the setting is saved in (read the field name: `_km`, `_ft`, `_m`, `_kt`). Mast / antenna / ground / terrain heights are "height"; aircraft / route / rain-top altitudes are "altitude". Signals that listened to `valueChanged` listen to `stored_changed` when they read the value. Tooltips that state a unit in prose stay as they are unless they quote a number the field shows.

- [ ] **Step 1: Test first** - section 5 of `check_units.py`: build `RadarForm` (or the attachment form with a range field), `EmitterForm` for a facility (mast height), and the SUT start-position form; `set_settings(x)`; switch `apply_units(Units(distance="nmi", altitude="feet", speed="m/s"))`; assert each form's `settings() == x` (exactly) and that a distance field's suffix is " nmi" and a mast field's " ft"; switch back. Fails now (suffixes are absent).
- [ ] **Step 2: Convert the files in the list**, one at a time, running `python tests/check_units.py` and the file's own check (`git grep -l <FormName> tests/`) after each.
- [ ] **Step 3: Run** `check_units`, `check_property_pages`, `check_detailed_rf_ui`, `check_object_graphics`, `check_routes_positions` - all OK.
- [ ] **Step 4: Commit** `feat(units): property pages and attachment forms follow the scenario units`.

### Task 3: Routes, patterns, emitters panel and dialogs

**Files:** Modify `planned_route_form.py`, `scenario_route_form.py`, `route_manager_panel.py`, `patterns_panel.py`, `emitters_panel.py`, `simulation_start_dialog.py`, `waypoint_target_dialog.py`, `environment_panel.py` (wind speed kt, visibility "short"); Test: section 6 of `check_units.py`.

**Interfaces:** Consumes Task 1. Route tables: a helper in `unit_widgets.py`, `UnitColumn(quantity, stored_in)` with `text(stored) -> str` (display number, no unit) and `parse(text) -> float` (stored), plus header text via `unit_of`; tables re-render on `UNITS_NOTIFIER.changed`.

- [ ] **Step 1: Test first** - section 6: a planned route table loaded with waypoints (alt ft, speed kt); switch to metres / km/h; header reads "Altitude (m)" and the cell shows the converted number; editing a cell to "1000" stores 3280.84 ft; switching back shows the stored values unchanged; the form's waypoints equal the loaded ones except the edited cell.
- [ ] **Step 2: Add `UnitColumn`** to `unit_widgets.py`; convert the spin fields (Task 2 recipe) and the table columns in each file.
- [ ] **Step 3: Run** `check_units`, `check_scenario_route_run`, `check_routes_positions`, `check_pattern*` (`git grep -l` for the panels' checks) - all OK.
- [ ] **Step 4: Commit** `feat(units): routes, patterns and dialogs follow the scenario units`.

### Task 4: Readouts, panels, messages, reports and position format

**Files:** Modify `fgcore/gui/main_window.py` (status messages and summaries that print km/ft/kt/m), `map_view.py` / `map_panel.py` (cursor and range readouts, ring labels, position), `telemetry_panel.py`, `emitters_panel.py` table columns, `rwr_scope_panel.py`, `timeline_view.py`, `attachment_property_pages.py` (Performance page and link report), `fgcore/comms/report.py` (if it formats ranges), `navigation_panel.py`, `autopilot_panel.py`, `welcome_window.py`, `object_browser_panel.py`, `replay_panel.py`, `flightgear_launcher_panel.py`; `emitter_form.py` position combo; `fgcore/settings_store.py` (coordinate format becomes the default only). Test: section 7.

**Recipe:** `f"{d_km:.2f} km"` -> `fmt(d_km, "distance", "km")`; `f"{alt_ft:.0f} ft"` -> `fmt(alt_ft, "altitude", "ft")`; `f"{x_km*1000:.0f} m"` -> `fmt(x_km * 1000, "short", "m")`; latitude/longitude pairs shown to the user -> `fmt_position(lat, lon)` (new in `units.py`: decimal "12.97123, 77.59456", DMS via `mgrs.format_dms`, MGRS via `mgrs.latlon_to_mgrs`). Widgets that show a number continuously re-format on their next update; static labels connect to `UNITS_NOTIFIER.changed`. Leave log messages (logger.*), file exports and FlightGear commands unchanged.

- [ ] **Step 1: Test first** - section 7: `fmt_position` for all three formats; MainWindow (temporary db_path) with a scenario whose units are nmi/metres: the map cursor readout and one telemetry altitude show the new units; the Position page combo set to MGRS changes `scenario_info.units["position"]`.
- [ ] **Step 2: Convert** each file; run its own check after each.
- [ ] **Step 3: Run** the full suite (`tests/check_*.py`, six at a time) - all OK except known environment-only cases (note any).
- [ ] **Step 4: Commit** `feat(units): readouts, panels, messages and reports follow the scenario units`.

### Task 5: Docs

- [ ] HOW_TO_USE: a "### Units (Scenario Properties > Basic > Units)" section (choices, what follows them, what doesn't, defaults); PROGRESS_LOG session entry with rulings; commit `docs: scenario units (group D1)`.
