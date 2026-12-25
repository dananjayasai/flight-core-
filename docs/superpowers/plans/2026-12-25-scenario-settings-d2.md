# Scenario Settings D2 (fonts, 3D Global Attributes, RF defaults) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give each scenario STK's 2D/3D font pages, a 3D Global Attributes page, and scenario-wide RCS and clutter defaults. All of them are saved with the scenario.

**Architecture:** Each new setting is one optional block in the scenario's meta. The blocks are `fonts`, `view3d_layers`, `rf_environment.rcs` and `rf_environment.clutter`. Each block is read by the code that already draws or computes that thing:
- the map view's label fonts;
- the 3D scene message;
- `RfEnvironment`, which detection already receives.

The pages reuse the existing widgets where they can:
- the 3D Global Attributes page is the 2D page's mirror class pointed at the 3D toolbar's actions;
- the scenario Clutter page is the radar's `ClutterBox` in a scenario mode.

**Tech Stack:** Python 3 / PySide6, C++ osgEarth viewer (fc3d.exe, MSYS2 UCRT64 build).

**Spec:** `docs/superpowers/specs/2026-12-25-scenario-settings-design.md`, sections 4-9 (D2 parts).

## Global Constraints

- Offline only: fonts come from the Windows fonts folder (registry key `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts`, plus the per-user key). Nothing is downloaded.
- Every new meta block is optional. A missing block means today's behaviour. Each block is range-checked on load. Scenario schema stays 9.
- 2D defaults: Segoe UI at 7 / 8 / 11 pt (Small / Medium / Large). 3D defaults: Arial at 12 / 14 / 20 px. 3D outline defaults to Thin, black.
- Outline halo offsets: Thin 0.07, Thick 0.14, None means no halo.
- The scenario RCS is a preset name from `RCS_PRESETS` or a constant in m², 0.0001-100000. The default is constant 1 m².
- `"Scenario default"` is the first entry of the SUT RCS list and of each Platform Profile's RCS list. An unknown saved preset name also uses the scenario RCS.
- A radar's clutter ground can be `"scenario"`. New radars start on it. Saved radars keep their ground. Cancellation stays per radar.
- The Performance page keeps its own typed target RCS.
- Comments explain what the code does and how.
- Tests build MainWindow only with a temporary db_path.

---

### Task 1: Scenario RF defaults (RCS + clutter)

**Files:**
- Modify: `fgcore/los/rcs_presets.py` (add `SCENARIO_RCS_ID`, `DEFAULT_SCENARIO_RCS`, `rcs_errors`, `resolve_rcs`)
- Modify: `fgcore/los/rf_environment.py` (`RfEnvironment.rcs`, `.clutter`, from_dict always builds one when data exists, validation)
- Modify: `fgcore/attachments/rf_detail.py` (`GROUND_SCENARIO = "scenario"`, `clutter_gamma_db(clutter, scenario=None)`, `clutter_errors` accepts it, `DEFAULT_CLUTTER["ground"] = "scenario"`)
- Modify: `fgcore/los/attachment_detection.py:367` (pass `env.clutter`)
- Modify: `fgcore/gui/widgets/rf_widgets.py` (`ClutterBox(scenario=False)` + "Scenario default" entry; new `RcsDefaultBox`)
- Modify: `fgcore/gui/widgets/scenario_property_pages.py` (RF > Environment / Radar Cross Section / Radar Clutter; the binding merges keys)
- Modify: `fgcore/gui/widgets/sut_signature_form.py`, `fgcore/gui/widgets/platform_library_form.py`, `fgcore/platform_models/platform_profiles.py` ("Scenario default" choice)
- Modify: `fgcore/gui/main_window.py:4871,5061` (`resolve_rcs`)
- Test: `tests/check_scenario_rf_defaults.py`

**Interfaces:**
- Produces: `resolve_rcs(preset_id: str | None, scenario_rcs: dict | None) -> RcsPreset` (a known preset returns itself; `SCENARIO_RCS_ID`, an unknown name or None returns the scenario RCS: its preset, or a flat curve `[(0, m2), (180, m2)]`).
- Produces: `clutter_gamma_db(clutter: dict, scenario: dict | None = None) -> float`.
- Produces: `RfEnvironment(rain_rate_mm_h, rain_top_km, rcs=None, clutter=None)`. `from_dict` returns None only for None or empty data.

- [ ] **Step 1: Write the failing check**

```python
from fgcore.los.rcs_presets import RCS_PRESETS, SCENARIO_RCS_ID, resolve_rcs, rcs_at_aspect
from fgcore.los.rf_environment import RfEnvironment, rf_environment_errors
from fgcore.attachments.rf_detail import clutter_gamma_db, clutter_errors

name = next(iter(RCS_PRESETS))
assert resolve_rcs(name, None) is RCS_PRESETS[name]
assert rcs_at_aspect(resolve_rcs(SCENARIO_RCS_ID, None), 37.0) == 1.0          # default constant 1 m2
assert rcs_at_aspect(resolve_rcs("Renamed preset", {"preset": None, "m2": 5.0}), 90.0) == 5.0
assert resolve_rcs(SCENARIO_RCS_ID, {"preset": name, "m2": 1.0}) is RCS_PRESETS[name]
assert clutter_gamma_db({"ground": "scenario"}, {"ground": "desert", "gamma_db": None}) == -20.0
assert clutter_gamma_db({"ground": "scenario"}, None) == clutter_gamma_db({"ground": "farmland"})
assert clutter_errors({"ground": "scenario"}) == {}
env = RfEnvironment.from_dict({"rain": False, "clutter": {"ground": "sea_rough", "gamma_db": None}})
assert env.rain_rate_mm_h == 0.0 and env.clutter["ground"] == "sea_rough"
assert rf_environment_errors({"rcs": {"preset": None, "m2": 0.0}})
assert rf_environment_errors({"clutter": {"ground": "scenario"}})                # no recursion
```

- [ ] **Step 2: Run it** (`python tests/check_scenario_rf_defaults.py`). It should fail with an ImportError.
- [ ] **Step 3: Implement.** The core logic:

```python
SCENARIO_RCS_ID = "Scenario default"
DEFAULT_SCENARIO_RCS = {"preset": None, "m2": 1.0}

def resolve_rcs(preset_id, scenario_rcs):
    if preset_id in RCS_PRESETS:
        return RCS_PRESETS[preset_id]
    rcs = {**DEFAULT_SCENARIO_RCS, **(scenario_rcs or {})}
    if rcs["preset"] in RCS_PRESETS:
        return RCS_PRESETS[rcs["preset"]]
    return RcsPreset(f"Constant {rcs['m2']:g} m²", ((0.0, rcs["m2"]), (180.0, rcs["m2"])))
```

Also make the GUI changes:
- the RF bindings write `{**(info.rf_environment or {}), **box.value()}`, so the pages never wipe each other's keys;
- `MainWindow` calls `resolve_rcs(..., self._scenario_info.rf_environment.get("rcs"))`.

- [ ] **Step 4: Run the new check plus the existing RF checks:** `check_detailed_rf`, `check_detailed_rf_ui`, `check_rf_environment`, `check_property_pages`.
- [ ] **Step 5: Commit** `feat(rf): scenario RCS and clutter defaults`.

### Task 2: 3D Global Attributes page, per-scenario layers, contours layer

**Files:**
- Modify: `fgcore/view3d/scene_feed.py` (`DEFAULT_LAYERS["contours"] = True`; `build_scene` drops `contours_m` while it is off)
- Modify: `fgcore/view3d/panel.py` (a "Contours" toggle; `toggle_actions()`; `rings_combo()`)
- Modify: `fgcore/mapping/scenario_info.py`, `fgcore/mapping/scenario.py` (`view3d_layers` block, validated as known keys with bool values, or rings in off/ring/dome)
- Modify: `fgcore/gui/widgets/scenario_property_pages.py` (`GlobalAttributesPage` gains a heading argument; a 3D page that mirrors the toolbar actions plus the rings combo)
- Modify: `fgcore/gui/main_window.py` (open applies `view3d_layers`; a toolbar change writes them into the open scenario and marks it modified)
- Test: `tests/check_view3d_layers.py`

**Interfaces:**
- Produces: `ScenarioInfo.view3d_layers: dict | None` (DEFAULT_LAYERS keys minus "edit").

- [ ] **Step 1: Write the failing check.** It covers:
  - a scene built with `layers={"contours": False}` carries no `contours_m`;
  - the page box and the toolbar action stay in step both ways;
  - `view3d_layers` survives a save/load round trip;
  - a bad value fails validation.
- [ ] **Step 2: Run it.** It should fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the check, `check_view3d_feed` and `check_property_pages`.
- [ ] **Step 5: Commit** `feat(3d): 3D Global Attributes page, per-scenario layers, contours layer`.

### Task 3: 2D fonts and per-object label font

**Files:**
- Create: `fgcore/fonts.py`. It holds:
  - `DEFAULT_FONTS = {"2d": {...}, "3d": {...}}`;
  - `fonts_errors(data)`;
  - `font_value(fonts, view, size)`;
  - `qfont(spec) -> QFont`, imported lazily so the module stays importable without Qt.
- Modify: `fgcore/mapping/object_graphics.py` (`label_font: str | None`, an enum of small/medium/large)
- Modify: `fgcore/gui/widgets/graphics_form.py` (a Label font combo)
- Modify: `fgcore/gui/widgets/map_view.py` (`set_fonts()`. Each `QFont(); setPointSize(n)` becomes `self._font(size)`. Object labels use their `label_font`; contour labels use one size smaller.)
- Modify: `fgcore/mapping/scenario_info.py`, `fgcore/mapping/scenario.py` (`fonts` block)
- Modify: `fgcore/gui/widgets/scenario_property_pages.py` (`FontsBox`: rows Small / Medium / Large; the 3D variant adds an outline row)
- Modify: `fgcore/gui/main_window.py` (scenario fonts reach the map view)
- Test: `tests/check_fonts.py`

- [ ] **Step 1: Write the failing check.** It covers:
  - the defaults;
  - errors for a bad size or family;
  - `label_font` round-trips through graphics to and from a dict;
  - the map view uses the scenario's Medium font for an object label;
  - FontsBox saves and reloads.
- [ ] **Step 2: Run it.** It should fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the check, `check_object_graphics` and `check_property_pages`.
- [ ] **Step 5: Commit** `feat(fonts): scenario 2D fonts and per-object label size`.

### Task 4: 3D fonts and outline (viewer rebuild)

**Files:**
- Modify: `fgcore/fonts.py`: add `font_file(family, bold, italic) -> str`. It looks up the registry key `"<family>[ Bold][ Italic] (TrueType)"` in both hives and resolves the value against `%WINDIR%\Fonts`. It falls back to arial.ttf.
- Modify: `fgcore/view3d/scene_feed.py` (`fonts` and `outline` in the scene message; `label_font` per object)
- Modify: `viewer3d/src/messages.h/.cpp` (`FontSpec{file, size_px}`, `SceneMsg.fonts[3]`, `outline_style`, `outline_colour`, `SceneObject.label_font`)
- Modify: `viewer3d/src/objects.cpp`, `overlays.cpp` (label styles read the scene fonts: object labels use their size, contour labels one smaller, access labels Small; the halo follows the outline)
- Modify: `viewer3d/src/selftest.cpp` (parse fonts and outline)
- Test: `tests/check_fonts.py` (font_file) and the viewer `--selftest`

- [ ] **Step 1: Extend `check_fonts.py`.** It covers:
  - `font_file("Arial", False, False)`, the bold version and the italic version all end in an existing .ttf;
  - an unknown family falls back to arial;
  - the scene message carries the fonts.
- [ ] **Step 2: Implement** the Python side, then the C++ side.
- [ ] **Step 3: Rebuild the viewer.** Run `MSYSTEM=UCRT64 ... ./build.sh` in the background, then run `fc3d.exe --selftest`. Expect SELFTEST_OK.
- [ ] **Step 4: Commit** `feat(3d): scenario 3D fonts and label outline`.

### Task 5: Docs and full suite

- [ ] Add a HOW_TO_USE section for Fonts, 3D Global Attributes and RF defaults.
- [ ] Add a PROGRESS_LOG session entry with the rulings.
- [ ] Run the full `tests/check_*.py` suite. Timing checks get re-run alone if they fail under load.
- [ ] Commit `docs: scenario settings D2`.
