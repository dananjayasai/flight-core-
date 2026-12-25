# Scenario-wide settings (STK property pages, group D) - design

Date: 2026-12-25. Status: approved in brainstorming (sections 1-5), to be
built as D1 (units) then D2 (fonts, 3D Global Attributes, RF defaults).

The STK "everything editable" work has five groups: A routes and positions,
B per-object graphics, C detailed RF (all merged), D scenario-wide settings
(this spec), E edit from the 3D View. STK's scenario pages are transcribed in
`docs/stk_reference/stk_property_pages.md` ("Scenario properties").

## 1. Goal

Scenario Properties today has Time, Terrain, Description, 2D Global
Attributes, 3D Models, Environment, RF Environment and FlightGear. Against
STK's scenario pages it is missing:

- **Units** (STK Basic > Units). FlightCore's units are fixed and mixed:
  ranges in km, SUT/route altitudes in ft, masts and ground heights in m,
  speeds in kt, typed into about 500 labels, readouts and messages.
- **Fonts** (STK 2D/3D Graphics > Fonts). Map labels are fixed 7/8/11 pt;
  3D labels fixed 12/14 px with a black halo built into fc3d.exe.
- **3D Global Attributes**. The 3D View toolbar has layer toggles, but they
  are one app-wide setting, not part of the scenario, and there is no page.
- **Scenario RF defaults** (STK RF > Radar Cross Section, RF > Radar
  Clutter). Every object needs its own RCS preset; every radar its own
  clutter ground type.

**Every new setting defaults to today's screen and today's numbers.** A
scenario without the new blocks looks and computes exactly as now.

## 2. User decisions (brainstorming answers)

- Scope: all four - Units, Fonts, 3D Global Attributes, Scenario RF defaults.
- Units apply everywhere a person reads or types a number; stored per
  scenario; quantities distance, altitude, speed and lat/lon format.
- Altitude default: "Feet in the air, metres on the ground" (today's mix).
- Fonts: STK-style Small / Medium / Large, 2D and 3D, with the 3D text
  outline; each object's label picks Small / Medium / Large.
- 3D Global Attributes: labels, routes, rings and contours, beams, access
  lines, masks, trails (the toolbar's existing toggles, plus contours).
- RF defaults: fill gaps only.

## 3. Units (D1)

### 3.1 The choices

Scenario Properties > Basic > Units, four combos:

| Quantity | Choices (first = default) | Stored unit (unchanged) |
|---|---|---|
| Distance | km, nmi, mi | km |
| Altitude | Feet in the air, metres on the ground; All metres; All feet | ft (flight), m (ground) |
| Speed | kt, km/h, m/s, mph | kt |
| Position | Decimal degrees, DMS, MGRS | degrees |

Derived quantities, so every number has exactly one unit:

- **altitude** (flight altitudes: SUT, routes, waypoints, aircraft, rain top,
  pattern altitude): ft in the mixed and All-feet choices, m in All metres.
- **height** (ground: mast height, ground elevation, terrain heights, body
  mask heights, AGL readouts of ground objects): m in the mixed and
  All-metres choices, ft in All feet.
- **climb** follows altitude: ft/min with ft, m/s with m.
- **short** (short distances written in metres today: "within 120 m",
  cross-track error, visibility): m with km, ft with nmi or mi.

Conversions: 1 nmi = 1.852 km, 1 mi = 1.609344 km, 1 ft = 0.3048 m,
1 kt = 1.852 km/h = 0.514444 m/s = 1.150779 mph, 1 ft/min = 0.00508 m/s.

Not unit-switched (as in STK): dB, dBm, dBi, MHz/GHz, µs, angles in degrees,
RCS in m², time. Files other programs read keep fixed units: the PDW CSV for
Jaitra RF Studio, flight-log and Excel exports, the FlightGear property tree.

### 3.2 Code

- `fgcore/units.py` (no Qt): `Units` frozen dataclass (distance, altitude,
  speed, position), `DEFAULT_UNITS`, `units_errors(dict)`, `Units.from_dict`
  / `to_dict`, `unit_of(units, quantity)`, `convert(value, from_unit,
  to_unit)`, `to_display(value, quantity, stored_in, units)`,
  `from_display(...)`, `decimals(quantity, unit)` and `fmt(value, quantity,
  stored_in, units=None, decimals=None)` -> "12.4 nmi". A module-level
  `current()` / `set_current(units)` holds the open scenario's units.
  ponytail: one global, because there is one open scenario.
- `fgcore/gui/unit_widgets.py`: `UNITS_NOTIFIER` (a QObject with
  `changed(Units)`), `UnitSpin(quantity, stored_in, minimum, maximum,
  decimals=None)` - a QDoubleSpinBox that keeps its exact stored value,
  shows and accepts the current unit (suffix " nmi"), converts its range,
  re-renders on `changed` and only replaces the stored value when the user
  edits. So `value_stored()` / `set_value_stored()` round-trip exactly and a
  units switch never changes a stored number. `unit_label(text, quantity)`
  -> a QLabel whose "(unit)" follows the units.
- Forms swap `QDoubleSpinBox` for `UnitSpin` and read/write it with
  `value_stored()` / `set_value_stored()`; their `settings()` /
  `set_settings()` keep their shapes. Route tables convert their numeric
  cells on read and write and re-render on `changed`.
- Readouts, panels, status messages and reports call `fmt()`.
- Position: the Position page's format combo becomes the scenario's
  position unit (changing it changes the scenario setting); the app-wide
  `coordinate_format` preference is read once as the default for scenarios
  that have no units yet. Map cursor readouts use the position format.

### 3.3 Storage and apply

`ScenarioInfo.units: dict | None` (None = defaults), saved as the scenario
meta `"units"`, validated by `units_errors`. Opening a scenario calls
`set_current()` and emits `changed`; the Units page's Apply does the same and
marks the scenario modified.

## 4. Fonts (D2)

- Scenario Properties > 2D Graphics > Fonts and 3D Graphics > Fonts: rows
  Small / Medium / Large, each font family, size, Bold, Italic. Medium is
  "(Default object font)". 3D adds Text outline: None / Thin / Thick and a
  colour.
- Defaults (today's look): 2D the app UI font (Segoe UI) at 7 / 8 / 11 pt;
  3D Arial at 12 / 14 / 20 px, outline Thin black.
- 2D: Small = graticule and contour labels; Medium = object labels, routes,
  legend; Large = the "no map" message. Each object's group B label gains
  `label_font` Small / Medium / Large (None = Medium); its contour labels use
  one size smaller (Small stays Small).
- 3D: fonts come from Windows' installed fonts. `fgcore/fonts.py` maps a
  family + bold/italic to its file through the registry key
  `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts` (and the
  per-user key), falling back to arial.ttf. The scene message carries
  `fonts: {small/medium/large: {file, size_px}}` and `outline: {style,
  colour}`; objects carry `label_font`. Outline Thin / Thick = osgEarth halo
  offsets 0.07 / 0.14; None = no halo. Needs the viewer rebuild.
- Storage: `ScenarioInfo.fonts: dict | None` = `{"2d": {...}, "3d": {...}}`.

## 5. 3D Global Attributes (D2)

- Scenario Properties > 3D Graphics > Global Attributes mirrors the 3D View
  toolbar: labels, routes, rings (off / ring / dome), contours (new), beams,
  cut beams, access, access reasons, fence, viewshed, trails. Page and
  toolbar change together. Edit mode stays out (a working mode).
- New `contours` layer, default on: off hides every object's group B
  contour rings. Needs the viewer rebuild.
- Storage moves from the app-wide 3D View state to
  `ScenarioInfo.view3d_layers: dict | None`. A scenario without it opens with
  the toolbar's last app-wide toggles, so nothing changes on upgrade.
- Each object's own 3D Show / Label / Route settings still apply on top.

## 6. Scenario RF defaults (D2)

- The RF Environment page moves to RF > Environment; new RF > Radar Cross
  Section and RF > Radar Clutter.
- RCS: a preset from `RCS_PRESETS` or a constant m² (0.0001-100000; default
  constant 1 m²). "Scenario default" is the first entry in the SUT's RCS list
  and in each Platform Profile's RCS list. Choosing it, or a saved preset
  name FlightCore doesn't know, uses the scenario RCS instead of today's "no
  signature". A constant RCS is a flat aspect curve.
- Clutter: ground type from the group C list, optional own reflectivity
  (gamma dB). A radar's Clutter ground gains "Scenario default" (`"ground":
  "scenario"`); new radars start on it; saved radars keep their ground.
  Cancellation stays per radar.
- The Performance page keeps its own typed target RCS (a note says so).
- Storage: `rf_environment` gains `"rcs": {"preset": str | None, "m2":
  float}` and `"clutter": {"ground": str, "gamma_db": float | None}`.

## 7. Storage summary

Scenario schema 9 (1-8 still open): meta `units`, `fonts`, `view3d_layers`;
`rf_environment.rcs` / `.clutter`; object graphics `label_font`. All
optional, all range-checked on load; a missing block means today.

## 8. Tests

- `tests/check_units.py`: every unit pair converts both ways; `fmt` and
  decimals; `units_errors`; UnitSpin keeps its exact stored value across
  unit switches and only changes it on a user edit; a form driven through a
  switch returns identical `settings()`; the Units page saves and reloads;
  schema 9 round trip; a schema 8 file opens with default units.
- D2: font lookup finds Arial normal/bold/italic and falls back; fonts and
  layers reach the scene message; toolbar and page stay in step; contours
  hide in the viewer self-test; "Scenario default" RCS and an unknown preset
  resolve to the scenario RCS; a radar on scenario ground uses the
  scenario's reflectivity; the pages save and reload.
- Full suite before each merge; viewer self-test after the D2 rebuild.

## 9. Build order

- **D1 Units**: (1) `units.py`, `unit_widgets.py`, storage, Units page;
  (2) property pages and attachment forms; (3) routes, patterns, emitters
  panel and dialogs; (4) readouts, panels, messages, reports, position
  format; (5) docs and full suite. Merged on its own.
- **D2**: (1) RF defaults; (2) 3D Global Attributes page and per-scenario
  storage; (3) 2D fonts and `label_font`; (4) 3D fonts, outline and the
  contours layer, viewer rebuild; (5) docs and full suite.

## 10. Not in this group

Time format (UTC / local), unit choice for RF quantities, the app's own
window fonts, STK's DIS / Aviator / SEET / Database / Earth Data pages.
