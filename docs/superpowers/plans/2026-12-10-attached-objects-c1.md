# Attached Objects C1 (Radar and Sensor as real attachments) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every platform (Facility, Aircraft, Ship, Marine craft) and the SUT can carry any number of attached Radars and Sensors. Each attachment has its own settings, on/off switch, Properties window and results. The Insert window's Attached Objects section is live.

**Architecture:**
- **Data model:** a plain-Python model in `fgcore/attachments/` holds the data, dict round trip, validation and legacy conversion.
- **Maths:** a plain-Python module, `fgcore/los/attachment_detection.py`, computes every attachment result by wrapping the existing, unchanged physics functions.
- **Storage:** a new `attachments` SQLite table. Existing flat radar/EOIR data migrates into it once.
- **Integration:** `MainWindow` loops over attachments in its 1 Hz line-of-sight tick and keeps the existing per-platform dictionaries, now filled with combined values. Coverage, Chains, the Timeline and the flight log therefore keep working with the same meaning.
- **Widgets:** new forms and windows (Radar/Sensor forms, attachment Properties, Object Browser attachment rows, Insert window attachments, results tree, map wedges) talk to `MainWindow` through signals and small public methods, as all workspace widgets already do.

**Tech Stack:** Python 3.14 (`python` on PATH), PySide6 6.11, SQLite (`flightgear_logs.sqlite3`).

**Spec:** `docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md`. Executors read it.

## Global Constraints

- **Existing numbers must not change.** For an existing platform after migration, every Detection %, Signal (dBm), SUT RWR and Emitter RWR value is identical to master. EOIR is identical for Aircraft. The only intended change is that Facility, Ship and Marine craft now get EOIR values; before, they never did (spec section 4). Task 4's regression check enforces this against a baseline captured in Task 1 **before any code changes**.
- Fully offline, all our own work. Formulas come from the existing modules (`fgcore/los/detection.py`, `eoir.py`, `rwr.py`) or standard geometry. Never copy STK code, help text or data.
- Never run a recursive `grep -r` over `fgcore/`; it holds about 300,000 tracked map-tile files. Use `git grep -n "pattern" -- "*.py"` or name folders (`fgcore/gui`, `fgcore/los`, ...).
- Tests follow the project convention:
  - A throwaway `verify_<name>.py` copied into the **worktree root**, run there with `python verify_<name>.py`, using plain `assert`s and printing `ALL_CHECKS_PASSED` last. Delete it from the worktree after it passes; never commit it. No pytest.
  - Keep a copy in the scratchpad: `C:\Users\drrad\AppData\Local\Temp\claude\374ed535d24479d6\e5077fcb-6281-46b0-83c4-226377face5e\scratchpad\`, called `SCRATCH` below.
- Every verify script that builds a `MainWindow` passes `db_path=<a temp file>`, patches `QMessageBox` (`information`, `warning`, `critical`, `question`), and never calls a real `QDialog.exec()`. Use the boilerplate below.
- Comments and docstrings explain **what the code does and how**, in full sentences, matching the surrounding code. Never write minimal why-only comments.
- **Staging rules:**
  - Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/cache/` or `fgcore/launcher/flightgear_launcher.py`.
  - Stage by explicit path, never `git add -A` or `git add .`.
- Commit messages end with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Theme:** dark theme only, styled by `fgcore/gui/theme.qss`. No `setStyleSheet(` in new widget files; the smoke test checks this. Field validation uses `fgcore/gui/widgets/field_errors.py` (red border plus a message under the field), never a popup.
- Old scenario files (schema_version 1) must keep loading. New saves write schema_version 2.
- The worktree is `d:\Project jaitra\FlightGear Saves\Flight Core V2\.claude\worktrees\attached-objects-c1` on branch `feature/attached-objects-c1`. All work and commits happen there.

## Rulings made while writing this plan

1. **`RadarSettings.rf` is a `dict | None`** holding the 8 `RF_FIELD_NAMES` keys, the same shape `EmitterForm.radar_rf_params()` and the scenario file already use. It is not a new class, so nothing has to convert between shapes.
2. **Attachments are deleted explicitly** when their platform is deleted (`database.delete_marker`, `delete_all_markers`). SQLite foreign keys are off on this connection, so `ON DELETE CASCADE` alone would do nothing. The table still declares the foreign key for documentation.
3. **The database migration runs inside `database._migrate`**, the first time the `attachments` table is created. "Table did not exist yet" is the run-once flag, so no separate settings key is needed. It reads the SUT radar from `app_settings` key `sut_radar_preset_id`, falling back to `"Fire-control radar"`, which is `settings_store.DEFAULT_SUT_RADAR_PRESET_ID`.
4. **The Platform Library's "default attachment list" is its existing radar preset plus EOIR preset per type.** Insert Default turns those into Radar 1 / Sensor 1 with `legacy_attachments`. A free-form editable list per type is left out (YAGNI); the presets already cover it.
5. **Platform results columns** (spec 2.2, made concrete):
   - **Detection %:** the best Pd over the platform's **radars**.
   - **Signal (dBm):** the signal of that best radar.
   - **EOIR %:** the best Pd over its **EOIR-mode sensors**. If it only has geometry-only sensors, the cell shows "Yes"/"No" (in view or not).
   - **SUT RWR:** True if the SUT hears any radiating platform radar; "--" when the platform has no radars.
   - **Emitter RWR:** True if the platform hears any radiating SUT radar; "--" when the SUT has no radars.
   - **SUT detects (new):** True if any SUT attachment detects the platform; "--" when the SUT has no attachments.
   - **Coverage** counts a platform as covered when Detection % ≥ 50%, SUT RWR, EOIR % ≥ 50%, **or any geometry-only sensor sees the SUT**.
6. **A target with no heading** (a ground or sea platform as a target in direction 4) uses the mean RCS over aspect 0-180° (trapezoid rule over the preset's aspect curve). The SUT as a target always has a heading once telemetry has arrived. Before the first telemetry no LOS tick runs at all, so no current number changes.
7. **Sensor gates** (field of view, min/max range) use flat geometry: bearing via `initial_bearing_deg`, elevation via `atan2(Δheight, ground distance)`. Terrain blocking comes from `check_access_straight_line` (geometry mode) or `check_eoir_detection` (EOIR mode), which already does its own terrain check.
8. **Signal (dBm) is None whenever a radar result is None, occluded or out of sector.** The old code left the previous tick's value in place in those cases (a stale-value bug). The baseline is captured on the first and only tick, so nothing was stale there and the regression comparison is unaffected.
9. **The SUT owns attachments with `owner_marker_id=None`.** In the Object Browser and Insert window it is addressed by `SUT_OBJECT_ID` (-1) from `object_browser_panel.py`. MainWindow translates: `owner_marker_id = None if object_id == SUT_OBJECT_ID else object_id`.
10. **Pattern-flown Aircraft keep their attachments when a scenario reloads.** Version 2 files carry them, and `_populate_scenario` attaches them to the marker `_on_pattern_start_requested` creates. Today those emitters lose their radar on reload.
11. **Version 1 files leave the SUT's attachments unchanged**, because they never stored any. Version 2 files replace the SUT's attachments with the file's list.
12. **Attachment library files** live in `attachment_library/` next to `scenarios/` (repo root), with the extension `.fcatt.json`. The folder is created on first save and is git-ignored, like `scenarios/` user data.
13. **Spinning sensors turn with scenario time:** `now_s = self._sim_elapsed_clock.now()`, the `SimElapsedClock` that already times airborne-emitter paths. Pausing the scenario therefore stops the spin, and 2x speed doubles it.
16. **`MapMarker.facing_deg` stays, as the platform's own heading.** Besides the old radar facing, it also turns the platform's FlightGear 3D model (`_push_placed_object`) and feeds the Cross-Reference AOA (`emitter_headings` in the airborne tick). After C1 it means only the platform heading. It is shown as "Heading (°)" on the Basic page for Facility, Ship and Marine craft. Version 2 scenario entries keep writing `facing_deg`. Version 1 files and the database migration copy it into Radar 1's facing as well, so both the model and the radar sector behave as before. Rulings 14-15 are in Task 5, 17-18 in Task 8, 19 in Task 11.
20. **No `MarkerStore.reorder`** (spec 1.4 lists it). No C1 screen reorders attachments: list order is insertion order, kept in the table's `position` column. Add `reorder` when a screen needs it.

## File Structure

**Create**
| File | Responsibility |
|---|---|
| `fgcore/attachments/__init__.py` | Package marker (empty docstring module) |
| `fgcore/attachments/model.py` | `AttachmentType`, `RadarSettings`, `SensorSettings`, `Attachment`, constants, `attachment_to_dict`/`attachment_from_dict`, field validators, `validate_attachment_dict`, `legacy_attachments`, `default_attachment`, `next_attachment_name`, `radar_warnings` |
| `fgcore/attachments/library.py` | Attachment library: `LIBRARY_DIR`, `save_to_library`, `load_from_file` |
| `fgcore/los/attachment_detection.py` | `EndState`, `AttachmentResult`, `AttachmentReadout`, `PlatformCombined`, `radar_detects`, `sensor_detects`, `rwr_hears`, `sensor_boresight`, `in_fov`, `target_az_el_range`, `range_at_pd`, `pd_at_range` (Task 7), `eoir_range_at_pd`, `mean_rcs_m2`, `combine_platform`, `fov_wedge` |
| `fgcore/gui/widgets/attachment_forms.py` | `RadarForm`, `SensorForm`, `PdRangeGraph`, `RadarPerformancePanel` |
| `fgcore/gui/widgets/attachment_property_pages.py` | `build_radar_properties_window`, `build_sensor_properties_window`, `AttachmentsPage` (the platform/SUT Attachments page) |

**Modify:**
- `fgcore/flightlog/database.py`
- `fgcore/mapping/marker_store.py`
- `fgcore/mapping/models.py`
- `fgcore/mapping/scenario.py`
- `fgcore/platform_models/platform_profiles.py`
- `fgcore/gui/main_window.py`
- `fgcore/gui/widgets/emitter_form.py`
- `fgcore/gui/widgets/object_property_pages.py`
- `fgcore/gui/widgets/scenario_property_pages.py`
- `fgcore/gui/widgets/sut_signature_form.py`
- `fgcore/gui/widgets/object_browser_panel.py`
- `fgcore/gui/widgets/insert_object_dialog.py`
- `fgcore/gui/widgets/emitters_panel.py`
- `fgcore/gui/widgets/map_view.py`
- `fgcore/gui/widgets/platform_library_form.py`
- `fgcore/gui/widgets/table_utils.py`
- `fgcore/los/sut_platform_presets.py`
- `fgcore/los/rwr.py` (docstring)
- `fgcore/settings_store.py`
- `certification/code_walkthrough/INDEX.md`
- `.gitignore`
- `progress/HOW_TO_USE.md`
- `progress/PROGRESS_LOG.md`

**Docs created:** `docs/superpowers/plans/2026-12-10-attached-objects-c1-live-checklist.md`, `certification/code_walkthrough/attachment_detection.md`.

## Verify-script boilerplate (GUI tasks)

Every GUI verify script starts with this block (it is repeated in each task that needs it):

```python
import os, sys, tempfile
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")
```

`MainWindow` is constructed the way `SCRATCH\verify_workspace_smoke_t16.py` does it (read its first 120 lines for the exact constructor arguments and the `start_new_scenario(ScenarioInfo(...))` call), with `db_path=DB`.

---

### Task 1: Baseline capture, then the attachment data model

**Files:**
- Create: `fgcore/attachments/__init__.py`, `fgcore/attachments/model.py`
- Test: `verify_attachment_model_c1t1.py` (throwaway)
- Baseline: `SCRATCH\capture_baseline_c1.py`, output `SCRATCH\c1_baseline.json`

**Interfaces:**
- Consumes: `RADAR_PRESETS` (`fgcore/los/radar_presets.py`), `EOIR_SENSOR_PRESETS` (`fgcore/los/eoir_presets.py`).
- Produces (later tasks use these exact names):
  - `RF_FIELD_NAMES: tuple[str, ...]` (the 8 names, same order as `emitter_form.RF_FIELD_NAMES`)
  - `class AttachmentType(Enum)`: `RADAR = "radar"`, `SENSOR = "sensor"`, property `display_name` → `"Radar"`/`"Sensor"`
  - constants `FOV_CONIC, FOV_RECTANGULAR, POINT_FIXED, POINT_TARGETED, POINT_SPINNING, DETECT_GEOMETRY, DETECT_EOIR, TARGET_SUT`
  - `@dataclass RadarSettings(preset_id: str, rf: dict | None = None, facing_deg: float | None = None, sector_width_deg: float | None = None)`
  - `@dataclass SensorSettings(...)` with exactly the spec 1.2 fields and defaults
  - `@dataclass Attachment(type, name, enabled=True, radar=None, sensor=None, id=None, owner_marker_id=None)`
  - `target_marker_id(target_ref: str) -> int | None`
  - `attachment_to_dict(a) -> dict`, `attachment_from_dict(d) -> Attachment`
  - `radar_field_errors(s: RadarSettings) -> dict[str, str]`, `sensor_field_errors(s: SensorSettings) -> dict[str, str]`
  - `validate_attachment_dict(d: object, prefix: str) -> list[str]`
  - `legacy_attachments(radar_preset_id, eoir_sensor_preset_id, facing_deg, sector_width_deg, rf) -> list[Attachment]`
  - `default_attachment(type, radar_preset_id, eoir_preset_id, existing_names) -> Attachment`
  - `next_attachment_name(type, existing_names) -> str`
  - `radar_warnings(s: RadarSettings) -> list[str]`

- [ ] **Step 1: Capture the regression baseline (BEFORE touching any code)**

Write `SCRATCH\capture_baseline_c1.py`. Copy it into the worktree root and run it there on the **unmodified** branch (`git status` must show no changes under `fgcore/`). It writes `SCRATCH\c1_baseline.json`, which Task 4 compares against. The script is reused unchanged by Task 4, so it must only use APIs Task 4 keeps: `_on_emitter_added(lat, lon, kind, name, range_km, mast_height_agl_m, radar_preset_id, eoir_sensor_preset_id, facing_deg, sector_width_deg, radar_rf_params, altitude_ft=...)` and `_update_los_readings()`.

```python
import json, os, sys, tempfile, time
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "c1_baseline.json"

from fgcore.mapping.models import MarkerKind
# Build MainWindow and start a scenario exactly as verify_workspace_smoke_t16.py does
# (copy those lines here; db_path=DB).
...  # <- the implementer pastes the smoke test's MainWindow construction + start_new_scenario here

RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 0.0}
# Around Delhi (28.6N 77.2E), inside the bundled Delhi elevation grid the worktree falls back to.
PLACEMENTS = [
    ("F-omni-abstract", MarkerKind.EMITTER_STATIC, 28.70, 77.10, "Long-range search radar", "IR search and track", None, None, None),
    ("F-sector-rf", MarkerKind.EMITTER_STATIC, 28.50, 77.30, "Fire-control radar", None, 45.0, 90.0, RF),
    ("F-sector-behind", MarkerKind.EMITTER_STATIC, 28.62, 77.25, "Short-range acquisition radar", None, 200.0, 60.0, None),
    ("S-rf", MarkerKind.EMITTER_SHIP, 28.55, 77.05, "Fire-control radar", "Optical tracking station", 0.0, 360.0, RF),
    ("M-none", MarkerKind.EMITTER_MARINE, 28.65, 77.35, None, "IR search and track", None, None, None),
    ("A-abstract-eoir", MarkerKind.EMITTER_AIRBORNE, 28.80, 77.20, "Fire-control radar", "IR search and track", None, None, None),
    ("A-rf", MarkerKind.EMITTER_AIRBORNE, 28.40, 77.00, "Long-range search radar", None, None, None, RF),
]
ids = {}
for name, kind, lat, lon, radar, eoir, facing, sector, rf in PLACEMENTS:
    ids[name] = window._on_emitter_added(lat, lon, kind, name, 50.0, 10.0, radar, eoir, facing, sector, rf,
                                         altitude_ft=12000.0)
# SUT state: 28.60N 77.20E, 8000 ft, heading 30, fresh telemetry.
window._last_aircraft_position = (28.60, 77.20)
window._last_aircraft_altitude_ft = 8000.0
window._last_aircraft_heading_deg = 30.0
window._last_sut_sample_received_at = time.time()
window._update_los_readings()
result = {}
for name, marker_id in ids.items():
    result[name] = {
        "detection": window._sut_detection_by_marker_id.get(marker_id),
        "signal_dbm": window._signal_dbm_by_marker_id.get(marker_id),
        "sut_rwr": window._sut_rwr_by_marker_id.get(marker_id),
        "emitter_rwr": window._emitter_rwr_by_marker_id.get(marker_id),
        "eoir": window._eoir_by_marker_id.get(marker_id),
    }
OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
print("ALL_CHECKS_PASSED")
```

Before saving, replace the `...` line with the real construction lines from the smoke test. Run it with `python capture_baseline_c1.py "<SCRATCH>\c1_baseline.json"`. Check the printed values are not all `None`: at least one Detection % should be a number, and at least one RWR should be `true`. If every value is `None`, the window never got an elevation grid or SUT state. Fix the script (not the app) until real numbers appear, then delete it from the worktree root. The copy stays in `SCRATCH`.

- [ ] **Step 2: Write the failing test** `verify_attachment_model_c1t1.py` (worktree root):

```python
import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from fgcore.attachments.model import (
    RF_FIELD_NAMES, AttachmentType, RadarSettings, SensorSettings, Attachment, FOV_CONIC, FOV_RECTANGULAR,
    POINT_FIXED, POINT_TARGETED, POINT_SPINNING, DETECT_GEOMETRY, DETECT_EOIR, TARGET_SUT,
    attachment_to_dict, attachment_from_dict, radar_field_errors, sensor_field_errors, validate_attachment_dict,
    legacy_attachments, default_attachment, next_attachment_name, radar_warnings, target_marker_id,
)
from fgcore.gui.widgets.emitter_form import RF_FIELD_NAMES as FORM_RF
assert RF_FIELD_NAMES == FORM_RF
RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 0.0}

# legacy conversion
radar_only = legacy_attachments("Fire-control radar", None, 45.0, 90.0, RF)
assert len(radar_only) == 1 and radar_only[0].type is AttachmentType.RADAR and radar_only[0].name == "Radar 1"
assert radar_only[0].radar == RadarSettings("Fire-control radar", dict(RF), 45.0, 90.0) and radar_only[0].enabled
both = legacy_attachments("Long-range search radar", "IR search and track", None, None, None)
assert [a.name for a in both] == ["Radar 1", "Sensor 1"]
sensor = both[1].sensor
assert sensor.fov_shape == FOV_CONIC and sensor.cone_half_angle_deg == 180.0
assert sensor.pointing == POINT_TARGETED and sensor.target_ref == TARGET_SUT
assert sensor.detection == DETECT_EOIR and sensor.eoir_preset_id == "IR search and track"
assert sensor.min_range_km == 0.0 and sensor.max_range_km is None
assert legacy_attachments(None, None, None, None, None) == []
# an unknown preset is dropped, not converted
assert legacy_attachments("No such radar", "No such sensor", None, None, None) == []

# names
assert next_attachment_name(AttachmentType.RADAR, ["Radar 1", "Radar 3", "Sensor 2"]) == "Radar 2"
assert next_attachment_name(AttachmentType.SENSOR, []) == "Sensor 1"

# defaults
d = default_attachment(AttachmentType.RADAR, None, None, ["Radar 1"])
assert d.name == "Radar 2" and d.radar.preset_id == "Fire-control radar" and d.radar.rf is None
d = default_attachment(AttachmentType.SENSOR, None, "Optical tracking station", [])
assert d.sensor.detection == DETECT_EOIR and d.sensor.eoir_preset_id == "Optical tracking station"
assert d.sensor.cone_half_angle_deg == 15.0 and d.sensor.pointing == POINT_TARGETED
d = default_attachment(AttachmentType.SENSOR, None, None, [])
assert d.sensor.detection == DETECT_EOIR and d.sensor.eoir_preset_id == "IR search and track"

# dict round trip (id/owner are not part of the dict)
for a in both + radar_only:
    a.id, a.owner_marker_id = 7, 3
    data = attachment_to_dict(a)
    assert "id" not in data and "owner_marker_id" not in data
    assert validate_attachment_dict(data, "x") == [], validate_attachment_dict(data, "x")
    back = attachment_from_dict(data)
    assert back.id is None and back.owner_marker_id is None
    back.id, back.owner_marker_id = 7, 3
    assert back == a

# validation
assert radar_field_errors(RadarSettings("Fire-control radar")) == {}
assert "preset_id" in radar_field_errors(RadarSettings("Nope"))
bad_rf = dict(RF, pri_us=0.5)
assert "pri_us" in radar_field_errors(RadarSettings("Fire-control radar", bad_rf))
assert "frequency_mhz" in radar_field_errors(RadarSettings("Fire-control radar", dict(RF, frequency_mhz=0.0)))
assert "rf" in radar_field_errors(RadarSettings("Fire-control radar", {"frequency_mhz": 1.0}))
assert "sector_width_deg" in radar_field_errors(RadarSettings("Fire-control radar", None, 0.0, 0.0))
assert "sector_width_deg" in radar_field_errors(RadarSettings("Fire-control radar", None, 0.0, 361.0))
assert sensor_field_errors(SensorSettings()) == {}
assert "cone_half_angle_deg" in sensor_field_errors(SensorSettings(cone_half_angle_deg=0.0))
assert "horizontal_half_angle_deg" in sensor_field_errors(SensorSettings(fov_shape=FOV_RECTANGULAR, horizontal_half_angle_deg=0.0))
assert "max_range_km" in sensor_field_errors(SensorSettings(min_range_km=10.0, max_range_km=5.0))
assert "eoir_preset_id" in sensor_field_errors(SensorSettings(detection=DETECT_EOIR, eoir_preset_id=None))
assert "eoir_preset_id" in sensor_field_errors(SensorSettings(detection=DETECT_EOIR, eoir_preset_id="Nope"))
assert "target_ref" in sensor_field_errors(SensorSettings(target_ref="marker:abc"))
assert sensor_field_errors(SensorSettings(target_ref="marker:12")) == {}
assert target_marker_id("marker:12") == 12 and target_marker_id(TARGET_SUT) is None
assert "pointing" in sensor_field_errors(SensorSettings(pointing="wobble"))
assert "fixed_el_deg" in sensor_field_errors(SensorSettings(pointing=POINT_FIXED, fixed_el_deg=95.0))
assert validate_attachment_dict("nope", "a[0]") == ["a[0] is not a JSON object"]
errs = validate_attachment_dict({"type": "radar", "name": "R", "enabled": True,
                                 "radar": {"preset_id": "Fire-control radar", "rf": None,
                                           "facing_deg": True, "sector_width_deg": None}}, "a[0]")
assert any("facing_deg" in e for e in errs), errs
errs = validate_attachment_dict({"type": "laser", "name": "R", "enabled": True}, "a[0]")
assert any("type" in e for e in errs), errs
errs = validate_attachment_dict({"type": "radar", "name": "", "enabled": True,
                                 "radar": {"preset_id": "Fire-control radar"}}, "a[0]")
assert any("name" in e for e in errs), errs
errs = validate_attachment_dict({"type": "sensor", "name": "S", "enabled": 1, "sensor": {}}, "a[0]")
assert any("enabled" in e for e in errs), errs

# warnings: duty cycle above 50%
assert radar_warnings(RadarSettings("Fire-control radar")) == []
assert radar_warnings(RadarSettings("Fire-control radar", dict(RF, pulse_width_us=300.0)))  # 300/500 = 60%
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 3: Run it and confirm it fails**

Run: `python verify_attachment_model_c1t1.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.attachments'`.

- [ ] **Step 4: Write `fgcore/attachments/__init__.py`**

```python
"""Attached objects (Radar, Sensor) that a platform or the SUT carries -
see docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md."""
```

- [ ] **Step 5: Write `fgcore/attachments/model.py`**

```python
"""The attachment data model: what a Radar or Sensor attached to a
platform (or to the SUT) holds, how it is written to and read from a plain
dict (scenario files, the attachment library, the attachments table's
settings_json column), how its values are validated, and how the old flat
per-platform radar/EOIR fields convert into attachments.

Plain Python, no Qt: the database migration, the scenario loader, the
Properties forms and the detection module all import it. See
docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md, section 1.

Every validation rule lives in exactly one function here
(radar_field_errors, sensor_field_errors), returning field name ->
message. validate_attachment_dict first checks the JSON types, then builds
the settings objects and runs those same functions, so a scenario file, a
library file and a Properties form all reject the same values with the
same words."""

import math
import re
from dataclasses import dataclass, field
from enum import Enum

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS

RF_FIELD_NAMES = (
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us", "pri_us",
    "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
)

FOV_CONIC = "conic"
FOV_RECTANGULAR = "rectangular"
POINT_FIXED = "fixed"
POINT_TARGETED = "targeted"
POINT_SPINNING = "spinning"
DETECT_GEOMETRY = "geometry"
DETECT_EOIR = "eoir"
TARGET_SUT = "sut"
_TARGET_MARKER_PATTERN = re.compile(r"^marker:(\d+)$")

DEFAULT_RADAR_PRESET_ID = "Fire-control radar"
DEFAULT_EOIR_PRESET_ID = "IR search and track"
# Insert Default's sensor: a narrow cone pointed at its target. Legacy
# conversion uses 180 degrees instead (the whole sphere), which is how an
# old all-round EOIR preset behaved.
DEFAULT_SENSOR_HALF_ANGLE_DEG = 15.0
DUTY_CYCLE_WARNING = 0.5


class AttachmentType(Enum):
    RADAR = "radar"
    SENSOR = "sensor"

    @property
    def display_name(self) -> str:
        """The type's name in the GUI and the base of new names ("Radar 1")."""
        return {AttachmentType.RADAR: "Radar", AttachmentType.SENSOR: "Sensor"}[self]


@dataclass
class RadarSettings:
    """A monostatic search/track radar. preset_id is a RADAR_PRESETS key
    (it supplies Pfa and the abstract reference-range model). rf is None
    (abstract model) or a dict with all 8 RF_FIELD_NAMES keys (dBm link
    budget). facing_deg/sector_width_deg: None = all-round; on a ground or
    sea platform facing is a compass bearing, on an aircraft it is relative
    to the nose."""
    preset_id: str
    rf: dict | None = None
    facing_deg: float | None = None
    sector_width_deg: float | None = None


@dataclass
class SensorSettings:
    """A field-of-view sensor. Shape: a cone (cone_half_angle_deg, 180 =
    whole sphere) or an azimuth/elevation box (horizontal/vertical half
    angles). Pointing: fixed (fixed_az_deg/fixed_el_deg; azimuth is a
    compass bearing on ground and sea platforms, nose-relative on
    aircraft), targeted (always at target_ref: "sut", or "marker:<id>" for
    a sensor on the SUT) or spinning about the local vertical
    (spin_rate_deg_s at spin_el_deg). min/max_range_km limit where it can
    detect (max None = no limit). detection: "geometry" (seen = in view,
    in range and not behind terrain) or "eoir" (the Johnson-criteria EOIR
    model with eoir_preset_id, gated by the same view and range)."""
    fov_shape: str = FOV_CONIC
    cone_half_angle_deg: float = 180.0
    horizontal_half_angle_deg: float = 10.0
    vertical_half_angle_deg: float = 10.0
    pointing: str = POINT_TARGETED
    fixed_az_deg: float = 0.0
    fixed_el_deg: float = 0.0
    target_ref: str = TARGET_SUT
    spin_rate_deg_s: float = 36.0
    spin_el_deg: float = 0.0
    min_range_km: float = 0.0
    max_range_km: float | None = None
    detection: str = DETECT_GEOMETRY
    eoir_preset_id: str | None = None


@dataclass
class Attachment:
    """One attached Radar or Sensor. radar is set exactly when type is
    RADAR, sensor exactly when type is SENSOR. enabled: a radar is
    radiating (off = emission control: it neither detects nor is heard by
    any RWR), a sensor is active. owner_marker_id None = owned by the SUT.
    id and owner_marker_id come from the attachments table and are never
    written to a scenario or library dict."""
    type: AttachmentType
    name: str
    enabled: bool = True
    radar: RadarSettings | None = None
    sensor: SensorSettings | None = None
    id: int | None = None
    owner_marker_id: int | None = None


def target_marker_id(target_ref: str) -> int | None:
    """The marker id in a "marker:<id>" target reference, or None for
    "sut" (or anything else)."""
    match = _TARGET_MARKER_PATTERN.match(target_ref or "")
    return int(match.group(1)) if match else None


# -- dicts ---------------------------------------------------------------------

def attachment_to_dict(attachment: Attachment) -> dict:
    """Plain-JSON form: type, name, enabled and either "radar" or "sensor"
    with every settings field. id and owner_marker_id are left out (they
    belong to the database, not to the file)."""
    data = {"type": attachment.type.value, "name": attachment.name, "enabled": attachment.enabled}
    if attachment.type is AttachmentType.RADAR:
        radar = attachment.radar
        data["radar"] = {
            "preset_id": radar.preset_id, "rf": dict(radar.rf) if radar.rf is not None else None,
            "facing_deg": radar.facing_deg, "sector_width_deg": radar.sector_width_deg,
        }
    else:
        data["sensor"] = dict(vars(attachment.sensor))
    return data


def attachment_from_dict(data: dict) -> Attachment:
    """The inverse of attachment_to_dict. Call validate_attachment_dict
    first: this assumes the dict is valid. Missing optional settings keys
    take SensorSettings'/RadarSettings' defaults."""
    kind = AttachmentType(data["type"])
    if kind is AttachmentType.RADAR:
        radar_data = data["radar"]
        rf = radar_data.get("rf")
        return Attachment(
            type=kind, name=data["name"], enabled=data["enabled"],
            radar=RadarSettings(
                preset_id=radar_data["preset_id"], rf=dict(rf) if rf is not None else None,
                facing_deg=radar_data.get("facing_deg"), sector_width_deg=radar_data.get("sector_width_deg"),
            ),
        )
    known = SensorSettings.__dataclass_fields__
    return Attachment(
        type=kind, name=data["name"], enabled=data["enabled"],
        sensor=SensorSettings(**{key: value for key, value in data["sensor"].items() if key in known}),
    )


# -- validation ----------------------------------------------------------------

def _is_number(value) -> bool:
    """True for an int or float that is finite. bool is an int subclass in
    Python, so it is rejected explicitly."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def radar_field_errors(settings: RadarSettings) -> dict[str, str]:
    """Field name -> message for every invalid radar value. Rules: the
    preset must exist; rf is None or has all 8 numeric RF fields, with
    frequency and pulse width above 0 and PRI longer than the pulse width
    (a pulse can't outlast its own repetition interval); sector width,
    when set, is above 0 and at most 360."""
    errors: dict[str, str] = {}
    if settings.preset_id not in RADAR_PRESETS:
        errors["preset_id"] = f"Unknown radar type {settings.preset_id!r}."
    rf = settings.rf
    if rf is not None:
        if set(rf) != set(RF_FIELD_NAMES) or not all(_is_number(rf[name]) for name in RF_FIELD_NAMES):
            errors["rf"] = "Real RF values need all 8 numbers (or none)."
        else:
            if rf["frequency_mhz"] <= 0:
                errors["frequency_mhz"] = "Frequency must be above 0 MHz."
            if rf["pulse_width_us"] <= 0:
                errors["pulse_width_us"] = "Pulse width must be above 0 µs."
            if rf["pri_us"] <= rf["pulse_width_us"]:
                errors["pri_us"] = "PRI must be longer than the pulse width."
    if settings.facing_deg is not None and not _is_number(settings.facing_deg):
        errors["facing_deg"] = "Facing must be a number."
    if settings.sector_width_deg is not None and not (
        _is_number(settings.sector_width_deg) and 0 < settings.sector_width_deg <= 360
    ):
        errors["sector_width_deg"] = "Sector width must be above 0° and at most 360°."
    return errors


def sensor_field_errors(settings: SensorSettings) -> dict[str, str]:
    """Field name -> message for every invalid sensor value: known shape,
    pointing and detection keywords; half angles above 0 and at most 180;
    elevations between -90 and 90; a valid target reference; ranges at or
    above 0 with max above min; an existing EOIR preset when detection is
    "eoir"."""
    errors: dict[str, str] = {}
    if settings.fov_shape not in (FOV_CONIC, FOV_RECTANGULAR):
        errors["fov_shape"] = "Field of view must be conic or rectangular."
    for name in ("cone_half_angle_deg", "horizontal_half_angle_deg", "vertical_half_angle_deg"):
        value = getattr(settings, name)
        if not (_is_number(value) and 0 < value <= 180):
            errors[name] = "Half angle must be above 0° and at most 180°."
    if settings.pointing not in (POINT_FIXED, POINT_TARGETED, POINT_SPINNING):
        errors["pointing"] = "Pointing must be fixed, targeted or spinning."
    for name in ("fixed_el_deg", "spin_el_deg"):
        value = getattr(settings, name)
        if not (_is_number(value) and -90 <= value <= 90):
            errors[name] = "Elevation must be between -90° and 90°."
    for name in ("fixed_az_deg", "spin_rate_deg_s"):
        if not _is_number(getattr(settings, name)):
            errors[name] = "Must be a number."
    if settings.target_ref != TARGET_SUT and target_marker_id(settings.target_ref) is None:
        errors["target_ref"] = "Target must be the SUT or a platform."
    if not (_is_number(settings.min_range_km) and settings.min_range_km >= 0):
        errors["min_range_km"] = "Minimum range must be 0 km or more."
    if settings.max_range_km is not None and not (
        _is_number(settings.max_range_km) and _is_number(settings.min_range_km)
        and settings.max_range_km > settings.min_range_km
    ):
        errors["max_range_km"] = "Maximum range must be greater than the minimum range."
    if settings.detection not in (DETECT_GEOMETRY, DETECT_EOIR):
        errors["detection"] = "Detection must be geometry only or EOIR."
    elif settings.detection == DETECT_EOIR and settings.eoir_preset_id not in EOIR_SENSOR_PRESETS:
        errors["eoir_preset_id"] = "Choose an EOIR sensor type."
    return errors


def validate_attachment_dict(data: object, prefix: str) -> list[str]:
    """Every problem in one attachment dict (a scenario file entry or a
    library file's "attachment"), each message starting with prefix.
    Never raises. Checks JSON types first (so a string where a number
    belongs is reported, not crashed on), then runs radar_field_errors/
    sensor_field_errors on the built settings."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    type_value = data.get("type")
    if type_value not in (AttachmentType.RADAR.value, AttachmentType.SENSOR.value):
        return [f"{prefix}: unknown type {type_value!r}"]
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        errors.append(f"{prefix}: missing or empty 'name'")
    if not isinstance(data.get("enabled"), bool):
        errors.append(f"{prefix}: 'enabled' must be true or false")
    if type_value == AttachmentType.RADAR.value:
        radar = data.get("radar")
        if not isinstance(radar, dict):
            return errors + [f"{prefix}: missing 'radar' object"]
        if not isinstance(radar.get("preset_id"), str):
            return errors + [f"{prefix}.radar: missing or non-string 'preset_id'"]
        for name in ("facing_deg", "sector_width_deg"):
            if radar.get(name) is not None and not _is_number(radar[name]):
                errors.append(f"{prefix}.radar: '{name}' must be numeric if present")
        rf = radar.get("rf")
        if rf is not None and not isinstance(rf, dict):
            errors.append(f"{prefix}.radar: 'rf' must be an object or null")
        if errors:
            return errors
        settings = RadarSettings(radar["preset_id"], rf, radar.get("facing_deg"), radar.get("sector_width_deg"))
        errors.extend(f"{prefix}.radar: {message}" for message in radar_field_errors(settings).values())
        return errors
    sensor = data.get("sensor")
    if not isinstance(sensor, dict):
        return errors + [f"{prefix}: missing 'sensor' object"]
    known = SensorSettings.__dataclass_fields__
    for key, value in sensor.items():
        if key not in known:
            continue
        default = known[key].default
        if isinstance(default, str) and not isinstance(value, str):
            errors.append(f"{prefix}.sensor: '{key}' must be text")
        elif isinstance(default, float) and not _is_number(value):
            errors.append(f"{prefix}.sensor: '{key}' must be numeric")
        elif key == "max_range_km" and value is not None and not _is_number(value):
            errors.append(f"{prefix}.sensor: 'max_range_km' must be numeric or null")
        elif key == "eoir_preset_id" and value is not None and not isinstance(value, str):
            errors.append(f"{prefix}.sensor: 'eoir_preset_id' must be text or null")
    if errors:
        return errors
    settings = SensorSettings(**{key: value for key, value in sensor.items() if key in known})
    errors.extend(f"{prefix}.sensor: {message}" for message in sensor_field_errors(settings).values())
    return errors


def radar_warnings(settings: RadarSettings) -> list[str]:
    """Allowed but suspicious values, shown under the form without
    blocking OK: a duty cycle (pulse width / PRI) above 50%."""
    rf = settings.rf
    if rf is None or not rf.get("pri_us"):
        return []
    duty = rf["pulse_width_us"] / rf["pri_us"]
    if duty > DUTY_CYCLE_WARNING:
        return [f"Duty cycle is {duty:.0%} - pulsed radars are usually far below 50%."]
    return []


# -- construction ----------------------------------------------------------------

def next_attachment_name(kind: AttachmentType, existing_names) -> str:
    """"Radar 1", "Radar 2", ...: the type's name plus the lowest number
    not already used on the same owner."""
    taken = set(existing_names)
    number = 1
    while f"{kind.display_name} {number}" in taken:
        number += 1
    return f"{kind.display_name} {number}"


def legacy_attachments(
    radar_preset_id: str | None, eoir_sensor_preset_id: str | None,
    facing_deg: float | None, sector_width_deg: float | None, rf: dict | None,
) -> list[Attachment]:
    """Converts one platform's old flat fields (database columns, a
    version 1 scenario entry, the Add Emitter dialog's values) into
    attachments that behave exactly as before. A known radar preset
    becomes "Radar 1" (its RF values, facing and sector carried over). A
    known EOIR preset becomes "Sensor 1": a whole-sphere cone (180°)
    targeted at the SUT with EOIR detection, which is how an old all-round
    EOIR preset behaved. Unknown preset names are dropped, as the old
    scenario loader dropped them."""
    attachments = []
    if radar_preset_id in RADAR_PRESETS:
        attachments.append(Attachment(
            type=AttachmentType.RADAR, name="Radar 1",
            radar=RadarSettings(radar_preset_id, dict(rf) if rf is not None else None, facing_deg, sector_width_deg),
        ))
    if eoir_sensor_preset_id in EOIR_SENSOR_PRESETS:
        attachments.append(Attachment(
            type=AttachmentType.SENSOR, name="Sensor 1",
            sensor=SensorSettings(
                fov_shape=FOV_CONIC, cone_half_angle_deg=180.0, pointing=POINT_TARGETED, target_ref=TARGET_SUT,
                detection=DETECT_EOIR, eoir_preset_id=eoir_sensor_preset_id,
            ),
        ))
    return attachments


def default_attachment(
    kind: AttachmentType, radar_preset_id: str | None, eoir_preset_id: str | None, existing_names,
) -> Attachment:
    """Insert Default: a radar with the owner type's Platform Library radar
    preset (or DEFAULT_RADAR_PRESET_ID), abstract model, all-round; or a
    sensor with a 15° cone targeted at the SUT using the type's EOIR preset
    (or DEFAULT_EOIR_PRESET_ID). Named with next_attachment_name."""
    name = next_attachment_name(kind, existing_names)
    if kind is AttachmentType.RADAR:
        preset = radar_preset_id if radar_preset_id in RADAR_PRESETS else DEFAULT_RADAR_PRESET_ID
        return Attachment(type=kind, name=name, radar=RadarSettings(preset))
    preset = eoir_preset_id if eoir_preset_id in EOIR_SENSOR_PRESETS else DEFAULT_EOIR_PRESET_ID
    return Attachment(type=kind, name=name, sensor=SensorSettings(
        cone_half_angle_deg=DEFAULT_SENSOR_HALF_ANGLE_DEG, pointing=POINT_TARGETED, target_ref=TARGET_SUT,
        detection=DETECT_EOIR, eoir_preset_id=preset,
    ))
```

(The unused `field` import must not be left in: remove `field` from the `dataclasses` import if nothing uses it.)

- [ ] **Step 6: Run the test**

Run: `python verify_attachment_model_c1t1.py`
Expected: `ALL_CHECKS_PASSED`. Copy it to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 7: Commit**

```bash
git add fgcore/attachments/__init__.py fgcore/attachments/model.py
git commit -m "feat(attachments): attachment data model - Radar/Sensor settings, dict round trip, validation, legacy conversion

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Attachment detection maths

**Files:**
- Create: `fgcore/los/attachment_detection.py`
- Test: `verify_attachment_detection_c1t2.py` (throwaway)

**Interfaces:**
- Consumes (Task 1): `Attachment`, `AttachmentType`, `RadarSettings`, `SensorSettings`, the `FOV_*`/`POINT_*`/`DETECT_*` constants.
- Consumes (existing):
  - `fgcore.los.detection`: `compute_detection_probability`, `compute_detection_probability_from_rf`, `radar_equation_constant`, `required_snr_for_pd`, `wavelength_m`, `receiver_noise_floor_dbm`.
  - `fgcore.los.eoir.check_eoir_detection`.
  - `fgcore.los.rwr.check_rwr_detection`.
  - `fgcore.los.engine.check_access_straight_line`, `AccessReading`.
  - `fgcore.los.rcs_presets.RcsPreset`, `rcs_at_aspect`.
  - `fgcore.mapping.geo.initial_bearing_deg`, `bearing_within_sector`, `angle_diff_deg`, `haversine_distance_km`.
- Produces:
  - `@dataclass EndState(lat, lon, height_m, heading_deg: float | None, is_airborne: bool)`
  - `@dataclass AttachmentResult(detected: bool, pd: float | None, signal_dbm: float | None, reason: str)`
  - reason constants: `REASON_DETECTED = "detected"`, `REASON_OFF = "off"`, `REASON_SECTOR = "out of sector"`, `REASON_FOV = "outside field of view"`, `REASON_TERRAIN = "below horizon / terrain"`, `REASON_MAX_RANGE = "beyond max range"`, `REASON_MIN_RANGE = "inside min range"`, `REASON_PD = "too far for Pd"`, `REASON_UNKNOWN = "unknown preset"`, `REASON_NO_TARGET = "target not found"`, `REASON_NO_SIGNATURE = "no target signature"`
  - `target_az_el_range(observer: EndState, target: EndState) -> tuple[float, float, float]` (azimuth°, elevation°, slant km)
  - `mean_rcs_m2(preset: RcsPreset) -> float`
  - `rcs_toward(preset: RcsPreset, target: EndState, observer: EndState) -> float`
  - `radar_detects(radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset, reading: AccessReading) -> AttachmentResult`
  - `rwr_hears(receiver: EndState, transmitter: EndState, radar: Attachment, elevation_grid, ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None) -> bool`
  - `sensor_boresight(sensor: Attachment, observer: EndState, now_s: float, ref_az_el: tuple[float, float] | None) -> tuple[float, float] | None`
  - `in_fov(settings: SensorSettings, boresight_az_el: tuple[float, float], target_az_el: tuple[float, float]) -> bool`
  - `sensor_detects(sensor: Attachment, observer: EndState, target: EndState, target_ir: EoirSignaturePreset | None, elevation_grid, now_s: float, ref_az_el: tuple[float, float] | None) -> AttachmentResult`
  - `range_at_pd(radar: RadarSettings, rcs_m2: float, pd: float) -> float` (km)
  - `eoir_range_at_pd(sensor_preset_id: str, signature: EoirSignaturePreset, pd: float = 0.5) -> float | None` (km)
  - `@dataclass AttachmentReadout(pd: float | None, signal_dbm: float | None, heard_by_sut: bool | None, detected: bool, reason: str)`
  - `@dataclass PlatformCombined(detection_pd: float | None, signal_dbm: float | None, eoir_pd: float | None, sensor_seen: bool | None, sut_rwr: bool | None)`
  - `combine_platform(attachments: list[Attachment], readouts: dict[int, AttachmentReadout]) -> PlatformCombined`
  - `fov_wedge(attachment: Attachment, observer: EndState, now_s: float, ref_az_el) -> tuple[float, float] | None` returning (centre azimuth°, half width°) of the map wedge, or None for all-round

- [ ] **Step 1: Write the failing test** `verify_attachment_detection_c1t2.py`:

```python
import math, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from fgcore.attachments.model import (
    Attachment, AttachmentType, RadarSettings, SensorSettings, FOV_CONIC, FOV_RECTANGULAR,
    POINT_FIXED, POINT_TARGETED, POINT_SPINNING, DETECT_GEOMETRY, DETECT_EOIR,
)
from fgcore.los import attachment_detection as ad
from fgcore.los.detection import (
    compute_detection_probability, compute_detection_probability_from_rf, radar_equation_constant,
)
from fgcore.los.engine import AccessReading
from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS, rcs_at_aspect

class Flat:  # sea-level smooth earth, the ElevationGrid interface check_access_straight_line uses
    def has_coverage(self, lat, lon): return True
    def height_m(self, lat, lon): return 0.0
FLAT = Flat()
RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 0.0}

def radar(preset="Fire-control radar", rf=None, facing=None, sector=None, enabled=True):
    return Attachment(AttachmentType.RADAR, "Radar 1", enabled, radar=RadarSettings(preset, rf, facing, sector), id=1)
def sensor(**kw):
    enabled = kw.pop("enabled", True)
    return Attachment(AttachmentType.SENSOR, "Sensor 1", enabled, sensor=SensorSettings(**kw), id=2)

ground = ad.EndState(28.0, 77.0, 10.0, None, False)
plane = ad.EndState(28.2, 77.0, 3000.0, 180.0, True)  # due north of ground, heading south (nose-on)
reading = AccessReading(visible=True, elevation_deg=1.0, azimuth_deg=0.0, slant_range_km=22.4)
fighter = RCS_PRESETS["Small fighter"]

# radar, abstract path == the old engine
res = ad.radar_detects(radar(), ground, plane, fighter, reading)
k = radar_equation_constant(150.0, 1.0, 1e-6)
rcs = rcs_at_aspect(fighter, 0.0)  # plane flies straight at the radar
expected = compute_detection_probability(22.4, rcs, k, 1e-6)
assert abs(res.pd - expected) < 1e-12 and res.signal_dbm is None
assert res.detected == (expected >= 0.5)
assert res.reason in (ad.REASON_DETECTED, ad.REASON_PD)
# radar, RF path == the old engine
res = ad.radar_detects(radar(rf=RF), ground, plane, fighter, reading)
pd, sig = compute_detection_probability_from_rf(22.4, rcs, 1e-6, 80.0, 38.0, 9500.0, 1.0, 4.0, 0.0)
assert abs(res.pd - pd) < 1e-12 and abs(res.signal_dbm - sig) < 1e-9
# gates
assert ad.radar_detects(radar(enabled=False), ground, plane, fighter, reading).reason == ad.REASON_OFF
blocked = AccessReading(visible=False, elevation_deg=1.0, azimuth_deg=0.0, slant_range_km=22.4)
r = ad.radar_detects(radar(), ground, plane, fighter, blocked)
assert r.pd == 0.0 and not r.detected and r.reason == ad.REASON_TERRAIN and r.signal_dbm is None
r = ad.radar_detects(radar(facing=180.0, sector=90.0), ground, plane, fighter, reading)  # plane is north, radar faces south
assert r.pd == 0.0 and r.reason == ad.REASON_SECTOR
assert ad.radar_detects(radar(facing=0.0, sector=90.0), ground, plane, fighter, reading).pd > 0.0
# airborne observer: facing is nose-relative (heading 180 + facing 180 = north)
south_plane = ad.EndState(27.8, 77.0, 3000.0, 180.0, True)
ground_rcs = RCS_PRESETS["Bomber/Transport"]
# heading 180 (south) + facing 180 = compass 0 (north): the ground site, due north, is inside
assert ad.radar_detects(radar(facing=180.0, sector=60.0), south_plane, ground, ground_rcs, reading).reason != ad.REASON_SECTOR
# facing 0 = along the nose (south): the ground site behind it is outside
assert ad.radar_detects(radar(facing=0.0, sector=60.0), south_plane, ground, ground_rcs, reading).reason == ad.REASON_SECTOR
# unknown preset
assert ad.radar_detects(radar(preset="Nope"), ground, plane, fighter, reading).pd is None

# sensors: geometry mode, flat ground
s_target = ad.EndState(28.1, 77.0, 3000.0, 0.0, True)  # due north, about 11 km, above
az, el, slant = ad.target_az_el_range(ground, s_target)
assert abs(az) < 0.5 or abs(az - 360) < 0.5
assert 10.0 < el < 20.0 and 11.0 < slant < 12.0
r = ad.sensor_detects(sensor(), ground, s_target, None, FLAT, 0.0, (az, el))
assert r.detected and r.pd is None and r.reason == ad.REASON_DETECTED
assert ad.sensor_detects(sensor(enabled=False), ground, s_target, None, FLAT, 0.0, (az, el)).reason == ad.REASON_OFF
assert ad.sensor_detects(sensor(max_range_km=5.0), ground, s_target, None, FLAT, 0.0, (az, el)).reason == ad.REASON_MAX_RANGE
assert ad.sensor_detects(sensor(min_range_km=20.0), ground, s_target, None, FLAT, 0.0, (az, el)).reason == ad.REASON_MIN_RANGE
# targeted at a reference that is missing
assert ad.sensor_detects(sensor(), ground, s_target, None, FLAT, 0.0, None).reason == ad.REASON_NO_TARGET
# fixed pointing: looking east misses a target due north with a 10 deg cone
east = sensor(pointing=POINT_FIXED, fixed_az_deg=90.0, fixed_el_deg=15.0, cone_half_angle_deg=10.0)
assert ad.sensor_detects(east, ground, s_target, None, FLAT, 0.0, None).reason == ad.REASON_FOV
north = sensor(pointing=POINT_FIXED, fixed_az_deg=0.0, fixed_el_deg=el, cone_half_angle_deg=10.0)
assert ad.sensor_detects(north, ground, s_target, None, FLAT, 0.0, None).detected
# fixed on an aircraft is nose-relative: heading 270 + az 90 = north
west_plane = ad.EndState(28.0, 77.0, 3000.0, 270.0, True)
up = ad.EndState(28.1, 77.0, 3000.0, 0.0, True)
a2, e2, _ = ad.target_az_el_range(west_plane, up)
nose_right = sensor(pointing=POINT_FIXED, fixed_az_deg=90.0, fixed_el_deg=e2, cone_half_angle_deg=5.0)
assert ad.sensor_boresight(nose_right, west_plane, 0.0, None) == (0.0, e2)
assert ad.sensor_detects(nose_right, west_plane, up, None, FLAT, 0.0, None).detected
# spinning: 36 deg/s -> az 0 at t=0, 90 at t=2.5 s
spin = sensor(pointing=POINT_SPINNING, spin_rate_deg_s=36.0, spin_el_deg=0.0)
assert ad.sensor_boresight(spin, ground, 0.0, None) == (0.0, 0.0)
assert ad.sensor_boresight(spin, ground, 2.5, None) == (90.0, 0.0)
assert ad.sensor_boresight(spin, ground, 12.5, None) == (90.0, 0.0)  # wraps after a full turn (10 s)
# in_fov: conic and rectangular, including the 0/360 wrap
cone = SensorSettings(fov_shape=FOV_CONIC, cone_half_angle_deg=10.0)
assert ad.in_fov(cone, (355.0, 0.0), (4.0, 0.0)) and not ad.in_fov(cone, (355.0, 0.0), (10.0, 0.0))
assert ad.in_fov(SensorSettings(cone_half_angle_deg=180.0), (0.0, 0.0), (180.0, -60.0))
box = SensorSettings(fov_shape=FOV_RECTANGULAR, horizontal_half_angle_deg=20.0, vertical_half_angle_deg=5.0)
assert ad.in_fov(box, (350.0, 0.0), (8.0, 4.0)) and not ad.in_fov(box, (350.0, 0.0), (8.0, 6.0))
assert not ad.in_fov(box, (350.0, 0.0), (15.0, 0.0))

# EOIR mode == the old check_eoir_detection when the gates all pass
from fgcore.los.eoir import check_eoir_detection
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
sig = EOIR_SIGNATURE_PRESETS["Large aircraft"]
eo = sensor(detection=DETECT_EOIR, eoir_preset_id="IR search and track")
r = ad.sensor_detects(eo, ground, s_target, sig, FLAT, 0.0, (az, el))
old = check_eoir_detection(28.0, 77.0, 10.0, 28.1, 77.0, 3000.0, EOIR_SENSOR_PRESETS["IR search and track"], sig, FLAT)
assert abs(r.pd - old.detection_probability) < 1e-12 and r.detected == old.detected
# EOIR mode gated out by the field of view is a computed 0.0, not None
r = ad.sensor_detects(sensor(detection=DETECT_EOIR, eoir_preset_id="IR search and track", pointing=POINT_FIXED,
                            fixed_az_deg=180.0, cone_half_angle_deg=10.0), ground, s_target, sig, FLAT, 0.0, None)
assert r.pd == 0.0 and r.reason == ad.REASON_FOV
assert ad.sensor_detects(eo, ground, s_target, None, FLAT, 0.0, (az, el)).reason == ad.REASON_NO_SIGNATURE

# RWR: airborne receiver == check_rwr_detection; ground receiver == the old gate
from fgcore.los.rwr import check_rwr_detection
expected = check_rwr_detection(28.2, 77.0, 3000.0, 180.0, 28.0, 77.0, 10.0, RADAR_PRESETS["Fire-control radar"], FLAT).detected
assert ad.rwr_hears(plane, ground, radar(), FLAT) == expected
assert ad.rwr_hears(plane, ground, radar(enabled=False), FLAT) is False
assert ad.rwr_hears(plane, ground, radar(preset="Nope"), FLAT) is False
near = AccessReading(visible=True, elevation_deg=1.0, azimuth_deg=0.0, slant_range_km=100.0)
far = AccessReading(visible=True, elevation_deg=1.0, azimuth_deg=0.0, slant_range_km=300.0)  # beyond FCR's 280 km
assert ad.rwr_hears(ground, plane, radar(), FLAT, ground_reading=near) is True
assert ad.rwr_hears(ground, plane, radar(), FLAT, ground_reading=far) is False
assert ad.rwr_hears(ground, plane, radar(), FLAT, ground_reading=blocked) is False
assert ad.rwr_hears(ground, plane, radar(), FLAT, ground_reading=near, receiver_sector=(180.0, 90.0)) is False
assert ad.rwr_hears(ground, plane, radar(), FLAT, ground_reading=near, receiver_sector=(0.0, 90.0)) is True

# range at Pd: feeding the answer back gives the same Pd (both paths)
for settings in (RadarSettings("Fire-control radar"), RadarSettings("Fire-control radar", RF)):
    for target_pd in (0.5, 0.9):
        r_km = ad.range_at_pd(settings, 5.0, target_pd)
        if settings.rf is None:
            back = compute_detection_probability(r_km, 5.0, radar_equation_constant(150.0, 1.0, 1e-6), 1e-6)
        else:
            back, _ = compute_detection_probability_from_rf(r_km, 5.0, 1e-6, *(RF[n] for n in (
                "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz")), RF["receiver_bandwidth_mhz"],
                RF["noise_figure_db"], RF["system_losses_db"])
        assert abs(back - target_pd) < 1e-9, (settings, target_pd, back)
# abstract model at the reference point: 1 m^2 at Pd 0.5 is the preset's 150 km
assert abs(ad.range_at_pd(RadarSettings("Fire-control radar"), 1.0, 0.5) - 150.0) < 1e-6
assert ad.range_at_pd(RadarSettings("Fire-control radar"), 1.0, 0.9) < 150.0
eo_range = ad.eoir_range_at_pd("IR search and track", sig, 0.5)
assert eo_range is not None and 5.0 < eo_range < 300.0

# mean RCS over aspect (trapezoid): a flat curve is its own mean
from fgcore.los.rcs_presets import RcsPreset
assert abs(ad.mean_rcs_m2(RcsPreset("flat", [(0.0, 2.0), (90.0, 2.0), (180.0, 2.0)])) - 2.0) < 1e-12
assert abs(ad.mean_rcs_m2(RcsPreset("ramp", [(0.0, 0.0), (180.0, 2.0)])) - 1.0) < 1e-12
assert ad.rcs_toward(fighter, ground, plane) == ad.mean_rcs_m2(fighter)  # ground target: no heading

# combining a platform's attachments
r1 = Attachment(AttachmentType.RADAR, "Radar 1", radar=RadarSettings("Fire-control radar"), id=11)
r2 = Attachment(AttachmentType.RADAR, "Radar 2", radar=RadarSettings("Fire-control radar"), id=12)
s1 = Attachment(AttachmentType.SENSOR, "Sensor 1", sensor=SensorSettings(detection=DETECT_EOIR, eoir_preset_id="IR search and track"), id=13)
s2 = Attachment(AttachmentType.SENSOR, "Sensor 2", sensor=SensorSettings(), id=14)
readouts = {
    11: ad.AttachmentReadout(0.3, -90.0, False, False, ad.REASON_PD),
    12: ad.AttachmentReadout(0.7, -80.0, True, True, ad.REASON_DETECTED),
    13: ad.AttachmentReadout(0.4, None, None, False, ad.REASON_PD),
    14: ad.AttachmentReadout(None, None, None, True, ad.REASON_DETECTED),
}
c = ad.combine_platform([r1, r2, s1, s2], readouts)
assert (c.detection_pd, c.signal_dbm, c.eoir_pd, c.sensor_seen, c.sut_rwr) == (0.7, -80.0, 0.4, True, True)
c = ad.combine_platform([], {})
assert (c.detection_pd, c.signal_dbm, c.eoir_pd, c.sensor_seen, c.sut_rwr) == (None, None, None, None, None)
c = ad.combine_platform([r1], {11: ad.AttachmentReadout(None, None, False, False, ad.REASON_OFF)})
assert c.detection_pd is None and c.sut_rwr is False

# map wedges
assert ad.fov_wedge(radar(), ground, 0.0, None) is None  # all-round
assert ad.fov_wedge(radar(facing=90.0, sector=60.0), ground, 0.0, None) == (90.0, 30.0)
assert ad.fov_wedge(radar(facing=90.0, sector=360.0), ground, 0.0, None) is None
assert ad.fov_wedge(radar(facing=90.0, sector=60.0), west_plane, 0.0, None) == (0.0, 30.0)  # nose-relative
assert ad.fov_wedge(sensor(), ground, 0.0, (10.0, 0.0)) is None  # 180 deg cone
assert ad.fov_wedge(sensor(cone_half_angle_deg=15.0), ground, 0.0, (10.0, 0.0)) == (10.0, 15.0)
assert ad.fov_wedge(sensor(fov_shape=FOV_RECTANGULAR, horizontal_half_angle_deg=20.0, pointing=POINT_SPINNING,
                           spin_rate_deg_s=36.0), ground, 2.5, None) == (90.0, 20.0)
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_attachment_detection_c1t2.py`
Expected: `ImportError` (no `attachment_detection` module).

- [ ] **Step 3: Write `fgcore/los/attachment_detection.py`**

```python
"""Detection results for attached Radars and Sensors - the only place
they are computed. See docs/superpowers/specs/2026-12-10-attached-objects-
c1-design.md, section 2.

This module adds no new physics. It decides which existing, unchanged
function applies to one attachment and one observer/target pair, and
applies the attachment's own gates (on/off, radar sector, sensor field of
view and range limits) in front of it:
- radar_detects: the monostatic radar Pd (fgcore.los.detection's abstract
  reference-range model, or its dBm link budget when the radar has real
  RF values), after terrain line of sight and the radar's sector.
- rwr_hears: one-way RWR intercept of a radiating radar
  (fgcore.los.rwr.check_rwr_detection for an airborne receiver; for a
  ground or sea receiver, terrain line of sight AND its sector AND the
  transmitter's intercept range - the same gate MainWindow used before).
- sensor_detects: field of view and range gates, then either terrain line
  of sight (geometry only) or fgcore.los.eoir.check_eoir_detection (EOIR).
Every result carries a reason, shown as the results table's tooltip.

EndState is one side of a check. heading_deg is None for a ground or sea
platform; on an aircraft, a radar's facing and a fixed sensor's azimuth
are relative to the nose (heading + value), elsewhere they are compass
bearings. Plain Python, no Qt."""

import math
from dataclasses import dataclass
from functools import lru_cache

from fgcore.attachments.model import (
    DETECT_EOIR, FOV_CONIC, POINT_FIXED, POINT_SPINNING, POINT_TARGETED, Attachment, AttachmentType,
    RadarSettings, SensorSettings,
)
from fgcore.los.detection import (
    compute_detection_probability, compute_detection_probability_from_rf, radar_equation_constant,
    receiver_noise_floor_dbm, required_snr_for_pd, wavelength_m,
)
from fgcore.los.engine import AccessReading, check_access_straight_line
from fgcore.los.eoir import check_eoir_detection
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EoirSignaturePreset
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RcsPreset, rcs_at_aspect
from fgcore.los.rwr import check_rwr_detection
from fgcore.mapping.geo import angle_diff_deg, bearing_within_sector, haversine_distance_km, initial_bearing_deg

REASON_DETECTED = "detected"
REASON_OFF = "off"
REASON_SECTOR = "out of sector"
REASON_FOV = "outside field of view"
REASON_TERRAIN = "below horizon / terrain"
REASON_MAX_RANGE = "beyond max range"
REASON_MIN_RANGE = "inside min range"
REASON_PD = "too far for Pd"
REASON_UNKNOWN = "unknown preset"
REASON_NO_TARGET = "target not found"
REASON_NO_SIGNATURE = "no target signature"

# Bisection bounds and fixed heights for eoir_range_at_pd: both ends at
# 1000 m over a sea-level smooth earth, where the radio horizon (about
# 226 km between the two) is beyond any EOIR preset's range.
_EOIR_SEARCH_HEIGHT_M = 1000.0
_EOIR_SEARCH_MIN_KM = 0.01
_EOIR_SEARCH_MAX_KM = 1000.0
_KM_PER_DEG_LON_AT_EQUATOR = 111.32


@dataclass
class EndState:
    lat: float
    lon: float
    height_m: float
    heading_deg: float | None
    is_airborne: bool


@dataclass
class AttachmentResult:
    """detected: the yes/no answer. pd: the probability when the
    attachment has a probability model (radar, EOIR sensor), else None
    (geometry-only sensor, or the attachment is off/unknown). A gate that
    blocks a radar or EOIR sensor gives a computed 0.0, the same "hard no"
    the old engine reported for an occluded reading. signal_dbm: received
    power, only for a radar with real RF values that got past its gates."""
    detected: bool
    pd: float | None
    signal_dbm: float | None
    reason: str


@dataclass
class AttachmentReadout:
    """One attachment's numbers for the results table: its own detection
    of the SUT (pd, signal, detected, reason) and, for a radar, whether
    the SUT's RWR hears it (None for a sensor)."""
    pd: float | None
    signal_dbm: float | None
    heard_by_sut: bool | None
    detected: bool
    reason: str


@dataclass
class PlatformCombined:
    """A platform's combined row (ruling 5 of the plan)."""
    detection_pd: float | None
    signal_dbm: float | None
    eoir_pd: float | None
    sensor_seen: bool | None
    sut_rwr: bool | None


def _nose_relative(value_deg: float, observer: EndState) -> float:
    """value_deg as a compass bearing: heading + value on an aircraft with
    a known heading, unchanged otherwise."""
    if observer.is_airborne and observer.heading_deg is not None:
        return (observer.heading_deg + value_deg) % 360.0
    return value_deg % 360.0


def target_az_el_range(observer: EndState, target: EndState) -> tuple[float, float, float]:
    """Azimuth (compass bearing, degrees), elevation (degrees above the
    observer's horizontal) and slant range (km) from observer to target,
    over a flat local tangent plane: elevation = atan2(height difference,
    ground distance). Used only for the field-of-view and range gates;
    terrain blocking is checked separately (ruling 7)."""
    azimuth = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
    ground_m = haversine_distance_km(observer.lat, observer.lon, target.lat, target.lon) * 1000.0
    rise_m = target.height_m - observer.height_m
    elevation = math.degrees(math.atan2(rise_m, ground_m)) if (ground_m or rise_m) else 0.0
    return azimuth, elevation, math.hypot(ground_m, rise_m) / 1000.0


def mean_rcs_m2(preset: RcsPreset) -> float:
    """The RCS averaged over aspect angle: the trapezoid-rule area under
    the preset's (aspect, rcs) curve divided by the aspect span. Used for
    a target with no heading (ruling 6)."""
    curve = preset.aspect_curve
    area = sum((a2 - a1) * (r1 + r2) / 2.0 for (a1, r1), (a2, r2) in zip(curve, curve[1:]))
    span = curve[-1][0] - curve[0][0]
    return area / span if span > 0 else curve[0][1]


def rcs_toward(preset: RcsPreset, target: EndState, observer: EndState) -> float:
    """The target's RCS as seen by the observer: interpolated at the
    aspect angle |heading - bearing(target -> observer)| (0 = nose-on), as
    MainWindow computed it before; mean_rcs_m2 when the target has no
    heading."""
    if target.heading_deg is None:
        return mean_rcs_m2(preset)
    bearing_to_observer = initial_bearing_deg(target.lat, target.lon, observer.lat, observer.lon)
    return rcs_at_aspect(preset, abs(angle_diff_deg(target.heading_deg, bearing_to_observer)))


@lru_cache(maxsize=None)
def _radar_k(preset_id: str) -> float:
    """The abstract model's radar-equation constant for a preset, derived
    once (radar_equation_constant) and cached for the process lifetime;
    presets are fixed at import time."""
    preset = RADAR_PRESETS[preset_id]
    return radar_equation_constant(preset.reference_range_km, preset.reference_rcs_m2, preset.pfa)


def radar_detects(
    radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset, reading: AccessReading,
) -> AttachmentResult:
    """Does this radar on the observer detect the target? Gates in order:
    off (no result), unknown preset (no result), reading not visible
    (terrain, 0.0), target outside facing/sector (0.0). Then the target's
    RCS toward the observer (rcs_toward) feeds either the dBm link budget
    (rf set) or the abstract model, at reading.slant_range_km. Detected =
    Pd of at least 0.5."""
    if not radar.enabled:
        return AttachmentResult(False, None, None, REASON_OFF)
    settings = radar.radar
    preset = RADAR_PRESETS.get(settings.preset_id)
    if preset is None:
        return AttachmentResult(False, None, None, REASON_UNKNOWN)
    if not reading.visible:
        return AttachmentResult(False, 0.0, None, REASON_TERRAIN)
    if settings.facing_deg is not None and settings.sector_width_deg is not None:
        facing = _nose_relative(settings.facing_deg, observer)
        bearing = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
        if not bearing_within_sector(facing, settings.sector_width_deg, bearing):
            return AttachmentResult(False, 0.0, None, REASON_SECTOR)
    rcs_m2 = rcs_toward(target_rcs, target, observer)
    signal_dbm = None
    if settings.rf is not None:
        rf = settings.rf
        pd, signal_dbm = compute_detection_probability_from_rf(
            reading.slant_range_km, rcs_m2, preset.pfa,
            rf["transmit_power_dbm"], rf["antenna_gain_dbi"], rf["frequency_mhz"],
            rf["receiver_bandwidth_mhz"], rf["noise_figure_db"], rf["system_losses_db"],
        )
    else:
        pd = compute_detection_probability(reading.slant_range_km, rcs_m2, _radar_k(settings.preset_id), preset.pfa)
    detected = pd >= 0.5
    return AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD)


def rwr_hears(
    receiver: EndState, transmitter: EndState, radar: Attachment, elevation_grid,
    ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None,
) -> bool:
    """Does the receiver's RWR hear this radiating radar on the
    transmitter? Off or unknown radars are silent. An airborne receiver
    (or any call without ground_reading) uses check_rwr_detection, the
    antenna-array model, with the receiver's heading (0 if unknown, as
    before). A ground or sea receiver uses the line-of-sight reading
    MainWindow already has from its Az-El mask: visible AND the
    transmitter inside receiver_sector (facing, width - None = all-round)
    AND within the radar preset's intercept_range_km."""
    if not radar.enabled:
        return False
    preset = RADAR_PRESETS.get(radar.radar.preset_id)
    if preset is None:
        return False
    if receiver.is_airborne or ground_reading is None:
        return check_rwr_detection(
            receiver.lat, receiver.lon, receiver.height_m, receiver.heading_deg or 0.0,
            transmitter.lat, transmitter.lon, transmitter.height_m, preset, elevation_grid,
        ).detected
    in_sector = True
    if receiver_sector is not None:
        facing, width = receiver_sector
        bearing = initial_bearing_deg(receiver.lat, receiver.lon, transmitter.lat, transmitter.lon)
        in_sector = bearing_within_sector(facing, width, bearing)
    return ground_reading.visible and in_sector and ground_reading.slant_range_km <= preset.intercept_range_km


def sensor_boresight(
    sensor: Attachment, observer: EndState, now_s: float, ref_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Where the sensor points, as (compass azimuth, elevation) in
    degrees. Targeted: ref_az_el, the azimuth/elevation of its
    target_ref object (None when MainWindow couldn't find that object).
    Fixed: fixed_az_deg (nose-relative on an aircraft) and fixed_el_deg.
    Spinning: azimuth spin_rate_deg_s * now_s, wrapped to 0-360, at
    spin_el_deg."""
    settings = sensor.sensor
    if settings.pointing == POINT_TARGETED:
        return ref_az_el
    if settings.pointing == POINT_FIXED:
        return _nose_relative(settings.fixed_az_deg, observer), settings.fixed_el_deg
    return (settings.spin_rate_deg_s * now_s) % 360.0, settings.spin_el_deg


def _unit_vector(azimuth_deg: float, elevation_deg: float) -> tuple[float, float, float]:
    """East-North-Up unit vector for a compass azimuth and an elevation."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)


def in_fov(settings: SensorSettings, boresight_az_el: tuple[float, float], target_az_el: tuple[float, float]) -> bool:
    """Conic: the angle between the boresight and target directions
    (arccos of their unit vectors' dot product) is at most the half angle;
    180° or more always passes. Rectangular: the azimuth offset (wrapped
    to -180..180) is at most the horizontal half angle and the elevation
    offset at most the vertical one (an az-el box, a known approximation
    near the zenith)."""
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return True
        b = _unit_vector(*boresight_az_el)
        t = _unit_vector(*target_az_el)
        dot = max(-1.0, min(1.0, b[0] * t[0] + b[1] * t[1] + b[2] * t[2]))
        return math.degrees(math.acos(dot)) <= settings.cone_half_angle_deg + 1e-9
    az_offset = (target_az_el[0] - boresight_az_el[0] + 180.0) % 360.0 - 180.0
    el_offset = target_az_el[1] - boresight_az_el[1]
    return abs(az_offset) <= settings.horizontal_half_angle_deg and abs(el_offset) <= settings.vertical_half_angle_deg


def sensor_detects(
    sensor: Attachment, observer: EndState, target: EndState, target_ir: EoirSignaturePreset | None,
    elevation_grid, now_s: float, ref_az_el: tuple[float, float] | None,
) -> AttachmentResult:
    """Does this sensor on the observer see the target? Gates in order:
    off, min range, max range, boresight unknown (targeted object
    missing), outside the field of view. A gated-out EOIR sensor reports
    pd 0.0 (a computed no); a geometry-only one reports pd None. Then
    geometry only: detected when check_access_straight_line says the line
    is clear of terrain. EOIR: check_eoir_detection with the sensor's
    preset and the target's IR signature (it does its own terrain check);
    detected when its Pd is at least 0.5."""
    if not sensor.enabled:
        return AttachmentResult(False, None, None, REASON_OFF)
    settings = sensor.sensor
    is_eoir = settings.detection == DETECT_EOIR
    blocked_pd = 0.0 if is_eoir else None
    azimuth, elevation, slant_km = target_az_el_range(observer, target)
    if slant_km < settings.min_range_km:
        return AttachmentResult(False, blocked_pd, None, REASON_MIN_RANGE)
    if settings.max_range_km is not None and slant_km > settings.max_range_km:
        return AttachmentResult(False, blocked_pd, None, REASON_MAX_RANGE)
    boresight = sensor_boresight(sensor, observer, now_s, ref_az_el)
    if boresight is None:
        return AttachmentResult(False, blocked_pd, None, REASON_NO_TARGET)
    if not in_fov(settings, boresight, (azimuth, elevation)):
        return AttachmentResult(False, blocked_pd, None, REASON_FOV)
    if not is_eoir:
        reading = check_access_straight_line(
            observer.lat, observer.lon, observer.height_m, target.lat, target.lon, target.height_m, elevation_grid,
        )
        if not reading.visible:
            return AttachmentResult(False, None, None, REASON_TERRAIN)
        return AttachmentResult(True, None, None, REASON_DETECTED)
    preset = EOIR_SENSOR_PRESETS.get(settings.eoir_preset_id)
    if preset is None:
        return AttachmentResult(False, None, None, REASON_UNKNOWN)
    if target_ir is None:
        return AttachmentResult(False, None, None, REASON_NO_SIGNATURE)
    result = check_eoir_detection(
        observer.lat, observer.lon, observer.height_m, target.lat, target.lon, target.height_m,
        preset, target_ir, elevation_grid,
    )
    return AttachmentResult(
        result.detected, result.detection_probability, None, REASON_DETECTED if result.detected else REASON_PD,
    )


def range_at_pd(radar: RadarSettings, rcs_m2: float, pd: float) -> float:
    """The range (km) at which this radar reaches detection probability pd
    against a target of rcs_m2, solved in closed form from the same
    equations the detection uses. Required SNR = ln(Pfa)/ln(Pd) - 1
    (required_snr_for_pd). Abstract model: SNR = K*sigma/R^4, so
    R = (K*sigma/SNR)^(1/4). Real RF: the radar equation in dB,
    Pr = A - 40*log10(R) with A = Pt + 2G + 20*log10(lambda) +
    10*log10(sigma) - 30*log10(4*pi) - L, must equal the noise floor Pn
    plus 10*log10(SNR), so R = 10^((A - Pn - 10*log10(SNR)) / 40)."""
    preset = RADAR_PRESETS[radar.preset_id]
    snr_required = required_snr_for_pd(pd, preset.pfa)
    if radar.rf is None:
        range_m = (_radar_k(radar.preset_id) * rcs_m2 / snr_required) ** 0.25
        return range_m / 1000.0
    rf = radar.rf
    a_db = (
        rf["transmit_power_dbm"] + 2 * rf["antenna_gain_dbi"] + 20 * math.log10(wavelength_m(rf["frequency_mhz"]))
        + 10 * math.log10(rcs_m2) - 30 * math.log10(4 * math.pi) - rf["system_losses_db"]
    )
    noise_dbm = receiver_noise_floor_dbm(rf["receiver_bandwidth_mhz"], rf["noise_figure_db"])
    range_m = 10 ** ((a_db - noise_dbm - 10 * math.log10(snr_required)) / 40.0)
    return range_m / 1000.0


class _FlatEarth:
    """A sea-level smooth earth with the two methods
    check_access_straight_line calls on an elevation grid."""

    def has_coverage(self, lat: float, lon: float) -> bool:
        return True

    def height_m(self, lat: float, lon: float) -> float:
        return 0.0


def eoir_range_at_pd(sensor_preset_id: str, signature: EoirSignaturePreset, pd: float = 0.5) -> float | None:
    """The range (km) at which an EOIR sensor's Pd falls to pd against a
    signature, found by bisection on check_eoir_detection (Pd only falls
    with range) with both ends at 1000 m over a flat earth along the
    equator. None when the preset is unknown or even the shortest range
    is below pd."""
    preset = EOIR_SENSOR_PRESETS.get(sensor_preset_id)
    if preset is None:
        return None
    flat = _FlatEarth()

    def pd_at(range_km: float) -> float:
        return check_eoir_detection(
            0.0, 0.0, _EOIR_SEARCH_HEIGHT_M, 0.0, range_km / _KM_PER_DEG_LON_AT_EQUATOR, _EOIR_SEARCH_HEIGHT_M,
            preset, signature, flat,
        ).detection_probability

    low, high = _EOIR_SEARCH_MIN_KM, _EOIR_SEARCH_MAX_KM
    if pd_at(low) < pd:
        return None
    if pd_at(high) >= pd:
        return high
    for _ in range(60):
        middle = (low + high) / 2.0
        if pd_at(middle) >= pd:
            low = middle
        else:
            high = middle
    return low


def combine_platform(attachments: list[Attachment], readouts: dict[int, AttachmentReadout]) -> PlatformCombined:
    """One platform's combined row from its attachments' readouts (ruling
    5): best radar Pd and that radar's signal; best EOIR-sensor Pd; any
    geometry-only sensor in view; any radar heard by the SUT. Each is None
    when the platform has no attachment of that sort, so the table shows
    "--" exactly as before for a platform without a radar."""
    radar_readouts = [readouts[a.id] for a in attachments if a.type is AttachmentType.RADAR and a.id in readouts]
    has_radar = any(a.type is AttachmentType.RADAR for a in attachments)
    eoir_readouts = [
        readouts[a.id] for a in attachments
        if a.type is AttachmentType.SENSOR and a.sensor.detection == DETECT_EOIR and a.id in readouts
    ]
    geometry_readouts = [
        readouts[a.id] for a in attachments
        if a.type is AttachmentType.SENSOR and a.sensor.detection != DETECT_EOIR and a.id in readouts
    ]
    scored = [r for r in radar_readouts if r.pd is not None]
    best = max(scored, key=lambda r: r.pd) if scored else None
    eoir_pds = [r.pd for r in eoir_readouts if r.pd is not None]
    return PlatformCombined(
        detection_pd=best.pd if best is not None else None,
        signal_dbm=best.signal_dbm if best is not None else None,
        eoir_pd=max(eoir_pds) if eoir_pds else None,
        sensor_seen=any(r.detected for r in geometry_readouts) if geometry_readouts else None,
        sut_rwr=any(bool(r.heard_by_sut) for r in radar_readouts) if has_radar else None,
    )


def fov_wedge(
    attachment: Attachment, observer: EndState, now_s: float, ref_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """The 2D map wedge for an attachment as (centre compass azimuth,
    half width) in degrees, or None when there is nothing narrower than
    all-round to draw: a radar without facing/sector or with a 360°
    sector; a sensor with a 180° cone or an unknown boresight. A
    rectangular sensor's wedge uses its horizontal half angle."""
    if attachment.type is AttachmentType.RADAR:
        settings = attachment.radar
        if settings.facing_deg is None or settings.sector_width_deg is None or settings.sector_width_deg >= 360.0:
            return None
        return _nose_relative(settings.facing_deg, observer), settings.sector_width_deg / 2.0
    settings = attachment.sensor
    boresight = sensor_boresight(attachment, observer, now_s, ref_az_el)
    if boresight is None:
        return None
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return None
        return boresight[0], settings.cone_half_angle_deg
    return boresight[0], settings.horizontal_half_angle_deg
```

- [ ] **Step 4: Run the test**

Run: `python verify_attachment_detection_c1t2.py`
Expected: `ALL_CHECKS_PASSED`.

If the spinning or nose-relative equality checks fail by a floating-point hair (for example `90.00000000000001`), do not loosen the code. Change those asserts to compare with `abs(a - b) < 1e-9` per element, and record that in your report. Copy the script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/attachment_detection.py
git commit -m "feat(los): attachment detection - radar/sensor/RWR per attachment, FOV, range at Pd, platform combining

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Storage - attachments table, one-time migration, MarkerStore, Platform Library signatures

**Files:**
- Modify: `fgcore/flightlog/database.py` (`_migrate`, `delete_marker`, `delete_all_markers`, model_assignments functions, new attachment functions)
- Modify: `fgcore/mapping/marker_store.py` (attachment methods)
- Modify: `fgcore/platform_models/platform_profiles.py` (`rcs_preset_id`, `ir_signature_preset_id`)
- Test: `verify_attachment_storage_c1t3.py` (throwaway)

**Interfaces:**
- Consumes (Task 1): `legacy_attachments`, `attachment_to_dict`, `attachment_from_dict`, `Attachment`, `AttachmentType`.
- Produces:
  - `database.list_attachments(conn) -> list[sqlite3.Row]` with columns `id, owner_marker_id, position, type, name, enabled, settings_json`, ordered by owner (NULL first), position, id
  - `database.insert_attachment(conn, owner_marker_id: int | None, position: int, type_value: str, name: str, enabled: bool, settings_json: str) -> int`
  - `database.update_attachment(conn, attachment_id: int, name: str, enabled: bool, settings_json: str) -> None`
  - `database.delete_attachment(conn, attachment_id: int) -> None`
  - `database.delete_attachments_for_owner(conn, owner_marker_id: int | None) -> None` (None = the SUT's)
  - `MarkerStore.load_attachments() -> list[Attachment]`
  - `MarkerStore.attachments_for(owner_marker_id: int | None) -> list[Attachment]`
  - `MarkerStore.add_attachment(attachment: Attachment) -> Attachment` (sets `id`, appends at the end of its owner's list)
  - `MarkerStore.update_attachment(attachment: Attachment) -> None`
  - `MarkerStore.remove_attachment(attachment_id: int) -> None`
  - `MarkerStore.replace_attachments(owner_marker_id: int | None, attachments: list[Attachment]) -> list[Attachment]`
  - `PlatformProfile.rcs_preset_id: str`, `PlatformProfile.ir_signature_preset_id: str`
  - `platform_profiles.DEFAULT_SIGNATURES: dict[MarkerKind, tuple[str, str]]`

- [ ] **Step 1: Write the failing test** `verify_attachment_storage_c1t3.py`:

```python
import json, os, sqlite3, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from fgcore.flightlog import database
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings, SensorSettings, legacy_attachments
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.platform_models.platform_profiles import DEFAULT_SIGNATURES, PlatformProfile, PlatformProfileStore

TMP = tempfile.mkdtemp(prefix="fc_verify_")
RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 0.0}

# 1. An OLD database (no attachments table yet) migrates once.
old_db = os.path.join(TMP, "old.sqlite3")
conn = database.connect(old_db)
conn.execute("DROP TABLE IF EXISTS attachments")  # simulate a database from before this feature
conn.commit()
a_id = database.insert_marker(conn, "emitter_static", "Site", 28.0, 77.0, 50.0, 10.0, "Fire-control radar", None,
                              "IR search and track", 45.0, 90.0, *(RF[n] for n in RF))
b_id = database.insert_marker(conn, "emitter_airborne", "Jet", 28.1, 77.1, 50.0, 10.0, "Long-range search radar",
                              None, None, None, None, *([None] * 8))
c_id = database.insert_marker(conn, "emitter_marine", "Boat", 28.2, 77.2, 50.0, 10.0, None, None, None,
                              None, None, *([None] * 8))
w_id = database.insert_marker(conn, "waypoint", "WP", 28.3, 77.3, None, None, None, None, None, None, None, *([None] * 8))
conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('sut_radar_preset_id', 'Short-range acquisition radar')")
conn.commit()
conn.close()
store = MarkerStore(old_db)  # connect() -> _migrate -> creates the table and converts
by_owner = {}
for a in store.load_attachments():
    by_owner.setdefault(a.owner_marker_id, []).append(a)
site = by_owner[a_id]
assert [a.name for a in site] == ["Radar 1", "Sensor 1"]
assert site[0].radar == RadarSettings("Fire-control radar", RF, 45.0, 90.0)
assert site[1].sensor.eoir_preset_id == "IR search and track" and site[1].sensor.cone_half_angle_deg == 180.0
assert [a.radar.preset_id for a in by_owner[b_id]] == ["Long-range search radar"]
assert by_owner[b_id][0].radar.facing_deg is None
assert c_id not in by_owner and w_id not in by_owner
assert [a.radar.preset_id for a in by_owner[None]] == ["Short-range acquisition radar"]  # the SUT's
store.close()
# runs once: reconnecting does not duplicate
store = MarkerStore(old_db)
assert len(store.load_attachments()) == 4
store.close()

# 2. A NEW database gets the SUT default radar only.
new_db = os.path.join(TMP, "new.sqlite3")
store = MarkerStore(new_db)
sut = store.attachments_for(None)
assert len(sut) == 1 and sut[0].radar.preset_id == "Fire-control radar"

# 3. CRUD, ordering, explicit delete with the platform
marker = store.add(MapMarker(kind=MarkerKind.EMITTER_SHIP, name="Ship", lat=1.0, lon=2.0))
r = store.add_attachment(Attachment(AttachmentType.RADAR, "Radar 1", radar=RadarSettings("Fire-control radar"),
                                    owner_marker_id=marker.id))
s = store.add_attachment(Attachment(AttachmentType.SENSOR, "Sensor 1", sensor=SensorSettings(),
                                    owner_marker_id=marker.id))
assert r.id is not None and s.id is not None and r.id != s.id
assert [a.name for a in store.attachments_for(marker.id)] == ["Radar 1", "Sensor 1"]
r.enabled = False
r.name = "Aft radar"
r.radar.sector_width_deg = 120.0
r.radar.facing_deg = 180.0
store.update_attachment(r)
again = store.attachments_for(marker.id)[0]
assert again == r
store.remove_attachment(s.id)
assert [a.id for a in store.attachments_for(marker.id)] == [r.id]
replaced = store.replace_attachments(None, legacy_attachments("Long-range search radar", "Optical tracking station", None, None, None))
assert [a.name for a in replaced] == ["Radar 1", "Sensor 1"] and all(a.id for a in replaced)
assert [a.name for a in store.attachments_for(None)] == ["Radar 1", "Sensor 1"]
store.remove(marker.id)
assert store.attachments_for(marker.id) == []
marker2 = store.add(MapMarker(kind=MarkerKind.EMITTER_STATIC, name="S2", lat=1.0, lon=2.0))
store.add_attachment(Attachment(AttachmentType.RADAR, "Radar 1", radar=RadarSettings("Fire-control radar"),
                                owner_marker_id=marker2.id))
store.remove_all()
assert [a.owner_marker_id for a in store.load_attachments()] == [None, None]  # the SUT's survive
store.close()

# 4. Platform profiles carry target signatures with per-type defaults
profiles = PlatformProfileStore(new_db)
assert DEFAULT_SIGNATURES[MarkerKind.EMITTER_AIRBORNE] == ("Small fighter", "Small aircraft")
assert DEFAULT_SIGNATURES[MarkerKind.EMITTER_SHIP] == ("Bomber/Transport", "Large aircraft")
p = profiles.get(MarkerKind.EMITTER_AIRBORNE)
assert (p.rcs_preset_id, p.ir_signature_preset_id) == ("Small fighter", "Small aircraft")
p.rcs_preset_id = "Helicopter"
p.ir_signature_preset_id = "Low-signature"
profiles.save(p)
p2 = profiles.get(MarkerKind.EMITTER_AIRBORNE)
assert (p2.rcs_preset_id, p2.ir_signature_preset_id) == ("Helicopter", "Low-signature")
profiles.close()
print("ALL_CHECKS_PASSED")
```

Before writing the test, check `database.insert_marker`'s real positional order with `git grep -n "def insert_marker" -A12 -- fgcore/flightlog/database.py`. If it differs from the calls above (kind, name, lat, lon, range_km, mast_height, radar_preset_id, overrides, eoir_preset_id, facing, sector, then the 8 RF values), fix the test calls to match the real signature. Do not change `insert_marker`.

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_attachment_storage_c1t3.py`
Expected: `AttributeError: 'MarkerStore' object has no attribute 'load_attachments'` (or an ImportError for `DEFAULT_SIGNATURES`).

- [ ] **Step 3: Database changes** in `fgcore/flightlog/database.py`

Add at module level, after `SCHEMA_SQL`:

```python
# The attachments table (docs/superpowers/specs/2026-12-10-attached-
# objects-c1-design.md, section 1.4). Created by _migrate rather than
# SCHEMA_SQL: its first creation is also the one-time trigger for
# converting the old flat radar/EOIR columns into attachment rows
# (_migrate_flat_columns_to_attachments). owner_marker_id NULL = the SUT.
# The foreign key documents the link; SQLite foreign keys are off on these
# connections, so delete_marker/delete_all_markers delete attachments
# explicitly. settings_json holds the "radar" or "sensor" object of
# fgcore.attachments.model.attachment_to_dict.
ATTACHMENTS_TABLE_SQL = """
CREATE TABLE attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_marker_id INTEGER REFERENCES map_markers(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL,
    settings_json TEXT NOT NULL
)
"""
_LEGACY_SUT_RADAR_KEY = "sut_radar_preset_id"
_LEGACY_SUT_RADAR_DEFAULT = "Fire-control radar"
_RF_COLUMNS = (
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us",
    "pri_us", "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
)
```

Add the import `from fgcore.attachments.model import attachment_to_dict, legacy_attachments` at the top. `fgcore.attachments.model` imports only the preset modules, so there is no import cycle.

At the **end** of `_migrate` (after the RF and profile column loops, so every legacy column exists), add:

```python
    # rcs_preset_id/ir_signature_preset_id on model_assignments: each
    # platform type's own radar cross-section and IR signature, the target
    # side of "SUT radar/sensor detects this platform" (attached objects
    # C1). NULL = that type's default (platform_profiles.DEFAULT_SIGNATURES).
    for signature_column in ("rcs_preset_id", "ir_signature_preset_id"):
        if signature_column not in profile_columns:
            conn.execute(f"ALTER TABLE model_assignments ADD COLUMN {signature_column} TEXT")
    has_attachments = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'attachments'"
    ).fetchone()
    if not has_attachments:
        conn.execute(ATTACHMENTS_TABLE_SQL)
        _migrate_flat_columns_to_attachments(conn)
```

Add the helpers below `_migrate`:

```python
def _attachment_settings_json(attachment) -> str:
    """The settings_json column value: the "radar" or "sensor" object of
    attachment_to_dict."""
    data = attachment_to_dict(attachment)
    return json.dumps(data["radar"] if "radar" in data else data["sensor"])


def _migrate_flat_columns_to_attachments(conn: sqlite3.Connection) -> None:
    """One-time conversion, run when the attachments table is first
    created. Every emitter marker's radar preset (with its RF values,
    facing and sector) and EOIR preset become Radar 1 / Sensor 1 through
    fgcore.attachments.model.legacy_attachments, which makes them behave
    exactly as before. The SUT's radar (the sut_radar_preset_id setting,
    or its default when unset) becomes the SUT's Radar 1. Old columns are
    left in place (SQLite can't drop them cleanly) and are no longer read
    once the app stops using them. Columns are read by position, because
    another caller may have set this connection's row_factory."""
    rows = conn.execute(
        "SELECT id, radar_preset_id, eoir_sensor_preset_id, facing_deg, sector_width_deg, "
        + ", ".join(_RF_COLUMNS)
        + " FROM map_markers WHERE kind LIKE 'emitter_%' ORDER BY id"
    ).fetchall()
    for row in rows:
        rf_values = tuple(row[5:13])
        rf = dict(zip(_RF_COLUMNS, rf_values)) if rf_values[0] is not None else None
        for position, attachment in enumerate(legacy_attachments(row[1], row[2], row[3], row[4], rf)):
            conn.execute(
                "INSERT INTO attachments (owner_marker_id, position, type, name, enabled, settings_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (row[0], position, attachment.type.value, attachment.name, 1, _attachment_settings_json(attachment)),
            )
    sut_row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (_LEGACY_SUT_RADAR_KEY,)).fetchone()
    sut_preset = sut_row[0] if sut_row is not None and sut_row[0] else _LEGACY_SUT_RADAR_DEFAULT
    for position, attachment in enumerate(legacy_attachments(sut_preset, None, None, None, None)):
        conn.execute(
            "INSERT INTO attachments (owner_marker_id, position, type, name, enabled, settings_json) "
            "VALUES (NULL, ?, ?, ?, ?, ?)",
            (position, attachment.type.value, attachment.name, 1, _attachment_settings_json(attachment)),
        )
```

(Check that `json` is already imported in `database.py`; `update_marker_fields` stores JSON, so it should be. Add `import json` if not.)

Change `delete_marker` and `delete_all_markers`:

```python
def delete_marker(conn: sqlite3.Connection, marker_id: int) -> None:
    """Deletes one marker and the attachments it owns (explicitly: foreign
    keys are off on this connection, so ON DELETE CASCADE does nothing)."""
    conn.execute("DELETE FROM attachments WHERE owner_marker_id = ?", (marker_id,))
    conn.execute("DELETE FROM map_markers WHERE id = ?", (marker_id,))
    conn.commit()


def delete_all_markers(conn: sqlite3.Connection) -> None:
    """Deletes every marker and every platform's attachments. The SUT's
    attachments (owner_marker_id NULL) stay: the SUT isn't a marker."""
    conn.execute("DELETE FROM attachments WHERE owner_marker_id IS NOT NULL")
    conn.execute("DELETE FROM map_markers")
    conn.commit()
```

Add the attachment functions:

```python
def list_attachments(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every attachment, the SUT's first (NULL owner), then by owner,
    position and id."""
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, owner_marker_id, position, type, name, enabled, settings_json FROM attachments "
        "ORDER BY owner_marker_id IS NOT NULL, owner_marker_id, position, id"
    ).fetchall()


def insert_attachment(
    conn: sqlite3.Connection, owner_marker_id: int | None, position: int, type_value: str, name: str,
    enabled: bool, settings_json: str,
) -> int:
    """Adds one attachment row and returns its id."""
    cur = conn.execute(
        "INSERT INTO attachments (owner_marker_id, position, type, name, enabled, settings_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (owner_marker_id, position, type_value, name, int(enabled), settings_json),
    )
    conn.commit()
    return cur.lastrowid


def update_attachment(conn: sqlite3.Connection, attachment_id: int, name: str, enabled: bool, settings_json: str) -> None:
    """Rewrites one attachment's name, on/off state and settings."""
    conn.execute(
        "UPDATE attachments SET name = ?, enabled = ?, settings_json = ? WHERE id = ?",
        (name, int(enabled), settings_json, attachment_id),
    )
    conn.commit()


def delete_attachment(conn: sqlite3.Connection, attachment_id: int) -> None:
    conn.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
    conn.commit()


def delete_attachments_for_owner(conn: sqlite3.Connection, owner_marker_id: int | None) -> None:
    """Deletes every attachment of one owner; None = the SUT's."""
    if owner_marker_id is None:
        conn.execute("DELETE FROM attachments WHERE owner_marker_id IS NULL")
    else:
        conn.execute("DELETE FROM attachments WHERE owner_marker_id = ?", (owner_marker_id,))
    conn.commit()
```

Extend `upsert_model_assignment` with `rcs_preset_id: str | None = None, ir_signature_preset_id: str | None = None` (insert and `ON CONFLICT ... DO UPDATE SET` both write the two new columns), and add the two columns to `list_model_assignments`' SELECT.

- [ ] **Step 4: MarkerStore methods** in `fgcore/mapping/marker_store.py`

Add the imports `from fgcore.attachments.model import Attachment, AttachmentType, attachment_from_dict, attachment_to_dict`, then add:

```python
    # -- attachments (docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md) --

    @staticmethod
    def _attachment_from_row(row) -> Attachment:
        """Rebuilds an Attachment from one attachments-table row: the
        type/name/enabled columns plus settings_json (the "radar" or
        "sensor" object of attachment_to_dict)."""
        data = {"type": row["type"], "name": row["name"], "enabled": bool(row["enabled"]),
                row["type"]: json.loads(row["settings_json"])}
        attachment = attachment_from_dict(data)
        attachment.id = row["id"]
        attachment.owner_marker_id = row["owner_marker_id"]
        return attachment

    @staticmethod
    def _settings_json(attachment: Attachment) -> str:
        data = attachment_to_dict(attachment)
        return json.dumps(data[attachment.type.value])

    def load_attachments(self) -> list[Attachment]:
        """Every attachment: the SUT's first, then each platform's in list order."""
        return [self._attachment_from_row(row) for row in database.list_attachments(self._conn)]

    def attachments_for(self, owner_marker_id: int | None) -> list[Attachment]:
        """One owner's attachments in list order; None = the SUT's."""
        return [a for a in self.load_attachments() if a.owner_marker_id == owner_marker_id]

    def add_attachment(self, attachment: Attachment) -> Attachment:
        """Stores a new attachment at the end of its owner's list and sets its id."""
        position = len(self.attachments_for(attachment.owner_marker_id))
        attachment.id = database.insert_attachment(
            self._conn, attachment.owner_marker_id, position, attachment.type.value, attachment.name,
            attachment.enabled, self._settings_json(attachment),
        )
        return attachment

    def update_attachment(self, attachment: Attachment) -> None:
        """Writes an existing attachment's name, on/off state and settings."""
        database.update_attachment(
            self._conn, attachment.id, attachment.name, attachment.enabled, self._settings_json(attachment),
        )

    def remove_attachment(self, attachment_id: int) -> None:
        database.delete_attachment(self._conn, attachment_id)

    def replace_attachments(self, owner_marker_id: int | None, attachments: list[Attachment]) -> list[Attachment]:
        """Deletes the owner's attachments and stores these instead, in
        order (scenario load). Returns them with their new ids set."""
        database.delete_attachments_for_owner(self._conn, owner_marker_id)
        stored = []
        for attachment in attachments:
            attachment.owner_marker_id = owner_marker_id
            attachment.id = None
            stored.append(self.add_attachment(attachment))
        return stored
```

(`list_attachments` sets `row_factory = sqlite3.Row`, so `row["type"]` works. `json` is already imported in this module.)

- [ ] **Step 5: Platform profile signatures** in `fgcore/platform_models/platform_profiles.py`

```python
# Each platform type's target signature for "SUT radar/sensor detects this
# platform" (attached objects C1): (RCS preset, IR signature preset).
# Aircraft default to a small fighter. Facility, Ship and Marine craft use
# the largest RCS preset and the large-aircraft IR signature until ground
# and sea signature presets exist (a known simplification, spec 1.3).
DEFAULT_SIGNATURES = {
    MarkerKind.EMITTER_AIRBORNE: ("Small fighter", "Small aircraft"),
    MarkerKind.EMITTER_STATIC: ("Bomber/Transport", "Large aircraft"),
    MarkerKind.EMITTER_SHIP: ("Bomber/Transport", "Large aircraft"),
    MarkerKind.EMITTER_MARINE: ("Bomber/Transport", "Large aircraft"),
}
```

Add `rcs_preset_id: str = ""` and `ir_signature_preset_id: str = ""` to `PlatformProfile`. In `default_profile`, fill both from `DEFAULT_SIGNATURES[kind]`. In `PlatformProfileStore.get`, read the row's `rcs_preset_id`/`ir_signature_preset_id` and fall back to `DEFAULT_SIGNATURES[kind]` for NULL **or** an id no longer in `RCS_PRESETS`/`EOIR_SIGNATURE_PRESETS` (import both). In `save`, pass both to `upsert_model_assignment`.

- [ ] **Step 6: Run the test**

Run: `python verify_attachment_storage_c1t3.py`
Expected: `ALL_CHECKS_PASSED`. Then re-run `verify_attachment_model_c1t1.py` and `verify_attachment_detection_c1t2.py` from `SCRATCH` (copy in, run, delete); both still pass.

- [ ] **Step 7: Commit**

```bash
git add fgcore/flightlog/database.py fgcore/mapping/marker_store.py fgcore/platform_models/platform_profiles.py
git commit -m "feat(storage): attachments table with one-time migration from flat radar/EOIR columns; platform target signatures

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: MainWindow detection from attachments, with the regression check

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Test: `SCRATCH\capture_baseline_c1.py` (from Task 1, unchanged), new `verify_los_attachments_c1t4.py` (throwaway)

**Interfaces:**
- Consumes (Tasks 1-3): `legacy_attachments`, `Attachment`, `AttachmentType`, `TARGET_SUT`, `target_marker_id`; `EndState`, `AttachmentResult`, `AttachmentReadout`, `radar_detects`, `sensor_detects`, `rwr_hears`, `target_az_el_range`, `combine_platform`, `REASON_NO_SIGNATURE`; `MarkerStore.load_attachments`, `add_attachment`; `PlatformProfileStore.get(kind).rcs_preset_id / ir_signature_preset_id`.
- Produces (later tasks use these exact `MainWindow` attributes and methods):
  - `self._attachments_by_owner: dict[int | None, list[Attachment]]`: the cached attachments, key None = the SUT
  - `self._reload_attachments() -> None`: re-reads the cache from the store, then calls `self._refresh_markers()`
  - `self._attachment_readouts: dict[int, AttachmentReadout]`: attachment id → this tick's readout (platform attachments, direction 1 + SUT RWR)
  - `self._sut_detects_by_marker_id: dict[int, bool]`: direction 4
  - `self._sensor_seen_by_marker_id: dict[int, bool]`
  - `self._rwr_blips_by_attachment_id: dict[int, RadarBlip]` (replaces `_radar_blips_by_marker_id`): only radars the SUT hears
  - `self._platform_end_state(marker, lat, lon, height_m) -> EndState`
  - `self._sut_end_state() -> EndState | None`
  - `self._ref_az_el(sensor: Attachment, observer: EndState, sut: EndState | None, platforms: dict[int, EndState]) -> tuple[float, float] | None`

The existing dictionaries keep their names and meanings, now filled from `combine_platform` (plan ruling 5): `_sut_detection_by_marker_id`, `_signal_dbm_by_marker_id`, `_sut_rwr_by_marker_id`, `_emitter_rwr_by_marker_id`, `_eoir_by_marker_id`.

- [ ] **Step 1: Read the code you are replacing**

Read `fgcore/gui/main_window.py` from `def _radar_constant_for_preset` through the end of `_update_los_readings` (about lines 3576-3953 on master). Also find every reader of the old names:

```
git grep -n "_radar_blips_by_marker_id\|_compute_sut_detection_probability\|_radar_constant_for_preset\|_radar_constant_cache" -- "*.py"
```

Every hit must be handled in this task.

- [ ] **Step 2: Write the failing test** `verify_los_attachments_c1t4.py`

Start with the GUI boilerplate and the `MainWindow` construction from `SCRATCH\verify_workspace_smoke_t16.py` (`db_path=DB`). Then:

```python
import json, time
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings, SensorSettings, DETECT_GEOMETRY, POINT_TARGETED
from fgcore.mapping.models import MarkerKind

# --- 1. regression against the Task 1 baseline -------------------------------
import subprocess
SCRATCH = Path(r"C:\Users\drrad\AppData\Local\Temp\claude\374ed535d24479d6\e5077fcb-6281-46b0-83c4-226377face5e\scratchpad")
baseline = json.loads((SCRATCH / "c1_baseline.json").read_text(encoding="utf-8"))
(ROOT / "capture_baseline_c1.py").write_text((SCRATCH / "capture_baseline_c1.py").read_text(encoding="utf-8"), encoding="utf-8")
new_path = Path(TMP) / "after.json"
subprocess.run([sys.executable, str(ROOT / "capture_baseline_c1.py"), str(new_path)], check=True, cwd=ROOT)
(ROOT / "capture_baseline_c1.py").unlink()
after = json.loads(new_path.read_text(encoding="utf-8"))
HAD_EOIR = {"F-omni-abstract", "S-rf", "M-none"}  # non-aircraft platforms with an EOIR preset (spec section 4)
def same(a, b):
    if a is None or b is None or isinstance(a, bool):
        return a == b
    return abs(a - b) < 1e-12
for name, old in baseline.items():
    new = after[name]
    for key in ("detection", "signal_dbm", "sut_rwr", "emitter_rwr"):
        assert same(old[key], new[key]), (name, key, old[key], new[key])
    if name in HAD_EOIR:
        assert old["eoir"] is None and new["eoir"] is not None, (name, old["eoir"], new["eoir"])  # the EOIR fix
    else:
        assert same(old["eoir"], new["eoir"]), (name, "eoir", old["eoir"], new["eoir"])

# --- 2. several attachments on one platform ---------------------------------
window._last_aircraft_position = (28.60, 77.20)
window._last_aircraft_altitude_ft = 8000.0
window._last_aircraft_heading_deg = 30.0
window._last_sut_sample_received_at = time.time()
site = window._on_emitter_added(28.62, 77.22, MarkerKind.EMITTER_STATIC, "Twin", 50.0, 10.0,
                                "Fire-control radar", None, None, None, None)
store = window._marker_store
second = store.add_attachment(Attachment(AttachmentType.RADAR, "Radar 2", radar=RadarSettings("Long-range search radar"),
                                         owner_marker_id=site))
window._reload_attachments()
window._update_los_readings()
first = window._attachments_by_owner[site][0]
assert {first.id, second.id} <= set(window._rwr_blips_by_attachment_id), window._rwr_blips_by_attachment_id
labels = {window._rwr_blips_by_attachment_id[a].label for a in (first.id, second.id)}
assert len(labels) == 2 and all("·R" in label for label in labels), labels
assert window._attachment_readouts[first.id].pd is not None and window._attachment_readouts[second.id].pd is not None
best = max(window._attachment_readouts[first.id].pd, window._attachment_readouts[second.id].pd)
assert window._sut_detection_by_marker_id[site] == best

# --- 3. emission control: an off radar is silent and detects nothing -------
for a in window._attachments_by_owner[site]:
    a.enabled = False
    store.update_attachment(a)
window._reload_attachments()
window._update_los_readings()
assert first.id not in window._rwr_blips_by_attachment_id and second.id not in window._rwr_blips_by_attachment_id
assert window._sut_rwr_by_marker_id[site] is False
assert window._sut_detection_by_marker_id.get(site) is None
assert window._attachment_readouts[first.id].reason == "off"

# --- 4. SUT detects a platform; geometry sensor counts toward coverage ------
jet = window._on_emitter_added(28.65, 77.25, MarkerKind.EMITTER_AIRBORNE, "Bandit", 50.0, 10.0, None, None, None, None, None,
                               altitude_ft=9000.0)
window._update_los_readings()
assert window._sut_detects_by_marker_id.get(jet) is True  # SUT's migrated Fire-control radar, ~7 km away
looker = window._on_emitter_added(28.58, 77.18, MarkerKind.EMITTER_MARINE, "Looker", 50.0, 10.0, None, None, None, None, None)
store.add_attachment(Attachment(AttachmentType.SENSOR, "Sensor 1", sensor=SensorSettings(
    cone_half_angle_deg=20.0, pointing=POINT_TARGETED, detection=DETECT_GEOMETRY), owner_marker_id=looker))
window._reload_attachments()
window._update_los_readings()
assert window._sensor_seen_by_marker_id.get(looker) is True
# removing the SUT's attachments clears "SUT detects" and emitter RWR to "--"
store.replace_attachments(None, [])
window._reload_attachments()
window._update_los_readings()
assert jet not in window._sut_detects_by_marker_id and jet not in window._emitter_rwr_by_marker_id
window.close()
print("ALL_CHECKS_PASSED")
```

If part 4's first assert fails because terrain blocks that pair in the Delhi grid, move `Bandit` closer (for example 28.61, 77.21) rather than weakening the assert. Record the change in your report.

- [ ] **Step 3: Run it and confirm it fails**

Run: `python verify_los_attachments_c1t4.py`
Expected: the regression part passes or fails on EOIR (old code), then `AttributeError: ... '_reload_attachments'`.

- [ ] **Step 4: Attachment cache and creation**

In `MainWindow.__init__`, next to the other detection dictionaries (near `self._radar_blips_by_marker_id`), replace `self._radar_blips_by_marker_id` with:

```python
        # Attached Radars/Sensors (docs/superpowers/specs/2026-12-10-attached-
        # objects-c1-design.md): the cached rows from the attachments table,
        # keyed by owner marker id (None = the SUT). Re-read only when an
        # attachment or platform is added, changed or removed
        # (_reload_attachments), never on the 250 ms tick.
        self._attachments_by_owner: dict[int | None, list[Attachment]] = {}
        # Per-tick results (rebuilt by every _update_los_readings pass):
        # each platform attachment's own readout (attachment id ->
        # AttachmentReadout), "does an SUT attachment detect this
        # platform" (marker id -> bool) and "does a geometry-only sensor on
        # this platform see the SUT" (marker id -> bool, counted by
        # Coverage).
        self._attachment_readouts: dict[int, AttachmentReadout] = {}
        self._sut_detects_by_marker_id: dict[int, bool] = {}
        self._sensor_seen_by_marker_id: dict[int, bool] = {}
        # RWR scope blips, one per platform radar the SUT hears, keyed by
        # attachment id.
        self._rwr_blips_by_attachment_id: dict[int, RadarBlip] = {}
```

Find where `__init__` first calls `self._refresh_markers()` and call `self._reload_attachments()` there instead (it ends by calling `_refresh_markers`). Add:

```python
    def _reload_attachments(self) -> None:
        """Re-reads every attachment from the store into
        self._attachments_by_owner (owner marker id -> list in order, None
        = the SUT), then refreshes the map and Object Browser through
        _refresh_markers. Called after anything adds, changes or removes an
        attachment or a platform; the 250 ms tick only reads the cache."""
        by_owner: dict[int | None, list[Attachment]] = {}
        for attachment in self._marker_store.load_attachments():
            by_owner.setdefault(attachment.owner_marker_id, []).append(attachment)
        self._attachments_by_owner = by_owner
        self._refresh_markers()
```

In `_on_emitter_added`, right after `marker = self._marker_store.add(...)`, add:

```python
        # The dialog's radar/EOIR choice becomes this platform's Radar 1 /
        # Sensor 1 attachments (fgcore.attachments.model.legacy_attachments
        # - the same conversion the database migration uses, so a newly
        # placed emitter behaves exactly like a migrated one).
        for attachment in legacy_attachments(
            radar_preset_id, eoir_sensor_preset_id, facing_deg, sector_width_deg, radar_rf_params,
        ):
            attachment.owner_marker_id = marker.id
            self._marker_store.add_attachment(attachment)
```

Replace its `self._refresh_markers()` call with `self._reload_attachments()`. Keep passing the flat fields into `MapMarker(...)` for now; Task 11 removes them. In `_on_marker_remove_requested`, `_clear_scenario_objects`, and every other place a marker is removed (`git grep -n "_marker_store.remove" -- fgcore/gui/main_window.py`), call `self._reload_attachments()` after the removal instead of (or in addition to, if `_refresh_markers` isn't called there) `_refresh_markers()`. The store already deletes the attachments (Task 3).

- [ ] **Step 5: End states and target lookup**

```python
    def _platform_end_state(self, marker: MapMarker, lat: float, lon: float, height_m: float) -> EndState:
        """One platform as a detection end: an aircraft is airborne with
        its tracked heading (0 when it has no state yet, as the old RWR
        check assumed); a facility, ship or marine craft has no heading."""
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            state = self._airborne_emitter_state.get(marker.id)
            return EndState(lat, lon, height_m, state["heading_deg"] if state else 0.0, True)
        return EndState(lat, lon, height_m, None, False)

    def _sut_end_state(self) -> EndState | None:
        """The SUT as a detection end, or None before its first telemetry."""
        if self._last_aircraft_position is None or self._last_aircraft_altitude_ft is None:
            return None
        lat, lon = self._last_aircraft_position
        return EndState(lat, lon, self._last_aircraft_altitude_ft * 0.3048, self._last_aircraft_heading_deg, True)

    def _ref_az_el(
        self, sensor: Attachment, observer: EndState, sut: EndState | None, platforms: dict[int, EndState],
    ) -> tuple[float, float] | None:
        """Azimuth/elevation from observer to a targeted sensor's target_ref
        object ("sut" or "marker:<id>"), or None when that object isn't
        known this tick (no SUT telemetry, platform deleted)."""
        ref = sensor.sensor.target_ref
        target = sut if ref == TARGET_SUT else platforms.get(target_marker_id(ref))
        if target is None:
            return None
        azimuth, elevation, _slant = target_az_el_range(observer, target)
        return azimuth, elevation

    def _rwr_blip_label(self, marker: MapMarker, radar: Attachment) -> str:
        """The RWR scope label for one platform radar: the platform's label
        ("S1") when it has one radar, "S1·R2" when it has several (R = the
        radar's place among that platform's radars)."""
        label = self._label_for_marker(marker.id)
        radars = [a for a in self._attachments_by_owner.get(marker.id, []) if a.type is AttachmentType.RADAR]
        if len(radars) <= 1:
            return label
        return f"{label}·R{radars.index(radar) + 1}"
```

- [ ] **Step 6: Rewrite the SUT part of `_update_los_readings`**

Replace the whole block from `if self._last_aircraft_position is not None and self._last_aircraft_altitude_ft is not None:` down to and including `self._radar_blips_by_marker_id = radar_blips` with the code below. **Keep everything after that line** (the Coverage / Chains / Timeline block) and change only its `covered_marker_ids` condition, as shown at the end.

```python
        sut = self._sut_end_state()
        if sut is not None:
            sut_lat, sut_lon, sut_height_m = sut.lat, sut.lon, sut.height_m
            sut_attachments = self._attachments_by_owner.get(None, [])
            sut_radars = [a for a in sut_attachments if a.type is AttachmentType.RADAR]
            sut_rcs = RCS_PRESETS.get(self._settings_store.get_sut_rcs_preset_id())
            sut_ir = EOIR_SIGNATURE_PRESETS.get(self._settings_store.get_sut_eoir_signature_preset_id())
            profiles = {kind: self._platform_profile_store.get(kind) for kind in
                        (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_MARINE,
                         MarkerKind.EMITTER_SHIP)}
            now_s = self._sim_elapsed_clock.now()
            # Pass 1: every platform's end state, so sensors targeted at a
            # platform ("marker:<id>") can find it in pass 2.
            platforms: dict[int, EndState] = {}
            placed: list[tuple[MapMarker, EndState]] = []
            for marker in self._emitter_markers:
                if marker.id is None:
                    continue
                pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
                if pos is None:
                    continue
                state = self._platform_end_state(marker, *pos)
                platforms[marker.id] = state
                placed.append((marker, state))
            readouts: dict[int, AttachmentReadout] = {}
            blips: dict[int, RadarBlip] = {}
            for marker, platform in placed:
                # Terrain line of sight between this platform and the SUT:
                # an aircraft uses the straight-line check, a ground/sea
                # platform its cached Az-El mask (whose reading is also the
                # ground receiver's RWR reading in direction 3).
                if platform.is_airborne:
                    reading = check_access_straight_line(
                        sut_lat, sut_lon, sut_height_m, platform.lat, platform.lon, platform.height_m, elevation_grid,
                    )
                    ground_reading = None
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
                    ground_reading = reading
                attachments = self._attachments_by_owner.get(marker.id, [])
                bearing_sut_to_platform = initial_bearing_deg(sut_lat, sut_lon, platform.lat, platform.lon)
                # Directions 1 and 2: each platform attachment detects the
                # SUT; the SUT's RWR hears each radiating platform radar.
                for attachment in attachments:
                    if attachment.type is AttachmentType.RADAR:
                        if sut_rcs is None:
                            result = AttachmentResult(False, None, None, REASON_NO_SIGNATURE)
                        else:
                            result = radar_detects(attachment, platform, sut, sut_rcs, reading)
                        heard = rwr_hears(sut, platform, attachment, elevation_grid)
                        if heard:
                            blips[attachment.id] = RadarBlip(
                                azimuth_deg=bearing_sut_to_platform, range_km=reading.slant_range_km,
                                label=self._rwr_blip_label(marker, attachment), kind=marker.kind,
                            )
                    else:
                        result = sensor_detects(
                            attachment, platform, sut, sut_ir, elevation_grid, now_s,
                            self._ref_az_el(attachment, platform, sut, platforms),
                        )
                        heard = None
                    readouts[attachment.id] = AttachmentReadout(
                        result.pd, result.signal_dbm, heard, result.detected, result.reason,
                    )
                combined = combine_platform(attachments, readouts)
                for target_dict, value in (
                    (self._sut_detection_by_marker_id, combined.detection_pd),
                    (self._signal_dbm_by_marker_id, combined.signal_dbm),
                    (self._sut_rwr_by_marker_id, combined.sut_rwr),
                    (self._eoir_by_marker_id, combined.eoir_pd),
                    (self._sensor_seen_by_marker_id, combined.sensor_seen),
                ):
                    if value is None:
                        target_dict.pop(marker.id, None)
                    else:
                        target_dict[marker.id] = value
                # Direction 3: the platform's RWR hears any radiating SUT
                # radar. A ground/sea platform's sector is its first
                # radar's facing/sector (where the old platform-level
                # facing migrated to); no radar = all-round.
                if sut_radars:
                    first_radar = next((a for a in attachments if a.type is AttachmentType.RADAR), None)
                    sector = None
                    if (first_radar is not None and first_radar.radar.facing_deg is not None
                            and first_radar.radar.sector_width_deg is not None):
                        sector = (first_radar.radar.facing_deg, first_radar.radar.sector_width_deg)
                    self._emitter_rwr_by_marker_id[marker.id] = any(
                        rwr_hears(platform, sut, radar, elevation_grid, ground_reading=ground_reading,
                                  receiver_sector=sector)
                        for radar in sut_radars
                    )
                else:
                    self._emitter_rwr_by_marker_id.pop(marker.id, None)
                # Direction 4: any SUT attachment detects this platform,
                # using the platform type's RCS / IR signature.
                if sut_attachments:
                    profile = profiles[marker.kind]
                    platform_rcs = RCS_PRESETS.get(profile.rcs_preset_id)
                    platform_ir = EOIR_SIGNATURE_PRESETS.get(profile.ir_signature_preset_id)
                    detects = False
                    for attachment in sut_attachments:
                        if attachment.type is AttachmentType.RADAR:
                            if platform_rcs is not None:
                                detects = detects or radar_detects(attachment, sut, platform, platform_rcs, reading).detected
                        else:
                            detects = detects or sensor_detects(
                                attachment, sut, platform, platform_ir, elevation_grid, now_s,
                                self._ref_az_el(attachment, sut, sut, platforms),
                            ).detected
                    self._sut_detects_by_marker_id[marker.id] = detects
                else:
                    self._sut_detects_by_marker_id.pop(marker.id, None)
            # Drop entries for platforms that no longer exist.
            live_ids = set(platforms)
            for stale_dict in (self._sut_detection_by_marker_id, self._signal_dbm_by_marker_id,
                               self._sut_rwr_by_marker_id, self._emitter_rwr_by_marker_id, self._eoir_by_marker_id,
                               self._sensor_seen_by_marker_id, self._sut_detects_by_marker_id):
                for stale_id in set(stale_dict) - live_ids:
                    del stale_dict[stale_id]
            self._attachment_readouts = readouts
            self._rwr_blips_by_attachment_id = blips
```

**Two details to preserve from the old block:**
- The old code read `elevation_grid` and returned early when it was None. Keep the lines above the replaced block untouched.
- Everything after the old `self._radar_blips_by_marker_id = radar_blips` line used `sut_lat`/`sut_lon`. Those names still exist above. The rest of the old block stays indented under `if sut is not None:` exactly as it was under the old `if`.

Change the Coverage condition in the remaining block to:

```python
                covered_marker_ids = {
                    marker.id
                    for marker in self._emitter_markers
                    if marker.id is not None
                    and (
                        (self._sut_detection_by_marker_id.get(marker.id) or 0.0) >= 0.5
                        or self._sut_rwr_by_marker_id.get(marker.id, False)
                        or (self._eoir_by_marker_id.get(marker.id) or 0.0) >= 0.5
                        or self._sensor_seen_by_marker_id.get(marker.id, False)
                    )
                }
```

Update the imports: add
`from fgcore.attachments.model import Attachment, AttachmentType, TARGET_SUT, legacy_attachments, target_marker_id`
and
`from fgcore.los.attachment_detection import REASON_NO_SIGNATURE, AttachmentReadout, AttachmentResult, EndState, combine_platform, radar_detects, rwr_hears, sensor_detects, target_az_el_range`.

Remove the `fgcore.los.detection` import names, `check_eoir_detection`, `check_rwr_detection` and `rcs_at_aspect` if nothing else in `main_window.py` uses them (check with `git grep -n "<name>" -- fgcore/gui/main_window.py`).

- [ ] **Step 7: Delete the replaced helpers; switch the RWR scope**

- Delete `_radar_constant_for_preset`, `_compute_sut_detection_probability` and `self._radar_constant_cache` (its `__init__` line), unless Step 1's grep found another caller. In that case leave a note in your report and keep only what that caller needs.
- Where the old code cleared `self._radar_blips_by_marker_id` (about line 2014, the disconnect/reset path), clear `self._rwr_blips_by_attachment_id`, `self._attachment_readouts`, `self._sut_detects_by_marker_id` and `self._sensor_seen_by_marker_id` instead.
- In `_on_sample`'s RWR scope update (about line 2071), replace the filtered dict with `self._rwr_blips_by_attachment_id`. It already contains only the radars the SUT hears:

```python
        self._rwr_scope_panel.set_blips(dict(self._rwr_blips_by_attachment_id))
```

Read `RwrScopePanel.set_blips` (`fgcore/gui/widgets/rwr_scope_panel.py:90` and `:211`) and confirm it uses the dict keys only as identities, not as marker ids. If it looks keys up as marker ids anywhere, report it, and key the dict by attachment id anyway; attachment ids never collide with each other.

- [ ] **Step 8: Run the test**

Run: `python verify_los_attachments_c1t4.py`
Expected: `ALL_CHECKS_PASSED`.

Then run the regression set: copy each into the worktree root, run it, delete it. All must still print `ALL_CHECKS_PASSED`:
- `SCRATCH\verify_workspace_smoke_t16.py`
- `verify_timeline_t14.py`
- `verify_azel_mask_t1.py`
- `verify_env_sweep_a1.py`
- `verify_telnet_batch_replies_a2.py`
- the three `verify_attachment_*` scripts from Tasks 1-3

`verify_los_karnataka_b3.py` and `verify_terrain_ui_b4.py` need the DTED folder argument `"d:\Project jaitra\FlightGear Saves\Flight Core V2\terrain_data\dted"`; run them too.

If a regression script fails **only** because it asserts the old, intentionally changed behaviour (for example a stale `_radar_blips_by_marker_id` attribute name), patch the scratch copy, keep the patched copy in `SCRATCH`, and say so in your report. Never weaken app code to satisfy an old script.

- [ ] **Step 9: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat(detection): line-of-sight tick computes every result per attachment; RWR scope shows one blip per radar; EOIR now works on every platform type

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Scenario format version 2

**Files:**
- Modify: `fgcore/mapping/scenario.py`, `fgcore/gui/main_window.py` (`_build_scenario_data`, `_populate_scenario`)
- Test: `verify_scenario_v2_c1t5.py` (throwaway)

**Interfaces:**
- Consumes: `attachment_to_dict`, `attachment_from_dict`, `validate_attachment_dict`, `legacy_attachments` (Task 1); `MarkerStore.replace_attachments` (Task 3); `MainWindow._reload_attachments`, `_attachments_by_owner` (Task 4).
- Produces:
  - `scenario.SCHEMA_VERSION = 2`, `scenario.SUPPORTED_SCHEMA_VERSIONS = (1, 2)`
  - `scenario.build_scenario_dict(name, emitters, sut, background, meta=None, sut_attachments=None) -> dict`
  - `scenario.emitter_attachment_dicts(emitter: dict) -> list[dict]`: a v2 entry's `"attachments"`, or a v1 entry's flat fields converted by `legacy_attachments`

**Ruling 14 (this task):** the SUT's attachments are saved as a **top-level** `"sut_attachments"` list, not inside `"sut"`. The `sut` block is omitted whenever no telemetry has arrived (`_build_scenario_data`), and the SUT's radars must not vanish from a file saved before FlightGear connects. Spec 1.4 put them inside `sut`; this changes only where they sit in the file. Cost if wrong: one key to move.

- [ ] **Step 1: Write the failing test** `verify_scenario_v2_c1t5.py`

GUI boilerplate plus `MainWindow` construction from the smoke test (`db_path=DB`, a started scenario). Then:

```python
import json
from fgcore.attachments.model import (Attachment, AttachmentType, RadarSettings, SensorSettings, attachment_to_dict,
                                      DETECT_GEOMETRY, POINT_SPINNING)
from fgcore.mapping import scenario
from fgcore.mapping.models import MarkerKind

assert scenario.SCHEMA_VERSION == 2 and scenario.SUPPORTED_SCHEMA_VERSIONS == (1, 2)
RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 0.0}

# v1 entry -> attachment dicts
v1_entry = {"kind": "emitter_ship", "name": "Old", "lat": 1.0, "lon": 2.0, "radar_preset_id": "Fire-control radar",
            "eoir_sensor_preset_id": "IR search and track", "facing_deg": 10.0, "sector_width_deg": 90.0, **RF}
dicts = scenario.emitter_attachment_dicts(v1_entry)
assert [d["name"] for d in dicts] == ["Radar 1", "Sensor 1"] and dicts[0]["radar"]["rf"] == RF
assert scenario.emitter_attachment_dicts({"attachments": [dicts[1]]}) == [dicts[1]]

# validation: v2 entries need an attachments list and each must be valid
good = scenario.build_scenario_dict("T", [{"kind": "emitter_ship", "name": "A", "lat": 1.0, "lon": 2.0,
                                           "attachments": dicts}], None, None, sut_attachments=[dicts[0]])
assert good["schema_version"] == 2 and good["sut_attachments"] == [dicts[0]]
assert scenario.validate_scenario_dict(good) == []
bad = json.loads(json.dumps(good))
bad["emitters"][0]["attachments"][0]["radar"]["preset_id"] = "Nope"
assert any("Unknown radar type" in e for e in scenario.validate_scenario_dict(bad))
bad = json.loads(json.dumps(good))
del bad["emitters"][0]["attachments"]
assert any("attachments" in e for e in scenario.validate_scenario_dict(bad))
bad = json.loads(json.dumps(good))
bad["sut_attachments"] = "x"
assert any("sut_attachments" in e for e in scenario.validate_scenario_dict(bad))
v1 = {"schema_version": 1, "name": "Old", "emitters": [v1_entry]}
assert scenario.validate_scenario_dict(v1) == []
assert any("schema_version" in e for e in scenario.validate_scenario_dict({**v1, "schema_version": 3}))

# MainWindow round trip: two radars + a spinning sensor on a ship, SUT attachments edited
ship = window._on_emitter_added(28.6, 77.2, MarkerKind.EMITTER_SHIP, "Frigate", 40.0, 25.0,
                                "Fire-control radar", None, 0.0, 120.0, RF)
store = window._marker_store
store.add_attachment(Attachment(AttachmentType.RADAR, "Aft radar", enabled=False,
                                radar=RadarSettings("Long-range search radar", None, 180.0, 120.0), owner_marker_id=ship))
store.add_attachment(Attachment(AttachmentType.SENSOR, "Mast camera", sensor=SensorSettings(
    pointing=POINT_SPINNING, spin_rate_deg_s=20.0, detection=DETECT_GEOMETRY, cone_half_angle_deg=12.0,
    max_range_km=30.0), owner_marker_id=ship))
store.replace_attachments(None, [Attachment(AttachmentType.SENSOR, "Pod", sensor=SensorSettings(target_ref=f"marker:{ship}"))])
window._reload_attachments()
before_ship = [attachment_to_dict(a) for a in window._attachments_by_owner[ship]]
before_sut = [attachment_to_dict(a) for a in window._attachments_by_owner[None]]
data = window._build_scenario_data()
assert data["schema_version"] == 2
entry = next(e for e in data["emitters"] if e["name"] == "Frigate")
assert entry["attachments"] == before_ship and "radar_preset_id" not in entry and "transmit_power_dbm" not in entry
assert data["sut_attachments"] == before_sut
path = Path(TMP) / "v2.json"
path.write_text(json.dumps(data), encoding="utf-8")
assert window.open_scenario_file(str(path))  # replaces the scenario's objects
frigate = next(m for m in store.load_all() if m.name == "Frigate")
assert [attachment_to_dict(a) for a in window._attachments_by_owner[frigate.id]] == before_ship
after_sut = window._attachments_by_owner[None]
assert [a.name for a in after_sut] == ["Pod"]
# the SUT sensor targeted the OLD ship id; after reload it must point at the new ship's id
assert after_sut[0].sensor.target_ref == f"marker:{frigate.id}", after_sut[0].sensor.target_ref

# v1 file: flat fields become attachments; the SUT's attachments are left alone
v1_path = Path(TMP) / "v1.json"
v1_path.write_text(json.dumps(v1), encoding="utf-8")
assert window.open_scenario_file(str(v1_path))
old = next(m for m in store.load_all() if m.name == "Old")
assert [a.name for a in window._attachments_by_owner[old.id]] == ["Radar 1", "Sensor 1"]
assert [a.name for a in window._attachments_by_owner[None]] == ["Pod"]
window.close()
print("ALL_CHECKS_PASSED")
```

`open_scenario_file` may show a "save changes?" question first; the boilerplate's patched `QMessageBox.question` returns `Yes`. If the smoke test patches it differently (`Discard`), use the smoke test's value so no save dialog opens.

**Ruling 15 (this task):** a SUT sensor's `target_ref` of `"marker:<id>"` is rewritten on load to the reloaded platform's new id. Platforms get new database ids every load, so a stale id would point at nothing. Each saved emitter entry gets an extra `"save_id"`: the marker id at save time, ignored by validation. `_populate_scenario` maps `save_id → new id` and rewrites every `"marker:<save_id>"` reference in SUT (and platform) sensors after all platforms exist. A reference to an id not in the file becomes `"sut"`.

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_scenario_v2_c1t5.py`
Expected: `AssertionError` on `SCHEMA_VERSION == 2` (or `SUPPORTED_SCHEMA_VERSIONS` missing).

- [ ] **Step 3: `fgcore/mapping/scenario.py`**

- Set `SCHEMA_VERSION = 2` and add `SUPPORTED_SCHEMA_VERSIONS = (1, 2)`. In `validate_scenario_dict`, accept any supported version:
  `if schema_version not in SUPPORTED_SCHEMA_VERSIONS: errors.append(f"unsupported schema_version: {schema_version!r} (this version of FlightCore understands {', '.join(map(str, SUPPORTED_SCHEMA_VERSIONS))})")`
- `build_scenario_dict(..., sut_attachments: list[dict] | None = None)`: when not None, store it as `data["sut_attachments"]`. Update the docstring.
- `_validate_emitter(emitter, index, schema_version)`. Pass the version through from `validate_scenario_dict`.
  - **Version 2:** the entry must have an `"attachments"` list (`f"{prefix}: missing or non-list 'attachments'"`). Each item is checked with `validate_attachment_dict(item, f"{prefix}.attachments[{i}]")`. The flat radar/RF checks are skipped, because version 2 never writes those fields. `facing_deg` is the exception (ruling 16): it is still checked as today, a number 0-360 or absent.
  - **Version 1:** keep today's flat checks exactly as they are.
  - Both versions keep the kind, name, lat/lon and route checks.
- `"sut_attachments"`: when present it must be a list, and each item passes `validate_attachment_dict(item, f"sut_attachments[{i}]")`.
- Add:

```python
def emitter_attachment_dicts(emitter: dict) -> list[dict]:
    """The attachment dicts for one validated scenario emitter entry: a
    version 2 entry's own "attachments" list, or a version 1 entry's flat
    radar/EOIR/RF/facing/sector fields converted with
    fgcore.attachments.model.legacy_attachments (unknown preset names are
    dropped, as the version 1 loader always did)."""
    if "attachments" in emitter:
        return list(emitter["attachments"])
    rf_values = {name: emitter.get(name) for name in RF_FIELD_NAMES}
    rf = rf_values if rf_values["transmit_power_dbm"] is not None else None
    return [
        attachment_to_dict(attachment)
        for attachment in legacy_attachments(
            emitter.get("radar_preset_id"), emitter.get("eoir_sensor_preset_id"),
            emitter.get("facing_deg"), emitter.get("sector_width_deg"), rf,
        )
    ]
```

Import `RF_FIELD_NAMES`, `attachment_to_dict`, `legacy_attachments` and `validate_attachment_dict` from `fgcore.attachments.model`. Reuse `RF_FIELD_NAMES` for the existing `rf_field_names` tuple in `_validate_emitter` instead of keeping a second copy.

- [ ] **Step 4: `MainWindow._build_scenario_data`**

In the emitter dict, remove the flat keys (`radar_preset_id` through `system_losses_db`), **except `facing_deg`**, which stays as the platform heading (ruling 16). Add:

```python
                "attachments": [attachment_to_dict(a) for a in self._attachments_by_owner.get(marker.id, [])],
                "save_id": marker.id,
```

Pass `sut_attachments=[attachment_to_dict(a) for a in self._attachments_by_owner.get(None, [])]` to `build_scenario_dict`.

- [ ] **Step 5: `MainWindow._populate_scenario`**

- Remove the flat-field reading (the `radar_preset_id`/`eoir_sensor_preset_id` stale-reference checks and `rf_fields`).
- For every emitter entry, compute `attachment_dicts = emitter_attachment_dicts(emitter)` first.
- **Pattern routes:** after `self._on_pattern_start_requested(...)`, take `marker_id = self._marker_store.load_all()[-1].id`.
- **Other entries:** call `marker_id = self._on_emitter_added(lat, lon, kind, name, range_km, mast_height_agl_m, None, None, emitter.get("facing_deg"), None, None)`. With no presets it creates no attachments; `facing_deg` only sets the platform heading (ruling 16). The existing "re-read the last marker" line can now use this returned id.
- In **both** cases, store the entry's attachments and remember the id mapping:

```python
                attachments = [attachment_from_dict(d) for d in attachment_dicts]
                self._marker_store.replace_attachments(marker_id, attachments)
                if isinstance(emitter.get("save_id"), int):
                    new_ids_by_save_id[emitter["save_id"]] = marker_id
```

(`new_ids_by_save_id: dict[int, int] = {}` is created before the loop.)

After the loop (before the background block):

```python
            if "sut_attachments" in data:
                self._marker_store.replace_attachments(None, [attachment_from_dict(d) for d in data["sut_attachments"]])
            self._remap_sensor_targets(new_ids_by_save_id)
            self._reload_attachments()
```

Add:

```python
    def _remap_sensor_targets(self, new_ids_by_save_id: dict[int, int]) -> None:
        """After a scenario load, points every sensor's "marker:<id>" target
        at the reloaded platform's new id (scenario files remember each
        platform's id at save time as "save_id"; ruling 15). A reference
        to an id the file didn't contain becomes "sut". Writes only the
        sensors that changed."""
        for attachment in self._marker_store.load_attachments():
            if attachment.type is not AttachmentType.SENSOR:
                continue
            old_id = target_marker_id(attachment.sensor.target_ref)
            if old_id is None:
                continue
            new_id = new_ids_by_save_id.get(old_id)
            new_ref = f"marker:{new_id}" if new_id is not None else TARGET_SUT
            if new_ref != attachment.sensor.target_ref:
                attachment.sensor.target_ref = new_ref
                self._marker_store.update_attachment(attachment)
```

Version 1 files never have `"sut_attachments"`, so the SUT's attachments are left alone (plan ruling 11). Import `attachment_from_dict`, `attachment_to_dict` and `emitter_attachment_dicts`.

Also allow `"save_id"` in `_validate_emitter`: optional, and an int when present (`f"{prefix}: 'save_id' must be an integer if present"`; reject bool).

- [ ] **Step 6: Run the test**

Run: `python verify_scenario_v2_c1t5.py`
Expected: `ALL_CHECKS_PASSED`. Re-run `verify_los_attachments_c1t4.py` and the smoke test from `SCRATCH`; both pass.

- [ ] **Step 7: Commit**

```bash
git add fgcore/mapping/scenario.py fgcore/gui/main_window.py
git commit -m "feat(scenario): schema version 2 saves each platform's and the SUT's attachments; version 1 files convert on load

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 6: Results tree with per-attachment rows; PDW export per radar

**Files:**
- Modify: `fgcore/gui/widgets/table_utils.py` (add `set_tree_cell`), `fgcore/gui/widgets/emitters_panel.py`, `fgcore/gui/main_window.py`
- Test: `verify_results_tree_c1t6.py` (throwaway)

**Interfaces:**
- Consumes: Task 4's `_attachments_by_owner`, `_attachment_readouts`, `_sut_detects_by_marker_id`, `_sensor_seen_by_marker_id`; `Attachment`, `AttachmentType` (Task 1); `AttachmentReadout` (Task 2).
- Produces:
  - `table_utils.set_tree_cell(item: QTreeWidgetItem, col: int, text: str, bg_rgb: tuple[int, int, int] | None = None) -> None`
  - `EmittersPanel._tree: QTreeWidget` (replaces `_table`). Top-level rows carry the marker id in `data(0, Qt.UserRole)`; child rows carry the attachment id in `data(0, Qt.UserRole + 1)`.
  - `EmittersPanel.refresh(readings, airborne_state=None, detection_by_marker_id=None, sut_rwr_by_marker_id=None, emitter_rwr_by_marker_id=None, eoir_by_marker_id=None, signal_dbm_by_marker_id=None, *, sut_detects_by_marker_id=None, sensor_seen_by_marker_id=None, attachments_by_owner=None, attachment_readouts=None)`
  - `EmittersPanel.platform_item(marker_id: int) -> QTreeWidgetItem | None`
  - Signal `EmittersPanel.attachment_properties_requested = Signal(int)` (attachment id)
  - Signal `EmittersPanel.pdw_export_requested = Signal(int, int, int, str)` (marker id, attachment id, session id, save path)
  - `EmittersPanel.open_pdw_export_dialog_for_marker(marker_id: int) -> bool` (False when that platform has no radar with real RF values)
  - `MainWindow._refresh_emitters_panel(lat: float, lon: float, heading_deg: float) -> None`

- [ ] **Step 1: Write the failing test** `verify_results_tree_c1t6.py`

Start with the GUI boilerplate and build `main` the way `SCRATCH\verify_workspace_smoke_t16.py` does (`WelcomeWindow(db_path=..., auto_launch=False).main_window`, then `start_new_scenario(ScenarioInfo(...))`). Then:

```python
import time
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QInputDialog
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings, SensorSettings, DETECT_GEOMETRY
from fgcore.gui.widgets import emitters_panel as ep
from fgcore.mapping.models import MarkerKind

RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 1000.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 3.0, "system_losses_db": 4.0}
main._last_aircraft_position = (28.60, 77.20)
main._last_aircraft_altitude_ft = 8000.0
main._last_aircraft_heading_deg = 30.0
main._last_sut_sample_received_at = time.time()
store = main._marker_store
site = main._on_emitter_added(28.62, 77.22, MarkerKind.EMITTER_STATIC, "Twin", 50.0, 10.0,
                              "Fire-control radar", None, None, None, None)
store.add_attachment(Attachment(AttachmentType.RADAR, "Radar 2", radar=RadarSettings("Long-range search radar", dict(RF)),
                                owner_marker_id=site))
store.add_attachment(Attachment(AttachmentType.SENSOR, "Sensor 1", sensor=SensorSettings(detection=DETECT_GEOMETRY),
                                owner_marker_id=site))
main._reload_attachments()
main._update_los_readings()
main._refresh_emitters_panel(28.60, 77.20, 30.0)
panel = main._emitters_panel
cols = ep._TABLE_COLUMNS
assert cols[-1] == "SUT detects" and "SUT detects" in ep._TABLE_COLUMN_TOOLTIPS
item = panel.platform_item(site)
assert item is not None and item.childCount() == 3
names = [item.child(i).text(cols.index("Name")) for i in range(3)]
assert names == ["Radar 1", "Radar 2", "Sensor 1"], names
assert item.child(0).text(cols.index("Type")) == "Radar" and item.child(2).text(cols.index("Type")) == "Sensor"
# platform row = combined values (ruling 5): best radar Pd
best = main._sut_detection_by_marker_id[site]
assert item.text(cols.index("Detection %")) == f"{best * 100:.0f}%"
# a child's tooltip is its readout reason
radar1 = main._attachments_by_owner[site][0]
assert item.child(0).toolTip(cols.index("Name")) == main._attachment_readouts[radar1.id].reason
# the SUT's migrated radar detects nothing here -> a Yes/No in SUT detects
assert item.text(cols.index("SUT detects")) in ("Yes", "No")

# expansion survives refreshes, including a structure change elsewhere
item.setExpanded(True)
main._refresh_emitters_panel(28.60, 77.20, 30.0)
assert panel.platform_item(site).isExpanded()
other = main._on_emitter_added(28.70, 77.30, MarkerKind.EMITTER_SHIP, "Frigate", 40.0, 25.0,
                               None, None, None, None, None)
main._update_los_readings()
main._refresh_emitters_panel(28.60, 77.20, 30.0)
assert panel.platform_item(site) is item and item.isExpanded() and panel.platform_item(other) is not None

# an off radar shows "(off)"
radar1.enabled = False
store.update_attachment(radar1)
main._reload_attachments()
main._update_los_readings()
main._refresh_emitters_panel(28.60, 77.20, 30.0)
assert item.child(0).text(cols.index("Name")) == "Radar 1 (off)"

# PDW export: one RF radar -> no question asked, that radar is exported
emitted = []
panel.pdw_export_requested.connect(lambda *args: emitted.append(args))
panel._available_sessions = [(7, "session 7")]
ep.ExportPdwDialog.exec = lambda self: QDialog.Accepted
ep.ExportPdwDialog.selected_session_id = lambda self: 7
ep.ExportPdwDialog.selected_save_path = lambda self: "out.csv"
radar2 = main._attachments_by_owner[site][1]
assert panel.open_pdw_export_dialog_for_marker(site) is True
assert emitted[-1] == (site, radar2.id, 7, "out.csv"), emitted
# two RF radars -> asks which
radar1.radar.rf = dict(RF)
store.update_attachment(radar1)
main._reload_attachments()
main._refresh_emitters_panel(28.60, 77.20, 30.0)
asked = []
QInputDialog.getItem = staticmethod(lambda *a, **k: (asked.append(a[3]) or "Radar 1", True))
assert panel.open_pdw_export_dialog_for_marker(site) is True
assert asked == [["Radar 1", "Radar 2"]] and emitted[-1][1] == radar1.id
# no RF radar -> False, nothing emitted
assert panel.open_pdw_export_dialog_for_marker(other) is False
# double-clicking a child asks for that attachment's Properties
opened = []
panel.attachment_properties_requested.connect(opened.append)
panel._on_item_double_clicked(item.child(2), 0)
assert opened == [main._attachments_by_owner[site][2].id]
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_results_tree_c1t6.py`
Expected: FAIL. `_refresh_emitters_panel` doesn't exist, or the column assert fails.

- [ ] **Step 3: `set_tree_cell` in `table_utils.py`**

Add below `set_cell`:

```python
def set_tree_cell(
    item: QTreeWidgetItem, col: int, text: str, bg_rgb: tuple[int, int, int] | None = None,
) -> None:
    """set_cell for a QTreeWidget row: rewrites the text and background of
    one column only when they differ from what is shown, so a refresh that
    changes nothing costs no repaint."""
    if item.text(col) != text:
        item.setText(col, text)
    if bg_rgb is not None:
        color = QColor(*bg_rgb)
        if item.background(col).color() != color:
            item.setBackground(col, QBrush(color))
            item.setForeground(col, readable_text_color(bg_rgb))
    elif item.background(col) != QBrush():
        item.setBackground(col, QBrush())
        item.setForeground(col, QBrush())
```

Add `QTreeWidgetItem` to the module's `PySide6.QtWidgets` import.

- [ ] **Step 4: Columns and tree in `emitters_panel.py`**

1. Append `"SUT detects"` as the last `_TABLE_COLUMNS` entry, with a comment saying what it is. Add its tooltip:

```python
    "SUT detects": "Does any radar or sensor attached to the SUT detect this platform right now? Uses the platform "
    "type's target signature from the Platform Library. \"--\" when the SUT has no attachments.",
```

2. Update the `"EOIR %"` tooltip and its column comment. EOIR is now computed for every platform type (spec section 4), and a platform with only geometry-only sensors shows Yes/No. Drop "Airborne-only".

3. Below `_TABLE_COLUMNS`, add named indices so no code counts from the end any more:

```python
_COL_ID, _COL_KIND, _COL_NAME = 0, 1, 2
_COL_DETECTION = _TABLE_COLUMNS.index("Detection %")
_COL_SIGNAL = _TABLE_COLUMNS.index("Signal (dBm)")
_COL_SUT_RWR = _TABLE_COLUMNS.index("SUT RWR")
_COL_EMITTER_RWR = _TABLE_COLUMNS.index("Emitter RWR")
_COL_EOIR = _TABLE_COLUMNS.index("EOIR %")
_COL_SUT_DETECTS = _TABLE_COLUMNS.index("SUT detects")
# Item data roles on the results tree: a platform row's marker id, an
# attachment row's attachment id.
_ROLE_MARKER_ID = Qt.ItemDataRole.UserRole
_ROLE_ATTACHMENT_ID = Qt.ItemDataRole.UserRole + 1


def _percent(value: float | None) -> str:
    """0.57 -> "57%", None -> "--"."""
    return f"{value * 100:.0f}%" if value is not None else "--"


def _yes_no(value: bool | None) -> str:
    """True -> "Yes", False -> "No", None -> "--"."""
    return "--" if value is None else ("Yes" if value else "No")
```

4. Signals: change `pdw_export_requested` to `Signal(int, int, int, str)  # marker_id, attachment_id, session_id, save_path` and add `attachment_properties_requested = Signal(int)  # attachment id`.

5. In `__init__`, initialise `self._platform_items: dict[int, QTreeWidgetItem] = {}` and `self._attachments_by_owner: dict = {}`. Replace the `QTableWidget` block (`self._table = QTableWidget(...)` through the header resize loop) with:

```python
        # One top-level row per emitter (its combined values) with one
        # child row per attached radar/sensor (that attachment's own
        # values). Rows are reused across refreshes (_sync_platform_items),
        # so an expanded platform stays expanded.
        self._tree = QTreeWidget()
        self._tree.setColumnCount(len(_TABLE_COLUMNS))
        self._tree.setHeaderLabels(list(_TABLE_COLUMNS))
        for col, label in enumerate(_TABLE_COLUMNS):
            tooltip = _TABLE_COLUMN_TOOLTIPS.get(label)
            if tooltip:
                self._tree.headerItem().setToolTip(col, tooltip)
        self._tree.setEditTriggers(QTreeWidget.NoEditTriggers)
        self._tree.setSelectionMode(QTreeWidget.NoSelection)
        self._tree.setRootIsDecorated(True)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_tree_context_menu)
        header = self._tree.header()
        header.setSectionResizeMode(_COL_ID, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(_COL_KIND, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(_COL_NAME, QHeaderView.Stretch)
        for col in range(3, len(_TABLE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
```

Replace `layout.addWidget(self._table)` with `layout.addWidget(self._tree)`. Add `QTreeWidget`, `QTreeWidgetItem` and `QInputDialog` to the imports, plus `from fgcore.attachments.model import Attachment, AttachmentType` and `set_tree_cell` from `table_utils`. Keep `QTableWidget`; the other three tables still use it.

6. Add the row-sync helpers:

```python
    def _sync_platform_items(self, readings: list[EmitterReading]) -> list[QTreeWidgetItem]:
        """Makes the tree's top-level rows match readings (one row per
        emitter, same order) and returns them in that order. An emitter
        that already had a row keeps the same QTreeWidgetItem, so its cells
        and children survive. Rows move only when the list of emitters or
        their order changed; then the expanded rows are re-expanded, since
        taking a row out of the tree forgets its expanded state."""
        wanted = [reading.marker.id for reading in readings]
        current = [self._tree.topLevelItem(i).data(0, _ROLE_MARKER_ID) for i in range(self._tree.topLevelItemCount())]
        if wanted != current:
            expanded = {marker_id for marker_id, item in self._platform_items.items() if item.isExpanded()}
            while self._tree.topLevelItemCount():
                self._tree.takeTopLevelItem(0)
            items = {}
            for marker_id in wanted:
                item = self._platform_items.get(marker_id) or QTreeWidgetItem()
                item.setData(0, _ROLE_MARKER_ID, marker_id)
                items[marker_id] = item
                self._tree.addTopLevelItem(item)
                item.setExpanded(marker_id in expanded)
            self._platform_items = items
        return [self._platform_items[marker_id] for marker_id in wanted]

    @staticmethod
    def _sync_attachment_items(item: QTreeWidgetItem, attachments: list[Attachment]) -> None:
        """Makes item's children one row per attachment, in list order,
        rebuilding them only when the attachment ids or their order
        changed."""
        wanted = [attachment.id for attachment in attachments]
        current = [item.child(i).data(0, _ROLE_ATTACHMENT_ID) for i in range(item.childCount())]
        if wanted == current:
            return
        item.takeChildren()
        for attachment in attachments:
            child = QTreeWidgetItem()
            child.setData(0, _ROLE_ATTACHMENT_ID, attachment.id)
            item.addChild(child)

    @staticmethod
    def _fill_attachment_item(child: QTreeWidgetItem, attachment: Attachment, readout) -> None:
        """One attachment's own values. A radar fills Detection %, Signal
        and SUT RWR (whether the SUT hears it). A sensor fills EOIR %: its
        Pd for an EOIR sensor, Yes/No for a geometry-only one. Cells that
        don't apply to the type stay empty. "--" = not computed yet (no
        SUT telemetry). Every cell's tooltip is the readout's reason, such
        as "out of sector"."""
        set_tree_cell(child, _COL_KIND, attachment.type.display_name)
        set_tree_cell(child, _COL_NAME, attachment.name if attachment.enabled else f"{attachment.name} (off)")
        if attachment.type is AttachmentType.RADAR:
            set_tree_cell(child, _COL_DETECTION, _percent(readout.pd if readout else None))
            signal = readout.signal_dbm if readout else None
            set_tree_cell(child, _COL_SIGNAL, f"{signal:.1f}" if signal is not None else "--")
            set_tree_cell(child, _COL_SUT_RWR, _yes_no(readout.heard_by_sut if readout else None))
        elif readout is not None and readout.pd is not None:
            set_tree_cell(child, _COL_EOIR, _percent(readout.pd))
        else:
            set_tree_cell(child, _COL_EOIR, _yes_no(readout.detected if readout else None))
        reason = readout.reason if readout else ""
        if child.toolTip(_COL_NAME) != reason:
            for col in range(len(_TABLE_COLUMNS)):
                child.setToolTip(col, reason)

    def platform_item(self, marker_id: int) -> QTreeWidgetItem | None:
        """The top-level row for one emitter, or None when it isn't listed."""
        return self._platform_items.get(marker_id)
```

- [ ] **Step 5: Rewrite `refresh` onto the tree**

Change the signature to the one in **Interfaces**. Rewrite the docstring: describe the platform row (combined values, plan ruling 5), the child rows, and each new dict. Keep the in-place update explanation.

In the body:
- Default every new dict to `{}`.
- Store `self._attachments_by_owner = attachments_by_owner`.
- Replace the `rowCount` resize with `items = self._sync_platform_items(readings)`.
- Loop with `for item, reading in zip(items, readings):`.
- Replace every `set_cell(self._table, row, <col>, ` with `set_tree_cell(item, <col>, `. Columns 0-16 keep their numeric indices.
- The `"#"` column, which used `str(row + 1)`, now uses `str(index + 1)` from `enumerate(zip(items, readings))`.

Replace the last five cells (Detection % through EOIR %) with:

```python
            marker_id = marker.id
            set_tree_cell(item, _COL_DETECTION, _percent(detection_by_marker_id.get(marker_id)))
            signal_dbm = signal_dbm_by_marker_id.get(marker_id)
            set_tree_cell(item, _COL_SIGNAL, f"{signal_dbm:.1f}" if signal_dbm is not None else "--")
            set_tree_cell(item, _COL_SUT_RWR, _yes_no(sut_rwr_by_marker_id.get(marker_id)))
            set_tree_cell(item, _COL_EMITTER_RWR, _yes_no(emitter_rwr_by_marker_id.get(marker_id)))
            # EOIR %: the best EOIR sensor's Pd; with only geometry-only
            # sensors, whether any of them sees the SUT (ruling 5).
            eoir_prob = eoir_by_marker_id.get(marker_id)
            if eoir_prob is None and marker_id in sensor_seen_by_marker_id:
                set_tree_cell(item, _COL_EOIR, _yes_no(sensor_seen_by_marker_id[marker_id]))
            else:
                set_tree_cell(item, _COL_EOIR, _percent(eoir_prob))
            set_tree_cell(item, _COL_SUT_DETECTS, _yes_no(sut_detects_by_marker_id.get(marker_id)))
            attachments = attachments_by_owner.get(marker_id, [])
            self._sync_attachment_items(item, attachments)
            for child_index, attachment in enumerate(attachments):
                self._fill_attachment_item(
                    item.child(child_index), attachment, attachment_readouts.get(attachment.id),
                )
```

Delete the old local `rwr_cell_text` helper. In `clear()`, replace `self._table.setRowCount(0)` with `self._tree.clear()` and `self._platform_items = {}`.

- [ ] **Step 6: Double-click, context menu and PDW per radar**

Replace `_on_row_double_clicked`, `_on_table_context_menu`, `_open_pdw_export_dialog` and `open_pdw_export_dialog_for_marker` with:

```python
    def _marker_for_item(self, item: QTreeWidgetItem) -> MapMarker | None:
        """The emitter a platform row (top level) belongs to."""
        marker_id = item.data(0, _ROLE_MARKER_ID)
        return next((reading.marker for reading in self._readings if reading.marker.id == marker_id), None)

    def _rf_radars(self, marker_id: int, attachment_id: int | None = None) -> list[Attachment]:
        """The radars with real RF values on one platform (only
        attachment_id's radar when given): the ones a PDW list can be built
        from."""
        return [
            a for a in self._attachments_by_owner.get(marker_id, [])
            if a.type is AttachmentType.RADAR and a.radar.rf is not None
            and (attachment_id is None or a.id == attachment_id)
        ]

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        """An attachment row asks for that attachment's Properties; an
        airborne emitter's row opens its live control dialog, as before."""
        if item.parent() is not None:
            self.attachment_properties_requested.emit(item.data(0, _ROLE_ATTACHMENT_ID))
            return
        marker = self._marker_for_item(item)
        if marker is not None and marker.kind is MarkerKind.EMITTER_AIRBORNE:
            self._open_control_dialog(marker)

    def _on_tree_context_menu(self, pos) -> None:
        """Right-click menu. A platform row: Export PDW list... from any of
        its real-RF radars. An attachment row: Export PDW list... (a radar
        with real RF values only) and Properties.... A greyed-out export
        says why in its tooltip."""
        item = self._tree.itemAt(pos)
        if item is None:
            return
        platform_item = item.parent() or item
        marker = self._marker_for_item(platform_item)
        if marker is None:
            return
        attachment_id = item.data(0, _ROLE_ATTACHMENT_ID) if item.parent() is not None else None
        radars = self._rf_radars(marker.id, attachment_id)
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        export_action = menu.addAction("Export PDW list...")
        export_action.setEnabled(bool(radars))
        if not radars:
            export_action.setToolTip(
                "No radar here uses real RF values - turn on \"Use real RF values\" in the radar's Properties first."
            )
        properties_action = menu.addAction("Properties...") if attachment_id is not None else None
        chosen = menu.exec(self._tree.viewport().mapToGlobal(pos))
        menu.deleteLater()
        if chosen is export_action:
            self._open_pdw_export_dialog(marker, radars)
        elif properties_action is not None and chosen is properties_action:
            self.attachment_properties_requested.emit(attachment_id)

    def _open_pdw_export_dialog(self, marker: MapMarker, radars: list[Attachment]) -> None:
        """Asks which radar when there is more than one (spec 2.4), then the
        session and file, and emits pdw_export_requested for that radar."""
        radar = radars[0]
        if len(radars) > 1:
            names = [a.name for a in radars]
            name, ok = QInputDialog.getItem(self, "Export PDW list", f"Radar on {marker.name}:", names, 0, False)
            if not ok:
                return
            radar = radars[names.index(name)]
        dialog = ExportPdwDialog(f"{marker.name} - {radar.name}", self._available_sessions, self)
        if dialog.exec() != QDialog.Accepted:
            return
        session_id = dialog.selected_session_id()
        save_path = dialog.selected_save_path()
        if session_id is None or save_path is None:
            return
        self.pdw_export_requested.emit(marker.id, radar.id, session_id, save_path)

    def open_pdw_export_dialog_for_marker(self, marker_id: int) -> bool:
        """Analysis > Export PDW for one platform. Returns False (and opens
        nothing) when this panel doesn't list it or it has no radar with
        real RF values."""
        marker = next((reading.marker for reading in self._readings if reading.marker.id == marker_id), None)
        radars = self._rf_radars(marker_id)
        if marker is None or not radars:
            return False
        self._open_pdw_export_dialog(marker, radars)
        return True
```

`has_marker` stays. Search the panel for any remaining `self._table` (`git grep -n "self\._table\b" -- fgcore/gui/widgets/emitters_panel.py`) and convert each hit.

- [ ] **Step 7: MainWindow**

1. Move the `self._emitters_panel.refresh(...)` call out of `_on_sample` into a new method, and pass the new dictionaries:

```python
    def _refresh_emitters_panel(self, lat: float, lon: float, heading_deg: float) -> None:
        """Pushes the latest readings and detection results into the
        Emitters dock's results tree: one row per emitter (its combined
        values), one child row per attached radar/sensor. Called from
        _on_sample, once per telemetry packet."""
        self._emitters_panel.refresh(
            compute_emitter_readings(lat, lon, heading_deg, self._emitter_markers),
            self._airborne_emitter_state,
            self._sut_detection_by_marker_id,
            self._sut_rwr_by_marker_id,
            self._emitter_rwr_by_marker_id,
            self._eoir_by_marker_id,
            self._signal_dbm_by_marker_id,
            sut_detects_by_marker_id=self._sut_detects_by_marker_id,
            sensor_seen_by_marker_id=self._sensor_seen_by_marker_id,
            attachments_by_owner=self._attachments_by_owner,
            attachment_readouts=self._attachment_readouts,
        )
```

In `_on_sample`: `if self._emitter_markers: self._refresh_emitters_panel(sample.latitude_deg, sample.longitude_deg, sample.heading_deg)`.

2. Replace `_on_pdw_export_requested` with:

```python
    def _on_pdw_export_requested(self, marker_id: int, attachment_id: int, session_id: int, save_path: str) -> None:
        """Builds and writes a PDW CSV for one radar (attachment_id) on
        marker_id from session_id's recorded SUT/emitter positions - see
        docs/superpowers/specs/2026-11-12-pdw-export-design.md. The radar's
        own real RF values drive the power timeline and pulse train.
        Read-only against the log database."""
        attachment = next((a for a in self._attachments_by_owner.get(marker_id, []) if a.id == attachment_id), None)
        if attachment is None or attachment.radar is None or attachment.radar.rf is None:
            self.statusBar().showMessage("Can't export: that radar has no real RF values set.", 8000)
            return
        rf = attachment.radar.rf
        conn = database.connect(self._db_path)
        try:
            sut_rows = database.fetch_session_samples(conn, session_id)
            all_emitter_rows = database.fetch_session_emitter_samples(conn, session_id)
        finally:
            conn.close()
        emitter_rows = [row for row in all_emitter_rows if row["marker_id"] == marker_id]
        timeline = build_power_timeline(
            sut_rows, emitter_rows,
            rf["transmit_power_dbm"], rf["antenna_gain_dbi"], rf["frequency_mhz"], rf["system_losses_db"],
        )
        pulses = resample_to_pulses(timeline, rf["pri_us"])
        if not pulses:
            self.statusBar().showMessage(
                f"Can't export: session #{session_id} has fewer than 2 logged positions for this emitter.", 8000,
            )
            return
        write_pdw_csv(save_path, pulses, rf["frequency_mhz"], rf["pulse_width_us"])
        self.statusBar().showMessage(f"Exported {len(pulses):,} PDWs to {save_path}", 8000)
```

3. In `_on_export_pdw_action`, use the new return value:

```python
        marker_id = self._object_browser_panel.selected_marker_id()
        if marker_id is None or not self._emitters_panel.open_pdw_export_dialog_for_marker(marker_id):
            self.statusBar().showMessage(
                "Select a platform with a radar that uses real RF values in the Object Browser to export its PDW.",
                6000,
            )
```

4. Run `git grep -n "_emitters_panel\._table\|emitters_panel\._table" -- "*.py"`. Any hit in `fgcore/` must move to `_tree`.

- [ ] **Step 8: Run the test**

Run: `python verify_results_tree_c1t6.py`
Expected: `ALL_CHECKS_PASSED`. Then re-run `SCRATCH\verify_los_attachments_c1t4.py` (copy in, run, delete); it must still pass. Copy the new script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 9: Commit**

```bash
git add fgcore/gui/widgets/table_utils.py fgcore/gui/widgets/emitters_panel.py fgcore/gui/main_window.py
git commit -m "feat(emitters): results tree with one row per attachment, SUT detects column, PDW export per radar

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Radar and Sensor forms, the performance panel, EmitterForm on top of RadarForm

**Files:**
- Create: `fgcore/gui/widgets/attachment_forms.py`
- Modify: `fgcore/los/attachment_detection.py` (add `pd_at_range`), `fgcore/gui/widgets/emitter_form.py`
- Test: `verify_attachment_forms_c1t7.py` (throwaway)

**Interfaces:**
- Consumes: `RadarSettings`, `SensorSettings`, constants, `radar_field_errors`, `sensor_field_errors`, `radar_warnings`, `RF_FIELD_NAMES` (Task 1); `range_at_pd` (Task 2).
- Produces:
  - `attachment_detection.pd_at_range(radar: RadarSettings, rcs_m2: float, range_km: float) -> float`
  - `attachment_forms.make_spin(minimum, maximum, decimals, value, tooltip) -> QDoubleSpinBox`, `select_data(combo, data) -> None`, `form_widget() -> tuple[QWidget, QFormLayout]`, `FALLBACK_RF_PRESET_NAME = "Fire-control radar"`, `SPEED_OF_LIGHT_M_S = 299792458.0`
  - `class RadarForm(QObject)`:
    - `changed` signal
    - `__init__(airborne: bool, allow_none: bool = False, show_identity: bool = True, show_pointing: bool = True, parent=None)`
    - groups `"identity"` (only if `show_identity`), `"radar"`, `"mode"`, `"antenna"`, `"transmitter"`, `"receiver"`
    - `group(name) -> QWidget`, `set_identity(name: str, enabled: bool)`, `name() -> str`, `is_enabled() -> bool`
    - `set_settings(settings: RadarSettings | None)`, `settings() -> RadarSettings | None`, `rf_params() -> dict | None`
    - `validation_errors() -> dict[str, str]`, `show_errors(errors)`
    - widget attributes `preset_combo`, `enable_rf_checkbox`, `facing_spin`, `sector_width_spin` (both None when `show_pointing` is False), `pri_spin`, `pulse_width_spin`, `warning_label`
  - `class SensorForm(QObject)`:
    - `changed` signal
    - `__init__(airborne: bool, targets: list[tuple[str, str]], parent=None)`; `targets` holds `(label, target_ref)` pairs
    - groups `"identity"`, `"fov"`, `"pointing"`, `"constraints"`, `"detection"`
    - same `group`/`set_identity`/`name`/`is_enabled`/`set_settings(SensorSettings)`/`settings() -> SensorSettings`/`validation_errors`/`show_errors` methods
    - `set_eoir_range_text(text: str)`, `set_warning(text: str)`
  - `class PdRangeGraph(QWidget)`: `set_curve(points: list[tuple[float, float]], marks: list[tuple[float, str]]) -> None`
  - `class RadarPerformancePanel(QWidget)`:
    - `update_from(settings: RadarSettings | None, target_rcs_m2: float, target_label: str) -> None`
    - `values: dict[str, str]`, the shown text by key: `"prf"`, `"duty"`, `"average_power"`, `"unambiguous_range"`, `"range_resolution"`, `"range_pd50"`, `"range_pd90"`
  - `EmitterForm` keeps every public method `AddEmitterDialog` uses, with unchanged values. The Properties window uses only its `"basic"` group; that group adds `"Heading (°)"` for Facility/Ship/Marine (ruling 16) and the mast height when `show_position` is True. `marker_fields()` returns only name, range, mast height, lat/lon and `facing_deg` (heading).

- [ ] **Step 1: Write the failing test** `verify_attachment_forms_c1t7.py`

GUI boilerplate (no `MainWindow` needed), then:

```python
import math
from fgcore.attachments.model import (RadarSettings, SensorSettings, FOV_RECTANGULAR, POINT_FIXED, POINT_SPINNING,
                                      POINT_TARGETED, DETECT_EOIR, DETECT_GEOMETRY)
from fgcore.los.attachment_detection import pd_at_range, range_at_pd
from fgcore.gui.widgets.attachment_forms import RadarForm, SensorForm, RadarPerformancePanel, PdRangeGraph
from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.mapping.models import MarkerKind

RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 1000.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 3.0, "system_losses_db": 4.0}
# pd_at_range inverts range_at_pd on both paths
for s in (RadarSettings("Fire-control radar"), RadarSettings("Fire-control radar", dict(RF))):
    r = range_at_pd(s, 5.0, 0.5)
    assert abs(pd_at_range(s, 5.0, r) - 0.5) < 1e-6, (s, r)

# RadarForm round trip; 360-degree sector means all-round (None, None)
form = RadarForm(airborne=False)
changes = []
form.changed.connect(lambda: changes.append(1))
form.set_identity("Search", True)
form.set_settings(RadarSettings("Long-range search radar", dict(RF), 45.0, 90.0))
assert changes == [], "loading values is not a user change"
assert form.settings() == RadarSettings("Long-range search radar", dict(RF), 45.0, 90.0)
assert form.name() == "Search" and form.is_enabled()
form.set_settings(RadarSettings("Fire-control radar"))
assert form.settings() == RadarSettings("Fire-control radar") and form.rf_params() is None
form.sector_width_spin.setValue(90.0)
assert form.settings().sector_width_deg == 90.0 and changes, "user edit emits changed"
form.sector_width_spin.setValue(360.0)
assert form.settings().facing_deg is None and form.settings().sector_width_deg is None
# PRI not longer than the pulse width -> error on pri_us; duty > 50% -> warning only
form.enable_rf_checkbox.setChecked(True)
form.pulse_width_spin.setValue(10.0)
form.pri_spin.setValue(5.0)
assert "pri_us" in form.validation_errors()
form.pri_spin.setValue(15.0)
assert form.validation_errors() == {} and "Duty cycle" in form.warning_label.text()
form.name_edit.setText("")
assert "name" in form.validation_errors()
# airborne: facing is relative to the nose
assert "nose" in RadarForm(airborne=True).facing_spin.toolTip()
assert RadarForm(airborne=True, show_pointing=False).facing_spin is None

# SensorForm round trip for each pointing mode
targets = [("SUT", "sut"), ("Facility 1", "marker:4")]
sform = SensorForm(airborne=False, targets=targets)
for s in (
    SensorSettings(cone_half_angle_deg=20.0, pointing=POINT_TARGETED, target_ref="marker:4", detection=DETECT_GEOMETRY),
    SensorSettings(fov_shape=FOV_RECTANGULAR, horizontal_half_angle_deg=30.0, vertical_half_angle_deg=5.0,
                   pointing=POINT_FIXED, fixed_az_deg=270.0, fixed_el_deg=-3.0, max_range_km=40.0),
    SensorSettings(pointing=POINT_SPINNING, spin_rate_deg_s=12.0, spin_el_deg=2.0, min_range_km=1.0,
                   detection=DETECT_EOIR, eoir_preset_id="IR search and track"),
):
    sform.set_settings(s)
    assert sform.settings() == s, (sform.settings(), s)
# a target the list doesn't have is kept, not silently swapped
sform.set_settings(SensorSettings(target_ref="marker:99"))
assert sform.settings().target_ref == "marker:99"
sform.set_settings(SensorSettings(min_range_km=10.0, max_range_km=40.0))
sform.max_range_spin.setValue(5.0)
assert "max_range_km" in sform.validation_errors()

# Performance numbers: PRI 1000 us, tau 1 us
panel = RadarPerformancePanel()
panel.update_from(RadarSettings("Fire-control radar", dict(RF)), 5.0, "SUT")
v = panel.values
assert v["prf"] == "1000.0 Hz" and v["duty"] == "0.100%", v
assert v["unambiguous_range"] == "149.9 km" and v["range_resolution"] == "149.9 m", v
r50 = range_at_pd(RadarSettings("Fire-control radar", dict(RF)), 5.0, 0.5)
assert v["range_pd50"].startswith(f"{r50:.1f} km"), v
panel.update_from(RadarSettings("Fire-control radar"), 5.0, "SUT")  # abstract: RF rows hidden, ranges shown
assert panel.values["prf"] == "" and panel.values["range_pd90"].endswith("against SUT")
panel.resize(400, 400)
assert not panel.grab().isNull()

# EmitterForm/AddEmitterDialog keep their old values (ground: facing 0, sector 360)
dialog = AddEmitterDialog(MarkerKind.EMITTER_STATIC, None, default_radar_preset_id="Fire-control radar")
assert dialog.radar_preset_id() == "Fire-control radar" and dialog.facing_deg() == 0.0
assert dialog.sector_width_deg() == 360.0 and dialog.radar_rf_params() is None
air = AddEmitterDialog(MarkerKind.EMITTER_AIRBORNE, None)
assert air.facing_deg() is None and air.sector_width_deg() is None and air.radar_preset_id() is None
print("ALL_CHECKS_PASSED")
```

If the printed duty or range resolution differs only in the last digit because of rounding, check the format strings in Step 4 against the test. Do not change the formulas.

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_attachment_forms_c1t7.py`
Expected: `ImportError` (`pd_at_range` or `attachment_forms`).

- [ ] **Step 3: `pd_at_range` in `attachment_detection.py`**

Add after `range_at_pd`:

```python
def pd_at_range(radar: RadarSettings, rcs_m2: float, range_km: float) -> float:
    """This radar's detection probability against a target of rcs_m2 at
    range_km, from the same two models radar_detects uses: the dBm link
    budget when rf is set, else the preset's abstract reference-range
    model. No gates (terrain, sector): it is the curve the Performance
    page plots."""
    preset = RADAR_PRESETS[radar.preset_id]
    if radar.rf is not None:
        rf = radar.rf
        pd, _signal_dbm = compute_detection_probability_from_rf(
            range_km, rcs_m2, preset.pfa, rf["transmit_power_dbm"], rf["antenna_gain_dbi"], rf["frequency_mhz"],
            rf["receiver_bandwidth_mhz"], rf["noise_figure_db"], rf["system_losses_db"],
        )
        return pd
    return compute_detection_probability(range_km, rcs_m2, _radar_k(radar.preset_id), preset.pfa)
```

- [ ] **Step 4: Create `fgcore/gui/widgets/attachment_forms.py`**

```python
"""Input forms for attached radars and sensors (docs/superpowers/specs/
2026-12-10-attached-objects-c1-design.md, section 3.4).

- RadarForm: every Radar setting, in STK's radar page groups. identity:
  name and Radiating. radar: type preset and "Use real RF values". mode:
  pulse width, PRI, PRF (read-only), Pfa (read-only). antenna: gain,
  facing and sector width. transmitter: frequency and peak power.
  receiver: bandwidth, noise figure and losses. EmitterForm reuses it,
  without the identity group, for the Add Emitter dialog.
- SensorForm: a Sensor's identity, field of view, pointing, constraints
  (range limits) and detection groups.
- PdRangeGraph: a small QPainter plot of detection probability against
  range.
- RadarPerformancePanel: the Radar Performance page (derived numbers and
  the graph), read-only.

Each form builds its widgets once. group(name) returns one group as a
widget with its own form layout; the host (a dialog, or a Properties
window page) adds it to a layout, which reparents it. `changed` fires on
every user edit, never while set_settings/set_identity fill the fields.
Field errors use field_errors.py (red border plus a message under the
field). Styling comes only from theme.qss."""

import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

from fgcore.attachments.model import (
    DETECT_EOIR, DETECT_GEOMETRY, FOV_CONIC, FOV_RECTANGULAR, POINT_FIXED, POINT_SPINNING, POINT_TARGETED,
    RadarSettings, SensorSettings, radar_field_errors, radar_warnings, sensor_field_errors,
)
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.attachment_detection import pd_at_range, range_at_pd
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS

FALLBACK_RF_PRESET_NAME = "Fire-control radar"
SPEED_OF_LIGHT_M_S = 299792458.0
_GRAPH_SAMPLES = 120


def make_spin(minimum: float, maximum: float, decimals: int, value: float, tooltip: str) -> QDoubleSpinBox:
    """A QDoubleSpinBox limited to minimum..maximum with the given number
    of decimals, starting at value, with a tooltip."""
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setValue(value)
    spin.setToolTip(tooltip)
    return spin


def select_data(combo: QComboBox, data) -> None:
    """Selects the item whose data equals `data`; None (or an id no longer
    in the combo, such as a removed preset) selects the first item."""
    index = combo.findData(data) if data is not None else -1
    combo.setCurrentIndex(index if index >= 0 else 0)


def form_widget() -> tuple[QWidget, QFormLayout]:
    """An empty widget with a zero-margin QFormLayout, one per group."""
    widget = QWidget()
    form = QFormLayout(widget)
    form.setContentsMargins(0, 0, 0, 0)
    form.setSpacing(8)
    return widget, form


class RadarForm(QObject):
    """Every setting of one attached radar. airborne: the owner is an
    aircraft or the SUT, so Facing is relative to the nose. allow_none:
    the type combo starts with "None (geometric LOS only)", which the Add
    Emitter dialog uses for "no radar" (settings() is then None).
    show_identity: build the name/Radiating group (an attachment's
    Properties; the Add Emitter dialog names the platform instead).
    show_pointing: build Facing and Sector width (the Add Emitter dialog
    leaves them out for an aircraft, as it always did)."""

    changed = Signal()

    def __init__(self, airborne: bool, allow_none: bool = False, show_identity: bool = True,
                 show_pointing: bool = True, parent=None):
        super().__init__(parent)
        self._loading = False
        self._show_identity = show_identity

        self.name_edit = QLineEdit()
        self._name_error = make_error_label()
        self.enabled_checkbox = QCheckBox("Radiating")
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip(
            "Off = emission control: this radar neither detects anything nor is heard by any RWR."
        )
        self.preset_combo = QComboBox()
        if allow_none:
            self.preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.preset_combo.addItem(preset_name, preset_name)
        self.preset_combo.setToolTip(
            "Radar type preset: sets the probability of false alarm and the abstract reference-range model, "
            "and fills the RF values below."
        )
        self.enable_rf_checkbox = QCheckBox("Use real RF values")
        self.enable_rf_checkbox.setToolTip(
            "Drive detection from the transmitter, antenna and receiver values (dBm link budget) "
            "instead of the radar type's abstract reference range."
        )
        self.transmit_power_spin = make_spin(-50.0, 120.0, 1, 0.0, "Peak transmit power, dBm.")
        self.antenna_gain_spin = make_spin(-10.0, 60.0, 1, 0.0, "Antenna gain, dBi (assumed equal transmit/receive).")
        self.frequency_spin = make_spin(1.0, 100000.0, 1, 1.0, "Carrier frequency, MHz.")
        self.pulse_width_spin = make_spin(0.001, 1000.0, 3, 0.001, "Pulse width, microseconds.")
        self.pri_spin = make_spin(0.01, 1000000.0, 2, 0.01, "Pulse repetition interval, microseconds.")
        self.receiver_bandwidth_spin = make_spin(0.001, 1000.0, 3, 0.001, "Receiver (matched-filter) bandwidth, MHz.")
        self.noise_figure_spin = make_spin(0.0, 30.0, 1, 0.0, "Receiver noise figure, dB.")
        self.system_losses_spin = make_spin(
            0.0, 30.0, 1, 0.0, "Lumped non-free-space losses (feeder, atmospheric, etc.), dB."
        )
        self._rf_spins = {
            "transmit_power_dbm": self.transmit_power_spin, "antenna_gain_dbi": self.antenna_gain_spin,
            "frequency_mhz": self.frequency_spin, "pulse_width_us": self.pulse_width_spin, "pri_us": self.pri_spin,
            "receiver_bandwidth_mhz": self.receiver_bandwidth_spin, "noise_figure_db": self.noise_figure_spin,
            "system_losses_db": self.system_losses_spin,
        }
        # Each RF spin's own description, kept so _on_rf_enabled_toggled
        # can add (and later drop) the reason it is greyed out.
        self._rf_tooltips = {spin: spin.toolTip() for spin in self._rf_spins.values()}
        self._rf_errors = {name: make_error_label() for name in ("frequency_mhz", "pulse_width_us", "pri_us")}
        self._on_rf_enabled_toggled(False)
        self.prf_label = QLabel()
        self.prf_label.setToolTip("Pulse repetition frequency = 1 / PRI.")
        self.pfa_label = QLabel()
        self.pfa_label.setToolTip("Probability of false alarm, set by the radar type preset.")
        self.warning_label = QLabel()
        self.warning_label.setObjectName("mutedLabel")
        self.warning_label.setWordWrap(True)

        if show_pointing:
            facing_tip = (
                "Direction the antenna faces, relative to the aircraft's nose (0 = straight ahead)."
                if airborne else "Compass bearing the antenna faces, 0 = north."
            )
            self.facing_spin = make_spin(0.0, 359.9, 1, 0.0, f"{facing_tip} Only matters if Sector width is below 360.")
            self.sector_width_spin = make_spin(
                1.0, 360.0, 1, 360.0, "Full width of the radar's coverage, centred on Facing. 360 = all-round."
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None
        self._facing_label = "Facing, relative to nose (°):" if airborne else "Facing (°):"

        self._groups = self._build_groups()

        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)
        self.pri_spin.valueChanged.connect(self._update_derived_labels)
        self.pulse_width_spin.valueChanged.connect(self._update_derived_labels)
        self.name_edit.textChanged.connect(self._emit_changed)
        self.enabled_checkbox.toggled.connect(self._emit_changed)
        self.preset_combo.currentIndexChanged.connect(self._emit_changed)
        self.enable_rf_checkbox.toggled.connect(self._emit_changed)
        for spin in [*self._rf_spins.values(), *(s for s in (self.facing_spin, self.sector_width_spin) if s)]:
            spin.valueChanged.connect(self._emit_changed)

        self._loading = True
        self._apply_rf_preset_defaults()
        self._loading = False

    def _build_groups(self) -> dict[str, QWidget]:
        groups = {}
        if self._show_identity:
            widget, form = form_widget()
            form.addRow("Name:", self.name_edit)
            form.addRow("", self._name_error)
            form.addRow("", self.enabled_checkbox)
            groups["identity"] = widget
        widget, form = form_widget()
        form.addRow("Radar type:", self.preset_combo)
        form.addRow("", self.enable_rf_checkbox)
        groups["radar"] = widget
        widget, form = form_widget()
        form.addRow("Waveform:", QLabel("Pulsed, fixed PRF (search/track)"))
        form.addRow("Pulse width (µs):", self.pulse_width_spin)
        form.addRow("", self._rf_errors["pulse_width_us"])
        form.addRow("PRI (µs):", self.pri_spin)
        form.addRow("", self._rf_errors["pri_us"])
        form.addRow("PRF:", self.prf_label)
        form.addRow("Probability of false alarm:", self.pfa_label)
        form.addRow("", self.warning_label)
        groups["mode"] = widget
        widget, form = form_widget()
        form.addRow("Gain (dBi):", self.antenna_gain_spin)
        if self.facing_spin is not None:
            form.addRow(self._facing_label, self.facing_spin)
            form.addRow("Sector width (°):", self.sector_width_spin)
        groups["antenna"] = widget
        widget, form = form_widget()
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("", self._rf_errors["frequency_mhz"])
        form.addRow("Peak power (dBm):", self.transmit_power_spin)
        groups["transmitter"] = widget
        widget, form = form_widget()
        form.addRow("Bandwidth (MHz):", self.receiver_bandwidth_spin)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("System losses (dB):", self.system_losses_spin)
        groups["receiver"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- behaviour ---------------------------------------------------------------

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _apply_rf_preset_defaults(self) -> None:
        """Fills the 8 RF fields from the selected radar type (or the
        fallback preset for "None") and updates PRF, Pfa and the warning."""
        selected = self.preset_combo.currentData()
        preset = RADAR_PRESETS[selected if selected is not None else FALLBACK_RF_PRESET_NAME]
        for field_name, spin in self._rf_spins.items():
            spin.setValue(getattr(preset, field_name))
        self._update_derived_labels()

    def _on_preset_changed(self, _index: int) -> None:
        self._apply_rf_preset_defaults()

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        """Enables the 8 RF spins only while "Use real RF values" is on.
        While they are greyed out, each tooltip adds why."""
        for spin in self._rf_spins.values():
            spin.setEnabled(checked)
            description = self._rf_tooltips[spin]
            spin.setToolTip(description if checked else f"{description} - turn on Use real RF values to edit")
        self._update_derived_labels()

    def _update_derived_labels(self, *_args) -> None:
        """PRF = 1 / PRI (PRI in µs, so PRF in Hz = 1e6 / PRI), the
        selected type's Pfa, and radar_warnings' message (duty cycle above
        50%), which never blocks Apply."""
        self.prf_label.setText(f"{1e6 / self.pri_spin.value():.1f} Hz")
        selected = self.preset_combo.currentData()
        self.pfa_label.setText(f"{RADAR_PRESETS[selected].pfa:g}" if selected is not None else "- (no radar type)")
        settings = self.settings()
        self.warning_label.setText(" ".join(radar_warnings(settings)) if settings is not None else "")

    # -- values ------------------------------------------------------------------

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def rf_params(self) -> dict | None:
        """All 8 RF values as one dict, or None while "Use real RF values"
        is off - all or nothing, as the dBm link-budget design requires."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        return {field_name: spin.value() for field_name, spin in self._rf_spins.items()}

    def settings(self) -> RadarSettings | None:
        """The form as RadarSettings, or None for the "None" type. A
        360° sector (or no pointing fields) is stored as facing and sector
        None, which means all-round."""
        preset_id = self.preset_combo.currentData()
        if preset_id is None:
            return None
        facing = sector = None
        if self.sector_width_spin is not None and self.sector_width_spin.value() < 360.0:
            facing, sector = self.facing_spin.value(), self.sector_width_spin.value()
        return RadarSettings(preset_id, self.rf_params(), facing, sector)

    def set_settings(self, settings: RadarSettings | None) -> None:
        """Shows settings (None selects the "None" type). The type is
        selected before the RF values are written, because selecting it
        refills the RF fields from the preset."""
        self._loading = True
        try:
            select_data(self.preset_combo, settings.preset_id if settings is not None else None)
            self._apply_rf_preset_defaults()
            rf = settings.rf if settings is not None else None
            self.enable_rf_checkbox.setChecked(rf is not None)
            if rf is not None:
                for field_name, spin in self._rf_spins.items():
                    spin.setValue(rf[field_name])
            if self.facing_spin is not None:
                all_round = settings is None or settings.facing_deg is None or settings.sector_width_deg is None
                self.facing_spin.setValue(0.0 if all_round else settings.facing_deg)
                self.sector_width_spin.setValue(360.0 if all_round else settings.sector_width_deg)
            self._update_derived_labels()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message: an empty name (identity group only) and
        radar_field_errors' RF checks (PRI must be longer than the pulse
        width; the spin boxes already stop out-of-range numbers)."""
        errors = {}
        if self._show_identity and not self.name():
            errors["name"] = "Enter a name."
        settings = self.settings()
        if settings is not None:
            errors.update(radar_field_errors(settings))
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        for key, spin in (("frequency_mhz", self.frequency_spin), ("pulse_width_us", self.pulse_width_spin),
                          ("pri_us", self.pri_spin)):
            set_field_error(spin, self._rf_errors[key], errors.get(key))
```

Continue the same file with `SensorForm`:

```python
_FOV_SHAPES = ((FOV_CONIC, "Conic"), (FOV_RECTANGULAR, "Rectangular"))
_POINTINGS = ((POINT_TARGETED, "Targeted"), (POINT_FIXED, "Fixed"), (POINT_SPINNING, "Spinning"))
_DETECTIONS = ((DETECT_GEOMETRY, "Geometry only (in view and not behind terrain)"), (DETECT_EOIR, "EOIR sensor"))


class SensorForm(QObject):
    """Every setting of one attached sensor. targets: (label, target_ref)
    pairs for the Targeted pointing's Target combo ("sut", or
    "marker:<id>" for a sensor on the SUT). airborne: the owner is an
    aircraft or the SUT, so a fixed azimuth is relative to the nose. Rows
    that don't apply to the chosen shape, pointing or detection are
    hidden (QFormLayout.setRowVisible), not just greyed out."""

    changed = Signal()

    def __init__(self, airborne: bool, targets: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self._loading = False
        self.name_edit = QLineEdit()
        self._name_error = make_error_label()
        self.enabled_checkbox = QCheckBox("Active")
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip("Off = this sensor detects nothing.")

        self.shape_combo = QComboBox()
        for key, label in _FOV_SHAPES:
            self.shape_combo.addItem(label, key)
        self.cone_spin = make_spin(0.1, 180.0, 1, 180.0, "Cone half angle around the boresight. 180 = whole sphere.")
        self.horizontal_spin = make_spin(0.1, 180.0, 1, 10.0, "Half width left/right of the boresight.")
        self.vertical_spin = make_spin(0.1, 180.0, 1, 10.0, "Half height above/below the boresight.")

        self.pointing_combo = QComboBox()
        for key, label in _POINTINGS:
            self.pointing_combo.addItem(label, key)
        self.target_combo = QComboBox()
        for label, ref in targets:
            self.target_combo.addItem(label, ref)
        self.target_combo.setToolTip("The object this sensor always points at.")
        self._target_error = make_error_label()
        az_tip = "relative to the aircraft's nose (0 = ahead)" if airborne else "compass bearing, 0 = north"
        self.fixed_az_spin = make_spin(0.0, 359.9, 1, 0.0, f"Boresight azimuth, {az_tip}.")
        self.fixed_el_spin = make_spin(-90.0, 90.0, 1, 0.0, "Boresight elevation above the horizon.")
        self.spin_rate_spin = make_spin(-720.0, 720.0, 1, 36.0, "Turn rate about the vertical, degrees per second "
                                        "(negative = anticlockwise). Turns with scenario time.")
        self.spin_el_spin = make_spin(-90.0, 90.0, 1, 0.0, "Boresight elevation while spinning.")

        self.min_range_spin = make_spin(0.0, 5000.0, 2, 0.0, "Nothing closer than this is detected, km.")
        self.max_range_check = QCheckBox("Limit maximum range")
        self.max_range_spin = make_spin(0.01, 5000.0, 2, 50.0, "Nothing farther than this is detected, km.")
        self._max_range_error = make_error_label()

        self.detection_combo = QComboBox()
        for key, label in _DETECTIONS:
            self.detection_combo.addItem(label, key)
        self.eoir_combo = QComboBox()
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_combo.addItem(preset_name, preset_name)
        self._eoir_error = make_error_label()
        self.eoir_range_label = QLabel()
        self.eoir_range_label.setToolTip("Range at which this EOIR sensor's Pd falls to 50% against the target "
                                         "signature, over flat ground.")
        self.warning_label = QLabel()
        self.warning_label.setObjectName("mutedLabel")
        self.warning_label.setWordWrap(True)

        self._groups, self._forms = {}, {}
        self._build_groups()
        for combo in (self.shape_combo, self.pointing_combo, self.detection_combo):
            combo.currentIndexChanged.connect(self._update_visible_rows)
        self.max_range_check.toggled.connect(self._update_visible_rows)
        self.name_edit.textChanged.connect(self._emit_changed)
        for checkbox in (self.enabled_checkbox, self.max_range_check):
            checkbox.toggled.connect(self._emit_changed)
        for combo in (self.shape_combo, self.pointing_combo, self.target_combo, self.detection_combo, self.eoir_combo):
            combo.currentIndexChanged.connect(self._emit_changed)
        for spin in (self.cone_spin, self.horizontal_spin, self.vertical_spin, self.fixed_az_spin, self.fixed_el_spin,
                     self.spin_rate_spin, self.spin_el_spin, self.min_range_spin, self.max_range_spin):
            spin.valueChanged.connect(self._emit_changed)
        self._update_visible_rows()

    def _build_groups(self) -> None:
        widget, form = form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._name_error)
        form.addRow("", self.enabled_checkbox)
        self._groups["identity"] = widget
        widget, form = form_widget()
        form.addRow("Shape:", self.shape_combo)
        form.addRow("Cone half angle (°):", self.cone_spin)
        form.addRow("Horizontal half angle (°):", self.horizontal_spin)
        form.addRow("Vertical half angle (°):", self.vertical_spin)
        self._groups["fov"], self._forms["fov"] = widget, form
        widget, form = form_widget()
        form.addRow("Pointing:", self.pointing_combo)
        form.addRow("Target:", self.target_combo)
        form.addRow("", self._target_error)
        form.addRow("Azimuth (°):", self.fixed_az_spin)
        form.addRow("Elevation (°):", self.fixed_el_spin)
        form.addRow("Spin rate (°/s):", self.spin_rate_spin)
        form.addRow("Spin elevation (°):", self.spin_el_spin)
        self._groups["pointing"], self._forms["pointing"] = widget, form
        widget, form = form_widget()
        form.addRow("Minimum range (km):", self.min_range_spin)
        form.addRow("", self.max_range_check)
        form.addRow("Maximum range (km):", self.max_range_spin)
        form.addRow("", self._max_range_error)
        form.addRow("", self.warning_label)
        self._groups["constraints"], self._forms["constraints"] = widget, form
        widget, form = form_widget()
        form.addRow("Detection:", self.detection_combo)
        form.addRow("EOIR sensor:", self.eoir_combo)
        form.addRow("", self._eoir_error)
        form.addRow("Range at Pd 50%:", self.eoir_range_label)
        self._groups["detection"], self._forms["detection"] = widget, form

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    def _update_visible_rows(self, *_args) -> None:
        """Shows only the rows the current choices use: the cone or the box
        angles, the chosen pointing mode's fields, the maximum range while
        it is limited, and the EOIR fields for EOIR detection."""
        conic = self.shape_combo.currentData() == FOV_CONIC
        fov = self._forms["fov"]
        fov.setRowVisible(self.cone_spin, conic)
        fov.setRowVisible(self.horizontal_spin, not conic)
        fov.setRowVisible(self.vertical_spin, not conic)
        pointing = self.pointing_combo.currentData()
        rows = self._forms["pointing"]
        rows.setRowVisible(self.target_combo, pointing == POINT_TARGETED)
        rows.setRowVisible(self.fixed_az_spin, pointing == POINT_FIXED)
        rows.setRowVisible(self.fixed_el_spin, pointing == POINT_FIXED)
        rows.setRowVisible(self.spin_rate_spin, pointing == POINT_SPINNING)
        rows.setRowVisible(self.spin_el_spin, pointing == POINT_SPINNING)
        self._forms["constraints"].setRowVisible(self.max_range_spin, self.max_range_check.isChecked())
        eoir = self.detection_combo.currentData() == DETECT_EOIR
        self._forms["detection"].setRowVisible(self.eoir_combo, eoir)
        self._forms["detection"].setRowVisible(self.eoir_range_label, eoir)

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def settings(self) -> SensorSettings:
        """The form as SensorSettings. Values of hidden rows are kept as
        they are, so switching modes back and forth loses nothing."""
        return SensorSettings(
            fov_shape=self.shape_combo.currentData(),
            cone_half_angle_deg=self.cone_spin.value(),
            horizontal_half_angle_deg=self.horizontal_spin.value(),
            vertical_half_angle_deg=self.vertical_spin.value(),
            pointing=self.pointing_combo.currentData(),
            fixed_az_deg=self.fixed_az_spin.value(),
            fixed_el_deg=self.fixed_el_spin.value(),
            target_ref=self.target_combo.currentData() or "",
            spin_rate_deg_s=self.spin_rate_spin.value(),
            spin_el_deg=self.spin_el_spin.value(),
            min_range_km=self.min_range_spin.value(),
            max_range_km=self.max_range_spin.value() if self.max_range_check.isChecked() else None,
            detection=self.detection_combo.currentData(),
            eoir_preset_id=self.eoir_combo.currentData() if self.detection_combo.currentData() == DETECT_EOIR
            else None,
        )

    def set_settings(self, settings: SensorSettings) -> None:
        """Shows settings. A target_ref the Target list doesn't contain
        (an object deleted since) is added as "Missing object", so the
        stored value isn't silently swapped for another target."""
        self._loading = True
        try:
            select_data(self.shape_combo, settings.fov_shape)
            self.cone_spin.setValue(settings.cone_half_angle_deg)
            self.horizontal_spin.setValue(settings.horizontal_half_angle_deg)
            self.vertical_spin.setValue(settings.vertical_half_angle_deg)
            select_data(self.pointing_combo, settings.pointing)
            if self.target_combo.findData(settings.target_ref) < 0:
                self.target_combo.addItem(f"Missing object ({settings.target_ref})", settings.target_ref)
            select_data(self.target_combo, settings.target_ref)
            self.fixed_az_spin.setValue(settings.fixed_az_deg % 360.0)
            self.fixed_el_spin.setValue(settings.fixed_el_deg)
            self.spin_rate_spin.setValue(settings.spin_rate_deg_s)
            self.spin_el_spin.setValue(settings.spin_el_deg)
            self.min_range_spin.setValue(settings.min_range_km)
            self.max_range_check.setChecked(settings.max_range_km is not None)
            if settings.max_range_km is not None:
                self.max_range_spin.setValue(settings.max_range_km)
            select_data(self.detection_combo, settings.detection)
            if settings.eoir_preset_id is not None:
                select_data(self.eoir_combo, settings.eoir_preset_id)
            self._update_visible_rows()
        finally:
            self._loading = False

    def set_eoir_range_text(self, text: str) -> None:
        self.eoir_range_label.setText(text)

    def set_warning(self, text: str) -> None:
        self.warning_label.setText(text)

    def validation_errors(self) -> dict[str, str]:
        errors = {} if self.name() else {"name": "Enter a name."}
        errors.update(sensor_field_errors(self.settings()))
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        set_field_error(self.target_combo, self._target_error, errors.get("target_ref"))
        set_field_error(self.max_range_spin, self._max_range_error, errors.get("max_range_km"))
        set_field_error(self.eoir_combo, self._eoir_error, errors.get("eoir_preset_id"))
```

The `fixed_az_deg % 360.0` in `set_settings` means a stored `-90` reads back as `270`. The Task 7 test only uses values in 0-360. If a later test trips on this, that is the reason.

Finish the file with the graph and the performance panel:

```python
class PdRangeGraph(QWidget):
    """Detection probability (0-1, vertical) against range (km,
    horizontal), drawn with QPainter in the palette's text and highlight
    colours. marks are (range_km, label) vertical lines, such as "Pd 50%"."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 180)
        self._points: list[tuple[float, float]] = []
        self._marks: list[tuple[float, str]] = []

    def set_curve(self, points: list[tuple[float, float]], marks: list[tuple[float, str]]) -> None:
        self._points = points
        self._marks = marks
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        text_color = self.palette().color(QPalette.Text)
        curve_color = self.palette().color(QPalette.Highlight)
        plot = QRectF(40, 10, max(self.width() - 50, 10), max(self.height() - 40, 10))
        painter.setPen(QPen(text_color, 1))
        painter.drawRect(plot)
        painter.drawText(QPointF(4, plot.top() + 10), "1.0")
        painter.drawText(QPointF(4, plot.bottom()), "0")
        if not self._points:
            painter.drawText(plot, Qt.AlignCenter, "No curve")
            return
        max_range = self._points[-1][0]
        painter.drawText(QPointF(plot.right() - 60, plot.bottom() + 16), f"{max_range:.1f} km")

        def to_px(range_km: float, pd: float) -> QPointF:
            return QPointF(plot.left() + plot.width() * range_km / max_range, plot.bottom() - plot.height() * pd)

        path = QPainterPath(to_px(*self._points[0]))
        for range_km, pd in self._points[1:]:
            path.lineTo(to_px(range_km, pd))
        painter.setPen(QPen(curve_color, 2))
        painter.drawPath(path)
        painter.setPen(QPen(text_color, 1, Qt.DashLine))
        for range_km, label in self._marks:
            top, bottom = to_px(range_km, 1.0), to_px(range_km, 0.0)
            painter.drawLine(top, bottom)
            painter.drawText(top + QPointF(3, 12), label)


class RadarPerformancePanel(QWidget):
    """The Radar Performance page (spec 3.4), read-only. With real RF
    values: PRF = 1/PRI, duty cycle = τ/PRI, average power = Pt +
    10·log10(duty), unambiguous range = c·PRI/2, range resolution =
    c·τ/2. Always: range at Pd 50% and 90% against the target (range_at_pd)
    and a Pd-vs-range graph from 0 to 1.5 × the range at Pd 10%. On the
    abstract path the RF-only rows are hidden. values holds each row's
    shown text ("" when hidden), for tests."""

    _ROWS = (
        ("prf", "PRF:"), ("duty", "Duty cycle:"), ("average_power", "Average power:"),
        ("unambiguous_range", "Unambiguous range:"), ("range_resolution", "Range resolution:"),
        ("range_pd50", "Range at Pd 50%:"), ("range_pd90", "Range at Pd 90%:"),
    )
    _RF_ONLY = ("prf", "duty", "average_power", "unambiguous_range", "range_resolution")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: dict[str, str] = {}
        self._labels = {key: QLabel() for key, _title in self._ROWS}
        self._form = QFormLayout()
        for key, title in self._ROWS:
            self._form.addRow(title, self._labels[key])
        self._graph = PdRangeGraph()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._form)
        layout.addWidget(self._graph, stretch=1)

    def _set(self, key: str, text: str) -> None:
        self.values[key] = text
        self._labels[key].setText(text)
        self._form.setRowVisible(self._labels[key], bool(text))

    def update_from(self, settings: RadarSettings | None, target_rcs_m2: float, target_label: str) -> None:
        rf = settings.rf if settings is not None else None
        if rf is not None:
            pri_s = rf["pri_us"] * 1e-6
            tau_s = rf["pulse_width_us"] * 1e-6
            duty = tau_s / pri_s
            self._set("prf", f"{1.0 / pri_s:.1f} Hz")
            self._set("duty", f"{duty * 100:.3f}%")
            self._set("average_power", f"{rf['transmit_power_dbm'] + 10 * math.log10(duty):.1f} dBm")
            self._set("unambiguous_range", f"{SPEED_OF_LIGHT_M_S * pri_s / 2 / 1000:.1f} km")
            self._set("range_resolution", f"{SPEED_OF_LIGHT_M_S * tau_s / 2:.1f} m")
        else:
            for key in self._RF_ONLY:
                self._set(key, "")
        if settings is None:
            self._set("range_pd50", "")
            self._set("range_pd90", "")
            self._graph.set_curve([], [])
            return
        r50 = range_at_pd(settings, target_rcs_m2, 0.5)
        r90 = range_at_pd(settings, target_rcs_m2, 0.9)
        r10 = range_at_pd(settings, target_rcs_m2, 0.1)
        self._set("range_pd50", f"{r50:.1f} km against {target_label}")
        self._set("range_pd90", f"{r90:.1f} km against {target_label}")
        top = 1.5 * r10
        points = [(top * i / _GRAPH_SAMPLES, pd_at_range(settings, target_rcs_m2, max(top * i / _GRAPH_SAMPLES, 1e-3)))
                  for i in range(_GRAPH_SAMPLES + 1)]
        self._graph.set_curve(points, [(r90, "Pd 90%"), (r50, "Pd 50%")])
```

`duty` for τ=1 µs, PRI=1000 µs is 0.001, shown as `0.100%`, and the test expects that. `range_resolution` for τ=1 µs is 299792458 × 1e-6 / 2 = 149.896 m, shown as `149.9 m`, and the test expects that.

- [ ] **Step 5: Rebuild `EmitterForm` on `RadarForm`**

In `fgcore/gui/widgets/emitter_form.py`:

1. Delete `_spin`, `_select_data` and `_form_widget`, and import `make_spin`, `select_data`, `form_widget`, `FALLBACK_RF_PRESET_NAME` and `RadarForm` from `attachment_forms`. Keep `RF_FIELD_NAMES` importable from this module (`from fgcore.attachments.model import RF_FIELD_NAMES`), because `git grep -n "emitter_form import" -- "*.py"` may show other importers. `GROUP_NAMES` stays.

2. In `__init__`:
   - Delete every radar widget (preset combo, RF spins and checkbox, PRF/Pfa labels, facing/sector spins) and their connections.
   - Create `self.radar_form = RadarForm(airborne=kind is MarkerKind.EMITTER_AIRBORNE, allow_none=True, show_identity=False, show_pointing=kind is not MarkerKind.EMITTER_AIRBORNE, parent=self)`.
   - Connect `self.radar_form.changed` to `self._emit_changed`.
   - Select the default radar with `self.radar_form.set_settings(RadarSettings(default_radar_preset_id) if default_radar_preset_id in RADAR_PRESETS else None)`.
   - Keep the EOIR combo, name, lat/lon, range and mast height.
   - Add `self.heading_spin` (0-359.9, "Which way the platform points (compass, 0 = north); turns its FlightGear 3D model.") only when `show_position` is True **and** the kind is not airborne. Otherwise set it to None.

3. `_build_groups`:
   - `"basic"`: name, lat/lon, `Heading (°)` when present, range ring, and `Mast/antenna height (m AGL)` (moved here from antenna).
   - `"radar"`, `"mode"`, `"antenna"`, `"transmitter"`, `"receiver"` return `self.radar_form.group(name)`.
   - `"eoir"` stays.

4. Accessors kept for `AddEmitterDialog`, with the same values as before:

```python
    def radar_preset_id(self) -> str | None:
        return self.radar_form.preset_combo.currentData()

    def facing_deg(self) -> float | None:
        """The Add Emitter dialog's facing: the radar's Facing spin
        (Facility/Ship/Marine; it also becomes the platform heading,
        ruling 16), None for an aircraft. In the Properties window the
        heading has its own field on the Basic page."""
        if self.heading_spin is not None:
            return self.heading_spin.value()
        return self.radar_form.facing_spin.value() if self.radar_form.facing_spin is not None else None

    def sector_width_deg(self) -> float | None:
        spin = self.radar_form.sector_width_spin
        return spin.value() if spin is not None else None

    def radar_rf_params(self) -> dict | None:
        return self.radar_form.rf_params()
```

5. `set_from_marker(marker)` fills only name, lat/lon, heading (`marker.facing_deg or 0.0`), range and mast height. `marker_fields()` returns only `name`, `range_km`, `mast_height_agl_m`, `lat`/`lon` (as before, not for airborne), and `facing_deg` when `heading_spin` exists. Rewrite both docstrings and the module docstring to match:
   - The radar groups come from RadarForm.
   - The Properties window shows only Basic.
   - Attachments are edited elsewhere.

`object_property_pages.build_emitter_properties_window` still uses the old groups until Task 8. Leave it untouched here; Task 8 replaces those pages.

- [ ] **Step 6: Run the tests**

Run: `python verify_attachment_forms_c1t7.py`
Expected: `ALL_CHECKS_PASSED`.

Then run `SCRATCH\verify_emitter_form_t11.py` and `SCRATCH\verify_properties_window_t12a.py` (copy in, run, delete). Those scripts predate C1. If an assertion fails only because it checks a field that moved on purpose (radar widgets on the emitter Properties pages, mast height in `antenna`), note it in your report; Task 13 updates them. Any other failure is a real regression: fix it.

Copy the new script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 7: Commit**

```bash
git add fgcore/los/attachment_detection.py fgcore/gui/widgets/attachment_forms.py fgcore/gui/widgets/emitter_form.py
git commit -m "feat(gui): Radar and Sensor forms, Pd-vs-range graph and radar performance panel; EmitterForm built on RadarForm

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Attachment Properties windows, the Attachments page, SUT attachments

**Files:**
- Create: `fgcore/gui/widgets/attachment_property_pages.py`
- Modify: `fgcore/gui/widgets/object_property_pages.py`, `fgcore/gui/widgets/scenario_property_pages.py`, `fgcore/gui/widgets/sut_signature_form.py`, `fgcore/los/sut_platform_presets.py`, `fgcore/gui/main_window.py`
- Test: `verify_attachment_properties_c1t8.py` (throwaway)

**Interfaces:**
- Consumes: `RadarForm`, `SensorForm`, `RadarPerformancePanel` (Task 7); `default_attachment`, `next_attachment_name`, `TARGET_SUT`, `POINT_FIXED` (Task 1); `eoir_range_at_pd` (Task 2); `MarkerStore.add_attachment`, `update_attachment`, `remove_attachment` (Task 3); `_reload_attachments`, `_attachments_by_owner` (Task 4); `PropertiesWindow`, `PropertyPage`, `EditBinding`, `PropertiesWindowManager` (existing).
- Produces:
  - `attachment_property_pages.AttachmentBinding(form, attachment, on_apply, parent=None)` with `.attachment`
  - `build_radar_properties_window(attachment, owner_label, airborne, target_label, target_rcs_m2, on_apply, parent=None) -> PropertiesWindow`
  - `build_sensor_properties_window(attachment, owner_label, airborne, targets, target_label, target_ir, on_apply, parent=None) -> PropertiesWindow`
  - Both windows carry `window.attachment_form` (the RadarForm/SensorForm), and the radar window carries `window.performance_panel`.
  - `class AttachmentsPage(QWidget)`:
    - `__init__(load: Callable[[], list[Attachment]], parent=None)`, `reload()`
    - signals `add_requested(str)` (an `AttachmentType` value), `remove_requested(int)`, `properties_requested(int)`
  - `build_emitter_properties_window(marker, model_path, attachments_page, on_apply, on_open_platform_library, on_open_flight_control, parent=None)` (new `attachments_page` argument, third)
  - `build_sut_properties_window(..., signature_widget, route_widget, holder, attachments_page, parent=None)` (new argument before `parent`)
  - `MainWindow` additions:
    - signal `attachments_changed = Signal()`, emitted at the end of `_reload_attachments`
    - `_owner_for_object(object_id: int) -> int | None`, `_attachment_by_id(attachment_id: int) -> Attachment | None`
    - `_add_attachment(object_id: int, kind: AttachmentType, open_properties: bool) -> Attachment | None`
    - `_attach_copy(object_id: int, attachment: Attachment) -> Attachment | None`
    - `_remove_attachment(attachment_id: int) -> None`, `_toggle_attachment(attachment_id: int) -> None`, `_rename_attachment(attachment_id: int) -> None`
    - `_apply_attachment(attachment: Attachment) -> None`, `_open_attachment_properties(attachment_id: int) -> None`
    - `_make_attachments_page(object_id: int) -> AttachmentsPage`
  - `sut_platform_presets.match_sut_platform(rcs_preset_id: str, eoir_signature_preset_id: str) -> str | None` (the radar argument is removed)

**Ruling 17 (this task):** the Performance page and the sensor EOIR range need a target. For an attachment on a platform, the target is the **SUT** (its RCS and IR signature settings). For an attachment on the SUT, the target is the **Aircraft platform type** (Platform Library `rcs_preset_id` / `ir_signature_preset_id` for `EMITTER_AIRBORNE`). The page names the target ("against SUT" / "against Aircraft").

**Ruling 18 (this task):** when an attachment lands on an owner (Insert, Paste, From File):
- Its name is kept unless the owner already has an attachment of that name; then it gets `next_attachment_name`.
- A sensor landing on a **platform** with a `"marker:<id>"` target is re-aimed at `"sut"`.
- A sensor landing on the **SUT** with target `"sut"` is aimed at the first platform (`"marker:<id>"`). With no platforms, it becomes fixed pointing at azimuth 0, elevation 0.

Section 1.2's validation still holds. This keeps a sensor from pointing at its own owner.

- [ ] **Step 1: Write the failing test** `verify_attachment_properties_c1t8.py`

GUI boilerplate; build `main` as in the smoke test; then:

```python
from PySide6.QtWidgets import QInputDialog
from fgcore.attachments.model import AttachmentType, TARGET_SUT, POINT_FIXED
from fgcore.gui.widgets.insert_object_dialog import METHOD_DEFAULT
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.mapping.models import MarkerKind

fid = main._insert_object(MarkerKind.EMITTER_STATIC, METHOD_DEFAULT)
main._properties_windows.close_all()
# platform Properties: Attachments page replaces Radar/EOIR
main._on_object_properties_requested(fid)
pw = main._properties_windows.window(("marker", fid))
assert ("Attachments",) in pw.page_paths() and ("Radar",) not in pw.page_paths() and ("EOIR",) not in pw.page_paths()
assert ("Basic",) in pw.page_paths()
pw.reject()

radar = main._add_attachment(fid, AttachmentType.RADAR, open_properties=True)
assert radar is not None and radar.name == "Radar 1" and radar.owner_marker_id == fid
w = main._properties_windows.window(("attachment", radar.id))
assert w is not None and w.page_paths()[:6] == [("Basic",), ("Mode",), ("Antenna",), ("Transmitter",),
                                                ("Receiver",), ("Performance",)]
form = w.attachment_form
form.name_edit.setText("Search")
form.sector_width_spin.setValue(90.0)
form.facing_spin.setValue(45.0)
assert w.apply()
stored = main._attachments_by_owner[fid][0]
assert stored.name == "Search" and stored.radar.facing_deg == 45.0 and stored.radar.sector_width_deg == 90.0
assert "against SUT" in w.performance_panel.values["range_pd50"]
# invalid PRI blocks Apply and leaves the store unchanged
form.enable_rf_checkbox.setChecked(True)
form.pulse_width_spin.setValue(10.0)
form.pri_spin.setValue(5.0)
assert not w.apply()
assert main._attachments_by_owner[fid][0].radar.rf is None
w.reject()

# second radar gets the next free name; toggle; rename
r2 = main._add_attachment(fid, AttachmentType.RADAR, open_properties=False)
assert r2.name == "Radar 1"   # "Radar 1" is free again: the first one is called "Search" now
main._toggle_attachment(r2.id)
assert main._attachment_by_id(r2.id).enabled is False
QInputDialog.getText = staticmethod(lambda *a, **k: ("Aft", True))
main._rename_attachment(r2.id)
assert main._attachment_by_id(r2.id).name == "Aft"

# SUT sensor: aimed at the first platform (ruling 18); its window shows SUT-owned target "Aircraft"
sensor = main._add_attachment(SUT_OBJECT_ID, AttachmentType.SENSOR, open_properties=True)
assert sensor.owner_marker_id is None and sensor.sensor.target_ref == f"marker:{fid}"
sw = main._properties_windows.window(("attachment", sensor.id))
assert sw.page_paths() == [("Basic",), ("Field of View",), ("Pointing",), ("Constraints",), ("Detection",)]
sform = sw.attachment_form
sform.max_range_check.setChecked(True)
sform.max_range_spin.setValue(0.5)
assert "shorter" in sform.warning_label.text(), sform.warning_label.text()
assert sw.apply()
assert main._attachment_by_id(sensor.id).sensor.max_range_km == 0.5
sw.reject()

# SUT Properties: Attachments page; signature form has no radar selector
main.open_sut_properties()
sut_window = main._properties_windows.window("sut")
assert ("Attachments",) in sut_window.page_paths()
assert not hasattr(main._sut_signature_form, "radar_combo")
sut_window.reject()

# Attachments page lists and reacts
page = main._make_attachments_page(fid)
assert page._list.count() == 2 and page._list.item(1).text().endswith("(off)")
page.add_requested.emit(AttachmentType.SENSOR.value)
assert page._list.count() == 3, "page reloads on attachments_changed"
main._properties_windows.close_all()

# remove (confirmation patched to Yes) closes its window
main._open_attachment_properties(r2.id)
main._remove_attachment(r2.id)
assert main._attachment_by_id(r2.id) is None and main._properties_windows.window(("attachment", r2.id)) is None
# deleting the platform closes its attachments' windows and drops them
main._open_attachment_properties(radar.id)
main._on_object_delete_requested(fid)
assert main._properties_windows.window(("attachment", radar.id)) is None
assert fid not in main._attachments_by_owner
# with no platforms left, a new SUT sensor is fixed-pointing
lone = main._add_attachment(SUT_OBJECT_ID, AttachmentType.SENSOR, open_properties=False)
assert lone.sensor.pointing == POINT_FIXED
main.close()
print("ALL_CHECKS_PASSED")
```

Before writing it, check that `QMessageBox.question` in your boilerplate returns `QMessageBox.Yes`. The smoke test returns `Discard`; this test needs `Yes`. Also check that `_on_object_delete_requested` uses `QMessageBox.question` (it does on master).

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_attachment_properties_c1t8.py`
Expected: FAIL at the first `page_paths` assertion (`("Radar",)` is still there) or on `_add_attachment`.

- [ ] **Step 3: Create `fgcore/gui/widgets/attachment_property_pages.py`**

```python
"""Properties windows for attached radars and sensors, and the
Attachments page that platform and SUT Properties windows show
(docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md, section
3.4).

- Radar: Basic (name, Radiating, type, Use real RF values), Mode,
  Antenna, Transmitter, Receiver - one RadarForm committed by one
  AttachmentBinding - plus a read-only Performance page that follows the
  form as it is edited.
- Sensor: Basic, Field of View, Pointing, Constraints, Detection - one
  SensorForm. The Detection page shows the EOIR range at Pd 50% against
  the target signature; the Constraints page warns (without blocking
  Apply) when the maximum range is shorter than that.
- AttachmentsPage: the owner's attachments in a list with Add Radar, Add
  Sensor, Remove and Properties... buttons. Its buttons act at once
  through MainWindow (there is nothing to Apply), and it re-reads the
  list whenever MainWindow says attachments changed.

on_apply(attachment) is MainWindow._apply_attachment: it stores the
edited copy and refreshes detection, map and browser."""

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from fgcore.attachments.model import Attachment, AttachmentType, DETECT_EOIR
from fgcore.gui.icons import icon
from fgcore.gui.widgets.attachment_forms import RadarForm, RadarPerformancePanel, SensorForm
from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
from fgcore.los.attachment_detection import eoir_range_at_pd
from fgcore.los.eoir_presets import EoirSignaturePreset

ApplyAttachment = Callable[[Attachment], None]
_LIVE_NOTE = "Changes on this page take effect at once."


class AttachmentBinding(EditBinding):
    """Commits a RadarForm or SensorForm to one attachment. Keeps the last
    applied copy so Cancel can put it back."""

    def __init__(self, form, attachment: Attachment, on_apply: ApplyAttachment, parent=None):
        super().__init__(parent)
        self._form = form
        self._attachment = attachment
        self._on_apply = on_apply
        self._load()
        form.changed.connect(lambda: self.set_dirty(True))

    @property
    def attachment(self) -> Attachment:
        """The attachment as last applied (its name feeds the window title)."""
        return self._attachment

    def _load(self) -> None:
        self._form.set_identity(self._attachment.name, self._attachment.enabled)
        is_radar = self._attachment.type is AttachmentType.RADAR
        self._form.set_settings(self._attachment.radar if is_radar else self._attachment.sensor)

    def validation_errors(self) -> dict[str, str]:
        return self._form.validation_errors()

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        is_radar = self._attachment.type is AttachmentType.RADAR
        edited = replace(
            self._attachment, name=self._form.name(), enabled=self._form.is_enabled(),
            radar=self._form.settings() if is_radar else None,
            sensor=None if is_radar else self._form.settings(),
        )
        self._on_apply(edited)
        self._attachment = edited
        self.set_dirty(False)

    def revert(self) -> None:
        self._load()
        self._form.show_errors({})
        self.set_dirty(False)


def _title(binding: AttachmentBinding, owner_label: str) -> str:
    attachment = binding.attachment
    return f"{attachment.name} on {owner_label} - {attachment.type.display_name} Properties"


def _stack(*widgets: QWidget) -> QWidget:
    """Several group widgets one above the other on one page."""
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch(1)
    return body


def build_radar_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, target_label: str, target_rcs_m2: float,
    on_apply: ApplyAttachment, parent=None,
) -> PropertiesWindow:
    form = RadarForm(airborne=airborne)
    binding = AttachmentBinding(form, attachment, on_apply)
    performance = RadarPerformancePanel()

    def update_performance() -> None:
        settings = form.settings()
        if settings is not None and not form.validation_errors():
            performance.update_from(settings, target_rcs_m2, target_label)

    form.changed.connect(update_performance)
    update_performance()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("radar")), binding),
        PropertyPage(("Mode",), form.group("mode"), binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Transmitter",), form.group("transmitter"), binding),
        PropertyPage(("Receiver",), form.group("receiver"), binding),
        PropertyPage(("Performance",), performance,
                     note="Read-only. Computed from this page's current values, before Apply."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.performance_panel = performance
    return window


def build_sensor_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    target_label: str, target_ir: EoirSignaturePreset, on_apply: ApplyAttachment, parent=None,
) -> PropertiesWindow:
    form = SensorForm(airborne=airborne, targets=targets)
    binding = AttachmentBinding(form, attachment, on_apply)
    # EOIR range at Pd 50% per preset, so a range-limit edit doesn't
    # repeat the bisection (about 60 check_eoir_detection calls).
    range_cache: dict[str, float | None] = {}

    def update_eoir() -> None:
        settings = form.settings()
        if settings.detection != DETECT_EOIR or settings.eoir_preset_id is None:
            form.set_eoir_range_text("")
            form.set_warning("")
            return
        if settings.eoir_preset_id not in range_cache:
            range_cache[settings.eoir_preset_id] = eoir_range_at_pd(settings.eoir_preset_id, target_ir, 0.5)
        eoir_range = range_cache[settings.eoir_preset_id]
        form.set_eoir_range_text(
            f"{eoir_range:.1f} km against {target_label}" if eoir_range is not None
            else f"below 50% at every range against {target_label}"
        )
        limited = settings.max_range_km is not None and eoir_range is not None and settings.max_range_km < eoir_range
        form.set_warning(
            f"Maximum range ({settings.max_range_km:g} km) is shorter than the EOIR range at Pd 50% "
            f"({eoir_range:.1f} km), so the range limit decides detection." if limited else ""
        )

    form.changed.connect(update_eoir)
    update_eoir()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), form.group("identity"), binding),
        PropertyPage(("Field of View",), form.group("fov"), binding),
        PropertyPage(("Pointing",), form.group("pointing"), binding),
        PropertyPage(("Constraints",), form.group("constraints"), binding),
        PropertyPage(("Detection",), form.group("detection"), binding),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    return window


class AttachmentsPage(QWidget):
    """The owner's attachments, one list row each ("Radar - Radar 1",
    "(off)" appended when switched off), with Add Radar, Add Sensor,
    Remove and Properties... Double-click = Properties. load() returns the
    owner's current attachments; reload() re-reads them (MainWindow
    connects its attachments_changed signal here)."""

    add_requested = Signal(str)
    remove_requested = Signal(int)
    properties_requested = Signal(int)

    def __init__(self, load: Callable[[], list[Attachment]], parent=None):
        super().__init__(parent)
        self._load = load
        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(
            lambda item: self.properties_requested.emit(item.data(Qt.UserRole))
        )
        self._list.currentItemChanged.connect(self._update_buttons)
        add_radar = QPushButton(icon("radar"), "Add Radar")
        add_radar.clicked.connect(lambda: self.add_requested.emit(AttachmentType.RADAR.value))
        add_sensor = QPushButton(icon("sensor"), "Add Sensor")
        add_sensor.clicked.connect(lambda: self.add_requested.emit(AttachmentType.SENSOR.value))
        self._remove_button = QPushButton("Remove")
        self._remove_button.clicked.connect(lambda: self._emit_for_current(self.remove_requested))
        self._properties_button = QPushButton("Properties...")
        self._properties_button.clicked.connect(lambda: self._emit_for_current(self.properties_requested))
        buttons = QHBoxLayout()
        for button in (add_radar, add_sensor, self._remove_button, self._properties_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._list, stretch=1)
        layout.addLayout(buttons)
        self.reload()

    def reload(self) -> None:
        """Rebuilds the list from load(), keeping the selected attachment
        selected when it still exists."""
        current = self._list.currentItem()
        selected_id = current.data(Qt.UserRole) if current is not None else None
        self._list.clear()
        for attachment in self._load():
            text = f"{attachment.type.display_name} - {attachment.name}"
            item = QListWidgetItem(icon(attachment.type.value), text if attachment.enabled else f"{text} (off)")
            item.setData(Qt.UserRole, attachment.id)
            self._list.addItem(item)
            if attachment.id == selected_id:
                self._list.setCurrentItem(item)
        self._update_buttons()

    def _emit_for_current(self, signal) -> None:
        item = self._list.currentItem()
        if item is not None:
            signal.emit(item.data(Qt.UserRole))

    def _update_buttons(self, *_args) -> None:
        has_selection = self._list.currentItem() is not None
        for button in (self._remove_button, self._properties_button):
            button.setEnabled(has_selection)
            button.setToolTip("" if has_selection else "Select an attachment in the list first")
```

`icon("radar")` and `icon("sensor")` already exist (the Object Browser uses them). `AttachmentType.RADAR.value` is `"radar"` and `SENSOR.value` is `"sensor"`, so `icon(attachment.type.value)` resolves.

- [ ] **Step 4: Platform and SUT Properties**

1. `object_property_pages.build_emitter_properties_window`: add `attachments_page: QWidget` as the third parameter, after `model_path`. Replace the six Radar pages and the EOIR page with:

```python
        PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on this platform. "
                     "Add and Remove take effect at once; each one has its own Properties window."),
```

Keep Basic, Route/Pattern and 3D Model. Update the module docstring: Basic is EmitterForm's basic group, and the radars and sensors are on the Attachments page. Pages that only host `attachments_page` get no binding.

2. `scenario_property_pages.build_sut_properties_window`: add `attachments_page: QWidget` before `parent`. Add `PropertyPage(("Attachments",), attachments_page, note=...)` after Signature, with the same note wording but "on the SUT".

3. `sut_signature_form.py`:
   - Delete `radar_combo`, `sut_radar_preset_changed` and `set_sut_radar_preset`, and the "Transmit profile" row.
   - `_on_sut_platform_selected` sets only RCS and IR.
   - `_sync_platform_combo` calls `match_sut_platform(self.rcs_combo.currentText(), self.eoir_combo.currentText())`.
   - Update the module docstring and the platform combo tooltip ("Sets the Radar profile (RCS) and IR/Visual signature together"). Add one sentence saying the SUT's own radars are on its Attachments page.

4. `sut_platform_presets.py`: change `match_sut_platform` to two arguments `(rcs_preset_id, eoir_signature_preset_id)`, comparing those two fields. Keep the `radar_preset_id` field on `SutPlatformPreset` for now (Task 12 removes it if unused). Run `git grep -n "match_sut_platform" -- "*.py"` and update every caller.

- [ ] **Step 5: MainWindow**

1. Class attribute `attachments_changed = Signal()` (import `Signal` if `main_window.py` doesn't already). At the end of `_reload_attachments`, after `_refresh_markers()`, add `self.attachments_changed.emit()`.

2. Delete the two `sut_radar_preset` lines (`sut_radar_preset_changed.connect(...)` near line 1450 and `set_sut_radar_preset(...)` near line 6406).

3. Add the attachment operations (imports: `AttachmentType`, `TARGET_SUT`, `POINT_FIXED`, `default_attachment`, `next_attachment_name` from `fgcore.attachments.model`; the two builders and `AttachmentsPage` from `attachment_property_pages`; `RCS_PRESETS`, `rcs_at_aspect`; `EOIR_SIGNATURE_PRESETS`; `QInputDialog` if not imported):

```python
    # -- attached radars and sensors (attached objects C1) ------------------------

    def _owner_for_object(self, object_id: int) -> int | None:
        """The attachments table's owner for an Object Browser / Insert
        window object id: None for the SUT (SUT_OBJECT_ID), the marker id
        for a platform (plan ruling 9)."""
        return None if object_id == SUT_OBJECT_ID else object_id

    def _attachment_by_id(self, attachment_id: int) -> Attachment | None:
        return next(
            (a for owned in self._attachments_by_owner.values() for a in owned if a.id == attachment_id), None,
        )

    def _owner_label(self, owner_marker_id: int | None) -> str:
        if owner_marker_id is None:
            return "SUT"
        marker = self._marker_by_id(owner_marker_id)
        return marker.name if marker is not None else f"object {owner_marker_id}"

    def _owner_is_airborne(self, owner_marker_id: int | None) -> bool:
        """True for the SUT and for Aircraft: their radar facing and fixed
        sensor azimuth are relative to the nose."""
        if owner_marker_id is None:
            return True
        marker = self._marker_by_id(owner_marker_id)
        return marker is not None and marker.kind is MarkerKind.EMITTER_AIRBORNE

    def _fit_attachment_to_owner(self, attachment: Attachment, owner_marker_id: int | None) -> Attachment:
        """Plan ruling 18: the attachment's name made unique on the owner,
        and a sensor's target made valid for the owner (a platform's
        sensor watches the SUT; the SUT's sensor watches a platform, or
        points fixed ahead when there is none). Returns the adjusted
        attachment (same object), with owner_marker_id set and id cleared."""
        names = [a.name for a in self._attachments_by_owner.get(owner_marker_id, [])]
        if attachment.name in names:
            attachment.name = next_attachment_name(attachment.type, names)
        attachment.owner_marker_id = owner_marker_id
        attachment.id = None
        sensor = attachment.sensor
        if sensor is not None:
            if owner_marker_id is not None and sensor.target_ref != TARGET_SUT:
                sensor.target_ref = TARGET_SUT
            elif owner_marker_id is None and sensor.target_ref == TARGET_SUT:
                if self._emitter_markers:
                    sensor.target_ref = f"marker:{self._emitter_markers[0].id}"
                else:
                    sensor.pointing, sensor.fixed_az_deg, sensor.fixed_el_deg = POINT_FIXED, 0.0, 0.0
        return attachment

    def _attach_copy(self, object_id: int, attachment: Attachment) -> Attachment | None:
        """Stores attachment (a fresh copy, e.g. from the clipboard or a
        library file) on object_id's owner after _fit_attachment_to_owner,
        then refreshes everything. None when the platform no longer exists."""
        owner = self._owner_for_object(object_id)
        if owner is not None and self._marker_by_id(owner) is None:
            return None
        stored = self._marker_store.add_attachment(self._fit_attachment_to_owner(attachment, owner))
        self._reload_attachments()
        self._set_scenario_modified(True)
        self.statusBar().showMessage(
            f"Attached {stored.type.display_name.lower()} '{stored.name}' to {self._owner_label(owner)}", 5000,
        )
        return stored

    def _add_attachment(self, object_id: int, kind: AttachmentType, open_properties: bool) -> Attachment | None:
        """Insert Default / Define Properties / Add Radar / Add Sensor: a
        default radar or sensor (default_attachment) on the object. A
        platform uses its type's Platform Library presets; the SUT uses the
        built-in defaults. Opens its Properties when open_properties."""
        owner = self._owner_for_object(object_id)
        if owner is None:
            radar_preset, eoir_preset = None, None
        else:
            marker = self._marker_by_id(owner)
            if marker is None:
                return None
            radar_preset, eoir_preset = self._platform_defaults_for_kind(marker.kind)
        names = [a.name for a in self._attachments_by_owner.get(owner, [])]
        stored = self._attach_copy(object_id, default_attachment(kind, radar_preset, eoir_preset, names))
        if stored is not None and open_properties:
            self._open_attachment_properties(stored.id)
        return stored

    def _apply_attachment(self, attachment: Attachment) -> None:
        """A radar/sensor Properties window's Apply."""
        self._marker_store.update_attachment(attachment)
        self._reload_attachments()
        self._set_scenario_modified(True)

    def _toggle_attachment(self, attachment_id: int) -> None:
        """Radiating / Active on or off from the Object Browser."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        attachment.enabled = not attachment.enabled
        self._apply_attachment(attachment)

    def _rename_attachment(self, attachment_id: int) -> None:
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name:", text=attachment.name)
        if ok and name.strip():
            attachment.name = name.strip()
            self._apply_attachment(attachment)

    def _remove_attachment(self, attachment_id: int) -> None:
        """Delete, after confirmation; closes its Properties window."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        reply = QMessageBox.question(
            self, "Delete attachment",
            f'Delete {attachment.type.display_name.lower()} "{attachment.name}" from '
            f"{self._owner_label(attachment.owner_marker_id)}?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self._properties_windows.close(("attachment", attachment_id))
        self._marker_store.remove_attachment(attachment_id)
        self._reload_attachments()
        self._set_scenario_modified(True)

    def _open_attachment_properties(self, attachment_id: int) -> None:
        attachment = self._attachment_by_id(attachment_id)
        if attachment is not None:
            self._properties_windows.open(
                ("attachment", attachment_id), lambda: self._build_attachment_properties_window(attachment),
            )

    def _performance_target(self, owner_marker_id: int | None) -> tuple[str, str, str]:
        """(label, RCS preset id, IR signature preset id) of what an
        attachment's Performance figures are computed against (plan ruling
        17): the SUT for a platform's attachment, the Aircraft platform
        type for the SUT's own."""
        if owner_marker_id is not None:
            return ("SUT", self._settings_store.get_sut_rcs_preset_id(),
                    self._settings_store.get_sut_eoir_signature_preset_id())
        profile = self._platform_profile_store.get(MarkerKind.EMITTER_AIRBORNE)
        return "Aircraft", profile.rcs_preset_id, profile.ir_signature_preset_id

    def _build_attachment_properties_window(self, attachment: Attachment):
        owner = attachment.owner_marker_id
        label, rcs_id, ir_id = self._performance_target(owner)
        if attachment.type is AttachmentType.RADAR:
            rcs_m2 = rcs_at_aspect(RCS_PRESETS[rcs_id], 0.0)  # head-on
            return build_radar_properties_window(
                attachment, self._owner_label(owner), self._owner_is_airborne(owner), label, rcs_m2,
                self._apply_attachment, self,
            )
        if owner is None:
            targets = [(m.name, f"marker:{m.id}") for m in self._emitter_markers]
        else:
            targets = [("SUT", TARGET_SUT)]
        return build_sensor_properties_window(
            attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets, label,
            EOIR_SIGNATURE_PRESETS[ir_id], self._apply_attachment, self,
        )

    def _make_attachments_page(self, object_id: int) -> AttachmentsPage:
        """The Attachments page for a platform's or the SUT's Properties
        window, kept current through attachments_changed."""
        owner = self._owner_for_object(object_id)
        page = AttachmentsPage(lambda: list(self._attachments_by_owner.get(owner, [])))
        page.add_requested.connect(
            lambda type_value: self._add_attachment(object_id, AttachmentType(type_value), open_properties=True)
        )
        page.remove_requested.connect(self._remove_attachment)
        page.properties_requested.connect(self._open_attachment_properties)
        self.attachments_changed.connect(page.reload)
        return page
```

Check the two `get_sut_*` getter names in `settings_store.py` before using them (`get_sut_rcs_preset_id`, `get_sut_eoir_signature_preset_id` on master). The values they return are keys of `RCS_PRESETS` / `EOIR_SIGNATURE_PRESETS`. If either can hold an unknown id, fall back with `.get(id) or next(iter(...values()))`.

4. Pass the page into both builders:
   - `_build_marker_properties_window`: `build_emitter_properties_window(marker, model_path, self._make_attachments_page(marker.id), self._apply_marker_fields, ...)`.
   - `open_sut_properties`: pass `self._make_attachments_page(SUT_OBJECT_ID)` as the new `attachments_page` argument.

5. Close a platform's attachment windows when it is deleted. In `_on_marker_remove_requested`, before the store removal:

```python
        for attachment in self._attachments_by_owner.get(marker_id, []):
            self._properties_windows.close(("attachment", attachment.id))
```

Check the scenario-close path (`git grep -n "_properties_windows.close_all" -- fgcore/gui/main_window.py`). Attachment windows are in the same manager, so `close_all` already covers them.

- [ ] **Step 6: Run the test**

Run: `python verify_attachment_properties_c1t8.py`
Expected: `ALL_CHECKS_PASSED`.

Then re-run `SCRATCH\verify_attachment_forms_c1t7.py`, `verify_results_tree_c1t6.py` and `verify_scenario_sut_properties_t12b.py` (copy in, run, delete). The t12b script predates C1. If it fails only on the removed "Transmit profile"/`radar_combo`, note it for Task 13. Any other failure is a real regression: fix it.

Copy the new script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/widgets/object_property_pages.py fgcore/gui/widgets/scenario_property_pages.py fgcore/gui/widgets/sut_signature_form.py fgcore/los/sut_platform_presets.py fgcore/gui/main_window.py
git commit -m "feat(gui): Radar/Sensor Properties windows, Attachments page on platforms and the SUT

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 9: Object Browser attachment rows, copy/paste, attachment library

**Files:**
- Create: `fgcore/attachments/library.py`
- Modify: `fgcore/gui/widgets/object_browser_panel.py`, `fgcore/gui/main_window.py`, `.gitignore`
- Test: `verify_browser_library_c1t9.py` (throwaway)

**Interfaces:**
- Consumes: `attachment_to_dict`, `attachment_from_dict`, `validate_attachment_dict` (Task 1); `_attach_copy`, `_add_attachment`, `_remove_attachment`, `_rename_attachment`, `_toggle_attachment`, `_open_attachment_properties`, `_attachment_by_id`, `_owner_for_object` (Task 8).
- Produces:
  - `library.LIBRARY_DIR: Path` (repo root / `attachment_library`), `FILE_SUFFIX = ".fcatt.json"`, `FILE_FORMAT = "flightcore-attachment"`, `FILE_VERSION = 1`
  - `library.LibraryFileError(Exception)`
  - `library.library_path_for(name: str) -> Path`
  - `library.save_to_library(attachment: Attachment, path: Path) -> None`
  - `library.load_from_file(path: Path) -> Attachment`, which raises `LibraryFileError` with a user-readable message
  - `ObjectBrowserPanel.refresh(markers, aircraft_position, attachments_by_owner: dict | None = None)`
  - `ObjectBrowserPanel` signals:
    - `attachment_properties_requested(int)`, `attachment_rename_requested(int)`, `attachment_delete_requested(int)`
    - `attachment_toggle_requested(int)`, `attachment_copy_requested(int)`, `attachment_save_requested(int)`
    - `attachment_insert_requested(int, str)` (owner object id, `AttachmentType` value)
    - `attachment_paste_requested(int)` (owner object id)
  - `ObjectBrowserPanel.set_paste_enabled(enabled: bool)`, `ObjectBrowserPanel.attachment_item(attachment_id: int) -> QTreeWidgetItem | None`
  - `MainWindow._attachment_clipboard: dict | None`, `_copy_attachment(attachment_id)`, `_paste_attachment(object_id)`, `_save_attachment_to_library(attachment_id)`

MainWindow imports the library **as a module** (`from fgcore.attachments import library as attachment_library`) and always reads `attachment_library.LIBRARY_DIR` at call time, so tests can point it at a temp folder.

- [ ] **Step 1: Write the failing test** `verify_browser_library_c1t9.py`

GUI boilerplate; build `main` as in the smoke test; then:

```python
import json
from PySide6.QtWidgets import QFileDialog
from fgcore.attachments import library
from fgcore.attachments.model import AttachmentType, attachment_to_dict
from fgcore.gui.widgets.insert_object_dialog import METHOD_DEFAULT
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.mapping.models import MarkerKind

library.LIBRARY_DIR = Path(TMP) / "attachment_library"
fid = main._insert_object(MarkerKind.EMITTER_STATIC, METHOD_DEFAULT)
sid = main._insert_object(MarkerKind.EMITTER_SHIP, METHOD_DEFAULT)
main._properties_windows.close_all()
radar = main._add_attachment(fid, AttachmentType.RADAR, open_properties=False)
browser = main._object_browser_panel

# rows: under the platform, with icon/kind, "(off)" when switched off
row = browser.attachment_item(radar.id)
assert row is not None and row.parent() is browser._object_items[fid] and row.text(0) == "Radar 1"
main._toggle_attachment(radar.id)
assert browser.attachment_item(radar.id).text(0) == "Radar 1 (off)"
main._toggle_attachment(radar.id)
# the SUT's attachments (migrated Radar 1 on a new DB too) sit under the SUT row
sut_rows = [browser._sut_item.child(i).text(0) for i in range(browser._sut_item.childCount())]
assert "Route" in sut_rows and any(t.startswith("Radar") for t in sut_rows), sut_rows

# menus
texts = lambda menu: [a.text() for a in menu.actions() if a.text()]
attachment_menu = browser._context_menu_for(browser.attachment_item(radar.id))
assert texts(attachment_menu) == ["Properties...", "Rename...", "Delete", "Radiating", "Copy", "Save to Library..."]
platform_menu = browser._context_menu_for(browser._object_items[sid])
assert "Insert Radar" in texts(platform_menu) and "Insert Sensor" in texts(platform_menu)
paste = next(a for a in platform_menu.actions() if a.text() == "Paste Attachment")
assert not paste.isEnabled()

# copy -> paste onto the ship (twice: second gets the next free name)
main._copy_attachment(radar.id)
assert next(a for a in browser._context_menu_for(browser._object_items[sid]).actions()
            if a.text() == "Paste Attachment").isEnabled()
main._paste_attachment(sid)
main._paste_attachment(sid)
assert [a.name for a in main._attachments_by_owner[sid]] == ["Radar 1", "Radar 2"]
assert main._attachments_by_owner[sid][0].radar == radar.radar

# library: save, load, reject bad files
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(library.LIBRARY_DIR / "Search.fcatt.json"), ""))
main._save_attachment_to_library(radar.id)
saved = library.LIBRARY_DIR / "Search.fcatt.json"
data = json.loads(saved.read_text(encoding="utf-8"))
assert data["format"] == "flightcore-attachment" and data["version"] == 1
assert "id" not in data["attachment"] and "owner_marker_id" not in data["attachment"]
loaded = library.load_from_file(saved)
assert attachment_to_dict(loaded) == attachment_to_dict(radar)
bad = Path(TMP) / "bad.fcatt.json"
for content, expect in (("not json", "Can't read"), (json.dumps({"format": "other"}), "not a FlightCore attachment"),
                        (json.dumps({"format": "flightcore-attachment", "version": 9, "attachment": {}}), "version"),
                        (json.dumps({"format": "flightcore-attachment", "version": 1,
                                     "attachment": {"type": "radar"}}), "attachment")):
    bad.write_text(content, encoding="utf-8")
    try:
        library.load_from_file(bad)
    except library.LibraryFileError as exc:
        assert expect in str(exc), (expect, str(exc))
    else:
        raise AssertionError(f"accepted {content!r}")
assert library.library_path_for('a/b:c?').name == "a_b_c_.fcatt.json"

# browser signals reach MainWindow
browser.attachment_insert_requested.emit(SUT_OBJECT_ID, AttachmentType.SENSOR.value)
assert any(a.type is AttachmentType.SENSOR for a in main._attachments_by_owner[None])
main._properties_windows.close_all()
browser.attachment_delete_requested.emit(radar.id)   # QMessageBox.question patched -> Yes
assert main._attachment_by_id(radar.id) is None and browser.attachment_item(radar.id) is None
main.close()
print("ALL_CHECKS_PASSED")
```

The boilerplate's `QMessageBox.question` must return `QMessageBox.Yes`.

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_browser_library_c1t9.py`
Expected: `ImportError: cannot import name 'library'`.

- [ ] **Step 3: Create `fgcore/attachments/library.py`**

```python
"""Attachment library (docs/superpowers/specs/2026-12-10-attached-objects-
c1-design.md, section 3.2): single radars or sensors saved as files so they
can be attached again elsewhere (Insert > From File..., or the Object
Browser's Save to Library...).

A library file is JSON named "<name>.fcatt.json":
    {"format": "flightcore-attachment", "version": 1,
     "attachment": <attachment_to_dict(...)>}
The attachment dict never holds a database id or an owner, so a file is
independent of the scenario it came from. Files live in LIBRARY_DIR
(attachment_library/ at the repo root, next to scenarios/, created on
first save and git-ignored like other user data), but any path works.

load_from_file never trusts the file: it checks the format and version,
runs the same validator scenario files use, and raises LibraryFileError
with a message the GUI shows as-is."""

import json
from pathlib import Path

from fgcore.attachments.model import Attachment, attachment_from_dict, attachment_to_dict, validate_attachment_dict

LIBRARY_DIR = Path(__file__).resolve().parents[2] / "attachment_library"
FILE_SUFFIX = ".fcatt.json"
FILE_FORMAT = "flightcore-attachment"
FILE_VERSION = 1
# Characters Windows does not allow in file names.
_FORBIDDEN_CHARACTERS = '<>:"/\\|?*'


class LibraryFileError(Exception):
    """A library file that can't be used; str(error) says why, for the user."""


def library_path_for(name: str) -> Path:
    """The default library path for an attachment called name:
    LIBRARY_DIR / "<name>.fcatt.json", with each character Windows forbids
    in file names replaced by "_" ("attachment" if nothing is left)."""
    safe = "".join("_" if ch in _FORBIDDEN_CHARACTERS else ch for ch in name).strip() or "attachment"
    return LIBRARY_DIR / f"{safe}{FILE_SUFFIX}"


def save_to_library(attachment: Attachment, path: Path) -> None:
    """Writes attachment to path (UTF-8 JSON, indented), creating the
    folder if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"format": FILE_FORMAT, "version": FILE_VERSION, "attachment": attachment_to_dict(attachment)}
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_from_file(path: Path) -> Attachment:
    """Reads one library file. Raises LibraryFileError when it can't be
    read or parsed, isn't a FlightCore attachment file, has another
    version, or holds an invalid attachment (every validator message,
    joined)."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LibraryFileError(f"Can't read {path.name}: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FILE_FORMAT:
        raise LibraryFileError(f"{path.name} is not a FlightCore attachment file.")
    if data.get("version") != FILE_VERSION:
        raise LibraryFileError(
            f"{path.name} has version {data.get('version')!r}; this FlightCore reads version {FILE_VERSION}."
        )
    errors = validate_attachment_dict(data.get("attachment"), "attachment")
    if errors:
        raise LibraryFileError("; ".join(errors))
    return attachment_from_dict(data["attachment"])
```

Add `attachment_library/` to `.gitignore`, next to the existing `scenarios/` user-data entry if there is one (`git grep -n "scenarios" -- .gitignore`), with a one-line comment.

- [ ] **Step 4: Object Browser rows and menus**

In `object_browser_panel.py`:

1. Rewrite the module docstring:
   - Each platform's and the SUT's attached radars and sensors are child rows, in list order, with "(off)" and greyed text when switched off. The old "Radar - <preset>" sensor rows are gone.
   - Describe the attachment-row menu, the platform/SUT Insert and Paste entries, and double-click for attachment Properties.
   - Selecting an attachment row selects its owner.

2. Roles and row kinds: add `_ROLE_ATTACHMENT_ID = Qt.ItemDataRole.UserRole + 2`. Replace `_ROW_SENSOR` with `_ROW_ATTACHMENT = "attachment"`. An attachment row's `_ROLE_OBJECT_ID` is its **owner's** object id (marker id, or `SUT_OBJECT_ID`), so `selected_marker_id()` and selection keep working unchanged.

3. Signals (see **Interfaces**). In `__init__`, add `self._attachments_by_owner = {}`, `self._attachment_items: dict[int, QTreeWidgetItem] = {}` and `self._paste_enabled = False`.

4. `refresh(markers, aircraft_position, attachments_by_owner=None)` stores `self._attachments_by_owner = attachments_by_owner or {}` before the structure check. In `_structure_of`, replace the two preset fields with the owner's attachments, and add the SUT's:

```python
        def attachments_of(owner):
            return tuple((a.id, a.type, a.name, a.enabled) for a in self._attachments_by_owner.get(owner, []))

        return (
            self._scenario_name,
            self._sut_label,
            attachments_of(None),
            tuple((m.id, m.kind, self._object_label(m), attachments_of(m.id)) for m in markers),
        )
```

5. Add a row builder and use it in `_rebuild`:

```python
    def _add_attachment_rows(self, parent: QTreeWidgetItem, owner_object_id: int, owner_marker_id: int | None) -> None:
        """One child row per attachment of the owner (marker id, None =
        SUT), with the radar or sensor icon. A switched-off one reads
        "<name> (off)" in the palette's disabled text colour."""
        for attachment in self._attachments_by_owner.get(owner_marker_id, []):
            text = attachment.name if attachment.enabled else f"{attachment.name} (off)"
            row = QTreeWidgetItem([text, ""])
            row.setIcon(0, icon(attachment.type.value))
            row.setData(0, _ROLE_OBJECT_ID, owner_object_id)
            row.setData(0, _ROLE_ROW_KIND, _ROW_ATTACHMENT)
            row.setData(0, _ROLE_ATTACHMENT_ID, attachment.id)
            if not attachment.enabled:
                row.setForeground(0, self.palette().brush(QPalette.Disabled, QPalette.Text))
            parent.addChild(row)
            self._attachment_items[attachment.id] = row
            self._attachment_info[attachment.id] = attachment
```

   - In `_rebuild`, reset `self._attachment_items = {}` and `self._attachment_info = {}` next to `_object_items`.
   - After the SUT "Route" row, call `self._add_attachment_rows(self._sut_item, SUT_OBJECT_ID, None)`.
   - Replace the per-marker sensor-row loop with `self._add_attachment_rows(item, marker.id, marker.id)`.
   - Import `QPalette`.

   ```python
    def attachment_item(self, attachment_id: int) -> QTreeWidgetItem | None:
        return self._attachment_items.get(attachment_id)

    def set_paste_enabled(self, enabled: bool) -> None:
        """Whether Paste Attachment is offered (MainWindow's clipboard holds one)."""
        self._paste_enabled = enabled
   ```

6. `_on_item_double_clicked`: an attachment row emits `attachment_properties_requested(item.data(0, _ROLE_ATTACHMENT_ID))`; other rows are unchanged.

7. `_context_menu_for`: update its docstring and add, before the existing object menu:

```python
        if item.data(0, _ROLE_ROW_KIND) == _ROW_ATTACHMENT:
            return self._attachment_menu(item.data(0, _ROLE_ATTACHMENT_ID))
```

After the existing entries for the SUT row and emitter marker rows (`object_id == SUT_OBJECT_ID or self._object_kinds.get(object_id, MarkerKind.WAYPOINT).is_emitter`), add:

```python
            menu.addSeparator()
            menu.addAction(icon("radar"), "Insert Radar").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "radar"))
            menu.addAction(icon("sensor"), "Insert Sensor").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "sensor"))
            paste = menu.addAction("Paste Attachment")
            paste.setEnabled(self._paste_enabled)
            if not self._paste_enabled:
                paste.setToolTip("Copy a radar or sensor first (right-click it > Copy)")
            paste.triggered.connect(lambda: self.attachment_paste_requested.emit(object_id))
```

Call `menu.setToolTipsVisible(True)` once on the menu. Then add:

```python
    def _attachment_menu(self, attachment_id: int) -> QMenu:
        """Properties..., Rename..., Delete, the Radiating (radar) / Active
        (sensor) check entry, Copy, Save to Library..."""
        attachment = self._attachment_info[attachment_id]
        menu = QMenu(self)
        menu.addAction(icon("properties"), "Properties...").triggered.connect(
            lambda: self.attachment_properties_requested.emit(attachment_id))
        menu.addAction(icon("rename"), "Rename...").triggered.connect(
            lambda: self.attachment_rename_requested.emit(attachment_id))
        menu.addAction(icon("delete"), "Delete").triggered.connect(
            lambda: self.attachment_delete_requested.emit(attachment_id))
        menu.addSeparator()
        toggle = menu.addAction("Radiating" if attachment.type is AttachmentType.RADAR else "Active")
        toggle.setCheckable(True)
        toggle.setChecked(attachment.enabled)
        toggle.triggered.connect(lambda _checked=False: self.attachment_toggle_requested.emit(attachment_id))
        menu.addSeparator()
        menu.addAction("Copy").triggered.connect(lambda: self.attachment_copy_requested.emit(attachment_id))
        menu.addAction("Save to Library...").triggered.connect(
            lambda: self.attachment_save_requested.emit(attachment_id))
        return menu
```

Import `AttachmentType`.

- [ ] **Step 5: MainWindow**

1. `_refresh_markers`: `self._object_browser_panel.refresh(markers, self._last_aircraft_position, self._attachments_by_owner)`.

2. Where the other `_object_browser_panel` signals are connected, add:

```python
        browser = self._object_browser_panel
        browser.attachment_properties_requested.connect(self._open_attachment_properties)
        browser.attachment_rename_requested.connect(self._rename_attachment)
        browser.attachment_delete_requested.connect(self._remove_attachment)
        browser.attachment_toggle_requested.connect(self._toggle_attachment)
        browser.attachment_copy_requested.connect(self._copy_attachment)
        browser.attachment_save_requested.connect(self._save_attachment_to_library)
        browser.attachment_insert_requested.connect(
            lambda object_id, type_value: self._add_attachment(object_id, AttachmentType(type_value),
                                                               open_properties=True))
        browser.attachment_paste_requested.connect(self._paste_attachment)
```

Also connect the Emitters dock: `self._emitters_panel.attachment_properties_requested.connect(self._open_attachment_properties)`.

3. In `__init__`: `self._attachment_clipboard: dict | None = None`. Add:

```python
    def _copy_attachment(self, attachment_id: int) -> None:
        """Copy: keeps the attachment's dict (no id, no owner) in an
        in-app clipboard for Paste Attachment."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        self._attachment_clipboard = attachment_to_dict(attachment)
        self._object_browser_panel.set_paste_enabled(True)
        self.statusBar().showMessage(f"Copied {attachment.type.display_name.lower()} '{attachment.name}'.", 4000)

    def _paste_attachment(self, object_id: int) -> None:
        """Paste Attachment: a new copy of the clipboard's attachment on
        the object (renamed and re-aimed per ruling 18)."""
        if self._attachment_clipboard is not None:
            self._attach_copy(object_id, attachment_from_dict(dict(self._attachment_clipboard)))

    def _save_attachment_to_library(self, attachment_id: int) -> None:
        """Save to Library...: a save dialog opened in the attachment
        library folder (created first), pre-filled with the attachment's
        name. The dialog itself asks before overwriting an existing file."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        attachment_library.LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        path, _filter = QFileDialog.getSaveFileName(
            self, "Save to Library", str(attachment_library.library_path_for(attachment.name)),
            f"FlightCore attachment (*{attachment_library.FILE_SUFFIX})",
        )
        if not path:
            return
        if not path.endswith(attachment_library.FILE_SUFFIX):
            path += attachment_library.FILE_SUFFIX
        attachment_library.save_to_library(attachment, Path(path))
        self.statusBar().showMessage(f"Saved '{attachment.name}' to {path}", 6000)
```

`attachment_from_dict` (Task 1) builds new settings objects and copies `rf`, so a pasted attachment never shares state with the clipboard.

4. When a scenario closes or a new one starts, clear the clipboard and `set_paste_enabled(False)`. Find the scenario-clear method (`git grep -n "def _clear_scenario_objects" -- fgcore/gui/main_window.py`).

- [ ] **Step 6: Run the test**

Run: `python verify_browser_library_c1t9.py`
Expected: `ALL_CHECKS_PASSED`.

Then re-run `SCRATCH\verify_object_browser_t10.py` (copy in, run, delete). It predates C1. If it fails only on the removed "Radar - <preset>" sensor rows, note it for Task 13. Any other failure is a real regression: fix it.

Copy the new script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 7: Commit**

```bash
git add fgcore/attachments/library.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/main_window.py .gitignore
git commit -m "feat(gui): Object Browser attachment rows and menus, copy/paste, attachment library files

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Insert window - attached Radar and Sensor live

**Files:**
- Modify: `fgcore/gui/widgets/insert_object_dialog.py`, `fgcore/gui/main_window.py`
- Test: `verify_insert_attachments_c1t10.py` (throwaway)

**Interfaces:**
- Consumes: `AttachmentType` (Task 1); `library.LIBRARY_DIR`, `FILE_SUFFIX`, `load_from_file`, `LibraryFileError` (Task 9); `_add_attachment`, `_attach_copy` (Task 8).
- Produces:
  - `METHOD_ATTACH_DEFAULT = "attach_default"`, `METHOD_ATTACH_DEFINE = "attach_define"`, `METHOD_ATTACH_FILE = "attach_file"`, `ATTACH_METHODS: tuple[str, ...]`
  - `InsertObjectDialog(airports, default_position, initial_kind=None, parent=None, *, attach_targets=None, initial_owner=None, initial_attachment_type=None)`
    - `attach_targets: list[tuple[str, int]]` holds (label, object id) pairs, the SUT first
  - accessors `selected_attachment_type() -> AttachmentType | None`, `attach_owner_id() -> int | None`, `loaded_attachment() -> Attachment | None`, `select_attachment_type(t: AttachmentType)`
  - `MainWindow.open_insert_object_dialog(kind=None, attachment_type=None)`
  - `MainWindow._insert_attachment(kind: AttachmentType, method: str, object_id: int, loaded: Attachment | None = None) -> Attachment | None`
  - `PHASE_0B_TOOLTIP` is deleted

- [ ] **Step 1: Write the failing test** `verify_insert_attachments_c1t10.py`

GUI boilerplate; build `main` as in the smoke test; then:

```python
import json
from fgcore.attachments import library
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings
from fgcore.gui.widgets import insert_object_dialog as iod
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.gui.widgets.scenario_forms import airport_choices
from fgcore.mapping.models import MarkerKind

library.LIBRARY_DIR = Path(TMP) / "attachment_library"
assert not hasattr(iod, "PHASE_0B_TOOLTIP")
fid = main._insert_object(MarkerKind.EMITTER_STATIC, iod.METHOD_DEFAULT)
main._properties_windows.close_all()
targets = [("SUT", SUT_OBJECT_ID), ("Facility 1", fid)]

dialog = iod.InsertObjectDialog(airport_choices(), (13.2, 77.7), None, None, attach_targets=targets,
                                initial_owner=fid, initial_attachment_type=AttachmentType.RADAR)
assert dialog.selected_attachment_type() is AttachmentType.RADAR and dialog.selected_kind() is None
assert dialog.attach_owner_id() == fid and dialog._insert_button.isEnabled()
visible = {key for key, button in dialog._method_buttons.items() if not button.isHidden()}
assert visible == set(iod.ATTACH_METHODS), visible
dialog.select_kind(MarkerKind.EMITTER_SHIP)
visible = {key for key, button in dialog._method_buttons.items() if not button.isHidden()}
assert visible == set(iod.methods_for_kind(MarkerKind.EMITTER_SHIP)) and dialog._attach_combo.isHidden()

# From File: missing file, wrong type, bad file stay open with a message; a good file is accepted
dialog.select_attachment_type(AttachmentType.SENSOR)
dialog.set_method(iod.METHOD_ATTACH_FILE)
dialog.accept()
assert dialog.result() != iod.QDialog.Accepted and "Choose" in dialog._file_error.text()
radar_file = library.LIBRARY_DIR / "r.fcatt.json"
library.save_to_library(Attachment(AttachmentType.RADAR, "Long", radar=RadarSettings("Long-range search radar")),
                        radar_file)
dialog._file_edit.setText(str(radar_file))
dialog.accept()
assert dialog.result() != iod.QDialog.Accepted and "Radar" in dialog._file_error.text()
broken = Path(TMP) / "broken.fcatt.json"
broken.write_text("{", encoding="utf-8")
dialog._file_edit.setText(str(broken))
dialog.accept()
assert dialog.result() != iod.QDialog.Accepted and "Can't read" in dialog._file_error.text()
dialog.select_attachment_type(AttachmentType.RADAR)
dialog._file_edit.setText(str(radar_file))
dialog.accept()
assert dialog.result() == iod.QDialog.Accepted and dialog.loaded_attachment().name == "Long"

# MainWindow: all three methods, onto the SUT and onto the Facility
for object_id in (SUT_OBJECT_ID, fid):
    owner = None if object_id == SUT_OBJECT_ID else object_id
    before = len(main._attachments_by_owner.get(owner, []))
    a = main._insert_attachment(AttachmentType.SENSOR, iod.METHOD_ATTACH_DEFAULT, object_id)
    assert a is not None and main._properties_windows.window(("attachment", a.id)) is None
    b = main._insert_attachment(AttachmentType.RADAR, iod.METHOD_ATTACH_DEFINE, object_id)
    assert main._properties_windows.window(("attachment", b.id)) is not None
    c = main._insert_attachment(AttachmentType.RADAR, iod.METHOD_ATTACH_FILE, object_id,
                                library.load_from_file(radar_file))
    assert c.name == "Long" and len(main._attachments_by_owner[owner]) == before + 3
    main._properties_windows.close_all()
# same file again onto the Facility -> renamed
again = main._insert_attachment(AttachmentType.RADAR, iod.METHOD_ATTACH_FILE, fid, library.load_from_file(radar_file))
assert again.name != "Long"
# Insert menu has Radar... and Sensor...
labels = [a.text() for a in main._menus["insert"].actions()]
assert "Radar..." in labels and "Sensor..." in labels
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_insert_attachments_c1t10.py`
Expected: FAIL. `PHASE_0B_TOOLTIP` still exists, or `attach_targets` is unknown.

- [ ] **Step 3: `insert_object_dialog.py`**

1. Module docstring: replace the "greyed out until Phase 0b" sentence with the attached types:
   - Radar and Sensor, with an "Attach to" combo listing the SUT and every platform.
   - The three attach methods: Insert Default, Define Properties, From File....
   - Mention that the dialog validates a chosen file and keeps itself open with the message under the file box.

2. Delete `PHASE_0B_TOOLTIP`. Replace `_ATTACHED_TYPES` with `((AttachmentType.RADAR, "Radar", "radar"), (AttachmentType.SENSOR, "Sensor", "sensor"))`. Add:

```python
METHOD_ATTACH_DEFAULT = "attach_default"
METHOD_ATTACH_DEFINE = "attach_define"
METHOD_ATTACH_FILE = "attach_file"
_ATTACH_METHOD_ROWS = (
    (METHOD_ATTACH_DEFAULT, "Insert Default",
     "Attach the platform type's default radar or sensor from the Platform Library. Properties don't open."),
    (METHOD_ATTACH_DEFINE, "Define Properties", "Attach a default one, then open its Properties window."),
    (METHOD_ATTACH_FILE, "From File...", "Attach a copy of a saved radar or sensor (*.fcatt.json) from the "
     "attachment library."),
)
ATTACH_METHODS = tuple(key for key, _text, _description in _ATTACH_METHOD_ROWS)
```

Extend `_METHOD_DESCRIPTIONS` with these three.

3. Constructor: add the keyword-only parameters from **Interfaces** after `parent`, and document them in the docstring.
   - Attached items: `QListWidgetItem(icon(icon_name), label)` with `setData(Qt.UserRole, attachment_type)`. Leave their flags at the default (enabled, selectable); delete the `Qt.NoItemFlags`/tooltip lines.
   - Method buttons: loop over `_METHODS + _ATTACH_METHOD_ROWS`, so all seven buttons are in one `QButtonGroup` and one `_method_buttons` dict.
   - File page: `self._file_edit = QLineEdit()` (placeholder "Choose a .fcatt.json file"), a "Browse..." button, and `self._file_error = make_error_label()` in a form row. Register it as `self._page_index[METHOD_ATTACH_FILE]`. Register `METHOD_ATTACH_DEFAULT` and `METHOD_ATTACH_DEFINE` with empty `QWidget()` pages.
   - Attach-to combo: `self._attach_combo = QComboBox()`, filled from `attach_targets or [("SUT", SUT_OBJECT_ID)]`, with `select_data(self._attach_combo, initial_owner)` (import `select_data` from `attachment_forms`).
   - Put the combo and the altitude spin in the same `altitude_form` as two rows: `"Attach to:"` and `"Altitude (aircraft):"`.
   - Keep `self._loaded_attachment: Attachment | None = None`.
   - At the end: `self.select_attachment_type(initial_attachment_type) if initial_attachment_type else self.select_kind(initial_kind or MarkerKind.EMITTER_AIRBORNE)`.
   - Import `SUT_OBJECT_ID` from `object_browser_panel`. That module doesn't import this one, so there is no cycle; check with `git grep -n "import" -- fgcore/gui/widgets/object_browser_panel.py`.

4. Methods:

```python
    def select_attachment_type(self, attachment_type: AttachmentType) -> None:
        """Makes an attached type's row current, as a click would."""
        self._kind_list.setCurrentItem(self._attached_items[attachment_type])

    def selected_attachment_type(self) -> AttachmentType | None:
        """The attached type of the current row (Radar/Sensor), else None."""
        item = self._kind_list.currentItem()
        data = item.data(Qt.UserRole) if item is not None else None
        return data if isinstance(data, AttachmentType) else None

    def attach_owner_id(self) -> int | None:
        """The Attach to choice: SUT_OBJECT_ID or a platform's marker id."""
        return self._attach_combo.currentData()

    def loaded_attachment(self) -> Attachment | None:
        """From File...: the attachment read from the chosen file by accept()."""
        return self._loaded_attachment

    def _on_browse_file(self) -> None:
        library.LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        path, _filter = QFileDialog.getOpenFileName(
            self, "Attach from file", str(library.LIBRARY_DIR), f"FlightCore attachment (*{library.FILE_SUFFIX})",
        )
        if path:
            self._file_edit.setText(path)
```

`self._attached_items` is now keyed by `AttachmentType`. Import the library as a module (`from fgcore.attachments import library`) so a test's `LIBRARY_DIR` patch is seen.

5. `_on_kind_changed`: handle three cases.
   - A **header** (neither kind nor attachment type): Insert is disabled, as now.
   - An **object kind**: as now, but also hide the attach buttons, `setRowVisible(self._attach_combo, False)` and `setRowVisible(self._altitude_spin, True)`. Show the object methods with `setHidden(False)`, enabling only those in `methods_for_kind(kind)` as today.
   - An **attachment type**:
     - Enable Insert.
     - Hide the four object-method buttons and show the three attach ones.
     - Show the Attach to row and hide the altitude row.
     - If `self.method()` isn't one of `ATTACH_METHODS`, call `self.set_method(METHOD_ATTACH_DEFAULT)`.
     - The `_insert_button` tooltip is `""`.

   When switching from attachments back to an object kind, a checked attach method must fall back to `methods_for_kind(kind)[0]`. The existing "not in allowed" check already does that.

6. `_on_item_double_clicked`: accept for both `MarkerKind` and `AttachmentType` data.

7. `accept`:

```python
        if self.selected_kind() is None and self.selected_attachment_type() is None:
            return
        if self.method() == METHOD_AIRPORT and self.airport() is None:
            set_field_error(self._airport_combo, self._airport_error, "Choose an airport from the list.")
            return
        set_field_error(self._airport_combo, self._airport_error, None)
        if self.method() == METHOD_ATTACH_FILE and not self._load_chosen_file():
            return
        super().accept()
```

with:

```python
    def _load_chosen_file(self) -> bool:
        """From File...: reads the chosen file into _loaded_attachment.
        On a missing path, an unreadable/invalid file (LibraryFileError's
        message) or a file holding the other type, shows the message under
        the file box and returns False, so the dialog stays open."""
        text = self._file_edit.text().strip()
        message = None
        if not text:
            message = "Choose a .fcatt.json file."
        else:
            try:
                loaded = library.load_from_file(Path(text))
            except library.LibraryFileError as exc:
                message = str(exc)
            else:
                wanted = self.selected_attachment_type()
                if loaded.type is not wanted:
                    message = (f"That file holds a {loaded.type.display_name}, not a {wanted.display_name}. "
                               f"Choose {wanted.display_name} on the left or another file.")
                else:
                    self._loaded_attachment = loaded
        set_field_error(self._file_edit, self._file_error, message)
        return message is None
```

Add `QFileDialog`, `QLineEdit`, `QPushButton` to the imports, plus `Path`, `Attachment` and `AttachmentType`.

- [ ] **Step 4: MainWindow**

1. `open_insert_object_dialog(self, kind=None, attachment_type=None)`:

```python
        targets = [("SUT", SUT_OBJECT_ID)] + [
            (f"{KIND_LABELS[m.kind]} - {m.name}", m.id) for m in self._emitter_markers if m.id is not None
        ]
        selected = self._object_browser_panel.selected_marker_id()
        initial_owner = selected if selected in {object_id for _label, object_id in targets} else SUT_OBJECT_ID
        dialog = InsertObjectDialog(
            airport_choices(), self._map_panel.map_view.center_latlon(), kind, self,
            attach_targets=targets, initial_owner=initial_owner, initial_attachment_type=attachment_type,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        if dialog.selected_attachment_type() is not None:
            self._insert_attachment(dialog.selected_attachment_type(), dialog.method(), dialog.attach_owner_id(),
                                    dialog.loaded_attachment())
            return
```

Then the existing object path follows. Update the docstring.

2. Add:

```python
    def _insert_attachment(
        self, kind: AttachmentType, method: str, object_id: int, loaded: Attachment | None = None,
    ) -> Attachment | None:
        """Carries out an Insert window choice for an attached Radar or
        Sensor on object_id (SUT_OBJECT_ID or a platform): Insert Default
        attaches the default without opening Properties, Define Properties
        attaches it and opens Properties, From File... attaches a copy of
        loaded (the dialog already checked its type)."""
        if method == METHOD_ATTACH_FILE:
            return self._attach_copy(object_id, loaded) if loaded is not None else None
        return self._add_attachment(object_id, kind, open_properties=method == METHOD_ATTACH_DEFINE)
```

3. `_build_insert_menu`: after the per-type loop, add a separator and:

```python
        for attachment_type, label, icon_name in ((AttachmentType.RADAR, "Radar", "radar"),
                                                  (AttachmentType.SENSOR, "Sensor", "sensor")):
            action = menu.addAction(icon(icon_name), f"{label}...")
            action.triggered.connect(
                lambda _checked=False, t=attachment_type: self.open_insert_object_dialog(attachment_type=t)
            )
```

- [ ] **Step 5: Run the tests**

Run: `python verify_insert_attachments_c1t10.py`
Expected: `ALL_CHECKS_PASSED`.

Then re-run `SCRATCH\verify_insert_object_t15.py` (copy in, run, delete). It predates C1. If it fails only on the old greyed-out attached items / `PHASE_0B_TOOLTIP`, note it for Task 13. Any other failure is a real regression: fix it.

Copy the new script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/widgets/insert_object_dialog.py fgcore/gui/main_window.py
git commit -m "feat(gui): Insert window attaches Radars and Sensors - Insert Default, Define Properties, From File

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Coverage wedges on the 2D map; target signatures in the Platform Library

**Files:**
- Modify: `fgcore/gui/widgets/map_view.py`, `fgcore/gui/widgets/platform_library_form.py`, `fgcore/gui/main_window.py`
- Test: `verify_wedges_library_c1t11.py` (throwaway)

**Interfaces:**
- Consumes: `fov_wedge`, `EndState` (Task 2); `_platform_end_state`, `_sut_end_state`, `_ref_az_el` (Task 4); `PlatformProfile.rcs_preset_id`, `.ir_signature_preset_id` (Task 3).
- Produces:
  - `map_view.CoverageWedge(lat: float, lon: float, center_az_deg: float, half_width_deg: float, radius_km: float, is_radar: bool)`, a frozen dataclass
  - `MapView.set_coverage_wedges(wedges: list[CoverageWedge]) -> None`, `MapView.set_show_coverage(enabled: bool) -> None`
  - `MainWindow._coverage_wedges() -> list[CoverageWedge]`, `MainWindow._platform_map_state(marker) -> EndState | None`
  - `MainWindow._show_coverage_action: QAction` (View > Show Sensor Coverage)
  - `PlatformLibraryForm` rows gain `"rcs_combo"` and `"ir_combo"`; `profiles()` returns them in `rcs_preset_id` / `ir_signature_preset_id`

**Ruling 19 (this task):**
- Wedges are computed by `_coverage_wedges()`, called at the **top** of `_update_los_readings`, before its elevation-grid check. Wedges are geometry only and need no terrain, so a map without DTED coverage still shows them.
- Positions come from `_platform_map_state`: an aircraft's live state, else the marker's lat/lon with mast height. The grid isn't needed.
- Radius:
  - **sensor:** its max range, else the platform's range ring (`marker.range_km`), else 50 km;
  - **radar:** the range ring, else 50 km;
  - **anything on the SUT:** a sensor's max range, else 50 km.

- [ ] **Step 1: Write the failing test** `verify_wedges_library_c1t11.py`

GUI boilerplate; build `main` as in the smoke test; then:

```python
import time
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings, SensorSettings, POINT_SPINNING
from fgcore.gui.widgets.map_view import CoverageWedge
from fgcore.gui.widgets.platform_library_form import PlatformLibraryForm
from fgcore.mapping.models import MarkerKind

store = main._marker_store
site = main._on_emitter_added(13.20, 77.70, MarkerKind.EMITTER_STATIC, "Site", 40.0, 10.0, None, None, None, None, None)
store.add_attachment(Attachment(AttachmentType.RADAR, "Fwd", radar=RadarSettings("Fire-control radar", None, 90.0, 60.0),
                                owner_marker_id=site))
store.add_attachment(Attachment(AttachmentType.RADAR, "Omni", radar=RadarSettings("Fire-control radar"),
                                owner_marker_id=site))
store.add_attachment(Attachment(AttachmentType.SENSOR, "Spin", sensor=SensorSettings(
    cone_half_angle_deg=10.0, pointing=POINT_SPINNING, spin_rate_deg_s=36.0, max_range_km=20.0), owner_marker_id=site))
main._reload_attachments()
main._sim_elapsed_clock.now = lambda: 0.0
wedges = main._coverage_wedges()
radar = [w for w in wedges if w.is_radar]
assert radar == [CoverageWedge(13.20, 77.70, 90.0, 30.0, 40.0, True)], radar     # omni radar draws nothing
spin0 = next(w for w in wedges if not w.is_radar)
assert spin0.center_az_deg == 0.0 and spin0.half_width_deg == 10.0 and spin0.radius_km == 20.0
main._sim_elapsed_clock.now = lambda: 2.5
spin1 = next(w for w in main._coverage_wedges() if not w.is_radar)
assert abs(spin1.center_az_deg - 90.0) < 1e-9, spin1                                  # 36 deg/s * 2.5 s
# off attachments draw nothing
for a in main._attachments_by_owner[site]:
    a.enabled = False
    store.update_attachment(a)
main._reload_attachments()
assert main._coverage_wedges() == []
# the LOS tick pushes wedges to the map even with no terrain and no SUT; the View toggle hides them
for a in main._attachments_by_owner[site]:
    a.enabled = True
    store.update_attachment(a)
main._reload_attachments()
main._get_elevation_grid = lambda: None
main._update_los_readings()
view = main._map_panel.map_view
assert len(view._coverage_wedges) == 2
assert main._show_coverage_action.isChecked() and view._show_coverage
main._show_coverage_action.setChecked(False)
assert not view._show_coverage
view.resize(600, 400)
assert not view.grab().isNull()
main._show_coverage_action.setChecked(True)
assert not view.grab().isNull()

# Platform Library: RCS / IR target signature per type round-trips
profiles = [main._platform_profile_store.get(k) for k in (MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_STATIC,
                                                            MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP)]
form = PlatformLibraryForm(profiles)
assert [p.rcs_preset_id for p in form.profiles()] == [p.rcs_preset_id for p in profiles]
row = form._rows[MarkerKind.EMITTER_SHIP]
row["rcs_combo"].setCurrentIndex(row["rcs_combo"].findData("Small fighter"))
row["ir_combo"].setCurrentIndex(row["ir_combo"].findData("Small aircraft"))
ship = form.profiles()[3]
assert (ship.rcs_preset_id, ship.ir_signature_preset_id) == ("Small fighter", "Small aircraft")
form.set_profiles(profiles)
assert form.profiles()[3].rcs_preset_id == profiles[3].rcs_preset_id
main.close()
print("ALL_CHECKS_PASSED")
```

If `_sim_elapsed_clock` is a class with `now` defined on it, assigning `main._sim_elapsed_clock.now = lambda: ...` on the instance works in Python. If it uses `__slots__`, replace the whole clock with a small object that has a `now()` method instead, and say so in the report.

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_wedges_library_c1t11.py`
Expected: `ImportError: cannot import name 'CoverageWedge'`.

- [ ] **Step 3: `map_view.py`**

Add near the top (import `dataclass`):

```python
# Coverage wedge colours (attached objects C1): radar sectors orange,
# sensor fields of view light blue; translucent fill, firmer outline.
_RADAR_WEDGE_RGB = (255, 170, 60)
_SENSOR_WEDGE_RGB = (90, 200, 255)
_WEDGE_FILL_ALPHA = 45
_WEDGE_EDGE_ALPHA = 150


@dataclass(frozen=True)
class CoverageWedge:
    """One attached radar's sector or sensor's field of view for the 2D
    map: a pie slice centred on center_az_deg (compass, clockwise from
    north), half_width_deg either side, radius_km long, drawn from
    (lat, lon). is_radar picks the radar or sensor colour."""
    lat: float
    lon: float
    center_az_deg: float
    half_width_deg: float
    radius_km: float
    is_radar: bool
```

In `__init__`: `self._coverage_wedges: list[CoverageWedge] = []` and `self._show_coverage = True`. Add:

```python
    def set_coverage_wedges(self, wedges: list[CoverageWedge]) -> None:
        """Replaces the wedges (MainWindow sends them every line-of-sight
        tick, so a spinning sensor's wedge turns). Drawn on top of the
        cached static layer, so no static rebuild is needed."""
        self._coverage_wedges = wedges
        self.update()

    def set_show_coverage(self, enabled: bool) -> None:
        """View > Show Sensor Coverage."""
        self._show_coverage = enabled
        self.update()

    def _paint_coverage_wedges(self, painter: QPainter) -> None:
        """Each wedge as a translucent pie slice. QPainter angles start at
        3 o'clock and run anticlockwise in 1/16 degree, so a compass
        azimuth a is Qt angle 90 - a: the slice from compass c - h to
        c + h starts at Qt angle 90 - (c + h) and spans 2h. The radius
        uses the view centre's metres per pixel, the same approximation as
        the range rings."""
        metres_per_pixel = web_mercator.meters_per_pixel(self._center_lat, self._zoom)
        for wedge in self._coverage_wedges:
            pos = self._to_pixel(wedge.lat, wedge.lon)
            radius_px = wedge.radius_km * 1000.0 / metres_per_pixel
            rgb = _RADAR_WEDGE_RGB if wedge.is_radar else _SENSOR_WEDGE_RGB
            painter.setPen(QPen(QColor(*rgb, _WEDGE_EDGE_ALPHA), 1))
            painter.setBrush(QBrush(QColor(*rgb, _WEDGE_FILL_ALPHA)))
            rect = QRectF(pos.x() - radius_px, pos.y() - radius_px, 2 * radius_px, 2 * radius_px)
            start_deg = 90.0 - (wedge.center_az_deg + wedge.half_width_deg)
            painter.drawPie(rect, round(start_deg * 16), round(2 * wedge.half_width_deg * 16))
```

In `paintEvent`, right after the static layer is drawn and before the trails: `if self._show_coverage: self._paint_coverage_wedges(painter)`.

- [ ] **Step 4: MainWindow**

```python
    def _platform_map_state(self, marker: MapMarker) -> EndState | None:
        """A platform's position for map drawing: an aircraft's live state
        (None before its first tick), else the marker position at mast
        height. No terrain lookup - the 2D wedges don't need heights."""
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            state = self._airborne_emitter_state.get(marker.id)
            if state is None:
                return None
            return self._platform_end_state(marker, state["lat"], state["lon"], state["altitude_ft"] * 0.3048)
        return self._platform_end_state(marker, marker.lat, marker.lon, marker.mast_height_agl_m or 0.0)

    def _coverage_wedges(self) -> list[CoverageWedge]:
        """Every enabled attachment's 2D wedge (fov_wedge) from its owner's
        position, for MapView. All-round radars and 180° cones have none.
        A targeted sensor's wedge needs its target's position this tick;
        without it (no SUT telemetry yet) it draws nothing. Radius: plan
        ruling 19."""
        sut = self._sut_end_state()
        platforms = {}
        for marker in self._emitter_markers:
            state = self._platform_map_state(marker) if marker.id is not None else None
            if state is not None:
                platforms[marker.id] = (marker, state)
        now_s = self._sim_elapsed_clock.now()
        owners = [(None, sut, None)] + [(mid, state, marker) for mid, (marker, state) in platforms.items()]
        platform_states = {mid: state for mid, (_marker, state) in platforms.items()}
        wedges = []
        for owner_id, observer, marker in owners:
            if observer is None:
                continue
            ring_km = marker.range_km if marker is not None and marker.range_km else _DEFAULT_WEDGE_RADIUS_KM
            for attachment in self._attachments_by_owner.get(owner_id, []):
                if not attachment.enabled:
                    continue
                ref = None
                if attachment.type is AttachmentType.SENSOR and attachment.sensor.pointing == POINT_TARGETED:
                    ref = self._ref_az_el(attachment, observer, sut, platform_states)
                wedge = fov_wedge(attachment, observer, now_s, ref)
                if wedge is None:
                    continue
                radius = ring_km
                if attachment.type is AttachmentType.SENSOR and attachment.sensor.max_range_km is not None:
                    radius = attachment.sensor.max_range_km
                wedges.append(CoverageWedge(observer.lat, observer.lon, wedge[0], wedge[1], radius,
                                            attachment.type is AttachmentType.RADAR))
        return wedges
```

Module constant `_DEFAULT_WEDGE_RADIUS_KM = 50.0` with a comment. Imports: `CoverageWedge`, `fov_wedge`, `POINT_TARGETED`.

At the very top of `_update_los_readings`, before `elevation_grid = self._get_elevation_grid()`, add `self._map_panel.map_view.set_coverage_wedges(self._coverage_wedges())`. Add a comment: wedges need no terrain (ruling 19).

View menu, after the Layout submenu in the menu-building code:

```python
        view.addSeparator()
        self._show_coverage_action = view.addAction("Show Sensor Coverage")
        self._show_coverage_action.setCheckable(True)
        self._show_coverage_action.setChecked(True)
        self._show_coverage_action.setToolTip("Radar sectors and sensor fields of view as wedges on the 2D map")
        self._show_coverage_action.toggled.connect(self._map_panel.map_view.set_show_coverage)
```

- [ ] **Step 5: `platform_library_form.py`**

1. Headings become `("Kind", "3D model in FlightGear", "Default radar", "Default EOIR sensor", "Target RCS", "Target IR signature")`.

2. Per row, add two combos without a None item:

```python
            row["rcs_combo"] = _signature_combo(RCS_PRESETS, profile.rcs_preset_id)
            row["ir_combo"] = _signature_combo(EOIR_SIGNATURE_PRESETS, profile.ir_signature_preset_id)
            row["rcs_combo"].setToolTip("How strongly this type reflects radar when the SUT's own radars look at it.")
            row["ir_combo"].setToolTip("This type's IR/visual signature when the SUT's own EOIR sensors look at it.")
            grid.addWidget(row["rcs_combo"], row_index, 4)
            grid.addWidget(row["ir_combo"], row_index, 5)
            row["rcs_combo"].currentIndexChanged.connect(self.changed)
            row["ir_combo"].currentIndexChanged.connect(self.changed)
```

with:

```python
def _signature_combo(preset_names, selected: str) -> QComboBox:
    """A combo of preset names (userData = the id) with selected chosen,
    or the first preset when selected isn't one of them."""
    combo = QComboBox()
    for name in preset_names:
        combo.addItem(name, name)
    index = combo.findData(selected)
    combo.setCurrentIndex(index if index >= 0 else 0)
    return combo
```

3. `profiles()` passes `rcs_preset_id=row["rcs_combo"].currentData(), ir_signature_preset_id=row["ir_combo"].currentData()`. `set_profiles` selects them, falling back to index 0.

4. Update the module docstring and the note label. The radar/EOIR presets are what **Insert Default** attaches to a new platform of that type. The target signature is what the SUT's own radars and sensors see (spec 1.3).

Rename the "Default radar" / "Default EOIR sensor" column tooltips (or add them) to say "Insert Default attaches this".

- [ ] **Step 6: Run the test**

Run: `python verify_wedges_library_c1t11.py`
Expected: `ALL_CHECKS_PASSED`. Re-run `SCRATCH\verify_los_attachments_c1t4.py` (copy in, run, delete); it must still pass. Copy the new script to `SCRATCH`, then delete it from the worktree root.

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/widgets/map_view.py fgcore/gui/widgets/platform_library_form.py fgcore/gui/main_window.py
git commit -m "feat(map): radar sector and sensor field-of-view wedges with View toggle; Platform Library target signatures

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Remove the old flat radar/EOIR fields

**Files:**
- Modify:
  - `fgcore/mapping/models.py`, `fgcore/mapping/marker_store.py`, `fgcore/flightlog/database.py`
  - `fgcore/gui/main_window.py`, `fgcore/gui/widgets/emitters_panel.py` (comments), `fgcore/gui/widgets/map_panel.py` (comments only if they describe removed fields)
  - `fgcore/settings_store.py`, `fgcore/los/rwr.py` (docstring), `fgcore/los/sut_platform_presets.py`
- Test: `verify_flat_fields_removed_c1t12.py` (throwaway)

**Interfaces:**
- Consumes: everything above. After Tasks 4-11 nothing reads the flat fields except the migration and the version 1 scenario conversion.
- Produces:
  - `MapMarker` without `radar_preset_id`, `radar_preset_overrides`, `eoir_sensor_preset_id`, `sector_width_deg`, or the 8 RF fields. **`facing_deg` stays** (ruling 16).
  - `database.insert_marker` and `list_markers` without those columns.
  - `MarkerStore.EDITABLE` (or the update-fields column list) without them.
  - The SQLite columns themselves stay (spec 1.5: they can't be dropped cleanly). The migration in `_migrate` still reads them.

- [ ] **Step 1: Write the failing test** `verify_flat_fields_removed_c1t12.py`

```python
import dataclasses, os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.marker_store import MarkerStore

REMOVED = {"radar_preset_id", "radar_preset_overrides", "eoir_sensor_preset_id", "sector_width_deg",
           "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us", "pri_us",
           "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db"}
fields = {f.name for f in dataclasses.fields(MapMarker)}
assert not (fields & REMOVED), fields & REMOVED
assert "facing_deg" in fields
TMP = tempfile.mkdtemp(prefix="fc_verify_")
store = MarkerStore(os.path.join(TMP, "m.sqlite3"))
m = store.add(MapMarker(kind=MarkerKind.EMITTER_SHIP, name="S", lat=1.0, lon=2.0, range_km=5.0,
                        mast_height_agl_m=20.0, facing_deg=45.0))
back = next(x for x in store.load_all() if x.id == m.id)
assert (back.name, back.facing_deg, back.mast_height_agl_m) == ("S", 45.0, 20.0)

# No MapMarker read of a removed field may remain anywhere in fgcore/ (MapMarker variables are named
# marker / m / old / updated / emitter_marker in this codebase). Settings objects (profile.radar_preset_id,
# attachment.radar.sector_width_deg) and dict keys are not matched.
NAMES = "radar_preset_id|radar_preset_overrides|eoir_sensor_preset_id|sector_width_deg|transmit_power_dbm|" \
        "antenna_gain_dbi|frequency_mhz|pulse_width_us|pri_us|receiver_bandwidth_mhz|noise_figure_db|system_losses_db"
pattern = rf"\b(marker|m|old|updated|emitter_marker)\.({NAMES})\b"
out = subprocess.run(["git", "grep", "-n", "-E", pattern, "--", "fgcore/*.py"], cwd=ROOT,
                     capture_output=True, text=True).stdout
assert not out.strip(), out
print("ALL_CHECKS_PASSED")
```

Check `MarkerStore`'s constructor argument on master (`git grep -n "class MarkerStore" -A6 -- fgcore/mapping/marker_store.py`) and adjust the `MarkerStore(...)` line if it differs. If the grep finds a hit, that line reads a field that no longer exists: fix the code, don't widen the pattern.

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_flat_fields_removed_c1t12.py`
Expected: FAIL on the first assert (the fields still exist).

- [ ] **Step 3: Remove the fields**

1. `models.py`: delete the removed fields and their comments from `MapMarker`. Rewrite the `facing_deg` comment: it is the platform's own heading (3D model, Cross-Reference AOA), and radar pointing now lives on attachments (ruling 16).

2. `database.py`:
   - `insert_marker`: drop the parameters and columns.
   - The `SELECT` in `list_markers`: drop the columns.
   - The editable-columns list: drop them, keeping `facing_deg`.
   - Keep the `ALTER TABLE ... ADD COLUMN` migrations and `_migrate_flat_columns_to_attachments` exactly as they are: an old database still needs its columns to exist for the one-time migration.
   - Add a comment at the `ALTER TABLE` block: "kept so a pre-C1 database can be migrated; no longer read or written outside `_migrate_flat_columns_to_attachments`."

3. `marker_store.py`: drop them from `load_all`'s row mapping and `add`'s insert call.

4. `main_window.py`:
   - `_on_emitter_added` keeps its signature (the Add Emitter dialog, `_create_object`, the scenario loader and every verify script call it), but stops passing the removed fields into `MapMarker(...)`. Only `facing_deg` (heading) is still passed. Its docstring says the radar/EOIR/sector/RF values become attachments through `legacy_attachments`.
   - Delete any leftover helper that only served the removed fields. Run `git grep -n "radar_preset_overrides" -- "*.py"` and remove any remaining read.

5. `settings_store.py`: if `git grep -n "get_sut_radar_preset_id\|set_sut_radar_preset_id\|DEFAULT_SUT_RADAR_PRESET_ID" -- "*.py"` shows no caller outside `settings_store.py`, delete the getter, the setter and the constant. Keep `_SUT_RADAR_PRESET_ID_KEY` only if something else reads it. The database migration has its own `_LEGACY_SUT_RADAR_KEY`.

6. `sut_platform_presets.py`: if nothing reads `SutPlatformPreset.radar_preset_id` any more, remove the field and its values, and update the module docstring.

7. `rwr.py` docstring (around line 59): "the SUT's radar" now means each of the SUT's attached radars.

8. `emitters_panel.py` comments that mention `MapMarker.transmit_power_dbm` or "Enable real-RF parameters" (column comments, `_TABLE_COLUMN_TOOLTIPS["Signal (dBm)"]`) now refer to a radar's "Use real RF values".

- [ ] **Step 4: Run the full set**

Copy each script in from `SCRATCH`, run it, then delete it. Run them in this order:
- `verify_flat_fields_removed_c1t12.py`
- `verify_attachment_model_c1t1.py`
- `verify_attachment_detection_c1t2.py`
- `verify_attachment_storage_c1t3.py`
- `verify_los_attachments_c1t4.py`, the regression against the Task 1 baseline (it must still pass)
- `verify_scenario_v2_c1t5.py`
- `verify_results_tree_c1t6.py`
- `verify_attachment_forms_c1t7.py`
- `verify_attachment_properties_c1t8.py`
- `verify_browser_library_c1t9.py`
- `verify_insert_attachments_c1t10.py`
- `verify_wedges_library_c1t11.py`

Expected: every one prints `ALL_CHECKS_PASSED`.

`verify_attachment_storage_c1t3.py` may build markers through `database.insert_marker` with the removed keyword arguments, to set up a pre-migration row. If it does, change that setup to raw `INSERT` SQL on the old columns. The migration must still be tested from real old-style rows. Record the change in your report and update the `SCRATCH` copy.

- [ ] **Step 5: Commit**

```bash
git add fgcore/mapping/models.py fgcore/mapping/marker_store.py fgcore/flightlog/database.py fgcore/gui/main_window.py fgcore/gui/widgets/emitters_panel.py fgcore/settings_store.py fgcore/los/rwr.py fgcore/los/sut_platform_presets.py
git commit -m "refactor: drop MapMarker's flat radar/EOIR/RF fields - attachments are the only source now

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Add `fgcore/gui/widgets/map_panel.py` to the `git add` only if you changed it.

---

### Task 13: Documentation, smoke test, full regression

**Files:**
- Create:
  - `certification/code_walkthrough/attachment_detection.md`
  - `docs/superpowers/plans/2026-12-10-attached-objects-c1-live-checklist.md`
- Modify:
  - `certification/code_walkthrough/INDEX.md`
  - `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`
  - the `SCRATCH` copies of older verify scripts (not committed)

- [ ] **Step 1: Update the older verify scripts for intended changes**

In `SCRATCH\verify_workspace_smoke_t16.py`:
- Add `"PHASE_0B_TOOLTIP"` and `"_compute_sut_detection_probability"` to `REMOVED`.
- Add `"attachment_forms"` and `"attachment_property_pages"` to the no-`setStyleSheet` list.
- Change any `_emitters_panel._table` use to `_tree`.

Then run every older script that earlier tasks noted as failing **only** because of intended changes:
- `verify_emitter_form_t11.py`
- `verify_properties_window_t12a.py`
- `verify_scenario_sut_properties_t12b.py`
- `verify_object_browser_t10.py`
- `verify_insert_object_t15.py`

Update each assertion so it checks the new intended behaviour, not just deletes it. Examples:
- The emitter Properties pages are now Basic / Attachments / 3D Model.
- The Object Browser child rows are attachment names.
- The Insert window's attached types are selectable.

Record each change, with its reason, in the task report.

- [ ] **Step 2: Full regression**

Copy in, run and delete, in this order:
1. `verify_workspace_smoke_t16.py`
2. Every C1 script (`verify_*_c1t*.py`, Tasks 1-12)
3. Every other `SCRATCH\verify_*.py`, with its usual arguments. `verify_los_karnataka_b3.py` and `verify_terrain_ui_b4.py` take the DTED folder `"d:\Project jaitra\FlightGear Saves\Flight Core V2\terrain_data\dted"`.

Expected: every one prints `ALL_CHECKS_PASSED`.

A script that **needs a running FlightGear** or network access fails in the same way on master. Show that by running it once in a temporary worktree of master: `git worktree add "<SCRATCH>\master-check" master`, run the script there, then `git worktree remove "<SCRATCH>\master-check"`. Never touch the main checkout, and never use `git stash`. List the script as pre-existing, not as a C1 regression.

- [ ] **Step 3: HOW_TO_USE.md**

Add a section **"Radars and sensors on platforms (attached objects)"** after the existing emitter/Insert Object material (find it with `grep -n "^## " progress/HOW_TO_USE.md`). Write it for the user, in plain steps:
- **Insert > Radar... / Sensor...** (or Insert Object, Attached Objects): Attach to; Insert Default / Define Properties / From File....
- **Object Browser:**
  - attachments under each platform and the SUT;
  - right-click entries: Properties, Rename, Delete, Radiating/Active, Copy, Save to Library...;
  - on a platform: Insert Radar/Sensor, Paste Attachment.
- **Radar Properties pages:**
  - Basic, Mode, Antenna, Transmitter, Receiver;
  - Performance: PRF, duty, average power, unambiguous range, resolution, range at Pd 50/90%, and the graph against the SUT, or against Aircraft for the SUT's own radars.
- **Sensor Properties:**
  - field of view (cone or box);
  - pointing (targeted, fixed, spinning with scenario time);
  - range limits;
  - Geometry only vs EOIR, with the range at Pd 50% and the range-limit warning.
- **Emitters dock results:**
  - expand a platform to see each radar/sensor;
  - the platform row shows the best value;
  - the new **SUT detects** column;
  - **EOIR % now works for Facility, Ship and Marine craft too**.
- **Map:** wedges for radar sectors (orange) and sensor fields of view (blue); View > Show Sensor Coverage.
- **Platform Library:** default radar/sensor for Insert Default; target RCS/IR signature for each type.
- **Saved scenarios:** files are now version 2; version 1 files still open; existing databases are converted once, automatically, on first start.
- **PDW export:** asks which radar when a platform has more than one with real RF values.

- [ ] **Step 4: PROGRESS_LOG.md**

Add a **session 112** entry at the top, matching the format of the newest existing entry:
- What shipped (C1 of sub-project C; the 13 tasks in one line each).
- The EOIR fix (spec section 4).
- Rulings 1-19 in one line each.
- The regression result against the Task 1 baseline.
- What is left for the user to check live (point to the live checklist file).
- Next: C2 (antenna patterns), then C3.

- [ ] **Step 5: Code walkthrough doc**

Read `certification/code_walkthrough/rwr.md` and `detection.md` for the format. Then write `certification/code_walkthrough/attachment_detection.md` for `fgcore/los/attachment_detection.py`, with the same headings:
- Status line, line count, "Requirements traced: None currently tagged - see INDEX.md's scope-gap note".
- Purpose and Role.
- Walkthrough: one subsection per public function and dataclass, each with *What it does* / *Why it's built this way* / *Requirement trace* / *Observations*.
- Standards Conformance and Findings.

Re-derive and record the closed-form `range_at_pd` inversion and its round-trip check, the FOV maths (conic dot product, rectangular wrap) and the trapezoid mean RCS. Record honest findings, for example:
- flat-earth geometry in the sensor gates (ruling 7);
- the "Bomber/Transport" stand-in signature for ground and sea targets (spec 1.3);
- spin tied to scenario time.

Add a row to the `INDEX.md` table, and update its file count and total-lines line.

- [ ] **Step 6: Live checklist file**

Create `docs/superpowers/plans/2026-12-10-attached-objects-c1-live-checklist.md`:

```markdown
# Attached Objects C1 - live checks in FlightGear

Run with FlightGear started from FlightCore, a scenario open, the SUT airborne.

1. **Two radars, two sectors.** Insert a Ship. Attach Radar 1 (facing 0°, sector 120°) and Radar 2 (facing 180°,
   sector 120°). Fly around it at about 15 km. The RWR scope shows two blips labelled "SH1·R1" and "SH1·R2"; each
   appears only while you are inside its sector. The Emitters dock's Ship row expands to two radar rows whose
   SUT RWR cells match the blips.
2. **Emission control.** Right-click Radar 2 in the Object Browser and untick Radiating. Its blip disappears within
   a second; its row reads "Radar 2 (off)"; its wedge leaves the map.
3. **SUT detects.** Insert an Aircraft about 20 km ahead of the SUT. With the SUT's Radar 1 on (SUT Properties >
   Attachments), the Aircraft's "SUT detects" cell reads Yes; switching the SUT radar off makes it "--" or No.
4. **Spinning sensor.** Attach a Sensor to a Facility: Pointing Spinning, 36°/s, cone 10°, maximum range 20 km.
   Its blue wedge turns once every 10 seconds on the 2D map; pausing the scenario stops it.
5. **EOIR on a Facility.** Attach a Sensor with EOIR detection to a Facility near the SUT's track. Its EOIR % cell
   shows a percentage (it showed "--" before C1).
6. **Old scenario.** Open a scenario saved before C1. Every platform keeps its radar and EOIR (now "Radar 1" /
   "Sensor 1"), with the same Detection % as before.
7. **PDW.** Give the Ship's two radars real RF values, then Analysis > Export PDW... with the Ship selected: it asks
   which radar, and the CSV uses that radar's frequency and pulse width.
```

- [ ] **Step 7: graphify**

Run `graphify update .` in the worktree. It has been broken for several sessions (segfault or silent no-op). Record what happened. Don't spend more than one attempt on it, and don't commit `graphify-out/cache/`.

- [ ] **Step 8: Commit**

```bash
git add certification/code_walkthrough/attachment_detection.md certification/code_walkthrough/INDEX.md progress/HOW_TO_USE.md progress/PROGRESS_LOG.md docs/superpowers/plans/2026-12-10-attached-objects-c1-live-checklist.md
git commit -m "docs: attached objects C1 - how to use, progress log session 112, code walkthrough, live checklist

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

If `graphify update .` changed tracked graph files (not `cache/`), commit them separately as `chore(graphify): update graph`.
