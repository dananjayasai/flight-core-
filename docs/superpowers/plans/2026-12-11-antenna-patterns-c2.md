# Antenna Patterns C2 (Antenna object and pattern formulas) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Radars get real antenna patterns (11 models plus imported MSI/CSV files), scanning beams evaluated per sweep, RWR intercept scaled by the transmitting antenna's gain, a separate Antenna attachment that radars can link to, pattern plots and map beams, with every existing number unchanged.

**Architecture:**
- **Data model:** `fgcore/attachments/model.py` gains `AntennaSettings`, the `ANTENNA` attachment type, and a radar's embedded antenna or `antenna_link`. Old radar dicts (C1 form, with `facing_deg`/`sector_width_deg`) convert to the legacy `sector` antenna inside `attachment_from_dict`, so the database, version 1/2 scenarios and library files all migrate through one function.
- **Maths:** a new plain-Python package, `fgcore/antennas/`. `patterns.py` holds the gain formulas, `scan.py` the per-sweep scanning and its `SweepTracker`, and `pattern_files.py` the MSI/CSV readers.
- **Detection:** `fgcore/los/attachment_detection.py` gains antenna-aware wrappers (`radar_result`, `rwr_result`) that pick the legacy sector path or the pattern path. `MainWindow`'s 1 Hz tick calls only these wrappers.
- **Widgets:**
  - A new `AntennaForm` and `PatternPlot` in `attachment_forms.py`.
  - Antenna Properties, and the radar Antenna page with Embedded/Linked.
  - Insert/Object Browser/library support for antennas.
  - Map beam wedges, scan coverage and sweep lines.
  - Results-table gain columns.

**Tech Stack:** Python 3.14 (`python` on PATH), PySide6 6.11, SQLite (`flightgear_logs.sqlite3`). No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md`. Executors read it.

## Global Constraints

- **Existing numbers must not change.** After this work, every Detection %, Signal (dBm), SUT RWR, Emitter RWR and EOIR value for an existing scenario is identical to master `84abcd8e`. This is because every existing radar becomes a `sector` antenna, which takes exactly C1's code path. Task 1 captures a baseline **before any code change**; Tasks 1, 5, 6 and 12 compare against it.
- Fully offline, all our own work. Formulas come from published textbooks (Balanis, Skolnik, Stutzman and Thiele, Kraus; Abramowitz and Stegun for J1), as listed in spec section 2.1. Never copy STK code, help text or data.
- **No new dependencies.** SciPy is installed on this PC but is not a project dependency; never import it in `fgcore/`.
- Never run a recursive `grep -r` over `fgcore/`; it holds about 300,000 tracked map-tile files. Use `git grep -n "pattern" -- "*.py"` or name folders (`fgcore/gui`, `fgcore/los`, ...).
- Tests follow the project convention:
  - A throwaway `verify_<name>.py` is copied into the **worktree root** and run there with `python verify_<name>.py`. It uses plain `assert`s and prints `ALL_CHECKS_PASSED` last.
  - Delete it from the worktree after it passes; never commit it. No pytest.
  - Keep a copy in the scratchpad `C:\Users\drrad\AppData\Local\Temp\claude\374ed535d24479d6\e5077fcb-6281-46b0-83c4-226377face5e\scratchpad\`, called `SCRATCH` below.
  - Known harmless quirks after the `ALL_CHECKS_PASSED` line: exit code 127, or a 0xC0000409 Qt teardown crash. Both happen on master too.
- **MainWindow verify scripts:** every one passes `db_path=<a temp file>`, patches `QMessageBox` (`information`, `warning`, `critical`, `question`), never calls a real `QDialog.exec()`, and never launches FlightGear. Never open the real `flightgear_logs.sqlite3`. Use the boilerplate in Task 6.
- Comments and docstrings explain **what the code does and how**, in full sentences, matching the surrounding code. Never write minimal why-only comments.
- **Staging rules:**
  - Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/cache/` or `fgcore/launcher/flightgear_launcher.py`.
  - Stage by explicit path, never `git add -A` or `git add .`.
- Commit messages end with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Theme:** dark theme only, styled by `fgcore/gui/theme.qss`. No `setStyleSheet(` in new widget code; the smoke test checks this. Field validation uses `fgcore/gui/widgets/field_errors.py` (a red border plus a message under the field), never a popup.
- **Scenario files:** versions 1 and 2 must keep loading. New saves write `schema_version` 3.
- **Worktree:** `d:\Project jaitra\FlightGear Saves\Flight Core V2\.claude\worktrees\antenna-patterns-c2`, on branch `feature/antenna-patterns-c2`, cut from `master`. All work and commits happen there.

## Rulings made while writing this plan

1. **No separate database migration.** `attachment_from_dict` turns any radar dict without an `antenna` key into an embedded `sector` antenna built from its `facing_deg`/`sector_width_deg`. Every reader goes through that one function: database rows, version 1/2 scenario entries, library files and the clipboard. A row is rewritten in the new form the next time it is saved. *Cost if wrong:* old-form rows stay in the database until next edited, which is harmless because the converter is permanent. (Spec 1.4 asked for a transactional one-time rewrite; this has the same effect with less code.)
2. **Gaussian and csc² are beamwidth-only.** `size_mode` applies to parabolic, rectangular and cosine (`PHYSICAL_SIZE_MODELS`). In beamwidth mode, parabolic uses `beamwidth_az_deg` for its round beam. *Cost if wrong:* a Gaussian beam can't be sized from a dish diameter; Parabolic covers that.
3. **Phased array with `SCAN_TRACK`:** the array face stays at `az_deg`/`el_deg` and the beam is steered electronically at the track target, clamped to `steer_limit_deg` in each axis, with scan loss. Every other scan mode moves the face, and the beam stays broadside. (This settles spec 2.1's "track, which turns the face" against its "the beam steers to the target".) *Cost if wrong:* a tracking array can't follow a target beyond its steering limit.
4. **Behind the aperture:** every aperture model returns the floor when the target is more than 90° off boresight. Without this, the sin() in the formulas would mirror the main lobe behind the antenna.
5. **csc² boresight elevation is `csc2_el_min_deg`; the dipole's is 0.** Both read the target's absolute elevation, and neither uses `el_deg`. The dipole and the sector are never steered (`UNSTEERED_MODELS`).
6. **Per-sweep and RWR decisions live in `attachment_detection`** (`radar_result`, `rwr_result`), with a `SweepTracker` passed in, so they are tested without a MainWindow. MainWindow owns one tracker and clears it on scenario change.
7. **An RWR paint uses the gain at the paint:** azimuth on the receiver, at the beam's own elevation shape. A receiver in the beam is therefore heard at R₀ (spec 2.4), while a receiver far above a fan beam is not. *Cost if wrong:* the intercept range is shorter than the spec's literal R₀ for receivers off the beam's elevation.
8. **Coverage FoM and Chains read the tick's combined values,** so they see per-sweep held results. Spec 2.3's "scan envelope" applies to the clock-less consumers that compute their own values: the Performance page and the map's wedge length. *Cost if wrong:* coverage counts a sweeping radar as detecting between paints for as long as the result is held.
9. **A dangling `antenna_link`** (no Antenna of that name on the owner; Task 7's rules prevent this) resolves to None. Detection then treats the radar as an all-round sector, which is C1's behaviour, and logs it once.
10. **The Add Emitter dialog keeps creating `sector` antennas** from its own facing/sector fields. Patterns are edited in the radar's Properties. Insert Default radar gets the Gaussian rotating antenna (spec 3.4). *Cost if wrong:* platforms made with the dialog start with the legacy flat beam.
11. **A physical-size antenna needs a frequency.** A radar with real RF values uses its RF frequency; otherwise it uses the antenna's own `frequency_mhz`. `radar_field_errors` rejects a physical-size embedded antenna that has neither. A linked antenna evaluated without a frequency raises ValueError, and the tick shows "invalid values" for that radar alone.
12. **`CoverageWedge` gains `style`:** `"fill"` (today's wedge, the default), `"faint"` (scan coverage) or `"line"` (a sweep line).
13. **`AttachmentResult` and `AttachmentReadout` gain `gain_rel_db`, `main_lobe` and `painted_age_s`,** all defaulting to None, so every existing constructor call stays valid.
14. **Wedge length** stays C1's (the platform's range ring, or a sensor's max range). Spec 3.5 says "the same range the range rings use".
15. **Antenna names are unique per owner, and a radar's `antenna_link` is checked on load.** A scenario or library load whose `antenna_link` names no antenna on that owner embeds the default antenna and says so in the status bar. A clipboard paste embeds a copy of the source antenna (spec 1.3).
16. **Save to Library writes a linked radar with its antenna embedded** (Task 7), so a library file never depends on an antenna that isn't in it. *Cost if wrong:* a library radar no longer follows later edits to the antenna it was linked to.
17. **Duplicate antenna names in a hand-edited scenario file are not rejected;** the first antenna of that name on the owner wins (Task 7). FlightCore's own saves can't produce duplicates.

## File Structure

**Create**
| File | Responsibility |
|---|---|
| `fgcore/antennas/__init__.py` | Package marker (one-line docstring) |
| `fgcore/antennas/patterns.py` | `gain_dbi`, `peak_gain_dbi`, `beamwidths_deg`, `first_sidelobe_db`, `grating_lobe_warning`, `off_boresight_deg`, `j1`, `wavelength_m`, constants |
| `fgcore/antennas/scan.py` | `sector_scan_offset`, `beam_azimuth`, `swept`, `SweepTracker` |
| `fgcore/antennas/pattern_files.py` | `read_msi`, `read_csv`, `PatternFileError`, limits |

**Modify**
| File | What changes |
|---|---|
| `fgcore/attachments/model.py` | Antenna data, radar antenna/link, dicts, validation, `resolve_antenna`, defaults (Tasks 1, 6) |
| `fgcore/los/attachment_detection.py` | Antenna-aware detection, RWR, Performance, wedges (Tasks 1, 5) |
| `fgcore/gui/main_window.py` | Tick integration, sweep tracker, antenna targets, link operations, Properties/Insert wiring (Tasks 1, 6, 7, 9, 10) |
| `fgcore/gui/widgets/map_view.py` | `CoverageWedge.style`, painting faint coverage and sweep lines (Task 6) |
| `fgcore/mapping/scenario.py` | Schema version 3 (Task 7) |
| `fgcore/mapping/marker_store.py`, `fgcore/flightlog/database.py` | `update_attachments` in one transaction (Task 7) |
| `fgcore/gui/widgets/attachment_forms.py` | `AntennaForm`, `PatternPlot`; RadarForm on top of it (Tasks 1, 8, 9) |
| `fgcore/gui/widgets/attachment_property_pages.py` | Antenna Properties window; radar Antenna page (Task 9) |
| `fgcore/gui/widgets/emitter_form.py` | Sector antenna from its facing/sector (Task 1) |
| `fgcore/gui/widgets/object_browser_panel.py`, `insert_object_dialog.py` | Antenna rows, Insert Antenna (Tasks 1, 10) |
| `fgcore/gui/widgets/emitters_panel.py` | Skip antennas (Task 1); gain and paint columns (Task 11) |
| `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`, `certification/code_walkthrough/` | Docs (Task 12) |

---

### Task 1: Baseline capture, then the antenna data model

**Files:**
- Modify: `fgcore/attachments/model.py`
- Modify: `fgcore/los/attachment_detection.py` (sector reads only)
- Modify: `fgcore/gui/main_window.py` (sector read, ANTENNA skipped in the tick)
- Modify: `fgcore/gui/widgets/attachment_forms.py` (`RadarForm.settings` / `set_settings`)
- Modify: `fgcore/gui/widgets/emitter_form.py`, `emitters_panel.py`, `object_browser_panel.py`, `attachment_property_pages.py`, `insert_object_dialog.py` (two-way type branches made explicit)
- Test: `SCRATCH\verify_antenna_model_c2t1.py`

**Interfaces:**
- Consumes: C1's `RadarSettings`, `Attachment`, `attachment_to_dict`/`attachment_from_dict`, `validate_attachment_dict`, `legacy_attachments`, `default_attachment`, `_is_number`, `target_marker_id`, `RF_FIELD_RANGES`.
- Produces (all in `fgcore.attachments.model`):
  - Constants: `MODEL_*`, `ANTENNA_MODELS`, `ANTENNA_MODEL_LABELS`, `PHYSICAL_SIZE_MODELS`, `UNSTEERED_MODELS`, `SIZE_BEAMWIDTH`, `SIZE_PHYSICAL`, `SCAN_FIXED`, `SCAN_ROTATING`, `SCAN_SECTOR`, `SCAN_TRACK`, `SCAN_MODES`, `ANTENNA_FIELD_RANGES`, `DEFAULT_ANTENNA_FREQUENCY_MHZ = 9500.0`.
  - `AntennaSettings` (dataclass, fields exactly as below).
  - `AttachmentType.ANTENNA` (`"antenna"`, display name "Antenna").
  - `RadarSettings(preset_id, rf=None, antenna=<sector all-round>, antenna_link=None)`; `facing_deg`/`sector_width_deg` are removed.
  - `Attachment.antenna: AntennaSettings | None`.
  - Functions: `antenna_field_errors(s) -> dict[str, str]`, `pattern_dict_errors(p) -> list[str]`, `sector_antenna(facing, width) -> AntennaSettings`, `antenna_sector(antenna) -> tuple[float, float] | None`, `antenna_to_dict(a) -> dict`, `antenna_from_dict(d) -> AntennaSettings`, `resolve_antenna(radar_attachment, owner_attachments) -> AntennaSettings | None`, `default_antenna() -> AntennaSettings`.
  - `default_attachment(AttachmentType.ANTENNA, ...)` returns an "Antenna N" holding `default_antenna()`.

- [ ] **Step 1: Capture the baseline before changing anything**

The capture script from C1 records every Detection %, Signal, RWR and EOIR value for a fixed scenario. Run it on the untouched worktree:

```bash
cd "d:/Project jaitra/FlightGear Saves/Flight Core V2/.claude/worktrees/antenna-patterns-c2"
cp "$SCRATCH/capture_baseline_c1.py" .
python capture_baseline_c1.py "$SCRATCH/c2_baseline.json"
rm capture_baseline_c1.py
```

Expected: the script prints `ALL_CHECKS_PASSED` and `SCRATCH\c2_baseline.json` exists. (`$SCRATCH` is the scratchpad path from Global Constraints; in Git Bash it is `/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad`.) The comparison used in this plan's tasks is:

```bash
cp "$SCRATCH/capture_baseline_c1.py" . && python capture_baseline_c1.py "$SCRATCH/c2_after.json"; rm -f capture_baseline_c1.py
python -c "import json,sys; a=json.load(open(sys.argv[1])); b=json.load(open(sys.argv[2])); assert a==b, 'NUMBERS CHANGED'; print('REGRESSION_OK')" "$SCRATCH/c2_baseline.json" "$SCRATCH/c2_after.json"
```

- [ ] **Step 2: Write the failing test**

Save as `SCRATCH\verify_antenna_model_c2t1.py`, then copy it to the worktree root:

```python
"""C2 Task 1: antenna data model, radar antenna/link, dict round trip, validation, legacy conversion."""
import math

from fgcore.attachments.model import (
    ANTENNA_MODELS, MODEL_FILE, MODEL_GAUSSIAN, MODEL_PARABOLIC, MODEL_SECTOR, SCAN_ROTATING, SIZE_PHYSICAL,
    AntennaSettings, Attachment, AttachmentType, RadarSettings, antenna_field_errors, antenna_sector,
    attachment_from_dict, attachment_to_dict, default_antenna, default_attachment, legacy_attachments,
    pattern_dict_errors, radar_field_errors, resolve_antenna, sector_antenna, validate_attachment_dict,
)

# A radar built with only a preset carries an all-round sector antenna (C1 behaviour).
radar = RadarSettings("Fire-control radar")
assert radar.antenna.model == MODEL_SECTOR and antenna_sector(radar.antenna) is None and radar.antenna_link is None
assert radar_field_errors(radar) == {}
assert antenna_sector(sector_antenna(45.0, 90.0)) == (45.0, 90.0)
assert antenna_sector(AntennaSettings(model=MODEL_GAUSSIAN)) is None
assert len(ANTENNA_MODELS) == 11

# C1-form radar dicts (v1/v2 files, database rows) convert to sector antennas.
old = {"type": "radar", "name": "Radar 1", "enabled": True,
       "radar": {"preset_id": "Fire-control radar", "rf": None, "facing_deg": 45.0, "sector_width_deg": 90.0}}
assert validate_attachment_dict(old, "x") == []
converted = attachment_from_dict(old)
assert antenna_sector(converted.radar.antenna) == (45.0, 90.0)
old_all_round = {"type": "radar", "name": "Radar 1", "enabled": True,
                 "radar": {"preset_id": "Fire-control radar", "rf": None, "facing_deg": None, "sector_width_deg": None}}
assert antenna_sector(attachment_from_dict(old_all_round).radar.antenna) is None

# Round trips: embedded antenna, linked radar, antenna attachment (with a file pattern).
embedded = Attachment(type=AttachmentType.RADAR, name="Radar 2", radar=RadarSettings(
    "Fire-control radar", None, AntennaSettings(model=MODEL_GAUSSIAN, scan=SCAN_ROTATING, scan_period_s=6.0)))
linked = Attachment(type=AttachmentType.RADAR, name="Radar 3", radar=RadarSettings(
    "Fire-control radar", None, antenna=None, antenna_link="Antenna 1"))
pattern = {"format": "csv", "name": "p", "peak_dbi": 5.0, "az": [0.0, 90.0], "el": None, "gain": [5.0, 1.0]}
ant = Attachment(type=AttachmentType.ANTENNA, name="Antenna 1",
                 antenna=AntennaSettings(model=MODEL_FILE, pattern=pattern))
for attachment in (embedded, linked, ant):
    data = attachment_to_dict(attachment)
    assert validate_attachment_dict(data, "x") == [], validate_attachment_dict(data, "x")
    assert attachment_to_dict(attachment_from_dict(data)) == data
round_tripped = attachment_from_dict(attachment_to_dict(ant))
round_tripped.antenna.pattern["gain"][0] = 99.0
assert ant.antenna.pattern["gain"][0] == 5.0, "pattern must be deep-copied"
assert "facing_deg" not in attachment_to_dict(embedded)["radar"]

# resolve_antenna: embedded, linked, dangling.
assert resolve_antenna(embedded, []) is embedded.radar.antenna
assert resolve_antenna(linked, [ant, linked]) is ant.antenna
assert resolve_antenna(linked, [linked]) is None

# Validation: every bad field, and the radar's antenna/link rule.
assert antenna_field_errors(AntennaSettings()) == {}
bad = {
    "model": "horn", "size_mode": "big", "scan": "wobble", "beamwidth_az_deg": 0.0, "efficiency": 1.5,
    "array_n_az": 0, "helix_turns": 2.5, "floor_db": 5.0, "scan_period_s": 0.1, "el_deg": 95.0,
    "frequency_mhz": 0.0, "target_ref": "marker:x", "sector_width_deg": 0.0, "peak_gain_dbi": math.nan,
    "az_deg": math.inf,
}
for field, value in bad.items():
    errors = antenna_field_errors(AntennaSettings(**{field: value}))
    assert field in errors, (field, errors)
assert "csc2_el_min_deg" in antenna_field_errors(AntennaSettings(csc2_el_min_deg=20.0, csc2_el_max_deg=10.0))
assert "pattern" in antenna_field_errors(AntennaSettings(model=MODEL_FILE))
assert "antenna" in radar_field_errors(RadarSettings("Fire-control radar", None, antenna=None, antenna_link=None))
assert "antenna" in radar_field_errors(RadarSettings("Fire-control radar", None, AntennaSettings(), "Antenna 1"))
physical = AntennaSettings(model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL)
assert "antenna" in radar_field_errors(RadarSettings("Fire-control radar", None, physical))
assert radar_field_errors(RadarSettings("Fire-control radar", None, AntennaSettings(
    model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, frequency_mhz=9500.0))) == {}
assert "beamwidth_az_deg" in radar_field_errors(RadarSettings("Fire-control radar", None,
                                                              AntennaSettings(beamwidth_az_deg=-1.0)))
# JSON type errors are reported, never raised.
bad_json = {"type": "antenna", "name": "A", "enabled": True, "antenna": {"array_n_az": "16", "scan_clockwise": 1}}
messages = validate_attachment_dict(bad_json, "a")
assert any("array_n_az" in m for m in messages) and any("scan_clockwise" in m for m in messages), messages
assert validate_attachment_dict({"type": "antenna", "name": "A", "enabled": True}, "a")
assert any("antenna_link" in m for m in validate_attachment_dict(
    {"type": "radar", "name": "R", "enabled": True, "radar": {"preset_id": "Fire-control radar", "antenna_link": 5}}, "r"))

# Pattern dict checks.
assert pattern_dict_errors(pattern) == []
assert pattern_dict_errors({"format": "msi", "peak_dbi": 10.0, "horizontal": [0.0] * 360, "vertical": [0.0] * 360}) == []
assert pattern_dict_errors({"format": "msi", "peak_dbi": 10.0, "horizontal": [0.0] * 359, "vertical": [0.0] * 360})
assert pattern_dict_errors({"format": "csv", "peak_dbi": 5.0, "az": [90.0, 0.0], "el": None, "gain": [1.0, 2.0]})
assert pattern_dict_errors({"format": "csv", "peak_dbi": 5.0, "az": [0.0], "el": [0.0, 1.0], "gain": [[1.0]]})
assert pattern_dict_errors({"format": "xml"})

# Legacy conversion and defaults.
legacy = legacy_attachments("Fire-control radar", None, 30.0, 60.0, None)
assert antenna_sector(legacy[0].radar.antenna) == (30.0, 60.0)
assert antenna_sector(legacy_attachments("Fire-control radar", None, 30.0, 60.0, None, airborne=True)[0].radar.antenna) is None
antenna = default_attachment(AttachmentType.ANTENNA, None, None, ["Antenna 1"])
assert antenna.name == "Antenna 2" and antenna.antenna == default_antenna()
assert default_antenna().model == MODEL_PARABOLIC and default_antenna().size_mode == SIZE_PHYSICAL
assert default_antenna().frequency_mhz == 9500.0 and antenna_field_errors(default_antenna()) == {}
assert default_attachment(AttachmentType.RADAR, None, None, []).radar.antenna.model == MODEL_SECTOR
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 3: Run it to make sure it fails**

Run: `python verify_antenna_model_c2t1.py`
Expected: `ImportError: cannot import name 'ANTENNA_MODELS'`.

- [ ] **Step 4: Add the antenna section to `model.py`**

Insert this block in `fgcore/attachments/model.py` after the `DUTY_CYCLE_WARNING = 0.5` line and before `class AttachmentType` (it uses `_is_number` and `target_marker_id`, which are defined further down; Python resolves them at call time, so the order is fine). Add `import copy` and `from dataclasses import dataclass, field` at the top.

```python
# Antenna pattern models (spec section 2.1). MODEL_SECTOR is the legacy
# flat beam every C1 radar migrates to, so its numbers never change.
MODEL_ISOTROPIC = "isotropic"
MODEL_SECTOR = "sector"
MODEL_GAUSSIAN = "gaussian"
MODEL_PARABOLIC = "parabolic"
MODEL_RECTANGULAR = "rectangular"
MODEL_COSINE = "cosine"
MODEL_CSC2 = "csc2"
MODEL_PHASED_ARRAY = "phased_array"
MODEL_DIPOLE = "dipole"
MODEL_HELIX = "helix"
MODEL_FILE = "file"
ANTENNA_MODELS = (
    MODEL_ISOTROPIC, MODEL_SECTOR, MODEL_GAUSSIAN, MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE,
    MODEL_CSC2, MODEL_PHASED_ARRAY, MODEL_DIPOLE, MODEL_HELIX, MODEL_FILE,
)
ANTENNA_MODEL_LABELS = {
    MODEL_ISOTROPIC: "Isotropic", MODEL_SECTOR: "Sector (flat beam, hard edge)", MODEL_GAUSSIAN: "Gaussian",
    MODEL_PARABOLIC: "Parabolic dish", MODEL_RECTANGULAR: "Rectangular aperture",
    MODEL_COSINE: "Cosine-tapered aperture", MODEL_CSC2: "Cosecant squared", MODEL_PHASED_ARRAY: "Phased array",
    MODEL_DIPOLE: "Half-wave dipole", MODEL_HELIX: "Helix (axial mode)", MODEL_FILE: "Imported pattern file",
}
# Models whose size can be given physically (diameter, width x height);
# every other model is described by beamwidths or its own parameters.
PHYSICAL_SIZE_MODELS = (MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE)
# Models that are never steered: a sector keeps its own facing, a
# vertical dipole is omnidirectional in azimuth.
UNSTEERED_MODELS = (MODEL_SECTOR, MODEL_DIPOLE)

SIZE_BEAMWIDTH = "beamwidth"
SIZE_PHYSICAL = "physical"

SCAN_FIXED = "fixed"
SCAN_ROTATING = "rotating"
SCAN_SECTOR = "sector_scan"
SCAN_TRACK = "track"
SCAN_MODES = (SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK)


@dataclass
class AntennaSettings:
    """One antenna: its pattern model and the inputs that model reads,
    its sidelobe floor, and where it points. Which inputs each model
    reads is listed in spec section 2.1; the validator ignores the rest.
    Azimuths (az_deg, sector_facing_deg) are compass bearings on ground
    and sea platforms and nose-relative on aircraft. frequency_mhz is
    used only by a standalone Antenna attachment's plot and summary; a
    radar always evaluates its antenna at its own RF frequency.
    pattern: the imported table (MODEL_FILE only), in the dict shape
    fgcore.antennas.pattern_files produces."""
    model: str = MODEL_GAUSSIAN
    size_mode: str = SIZE_BEAMWIDTH
    peak_gain_dbi: float | None = None
    beamwidth_az_deg: float = 3.0
    beamwidth_el_deg: float = 3.0
    diameter_m: float = 1.0
    width_m: float = 1.0
    height_m: float = 1.0
    efficiency: float = 0.6
    csc2_el_min_deg: float = 2.0
    csc2_el_max_deg: float = 40.0
    array_n_az: int = 16
    array_n_el: int = 16
    array_spacing_wl: float = 0.5
    element_exponent: float = 1.5
    steer_limit_deg: float = 60.0
    helix_turns: int = 10
    helix_circumference_wl: float = 1.0
    helix_spacing_wl: float = 0.25
    floor_db: float = 40.0
    pattern: dict | None = None
    sector_facing_deg: float | None = None
    sector_width_deg: float | None = None
    scan: str = SCAN_FIXED
    az_deg: float = 0.0
    el_deg: float = 0.0
    scan_period_s: float = 10.0
    scan_clockwise: bool = True
    scan_width_deg: float = 90.0
    target_ref: str = TARGET_SUT
    frequency_mhz: float | None = None


# (field, minimum, maximum), inclusive: antenna_field_errors' range table
# (spec section 1.5). Integer fields are checked as integers.
ANTENNA_FIELD_RANGES = {
    "peak_gain_dbi": (-10.0, 60.0),
    "beamwidth_az_deg": (0.1, 180.0),
    "beamwidth_el_deg": (0.1, 180.0),
    "diameter_m": (0.01, 100.0),
    "width_m": (0.01, 100.0),
    "height_m": (0.01, 100.0),
    "efficiency": (0.05, 1.0),
    "csc2_el_min_deg": (0.5, 30.0),
    "csc2_el_max_deg": (5.0, 89.0),
    "array_n_az": (1, 256),
    "array_n_el": (1, 256),
    "array_spacing_wl": (0.1, 2.0),
    "element_exponent": (0.0, 4.0),
    "steer_limit_deg": (0.0, 80.0),
    "helix_turns": (1, 50),
    "helix_circumference_wl": (0.75, 1.33),
    "helix_spacing_wl": (0.1, 0.5),
    "floor_db": (10.0, 80.0),
    "scan_period_s": (0.5, 600.0),
    "scan_width_deg": (1.0, 359.0),
    "el_deg": (-90.0, 90.0),
}
_INTEGER_ANTENNA_FIELDS = ("array_n_az", "array_n_el", "helix_turns")


def antenna_field_errors(settings: AntennaSettings) -> dict[str, str]:
    """Field name -> message for every invalid antenna value. Every
    number must be finite and inside ANTENNA_FIELD_RANGES (integer fields
    must be whole numbers); model, size_mode and scan must be known
    keywords; csc2_el_min_deg must be below csc2_el_max_deg; az_deg must
    be a number; a track target must be "sut" or "marker:<id>"; a
    standalone frequency, when set, is inside RF_FIELD_RANGES; a sector
    antenna's width, when set, is above 0 and at most 360; a file model
    needs a pattern dict. The imported table itself is checked by
    fgcore.antennas.pattern_files when it is read."""
    errors: dict[str, str] = {}
    if settings.model not in ANTENNA_MODELS:
        errors["model"] = f"Unknown antenna model {settings.model!r}."
    if settings.size_mode not in (SIZE_BEAMWIDTH, SIZE_PHYSICAL):
        errors["size_mode"] = "Size must be given as beamwidths or as a physical size."
    if settings.scan not in SCAN_MODES:
        errors["scan"] = "Pointing must be fixed, rotating, sector scan or track."
    for name, (minimum, maximum) in ANTENNA_FIELD_RANGES.items():
        value = getattr(settings, name)
        if name == "peak_gain_dbi" and value is None:
            continue
        if name in _INTEGER_ANTENNA_FIELDS:
            valid = isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= maximum
        else:
            valid = _is_number(value) and minimum <= value <= maximum
        if not valid:
            errors[name] = f"Must be between {minimum:g} and {maximum:g}."
    if (
        "csc2_el_min_deg" not in errors and "csc2_el_max_deg" not in errors
        and settings.csc2_el_min_deg >= settings.csc2_el_max_deg
    ):
        errors["csc2_el_min_deg"] = "The lower elevation limit must be below the upper limit."
    if not _is_number(settings.az_deg):
        errors["az_deg"] = "Azimuth must be a number."
    if settings.target_ref != TARGET_SUT and target_marker_id(settings.target_ref) is None:
        errors["target_ref"] = "Target must be the SUT or a platform."
    if settings.frequency_mhz is not None:
        minimum, maximum = RF_FIELD_RANGES["frequency_mhz"]
        if not (_is_number(settings.frequency_mhz) and minimum <= settings.frequency_mhz <= maximum):
            errors["frequency_mhz"] = f"Frequency must be between {minimum:g} and {maximum:g} MHz."
    if settings.sector_facing_deg is not None and not _is_number(settings.sector_facing_deg):
        errors["sector_facing_deg"] = "Facing must be a number."
    if settings.sector_width_deg is not None and not (
        _is_number(settings.sector_width_deg) and 0 < settings.sector_width_deg <= 360
    ):
        errors["sector_width_deg"] = "Sector width must be above 0° and at most 360°."
    if settings.model == MODEL_FILE and not isinstance(settings.pattern, dict):
        errors["pattern"] = "Import a pattern file first."
    return errors


def sector_antenna(facing_deg: float | None, sector_width_deg: float | None) -> AntennaSettings:
    """The legacy antenna every C1 radar migrates to: MODEL_SECTOR with the
    radar's old facing and sector width (None = all-round). It gives
    exactly the C1 numbers (spec section 1.4)."""
    return AntennaSettings(model=MODEL_SECTOR, sector_facing_deg=facing_deg, sector_width_deg=sector_width_deg)


def antenna_sector(antenna: AntennaSettings | None) -> tuple[float, float] | None:
    """(facing, width) of a sector antenna narrower than all-round, or
    None: not a sector antenna, no antenna, or all-round. The sector gate,
    the platform RWR's receiver sector and the legacy map wedge read it."""
    if antenna is None or antenna.model != MODEL_SECTOR:
        return None
    if antenna.sector_facing_deg is None or antenna.sector_width_deg is None:
        return None
    return antenna.sector_facing_deg, antenna.sector_width_deg

DEFAULT_ANTENNA_FREQUENCY_MHZ = 9500.0


def default_antenna() -> AntennaSettings:
    """Insert Default's antenna (spec 3.4): a 1.0 m parabolic dish at 60%
    efficiency, fixed at azimuth 0 / elevation 0, evaluated at 9500 MHz
    when it is not linked to a radar with its own frequency."""
    return AntennaSettings(
        model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0, efficiency=0.6, scan=SCAN_FIXED,
        az_deg=0.0, el_deg=0.0, frequency_mhz=DEFAULT_ANTENNA_FREQUENCY_MHZ,
    )


def _strictly_increasing(values, minimum: float, maximum: float, maximum_inclusive: bool) -> bool:
    """True for a non-empty list of finite numbers, each larger than the
    one before, all within [minimum, maximum] (or [minimum, maximum) when
    maximum_inclusive is False)."""
    if not isinstance(values, list) or not values or not all(_is_number(v) for v in values):
        return False
    if any(b <= a for a, b in zip(values, values[1:])):
        return False
    return values[0] >= minimum and (values[-1] <= maximum if maximum_inclusive else values[-1] < maximum)


MAX_PATTERN_POINTS = 100_000


def pattern_dict_errors(pattern: dict) -> list[str]:
    """Every structural problem in a stored pattern table (the dict
    fgcore.antennas.pattern_files produces and AntennaSettings.pattern
    keeps), so a hand-edited scenario or library file can't put a broken
    table into the gain maths. MSI: peak_dbi between -10 and 60, and
    "horizontal"/"vertical" lists of 360 finite attenuations of 0 or more.
    CSV: peak_dbi between -10 and 60; "az" strictly increasing within
    [-180, 180); "el" None or strictly increasing within [-90, 90];
    "gain" one finite number per azimuth (el None) or one list of one
    number per elevation per azimuth; at most MAX_PATTERN_POINTS values."""
    if not isinstance(pattern, dict) or pattern.get("format") not in ("msi", "csv"):
        return ["pattern: format must be 'msi' or 'csv'"]
    errors = []
    peak = pattern.get("peak_dbi")
    if not (_is_number(peak) and -10.0 <= peak <= 60.0):
        errors.append("pattern: 'peak_dbi' must be between -10 and 60 dBi")
    if pattern["format"] == "msi":
        for cut in ("horizontal", "vertical"):
            values = pattern.get(cut)
            if not (isinstance(values, list) and len(values) == 360 and all(_is_number(v) and v >= 0 for v in values)):
                errors.append(f"pattern: '{cut}' must be 360 attenuations of 0 dB or more")
        return errors
    az, el, gain = pattern.get("az"), pattern.get("el"), pattern.get("gain")
    if not _strictly_increasing(az, -180.0, 180.0, maximum_inclusive=False):
        return errors + ["pattern: 'az' must be increasing azimuths from -180 to below 180"]
    if el is not None and not _strictly_increasing(el, -90.0, 90.0, maximum_inclusive=True):
        return errors + ["pattern: 'el' must be null or increasing elevations from -90 to 90"]
    points = len(az) * (len(el) if el is not None else 1)
    if points > MAX_PATTERN_POINTS:
        errors.append(f"pattern: more than {MAX_PATTERN_POINTS} points")
    if el is None:
        shape_ok = isinstance(gain, list) and len(gain) == len(az) and all(_is_number(g) for g in gain)
    else:
        shape_ok = isinstance(gain, list) and len(gain) == len(az) and all(
            isinstance(row, list) and len(row) == len(el) and all(_is_number(g) for g in row) for row in gain
        )
    if not shape_ok:
        errors.append("pattern: 'gain' must hold one finite number per azimuth (and per elevation)")
    return errors


def antenna_to_dict(antenna: AntennaSettings) -> dict:
    """Every AntennaSettings field as plain JSON; the pattern table is
    deep-copied so the dict and the settings never share lists."""
    data = dict(vars(antenna))
    data["pattern"] = copy.deepcopy(antenna.pattern)
    return data


def antenna_from_dict(data: dict) -> AntennaSettings:
    """The inverse of antenna_to_dict. Unknown keys are ignored, missing
    keys take AntennaSettings' defaults, the pattern is deep-copied. Call
    validate_attachment_dict (or antenna_field_errors) first."""
    known = AntennaSettings.__dataclass_fields__
    return AntennaSettings(**{
        key: (copy.deepcopy(value) if key == "pattern" else value) for key, value in data.items() if key in known
    })


def _antenna_dict_type_errors(data: object, prefix: str) -> list[str]:
    """JSON type problems in one antenna dict, checked before any
    AntennaSettings is built so a string where a number belongs is
    reported instead of crashing the range checks. Each known key's
    expected JSON type follows its AntennaSettings default: bool fields
    true/false, int fields whole numbers, float fields numbers, str fields
    text; peak_gain_dbi, sector_facing_deg, sector_width_deg and
    frequency_mhz may also be null; pattern is null or an object that
    passes pattern_dict_errors."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors = []
    known = AntennaSettings.__dataclass_fields__
    nullable_numbers = ("peak_gain_dbi", "sector_facing_deg", "sector_width_deg", "frequency_mhz")
    for key, value in data.items():
        if key not in known:
            continue
        default = known[key].default
        if key == "pattern":
            if value is not None and not isinstance(value, dict):
                errors.append(f"{prefix}: 'pattern' must be an object or null")
            elif value is not None:
                errors.extend(f"{prefix}: {message}" for message in pattern_dict_errors(value))
        elif key in nullable_numbers:
            if value is not None and not _is_number(value):
                errors.append(f"{prefix}: '{key}' must be numeric or null")
        elif isinstance(default, bool):
            if not isinstance(value, bool):
                errors.append(f"{prefix}: '{key}' must be true or false")
        elif isinstance(default, int):
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"{prefix}: '{key}' must be a whole number")
        elif isinstance(default, float):
            if not _is_number(value):
                errors.append(f"{prefix}: '{key}' must be numeric")
        elif isinstance(default, str) and not isinstance(value, str):
            errors.append(f"{prefix}: '{key}' must be text")
    return errors
```

- [ ] **Step 5: Change `AttachmentType`, `RadarSettings` and `Attachment`**

```python
class AttachmentType(Enum):
    RADAR = "radar"
    SENSOR = "sensor"
    ANTENNA = "antenna"

    @property
    def display_name(self) -> str:
        """The type's name in the GUI and the base of new names ("Radar 1")."""
        return {AttachmentType.RADAR: "Radar", AttachmentType.SENSOR: "Sensor",
                AttachmentType.ANTENNA: "Antenna"}[self]


@dataclass
class RadarSettings:
    """A monostatic search/track radar. preset_id is a RADAR_PRESETS key
    (it supplies Pfa and the abstract reference-range model). rf is None
    (abstract model) or a dict with all 8 RF_FIELD_NAMES keys (dBm link
    budget). Exactly one of antenna and antenna_link is set: antenna is
    the radar's own embedded antenna (by default an all-round legacy
    sector, which behaves exactly like a C1 radar with no facing);
    antenna_link is the name of an ANTENNA attachment on the same owner
    that this radar uses instead (resolve_antenna finds it)."""
    preset_id: str
    rf: dict | None = None
    antenna: AntennaSettings | None = field(default_factory=lambda: sector_antenna(None, None))
    antenna_link: str | None = None
```

In `Attachment`, update the docstring ("One attached Radar, Sensor or Antenna. radar is set exactly when type is RADAR, sensor exactly when SENSOR, antenna exactly when ANTENNA. An Antenna detects nothing itself; its enabled flag has no effect on detection.") and add the field after `sensor`:

```python
    antenna: AntennaSettings | None = None
```

- [ ] **Step 6: Dicts, validation, legacy conversion, defaults, `resolve_antenna`**

Replace `attachment_to_dict` and `attachment_from_dict`:

```python
def attachment_to_dict(attachment: Attachment) -> dict:
    """Plain-JSON form: type, name, enabled, and one of "radar" (preset_id,
    rf, antenna - the embedded antenna's dict or None - and antenna_link),
    "sensor" (every SensorSettings field) or "antenna" (every
    AntennaSettings field). id and owner_marker_id are left out (they
    belong to the database, not to the file)."""
    data = {"type": attachment.type.value, "name": attachment.name, "enabled": attachment.enabled}
    if attachment.type is AttachmentType.RADAR:
        radar = attachment.radar
        data["radar"] = {
            "preset_id": radar.preset_id, "rf": dict(radar.rf) if radar.rf is not None else None,
            "antenna": antenna_to_dict(radar.antenna) if radar.antenna is not None else None,
            "antenna_link": radar.antenna_link,
        }
    elif attachment.type is AttachmentType.ANTENNA:
        data["antenna"] = antenna_to_dict(attachment.antenna)
    else:
        data["sensor"] = dict(vars(attachment.sensor))
    return data


def attachment_from_dict(data: dict) -> Attachment:
    """The inverse of attachment_to_dict, and the single place old radar
    dicts migrate (plan ruling 1): a radar dict with no "antenna" object
    and no "antenna_link" is a C1 radar (database row, version 1/2
    scenario entry, older library file), and gets an embedded sector
    antenna from its "facing_deg"/"sector_width_deg" (absent = all-round),
    which reproduces its C1 behaviour exactly. Call
    validate_attachment_dict first: this assumes the dict is valid.
    Missing optional settings keys take the dataclasses' defaults."""
    kind = AttachmentType(data["type"])
    if kind is AttachmentType.RADAR:
        radar_data = data["radar"]
        rf = radar_data.get("rf")
        antenna_data = radar_data.get("antenna")
        link = radar_data.get("antenna_link")
        if antenna_data is not None:
            antenna = antenna_from_dict(antenna_data)
        elif link:
            antenna = None
        else:
            antenna = sector_antenna(radar_data.get("facing_deg"), radar_data.get("sector_width_deg"))
        return Attachment(
            type=kind, name=data["name"], enabled=data["enabled"],
            radar=RadarSettings(
                preset_id=radar_data["preset_id"], rf=dict(rf) if rf is not None else None,
                antenna=antenna, antenna_link=link if antenna is None else None,
            ),
        )
    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          antenna=antenna_from_dict(data["antenna"]))
    known = SensorSettings.__dataclass_fields__
    return Attachment(
        type=kind, name=data["name"], enabled=data["enabled"],
        sensor=SensorSettings(**{key: value for key, value in data["sensor"].items() if key in known}),
    )
```

In `radar_field_errors`, update the docstring's last sentence to "exactly one of antenna and antenna_link; an embedded antenna passes antenna_field_errors, and a physical-size one needs a frequency (real RF values or its own frequency_mhz, plan ruling 11); a link is a non-empty name". Replace the two facing/sector checks at its end with:

```python
    if (settings.antenna is None) == (settings.antenna_link is None):
        errors["antenna"] = "A radar needs either its own antenna or a link to one antenna, not both."
    elif settings.antenna is not None:
        errors.update(antenna_field_errors(settings.antenna))
        antenna = settings.antenna
        if (
            antenna.model in PHYSICAL_SIZE_MODELS and antenna.size_mode == SIZE_PHYSICAL
            and rf is None and antenna.frequency_mhz is None
        ):
            errors["antenna"] = ("A physical antenna size needs a frequency: turn on real RF values "
                                 "or give the antenna its own frequency.")
    elif not isinstance(settings.antenna_link, str) or not settings.antenna_link.strip():
        errors["antenna_link"] = "The linked antenna's name is empty."
```

In `validate_attachment_dict`:
- Update the docstring to mention the antenna type.
- Change the type check to accept all three: `if type_value not in (AttachmentType.RADAR.value, AttachmentType.SENSOR.value, AttachmentType.ANTENNA.value):`.
- In the radar branch, after the existing `rf` check and before `if errors: return errors`, add:

```python
        antenna_data = radar.get("antenna")
        link = radar.get("antenna_link")
        if antenna_data is not None:
            errors.extend(_antenna_dict_type_errors(antenna_data, f"{prefix}.radar.antenna"))
        if link is not None and not isinstance(link, str):
            errors.append(f"{prefix}.radar: 'antenna_link' must be text or null")
```

and replace the `settings = RadarSettings(...)` line with:

```python
        if antenna_data is not None:
            antenna, antenna_link = antenna_from_dict(antenna_data), None
        elif link:
            antenna, antenna_link = None, link
        else:
            antenna, antenna_link = sector_antenna(radar.get("facing_deg"), radar.get("sector_width_deg")), None
        settings = RadarSettings(radar["preset_id"], rf, antenna, antenna_link)
```

(The existing loop that checks `facing_deg`/`sector_width_deg` are numeric stays: it now covers C1-form dicts only.)

Then, before the sensor branch (`sensor = data.get("sensor")`), add the antenna branch:

```python
    if type_value == AttachmentType.ANTENNA.value:
        antenna_data = data.get("antenna")
        if not isinstance(antenna_data, dict):
            return errors + [f"{prefix}: missing 'antenna' object"]
        errors.extend(_antenna_dict_type_errors(antenna_data, f"{prefix}.antenna"))
        if errors:
            return errors
        errors.extend(f"{prefix}.antenna: {message}"
                      for message in antenna_field_errors(antenna_from_dict(antenna_data)).values())
        return errors
```

In `legacy_attachments`, build the radar as `RadarSettings(radar_preset_id, dict(rf) if rf is not None else None, sector_antenna(facing_deg, sector_width_deg))`.

In `default_attachment`, add the antenna case before the sensor return, and mention it in the docstring ("or an antenna holding default_antenna()"):

```python
    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=name, antenna=default_antenna())
```

Add after `default_attachment`:

```python
def resolve_antenna(radar: Attachment, owner_attachments) -> AntennaSettings | None:
    """The antenna a radar uses: its embedded antenna, or the settings of
    the ANTENNA attachment on the same owner whose name is the radar's
    antenna_link. None when the link names no antenna there (plan ruling
    9: detection then treats the radar as all-round, C1's behaviour)."""
    settings = radar.radar
    if settings.antenna is not None:
        return settings.antenna
    for other in owner_attachments:
        if other.type is AttachmentType.ANTENNA and other.name == settings.antenna_link:
            return other.antenna
    return None
```

- [ ] **Step 7: Update every reader of the removed radar fields, and every two-way type branch**

`RadarSettings.facing_deg` and `.sector_width_deg` no longer exist. `MapMarker.facing_deg` (the platform's own heading) is a different field and stays. Find the reads with:

```bash
git grep -n "radar\.facing_deg\|radar\.sector_width_deg\|settings\.facing_deg\|settings\.sector_width_deg\|RadarSettings(" -- "fgcore/*.py"
```

and change each:

- `attachment_detection.radar_detects`: replace the facing/sector `if` block with

  ```python
      sector = antenna_sector(settings.antenna)
      if sector is not None:
          facing = _nose_relative(sector[0], observer)
          bearing = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
          if not bearing_within_sector(facing, sector[1], bearing):
              return AttachmentResult(False, 0.0, None, REASON_SECTOR)
  ```

- `attachment_detection.fov_wedge`:
  - Radar branch: `sector = antenna_sector(settings.antenna)`; `return None` when it is None or `sector[1] >= 360.0`, else `return _nose_relative(sector[0], observer), sector[1] / 2.0`.
  - Add `if attachment.type is AttachmentType.ANTENNA: return None` at the top.
  - Import `antenna_sector` from the model.
- `main_window._update_los_readings`, direction 3: `sector = antenna_sector(first_radar.radar.antenna) if first_radar is not None else None` (Task 6 replaces this with the resolved antenna).
- `RadarForm.settings()`: `return RadarSettings(preset_id, self.rf_params(), sector_antenna(facing, sector))`.
- `RadarForm.set_settings()`: read the sector as `sector = antenna_sector(settings.antenna) if settings is not None else None`, `all_round = sector is None`, with values `sector[0]` and `sector[1]`. Task 9 replaces the antenna part of RadarForm; until then a radar's antenna is always a sector.
- `emitter_form.py`: wherever it builds or reads a radar's facing/sector, go through `sector_antenna`/`antenna_sector`. Its own `facing_deg()`/`sector_width_deg()` accessors keep their return values.

Two-way branches: every `if <x>.type is AttachmentType.RADAR: ... else: <sensor code>` must become `if ... RADAR: ... elif <x>.type is AttachmentType.SENSOR: ...`, so an ANTENNA attachment is never treated as a sensor. Find them with `git grep -n "AttachmentType.RADAR" -- "fgcore/gui/*.py" "fgcore/gui/widgets/*.py" "fgcore/los/*.py"`.
- In the MainWindow tick (directions 1/2 and 4), `_coverage_wedges` and `emitters_panel`'s results tree, ANTENNA attachments are **skipped** (they detect nothing and have no results row).
- In `object_browser_panel` and the `AttachmentsPage` list, an ANTENNA row shows its name and the type text "Antenna". Opening its Properties does nothing until Task 9 wires it, so guard the open call with `if attachment.type is AttachmentType.ANTENNA: return`.
- In `insert_object_dialog`, nothing offers Antenna yet (Task 10).

- [ ] **Step 8: Run the test and the regression**

Run `python verify_antenna_model_c2t1.py`. Expected: `ALL_CHECKS_PASSED`.

Run the C1 scripts that cover the touched code. Copy each from SCRATCH, run it, then delete it:
- `verify_attachment_model_c1t1.py`
- `verify_attachment_detection_c1t2.py`
- `verify_attachment_storage_c1t3.py`
- `verify_scenario_v2_c1t5.py`
- `verify_attachment_forms_c1t7.py`
- `verify_attachment_properties_c1t8.py`
- `verify_browser_library_c1t9.py`
- `verify_workspace_smoke_t16.py`

Expected: each prints `ALL_CHECKS_PASSED`. If a C1 script constructs `RadarSettings(preset, rf, facing, sector)` positionally or reads `.facing_deg` on radar settings, update **that script's copy in SCRATCH** to the new form (`RadarSettings(preset, rf, sector_antenna(facing, sector))`, `antenna_sector(...)`), and list the scripts you changed in the report. Then run the regression comparison from Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 9: Commit**

```bash
git add fgcore/attachments/model.py fgcore/los/attachment_detection.py fgcore/gui/main_window.py fgcore/gui/widgets/attachment_forms.py fgcore/gui/widgets/emitter_form.py fgcore/gui/widgets/emitters_panel.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/widgets/insert_object_dialog.py
git commit -m "feat(attachments): Antenna settings and attachment type; radars carry an embedded or linked antenna; C1 radars convert to the legacy sector antenna

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Stage only the files you changed from that list.)

---

### Task 2: Antenna pattern formulas

**Files:**
- Create: `fgcore/antennas/__init__.py`
- Create: `fgcore/antennas/patterns.py`
- Test: `SCRATCH\verify_patterns_c2t2.py`

**Interfaces:**
- Consumes: Task 1's `AntennaSettings` and the `MODEL_*`/`SIZE_PHYSICAL` constants.
- Produces (`fgcore.antennas.patterns`):
  - `gain_dbi(s, boresight_az, boresight_el, target_az, target_el, frequency_mhz, steer_az_deg=0.0, steer_el_deg=0.0) -> float`
  - `peak_gain_dbi(s, frequency_mhz) -> float`
  - `beamwidths_deg(s, frequency_mhz) -> tuple[float, float]`
  - `first_sidelobe_db(s) -> float | None`
  - `grating_lobe_warning(s) -> str | None`
  - `off_boresight_deg(b_az, b_el, t_az, t_el) -> float`
  - `j1(x) -> float`
  - `wavelength_m(frequency_mhz) -> float`
  - `MAIN_LOBE_DB = -3.0`
  - `gain_dbi`/`peak_gain_dbi` raise `ValueError` for `MODEL_SECTOR`, and for a physical size with no frequency.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_patterns_c2t2.py` and copy it to the worktree root:

```python
"""C2 Task 2: antenna pattern formulas (spec section 2.1)."""
import math

from fgcore.attachments.model import (
    MODEL_COSINE, MODEL_CSC2, MODEL_DIPOLE, MODEL_FILE, MODEL_GAUSSIAN, MODEL_HELIX, MODEL_ISOTROPIC,
    MODEL_PARABOLIC, MODEL_PHASED_ARRAY, MODEL_RECTANGULAR, MODEL_SECTOR, SIZE_PHYSICAL, AntennaSettings,
)
from fgcore.antennas.patterns import (
    beamwidths_deg, first_sidelobe_db, gain_dbi, grating_lobe_warning, j1, off_boresight_deg, peak_gain_dbi,
    wavelength_m,
)

F = 9500.0


def rel(s, az, el, f=F, **kw):
    return gain_dbi(s, 0.0, 0.0, az, el, f, **kw) - peak_gain_dbi(s, f)


def first_sidelobe(s, step=0.002, limit=30.0):
    """Highest relative gain after the first null along azimuth."""
    prev = 0.0
    falling = True
    best = -999.0
    x = step
    while x < limit:
        g = rel(s, x, 0.0)
        if falling and g > prev:
            falling = False
        if not falling:
            best = max(best, g)
            if g < prev and best > -999:
                return best
        prev = g
        x += step
    return best


# J1 against tabulated values (Abramowitz and Stegun table 9.1).
for x, expected in [(0.5, 0.2422684577), (1.0, 0.4400505857), (2.0, 0.5767248078), (3.0, 0.3390589585),
                    (3.831705970, 0.0), (5.0, -0.3275791376), (10.0, 0.0434727462), (-1.0, -0.4400505857)]:
    assert abs(j1(x) - expected) < 1e-7, (x, j1(x), expected)

# Peak at boresight equals peak_gain_dbi, for every analytical model.
models = [
    AntennaSettings(model=MODEL_ISOTROPIC),
    AntennaSettings(model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=5.0),
    AntennaSettings(model=MODEL_PARABOLIC, beamwidth_az_deg=3.0),
    AntennaSettings(model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0),
    AntennaSettings(model=MODEL_RECTANGULAR, beamwidth_az_deg=3.0, beamwidth_el_deg=6.0),
    AntennaSettings(model=MODEL_COSINE, size_mode=SIZE_PHYSICAL, width_m=2.0, height_m=0.5),
    AntennaSettings(model=MODEL_PHASED_ARRAY),
    AntennaSettings(model=MODEL_HELIX),
]
for s in models:
    assert abs(gain_dbi(s, 30.0, 0.0, 30.0, 0.0, F) - peak_gain_dbi(s, F)) < 1e-9, s.model

# Peak gain formulas.
assert peak_gain_dbi(AntennaSettings(model=MODEL_ISOTROPIC), F) == 0.0
assert abs(peak_gain_dbi(AntennaSettings(model=MODEL_DIPOLE), F) - 2.15) < 0.01
g = AntennaSettings(model=MODEL_GAUSSIAN, beamwidth_az_deg=2.0, beamwidth_el_deg=4.0)
assert abs(peak_gain_dbi(g, F) - 10 * math.log10(26000 / 8.0)) < 1e-9
assert peak_gain_dbi(AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=33.0), F) == 33.0
dish = AntennaSettings(model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0, efficiency=0.6)
expected = 10 * math.log10(0.6 * (math.pi * 1.0 / wavelength_m(F)) ** 2)
assert abs(peak_gain_dbi(dish, F) - expected) < 1e-9
pa = AntennaSettings(model=MODEL_PHASED_ARRAY, array_n_az=16, array_n_el=16, array_spacing_wl=0.5, efficiency=0.6)
assert abs(peak_gain_dbi(pa, F) - 10 * math.log10(4 * math.pi * 256 * 0.25 * 0.6)) < 1e-9
hx = AntennaSettings(model=MODEL_HELIX, helix_turns=10, helix_circumference_wl=1.0, helix_spacing_wl=0.25)
assert abs(peak_gain_dbi(hx, F) - 10 * math.log10(37.5)) < 1e-9
assert abs(beamwidths_deg(hx, F)[0] - 52 / math.sqrt(2.5)) < 1e-9

# -3 dB at half the stated beamwidth (beamwidth mode, 3 degrees).
for model in (MODEL_GAUSSIAN, MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE):
    s = AntennaSettings(model=model, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0)
    assert abs(beamwidths_deg(s, F)[0] - 3.0) < 1e-9, model
    assert abs(rel(s, 1.5, 0.0) + 3.0) < 0.05, (model, rel(s, 1.5, 0.0))
    assert abs(rel(s, 0.0, 1.5) + 3.0) < 0.05, (model, rel(s, 0.0, 1.5))
hx_rel = gain_dbi(hx, 0, 0, beamwidths_deg(hx, F)[0] / 2, 0, F) - peak_gain_dbi(hx, F)
assert abs(hx_rel + 3.01) < 0.02, hx_rel

# First sidelobes.
for model, level in ((MODEL_PARABOLIC, -17.6), (MODEL_RECTANGULAR, -13.3), (MODEL_COSINE, -23.0)):
    s = AntennaSettings(model=model, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0, floor_db=60.0)
    measured = first_sidelobe(s)
    assert abs(measured - level) < 0.1, (model, measured)
    assert first_sidelobe_db(s) == level
# Cosine taper limit at X = pi/2 is finite and continuous.
c = AntennaSettings(model=MODEL_COSINE, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0, floor_db=80.0)
x_half = math.degrees(math.asin(0.5 / (68.1 / 3.0)))  # X = pi*L/lambda*sin = pi/2
around = [rel(c, x_half + d, 0.0) for d in (-1e-4, 0.0, 1e-4)]
assert all(math.isfinite(v) for v in around) and max(around) - min(around) < 0.01, around

# Floor far off axis and behind.
for s in models[1:]:
    assert abs(rel(s, 120.0, 0.0) + s.floor_db) < 1e-9, s.model
    assert rel(s, 60.0, 20.0) >= -s.floor_db - 1e-9

# Dipole: 2.15 dBi at the horizon, floor at the zenith.
d = AntennaSettings(model=MODEL_DIPOLE)
assert abs(gain_dbi(d, 0, 0, 123.0, 0.0, F) - 2.15) < 0.01
assert abs(gain_dbi(d, 0, 0, 0.0, 90.0, F) - (peak_gain_dbi(d, F) - d.floor_db)) < 1e-9

# Phased array: scan loss when steered, grating lobe at 1.0 wavelength.
pa = AntennaSettings(model=MODEL_PHASED_ARRAY, element_exponent=1.5)
steered = gain_dbi(pa, 0, 0, 45.0, 0.0, F, steer_az_deg=45.0)
assert abs(steered - peak_gain_dbi(pa, F) - 10 * math.log10(math.cos(math.radians(45)) ** 1.5)) < 1e-9
wide = AntennaSettings(model=MODEL_PHASED_ARRAY, array_spacing_wl=1.0, floor_db=80.0)
# Steered to +30 degrees with d = 1 wavelength, a grating lobe sits at sin = sin30 - 1 = -0.5 (-30 deg).
lobe = gain_dbi(wide, 0, 0, -30.0, 0.0, F, steer_az_deg=30.0) - peak_gain_dbi(wide, F)
assert lobe > -3.0, lobe
assert grating_lobe_warning(wide) is not None
assert grating_lobe_warning(AntennaSettings(model=MODEL_PHASED_ARRAY, array_spacing_wl=0.5)) is None

# csc2: 20 log10(sin el0 / sin el) between the limits, Gaussian below, floor above.
cs = AntennaSettings(model=MODEL_CSC2, beamwidth_az_deg=2.0, beamwidth_el_deg=4.0, csc2_el_min_deg=2.0,
                     csc2_el_max_deg=40.0, peak_gain_dbi=30.0)
for el in (2.0, 10.0, 30.0):
    expected = 30.0 + 20 * math.log10(math.sin(math.radians(2.0)) / math.sin(math.radians(el)))
    assert abs(gain_dbi(cs, 0, 2.0, 0.0, el, F) - expected) < 1e-9, el
assert abs(gain_dbi(cs, 0, 2.0, 0.0, 0.0, F) - (30 - 12.0412 * (2 / 4) ** 2)) < 1e-3
assert gain_dbi(cs, 0, 2.0, 0.0, 50.0, F) == 30.0 - cs.floor_db

# File patterns: MSI cuts and a CSV grid.
msi = {"format": "msi", "name": "t", "peak_dbi": 20.0,
       "horizontal": [min(a, 360 - a) * 0.5 for a in range(360)], "vertical": [0.0] * 360}
fs = AntennaSettings(model=MODEL_FILE, pattern=msi)
assert gain_dbi(fs, 0, 0, 0.0, 0.0, F) == 20.0
assert abs(gain_dbi(fs, 0, 0, 10.5, 0.0, F) - (20.0 - 5.25)) < 1e-9
assert abs(gain_dbi(fs, 0, 0, -10.0, 0.0, F) - 15.0) < 1e-9
msi_v = dict(msi, horizontal=[0.0] * 360, vertical=[3.0 if a == 10 else 0.0 for a in range(360)])
assert abs(gain_dbi(AntennaSettings(model=MODEL_FILE, pattern=msi_v), 0, 0, 0.0, -10.0, F) - 17.0) < 1e-9
csv = {"format": "csv", "name": "g", "peak_dbi": 10.0, "az": [-90.0, 0.0, 90.0], "el": [-10.0, 10.0],
       "gain": [[0.0, 0.0], [10.0, 6.0], [0.0, 0.0]]}
cf = AntennaSettings(model=MODEL_FILE, pattern=csv)
assert abs(gain_dbi(cf, 0, 0, 0.0, 0.0, F) - 8.0) < 1e-9
assert abs(gain_dbi(cf, 0, 0, 45.0, -10.0, F) - 5.0) < 1e-9
assert abs(gain_dbi(cf, 0, 0, 180.0, 0.0, F) - 0.0) < 1e-9
az_only = {"format": "csv", "name": "h", "peak_dbi": 5.0, "az": [0.0, 90.0], "el": None, "gain": [5.0, 1.0]}
assert abs(gain_dbi(AntennaSettings(model=MODEL_FILE, pattern=az_only), 0, 0, 45.0, 30.0, F) - 3.0) < 1e-9
assert abs(beamwidths_deg(fs, F)[0] - 12.0) < 0.06, beamwidths_deg(fs, F)

# Sector is not a pattern.
try:
    gain_dbi(AntennaSettings(model=MODEL_SECTOR), 0, 0, 0, 0, F)
    raise AssertionError("sector should raise")
except ValueError:
    pass
# Physical size without a frequency raises ValueError.
try:
    peak_gain_dbi(dish, None)
    raise AssertionError("physical size without frequency should raise")
except ValueError:
    pass
assert abs(off_boresight_deg(0, 0, 90, 0) - 90.0) < 1e-9
assert abs(off_boresight_deg(350, 0, 10, 0) - 20.0) < 1e-9
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_patterns_c2t2.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.antennas'`.

- [ ] **Step 3: Write the package**

`fgcore/antennas/__init__.py`:

```python
"""Antenna patterns, scanning beams and measured-pattern files (STK parity sub-project C2)."""
```

`fgcore/antennas/patterns.py`:

```python
"""Antenna gain patterns: the gain (dBi) an antenna has toward any
direction, its peak gain, beamwidths and first sidelobe. See
docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section
2.1. Every formula is a published textbook result (Balanis, Antenna
Theory; Skolnik, Introduction to Radar Systems; Stutzman and Thiele;
Kraus, Antennas); J1 is Abramowitz and Stegun 9.4.4 / 9.4.6. Plain
Python, no Qt, no SciPy.

Directions are compass azimuth and elevation in degrees. gain_dbi takes
the beam's boresight and the target's direction; models with a round
beam use the angle between the two (the dot product of their unit
vectors), "each axis" models use the azimuth and elevation offsets
separately and add their two patterns in dB. Every model returns at
least peak - floor_db, and anything more than 90 degrees behind an
aperture's boresight gets the floor (an aperture radiates forward)."""

import math

from fgcore.attachments.model import (
    MODEL_COSINE, MODEL_CSC2, MODEL_DIPOLE, MODEL_FILE, MODEL_GAUSSIAN, MODEL_HELIX, MODEL_ISOTROPIC,
    MODEL_PARABOLIC, MODEL_PHASED_ARRAY, MODEL_RECTANGULAR, MODEL_SECTOR, SIZE_PHYSICAL, AntennaSettings,
)

_C_M_PER_S = 299_792_458.0
# 10*log10(e) * 4*ln(2): a Gaussian beam's power falls by this many dB
# per (offset / beamwidth)^2, which puts -3.01 dB at half the beamwidth.
GAUSSIAN_DB_PER_UNIT = 10.0 * math.log10(math.e) * 4.0 * math.log(2.0)
# Gain of a practical antenna from its two beamwidths in degrees,
# G = 26000 / (az * el) (Stutzman and Thiele), used when no peak gain is given.
BEAMWIDTH_GAIN_CONSTANT = 26000.0
# -3 dB beamwidth in degrees = constant * wavelength / size.
PARABOLIC_BEAMWIDTH_CONSTANT = 58.9
RECTANGULAR_BEAMWIDTH_CONSTANT = 50.8
COSINE_BEAMWIDTH_CONSTANT = 68.1
# A cosine taper's aperture efficiency relative to a uniform aperture, 8 / pi^2.
COSINE_TAPER_EFFICIENCY = 8.0 / math.pi ** 2
DIPOLE_PEAK_LINEAR = 1.64
DIPOLE_ELEVATION_BEAMWIDTH_DEG = 78.0
DBD_TO_DBI = 2.15
FIRST_SIDELOBE_DB = {
    MODEL_PARABOLIC: -17.6, MODEL_RECTANGULAR: -13.3, MODEL_COSINE: -23.0, MODEL_PHASED_ARRAY: -13.3,
}
MAIN_LOBE_DB = -3.0


def wavelength_m(frequency_mhz: float) -> float:
    """Wavelength in metres of a carrier at frequency_mhz."""
    return _C_M_PER_S / (frequency_mhz * 1e6)


def j1(x: float) -> float:
    """Bessel function of the first kind, order 1. |x| <= 3: Abramowitz
    and Stegun 9.4.4, a polynomial in (x/3)^2 for J1(x)/x (error below
    1.3e-8). |x| > 3: 9.4.6, J1(x) = f1 * cos(theta1) / sqrt(x) with f1
    and theta1 polynomials in 3/x. J1 is odd, so negative x uses -J1(-x)."""
    if x < 0:
        return -j1(-x)
    if x <= 3.0:
        y = (x / 3.0) ** 2
        return x * (0.5 + y * (-0.56249985 + y * (0.21093573 + y * (-0.03954289 + y * (
            0.00443319 + y * (-0.00031761 + y * 0.00001109))))))
    y = 3.0 / x
    f1 = 0.79788456 + y * (0.00000156 + y * (0.01659667 + y * (0.00017105 + y * (
        -0.00249511 + y * (0.00113653 + y * -0.00020033)))))
    theta1 = x - 2.35619449 + y * (0.12499612 + y * (0.00005650 + y * (-0.00637879 + y * (
        0.00074348 + y * (0.00079824 + y * -0.00029166)))))
    return f1 * math.cos(theta1) / math.sqrt(x)


def _unit_vector(azimuth_deg: float, elevation_deg: float) -> tuple[float, float, float]:
    """East, north, up components of a direction."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)


def off_boresight_deg(boresight_az: float, boresight_el: float, target_az: float, target_el: float) -> float:
    """Angle in degrees between the boresight and the target direction,
    from the dot product of their unit vectors (clamped to [-1, 1])."""
    a = _unit_vector(boresight_az, boresight_el)
    b = _unit_vector(target_az, target_el)
    dot = max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
    return math.degrees(math.acos(dot))


def _offsets(boresight_az: float, boresight_el: float, target_az: float, target_el: float) -> tuple[float, float]:
    """(azimuth offset wrapped to [-180, 180), elevation offset) in degrees."""
    return ((target_az - boresight_az + 180.0) % 360.0) - 180.0, target_el - boresight_el


def _db(linear: float) -> float:
    """10*log10(linear), with -inf for 0 or less (the floor then applies)."""
    return 10.0 * math.log10(linear) if linear > 0.0 else -math.inf


def _sinc_squared(x: float) -> float:
    """(sin x / x)^2, 1 at x = 0."""
    return 1.0 if abs(x) < 1e-12 else (math.sin(x) / x) ** 2


def _cosine_taper_squared(x: float) -> float:
    """[cos x / (1 - (2x/pi)^2)]^2, the cosine-tapered aperture's power
    pattern normalised to 1 at x = 0. At x = +-pi/2 the bracket is 0/0;
    its limit there is pi/4."""
    denominator = 1.0 - (2.0 * x / math.pi) ** 2
    if abs(denominator) < 1e-9:
        return (math.pi / 4.0) ** 2
    return (math.cos(x) / denominator) ** 2


def _airy(u: float) -> float:
    """[2 J1(u) / u]^2, the uniform circular aperture's power pattern, 1 at u = 0."""
    return 1.0 if abs(u) < 1e-12 else (2.0 * j1(u) / u) ** 2


def _array_factor(n: int, spacing_wl: float, angle_deg: float, steer_deg: float) -> float:
    """[sin(N psi/2) / (N sin(psi/2))]^2 with psi = 2 pi d (sin angle -
    sin steer): the power array factor of N uniform elements spaced d
    wavelengths apart, steered to steer_deg. 1 wherever sin(psi/2) = 0
    (the main beam and any grating lobe)."""
    psi = 2.0 * math.pi * spacing_wl * (math.sin(math.radians(angle_deg)) - math.sin(math.radians(steer_deg)))
    denominator = n * math.sin(psi / 2.0)
    if abs(denominator) < 1e-12:
        return 1.0
    return (math.sin(n * psi / 2.0) / denominator) ** 2


def _size_over_wavelength(s: AntennaSettings, frequency_mhz: float | None) -> tuple[float, float]:
    """(azimuth-axis size, elevation-axis size) in wavelengths for the
    parabolic, rectangular and cosine models. Physical mode divides the
    diameter (parabolic, both axes) or width/height by the wavelength and
    needs frequency_mhz. Beamwidth mode inverts the model's beamwidth
    formula: size/wavelength = constant / beamwidth (parabolic: the
    azimuth beamwidth for both axes, the beam is round). Raises
    ValueError for a physical size with no frequency."""
    constant = {
        MODEL_PARABOLIC: PARABOLIC_BEAMWIDTH_CONSTANT, MODEL_RECTANGULAR: RECTANGULAR_BEAMWIDTH_CONSTANT,
        MODEL_COSINE: COSINE_BEAMWIDTH_CONSTANT,
    }[s.model]
    if s.size_mode == SIZE_PHYSICAL:
        if frequency_mhz is None:
            raise ValueError("A physical antenna size needs a frequency.")
        wl = wavelength_m(frequency_mhz)
        if s.model == MODEL_PARABOLIC:
            return s.diameter_m / wl, s.diameter_m / wl
        return s.width_m / wl, s.height_m / wl
    if s.model == MODEL_PARABOLIC:
        return constant / s.beamwidth_az_deg, constant / s.beamwidth_az_deg
    return constant / s.beamwidth_az_deg, constant / s.beamwidth_el_deg


def _helix_hpbw_deg(s: AntennaSettings) -> float:
    """Kraus's axial-mode helix half-power beamwidth, 52 / (C sqrt(N S))
    degrees, with circumference C and turn spacing S in wavelengths."""
    return 52.0 / (s.helix_circumference_wl * math.sqrt(s.helix_turns * s.helix_spacing_wl))


def peak_gain_dbi(s: AntennaSettings, frequency_mhz: float | None) -> float:
    """The antenna's gain at the peak of its beam, in dBi.
    Isotropic 0; dipole 10*log10(1.64) = 2.15. Gaussian and csc2: the
    entered peak_gain_dbi, else 10*log10(26000 / (az beamwidth * el
    beamwidth)). Parabolic: peak_gain_dbi if entered, else
    eta (pi D / lambda)^2. Rectangular: eta 4 pi (W/lambda)(H/lambda);
    cosine the same times 8/pi^2. Phased array: 4 pi N_az N_el d^2 eta.
    Helix: 15 N C^2 S. File: the table's peak. Sector: not defined here
    (the radar's own RF gain is used) - raises ValueError."""
    model = s.model
    if model == MODEL_ISOTROPIC:
        return 0.0
    if model == MODEL_DIPOLE:
        return _db(DIPOLE_PEAK_LINEAR)
    if model in (MODEL_GAUSSIAN, MODEL_CSC2):
        if s.peak_gain_dbi is not None:
            return s.peak_gain_dbi
        return _db(BEAMWIDTH_GAIN_CONSTANT / (s.beamwidth_az_deg * s.beamwidth_el_deg))
    if model in (MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE):
        if s.peak_gain_dbi is not None:
            return s.peak_gain_dbi
        size_az, size_el = _size_over_wavelength(s, frequency_mhz)
        if model == MODEL_PARABOLIC:
            return _db(s.efficiency * (math.pi * size_az) ** 2)
        taper = COSINE_TAPER_EFFICIENCY if model == MODEL_COSINE else 1.0
        return _db(taper * s.efficiency * 4.0 * math.pi * size_az * size_el)
    if model == MODEL_PHASED_ARRAY:
        return _db(4.0 * math.pi * s.array_n_az * s.array_n_el * s.array_spacing_wl ** 2 * s.efficiency)
    if model == MODEL_HELIX:
        return _db(15.0 * s.helix_turns * s.helix_circumference_wl ** 2 * s.helix_spacing_wl)
    if model == MODEL_FILE:
        return float(s.pattern["peak_dbi"])
    raise ValueError(f"No peak gain for antenna model {model!r}.")


def _file_gain_dbi(pattern: dict, d_az: float, d_el: float) -> float:
    """Gain in dBi from an imported table (fgcore.antennas.pattern_files'
    dict shape). MSI: peak - (A_h(d_az) + A_v(d_el)), each cut linearly
    interpolated with wrap-around at 360; a vertical-cut angle counts
    from the horizon downward, so elevation offset e is angle (-e) mod
    360. CSV: bilinear interpolation over the azimuth x elevation grid
    (azimuths wrap around the circle; an elevation outside the grid takes
    the nearest row); an azimuth-only CSV has no elevation dependence."""
    if pattern["format"] == "msi":
        return pattern["peak_dbi"] - (_interp_cut(pattern["horizontal"], d_az) + _interp_cut(pattern["vertical"], -d_el))
    az_values = pattern["az"]
    gains = pattern["gain"]
    i0, i1, fa = _wrap_bracket(az_values, d_az)
    if pattern.get("el") is None:
        return gains[i0] + (gains[i1] - gains[i0]) * fa
    j0, j1_, fe = _clamp_bracket(pattern["el"], d_el)
    low = gains[i0][j0] + (gains[i1][j0] - gains[i0][j0]) * fa
    high = gains[i0][j1_] + (gains[i1][j1_] - gains[i0][j1_]) * fa
    return low + (high - low) * fe


def _interp_cut(values: list[float], angle_deg: float) -> float:
    """Linear interpolation in a 360-entry cut indexed by whole degrees 0-359, wrapping at 360."""
    a = angle_deg % 360.0
    lower = int(math.floor(a)) % 360
    fraction = a - math.floor(a)
    return values[lower] + (values[(lower + 1) % 360] - values[lower]) * fraction


def _wrap_bracket(axis: list[float], angle_deg: float) -> tuple[int, int, float]:
    """Indices of the two azimuth grid values around angle_deg and the
    interpolation fraction. axis is sorted ascending within [-180, 180);
    the gap between its last and first value wraps through +-180."""
    a = ((angle_deg + 180.0) % 360.0) - 180.0
    n = len(axis)
    if n == 1:
        return 0, 0, 0.0
    for index in range(n - 1):
        if axis[index] <= a <= axis[index + 1]:
            span = axis[index + 1] - axis[index]
            return index, index + 1, (a - axis[index]) / span if span else 0.0
    span = axis[0] + 360.0 - axis[-1]
    offset = a - axis[-1] if a >= axis[-1] else a + 360.0 - axis[-1]
    return n - 1, 0, offset / span if span else 0.0


def _clamp_bracket(axis: list[float], value: float) -> tuple[int, int, float]:
    """Indices of the two grid values around value and the fraction; a
    value outside the axis takes the nearest end (fraction 0)."""
    if value <= axis[0]:
        return 0, 0, 0.0
    if value >= axis[-1]:
        return len(axis) - 1, len(axis) - 1, 0.0
    for index in range(len(axis) - 1):
        if axis[index] <= value <= axis[index + 1]:
            return index, index + 1, (value - axis[index]) / (axis[index + 1] - axis[index])
    return len(axis) - 1, len(axis) - 1, 0.0


def gain_dbi(
    s: AntennaSettings, boresight_az: float, boresight_el: float, target_az: float, target_el: float,
    frequency_mhz: float | None, steer_az_deg: float = 0.0, steer_el_deg: float = 0.0,
) -> float:
    """Gain in dBi toward (target_az, target_el) for an antenna whose beam
    (or array face) points at (boresight_az, boresight_el), at least
    peak - floor_db. steer_az_deg / steer_el_deg: a phased array's
    electronic steering off its face normal, already clamped by the
    caller; ignored by every other model. Dipole and csc2 read the
    target's absolute elevation (a vertical dipole's pattern depends only
    on elevation; a csc2 fan beam's elevation shape is fixed above the
    horizon), so their callers pass boresight_el 0 and csc2_el_min_deg
    respectively. MODEL_SECTOR is not a pattern (the radar's sector gate
    handles it) and raises ValueError."""
    model = s.model
    if model == MODEL_SECTOR:
        raise ValueError("A sector antenna has no pattern; use the sector gate.")
    peak = peak_gain_dbi(s, frequency_mhz)
    floor = peak - s.floor_db
    if model == MODEL_ISOTROPIC:
        return peak
    d_az, d_el = _offsets(boresight_az, boresight_el, target_az, target_el)
    theta = off_boresight_deg(boresight_az, boresight_el, target_az, target_el)
    if model == MODEL_DIPOLE:
        psi = math.radians(90.0 - target_el)
        if abs(math.sin(psi)) < 1e-9:
            return floor
        linear = DIPOLE_PEAK_LINEAR * (math.cos(math.pi / 2.0 * math.cos(psi)) / math.sin(psi)) ** 2
        return max(floor, _db(linear))
    if model == MODEL_FILE:
        return max(floor, _file_gain_dbi(s.pattern, d_az, d_el))
    if model == MODEL_CSC2:
        if abs(d_az) > 90.0:
            return floor
        rel = -GAUSSIAN_DB_PER_UNIT * (d_az / s.beamwidth_az_deg) ** 2
        el0, el_max = s.csc2_el_min_deg, s.csc2_el_max_deg
        if target_el < el0:
            rel += -GAUSSIAN_DB_PER_UNIT * ((target_el - el0) / s.beamwidth_el_deg) ** 2
        elif target_el <= el_max:
            rel += 20.0 * math.log10(math.sin(math.radians(el0)) / math.sin(math.radians(target_el)))
        else:
            return floor
        return max(floor, peak + rel)
    if model == MODEL_PHASED_ARRAY:
        if theta > 90.0:
            return floor
        rel = (
            _db(_array_factor(s.array_n_az, s.array_spacing_wl, d_az, steer_az_deg))
            + _db(_array_factor(s.array_n_el, s.array_spacing_wl, d_el, steer_el_deg))
            + _db(math.cos(math.radians(theta)) ** s.element_exponent)
        )
        return max(floor, peak + rel)
    if theta > 90.0:
        return floor
    if model == MODEL_GAUSSIAN:
        rel = -GAUSSIAN_DB_PER_UNIT * ((d_az / s.beamwidth_az_deg) ** 2 + (d_el / s.beamwidth_el_deg) ** 2)
        return max(floor, peak + rel)
    if model == MODEL_HELIX:
        q = math.log(0.5) / math.log(math.cos(math.radians(_helix_hpbw_deg(s) / 2.0)))
        return max(floor, peak + _db(math.cos(math.radians(theta)) ** q))
    size_az, size_el = _size_over_wavelength(s, frequency_mhz)
    if model == MODEL_PARABOLIC:
        return max(floor, peak + _db(_airy(math.pi * size_az * math.sin(math.radians(theta)))))
    shape = _cosine_taper_squared if model == MODEL_COSINE else _sinc_squared
    rel = (
        _db(shape(math.pi * size_az * math.sin(math.radians(d_az))))
        + _db(shape(math.pi * size_el * math.sin(math.radians(d_el))))
    )
    return max(floor, peak + rel)


def beamwidths_deg(s: AntennaSettings, frequency_mhz: float | None) -> tuple[float, float]:
    """(azimuth, elevation) -3 dB beamwidths in degrees. Isotropic
    (360, 360); dipole (360, 78); sector (its width or 360, 360);
    Gaussian and csc2 the entered values; parabolic, rectangular and
    cosine constant * wavelength / size; phased array 50.8 / (N d) per
    axis (the uniform-array broadside value); helix Kraus's HPBW both
    ways; file: measured from the table by stepping out from boresight in
    0.05 degree steps until the gain is 3 dB below peak."""
    model = s.model
    if model == MODEL_ISOTROPIC:
        return 360.0, 360.0
    if model == MODEL_DIPOLE:
        return 360.0, DIPOLE_ELEVATION_BEAMWIDTH_DEG
    if model == MODEL_SECTOR:
        return (s.sector_width_deg if s.sector_width_deg is not None else 360.0), 360.0
    if model in (MODEL_GAUSSIAN, MODEL_CSC2):
        return s.beamwidth_az_deg, s.beamwidth_el_deg
    if model in (MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE):
        constant = {
            MODEL_PARABOLIC: PARABOLIC_BEAMWIDTH_CONSTANT, MODEL_RECTANGULAR: RECTANGULAR_BEAMWIDTH_CONSTANT,
            MODEL_COSINE: COSINE_BEAMWIDTH_CONSTANT,
        }[model]
        size_az, size_el = _size_over_wavelength(s, frequency_mhz)
        return constant / size_az, constant / size_el
    if model == MODEL_PHASED_ARRAY:
        return (RECTANGULAR_BEAMWIDTH_CONSTANT / (s.array_n_az * s.array_spacing_wl),
                RECTANGULAR_BEAMWIDTH_CONSTANT / (s.array_n_el * s.array_spacing_wl))
    if model == MODEL_HELIX:
        return _helix_hpbw_deg(s), _helix_hpbw_deg(s)
    return _measured_width(s, frequency_mhz, axis_az=True), _measured_width(s, frequency_mhz, axis_az=False)


def _measured_width(s: AntennaSettings, frequency_mhz: float | None, axis_az: bool) -> float:
    """Full -3 dB width along one axis of a table pattern, stepping out
    0.05 degrees at a time on each side of boresight (up to 180)."""
    threshold = peak_gain_dbi(s, frequency_mhz) + MAIN_LOBE_DB
    total = 0.0
    for sign in (1.0, -1.0):
        offset = 0.0
        while offset < 180.0:
            step = offset + 0.05
            az, el = (sign * step, 0.0) if axis_az else (0.0, sign * step)
            if gain_dbi(s, 0.0, 0.0, az, el, frequency_mhz) < threshold:
                break
            offset = step
        total += offset
    return total


def first_sidelobe_db(s: AntennaSettings) -> float | None:
    """The first sidelobe level in dB below peak for the aperture models
    that have a fixed one (parabolic -17.6, rectangular -13.3, cosine
    -23.0, uniform phased array -13.3), else None."""
    return FIRST_SIDELOBE_DB.get(s.model)


def grating_lobe_warning(s: AntennaSettings) -> str | None:
    """A phased array grows grating lobes once its element spacing d (in
    wavelengths) exceeds 1 / (1 + |sin theta_s,max|), theta_s,max being
    the steering limit. Returns a warning sentence, or None."""
    if s.model != MODEL_PHASED_ARRAY:
        return None
    limit = 1.0 / (1.0 + abs(math.sin(math.radians(s.steer_limit_deg))))
    if s.array_spacing_wl > limit:
        return (f"Element spacing {s.array_spacing_wl:g} λ is above {limit:.2f} λ: grating lobes appear "
                f"when the beam is steered to ±{s.steer_limit_deg:g}°.")
    return None
```

- [ ] **Step 4: Run the test**

Run: `python verify_patterns_c2t2.py`
Expected: `ALL_CHECKS_PASSED`.

- [ ] **Step 5: Commit**

```bash
git add fgcore/antennas/__init__.py fgcore/antennas/patterns.py
git commit -m "feat(antennas): gain pattern formulas - isotropic, Gaussian, parabolic, rectangular, cosine-tapered, csc2, phased array, dipole, helix, file tables

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Per-sweep scanning

**Files:**
- Create: `fgcore/antennas/scan.py`
- Test: `SCRATCH\verify_scan_c2t3.py`

**Interfaces:**
- Consumes: Task 1's `AntennaSettings`, `SCAN_ROTATING`, `SCAN_SECTOR`.
- Produces (`fgcore.antennas.scan`):
  - `sector_scan_offset(s, t_s) -> float`
  - `beam_azimuth(s, t_s) -> float` (antenna frame)
  - `swept(s, t_prev_s, t_now_s, half_bw_deg, target_az_deg) -> bool`
  - `SweepTracker` with:
    - `.update(key, s, now_s, half_bw_deg, target_az_deg, hold_s, evaluate) -> tuple[object | None, float | None]`
    - `.prune_untouched()` (forgets every key not passed to `update` since the previous prune)
    - `.clear()`

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_scan_c2t3.py` and copy it to the worktree root:

```python
"""C2 Task 3: per-sweep scanning (spec section 2.3)."""
from fgcore.attachments.model import SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK, AntennaSettings
from fgcore.antennas.scan import SweepTracker, beam_azimuth, sector_scan_offset, swept

rot = AntennaSettings(scan=SCAN_ROTATING, az_deg=0.0, scan_period_s=10.0, scan_clockwise=True)
assert beam_azimuth(rot, 0.0) == 0.0
assert abs(beam_azimuth(rot, 2.5) - 90.0) < 1e-9
assert abs(beam_azimuth(rot, 12.5) - 90.0) < 1e-9
ccw = AntennaSettings(scan=SCAN_ROTATING, az_deg=0.0, scan_period_s=10.0, scan_clockwise=False)
assert abs(beam_azimuth(ccw, 2.5) - 270.0) < 1e-9

# Rotating: 1 s tick sweeps 36 degrees. Across the 0/360 wrap.
r2 = AntennaSettings(scan=SCAN_ROTATING, az_deg=340.0, scan_period_s=10.0)
assert swept(r2, 0.0, 1.0, 1.5, 5.0)          # 340 -> 16 passes 5
assert swept(r2, 0.0, 1.0, 1.5, 359.0)
assert not swept(r2, 0.0, 1.0, 1.5, 30.0)     # beyond 16 + 1.5
assert swept(r2, 0.0, 1.0, 1.5, 17.0)         # inside the widened edge
assert swept(r2, 0.0, 1.0, 1.5, 339.0)        # inside the widened start edge
assert not swept(r2, 0.0, 1.0, 1.5, 335.0)
# Counter-clockwise.
c2 = AntennaSettings(scan=SCAN_ROTATING, az_deg=10.0, scan_period_s=10.0, scan_clockwise=False)
assert swept(c2, 0.0, 1.0, 1.0, 350.0)        # 10 -> 334 passes 350
assert not swept(c2, 0.0, 1.0, 1.0, 20.0)
# A gap of a full period always paints; no time passing never paints.
assert swept(rot, 0.0, 10.0, 0.5, 200.0)
assert not swept(rot, 5.0, 5.0, 0.5, beam_azimuth(rot, 5.0))
assert not swept(rot, 6.0, 5.0, 0.5, 0.0)

# Sector scan: centre 90, width 60 (60..120), period 8 s (4 s each way).
sec = AntennaSettings(scan=SCAN_SECTOR, az_deg=90.0, scan_width_deg=60.0, scan_period_s=8.0)
assert abs(sector_scan_offset(sec, 0.0) + 30.0) < 1e-9
assert abs(sector_scan_offset(sec, 4.0) - 30.0) < 1e-9
assert abs(sector_scan_offset(sec, 2.0)) < 1e-9
assert abs(beam_azimuth(sec, 6.0) - 90.0) < 1e-9
assert swept(sec, 1.0, 2.0, 1.0, 82.0)        # offsets -15 .. 0
assert not swept(sec, 1.0, 2.0, 1.0, 100.0)
# A turning point inside the tick: 3.5 -> 4.5 s reaches +30 and turns back to +22.5.
assert swept(sec, 3.5, 4.5, 1.0, 120.0)
assert not swept(sec, 3.5, 4.5, 1.0, 100.0)   # offsets 22.5 .. 30, target +10 not swept
# Outside the scan width never paints, even with a long gap.
assert not swept(sec, 0.0, 100.0, 1.0, 200.0)
assert swept(sec, 0.0, 100.0, 1.0, 119.0)
# Fixed and track never sweep.
for mode in (SCAN_FIXED, SCAN_TRACK):
    assert not swept(AntennaSettings(scan=mode), 0.0, 100.0, 5.0, 0.0)

# SweepTracker: first tick paints a target inside the scan; holds; expires; frozen; backwards jump.
tracker = SweepTracker()
calls = []
def evaluate():
    calls.append(1)
    return f"result{len(calls)}"
key = ("det", 1, "sut")
held, age = tracker.update(key, rot, 100.0, 1.0, 270.0, 22.0, evaluate)
assert held == "result1" and age == 0.0
held, age = tracker.update(key, rot, 101.0, 1.0, 270.0, 22.0, evaluate)   # beam 0->36, target 270 not swept
assert held == "result1" and age == 1.0 and len(calls) == 1
held, age = tracker.update(key, rot, 101.0, 1.0, 270.0, 22.0, evaluate)   # frozen time
assert held == "result1" and len(calls) == 1
for t in range(102, 109):
    held, age = tracker.update(key, rot, float(t), 1.0, 270.0, 22.0, evaluate)
assert len(calls) == 2 and held == "result2"   # beam passed 270 between 106 and 108 s
# Hold expiry: a target outside a sector scan is never re-painted.
tracker2 = SweepTracker()
k2 = ("det", 2, "sut")
held, _ = tracker2.update(k2, sec, 0.0, 1.0, 90.0, 18.0, lambda: "in")
assert held == "in"
outside_hold = None
for t in range(1, 25):
    outside_hold = tracker2.update(k2, sec, float(t), 1.0, 200.0, 18.0, lambda: "never")
assert outside_hold == (None, None)
# Backwards jump resets and repaints at once.
held, age = tracker.update(key, rot, 5.0, 1.0, 270.0, 22.0, evaluate)
assert held == "result3" and age == 0.0
# prune_untouched keeps keys used since the last prune, then drops the rest.
tracker.prune_untouched()          # key was touched at t=5: kept
held, age = tracker.update(key, rot, 5.5, 1.0, 270.0, 22.0, evaluate)
assert held == "result3" and age == 0.5
tracker.prune_untouched()          # touched at 5.5: kept
tracker.prune_untouched()          # nothing touched since: dropped
held, _ = tracker.update(key, rot, 6.0, 1.0, 270.0, 22.0, evaluate)
assert held == "result4"           # forgotten, so the next tick is a first tick and paints
tracker.clear()
held, _ = tracker.update(key, rot, 6.5, 1.0, 270.0, 22.0, evaluate)
assert held == "result5"
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_scan_c2t3.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.antennas.scan'`.

- [ ] **Step 3: Write `fgcore/antennas/scan.py`**

```python
"""Scanning antenna beams, evaluated per sweep. See
docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section
2.3.

Every azimuth here is in the antenna's own frame: a compass bearing on a
ground or sea platform, nose-relative on an aircraft. The caller converts
a target's compass bearing into that frame (bearing - heading on an
aircraft) before asking whether the beam swept past it. Time is the
scenario's simulated clock in seconds (the clock spinning sensors use).

- beam_azimuth: where a rotating or sector-scanning beam points at t.
- swept: did the beam pass a bearing between two ticks?
- SweepTracker: per (radar, target) memory of the last tick and the last
  paint, so MainWindow can hold a sweep's result until the next sweep.
Plain Python, no Qt."""

import math
from dataclasses import dataclass

from fgcore.attachments.model import SCAN_ROTATING, SCAN_SECTOR, AntennaSettings


def sector_scan_offset(s: AntennaSettings, t_s: float) -> float:
    """A sector scan's offset from its centre at time t_s: a triangle wave
    from -w to +w and back once per scan_period_s, w = scan_width_deg / 2.
    With phase p = (t mod T) / T it is -w + 4wp for p <= 0.5 and 3w - 4wp
    after."""
    half = s.scan_width_deg / 2.0
    phase = (t_s % s.scan_period_s) / s.scan_period_s
    return -half + 4.0 * half * phase if phase <= 0.5 else 3.0 * half - 4.0 * half * phase


def beam_azimuth(s: AntennaSettings, t_s: float) -> float:
    """The beam's azimuth (antenna frame, 0-360) at time t_s. Rotating:
    az_deg + 360 t / T, minus for counter-clockwise. Sector scan: az_deg
    plus sector_scan_offset. Fixed and track: az_deg (a track beam's
    direction comes from its target, which the caller supplies)."""
    if s.scan == SCAN_ROTATING:
        sign = 1.0 if s.scan_clockwise else -1.0
        return (s.az_deg + sign * 360.0 * t_s / s.scan_period_s) % 360.0
    if s.scan == SCAN_SECTOR:
        return (s.az_deg + sector_scan_offset(s, t_s)) % 360.0
    return s.az_deg % 360.0


def _wrap180(angle_deg: float) -> float:
    """angle_deg wrapped into [-180, 180)."""
    return ((angle_deg + 180.0) % 360.0) - 180.0


def swept(s: AntennaSettings, t_prev_s: float, t_now_s: float, half_bw_deg: float, target_az_deg: float) -> bool:
    """True when the scanning beam passed target_az_deg (antenna frame)
    between t_prev_s and t_now_s, the swept arc widened by half_bw_deg on
    each side (half the azimuth -3 dB beamwidth). No time passed (or time
    ran backwards): False. Rotating: a gap of a full period or more always
    paints; otherwise the target's angular distance from the start
    azimuth, measured in the rotation direction, must fall inside
    [-half_bw, arc + half_bw]. Sector scan: the target must lie within
    the scan width plus half_bw of the centre; a gap of a full period or
    more then paints; otherwise the swept offsets are the minimum to
    maximum of the triangle wave over the interval - its two ends plus
    any turning point (every half period) inside it - widened by half_bw.
    Fixed and track pointing never sweep: False."""
    if t_now_s <= t_prev_s:
        return False
    period = s.scan_period_s
    if s.scan == SCAN_ROTATING:
        if t_now_s - t_prev_s >= period:
            return True
        start = beam_azimuth(s, t_prev_s)
        arc = 360.0 * (t_now_s - t_prev_s) / period
        distance = (target_az_deg - start) % 360.0 if s.scan_clockwise else (start - target_az_deg) % 360.0
        return distance <= arc + half_bw_deg or distance >= 360.0 - half_bw_deg
    if s.scan == SCAN_SECTOR:
        target_offset = _wrap180(target_az_deg - s.az_deg)
        if abs(target_offset) > s.scan_width_deg / 2.0 + half_bw_deg:
            return False
        if t_now_s - t_prev_s >= period:
            return True
        offsets = [sector_scan_offset(s, t_prev_s), sector_scan_offset(s, t_now_s)]
        half_period = period / 2.0
        turn = math.floor(t_prev_s / half_period) + 1
        while turn * half_period <= t_now_s:
            # Turning points: a whole period (even index) is the -w end, a half period the +w end.
            offsets.append(-s.scan_width_deg / 2.0 if turn % 2 == 0 else s.scan_width_deg / 2.0)
            turn += 1
        return min(offsets) - half_bw_deg <= target_offset <= max(offsets) + half_bw_deg
    return False


@dataclass
class _Track:
    last_t_s: float
    paint_t_s: float | None = None
    held: object = None


class SweepTracker:
    """Per-key memory for per-sweep evaluation. A key names one radar and
    one target (MainWindow uses tuples such as ("det", attachment id,
    target id)). update() is called once per line-of-sight tick per key:
    when the beam swept past the target since the key's previous tick it
    calls evaluate() and holds the result; it returns the held result and
    its age, or (None, None) when there is no paint younger than hold_s.
    The first tick for a key, and a tick whose time is earlier than the
    key's previous tick (a scenario reset), count as a gap of one full
    period, so a target inside the scan is painted at once. Frozen time
    (the same t again) sweeps nothing and keeps holding. Every key passed
    to update() since the last prune_untouched() call is remembered, so
    MainWindow can drop the memory of radars and targets that were not
    evaluated in a tick (deleted, switched off, out of the scenario) with
    one call at the end of the tick."""

    def __init__(self) -> None:
        self._tracks: dict[object, _Track] = {}
        self._touched: set = set()

    def update(
        self, key, s: AntennaSettings, now_s: float, half_bw_deg: float, target_az_deg: float, hold_s: float, evaluate,
    ) -> tuple[object | None, float | None]:
        self._touched.add(key)
        track = self._tracks.get(key)
        if track is None or now_s < track.last_t_s:
            track = _Track(last_t_s=now_s - s.scan_period_s)
            self._tracks[key] = track
        if swept(s, track.last_t_s, now_s, half_bw_deg, target_az_deg):
            track.held = evaluate()
            track.paint_t_s = now_s
        track.last_t_s = now_s
        if track.paint_t_s is None or now_s - track.paint_t_s > hold_s:
            return None, None
        return track.held, now_s - track.paint_t_s

    def prune_untouched(self) -> None:
        """Forgets every key that update() was not called with since the
        previous prune_untouched(), then starts a new round. A radar that
        comes back (switched on again) is then painted at once, like a
        first tick."""
        for key in [key for key in self._tracks if key not in self._touched]:
            del self._tracks[key]
        self._touched = set()

    def clear(self) -> None:
        """Forgets everything (a new scenario)."""
        self._tracks.clear()
        self._touched = set()
```

- [ ] **Step 4: Run the test**

Run: `python verify_scan_c2t3.py`
Expected: `ALL_CHECKS_PASSED`.

- [ ] **Step 5: Commit**

```bash
git add fgcore/antennas/scan.py
git commit -m "feat(antennas): per-sweep scanning - rotating and sector-scan beam position, swept-past test, SweepTracker hold

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Measured-pattern import (MSI Planet and CSV)

**Files:**
- Create: `fgcore/antennas/pattern_files.py`
- Test: `SCRATCH\verify_pattern_files_c2t4.py`

**Interfaces:**
- Consumes: Task 2's `gain_dbi` (the test only); Task 1's `pattern_dict_errors` (every dict these readers return must pass it).
- Produces (`fgcore.antennas.pattern_files`):
  - `read_msi(path) -> dict`
  - `read_csv(path) -> dict`
  - `PatternFileError`
  - `MAX_PATTERN_FILE_BYTES`, `MAX_PATTERN_POINTS`

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_pattern_files_c2t4.py` and copy it to the worktree root:

```python
"""C2 Task 4: MSI Planet and CSV pattern import (spec section 3.3)."""
import os
import tempfile

from fgcore.attachments.model import MODEL_FILE, AntennaSettings
from fgcore.antennas.pattern_files import PatternFileError, read_csv, read_msi
from fgcore.antennas.patterns import gain_dbi

TMP = tempfile.mkdtemp(prefix="fc_pattern_")


def write(name: str, text: str) -> str:
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="latin-1") as handle:
        handle.write(text)
    return path


def msi_text(gain_line="GAIN 15.85 dBd", h=None, v=None, extra=""):
    h = h if h is not None else [f"{a} {min(a, 360 - a) * 0.5:.2f}" for a in range(360)]
    v = v if v is not None else [f"{a} {3.0 if a == 10 else 0.0}" for a in range(360)]
    return "\n".join(["NAME Test Panel 65deg", "MAKE Acme", "FREQUENCY 9500", gain_line, "TILT ELECTRICAL", extra,
                      "HORIZONTAL 360", *h, "VERTICAL 360", *v]) + "\n"


def expect_error(func, path, fragment):
    try:
        func(path)
    except PatternFileError as error:
        assert fragment in str(error), (fragment, str(error))
        return
    raise AssertionError(f"no PatternFileError for {fragment!r}")


# A good MSI file: dBd gain gives peak + 2.15 dBi; cuts evaluate; vertical angle 10 is 10 degrees DOWN.
pattern = read_msi(write("good.msi", msi_text()))
assert pattern["format"] == "msi" and pattern["name"] == "Test Panel 65deg"
assert abs(pattern["peak_dbi"] - (15.85 + 2.15)) < 1e-9 and pattern["frequency_mhz"] == 9500.0
assert len(pattern["horizontal"]) == 360 and len(pattern["vertical"]) == 360
s = AntennaSettings(model=MODEL_FILE, pattern=pattern)
assert abs(gain_dbi(s, 0, 0, 0.0, 0.0, None) - 18.0) < 1e-9
assert abs(gain_dbi(s, 0, 0, 20.0, 0.0, None) - (18.0 - 10.0)) < 1e-9
assert abs(gain_dbi(s, 0, 0, 0.0, -10.0, None) - 15.0) < 1e-9   # 10 degrees below the horizon
assert abs(gain_dbi(s, 0, 0, 0.0, 10.0, None) - 18.0) < 1e-9    # 10 degrees above: vertical angle 350
assert abs(read_msi(write("dbi.msi", msi_text("GAIN 18 dBi")))["peak_dbi"] - 18.0) < 1e-9
assert abs(read_msi(write("plain.pln", msi_text("GAIN 10")))["peak_dbi"] - 12.15) < 1e-9

# MSI rejections, each naming its line.
expect_error(read_msi, write("nogain.msi", msi_text("NOTE no gain")), "no GAIN line")
expect_error(read_msi, write("short.msi", msi_text(h=[f"{a} 0" for a in range(359)])), "Line ")
expect_error(read_msi, write("dup.msi", msi_text(h=[f"{a if a != 5 else 4} 0" for a in range(360)])), "appears twice")
expect_error(read_msi, write("neg.msi", msi_text(h=[f"{a} {-1 if a == 7 else 0}" for a in range(360)])), "Line 15")
expect_error(read_msi, write("nan.msi", msi_text(h=[f"{a} {'nan' if a == 3 else 0}" for a in range(360)])), "finite")
expect_error(read_msi, write("text.msi", msi_text(h=[f"{a} {'x' if a == 3 else 0}" for a in range(360)])), "not a number")
expect_error(read_msi, write("frac.msi", msi_text(h=[f"{a + 0.5} 0" for a in range(360)])), "whole degree")
expect_error(read_msi, write("count.msi", msi_text().replace("HORIZONTAL 360", "HORIZONTAL 720")), "360")
expect_error(read_msi, write("novert.msi", msi_text().split("VERTICAL 360")[0]), "no VERTICAL")
expect_error(read_msi, write("big.msi", "GAIN 10\n" + "x" * (1024 * 1024 + 1)), "1 MiB")
expect_error(read_msi, os.path.join(TMP, "missing.msi"), "Can't read")

# CSV grid and azimuth-only.
grid = read_csv(write("grid.csv", "az_deg,el_deg,gain_dbi\n0,-10,4\n0,10,6\n90,-10,1\n90,10,2\n270,-10,0\n270,10,0\n"))
assert grid["az"] == [-90.0, 0.0, 90.0] and grid["el"] == [-10.0, 10.0] and grid["peak_dbi"] == 6.0
assert grid["gain"][1] == [4.0, 6.0]
g = AntennaSettings(model=MODEL_FILE, pattern=grid)
assert abs(gain_dbi(g, 0, 0, 0.0, 0.0, None) - 5.0) < 1e-9
az_only = read_csv(write("az.csv", "0,5\n180,-5\n"))
assert az_only["el"] is None and az_only["az"] == [-180.0, 0.0] and az_only["peak_dbi"] == 5.0
expect_error(read_csv, write("hole.csv", "az,el,g\n0,0,1\n0,10,1\n90,0,1\n"), "incomplete")
expect_error(read_csv, write("dupc.csv", "az,g\n0,1\n360,2\n"), "appears twice")
expect_error(read_csv, write("cols.csv", "az,el,g\n0,0,1\n5,1\n"), "Line 3")
expect_error(read_csv, write("range.csv", "az,el,g\n0,95,1\n"), "elevation")
expect_error(read_csv, write("azr.csv", "az,g\n400,1\n"), "azimuth")
expect_error(read_csv, write("inf.csv", "az,g\n0,inf\n"), "finite")
expect_error(read_csv, write("empty.csv", "az,g\n"), "no data rows")
expect_error(read_csv, write("many.csv", "az,g\n" + "0,0\n" * 100_001),
             "more than 100000")
expect_error(read_csv, write("peak.csv", "az,g\n0,75\n"), "between -10 and 60")
print("ALL_CHECKS_PASSED")
```

Also append this check before the final `print`, so the readers' output always passes the model's stored-table validation:

```python
from fgcore.attachments.model import pattern_dict_errors
assert pattern_dict_errors(pattern) == [] and pattern_dict_errors(grid) == [] and pattern_dict_errors(az_only) == []
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_pattern_files_c2t4.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.antennas.pattern_files'`.

- [ ] **Step 3: Write `fgcore/antennas/pattern_files.py`**

```python
"""Measured antenna patterns read from files, offline. See
docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section
3.3. Two formats:

- MSI Planet (.msi, .pln), the plain-text format antenna makers publish
  datasheet patterns in: "KEY value" header lines (GAIN is required, in
  dBd unless followed by "dBi"; NAME and FREQUENCY are optional), then a
  "HORIZONTAL 360" and a "VERTICAL 360" block of exactly 360
  "angle attenuation_dB" lines each (whole-degree angles 0-359, each
  once, attenuation at or above 0 dB below peak). Vertical angles count
  from the horizon downward (90 = straight down).
- CSV: a header line, then "az_deg,el_deg,gain_dbi" rows forming a
  complete regular grid, or "az_deg,gain_dbi" rows (azimuth only).
  Azimuth -180 to 360 (stored as -180 to 180), elevation -90 to 90.

Both readers return the dict that AntennaSettings.pattern stores and
fgcore.antennas.patterns evaluates, and raise only PatternFileError,
whose message names the failing line. Plain Python, no Qt."""

import math
import os

from fgcore.attachments.model import MAX_PATTERN_POINTS

MAX_PATTERN_FILE_BYTES = 1024 * 1024
DBD_TO_DBI = 2.15


class PatternFileError(Exception):
    """A pattern file that can't be used; the message says why and where."""


def _read_lines(path: str) -> list[str]:
    """The file's lines. Rejects a missing or unreadable file and one over
    MAX_PATTERN_FILE_BYTES. Latin-1 decoding accepts any byte, so a stray
    non-ASCII character in a NAME line can't stop the import."""
    try:
        size = os.path.getsize(path)
        if size > MAX_PATTERN_FILE_BYTES:
            raise PatternFileError(f"File is {size} bytes; the limit is {MAX_PATTERN_FILE_BYTES} bytes (1 MiB).")
        with open(path, "r", encoding="latin-1") as handle:
            return handle.read().splitlines()
    except OSError as error:
        raise PatternFileError(f"Can't read the file: {error}") from error


def _number(text: str, line_number: int, what: str) -> float:
    """text as a finite float, or PatternFileError naming the line."""
    try:
        value = float(text)
    except ValueError:
        raise PatternFileError(f"Line {line_number}: {what} {text!r} is not a number.") from None
    if not math.isfinite(value):
        raise PatternFileError(f"Line {line_number}: {what} must be a finite number.")
    return value


def read_msi(path: str) -> dict:
    """Reads an MSI Planet file into {"format": "msi", "name",
    "frequency_mhz" (None if absent), "peak_dbi", "horizontal",
    "vertical"}, each cut a list of 360 attenuations indexed by degree."""
    lines = _read_lines(path)
    header: dict[str, tuple[str, int]] = {}
    cuts: dict[str, list[float]] = {}
    index = 0
    while index < len(lines):
        line_number = index + 1
        parts = lines[index].split()
        index += 1
        if not parts:
            continue
        key = parts[0].upper()
        if key in ("HORIZONTAL", "VERTICAL"):
            if key in cuts:
                raise PatternFileError(f"Line {line_number}: a second {key} block.")
            if len(parts) < 2 or parts[1] != "360":
                raise PatternFileError(f"Line {line_number}: {key} must be followed by 360 (one value per degree).")
            values: list[float | None] = [None] * 360
            for _ in range(360):
                if index >= len(lines):
                    raise PatternFileError(f"Line {index}: the {key} block ends before 360 lines.")
                row_number = index + 1
                row = lines[index].split()
                index += 1
                if len(row) < 2:
                    raise PatternFileError(f"Line {row_number}: expected 'angle attenuation'.")
                angle = _number(row[0], row_number, "angle")
                if angle != int(angle) or not 0 <= angle <= 359:
                    raise PatternFileError(f"Line {row_number}: angle must be a whole degree from 0 to 359.")
                if values[int(angle)] is not None:
                    raise PatternFileError(f"Line {row_number}: angle {int(angle)} appears twice.")
                attenuation = _number(row[1], row_number, "attenuation")
                if attenuation < 0:
                    raise PatternFileError(f"Line {row_number}: attenuation must be 0 dB or more below the peak.")
                values[int(angle)] = attenuation
            cuts[key] = values
        else:
            header[key] = (" ".join(parts[1:]), line_number)
    if "GAIN" not in header:
        raise PatternFileError("The file has no GAIN line.")
    gain_text, gain_line = header["GAIN"]
    gain_parts = gain_text.split()
    if not gain_parts:
        raise PatternFileError(f"Line {gain_line}: GAIN has no value.")
    gain = _number(gain_parts[0], gain_line, "gain")
    is_dbi = len(gain_parts) > 1 and gain_parts[1].lower() == "dbi"
    peak_dbi = gain if is_dbi else gain + DBD_TO_DBI
    if not -10.0 <= peak_dbi <= 60.0:
        raise PatternFileError(f"Line {gain_line}: gain must give a peak between -10 and 60 dBi.")
    for key in ("HORIZONTAL", "VERTICAL"):
        if key not in cuts:
            raise PatternFileError(f"The file has no {key} 360 block.")
    frequency = None
    if "FREQUENCY" in header and header["FREQUENCY"][0].split():
        frequency_text, frequency_line = header["FREQUENCY"]
        frequency = _number(frequency_text.split()[0], frequency_line, "frequency")
    name = header["NAME"][0] if "NAME" in header and header["NAME"][0] else os.path.splitext(os.path.basename(path))[0]
    return {"format": "msi", "name": name, "frequency_mhz": frequency, "peak_dbi": peak_dbi,
            "horizontal": cuts["HORIZONTAL"], "vertical": cuts["VERTICAL"]}


def read_csv(path: str) -> dict:
    """Reads a CSV pattern into {"format": "csv", "name", "peak_dbi",
    "az", "el", "gain"}: az and el sorted ascending (el None for an
    azimuth-only file), gain[i][j] for az[i], el[j] (or gain[i])."""
    lines = _read_lines(path)
    rows: list[tuple[int, list[float]]] = []
    columns = None
    first_line = True
    for index, raw in enumerate(lines):
        line_number = index + 1
        text = raw.strip()
        if not text:
            continue
        cells = [cell.strip() for cell in text.split(",")]
        if first_line:
            # The first non-blank line may be a header ("az_deg,el_deg,gain_dbi"); skip it if any cell is text.
            first_line = False
            if _is_header(cells):
                continue
        if columns is None:
            columns = len(cells)
            if columns not in (2, 3):
                raise PatternFileError(f"Line {line_number}: expected 2 columns (az, gain) or 3 (az, el, gain).")
        elif len(cells) != columns:
            raise PatternFileError(f"Line {line_number}: expected {columns} columns like the first row.")
        values = [_number(cell, line_number, name) for cell, name in
                  zip(cells, ("azimuth", "elevation", "gain") if columns == 3 else ("azimuth", "gain"))]
        if not -180.0 <= values[0] <= 360.0:
            raise PatternFileError(f"Line {line_number}: azimuth must be between -180 and 360 degrees.")
        if columns == 3 and not -90.0 <= values[1] <= 90.0:
            raise PatternFileError(f"Line {line_number}: elevation must be between -90 and 90 degrees.")
        values[0] = ((values[0] + 180.0) % 360.0) - 180.0
        rows.append((line_number, values))
        if len(rows) > MAX_PATTERN_POINTS:
            raise PatternFileError(f"Line {line_number}: more than {MAX_PATTERN_POINTS} points.")
    if not rows:
        raise PatternFileError("The file has no data rows.")
    name = os.path.splitext(os.path.basename(path))[0]
    if columns == 2:
        by_az: dict[float, float] = {}
        for line_number, (az, gain) in rows:
            if az in by_az:
                raise PatternFileError(f"Line {line_number}: azimuth {az:g} appears twice.")
            by_az[az] = gain
        az_values = sorted(by_az)
        gains = [by_az[az] for az in az_values]
        return {"format": "csv", "name": name, "peak_dbi": _checked_peak(max(gains)), "az": az_values, "el": None,
                "gain": gains}
    grid: dict[tuple[float, float], float] = {}
    for line_number, (az, el, gain) in rows:
        if (az, el) in grid:
            raise PatternFileError(f"Line {line_number}: azimuth {az:g}, elevation {el:g} appears twice.")
        grid[(az, el)] = gain
    az_values = sorted({az for az, _el in grid})
    el_values = sorted({el for _az, el in grid})
    if len(grid) != len(az_values) * len(el_values):
        missing = next((az, el) for az in az_values for el in el_values if (az, el) not in grid)
        raise PatternFileError(
            f"The grid is incomplete: azimuth {missing[0]:g}, elevation {missing[1]:g} is missing "
            "(every azimuth needs a value at every elevation)."
        )
    gains = [[grid[(az, el)] for el in el_values] for az in az_values]
    return {"format": "csv", "name": name, "peak_dbi": _checked_peak(max(max(row) for row in gains)),
            "az": az_values, "el": el_values, "gain": gains}


def _checked_peak(peak_dbi: float) -> float:
    """The table's highest gain, which must lie between -10 and 60 dBi
    (the same limits as an entered peak gain)."""
    if not -10.0 <= peak_dbi <= 60.0:
        raise PatternFileError(f"The highest gain in the file is {peak_dbi:g} dBi; it must be between -10 and 60 dBi.")
    return peak_dbi


def _is_header(cells: list[str]) -> bool:
    """True when any cell is not a number (a header line such as "az_deg,gain_dbi")."""
    for cell in cells:
        try:
            float(cell)
        except ValueError:
            return True
    return False
```

- [ ] **Step 4: Run the test**

Run: `python verify_pattern_files_c2t4.py`
Expected: `ALL_CHECKS_PASSED`.

- [ ] **Step 5: Commit**

```bash
git add fgcore/antennas/pattern_files.py
git commit -m "feat(antennas): import measured patterns from MSI Planet and CSV files, offline, with line-numbered errors

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Antenna-aware detection, RWR, Performance figures and wedges

**Files:**
- Modify: `fgcore/los/attachment_detection.py`
- Test: `SCRATCH\verify_antenna_detection_c2t5.py`

**Interfaces:**
- Consumes:
  - Task 1: `AntennaSettings`, `MODEL_CSC2`, `MODEL_DIPOLE`, `MODEL_PHASED_ARRAY`, `MODEL_SECTOR`, `SCAN_ROTATING`, `SCAN_SECTOR`, `SCAN_TRACK`, `UNSTEERED_MODELS`, `antenna_sector`, `sector_antenna`.
  - Task 2: `gain_dbi`, `peak_gain_dbi`, `beamwidths_deg`, `MAIN_LOBE_DB`.
  - Task 3: `beam_azimuth`, `SweepTracker`.
- Produces (`fgcore.los.attachment_detection`):
  - `REASON_NOT_PAINTED = "not painted"`.
  - `BeamGain(gain_dbi, peak_dbi)` with `.rel_db` and `.main_lobe`.
  - `AttachmentResult` and `AttachmentReadout` gain `gain_rel_db`, `main_lobe` and `painted_age_s` (all default None).
  - Helpers: `is_pattern_antenna(a)`, `is_scanning(a)`, `antenna_frequency_mhz(radar_settings, antenna)`, `boresight_elevation(a)`, `antenna_boresight(a, observer, now_s, track_az_el)`, `beam_gain(a, f, boresight, t_az, t_el, track_az_el=None)`, `beam_direction(a, observer, now_s, track_az_el)`, `scan_coverage(a, observer)`.
  - `radar_result(radar, antenna, observer, target, target_key, target_rcs, reading, now_s, track_az_el, tracker) -> AttachmentResult`.
  - `rwr_result(receiver, transmitter, radar, antenna, elevation_grid, now_s, track_az_el, tracker, receiver_key, ground_reading=None, receiver_sector=None) -> bool`.
  - New optional parameters: `radar_detects(..., antenna=None, beam=None)`, `rwr_hears(..., antenna=None, rel_db=None)`, `range_at_pd(radar, rcs_m2, pd, antenna=None)`, `pd_at_range(radar, rcs_m2, range_km, antenna=None)`, `fov_wedge(attachment, observer, now_s, ref_az_el, antenna=None)`.
  - In every one of these, `antenna=None` means "the radar's embedded antenna", so C1 callers behave as before.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_antenna_detection_c2t5.py` and copy it to the worktree root:

```python
"""C2 Task 5: antenna-aware radar detection, RWR scaling, per-sweep results, Performance figures, map wedges."""
from fgcore.antennas.patterns import peak_gain_dbi
from fgcore.antennas.scan import SweepTracker
from fgcore.attachments.model import (
    MODEL_GAUSSIAN, MODEL_ISOTROPIC, MODEL_PHASED_ARRAY, SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK,
    AntennaSettings, Attachment, AttachmentType, RadarSettings, sector_antenna,
)
from fgcore.los.attachment_detection import (
    REASON_NO_TARGET, REASON_NOT_PAINTED, REASON_SECTOR, EndState, beam_direction, fov_wedge, pd_at_range,
    radar_detects, radar_result, range_at_pd, rwr_result, scan_coverage, target_az_el_range,
)
from fgcore.los.engine import AccessReading
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS

PRESET = "Fire-control radar"
RF = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 0.0}
RCS = next(iter(RCS_PRESETS.values()))
observer = EndState(13.0, 77.0, 30.0, None, False)
target = EndState(13.0, 77.3, 3000.0, 90.0, True)
t_az, t_el, t_range = target_az_el_range(observer, target)
reading = AccessReading(True, t_el, t_az, t_range, None, None)


def make_radar(antenna, rf=RF, rid=1):
    return Attachment(type=AttachmentType.RADAR, name="R", radar=RadarSettings(PRESET, rf, antenna), id=rid)


def gaussian(**kw):
    values = dict(model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0, scan=SCAN_FIXED,
                  az_deg=t_az, el_deg=t_el)
    values.update(kw)
    return AntennaSettings(**values)


tracker = SweepTracker()
# 1. Sector antennas take C1's path: a sector facing away gives "out of sector"; all-round matches radar_detects.
away = make_radar(sector_antenna((t_az + 180.0) % 360.0, 60.0))
assert radar_result(away, away.radar.antenna, observer, target, "sut", RCS, reading, 0.0, None, tracker).reason == REASON_SECTOR
round_radar = make_radar(sector_antenna(None, None))
legacy = radar_detects(round_radar, observer, target, RCS, reading)
assert radar_result(round_radar, None, observer, target, "sut", RCS, reading, 0.0, None, tracker) == legacy
assert legacy.gain_rel_db is None and legacy.painted_age_s is None

# 2. Real RF: a Gaussian beam on the target equals a sector radar whose RF gain is the beam's peak;
#    1.5 degrees off (half the 3 degree beamwidth) loses 2 x 3.01 dB of signal.
beam_on = gaussian()
peak = peak_gain_dbi(beam_on, RF["frequency_mhz"])
reference = radar_detects(make_radar(sector_antenna(None, None), dict(RF, antenna_gain_dbi=peak)),
                          observer, target, RCS, reading)
on_result = radar_result(make_radar(beam_on), beam_on, observer, target, "sut", RCS, reading, 0.0, None, tracker)
assert abs(on_result.signal_dbm - reference.signal_dbm) < 1e-9 and abs(on_result.pd - reference.pd) < 1e-12
assert on_result.gain_rel_db == 0.0 and on_result.main_lobe is True
off = gaussian(az_deg=t_az + 1.5)
off_result = radar_result(make_radar(off), off, observer, target, "sut", RCS, reading, 0.0, None, tracker)
assert abs((reference.signal_dbm - off_result.signal_dbm) - 2 * 3.0103) < 0.01, off_result.signal_dbm
assert abs(off_result.gain_rel_db + 3.0103) < 0.01 and off_result.main_lobe is False   # -3.01 is just outside -3 dB
near = gaussian(az_deg=t_az + 1.0)
assert radar_result(make_radar(near), near, observer, target, "sut", RCS, reading, 0.0, None, tracker).main_lobe is True

# 3. Abstract model: the beam peak reproduces the sector numbers; off the beam it is lower.
abstract_ref = radar_detects(make_radar(sector_antenna(None, None), None), observer, target, RCS, reading)
abstract_on = radar_result(make_radar(beam_on, None), beam_on, observer, target, "sut", RCS, reading, 0.0, None, tracker)
assert abs(abstract_on.pd - abstract_ref.pd) < 1e-12
far_off = gaussian(az_deg=t_az + 10.0)
abstract_off = radar_result(make_radar(far_off, None), far_off, observer, target, "sut", RCS, reading, 0.0, None, tracker)
assert abstract_off.pd < abstract_ref.pd and abstract_off.main_lobe is False

# 4. Per sweep: a rotating beam paints on its first tick, holds, and repaints when it comes round.
rotating = gaussian(scan=SCAN_ROTATING, az_deg=(t_az + 100.0) % 360.0, scan_period_s=10.0)
sweeper = make_radar(rotating, rid=7)
first = radar_result(sweeper, rotating, observer, target, "sut", RCS, reading, 100.0, None, tracker)
assert first.painted_age_s == 0.0 and first.pd > 0.0
held = radar_result(sweeper, rotating, observer, target, "sut", RCS, reading, 101.0, None, tracker)
assert held.painted_age_s == 1.0 and held.pd == first.pd
for t in range(102, 109):
    result = radar_result(sweeper, rotating, observer, target, "sut", RCS, reading, float(t), None, tracker)
assert result.painted_age_s == 0.0, result   # the beam came round to the target between 107 and 108 s
# A sector scan that never reaches the target reports "not painted" at once.
blind = gaussian(scan=SCAN_SECTOR, az_deg=(t_az + 180.0) % 360.0, scan_width_deg=60.0, scan_period_s=8.0)
not_painted = radar_result(make_radar(blind, rid=8), blind, observer, target, "sut", RCS, reading, 0.0, None, tracker)
assert not_painted.reason == REASON_NOT_PAINTED and not_painted.pd == 0.0

# 5. Track: no target this tick = "target not found"; with the target, the same as a beam fixed on it.
track = gaussian(scan=SCAN_TRACK)
assert radar_result(make_radar(track), track, observer, target, "sut", RCS, reading, 0.0, None, tracker).reason == REASON_NO_TARGET
tracked = radar_result(make_radar(track), track, observer, target, "sut", RCS, reading, 0.0, (t_az, t_el), tracker)
assert abs(tracked.pd - on_result.pd) < 1e-12

# 6. RWR, ground receiver: intercept range scales by 10^(rel/20).
transmitter = EndState(13.0, 77.3, 30.0, None, False)
receiver = EndState(13.0, 77.0, 30.0, None, False)
r_az, r_el, _ = target_az_el_range(transmitter, receiver)
r0 = RADAR_PRESETS[PRESET].intercept_range_km


def heard(antenna, range_km, now=0.0, rid=20, key="rx", track_ref=None, rx=receiver):
    ground = AccessReading(True, 0.0, 0.0, range_km, None, None)
    return rwr_result(rx, transmitter, make_radar(antenna, rid=rid), antenna, None, now, track_ref, tracker, key,
                      ground_reading=ground)


main = gaussian(az_deg=r_az, el_deg=r_el, floor_db=30.0)
assert heard(main, 0.99 * r0) and not heard(main, 1.01 * r0)
sidelobe = gaussian(az_deg=(r_az + 90.0) % 360.0, el_deg=r_el, floor_db=30.0)
assert heard(sidelobe, 0.99 * r0 / 31.623) and not heard(sidelobe, 1.01 * r0 / 31.623)
sector_tx = sector_antenna((r_az + 180.0) % 360.0, 10.0)
assert heard(sector_tx, 0.99 * r0), "a sector antenna leaves RWR exactly as C1 (sector-independent)"

# 7. RWR with a scanning beam: the first tick paints, so the receiver is heard at full range while held;
#    a receiver outside a sector scan hears only the sidelobes.
scanning = gaussian(scan=SCAN_SECTOR, az_deg=r_az, el_deg=r_el, scan_width_deg=40.0, scan_period_s=8.0, floor_db=30.0)
assert heard(scanning, 0.99 * r0, now=0.0, rid=21, key="rx2")
outside = EndState(13.3, 77.3, 30.0, None, False)   # due north of the transmitter, outside the 40 degree scan
assert not heard(scanning, 0.99 * r0, now=0.0, rid=22, key="rx3", rx=outside)

# 8. Performance figures use the pattern antenna's peak gain (real RF); abstract is unchanged.
pattern_radar = RadarSettings(PRESET, RF, beam_on)
peak_radar = RadarSettings(PRESET, dict(RF, antenna_gain_dbi=peak), sector_antenna(None, None))
assert abs(range_at_pd(pattern_radar, 5.0, 0.5, beam_on) - range_at_pd(peak_radar, 5.0, 0.5)) < 1e-9
assert abs(pd_at_range(pattern_radar, 5.0, 40.0, beam_on) - pd_at_range(peak_radar, 5.0, 40.0)) < 1e-12
assert range_at_pd(RadarSettings(PRESET, None, beam_on), 5.0, 0.5, beam_on) == range_at_pd(
    RadarSettings(PRESET, None, sector_antenna(None, None)), 5.0, 0.5)

# 9. Map: beam wedge, scan coverage, a tracking array's clamped beam.
assert fov_wedge(make_radar(gaussian(az_deg=90.0)), observer, 0.0, None, gaussian(az_deg=90.0)) == (90.0, 1.5)
assert fov_wedge(make_radar(sector_antenna(45.0, 90.0)), observer, 0.0, None) == (45.0, 45.0)
iso = AntennaSettings(model=MODEL_ISOTROPIC)
assert fov_wedge(make_radar(iso), observer, 0.0, None, iso) is None
assert fov_wedge(Attachment(type=AttachmentType.ANTENNA, name="A", antenna=iso), observer, 0.0, None) is None
assert scan_coverage(rotating, observer) == (0.0, 180.0)
assert scan_coverage(blind, observer) == ((t_az + 180.0) % 360.0, 30.0)
assert scan_coverage(beam_on, observer) is None
array = AntennaSettings(model=MODEL_PHASED_ARRAY, scan=SCAN_TRACK, az_deg=0.0, el_deg=0.0, steer_limit_deg=60.0)
assert beam_direction(array, observer, 0.0, (80.0, 0.0)) == (60.0, 0.0)
assert beam_direction(array, observer, 0.0, (30.0, 5.0)) == (30.0, 5.0)
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_antenna_detection_c2t5.py`
Expected: `ImportError: cannot import name 'REASON_NOT_PAINTED'`.

- [ ] **Step 3: Imports, result fields**

At the top of `fgcore/los/attachment_detection.py`:
- Change `from dataclasses import dataclass` to `from dataclasses import dataclass, replace`.
- Extend the model import with `MODEL_CSC2, MODEL_DIPOLE, MODEL_PHASED_ARRAY, MODEL_SECTOR, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK, UNSTEERED_MODELS, AntennaSettings, antenna_sector, sector_antenna`.
- Add:

```python
from fgcore.antennas.patterns import MAIN_LOBE_DB, beamwidths_deg, gain_dbi, peak_gain_dbi
from fgcore.antennas.scan import SweepTracker, beam_azimuth
```

Add to the module docstring's list: "- radar_result / rwr_result: the same two checks with the radar's resolved antenna - C1's sector path unchanged, or the gain pattern (fgcore.antennas), evaluated per sweep for a scanning beam (spec docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section 2)."

Add three fields, with defaults, at the end of `AttachmentResult`, and the same three at the end of `AttachmentReadout`. Extend both docstrings with: "gain_rel_db / main_lobe: a pattern antenna's gain toward the target relative to its peak, and whether that is within 3 dB (None for sensors and sector antennas); painted_age_s: seconds since a scanning beam last painted the target (None when not scanning)."

```python
    gain_rel_db: float | None = None
    main_lobe: bool | None = None
    painted_age_s: float | None = None
```

- [ ] **Step 4: Replace `radar_detects` and `rwr_hears`; add `_rf_with_antenna`**

Replace the whole `radar_detects` and `rwr_hears` functions with this block. Put `_rf_with_antenna` just above `range_at_pd`. (In `radar_detects`, the C1 sector path is the same code Task 1 left, now inside the `not is_pattern_antenna` branch.)

```python
def radar_detects(
    radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset, reading: AccessReading,
    antenna: AntennaSettings | None = None, beam: "BeamGain | None" = None,
) -> AttachmentResult:
    """Does this radar on the observer detect the target? antenna: the
    radar's resolved antenna (None = its embedded antenna). Gates in
    order: off (no result), unknown preset (no result), reading not
    visible (terrain, 0.0). Then:
    - a sector antenna (C1's path, numbers unchanged): target outside the
      sector gives 0.0; otherwise the target's RCS toward the observer
      (rcs_toward) feeds the dBm link budget with the RF antenna gain, or
      the abstract model.
    - a pattern antenna: beam is its gain toward the target (None = no
      direction this tick, e.g. a track target that isn't known: "target
      not found"). The dBm link budget uses beam.gain_dbi as the antenna
      gain (it transmits and receives through the same antenna); the
      abstract model, calibrated at the beam peak, takes the RCS times
      10^(2 rel_db / 10). No sector gate. The result carries gain_rel_db
      and main_lobe.
    Detected = Pd of at least 0.5."""
    if not radar.enabled:
        return AttachmentResult(False, None, None, REASON_OFF)
    settings = radar.radar
    preset = RADAR_PRESETS.get(settings.preset_id)
    if preset is None:
        return AttachmentResult(False, None, None, REASON_UNKNOWN)
    if not reading.visible:
        return AttachmentResult(False, 0.0, None, REASON_TERRAIN)
    if antenna is None:
        antenna = settings.antenna
    if not is_pattern_antenna(antenna):
        sector = antenna_sector(antenna)
        if sector is not None:
            facing = _nose_relative(sector[0], observer)
            bearing = initial_bearing_deg(observer.lat, observer.lon, target.lat, target.lon)
            if not bearing_within_sector(facing, sector[1], bearing):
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
    if beam is None:
        return AttachmentResult(False, None, None, REASON_NO_TARGET)
    rcs_m2 = rcs_toward(target_rcs, target, observer)
    signal_dbm = None
    if settings.rf is not None:
        rf = settings.rf
        pd, signal_dbm = compute_detection_probability_from_rf(
            reading.slant_range_km, rcs_m2, preset.pfa,
            rf["transmit_power_dbm"], beam.gain_dbi, rf["frequency_mhz"],
            rf["receiver_bandwidth_mhz"], rf["noise_figure_db"], rf["system_losses_db"],
        )
    else:
        pd = compute_detection_probability(
            reading.slant_range_km, rcs_m2 * 10 ** (2.0 * beam.rel_db / 10.0), _radar_k(settings.preset_id), preset.pfa,
        )
    detected = pd >= 0.5
    return AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD,
                            beam.rel_db, beam.main_lobe)


def rwr_hears(
    receiver: EndState, transmitter: EndState, radar: Attachment, elevation_grid,
    ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None,
    antenna: AntennaSettings | None = None, rel_db: float | None = None,
) -> bool:
    """Does the receiver's RWR hear this radiating radar on the
    transmitter? Off or unknown radars are silent. antenna: the radar's
    resolved antenna (None = its embedded antenna). A pattern antenna
    scales the preset's intercept range by 10^(rel_db / 20), rel_db being
    its gain toward the receiver relative to peak (None = no direction
    this tick: the floor, -floor_db, applies) - the one-way range scaling
    of spec 2.4; a sector antenna leaves it unchanged. An airborne
    receiver (or any call without ground_reading) then uses
    check_rwr_detection, the antenna-array model, with the receiver's
    heading (0 if unknown, as before) and that (scaled) preset. A ground
    or sea receiver uses the line-of-sight reading MainWindow already has
    from its Az-El mask: visible AND the transmitter inside
    receiver_sector (facing, width - None = all-round) AND within the
    (scaled) intercept range."""
    if not radar.enabled:
        return False
    preset = RADAR_PRESETS.get(radar.radar.preset_id)
    if preset is None:
        return False
    if antenna is None:
        antenna = radar.radar.antenna
    if is_pattern_antenna(antenna):
        effective_rel_db = rel_db if rel_db is not None else -antenna.floor_db
        preset = replace(preset, intercept_range_km=preset.intercept_range_km * 10 ** (effective_rel_db / 20.0))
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


def _rf_with_antenna(radar: RadarSettings, antenna: AntennaSettings | None) -> dict | None:
    """The radar's RF values for the Performance figures: unchanged for a
    sector antenna (or none), else a copy whose antenna_gain_dbi is the
    pattern antenna's peak gain at the radar's frequency (the beam on the
    target, spec 3.2)."""
    if radar.rf is None or not is_pattern_antenna(antenna):
        return radar.rf
    return dict(radar.rf, antenna_gain_dbi=peak_gain_dbi(antenna, radar.rf["frequency_mhz"]))
```

- [ ] **Step 5: Add the antenna helpers and the two wrappers**

Add this block after `rwr_hears`:

```python
REASON_NOT_PAINTED = "not painted"


@dataclass
class BeamGain:
    """An antenna's gain toward one direction and its peak gain, both dBi.
    rel_db (gain - peak) is what scales an abstract radar's RCS and an
    RWR's intercept range; main_lobe means within 3 dB of the peak."""
    gain_dbi: float
    peak_dbi: float

    @property
    def rel_db(self) -> float:
        return self.gain_dbi - self.peak_dbi

    @property
    def main_lobe(self) -> bool:
        return self.rel_db >= MAIN_LOBE_DB


def is_pattern_antenna(antenna: AntennaSettings | None) -> bool:
    """True for every antenna model except the legacy sector (and except
    no antenna at all): those go through the gain pattern, the sector and
    None go through C1's code path unchanged."""
    return antenna is not None and antenna.model != MODEL_SECTOR


def is_scanning(antenna: AntennaSettings | None) -> bool:
    """True for a pattern antenna that rotates or sector-scans (and can be
    steered at all - a dipole cannot), which is evaluated per sweep."""
    return (
        is_pattern_antenna(antenna) and antenna.scan in (SCAN_ROTATING, SCAN_SECTOR)
        and antenna.model not in UNSTEERED_MODELS
    )


def antenna_frequency_mhz(radar: RadarSettings | None, antenna: AntennaSettings) -> float | None:
    """The frequency an antenna is evaluated at (plan ruling 11): the
    radar's RF frequency when it has real RF values, else the antenna's
    own frequency_mhz (None when it has none)."""
    if radar is not None and radar.rf is not None:
        return radar.rf["frequency_mhz"]
    return antenna.frequency_mhz


def _frame_heading(observer: EndState) -> float:
    """The heading that turns antenna-frame azimuths into compass
    bearings: an aircraft's known heading, else 0 (ground and sea
    antennas are already in compass bearings)."""
    if observer.is_airborne and observer.heading_deg is not None:
        return observer.heading_deg
    return 0.0


def boresight_elevation(antenna: AntennaSettings) -> float:
    """The beam's elevation: csc2_el_min_deg for a cosecant-squared fan
    beam (its pattern starts there), 0 for a dipole (its pattern reads the
    target's absolute elevation), el_deg for everything else (plan ruling 5)."""
    if antenna.model == MODEL_CSC2:
        return antenna.csc2_el_min_deg
    if antenna.model == MODEL_DIPOLE:
        return 0.0
    return antenna.el_deg


def antenna_boresight(
    antenna: AntennaSettings, observer: EndState, now_s: float, track_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Where a pattern antenna's beam points - for a phased array, where
    its face points - as (compass azimuth, elevation) in degrees. Dipole:
    (0, 0). Track (any model but a phased array): the track target's
    azimuth and elevation (csc2 keeps its own elevation), or None when the
    target isn't known this tick. Everything else: beam_azimuth (fixed
    az_deg, a rotating or sector-scanning position at now_s, or a phased
    array's fixed face for track) turned into a compass bearing on an
    aircraft, at boresight_elevation."""
    if antenna.model == MODEL_DIPOLE:
        return 0.0, 0.0
    elevation = boresight_elevation(antenna)
    if antenna.scan == SCAN_TRACK and antenna.model != MODEL_PHASED_ARRAY:
        if track_az_el is None:
            return None
        return track_az_el[0], (elevation if antenna.model == MODEL_CSC2 else track_az_el[1])
    return _nose_relative(beam_azimuth(antenna, now_s), observer), elevation


def _steering(
    antenna: AntennaSettings, face: tuple[float, float], track_az_el: tuple[float, float] | None,
) -> tuple[float, float]:
    """A tracking phased array's electronic steering (plan ruling 3): the
    track target's azimuth and elevation offsets from the face normal,
    each clamped to +-steer_limit_deg. (0, 0) for every other antenna and
    for a tracking array whose target isn't known this tick."""
    if antenna.model != MODEL_PHASED_ARRAY or antenna.scan != SCAN_TRACK or track_az_el is None:
        return 0.0, 0.0
    limit = antenna.steer_limit_deg
    d_az = ((track_az_el[0] - face[0] + 180.0) % 360.0) - 180.0
    d_el = track_az_el[1] - face[1]
    return max(-limit, min(limit, d_az)), max(-limit, min(limit, d_el))


def beam_gain(
    antenna: AntennaSettings, frequency_mhz: float | None, boresight: tuple[float, float],
    target_az: float, target_el: float, track_az_el: tuple[float, float] | None = None,
) -> BeamGain:
    """The antenna's gain toward (target_az, target_el) with its beam (or
    face) at boresight, plus its peak, via fgcore.antennas.patterns. A
    tracking phased array is steered toward track_az_el first."""
    steer_az, steer_el = _steering(antenna, boresight, track_az_el)
    return BeamGain(
        gain_dbi(antenna, boresight[0], boresight[1], target_az, target_el, frequency_mhz, steer_az, steer_el),
        peak_gain_dbi(antenna, frequency_mhz),
    )


def beam_direction(
    antenna: AntennaSettings, observer: EndState, now_s: float, track_az_el: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Where the main beam actually points, for the map's wedge and sweep
    line: the boresight, plus the clamped electronic steering for a
    tracking phased array. None when a track target isn't known."""
    boresight = antenna_boresight(antenna, observer, now_s, track_az_el)
    if boresight is None:
        return None
    steer_az, steer_el = _steering(antenna, boresight, track_az_el)
    return (boresight[0] + steer_az) % 360.0, boresight[1] + steer_el


def scan_coverage(antenna: AntennaSettings, observer: EndState) -> tuple[float, float] | None:
    """The area a scanning antenna covers over a full scan, as (centre
    compass azimuth, half width): a rotating beam the full circle
    (0, 180), a sector scan its centre and half its width. None for an
    antenna that doesn't scan."""
    if not is_scanning(antenna):
        return None
    if antenna.scan == SCAN_ROTATING:
        return 0.0, 180.0
    return _nose_relative(antenna.az_deg, observer), antenna.scan_width_deg / 2.0


def radar_result(
    radar: Attachment, antenna: AntennaSettings | None, observer: EndState, target: EndState, target_key,
    target_rcs: RcsPreset, reading: AccessReading, now_s: float, track_az_el: tuple[float, float] | None,
    tracker: SweepTracker,
) -> AttachmentResult:
    """One radar's detection of one target with its resolved antenna,
    the single call MainWindow's tick makes. antenna None (a dangling
    link, plan ruling 9) is treated as an all-round sector. A sector
    antenna, a radar that is off, and an unknown preset go straight to
    radar_detects (C1's path and reasons). A scanning pattern antenna is
    evaluated per sweep: tracker.update (key ("det", radar.id,
    target_key)) asks whether the beam swept past the target since the
    last tick; on a paint the detection is computed with the beam's
    azimuth on the target at its own elevation and held; the held result
    is returned with painted_age_s, until 2T + 2 s pass without a paint,
    which gives Pd 0 with "not painted". Fixed and track antennas are
    evaluated on every tick at their current boresight."""
    if antenna is None:
        antenna = sector_antenna(None, None)
    if not is_pattern_antenna(antenna) or not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
        return radar_detects(radar, observer, target, target_rcs, reading, antenna)
    frequency = antenna_frequency_mhz(radar.radar, antenna)
    target_az, target_el, _range_km = target_az_el_range(observer, target)
    if is_scanning(antenna):
        half_bw = beamwidths_deg(antenna, frequency)[0] / 2.0

        def on_paint() -> AttachmentResult:
            boresight = (target_az, boresight_elevation(antenna))
            beam = beam_gain(antenna, frequency, boresight, target_az, target_el)
            return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam)

        held, age = tracker.update(
            ("det", radar.id, target_key), antenna, now_s, half_bw,
            (target_az - _frame_heading(observer)) % 360.0, 2.0 * antenna.scan_period_s + 2.0, on_paint,
        )
        if held is None:
            return AttachmentResult(False, 0.0, None, REASON_NOT_PAINTED)
        return replace(held, painted_age_s=age)
    boresight = antenna_boresight(antenna, observer, now_s, track_az_el)
    beam = None if boresight is None else beam_gain(antenna, frequency, boresight, target_az, target_el, track_az_el)
    return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam)


def rwr_result(
    receiver: EndState, transmitter: EndState, radar: Attachment, antenna: AntennaSettings | None,
    elevation_grid, now_s: float, track_az_el: tuple[float, float] | None, tracker: SweepTracker, receiver_key,
    ground_reading: AccessReading | None = None, receiver_sector: tuple[float, float] | None = None,
) -> bool:
    """Does the receiver's RWR hear this radar, with the radar's resolved
    antenna (spec 2.4)? A sector antenna (or None, plan ruling 9) and a
    radar that is off go to rwr_hears unchanged. A pattern antenna scales
    the intercept range by its gain toward the receiver relative to peak,
    at the beam's current position. A scanning antenna also asks
    tracker.update (key ("rwr", radar.id, receiver_key), hold T + 1 s)
    whether the beam swept past the receiver; while that paint is held
    the gain at the paint (azimuth on the receiver, the beam's own
    elevation - plan ruling 7) applies when it is higher."""
    if antenna is None:
        antenna = sector_antenna(None, None)
    if not is_pattern_antenna(antenna) or not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
        return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna)
    frequency = antenna_frequency_mhz(radar.radar, antenna)
    receiver_az, receiver_el, _range_km = target_az_el_range(transmitter, receiver)
    boresight = antenna_boresight(antenna, transmitter, now_s, track_az_el)
    rel_db = None
    if boresight is not None:
        rel_db = beam_gain(antenna, frequency, boresight, receiver_az, receiver_el, track_az_el).rel_db
    if is_scanning(antenna):
        half_bw = beamwidths_deg(antenna, frequency)[0] / 2.0
        held, _age = tracker.update(
            ("rwr", radar.id, receiver_key), antenna, now_s, half_bw,
            (receiver_az - _frame_heading(transmitter)) % 360.0, antenna.scan_period_s + 1.0,
            lambda: beam_gain(
                antenna, frequency, (receiver_az, boresight_elevation(antenna)), receiver_az, receiver_el,
            ).rel_db,
        )
        if held is not None:
            rel_db = held if rel_db is None else max(rel_db, held)
    return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna, rel_db)
```

- [ ] **Step 6: Performance figures and wedges**

`range_at_pd` and `pd_at_range` get a last parameter, `antenna: AntennaSettings | None = None`.
- Add one docstring sentence to each: "antenna: the radar's resolved antenna (None = its embedded antenna); a pattern antenna's peak gain replaces the RF antenna gain (_rf_with_antenna)."
- In each function, add as its first line `antenna = antenna if antenna is not None else radar.antenna`.
- Then replace every read of `radar.rf` in its real-RF branch with a local `rf = _rf_with_antenna(radar, antenna)`, and use `rf is None` / `rf is not None` for the abstract/RF choice.

Replace `fov_wedge` with:

```python
def fov_wedge(
    attachment: Attachment, observer: EndState, now_s: float, ref_az_el: tuple[float, float] | None,
    antenna: AntennaSettings | None = None,
) -> tuple[float, float] | None:
    """The 2D map wedge for an attachment as (centre compass azimuth,
    half width) in degrees, or None when there is nothing narrower than
    all-round to draw. Antenna attachments draw nothing themselves (their
    radars do). A radar's antenna (None = its embedded antenna): a sector
    narrower than 360 draws its sector, as in C1; a pattern antenna draws
    half its azimuth -3 dB beamwidth either side of where the beam points
    now (beam_direction; ref_az_el is its track target's direction),
    nothing when that beamwidth is all-round or the direction is unknown,
    and nothing when its values can't be evaluated (a physical size with
    no frequency). A sensor: its boresight and half angle, nothing for a
    180 degree cone or an unknown boresight; a rectangular sensor uses
    its horizontal half angle."""
    if attachment.type is AttachmentType.ANTENNA:
        return None
    if attachment.type is AttachmentType.RADAR:
        settings = attachment.radar
        antenna = antenna if antenna is not None else settings.antenna
        if not is_pattern_antenna(antenna):
            sector = antenna_sector(antenna)
            if sector is None or sector[1] >= 360.0:
                return None
            return _nose_relative(sector[0], observer), sector[1] / 2.0
        try:
            direction = beam_direction(antenna, observer, now_s, ref_az_el)
            half = beamwidths_deg(antenna, antenna_frequency_mhz(settings, antenna))[0] / 2.0
        except (ValueError, OverflowError, ZeroDivisionError):
            return None
        if direction is None or half >= 180.0:
            return None
        return direction[0], half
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

- [ ] **Step 7: Run the tests and the regression**

Run `python verify_antenna_detection_c2t5.py`. Expected: `ALL_CHECKS_PASSED`.
Run `verify_attachment_detection_c1t2.py` and `verify_antenna_model_c2t1.py` from SCRATCH. Expected: `ALL_CHECKS_PASSED` each.
Run the regression comparison from Task 1 Step 1. Expected: `REGRESSION_OK`. (MainWindow still calls `radar_detects`/`rwr_hears` without an antenna, which means the embedded sector, so the numbers can't move.)

- [ ] **Step 8: Commit**

```bash
git add fgcore/los/attachment_detection.py
git commit -m "feat(detection): antenna-aware radar detection and RWR intercept scaling, per-sweep results, peak-gain Performance figures, beam wedges

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: MainWindow tick with antennas, sweep memory and map beams

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Modify: `fgcore/gui/widgets/map_view.py`
- Modify: `fgcore/attachments/model.py` (`default_radar_antenna`, Insert Default radar)
- Test: `SCRATCH\verify_tick_antennas_c2t6.py`

**Interfaces:**
- Consumes:
  - Task 5: `radar_result`, `rwr_result`, `is_scanning`, `scan_coverage`, `beam_direction`, `fov_wedge(..., antenna)`.
  - Task 3: `SweepTracker` (`update`, `prune_untouched`, `clear`).
  - Task 1: `resolve_antenna`, `antenna_sector`, `SCAN_TRACK`, `target_marker_id`, `TARGET_SUT`.
- Produces:
  - `fgcore.attachments.model.default_radar_antenna() -> AntennaSettings`.
  - `default_attachment(AttachmentType.RADAR, ...)` now embeds it.
  - MainWindow: `self._sweep_tracker`, `_antenna_for(radar) -> AntennaSettings | None`, `_ref_az_el_for(target_ref, observer, sut, platforms) -> tuple | None`, `_track_az_el(antenna, observer, sut, platforms) -> tuple | None`.
  - `CoverageWedge.style: str = "fill"`, which can also be `"faint"` or `"line"`.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_tick_antennas_c2t6.py` and copy it to the worktree root. This is the MainWindow boilerplate for every later GUI test in this plan:

```python
"""C2 Task 6: MainWindow tick with antennas - per-sweep readouts, linked antennas, map beams."""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import (
    MODEL_GAUSSIAN, SCAN_ROTATING, SCAN_TRACK, Attachment, AttachmentType, RadarSettings, default_antenna,
    default_attachment, default_radar_antenna,
)
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C2", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
clock = [100.0]
window._sim_elapsed_clock.now = lambda: clock[0]
# A Facility 20 km east of the SUT, inside the bundled Delhi elevation grid, with no radar of its own.
mid = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "F1", 50.0, 10.0, None, None, None, None,
                               None, altitude_ft=0.0)
window._last_aircraft_position = (28.60, 77.20)
window._last_aircraft_altitude_ft = 8000.0
window._last_aircraft_heading_deg = 30.0

# Insert Default radar: a Gaussian 3 x 3 degree beam rotating every 10 s.
default_radar = default_attachment(AttachmentType.RADAR, None, None, [])
assert default_radar.radar.antenna == default_radar_antenna()
assert default_radar_antenna().model == MODEL_GAUSSIAN and default_radar_antenna().scan == SCAN_ROTATING
assert default_radar_antenna().scan_period_s == 10.0 and default_radar_antenna().beamwidth_az_deg == 3.0

radar = window._marker_store.add_attachment(Attachment(
    type=AttachmentType.RADAR, name="Radar 1", owner_marker_id=mid,
    radar=RadarSettings("Long-range search radar", None, default_radar_antenna())))
window._reload_attachments()


def tick(t):
    clock[0] = t
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()
    return window._attachment_readouts.get(radar.id)


# The beam starts at azimuth 0 at t = 100 s and turns 36 degrees a second; the SUT is due west (about 270).
first = tick(100.0)
assert first.painted_age_s == 0.0 and first.gain_rel_db is not None, first
ages = [tick(float(t)).painted_age_s for t in range(101, 109)]
assert ages[:7] == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0], ages
assert ages[7] == 0.0, ages   # the beam passed 270 between 107 and 108 s

# Map: a rotating radar draws its beam wedge, its faint full-circle coverage and a sweep line.
styles = sorted(w.style for w in window._coverage_wedges() if w.is_radar)
assert styles == ["faint", "fill", "line"], styles

# A radar linked to an Antenna attachment uses that antenna (default dish fixed at azimuth 0: the SUT is in a sidelobe).
antenna = window._marker_store.add_attachment(Attachment(
    type=AttachmentType.ANTENNA, name="Antenna 1", owner_marker_id=mid, antenna=default_antenna()))
linked = window._marker_store.add_attachment(Attachment(
    type=AttachmentType.RADAR, name="Radar 2", owner_marker_id=mid,
    radar=RadarSettings("Long-range search radar", None, antenna=None, antenna_link="Antenna 1")))
window._reload_attachments()
tick(109.0)
readout = window._attachment_readouts[linked.id]
assert readout.gain_rel_db is not None and readout.gain_rel_db < -3.0 and readout.main_lobe is False, readout
assert antenna.id not in window._attachment_readouts, "an Antenna attachment has no readout of its own"
# A dangling link falls back to the C1 all-round sector (no gain figure) without stopping the tick.
antenna.name = "Renamed"
window._marker_store.update_attachment(antenna)
window._reload_attachments()
tick(110.0)
assert window._attachment_readouts[linked.id].gain_rel_db is None

# A SUT radar tracking the Facility gives a SUT-detects value for it.
sut_radar = window._marker_store.add_attachment(Attachment(
    type=AttachmentType.RADAR, name="Radar 1", owner_marker_id=None,
    radar=RadarSettings("Fire-control radar", None, default_radar_antenna())))
sut_radar.radar.antenna.scan = SCAN_TRACK
sut_radar.radar.antenna.target_ref = f"marker:{mid}"
window._marker_store.update_attachment(sut_radar)
window._reload_attachments()
tick(111.0)
assert mid in window._sut_detects_by_marker_id

# Deleting a radar drops its sweep memory at the next tick.
window._marker_store.remove_attachment(radar.id)
window._reload_attachments()
tick(112.0)
assert not any(key[1] == radar.id for key in window._sweep_tracker._tracks), window._sweep_tracker._tracks
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_tick_antennas_c2t6.py`
Expected: `ImportError: cannot import name 'default_radar_antenna'`.

- [ ] **Step 3: Insert Default radar antenna (model.py)**

Add after `default_antenna`:

```python
def default_radar_antenna() -> AntennaSettings:
    """Insert Default radar's embedded antenna (spec 3.4): a Gaussian beam
    3 degrees wide in azimuth and elevation, rotating clockwise once every
    10 s at elevation 0 - a typical search radar. frequency_mhz is the
    standard 9500 MHz so the antenna form round-trips it unchanged (a
    radar with real RF values uses its own frequency instead)."""
    return AntennaSettings(
        model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0, scan=SCAN_ROTATING,
        scan_period_s=10.0, scan_clockwise=True, el_deg=0.0, frequency_mhz=DEFAULT_ANTENNA_FREQUENCY_MHZ,
    )
```

In `default_attachment`'s radar case, return `Attachment(type=kind, name=name, radar=RadarSettings(preset, antenna=default_radar_antenna()))`, and update its docstring ("abstract model, with default_radar_antenna"). `legacy_attachments` keeps building sector antennas.

- [ ] **Step 4: `CoverageWedge.style` and its painting (map_view.py)**

Add the field at the end of `CoverageWedge`, and extend its docstring ("style: "fill" a translucent pie slice (C1's wedges and a radar's -3 dB beam), "faint" a fainter one (a scanning radar's coverage over a full scan), "line" a single line from the centre at center_az_deg (a scanning radar's sweep line; half_width_deg is ignored)"):

```python
    style: str = "fill"
```

Next to `_WEDGE_FILL_ALPHA`, add `_WEDGE_FAINT_FILL_ALPHA` (a third of `_WEDGE_FILL_ALPHA`, rounded) and `_SWEEP_LINE_ALPHA = 220`. In `_paint_coverage_wedges`:
- Update the docstring for the two new styles.
- Make the skip condition `half_width_deg > 0.0` apply only to non-line wedges.
- Draw a line wedge before the pie code:

```python
            if wedge.style == "line":
                azimuth = math.radians(wedge.center_az_deg)
                end = QPointF(pos.x() + radius_px * math.sin(azimuth), pos.y() - radius_px * math.cos(azimuth))
                painter.setPen(QPen(QColor(*rgb, _SWEEP_LINE_ALPHA), 2))
                painter.drawLine(pos, end)
                continue
            fill_alpha = _WEDGE_FAINT_FILL_ALPHA if wedge.style == "faint" else _WEDGE_FILL_ALPHA
            painter.setBrush(QBrush(QColor(*rgb, fill_alpha)))
```

(Import `QPointF` from `PySide6.QtCore` if the file doesn't already. Keep the existing `isfinite` guards for the radius and centre azimuth on every style.)

- [ ] **Step 5: MainWindow helpers and sweep memory**

1. Import `radar_result`, `rwr_result`, `is_scanning`, `scan_coverage`, `beam_direction` from `fgcore.los.attachment_detection`; `SweepTracker` from `fgcore.antennas.scan`; and `resolve_antenna`, `antenna_sector`, `SCAN_TRACK` from the model.
2. In `__init__`, next to `self._attachment_readouts`, add `self._sweep_tracker = SweepTracker()` and `self._logged_dangling_link_ids: set[int] = set()`.
3. Wherever MainWindow resets `self._attachment_readouts` for a new, opened or closed scenario, also call `self._sweep_tracker.clear()`. Find the spots with `git grep -n "_attachment_readouts = " fgcore/gui/main_window.py`.
4. Split `_ref_az_el`. The body becomes `_ref_az_el_for(target_ref, observer, sut, platforms)`, which takes the reference string, and `_ref_az_el(sensor, ...)` returns `self._ref_az_el_for(sensor.sensor.target_ref, observer, sut, platforms)`. The docstring moves with the body.
5. Add:

```python
    def _antenna_for(self, radar: Attachment) -> AntennaSettings | None:
        """The radar's resolved antenna (resolve_antenna over its owner's
        attachments). A link that names no antenna on the owner gives None
        (plan ruling 9: detection then treats the radar as all-round, C1's
        behaviour); that is logged once per radar."""
        antenna = resolve_antenna(radar, self._attachments_by_owner.get(radar.owner_marker_id, []))
        if antenna is None and radar.id not in self._logged_dangling_link_ids:
            self._logged_dangling_link_ids.add(radar.id)
            logger.warning("Radar %r (id %s) links to antenna %r, which its owner doesn't have; treated as all-round",
                           radar.name, radar.id, radar.radar.antenna_link)
        return antenna

    def _track_az_el(
        self, antenna: AntennaSettings | None, observer: EndState, sut: EndState | None, platforms: dict[int, EndState],
    ) -> tuple[float, float] | None:
        """The direction from observer to a tracking antenna's target_ref
        object (_ref_az_el_for), or None for an antenna that doesn't track."""
        if antenna is None or antenna.scan != SCAN_TRACK:
            return None
        return self._ref_az_el_for(antenna.target_ref, observer, sut, platforms)
```

- [ ] **Step 6: The tick (`_update_los_readings`)**

Each radar evaluation now goes through the wrappers, inside `_evaluate_attachment` as before. Change the four directions:

- **Directions 1 and 2** (in the per-platform `for attachment in attachments:` loop, radar branch). Compute the antenna once per radar, then:

```python
                    if attachment.type is AttachmentType.RADAR:
                        antenna = self._antenna_for(attachment)
                        track = self._track_az_el(antenna, platform, sut, platforms)
                        if sut_rcs is None:
                            result = AttachmentResult(False, None, None, REASON_NO_SIGNATURE)
                        else:
                            result = self._evaluate_attachment(
                                attachment,
                                lambda: radar_result(attachment, antenna, platform, sut_as_target, "sut", sut_rcs,
                                                     reading, now_s, track, self._sweep_tracker),
                                _INVALID_ATTACHMENT_RESULT,
                            )
                        heard = self._evaluate_attachment(
                            attachment,
                            lambda: rwr_result(sut, platform, attachment, antenna, elevation_grid, now_s, track,
                                               self._sweep_tracker, "sut"),
                            False,
                        )
```

  The sensor branch becomes `elif attachment.type is AttachmentType.SENSOR:`. An ANTENNA attachment is skipped with `else: continue`, before the readout is stored. The readout passes the new fields:

```python
                    readouts[attachment.id] = AttachmentReadout(
                        result.pd, result.signal_dbm, heard, result.detected, result.reason,
                        result.gain_rel_db, result.main_lobe, result.painted_age_s,
                    )
```

- **Direction 3:** the receiver sector comes from the first radar's resolved antenna, and each SUT radar is heard through `rwr_result`:

```python
                if sut_radars:
                    first_radar = next((a for a in attachments if a.type is AttachmentType.RADAR), None)
                    sector = antenna_sector(self._antenna_for(first_radar)) if first_radar is not None else None
                    heard_any = False
                    for radar in sut_radars:
                        sut_antenna = self._antenna_for(radar)
                        sut_track = self._track_az_el(sut_antenna, sut, sut, platforms)
                        heard_any = heard_any or self._evaluate_attachment(
                            radar,
                            lambda: rwr_result(platform, sut, radar, sut_antenna, elevation_grid, now_s, sut_track,
                                               self._sweep_tracker, marker.id, ground_reading=ground_reading,
                                               receiver_sector=sector),
                            False,
                        )
                    self._emitter_rwr_by_marker_id[marker.id] = heard_any
```

  (The old `any(...)` generator stopped at the first True; the loop above keeps that short-circuit with `heard_any or ...`.)

- **Direction 4:** in the SUT-attachment loop, the radar branch becomes:

```python
                        if attachment.type is AttachmentType.RADAR:
                            if platform_rcs is not None:
                                sut_antenna = self._antenna_for(attachment)
                                sut_track = self._track_az_el(sut_antenna, sut, sut, platforms)
                                detects = detects or self._evaluate_attachment(
                                    attachment,
                                    lambda: radar_result(attachment, sut_antenna, sut, platform, marker.id,
                                                         platform_rcs, reading, now_s, sut_track, self._sweep_tracker),
                                    _INVALID_ATTACHMENT_RESULT,
                                ).detected
                        elif attachment.type is AttachmentType.SENSOR:
```

- **End of the tick:** right after `self._rwr_blips_by_attachment_id = blips`, add `self._sweep_tracker.prune_untouched()`.

- [ ] **Step 7: Wedges (`_coverage_wedges`)**

For each enabled radar:
1. Resolve `antenna = self._antenna_for(attachment)` and `ref = self._track_az_el(antenna, observer, sut, platform_states)`.
2. Call `fov_wedge(attachment, observer, now_s, ref, antenna)`; a non-None result is appended as today (style `"fill"`).
3. When `is_scanning(antenna)`, also append:
   - one `"faint"` wedge from `scan_coverage(antenna, observer)`;
   - one `"line"` wedge with `center_az_deg = beam_direction(antenna, observer, now_s, ref)[0]` and `half_width_deg = 0.0`.

   All three use the same `radius`, with `is_radar=True`.

ANTENNA attachments are skipped. Sensors keep `ref = self._ref_az_el(...)` for targeted pointing, as now. Update the docstring: "A radar draws its sector (sector antenna) or its -3 dB beam where it points now, plus for a scanning radar its faint coverage over a full scan and a sweep line".

- [ ] **Step 8: Run the tests and the regression**

Run `python verify_tick_antennas_c2t6.py`. Expected: `ALL_CHECKS_PASSED`.

Run these from SCRATCH:
- `verify_los_attachments_c1t4.py`
- `verify_results_tree_c1t6.py`
- `verify_wedges_library_c1t11.py`
- `verify_insert_attachments_c1t10.py`
- `verify_final_fixes_c1.py`
- `verify_workspace_smoke_t16.py`

Expected: `ALL_CHECKS_PASSED` each. A C1 script that asserts Insert Default radar is all-round needs its SCRATCH copy updated to expect `default_radar_antenna()` (plan ruling 10); list any such change in the report. Then run the regression comparison from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 9: Commit**

```bash
git add fgcore/gui/main_window.py fgcore/gui/widgets/map_view.py fgcore/attachments/model.py
git commit -m "feat(antennas): 1 Hz tick evaluates radars through their antennas - per-sweep memory, linked antennas, tracking beams; map draws beams, scan coverage and sweep lines; Insert Default radar rotates

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Antenna links - storage, scenario version 3, rename/delete/paste/library rules, track targets

**Files:**
- Modify: `fgcore/flightlog/database.py` (`update_attachments`)
- Modify: `fgcore/mapping/marker_store.py` (`update_attachments`)
- Modify: `fgcore/mapping/scenario.py` (schema version 3)
- Modify: `fgcore/gui/main_window.py` (link rules, scenario-load repair, antenna track targets)
- Test: `SCRATCH\verify_antenna_links_c2t7.py`

**Interfaces:**
- Consumes:
  - Task 1: `AttachmentType.ANTENNA`, `Attachment.antenna`, `RadarSettings.antenna` / `.antenna_link`, `resolve_antenna`, `default_antenna`, `antenna_to_dict`, `antenna_from_dict`, `SCAN_TRACK`, `SCAN_FIXED`, `TARGET_SUT`, `target_marker_id`.
  - C1: `_fit_attachment_to_owner`, `_aim_sut_sensor_at_first_platform`, `_attach_copy`, `_copy_attachment`, `_paste_attachment`, `_save_attachment_to_library`, `_apply_attachment`, `_rename_attachment`, `_remove_attachment`, `_remap_sensor_targets`.
- Produces:
  - `fgcore.flightlog.database.update_attachments(conn, rows: list[tuple[int, str, bool, str]]) -> None`: one transaction.
  - `MarkerStore.update_attachments(attachments: list[Attachment]) -> None`.
  - `scenario.SCHEMA_VERSION = 3`, `SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3)`.
  - MainWindow:
    - `_apply_attachment(attachment) -> bool` (False when an Antenna rename was refused).
    - `_antenna_name_taken(owner_marker_id, name, exclude_id) -> bool`.
    - `_antenna_users(antenna_attachment) -> list[Attachment]`.
    - `_settle_antenna_link(attachment, owner_marker_id, source_antenna=None) -> str | None`.
    - `_attach_copy(object_id, attachment, source_antenna=None)`.
    - `self._attachment_clipboard_antenna: dict | None`.
    - `_repair_dangling_links() -> None`.
    - `_antennas_in(attachment) -> list[AntennaSettings]` (staticmethod).
    - `_aim_sut_antenna_at_first_platform(antenna, platform_ids)` (staticmethod).

Plan ruling 16 (new): **Save to Library writes a linked radar with its antenna embedded** (the resolved antenna, or the default antenna when the link dangles), so a library file never depends on an antenna that isn't in it. A hand-written library file that does carry an `antenna_link` goes through the same paste rule as the clipboard (spec 1.3).

Plan ruling 17 (new): **Duplicate antenna names in a hand-edited scenario file are not rejected.** `resolve_antenna` uses the first antenna of that name on the owner. FlightCore's own saves can't produce duplicates, because insert, paste and rename enforce unique names.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_antenna_links_c2t7.py` and copy it to the worktree root:

```python
"""C2 Task 7: antenna name rules, rename/delete links, clipboard and library, scenario v3, dangling links,
antenna track targets, atomic multi-row update."""
import copy
import json
import os
import sqlite3
import sys
import tempfile
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
WARNINGS = []
QMessageBox.warning = staticmethod(lambda *a, **k: WARNINGS.append(a[2]) or QMessageBox.Ok)
QUESTIONS = []
QMessageBox.question = staticmethod(lambda *a, **k: QUESTIONS.append(a[2]) or QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments import library as attachment_library
from fgcore.attachments.model import (
    MODEL_GAUSSIAN, MODEL_PARABOLIC, MODEL_SECTOR, SCAN_FIXED, SCAN_TRACK, TARGET_SUT, Attachment, AttachmentType,
    RadarSettings, attachment_to_dict, default_antenna, default_radar_antenna,
)
from fgcore.flightlog import database
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping import scenario
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

assert scenario.SCHEMA_VERSION == 3 and scenario.SUPPORTED_SCHEMA_VERSIONS == (1, 2, 3)

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C2", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
store = window._marker_store


def platform(name, lat):
    return window._on_emitter_added(lat, 77.40, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, None, None, None, None,
                                    None, altitude_ft=0.0)


def antenna(owner, name, settings=None):
    return store.add_attachment(Attachment(type=AttachmentType.ANTENNA, name=name, owner_marker_id=owner,
                                           antenna=settings or default_antenna()))


def linked_radar(owner, name, link):
    return store.add_attachment(Attachment(type=AttachmentType.RADAR, name=name, owner_marker_id=owner,
                                           radar=RadarSettings("Long-range search radar", None, None, link)))


def fresh(attachment_id):
    return window._attachment_by_id(attachment_id)


p1, p2 = platform("P1", 28.60), platform("P2", 28.70)
a1 = antenna(p1, "Antenna 1")
gauss = copy.deepcopy(default_radar_antenna())
a2 = antenna(p1, "Antenna 2", gauss)
r1 = linked_radar(p1, "Radar 1", "Antenna 1")
r2 = linked_radar(p1, "Radar 2", "Antenna 1")
r3 = linked_radar(p1, "Radar 3", "Antenna 2")
window._reload_attachments()

# 1. Antenna names are unique per owner: a duplicate rename is refused with a warning and stores nothing.
assert window._antenna_name_taken(p1, "Antenna 2", a1.id) and not window._antenna_name_taken(p1, "Antenna 1", a1.id)
assert not window._antenna_name_taken(p2, "Antenna 1", None)
assert window._apply_attachment(replace(fresh(a1.id), name="Antenna 2")) is False
assert WARNINGS and fresh(a1.id).name == "Antenna 1"
QInputDialog.getText = staticmethod(lambda *a, **k: ("Antenna 2", True))
window._rename_attachment(a1.id)
assert fresh(a1.id).name == "Antenna 1", "the Rename dialog path is refused the same way"

# 2. Renaming an antenna re-points its radars in the same transaction; other radars keep their link.
QInputDialog.getText = staticmethod(lambda *a, **k: ("Main dish", True))
window._rename_attachment(a1.id)
assert fresh(a1.id).name == "Main dish"
assert fresh(r1.id).radar.antenna_link == "Main dish" and fresh(r2.id).radar.antenna_link == "Main dish"
assert fresh(r3.id).radar.antenna_link == "Antenna 2"
assert [a.name for a in window._antenna_users(fresh(a1.id))] == ["Radar 1", "Radar 2"]

# 3. Deleting a linked antenna asks with the count, then embeds a copy in each radar before deleting.
QUESTIONS.clear()
window._remove_attachment(a2.id)
assert "1 radar uses this antenna" in QUESTIONS[0], QUESTIONS
assert fresh(a2.id) is None
assert fresh(r3.id).radar.antenna_link is None and fresh(r3.id).radar.antenna == gauss

# 4. Copy a linked radar, paste it onto P2 (no "Main dish" there): it gets a copy of Main dish embedded.
#    Paste back onto P1: the link is kept.
window._copy_attachment(r1.id)
assert window._attachment_clipboard_antenna is not None
window._paste_attachment(p2)
on_p2 = [a for a in window._attachments_by_owner[p2] if a.type is AttachmentType.RADAR]
assert len(on_p2) == 1 and on_p2[0].radar.antenna_link is None
assert on_p2[0].radar.antenna == fresh(a1.id).antenna, on_p2[0].radar
assert "Main dish" in window.statusBar().currentMessage(), window.statusBar().currentMessage()
window._paste_attachment(p1)
copies = [a for a in window._attachments_by_owner[p1] if a.type is AttachmentType.RADAR and a.name not in
          ("Radar 1", "Radar 2", "Radar 3")]
assert len(copies) == 1 and copies[0].radar.antenna_link == "Main dish"
# A hand-written library file with a dangling link gets the default antenna.
lib_radar = Attachment(type=AttachmentType.RADAR, name="Lib radar",
                       radar=RadarSettings("Long-range search radar", None, None, "Nowhere"))
stored = window._attach_copy(SUT_OBJECT_ID, lib_radar)
assert stored.radar.antenna_link is None and stored.radar.antenna == default_antenna()

# 5. Save to Library writes a linked radar with its antenna embedded (plan ruling 16).
attachment_library.LIBRARY_DIR = Path(TMP) / "library"
lib_path = Path(TMP) / "library" / "r1.fcatt.json"
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(lib_path), ""))
window._save_attachment_to_library(r1.id)
saved = json.loads(lib_path.read_text(encoding="utf-8"))
assert saved["radar"]["antenna_link"] is None and saved["radar"]["antenna"]["model"] == MODEL_PARABOLIC, saved
assert fresh(r1.id).radar.antenna_link == "Main dish", "saving must not change the stored radar"

# 6. Antenna track targets. A platform's antenna always targets the SUT; a SUT antenna whose target is
#    gone is re-aimed at the first platform, or with no platforms a tracking antenna is fixed at 0/0.
track = copy.deepcopy(default_antenna())
track.scan, track.target_ref = SCAN_TRACK, f"marker:{p1}"
moved = window._attach_copy(p2, Attachment(type=AttachmentType.ANTENNA, name="Tracker", antenna=copy.deepcopy(track)))
assert moved.antenna.target_ref == TARGET_SUT
stale = copy.deepcopy(track)
stale.target_ref = "marker:99999"
on_sut = window._attach_copy(SUT_OBJECT_ID, Attachment(type=AttachmentType.ANTENNA, name="Tracker", antenna=stale))
assert on_sut.antenna.target_ref == f"marker:{window._emitter_markers[0].id}"
embedded_track = Attachment(type=AttachmentType.RADAR, name="Track radar",
                            radar=RadarSettings("Fire-control radar", None, copy.deepcopy(stale)))
on_sut_radar = window._attach_copy(SUT_OBJECT_ID, embedded_track)
assert on_sut_radar.radar.antenna.target_ref == f"marker:{window._emitter_markers[0].id}"
lonely = copy.deepcopy(stale)
window._aim_sut_antenna_at_first_platform(lonely, [])
assert lonely.scan == SCAN_FIXED and lonely.az_deg == 0.0 and lonely.el_deg == 0.0

# 7. Scenario version 3 round trip keeps links and remaps antenna track targets to the new platform ids.
data = window._build_scenario_data()
assert data["schema_version"] == 3
p1_entry = next(e for e in data["emitters"] if e["name"] == "P1")
assert any(a.get("radar", {}).get("antenna_link") == "Main dish" for a in p1_entry["attachments"])
path = Path(TMP) / "v3.json"
path.write_text(json.dumps(data), encoding="utf-8")
assert window.open_scenario_file(str(path))
new_p1 = next(m for m in store.load_all() if m.name == "P1")
by_name = {a.name: a for a in window._attachments_by_owner[new_p1.id]}
assert by_name["Radar 1"].radar.antenna_link == "Main dish" and by_name["Main dish"].type is AttachmentType.ANTENNA
sut_tracker = next(a for a in window._attachments_by_owner[None] if a.name == "Tracker")
assert sut_tracker.antenna.target_ref == f"marker:{new_p1.id}", sut_tracker.antenna.target_ref

# 8. A version 2 (C1 form) radar loads as a sector antenna; a dangling link in a v3 file gets the default antenna.
v2 = copy.deepcopy(data)
v2["schema_version"] = 2
for entry in v2["emitters"]:
    entry["attachments"] = [{"type": "radar", "name": "Old radar", "enabled": True,
                             "radar": {"preset_id": "Fire-control radar", "rf": None,
                                       "facing_deg": 90.0, "sector_width_deg": 120.0}}]
v2["sut_attachments"] = []
path2 = Path(TMP) / "v2.json"
path2.write_text(json.dumps(v2), encoding="utf-8")
assert window.open_scenario_file(str(path2))
old = window._attachments_by_owner[next(m for m in store.load_all() if m.name == "P1").id][0]
assert old.radar.antenna.model == MODEL_SECTOR and old.radar.antenna.sector_facing_deg == 90.0
dangling = copy.deepcopy(data)
for entry in dangling["emitters"]:
    entry["attachments"] = [a for a in entry["attachments"] if a["type"] != "antenna"]
path3 = Path(TMP) / "dangling.json"
path3.write_text(json.dumps(dangling), encoding="utf-8")
assert window.open_scenario_file(str(path3))
for attachments in window._attachments_by_owner.values():
    for a in attachments:
        if a.type is AttachmentType.RADAR:
            assert a.radar.antenna_link is None and a.radar.antenna is not None, a

# 9. update_attachments writes every row or none.
conn = store._conn
rows = [(a.id, a.name + " X", a.enabled, json.dumps(attachment_to_dict(a)[a.type.value]))
        for a in store.load_attachments()[:2]]
before = [(r["id"], r["name"]) for r in database.list_attachments(conn)]


class FailingConn:
    """Wraps the real connection; the second UPDATE raises, as a disk error would."""
    def __init__(self, real):
        self.real, self.updates = real, 0

    def execute(self, sql, *args):
        if sql.lstrip().upper().startswith("UPDATE"):
            self.updates += 1
            if self.updates == 2:
                raise sqlite3.OperationalError("simulated failure")
        return self.real.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self.real, name)


try:
    database.update_attachments(FailingConn(conn), rows)
    raise AssertionError("expected the simulated failure")
except sqlite3.OperationalError:
    pass
assert [(r["id"], r["name"]) for r in database.list_attachments(conn)] == before, "partial write was not rolled back"
database.update_attachments(conn, rows)
assert [r["name"] for r in database.list_attachments(conn)][:2] == [n for _i, n, _e, _s in rows]
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_antenna_links_c2t7.py`
Expected: `AssertionError` on the first line after the imports (`SCHEMA_VERSION` is still 2).

- [ ] **Step 3: One-transaction multi-row update (database.py, marker_store.py)**

In `fgcore/flightlog/database.py`, after `update_attachment`, add (the same BEGIN/commit/rollback pattern as the C1 attachments migration):

```python
def update_attachments(conn: sqlite3.Connection, rows: list[tuple[int, str, bool, str]]) -> None:
    """Rewrites several attachments' name, on/off state and settings in
    one transaction. rows holds (attachment id, name, enabled,
    settings_json) tuples. Either every row is written, or - if any
    UPDATE raises - the transaction is rolled back so none is, and the
    error is re-raised. An open implicit transaction is committed first,
    because BEGIN inside a transaction raises an error. Used by an
    Antenna rename (the antenna and every radar linked to it) and by the
    link repairs after a delete or a scenario load."""
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN")
    try:
        for attachment_id, name, enabled, settings_json in rows:
            conn.execute(
                "UPDATE attachments SET name = ?, enabled = ?, settings_json = ? WHERE id = ?",
                (name, int(enabled), settings_json, attachment_id),
            )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
```

In `fgcore/mapping/marker_store.py`, after `update_attachment`, add:

```python
    def update_attachments(self, attachments: list[Attachment]) -> None:
        """Writes several existing attachments' names, on/off states and
        settings in one database transaction: all of them or none."""
        database.update_attachments(self._conn, [
            (a.id, a.name, a.enabled, self._settings_json(a)) for a in attachments
        ])
```

- [ ] **Step 4: Scenario schema version 3 (scenario.py)**

- Set `SCHEMA_VERSION = 3` and `SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3)`.
- In `_validate_emitter`, change `if schema_version == 2:` to `if schema_version >= 2:`. Version 3 entries use the same `attachments` list as version 2; only the radar dicts inside differ, and `validate_attachment_dict` (Task 1) accepts both forms.
- Update the module comment above `SCHEMA_VERSION`: "Version 3 (C2) keeps version 2's layout; a radar's dict carries `antenna` or `antenna_link` instead of `facing_deg`/`sector_width_deg`. Older radar dicts convert to a sector antenna in `attachment_from_dict`."
- Check with `git grep -n "schema_version" -- "*.py"` that no other code compares the version to 2.

- [ ] **Step 5: Name, rename and delete rules (main_window.py)**

Add `import copy` at the top if it is missing. Add to the `fgcore.attachments.model` import: `antenna_from_dict`, `antenna_to_dict`, `default_antenna`, `resolve_antenna`, `SCAN_FIXED`, `SCAN_TRACK` (keep the existing names).

Add after `_owner_is_airborne`:

```python
    def _antenna_name_taken(self, owner_marker_id: int | None, name: str, exclude_id: int | None) -> bool:
        """True when the owner already has an Antenna called name, other
        than the attachment exclude_id (the one being renamed). Antenna
        names are unique per owner (spec 1.3), because radars link to an
        antenna by name."""
        return any(
            a.type is AttachmentType.ANTENNA and a.name == name and a.id != exclude_id
            for a in self._attachments_by_owner.get(owner_marker_id, [])
        )

    def _antenna_users(self, antenna_attachment: Attachment) -> list[Attachment]:
        """The radars on the antenna's owner whose antenna_link names it,
        in list order."""
        return [
            a for a in self._attachments_by_owner.get(antenna_attachment.owner_marker_id, [])
            if a.type is AttachmentType.RADAR and a.radar.antenna_link == antenna_attachment.name
        ]
```

Replace `_apply_attachment` with:

```python
    def _apply_attachment(self, attachment: Attachment) -> bool:
        """A Properties window's Apply, an Object Browser toggle or a
        rename. An Antenna whose new name is already used by another
        antenna on the same owner is refused: a warning says so and
        nothing is stored (returns False). Renaming an Antenna also
        re-points every radar on the owner whose antenna_link named the
        old name; the antenna and those radars are written in one database
        transaction (spec 1.3). Returns True when stored."""
        if attachment.type is AttachmentType.ANTENNA:
            if self._antenna_name_taken(attachment.owner_marker_id, attachment.name, attachment.id):
                QMessageBox.warning(
                    self, "Name in use",
                    f'{self._owner_label(attachment.owner_marker_id)} already has an antenna named '
                    f'"{attachment.name}". Choose another name.',
                )
                return False
            changed = [attachment]
            old = self._attachment_by_id(attachment.id)
            if old is not None and old.name != attachment.name:
                changed += [
                    replace(radar, radar=replace(radar.radar, antenna_link=attachment.name))
                    for radar in self._antenna_users(old)
                ]
            self._marker_store.update_attachments(changed)
        else:
            self._marker_store.update_attachment(attachment)
        self._reload_attachments()
        self._set_scenario_modified(True)
        return True
```

`_toggle_attachment` and `_rename_attachment` already call `_apply_attachment`; they ignore its return value.

In `_remove_attachment`, build the question text from the antenna's users, and embed copies before deleting. Replace the body after `if attachment is None: return` with:

```python
        users = self._antenna_users(attachment) if attachment.type is AttachmentType.ANTENNA else []
        text = (f'Delete {attachment.type.display_name.lower()} "{attachment.name}" from '
                f"{self._owner_label(attachment.owner_marker_id)}?")
        if users:
            count = len(users)
            text += (f"\n\n{count} radar{'s' if count != 1 else ''} use{'s' if count == 1 else ''} this antenna. "
                     f"Their antennas will become embedded copies.")
        reply = QMessageBox.question(self, "Delete attachment", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        if users:
            # Each linked radar gets its own copy of the antenna, written in
            # one transaction, before the antenna itself is deleted.
            self._marker_store.update_attachments([
                replace(radar, radar=replace(radar.radar, antenna=copy.deepcopy(attachment.antenna), antenna_link=None))
                for radar in users
            ])
        self._properties_windows.close(("attachment", attachment_id))
        self._marker_store.remove_attachment(attachment_id)
        self._reload_attachments()
        self._set_scenario_modified(True)
```

Update its docstring: "Delete, after confirmation; closes its Properties window. Deleting an Antenna that radars link to says how many, and those radars get an embedded copy of it first (spec 1.3)."

- [ ] **Step 6: Paste, library and antenna targets (main_window.py)**

Add after `_aim_sut_sensor_at_first_platform`:

```python
    @staticmethod
    def _antennas_in(attachment: Attachment) -> list[AntennaSettings]:
        """The antenna settings an attachment carries: an Antenna's own
        settings, or a radar's embedded antenna. Empty for a linked radar
        (its antenna lives in the Antenna attachment) and for sensors."""
        if attachment.type is AttachmentType.ANTENNA:
            return [attachment.antenna]
        if attachment.type is AttachmentType.RADAR and attachment.radar.antenna is not None:
            return [attachment.radar.antenna]
        return []

    @staticmethod
    def _aim_sut_antenna_at_first_platform(antenna: AntennaSettings, platform_ids: list[int]) -> None:
        """The antenna version of _aim_sut_sensor_at_first_platform, for an
        antenna on the SUT whose track target is the SUT itself or a
        platform that no longer exists: it targets the first platform
        ("marker:<id>"). With no platforms, a tracking antenna switches to
        fixed pointing at azimuth 0, elevation 0 (straight ahead of the
        nose); an antenna that isn't tracking keeps its own pointing."""
        if platform_ids:
            antenna.target_ref = f"marker:{platform_ids[0]}"
        elif antenna.scan == SCAN_TRACK:
            antenna.scan, antenna.az_deg, antenna.el_deg = SCAN_FIXED, 0.0, 0.0

    def _settle_antenna_link(
        self, attachment: Attachment, owner_marker_id: int | None, source_antenna: AntennaSettings | None = None,
    ) -> str | None:
        """Spec 1.3 / plan ruling 15: a radar linked to an antenna name its
        new owner has no Antenna of gets an embedded antenna instead - a
        copy of source_antenna (the antenna a clipboard copy resolved to)
        when given, else default_antenna(). Changes attachment in place and
        returns the status-bar note describing the substitution, or None
        when nothing changed (not a linked radar, or the owner has that
        antenna)."""
        radar = attachment.radar
        if radar is None or radar.antenna_link is None:
            return None
        if self._antenna_name_taken(owner_marker_id, radar.antenna_link, None):
            return None
        missing = radar.antenna_link
        radar.antenna = copy.deepcopy(source_antenna) if source_antenna is not None else default_antenna()
        radar.antenna_link = None
        what = f"a copy of antenna '{missing}'" if source_antenna is not None else "the default antenna"
        return f"{self._owner_label(owner_marker_id)} has no antenna '{missing}', so '{attachment.name}' got {what}."
```

In `_fit_attachment_to_owner`, after the sensor block and before `return attachment`, add the antenna target rule:

```python
        platform_ids = [marker.id for marker in self._emitter_markers]
        for antenna in self._antennas_in(attachment):
            if owner_marker_id is not None:
                antenna.target_ref = TARGET_SUT
            elif target_marker_id(antenna.target_ref) not in platform_ids:
                self._aim_sut_antenna_at_first_platform(antenna, platform_ids)
```

(Move the sensor block's own `platform_ids = ...` line above the sensor block so both blocks share it.) Add to the docstring: "An antenna's track target (an Antenna's own, or a radar's embedded antenna) follows the same rule through _aim_sut_antenna_at_first_platform."

Replace `_attach_copy` with:

```python
    def _attach_copy(
        self, object_id: int, attachment: Attachment, source_antenna: AntennaSettings | None = None,
    ) -> Attachment | None:
        """Stores attachment (a fresh copy, e.g. from the clipboard or a
        library file) on object_id's owner after _fit_attachment_to_owner
        and _settle_antenna_link (source_antenna: the antenna a copied
        linked radar resolved to), then refreshes everything. The status
        bar names the new attachment and any antenna substitution. None
        when the platform no longer exists."""
        owner = self._owner_for_object(object_id)
        if owner is not None and self._marker_by_id(owner) is None:
            return None
        fitted = self._fit_attachment_to_owner(attachment, owner)
        note = self._settle_antenna_link(fitted, owner, source_antenna)
        stored = self._marker_store.add_attachment(fitted)
        self._reload_attachments()
        self._set_scenario_modified(True)
        message = f"Attached {stored.type.display_name.lower()} '{stored.name}' to {self._owner_label(owner)}"
        self.statusBar().showMessage(f"{message}. {note}" if note else message, 8000 if note else 5000)
        return stored
```

In `__init__`, next to `self._attachment_clipboard = None`, add `self._attachment_clipboard_antenna: dict | None = None` with the comment "the antenna a copied linked radar resolved to, as antenna_to_dict; None otherwise".

In `_copy_attachment`, after setting `self._attachment_clipboard`, add:

```python
        # A linked radar also carries a copy of the antenna it resolves to
        # now, so a paste onto an owner without that antenna can embed it.
        self._attachment_clipboard_antenna = None
        if attachment.type is AttachmentType.RADAR and attachment.radar.antenna_link is not None:
            source = resolve_antenna(attachment, self._attachments_by_owner.get(attachment.owner_marker_id, []))
            if source is not None:
                self._attachment_clipboard_antenna = antenna_to_dict(source)
```

Replace `_paste_attachment`'s body with:

```python
        if self._attachment_clipboard is None:
            return
        source = self._attachment_clipboard_antenna
        self._attach_copy(
            object_id, attachment_from_dict(copy.deepcopy(self._attachment_clipboard)),
            antenna_from_dict(source) if source is not None else None,
        )
```

and add to its docstring: "A linked radar pasted onto an owner without that antenna gets the copied antenna embedded (spec 1.3)."

In `_save_attachment_to_library`, replace `attachment_library.save_to_library(attachment, Path(path))` with `attachment_library.save_to_library(self._library_copy(attachment), Path(path))`, and add:

```python
    def _library_copy(self, attachment: Attachment) -> Attachment:
        """What Save to Library writes (plan ruling 16): the attachment
        itself, except that a linked radar is written with its antenna
        embedded - the antenna it resolves to, or the default antenna when
        the link dangles - so the file never depends on an antenna that
        isn't in it. The stored attachment is not changed."""
        radar = attachment.radar
        if radar is None or radar.antenna_link is None:
            return attachment
        resolved = resolve_antenna(attachment, self._attachments_by_owner.get(attachment.owner_marker_id, []))
        embedded = copy.deepcopy(resolved) if resolved is not None else default_antenna()
        return replace(attachment, radar=replace(radar, antenna=embedded, antenna_link=None))
```

- [ ] **Step 7: Scenario load - antenna targets and dangling links (main_window.py)**

In `_remap_sensor_targets`, extend the loop to antennas. Replace the loop body with:

```python
        for attachment in self._marker_store.load_attachments():
            before = attachment_to_dict(attachment)
            if attachment.type is AttachmentType.SENSOR:
                sensor = attachment.sensor
                old_id = target_marker_id(sensor.target_ref)
                if old_id is not None:
                    new_id = new_ids_by_save_id.get(old_id)
                    if new_id is not None:
                        sensor.target_ref = f"marker:{new_id}"
                    elif attachment.owner_marker_id is not None:
                        sensor.target_ref = TARGET_SUT
                    elif sensor.pointing == POINT_TARGETED or platform_ids:
                        self._aim_sut_sensor_at_first_platform(sensor, platform_ids)
            for antenna in self._antennas_in(attachment):
                old_id = target_marker_id(antenna.target_ref)
                if old_id is None:
                    continue
                new_id = new_ids_by_save_id.get(old_id)
                if new_id is not None:
                    antenna.target_ref = f"marker:{new_id}"
                elif attachment.owner_marker_id is not None:
                    antenna.target_ref = TARGET_SUT
                else:
                    self._aim_sut_antenna_at_first_platform(antenna, platform_ids)
            if attachment_to_dict(attachment) != before:
                self._marker_store.update_attachment(attachment)
```

Add to its docstring: "Antenna track targets (an Antenna's own, or a radar's embedded antenna) are remapped the same way, with _aim_sut_antenna_at_first_platform for the SUT's."

Add after `_remap_sensor_targets`:

```python
    def _repair_dangling_links(self) -> None:
        """After a scenario load (plan ruling 15): every radar whose
        antenna_link names no Antenna on its owner gets the default antenna
        embedded. The changed radars are written in one transaction, and
        the status bar names them. A file saved by FlightCore never has a
        dangling link; a hand-edited one can."""
        stored = self._marker_store.load_attachments()
        antennas = {(a.owner_marker_id, a.name) for a in stored if a.type is AttachmentType.ANTENNA}
        repaired = []
        for attachment in stored:
            radar = attachment.radar
            if radar is not None and radar.antenna_link is not None and (
                attachment.owner_marker_id, radar.antenna_link
            ) not in antennas:
                radar.antenna, radar.antenna_link = default_antenna(), None
                repaired.append(attachment)
        if repaired:
            self._marker_store.update_attachments(repaired)
            names = ", ".join(f"'{a.name}'" for a in repaired)
            self.statusBar().showMessage(
                f"Linked antenna missing for {names}: the default antenna was embedded instead.", 10000,
            )
```

In the scenario loader, call it right after `self._remap_sensor_targets(new_ids_by_save_id)` and before `self._reload_attachments()`:

```python
            self._remap_sensor_targets(new_ids_by_save_id)
            self._repair_dangling_links()
            self._reload_attachments()
```

- [ ] **Step 8: Run the tests**

Run `python verify_antenna_links_c2t7.py`. Expected: `ALL_CHECKS_PASSED`.

Run these from SCRATCH: `verify_scenario_v2_c1t5.py`, `verify_attachment_storage_c1t3.py`, `verify_browser_library_c1t9.py`, `verify_final_fixes_c1.py`, `verify_tick_antennas_c2t6.py`. Expected: `ALL_CHECKS_PASSED` each.

`verify_scenario_v2_c1t5.py` asserts `data["schema_version"] == 2` and that version 3 is rejected. Update **its SCRATCH copy**: `== 2` becomes `== 3`, and the rejected version becomes 4 (`{**v1, "schema_version": 4}`). List this change in the report. Then run the regression comparison from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 9: Commit**

```bash
git add fgcore/flightlog/database.py fgcore/mapping/marker_store.py fgcore/mapping/scenario.py fgcore/gui/main_window.py
git commit -m "feat(antennas): unique antenna names, rename re-points linked radars in one transaction, delete embeds copies, paste/library embed missing antennas, scenario v3 with link repair and antenna track targets

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: `AntennaForm` and `PatternPlot`

**Files:**
- Modify: `fgcore/antennas/patterns.py` (`pattern_cuts`)
- Modify: `fgcore/gui/widgets/attachment_forms.py` (`antenna_summary_text`, `AntennaForm`, `PatternPlot`)
- Test: `SCRATCH\verify_antenna_form_c2t8.py`

**Interfaces:**
- Consumes:
  - Task 1: `AntennaSettings`, `ANTENNA_MODELS`, `ANTENNA_MODEL_LABELS`, `PHYSICAL_SIZE_MODELS`, `UNSTEERED_MODELS`, `MODEL_*`, `SIZE_*`, `SCAN_*`, `ANTENNA_FIELD_RANGES`, `RF_FIELD_RANGES`, `DEFAULT_ANTENNA_FREQUENCY_MHZ`, `TARGET_SUT`, `antenna_field_errors`, `antenna_sector`.
  - Task 2: `gain_dbi`, `peak_gain_dbi`, `beamwidths_deg`, `first_sidelobe_db`, `grating_lobe_warning`.
  - Task 4: `read_msi`, `read_csv`, `PatternFileError`.
- Produces:
  - `fgcore.antennas.patterns.pattern_cuts(s, frequency_mhz, step_deg=1.0) -> dict[str, list[tuple[float, float]]]`, with keys `"az"` and `"el"`.
  - `fgcore.gui.widgets.attachment_forms`:
    - `antenna_summary_text(antenna, frequency_mhz) -> str`.
    - `AntennaForm(airborne, targets, show_identity=False, parent=None)`, with signal `changed`, `group(name)` for `"identity"` (only with `show_identity`), `"frequency"`, `"model"`, `"derived"`, `"pointing"` and `"sector"`, and `settings()`, `set_settings(s)`, `set_identity(name, enabled)`, `name()`, `is_enabled()`, `effective_frequency()`, `set_radar_frequency(f | None)`, `import_pattern()`, `visible_fields() -> set[str]`, `validation_errors()`, `show_errors(errors)`.
    - Public widgets: `name_edit`, `enabled_checkbox`, `model_combo`, `size_combo`, `peak_gain_checkbox`, `frequency_spin`, `scan_combo`, `target_combo`, `derived_label`, `pattern_label`.
    - `PatternPlot(QWidget)` with `set_antenna(antenna, frequency_mhz)`, `set_marker_db(value | None)`, and the attributes `cuts` and `message`.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_antenna_form_c2t8.py` and copy it to the worktree root:

```python
"""C2 Task 8: pattern_cuts, antenna_summary_text, AntennaForm, PatternPlot."""
import math
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog

app = QApplication.instance() or QApplication(sys.argv)
TMP = tempfile.mkdtemp(prefix="fc_verify_")

from fgcore.antennas.patterns import pattern_cuts
from fgcore.attachments.model import (
    MODEL_CSC2, MODEL_DIPOLE, MODEL_FILE, MODEL_GAUSSIAN, MODEL_ISOTROPIC, MODEL_PARABOLIC, MODEL_PHASED_ARRAY,
    MODEL_SECTOR, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK, SIZE_BEAMWIDTH, SIZE_PHYSICAL, AntennaSettings,
    default_antenna, default_radar_antenna, sector_antenna,
)
from fgcore.gui.widgets.attachment_forms import AntennaForm, PatternPlot, antenna_summary_text

# pattern_cuts: a 3 x 3 degree Gaussian is -3 dB at 1.5 degrees in both cuts and never below the floor.
g = AntennaSettings(model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0)
cuts = pattern_cuts(g, None, 0.5)
az, el = dict(cuts["az"]), dict(cuts["el"])
assert cuts["az"][0][0] == -180.0 and cuts["az"][-1][0] == 180.0 and len(cuts["az"]) == 721
assert cuts["el"][0][0] == -90.0 and cuts["el"][-1][0] == 90.0 and len(cuts["el"]) == 361
assert abs(az[0.0]) < 1e-9 and abs(az[1.5] + 3.0) < 0.02 and abs(el[-1.5] + 3.0) < 0.02
assert abs(min(v for _a, v in cuts["az"]) + g.floor_db) < 1e-9
# csc2's elevation cut reads absolute elevation: 0 dB at el_min, 20 log10(sin el_min / sin el) above it.
c = AntennaSettings(model=MODEL_CSC2, csc2_el_min_deg=2.0, csc2_el_max_deg=40.0)
cel = dict(pattern_cuts(c, None, 1.0)["el"])
expect = 20 * math.log10(math.sin(math.radians(2.0)) / math.sin(math.radians(10.0)))
assert abs(cel[2.0]) < 1e-6 and abs(cel[10.0] - expect) < 1e-6, (cel[2.0], cel[10.0], expect)
try:
    pattern_cuts(sector_antenna(None, None), None)
    raise AssertionError("a sector antenna has no pattern")
except ValueError:
    pass

# antenna_summary_text
dish = default_antenna()   # 1.0 m parabolic, 60%, 9500 MHz
text = antenna_summary_text(dish, 9500.0)
assert text.startswith("Peak 37.7 dBi") and "1.9° az × 1.9° el" in text and "first sidelobe -17.6 dB" in text, text
assert antenna_summary_text(AntennaSettings(model=MODEL_ISOTROPIC), None) == "Peak 0.0 dBi · beamwidth all-round"
assert "all-round az × 78.0° el" in antenna_summary_text(AntennaSettings(model=MODEL_DIPOLE), None)
assert antenna_summary_text(dish, None).startswith("Can't evaluate:")
assert antenna_summary_text(sector_antenna(None, None), None) == "Legacy sector antenna: all-round"
assert antenna_summary_text(sector_antenna(90.0, 120.0), None) == "Legacy sector antenna: 120° wide, facing 90°"

# AntennaForm round trips.
targets = [("SUT", "sut"), ("P1", "marker:7")]
form = AntennaForm(airborne=False, targets=targets, show_identity=True)
for settings in (default_antenna(), default_radar_antenna(), sector_antenna(90.0, 120.0), sector_antenna(None, None)):
    form.set_settings(settings)
    assert form.settings() == settings, (form.settings(), settings)
array = AntennaSettings(model=MODEL_PHASED_ARRAY, array_n_az=24, array_n_el=12, array_spacing_wl=0.6,
                        element_exponent=1.2, steer_limit_deg=50.0, efficiency=0.7, floor_db=50.0, scan=SCAN_TRACK,
                        target_ref="marker:7", az_deg=45.0, el_deg=10.0, frequency_mhz=3000.0)
form.set_settings(array)
assert form.settings() == array, form.settings()
sector_scan = AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=33.0, scan=SCAN_SECTOR, az_deg=90.0,
                              scan_width_deg=60.0, scan_period_s=4.0, scan_clockwise=False, frequency_mhz=9000.0)
form.set_settings(sector_scan)
assert form.settings() == sector_scan and form.peak_gain_checkbox.isChecked()

# Only the selected model's fields are shown.
form.set_settings(default_antenna())
assert {"diameter_m", "efficiency", "peak_gain_dbi", "floor_db"} <= form.visible_fields()
assert "beamwidth_az_deg" not in form.visible_fields() and "array_n_az" not in form.visible_fields()
form.size_combo.setCurrentIndex(form.size_combo.findData(SIZE_BEAMWIDTH))
assert "beamwidth_az_deg" in form.visible_fields() and "diameter_m" not in form.visible_fields()
form.model_combo.setCurrentIndex(form.model_combo.findData(MODEL_PHASED_ARRAY))
assert {"array_n_az", "array_n_el", "steer_limit_deg"} <= form.visible_fields()
assert "beamwidth_az_deg" not in form.visible_fields()
form.model_combo.setCurrentIndex(form.model_combo.findData(MODEL_SECTOR))
assert form.visible_fields() == set()
assert not form.group("sector").isHidden()
form.model_combo.setCurrentIndex(form.model_combo.findData(MODEL_GAUSSIAN))
assert form.group("sector").isHidden()

# Derived line follows the effective frequency: the radar's when given, else the form's own.
form.set_settings(default_antenna())
assert form.derived_label.text().startswith("Peak 37.7 dBi"), form.derived_label.text()
form.set_radar_frequency(3000.0)
assert form.effective_frequency() == 3000.0 and not form.frequency_spin.isEnabled()
assert form.derived_label.text().startswith("Peak 27.7 dBi"), form.derived_label.text()
form.set_radar_frequency(None)
assert form.frequency_spin.isEnabled() and form.effective_frequency() == 9500.0

# Validation: csc2 limits, an empty name, a File model with no pattern.
form.set_settings(AntennaSettings(model=MODEL_CSC2, csc2_el_min_deg=20.0, csc2_el_max_deg=10.0, frequency_mhz=9500.0))
form.set_identity("", True)
errors = form.validation_errors()
assert "csc2_el_min_deg" in errors and "name" in errors, errors
form.show_errors(errors)
form.set_identity("Antenna 1", True)
form.model_combo.setCurrentIndex(form.model_combo.findData(MODEL_FILE))
assert "pattern" in form.validation_errors()

# Import pattern: a good CSV is stored; a bad one shows the reader's message with its line number.
good = os.path.join(TMP, "grid.csv")
with open(good, "w", encoding="utf-8") as f:
    f.write("az_deg,el_deg,gain_dbi\n0,-10,4\n0,10,6\n90,-10,1\n90,10,2\n270,-10,0\n270,10,0\n")
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (good, ""))
changes = []
form.changed.connect(lambda: changes.append(1))
form.import_pattern()
assert changes and form.settings().pattern["format"] == "csv" and "pattern" not in form.validation_errors()
assert "grid" in form.pattern_label.text() or "csv" in form.pattern_label.text().lower(), form.pattern_label.text()
bad = os.path.join(TMP, "bad.csv")
with open(bad, "w", encoding="utf-8") as f:
    f.write("az,el,g\n0,0,1\n5,1\n")
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (bad, ""))
form.import_pattern()
assert "Line 3" in form.validation_errors()["pattern"], form.validation_errors()
assert form.settings().pattern["format"] == "csv", "a failed import keeps the previous pattern"
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
form.import_pattern()   # cancelled: nothing changes

# PatternPlot computes cuts, shows messages for sector and unevaluable antennas, and paints.
plot = PatternPlot()
plot.resize(420, 220)
plot.set_antenna(default_radar_antenna(), None)
assert plot.cuts["az"] and plot.message == ""
plot.set_marker_db(-12.0)
image = QImage(plot.size(), QImage.Format_ARGB32)
plot.render(image)
plot.set_antenna(sector_antenna(None, None), None)
assert plot.cuts == {} and "Sector" in plot.message
plot.set_antenna(default_antenna(), None)
assert plot.cuts == {} and plot.message.startswith("Can't draw"), plot.message
plot.render(image)
plot.set_antenna(None, None)
assert plot.message == "No antenna"
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_antenna_form_c2t8.py`
Expected: `ImportError: cannot import name 'pattern_cuts'`.

- [ ] **Step 3: `pattern_cuts` (patterns.py)**

Add at the end of `fgcore/antennas/patterns.py`:

```python
def pattern_cuts(s: AntennaSettings, frequency_mhz: float | None, step_deg: float = 1.0) -> dict[str, list[tuple[float, float]]]:
    """Two cuts through the beam's peak, for the pattern plot, as lists of
    (angle in degrees, gain relative to peak in dB, never below
    -floor_db). The boresight is azimuth 0 at the model's boresight
    elevation: csc2_el_min_deg for csc2 (its peak), 0 for every other
    model. "az" steps the target azimuth from -180 to +180 at that
    elevation. "el" steps the target elevation from -90 to +90 at azimuth
    0; for csc2 and the dipole, which read absolute elevation, the angle
    is the absolute elevation, and for every other model it equals the
    offset from boresight. Raises ValueError for a sector antenna and for
    a physical size with no frequency, as gain_dbi does."""
    peak = peak_gain_dbi(s, frequency_mhz)
    boresight_el = s.csc2_el_min_deg if s.model == MODEL_CSC2 else 0.0

    def relative(target_az: float, target_el: float) -> float:
        return max(gain_dbi(s, 0.0, boresight_el, target_az, target_el, frequency_mhz) - peak, -s.floor_db)

    az_steps = int(round(360.0 / step_deg))
    el_steps = int(round(180.0 / step_deg))
    return {
        "az": [(-180.0 + i * step_deg, relative(-180.0 + i * step_deg, boresight_el)) for i in range(az_steps + 1)],
        "el": [(-90.0 + i * step_deg, relative(0.0, -90.0 + i * step_deg)) for i in range(el_steps + 1)],
    }
```

`MODEL_CSC2` and `AntennaSettings` are already imported by `patterns.py` (Task 2).

- [ ] **Step 4: `antenna_summary_text`, `AntennaForm` and `PatternPlot` (attachment_forms.py)**

Add to the imports of `fgcore/gui/widgets/attachment_forms.py`:
- `import copy`.
- From PySide6: `QFileDialog`, `QSpinBox` (to the existing `PySide6.QtWidgets` import).
- From `fgcore.attachments.model`: `ANTENNA_FIELD_RANGES`, `ANTENNA_MODEL_LABELS`, `ANTENNA_MODELS`, `DEFAULT_ANTENNA_FREQUENCY_MHZ`, `MODEL_COSINE`, `MODEL_CSC2`, `MODEL_DIPOLE`, `MODEL_FILE`, `MODEL_GAUSSIAN`, `MODEL_HELIX`, `MODEL_ISOTROPIC`, `MODEL_PARABOLIC`, `MODEL_PHASED_ARRAY`, `MODEL_RECTANGULAR`, `MODEL_SECTOR`, `SCAN_FIXED`, `SCAN_ROTATING`, `SCAN_SECTOR`, `SCAN_TRACK`, `SIZE_BEAMWIDTH`, `SIZE_PHYSICAL`, `TARGET_SUT`, `UNSTEERED_MODELS`, `AntennaSettings`, `antenna_field_errors`, `antenna_sector`.
- `from fgcore.antennas.pattern_files import PatternFileError, read_csv, read_msi`.
- `from fgcore.antennas.patterns import beamwidths_deg, first_sidelobe_db, grating_lobe_warning, pattern_cuts, peak_gain_dbi`.

Update the module docstring's list of contents with one line each for `antenna_summary_text`, `AntennaForm` and `PatternPlot`.

Add after `SensorForm` (before `PdRangeGraph`):

```python
def antenna_summary_text(antenna: AntennaSettings, frequency_mhz: float | None) -> str:
    """One line describing an antenna (spec 3.1), for example
    "Peak 37.7 dBi · beamwidth 1.9° az × 1.9° el · first sidelobe -17.6 dB".
    A beamwidth of 360 degrees reads "all-round"; when both are all-round
    the line says just "beamwidth all-round". A sector antenna describes
    its sector instead. Values that can't be evaluated (a physical size
    with no frequency) give "Can't evaluate: <reason>"."""
    if antenna.model == MODEL_SECTOR:
        sector = antenna_sector(antenna)
        if sector is None:
            return "Legacy sector antenna: all-round"
        return f"Legacy sector antenna: {sector[1]:g}° wide, facing {sector[0]:g}°"
    try:
        peak = peak_gain_dbi(antenna, frequency_mhz)
        width_az, width_el = beamwidths_deg(antenna, frequency_mhz)
    except (ValueError, OverflowError, ZeroDivisionError, KeyError, TypeError) as exc:
        # KeyError/TypeError: a File model with no pattern imported yet.
        return f"Can't evaluate: {exc}"

    def width_text(width: float) -> str:
        return "all-round" if width >= 360.0 else f"{width:.1f}°"

    if width_az >= 360.0 and width_el >= 360.0:
        beam = "beamwidth all-round"
    else:
        beam = f"beamwidth {width_text(width_az)} az × {width_text(width_el)} el"
    parts = [f"Peak {peak:.1f} dBi", beam]
    sidelobe = first_sidelobe_db(antenna)
    if sidelobe is not None:
        parts.append(f"first sidelobe {sidelobe:.1f} dB")
    return " · ".join(parts)


# Every number field of the model group: (label, decimals, tooltip). Zero
# decimals means an integer field, edited in a QSpinBox; the others use a
# QDoubleSpinBox. Each spin's range is the field's ANTENNA_FIELD_RANGES
# entry, the same limits antenna_field_errors enforces on files.
_ANTENNA_NUMBER_FIELDS = {
    "peak_gain_dbi": ("Peak gain (dBi):", 1, "Gain at the centre of the beam."),
    "beamwidth_az_deg": ("Azimuth beamwidth (°):", 2, "Full width of the beam at -3 dB, side to side."),
    "beamwidth_el_deg": ("Elevation beamwidth (°):", 2, "Full width of the beam at -3 dB, up and down."),
    "diameter_m": ("Diameter (m):", 2, "Dish diameter."),
    "width_m": ("Width (m):", 2, "Aperture width; sets the azimuth beamwidth."),
    "height_m": ("Height (m):", 2, "Aperture height; sets the elevation beamwidth."),
    "efficiency": ("Efficiency:", 2, "Aperture efficiency, 0.05 to 1 (a typical dish is 0.55 to 0.7)."),
    "csc2_el_min_deg": ("Cosecant² from elevation (°):", 1, "Elevation of the beam's peak, where the csc² shape starts."),
    "csc2_el_max_deg": ("Cosecant² to elevation (°):", 1, "Elevation where the csc² shape ends; above it the gain is the floor."),
    "array_n_az": ("Elements across:", 0, "Number of elements in each row; sets the azimuth beam."),
    "array_n_el": ("Elements up:", 0, "Number of rows; sets the elevation beam."),
    "array_spacing_wl": ("Element spacing (λ):", 2,
                         "Distance between elements in wavelengths. Above about 0.5 λ, steering grows grating lobes."),
    "element_exponent": ("Element pattern exponent n:", 2,
                         "Each element's pattern is cosⁿ of the angle off the array face; it also sets the scan loss."),
    "steer_limit_deg": ("Steering limit (°):", 1, "Largest electronic steering angle off the array face, in each axis."),
    "helix_turns": ("Turns:", 0, "Number of helix turns N."),
    "helix_circumference_wl": ("Circumference (λ):", 2, "Helix circumference C in wavelengths (axial mode: 0.75 to 1.33)."),
    "helix_spacing_wl": ("Turn spacing (λ):", 2, "Distance between turns S in wavelengths."),
    "floor_db": ("Sidelobe floor (dB below peak):", 1, "No direction gets less gain than the peak minus this."),
}

# Which number fields each model's formula reads (spec 2.1), plus the
# sidelobe floor for every model that has sidelobes. The physical-size
# models (parabolic, rectangular, cosine) depend on size_mode and are in
# _SIZE_MODEL_FIELDS instead.
_MODEL_FIELDS = {
    MODEL_ISOTROPIC: (),
    MODEL_SECTOR: (),
    MODEL_GAUSSIAN: ("peak_gain_dbi", "beamwidth_az_deg", "beamwidth_el_deg", "floor_db"),
    MODEL_CSC2: ("peak_gain_dbi", "beamwidth_az_deg", "beamwidth_el_deg", "csc2_el_min_deg", "csc2_el_max_deg",
                 "floor_db"),
    MODEL_PHASED_ARRAY: ("array_n_az", "array_n_el", "array_spacing_wl", "element_exponent", "steer_limit_deg",
                         "efficiency", "floor_db"),
    MODEL_DIPOLE: ("floor_db",),
    MODEL_HELIX: ("helix_turns", "helix_circumference_wl", "helix_spacing_wl", "floor_db"),
    MODEL_FILE: ("floor_db",),
}
_RECTANGULAR_FIELDS = {
    SIZE_BEAMWIDTH: ("peak_gain_dbi", "beamwidth_az_deg", "beamwidth_el_deg", "efficiency", "floor_db"),
    SIZE_PHYSICAL: ("peak_gain_dbi", "width_m", "height_m", "efficiency", "floor_db"),
}
_SIZE_MODEL_FIELDS = {
    MODEL_PARABOLIC: {
        SIZE_BEAMWIDTH: ("peak_gain_dbi", "beamwidth_az_deg", "efficiency", "floor_db"),
        SIZE_PHYSICAL: ("peak_gain_dbi", "diameter_m", "efficiency", "floor_db"),
    },
    MODEL_RECTANGULAR: _RECTANGULAR_FIELDS,
    MODEL_COSINE: _RECTANGULAR_FIELDS,
}
_SCAN_CHOICES = (
    (SCAN_FIXED, "Fixed"), (SCAN_ROTATING, "Rotating"), (SCAN_SECTOR, "Sector scan"), (SCAN_TRACK, "Track a target"),
)
_SIZE_CHOICES = ((SIZE_BEAMWIDTH, "Beamwidths"), (SIZE_PHYSICAL, "Physical size"))
_PEAK_GAIN_DEFAULT_DBI = 30.0  # shown in the greyed-out peak spin while the gain is derived


class AntennaForm(QObject):
    """Every setting of one antenna (spec 3.1), built like RadarForm:
    groups of widgets that Properties windows place on their pages, plus
    settings() / set_settings() / validation_errors() and a changed
    signal for user edits.

    Groups: "identity" (name and Enabled; only with show_identity, for an
    Antenna attachment's own window), "frequency" (the frequency the
    antenna is evaluated at when no radar supplies one), "model" (the
    model dropdown, the size choice for parabolic/rectangular/cosine, only
    the selected model's own number fields, and Import pattern... for the
    File model), "derived" (the summary line from antenna_summary_text and
    the phased array's grating-lobe warning), "pointing" (scan mode and
    its fields; hidden for the dipole and sector, which don't point) and
    "sector" (the legacy facing and width; shown only for the sector
    model). airborne: azimuths are relative to the nose. targets: (label,
    target_ref) pairs for Track, C1's sensor target list."""

    changed = Signal()

    def __init__(self, airborne: bool, targets: list[tuple[str, str]], show_identity: bool = False, parent=None):
        super().__init__(parent)
        self._loading = False
        self._show_identity = show_identity
        self._radar_frequency: float | None = None
        self._pattern: dict | None = None
        self._pattern_error: str | None = None
        self._visible: set[str] = set()

        self.name_edit = QLineEdit()
        self._name_error = make_error_label()
        self.enabled_checkbox = QCheckBox("Enabled")
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip(
            "Marks the antenna as in use. Radars linked to it keep using it either way; "
            "turn the radar's Radiating off to silence it."
        )
        minimum, maximum = RF_FIELD_RANGES["frequency_mhz"]
        self.frequency_spin = make_spin(
            minimum, maximum, 1, DEFAULT_ANTENNA_FREQUENCY_MHZ,
            "Frequency the antenna's size, plot and summary are worked out at. A radar with real RF values "
            "uses its own frequency instead.",
        )
        self.model_combo = QComboBox()
        for model in ANTENNA_MODELS:
            self.model_combo.addItem(ANTENNA_MODEL_LABELS[model], model)
        self.model_combo.setToolTip("The pattern formula (spec section 2.1).")
        self.size_combo = QComboBox()
        for value, label in _SIZE_CHOICES:
            self.size_combo.addItem(label, value)
        self.size_combo.setToolTip("Give the beam as -3 dB beamwidths, or as the antenna's physical size.")
        self.peak_gain_checkbox = QCheckBox("Enter peak gain")
        self.peak_gain_checkbox.setToolTip("Off: the peak gain is worked out from the beamwidths or the size.")
        self._number_spins: dict[str, QDoubleSpinBox | QSpinBox] = {}
        for name, (label, decimals, tooltip) in _ANTENNA_NUMBER_FIELDS.items():
            low, high = ANTENNA_FIELD_RANGES[name]
            if decimals == 0:
                spin = QSpinBox()
                spin.setRange(int(low), int(high))
                spin.setToolTip(tooltip)
            else:
                spin = make_spin(low, high, decimals, low, tooltip)
            self._number_spins[name] = spin
        self._csc2_error = make_error_label()
        self.import_button = QPushButton("Import pattern...")
        self.import_button.setToolTip("Read an MSI Planet (.msi, .pln) or CSV antenna pattern file.")
        self.pattern_label = QLabel("No pattern imported")
        self.pattern_label.setWordWrap(True)
        self._pattern_error_label = make_error_label()
        self.derived_label = QLabel()
        self.derived_label.setWordWrap(True)
        self.grating_label = QLabel()
        self.grating_label.setObjectName("mutedLabel")
        self.grating_label.setWordWrap(True)

        self.scan_combo = QComboBox()
        for value, label in _SCAN_CHOICES:
            self.scan_combo.addItem(label, value)
        azimuth_tip = "relative to the aircraft's nose (0 = straight ahead)" if airborne else "compass bearing, 0 = north"
        self.az_spin = make_spin(-180.0, 360.0, 1, 0.0, f"Azimuth the beam points at, {azimuth_tip}. For a "
                                 "rotating antenna, where it points at scenario time 0; for a sector scan, the "
                                 "centre of the scan.")
        low, high = ANTENNA_FIELD_RANGES["el_deg"]
        self.el_spin = make_spin(low, high, 1, 0.0, "Elevation the beam points at, degrees above the horizon.")
        low, high = ANTENNA_FIELD_RANGES["scan_period_s"]
        self.period_spin = make_spin(low, high, 1, 10.0, "Time for one full rotation, or one full back-and-forth scan.")
        low, high = ANTENNA_FIELD_RANGES["scan_width_deg"]
        self.scan_width_spin = make_spin(low, high, 1, 90.0, "Full width of the sector scan, centred on Azimuth.")
        self.clockwise_checkbox = QCheckBox("Clockwise")
        self.clockwise_checkbox.setChecked(True)
        self.target_combo = QComboBox()
        for label, target_ref in targets:
            self.target_combo.addItem(label, target_ref)
        self.target_combo.setToolTip("What a tracking antenna points at.")
        self._pointing_note = QLabel("This antenna doesn't point anywhere: its pattern is the same in every azimuth.")
        self._pointing_note.setObjectName("mutedLabel")
        self._pointing_note.setWordWrap(True)
        self.facing_spin = make_spin(0.0, 359.9, 1, 0.0, f"Direction the sector faces, {azimuth_tip}.")
        self.sector_width_spin = make_spin(1.0, 360.0, 1, 360.0, "Full width of the sector. 360 = all-round.")

        self._groups = self._build_groups(airborne)

        self.import_button.clicked.connect(self.import_pattern)
        for widget_signal in (
            self.name_edit.textChanged, self.enabled_checkbox.toggled, self.frequency_spin.valueChanged,
            self.model_combo.currentIndexChanged, self.size_combo.currentIndexChanged,
            self.peak_gain_checkbox.toggled, self.scan_combo.currentIndexChanged, self.az_spin.valueChanged,
            self.el_spin.valueChanged, self.period_spin.valueChanged, self.scan_width_spin.valueChanged,
            self.clockwise_checkbox.toggled, self.target_combo.currentIndexChanged, self.facing_spin.valueChanged,
            self.sector_width_spin.valueChanged, *(spin.valueChanged for spin in self._number_spins.values()),
        ):
            widget_signal.connect(self._on_edit)
        self.set_settings(AntennaSettings())

    def _build_groups(self, airborne: bool) -> dict[str, QWidget]:
        groups = {}
        if self._show_identity:
            widget, form = form_widget()
            form.addRow("Name:", self.name_edit)
            form.addRow("", self._name_error)
            form.addRow("", self.enabled_checkbox)
            groups["identity"] = widget
        widget, form = form_widget()
        form.addRow("Frequency (MHz):", self.frequency_spin)
        groups["frequency"] = widget
        widget, self._model_form = form_widget()
        self._model_form.addRow("Model:", self.model_combo)
        self._model_form.addRow("Size given as:", self.size_combo)
        self._model_form.addRow("", self.peak_gain_checkbox)
        for name, (label, _decimals, _tooltip) in _ANTENNA_NUMBER_FIELDS.items():
            self._model_form.addRow(label, self._number_spins[name])
            if name == "csc2_el_min_deg":
                self._model_form.addRow("", self._csc2_error)
        self._model_form.addRow("", self.import_button)
        self._model_form.addRow("Pattern:", self.pattern_label)
        self._model_form.addRow("", self._pattern_error_label)
        groups["model"] = widget
        widget, form = form_widget()
        form.addRow("Derived:", self.derived_label)
        form.addRow("", self.grating_label)
        groups["derived"] = widget
        widget, self._pointing_form = form_widget()
        self._pointing_form.addRow("", self._pointing_note)
        self._pointing_form.addRow("Pointing:", self.scan_combo)
        self._pointing_form.addRow("Azimuth, relative to nose (°):" if airborne else "Azimuth (°):", self.az_spin)
        self._pointing_form.addRow("Elevation (°):", self.el_spin)
        self._pointing_form.addRow("Scan period (s):", self.period_spin)
        self._pointing_form.addRow("Scan width (°):", self.scan_width_spin)
        self._pointing_form.addRow("", self.clockwise_checkbox)
        self._pointing_form.addRow("Target:", self.target_combo)
        groups["pointing"] = widget
        widget, form = form_widget()
        form.addRow("Facing, relative to nose (°):" if airborne else "Facing (°):", self.facing_spin)
        form.addRow("Sector width (°):", self.sector_width_spin)
        groups["sector"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- behaviour ---------------------------------------------------------------

    def _on_edit(self, *_args) -> None:
        """Any widget edit: re-shows the right rows and the derived line,
        then emits changed (not while set_settings is loading values)."""
        if self._loading:
            return
        self._refresh()
        self.changed.emit()

    def _refresh(self) -> None:
        """Shows only the selected model's rows and the selected scan
        mode's rows, enables the peak gain spin only while Enter peak gain
        is ticked, and rewrites the derived line, the grating-lobe warning
        and the pattern label."""
        model = self.model_combo.currentData()
        size_mode = self.size_combo.currentData()
        fields = _SIZE_MODEL_FIELDS[model][size_mode] if model in _SIZE_MODEL_FIELDS else _MODEL_FIELDS[model]
        self._visible = set(fields)
        for name, spin in self._number_spins.items():
            self._model_form.setRowVisible(spin, name in self._visible)
        self._model_form.setRowVisible(self.size_combo, model in _SIZE_MODEL_FIELDS)
        self._model_form.setRowVisible(self.peak_gain_checkbox, "peak_gain_dbi" in self._visible)
        self._number_spins["peak_gain_dbi"].setEnabled(self.peak_gain_checkbox.isChecked())
        self._model_form.setRowVisible(self._csc2_error, model == MODEL_CSC2)
        for widget in (self.import_button, self.pattern_label, self._pattern_error_label):
            self._model_form.setRowVisible(widget, model == MODEL_FILE)
        if self._pattern is not None:
            self.pattern_label.setText(
                f"{self._pattern.get('name') or 'Unnamed'} ({self._pattern['format'].upper()}, "
                f"peak {self._pattern['peak_dbi']:.1f} dBi)"
            )
        else:
            self.pattern_label.setText("No pattern imported")
        set_field_error(self.import_button, self._pattern_error_label, self._pattern_error)

        points = model not in UNSTEERED_MODELS
        scan = self.scan_combo.currentData()
        self._pointing_form.setRowVisible(self._pointing_note, not points)
        rows = {
            self.scan_combo: points,
            self.az_spin: points and (scan != SCAN_TRACK or model == MODEL_PHASED_ARRAY),
            self.el_spin: points and (scan != SCAN_TRACK or model == MODEL_PHASED_ARRAY),
            self.period_spin: points and scan in (SCAN_ROTATING, SCAN_SECTOR),
            self.scan_width_spin: points and scan == SCAN_SECTOR,
            self.clockwise_checkbox: points and scan == SCAN_ROTATING,
            self.target_combo: points and scan == SCAN_TRACK,
        }
        for widget, visible in rows.items():
            self._pointing_form.setRowVisible(widget, visible)
        self._groups["sector"].setVisible(model == MODEL_SECTOR)

        settings = self.settings()
        self.derived_label.setText(antenna_summary_text(settings, self.effective_frequency()))
        warning = grating_lobe_warning(settings) if model == MODEL_PHASED_ARRAY else None
        self.grating_label.setText(warning or "")

    def import_pattern(self) -> None:
        """Import pattern...: asks for an MSI Planet (.msi, .pln) or CSV
        file and reads it with read_msi / read_csv (by extension: .csv is
        CSV, anything else MSI). A good file becomes the antenna's pattern;
        a bad one leaves the previous pattern in place and shows the
        reader's message (with its line number) under the button. A
        cancelled dialog changes nothing."""
        path, _filter = QFileDialog.getOpenFileName(
            None, "Import antenna pattern", "", "Antenna patterns (*.msi *.pln *.csv);;All files (*)",
        )
        if not path:
            return
        reader = read_csv if path.lower().endswith(".csv") else read_msi
        try:
            pattern = reader(path)
        except PatternFileError as exc:
            self._pattern_error = str(exc)
        else:
            self._pattern, self._pattern_error = pattern, None
        self._refresh()
        if not self._loading:
            self.changed.emit()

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

    def effective_frequency(self) -> float:
        """The frequency the antenna is evaluated at here: the radar's RF
        frequency when set_radar_frequency gave one (plan ruling 11), else
        this form's own frequency."""
        return self._radar_frequency if self._radar_frequency is not None else self.frequency_spin.value()

    def set_radar_frequency(self, frequency_mhz: float | None) -> None:
        """Called by a radar's form: its RF frequency while "Use real RF
        values" is on, None otherwise. While a radar frequency is set the
        form's own frequency is greyed out, because the radar's wins."""
        self._radar_frequency = frequency_mhz
        self.frequency_spin.setEnabled(frequency_mhz is None)
        self.frequency_spin.setToolTip(
            "Not used: the radar's own RF frequency sets this antenna's size and pattern."
            if frequency_mhz is not None else
            "Frequency the antenna's size, plot and summary are worked out at. A radar with real RF values "
            "uses its own frequency instead."
        )
        self._refresh()

    def visible_fields(self) -> set[str]:
        """Names of the model group's number fields shown for the selected
        model and size choice (for tests)."""
        return set(self._visible)

    def settings(self) -> AntennaSettings:
        """The form as AntennaSettings. Every number field is written,
        shown or not, so switching models back and forth keeps values.
        peak_gain_dbi is None while Enter peak gain is off. pattern is
        kept only for the File model. A sector antenna stores its facing
        and width (None and None for a 360 degree width, meaning
        all-round) and no frequency; every other model stores the form's
        frequency."""
        model = self.model_combo.currentData()
        settings = AntennaSettings(model=model, size_mode=self.size_combo.currentData(),
                                   scan=self.scan_combo.currentData())
        for name, spin in self._number_spins.items():
            setattr(settings, name, spin.value())
        if not self.peak_gain_checkbox.isChecked():
            settings.peak_gain_dbi = None
        settings.az_deg, settings.el_deg = self.az_spin.value(), self.el_spin.value()
        settings.scan_period_s, settings.scan_width_deg = self.period_spin.value(), self.scan_width_spin.value()
        settings.scan_clockwise = self.clockwise_checkbox.isChecked()
        settings.target_ref = self.target_combo.currentData() or TARGET_SUT
        settings.pattern = copy.deepcopy(self._pattern) if model == MODEL_FILE else None
        if model == MODEL_SECTOR:
            width = self.sector_width_spin.value()
            if width < 360.0:
                settings.sector_facing_deg, settings.sector_width_deg = self.facing_spin.value(), width
            settings.frequency_mhz = None
        else:
            settings.frequency_mhz = self.frequency_spin.value()
        return settings

    def set_settings(self, settings: AntennaSettings) -> None:
        """Shows settings. A missing frequency shows the default 9500 MHz,
        a derived peak gain shows Enter peak gain off, and an all-round
        sector shows facing 0 and width 360. A track target that isn't in
        the target list leaves the first target selected."""
        self._loading = True
        try:
            select_data(self.model_combo, settings.model)
            select_data(self.size_combo, settings.size_mode)
            for name, spin in self._number_spins.items():
                value = getattr(settings, name)
                if name == "peak_gain_dbi":
                    self.peak_gain_checkbox.setChecked(value is not None)
                    value = value if value is not None else _PEAK_GAIN_DEFAULT_DBI
                spin.setValue(value)
            select_data(self.scan_combo, settings.scan)
            self.az_spin.setValue(settings.az_deg)
            self.el_spin.setValue(settings.el_deg)
            self.period_spin.setValue(settings.scan_period_s)
            self.scan_width_spin.setValue(settings.scan_width_deg)
            self.clockwise_checkbox.setChecked(settings.scan_clockwise)
            select_data(self.target_combo, settings.target_ref)
            self.frequency_spin.setValue(
                settings.frequency_mhz if settings.frequency_mhz is not None else DEFAULT_ANTENNA_FREQUENCY_MHZ
            )
            sector = antenna_sector(settings)
            self.facing_spin.setValue(sector[0] if sector is not None else 0.0)
            self.sector_width_spin.setValue(sector[1] if sector is not None else 360.0)
            self._pattern = copy.deepcopy(settings.pattern)
            self._pattern_error = None
            self._refresh()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message: an empty name (identity group only),
        antenna_field_errors' rules on the form's settings (the spin boxes
        already stop out-of-range numbers, so in practice the csc2 limits
        and a File model with no pattern), and a failed pattern import."""
        errors = {}
        if self._show_identity and not self.name():
            errors["name"] = "Enter a name."
        errors.update(antenna_field_errors(self.settings()))
        if self._pattern_error and self.model_combo.currentData() == MODEL_FILE:
            errors["pattern"] = self._pattern_error
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        set_field_error(self._number_spins["csc2_el_min_deg"], self._csc2_error, errors.get("csc2_el_min_deg"))
        set_field_error(self.import_button, self._pattern_error_label, errors.get("pattern"))


class PatternPlot(QWidget):
    """Two polar cuts through an antenna's beam peak (spec 3.1), drawn
    with QPainter in the palette's text and highlight colours: the
    azimuth cut on the left (0 at the top, angles clockwise) and the
    elevation cut on the right (the horizon to the right of centre, +90
    at the top, -90 at the bottom). The radius is the gain relative to
    peak: 0 dB at the rim, -floor_db at the centre. A dashed circle marks
    -3 dB, so the main lobe's crossing of it shows the -3 dB beamwidth,
    and a dotted circle marks the gain toward the SUT when set_marker_db
    gives one. A sector antenna, an antenna that can't be evaluated or no
    antenna shows a one-line message instead. cuts holds pattern_cuts'
    lists and message the text shown instead of a plot (for tests)."""

    _STEP_DEG = 2.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 200)
        self.cuts: dict[str, list[tuple[float, float]]] = {}
        self.message = "No antenna"
        self._floor_db = 40.0
        self._marker_db: float | None = None

    def set_antenna(self, antenna: AntennaSettings | None, frequency_mhz: float | None) -> None:
        """Recomputes the two cuts (every 2 degrees) and repaints."""
        self.cuts, self.message = {}, ""
        if antenna is None:
            self.message = "No antenna"
        elif antenna.model == MODEL_SECTOR:
            self.message = "Sector antenna: full gain inside the sector, none outside it"
        else:
            try:
                self.cuts = pattern_cuts(antenna, frequency_mhz, self._STEP_DEG)
                self._floor_db = antenna.floor_db
            except (ValueError, OverflowError, ZeroDivisionError, KeyError, TypeError) as exc:
                self.message = f"Can't draw this pattern: {exc}"
        self.update()

    def set_marker_db(self, value: float | None) -> None:
        """The current gain toward the SUT, relative to peak (None hides
        the marker)."""
        self._marker_db = value
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        text_color = self.palette().color(QPalette.Text)
        curve_color = self.palette().color(QPalette.Highlight)
        painter.setPen(QPen(text_color, 1))
        if not self.cuts:
            painter.drawText(QRectF(self.rect()), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        radius = max(min(self.width() / 4.0, self.height() / 2.0) - 18.0, 10.0)
        centres = (QPointF(self.width() * 0.25, self.height() / 2.0 + 6.0),
                   QPointF(self.width() * 0.75, self.height() / 2.0 + 6.0))

        def scaled(rel_db: float) -> float:
            # 0 dB at the rim, -floor_db at the centre, clamped to the circle.
            return radius * min(max(1.0 + rel_db / self._floor_db, 0.0), 1.0)

        for centre, key, title in ((centres[0], "az", "Azimuth"), (centres[1], "el", "Elevation")):
            painter.setPen(QPen(text_color, 1))
            painter.drawEllipse(centre, radius, radius)
            painter.drawText(QPointF(centre.x() - radius, centre.y() - radius - 4.0), title)
            painter.setPen(QPen(text_color, 1, Qt.DashLine))
            r3 = scaled(-3.0)
            painter.drawEllipse(centre, r3, r3)
            if self._marker_db is not None:
                painter.setPen(QPen(text_color, 1, Qt.DotLine))
                rm = scaled(self._marker_db)
                painter.drawEllipse(centre, rm, rm)
            path = QPainterPath()
            for index, (angle, rel_db) in enumerate(self.cuts[key]):
                r = scaled(rel_db)
                theta = math.radians(angle)
                if key == "az":
                    point = QPointF(centre.x() + r * math.sin(theta), centre.y() - r * math.cos(theta))
                else:
                    point = QPointF(centre.x() + r * math.cos(theta), centre.y() - r * math.sin(theta))
                if index == 0:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
            painter.setPen(QPen(curve_color, 2))
            painter.drawPath(path)
        painter.setPen(QPen(text_color, 1))
        painter.drawText(QPointF(4.0, self.height() - 4.0),
                         f"Rim 0 dB, centre -{self._floor_db:g} dB, dashed -3 dB"
                         + (f", dotted SUT {self._marker_db:.1f} dB" if self._marker_db is not None else ""))
```

The test reads `isHidden()`, which `setVisible(False)` sets even before the widget is shown.

- [ ] **Step 5: Run the tests**

Run `python verify_antenna_form_c2t8.py`. Expected: `ALL_CHECKS_PASSED`.

Run from SCRATCH: `verify_patterns_c2t2.py`, `verify_attachment_forms_c1t7.py`, `verify_workspace_smoke_t16.py`. Expected: `ALL_CHECKS_PASSED` each. (The smoke test checks that new widget code calls no `setStyleSheet(`.)

- [ ] **Step 6: Commit**

```bash
git add fgcore/antennas/patterns.py fgcore/gui/widgets/attachment_forms.py
git commit -m "feat(antennas): AntennaForm (model fields, size, pointing, legacy sector, pattern import) and PatternPlot polar cuts

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Antenna Properties window and the radar's Embedded/Linked Antenna page

**Files:**
- Modify: `fgcore/gui/widgets/attachment_forms.py` (`RadarForm` antenna editor mode; `RadarPerformancePanel.update_from(..., antenna)`)
- Modify: `fgcore/gui/widgets/attachment_property_pages.py` (`AttachmentBinding` for antennas; `build_antenna_properties_window`; radar Antenna page)
- Modify: `fgcore/gui/main_window.py` (open Antenna Properties; pass antenna choices to radar windows)
- Test: `SCRATCH\verify_antenna_properties_c2t9.py`

**Interfaces:**
- Consumes:
  - Task 8: `AntennaForm`, `PatternPlot`, `antenna_summary_text`.
  - Task 7: `_apply_attachment -> bool`, `_antenna_name_taken`.
  - Task 6: `default_radar_antenna`.
  - Task 5: `range_at_pd(..., antenna)`, `pd_at_range(..., antenna)`, `antenna_frequency_mhz`.
- Produces:
  - `RadarForm(airborne, allow_none=False, show_identity=True, show_pointing=True, parent=None, *, antenna_targets=None, antenna_choices=None, resolve_antenna_name=None)`.
    - With `antenna_targets` set it is in **antenna editor mode**: `antenna_form` (AntennaForm), `source_combo` (None = Embedded, else an antenna name), `linked_label`, `linked_plot`, `embedded_plot`, `open_antenna_button`, signal `open_antenna_requested(str)`, `resolved_antenna() -> AntennaSettings | None`, and `refresh_links(latest: Attachment)`.
    - Otherwise `antenna_form` is None and the form keeps Task 1's sector fields.
  - `RadarPerformancePanel.update_from(settings, target_rcs_m2, target_label, antenna=None)`.
  - `AttachmentBinding.name_taken: Callable[[str], bool] | None`.
  - `build_antenna_properties_window(attachment, owner_label, airborne, targets, on_apply, parent=None)`, with the attributes `attachment_form`, `attachment_binding` and `pattern_plot`.
  - `build_radar_properties_window(..., parent=None, *, antenna_targets=None, antenna_choices=None, resolve_antenna_name=None)`, with the new attributes `pattern_plots` (a list of both plots) and `performance_target_rcs_m2`.
  - MainWindow: `_open_antenna_by_name(owner_marker_id, name)`.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_antenna_properties_c2t9.py` and copy it to the worktree root:

```python
"""C2 Task 9: Antenna Properties window; radar Antenna page Embedded/Linked; Transmitter gain; Performance."""
import math
import os
import sys
import tempfile
from dataclasses import replace
from datetime import datetime, timedelta, timezone

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import (
    MODEL_GAUSSIAN, MODEL_PARABOLIC, Attachment, AttachmentType, RadarSettings, default_antenna,
    default_radar_antenna, sector_antenna,
)
from fgcore.gui.widgets.attachment_forms import RadarForm
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.los.attachment_detection import range_at_pd
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C2", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
store = window._marker_store
mid = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "F1", 50.0, 10.0, None, None, None, None,
                               None, altitude_ft=0.0)
ant = store.add_attachment(Attachment(type=AttachmentType.ANTENNA, name="Antenna 1", owner_marker_id=mid,
                                      antenna=default_antenna()))
store.add_attachment(Attachment(type=AttachmentType.ANTENNA, name="Antenna 2", owner_marker_id=mid,
                                antenna=default_antenna()))
radar = store.add_attachment(Attachment(type=AttachmentType.RADAR, name="Radar 1", owner_marker_id=mid,
                                        radar=RadarSettings("Long-range search radar", None, default_radar_antenna())))
window._reload_attachments()

# Antenna Properties: four pages, a drawn pattern, the name rule as a field error.
window._open_attachment_properties(ant.id)
aw = window._properties_windows.window(("attachment", ant.id))
assert aw is not None and aw.page_paths() == [("Basic",), ("Model",), ("Pointing",), ("Pattern",)], aw.page_paths()
assert aw.pattern_plot.cuts and aw.pattern_plot.message == ""
form = aw.attachment_form
form.name_edit.setText("Antenna 2")
assert "name" in aw.attachment_binding.validation_errors()
assert not aw.apply()
form.name_edit.setText("Dish")
form.model_combo.setCurrentIndex(form.model_combo.findData(MODEL_GAUSSIAN))
assert aw.pattern_plot.cuts, "the plot follows the form"
assert aw.apply()
stored = window._attachment_by_id(ant.id)
assert stored.name == "Dish" and stored.antenna.model == MODEL_GAUSSIAN

# Radar window: embedded by default, the Transmitter gain follows the antenna's peak.
window._open_attachment_properties(radar.id)
rw = window._properties_windows.window(("attachment", radar.id))
rf = rw.attachment_form
assert rf.antenna_form is not None and rf.source_combo.currentData() is None
assert rf.antenna_form.settings() == default_radar_antenna()
assert [rf.source_combo.itemData(i) for i in range(rf.source_combo.count())] == [None, "Dish", "Antenna 2"]
rf.enable_rf_checkbox.setChecked(True)
assert not rf.antenna_gain_spin.isEnabled()
assert abs(rf.antenna_gain_spin.value() - 10 * math.log10(26000 / 9.0)) < 0.06, rf.antenna_gain_spin.value()
assert rf.antenna_form.effective_frequency() == rf.frequency_spin.value()
assert all(plot.cuts for plot in rw.pattern_plots[:1])

# Link to Dish: the summary and plot show the linked antenna; Apply stores the link.
rf.source_combo.setCurrentIndex(rf.source_combo.findData("Dish"))
assert rf.linked_label.text().startswith("Peak"), rf.linked_label.text()
assert rf.resolved_antenna() == window._attachment_by_id(ant.id).antenna
assert rw.apply()
stored_radar = window._attachment_by_id(radar.id)
assert stored_radar.radar.antenna_link == "Dish" and stored_radar.radar.antenna is None

# Performance follows the linked antenna.
settings = rf.settings()
expected = range_at_pd(settings, rw.performance_target_rcs_m2, 0.5, rf.resolved_antenna())
assert rw.performance_panel.values["range_pd50"].startswith(f"{expected:.1f} km"), rw.performance_panel.values

# An outside rename of Dish while the radar window is open: the window follows, so Apply keeps a valid link.
assert window._apply_attachment(replace(window._attachment_by_id(ant.id), name="Big dish"))
assert rf.source_combo.currentData() == "Big dish"
rf.enable_rf_checkbox.setChecked(False)
assert rw.apply()
assert window._attachment_by_id(radar.id).radar.antenna_link == "Big dish"

# Open antenna... raises the antenna's own window.
rf.open_antenna_button.click()
assert window._properties_windows.window(("attachment", ant.id)) is aw

# A sector radar keeps an editable gain and round-trips its sector.
sector_radar = store.add_attachment(Attachment(type=AttachmentType.RADAR, name="Radar 2", owner_marker_id=mid,
                                               radar=RadarSettings("Fire-control radar", None,
                                                                   sector_antenna(90.0, 120.0))))
window._reload_attachments()
window._open_attachment_properties(sector_radar.id)
sf = window._properties_windows.window(("attachment", sector_radar.id)).attachment_form
sf.enable_rf_checkbox.setChecked(True)
assert sf.antenna_gain_spin.isEnabled()
assert sf.antenna_form.settings() == sector_antenna(90.0, 120.0)

# The Add Emitter dialog's RadarForm has no antenna editor (plan ruling 10).
assert RadarForm(airborne=False, allow_none=True).antenna_form is None
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_antenna_properties_c2t9.py`
Expected: `AttributeError` (the antenna window doesn't open yet, or `page_paths` fails on None).

- [ ] **Step 3: `RadarForm` antenna editor mode (attachment_forms.py)**

Add `from typing import Callable` and import `default_radar_antenna` from the model.

**Constructor.** Add keyword-only parameters after `parent`: `*, antenna_targets: list[tuple[str, str]] | None = None, antenna_choices: Callable[[], list[str]] | None = None, resolve_antenna_name: Callable[[str], AntennaSettings | None] | None = None`. Add the signal `open_antenna_requested = Signal(str)` next to `changed`. Extend the class docstring:

> antenna_targets (a radar's Properties window): antenna editor mode. The Antenna page offers Embedded (a full AntennaForm and its plot) or Linked to one of the owner's antennas (antenna_choices() gives their names, resolve_antenna_name(name) their current settings; the page shows that antenna's summary and plot read-only, plus Open antenna...). The facing/sector spins are then not built; the AntennaForm's sector group replaces them. Without antenna_targets (the Add Emitter dialog) the antenna stays a sector antenna built from Facing and Sector width (plan ruling 10).

At the very start of `__init__` after `super().__init__(parent)`, set:

```python
        self.antenna_form: AntennaForm | None = None
        self._antenna_choices = antenna_choices or (lambda: [])
        self._resolve_antenna_name = resolve_antenna_name or (lambda _name: None)
        if antenna_targets is not None:
            show_pointing = False
```

After the line `self._on_rf_enabled_toggled(False)` and before `self._groups = self._build_groups()`, build the editor widgets:

```python
        if antenna_targets is not None:
            self.antenna_form = AntennaForm(airborne, antenna_targets, show_identity=False, parent=self)
            self.source_combo = QComboBox()
            self.source_combo.setToolTip(
                "Embedded: this radar's own antenna. Linked: use one of this platform's Antenna "
                "attachments; editing that antenna changes every radar linked to it."
            )
            self.linked_label = QLabel()
            self.linked_label.setWordWrap(True)
            self._link_error = make_error_label()
            self.linked_plot = PatternPlot()
            self.embedded_plot = PatternPlot()
            self.open_antenna_button = QPushButton("Open antenna...")
            self.open_antenna_button.clicked.connect(
                lambda: self.open_antenna_requested.emit(self.source_combo.currentData() or "")
            )
            self._fill_source_combo(None)
            self.source_combo.currentIndexChanged.connect(self._on_source_changed)
            self.antenna_form.changed.connect(self._on_antenna_edited)
```

**Groups.** In `_build_groups`, replace the antenna group block with:

```python
        if self.antenna_form is not None:
            groups["antenna"] = self._build_antenna_editor()
        else:
            widget, form = form_widget()
            form.addRow("Gain (dBi):", self.antenna_gain_spin)
            if self.facing_spin is not None:
                form.addRow(self._facing_label, self.facing_spin)
                form.addRow("Sector width (°):", self.sector_width_spin)
            groups["antenna"] = widget
```

and in the transmitter group, after the peak power row, add `if self.antenna_form is not None: form.addRow("Antenna gain (dBi):", self.antenna_gain_spin)`.

Add the editor builder and the behaviour methods to RadarForm:

```python
    def _build_antenna_editor(self) -> QWidget:
        """The Antenna page in editor mode: the source choice, then either
        the embedded AntennaForm's groups and plot or the linked antenna's
        summary, plot and Open antenna... button."""
        source_row, source_form = form_widget()
        source_form.addRow("Antenna:", self.source_combo)
        source_form.addRow("", self._link_error)
        self._embedded_box = QWidget()
        embedded_layout = QVBoxLayout(self._embedded_box)
        embedded_layout.setContentsMargins(0, 0, 0, 0)
        for name in ("model", "frequency", "derived", "pointing", "sector"):
            embedded_layout.addWidget(self.antenna_form.group(name))
        embedded_layout.addWidget(self.embedded_plot)
        self._linked_box = QWidget()
        linked_layout = QVBoxLayout(self._linked_box)
        linked_layout.setContentsMargins(0, 0, 0, 0)
        linked_layout.addWidget(self.linked_label)
        linked_layout.addWidget(self.linked_plot)
        linked_layout.addWidget(self.open_antenna_button, alignment=Qt.AlignLeft)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(source_row)
        layout.addWidget(self._embedded_box)
        layout.addWidget(self._linked_box)
        layout.addStretch(1)
        self._show_source()
        return body

    def _fill_source_combo(self, selected: str | None) -> None:
        """Embedded first, then "Linked to <name>" for each of the owner's
        antennas; selects selected (None = Embedded), or Embedded when that
        antenna is gone."""
        self.source_combo.blockSignals(True)
        try:
            self.source_combo.clear()
            self.source_combo.addItem("Embedded (this radar's own antenna)", None)
            for name in self._antenna_choices():
                self.source_combo.addItem(f"Linked to {name}", name)
            select_data(self.source_combo, selected)
        finally:
            self.source_combo.blockSignals(False)
        if hasattr(self, "_embedded_box"):
            self._show_source()

    def _show_source(self) -> None:
        """Shows the embedded or the linked part of the page, refreshes the
        linked summary and both plots, and updates the Transmitter gain."""
        link = self.source_combo.currentData()
        self._embedded_box.setVisible(link is None)
        self._linked_box.setVisible(link is not None)
        frequency = self.antenna_form.effective_frequency()
        if link is not None:
            linked = self._resolve_antenna_name(link)
            self.linked_label.setText(
                antenna_summary_text(linked, frequency) if linked is not None
                else f"The antenna '{link}' no longer exists."
            )
            self.linked_plot.set_antenna(linked, frequency)
        self.embedded_plot.set_antenna(self.antenna_form.settings(), frequency)
        self._sync_antenna_gain()

    def _on_source_changed(self, _index: int) -> None:
        self._show_source()
        self._emit_changed()

    def _on_antenna_edited(self) -> None:
        self._show_source()
        self._emit_changed()

    def resolved_antenna(self) -> AntennaSettings | None:
        """The antenna this form's radar would use: the embedded form's
        settings, or the linked antenna's current settings (None when it no
        longer exists). The sector antenna from Facing/Sector width outside
        editor mode."""
        if self.antenna_form is None:
            settings = self.settings()
            return settings.antenna if settings is not None else None
        link = self.source_combo.currentData()
        return self.antenna_form.settings() if link is None else self._resolve_antenna_name(link)

    def refresh_links(self, applied_link: str | None, latest: RadarSettings) -> None:
        """Called when attachments changed anywhere (through
        AttachmentBinding.refresh_from_store). applied_link is the link
        this window last loaded or applied; latest is the radar's stored
        settings now. Re-reads the owner's antenna names. While the window
        still shows applied_link (the user hasn't picked another source
        here), it adopts the stored source: an antenna renamed elsewhere
        re-points the choice to the new name, and an antenna deleted
        elsewhere (which gave the radar an embedded copy) switches to
        Embedded showing that copy. A source the user picked here is kept
        while its antenna still exists, else Embedded."""
        if self.antenna_form is None:
            return
        current = self.source_combo.currentData()
        follow = current == applied_link
        self._loading = True
        try:
            self._fill_source_combo(latest.antenna_link if follow else current)
            if follow and applied_link is not None and latest.antenna_link is None and latest.antenna is not None:
                self.antenna_form.set_settings(latest.antenna)
            self._show_source()
        finally:
            self._loading = False

    def _sync_antenna_gain(self) -> None:
        """Spec 1.3: for every antenna model except sector, the Transmitter
        page's Antenna gain is read-only and shows the antenna's derived
        peak (the radar's detection uses the antenna, not this field). For
        a sector antenna it is editable while Use real RF values is on."""
        if self.antenna_form is None:
            return
        antenna = self.resolved_antenna()
        if antenna is None or antenna.model == MODEL_SECTOR:
            self.antenna_gain_spin.setEnabled(self.enable_rf_checkbox.isChecked())
            return
        self.antenna_gain_spin.setEnabled(False)
        try:
            self.antenna_gain_spin.setValue(peak_gain_dbi(antenna, self.antenna_form.effective_frequency()))
            self.antenna_gain_spin.setToolTip("Set by the antenna: its peak gain.")
        except (ValueError, OverflowError, ZeroDivisionError):
            self.antenna_gain_spin.setToolTip("Set by the antenna, which can't be evaluated yet.")
```

**Frequency.** Add this slot:

```python
    def _push_radar_frequency(self, *_args) -> None:
        """Tells the embedded AntennaForm the radar's RF frequency while
        Use real RF values is on (it then wins over the antenna's own,
        plan ruling 11), and refreshes the page."""
        if self.antenna_form is None:
            return
        rf_on = self.enable_rf_checkbox.isChecked()
        self.antenna_form.set_radar_frequency(self.frequency_spin.value() if rf_on else None)
        if hasattr(self, "_embedded_box"):
            self._show_source()
```

Connect it in `__init__` right after the existing `self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)` line, so it runs after that slot has re-enabled the RF spins: `self.enable_rf_checkbox.toggled.connect(self._push_radar_frequency)` and `self.frequency_spin.valueChanged.connect(self._push_radar_frequency)`.

**settings() / set_settings().** In editor mode:

```python
        if self.antenna_form is not None:
            link = self.source_combo.currentData()
            if link is None:
                return RadarSettings(preset_id, self.rf_params(), self.antenna_form.settings(), None)
            return RadarSettings(preset_id, self.rf_params(), None, link)
```

(before Task 1's sector branch). In `set_settings`, in editor mode, replace the facing/sector block with:

```python
            if self.antenna_form is not None:
                self._fill_source_combo(settings.antenna_link if settings is not None else None)
                embedded = settings.antenna if settings is not None and settings.antenna is not None else None
                self.antenna_form.set_settings(embedded if embedded is not None else default_radar_antenna())
                self._push_radar_frequency()
```

**Validation.** In `validation_errors`, in editor mode, add the embedded form's errors when Embedded is selected (`errors.update(self.antenna_form.validation_errors())`) and, when Linked, `errors["antenna_link"] = "That antenna no longer exists."` if `self._resolve_antenna_name(link)` is None. In `show_errors`, add `self.antenna_form.show_errors(errors)` and `set_field_error(self.source_combo, self._link_error, errors.get("antenna_link"))` in editor mode.

**Performance.** Change `RadarPerformancePanel.update_from` to `update_from(self, settings, target_rcs_m2, target_label, antenna=None)`, pass `antenna` to every `range_at_pd` / `pd_at_range` call, and add `AttributeError` to the exception list (a linked radar whose antenna no longer exists passes None, and `range_at_pd` then falls back to `radar.antenna`, which is None for a linked radar). Add to its docstring: "antenna: the radar's resolved antenna (a linked radar's Antenna); None uses the embedded one."

- [ ] **Step 4: Property pages (attachment_property_pages.py)**

Import `AntennaForm`, `PatternPlot` from `attachment_forms`, and `Callable` is already imported.

In `AttachmentBinding`:
- Add `self.name_taken: Callable[[str], bool] | None = None` in `__init__` with the comment "Set by MainWindow for an Antenna: True when another antenna on the owner already has this name (spec 1.3)".
- Add a helper and use it in `_load` and `apply`:

```python
    @staticmethod
    def _settings_of(attachment: Attachment):
        """The attachment's own settings object: radar, sensor or antenna."""
        return {
            AttachmentType.RADAR: attachment.radar, AttachmentType.SENSOR: attachment.sensor,
            AttachmentType.ANTENNA: attachment.antenna,
        }[attachment.type]
```

- `_load`: `self._form.set_settings(self._settings_of(self._attachment))`.
- `validation_errors`: start from `self._form.validation_errors()`, then add `errors["name"] = "Another antenna on this platform already has this name."` when `self.name_taken` is set, the form's name is non-empty, and `self.name_taken(self._form.name())` is True.
- `apply`:

```python
    def apply(self) -> None:
        kind = self._attachment.type
        settings = self._form.settings()
        edited = replace(
            self._attachment, name=self._form.name(), enabled=self._form.is_enabled(),
            radar=settings if kind is AttachmentType.RADAR else None,
            sensor=settings if kind is AttachmentType.SENSOR else None,
            antenna=settings if kind is AttachmentType.ANTENNA else None,
        )
        if self._on_apply(edited) is False:
            return
        self._attachment = edited
        self._identity_edited = False
        self.set_dirty(False)
```

- `refresh_from_store`: for a radar in antenna editor mode, before adopting name and enabled, call the form and adopt the stored antenna source into the last-applied copy, so Cancel/revert can't bring back a stale link:

```python
        if latest.type is AttachmentType.RADAR and getattr(self._form, "antenna_form", None) is not None:
            self._form.refresh_links(self._attachment.radar.antenna_link, latest.radar)
            self._attachment = replace(self._attachment, radar=replace(
                self._attachment.radar, antenna=latest.radar.antenna, antenna_link=latest.radar.antenna_link))
```

  Update its docstring: "...and, for a radar, the owner's antenna names and its stored antenna source (RadarForm.refresh_links), so an antenna renamed or deleted elsewhere isn't written back under its old name."

Add after `build_radar_properties_window`:

```python
def build_antenna_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    on_apply: ApplyAttachment, parent=None,
) -> PropertiesWindow:
    """An Antenna attachment's Properties (spec 3.2): Basic (name,
    Enabled, frequency), Model (the model and its fields, the legacy
    sector fields for the sector model), Pointing, and Pattern (the polar
    plot and the derived line), one AntennaForm committed by one
    AttachmentBinding. The plot follows the form as it is edited."""
    form = AntennaForm(airborne=airborne, targets=targets, show_identity=True)
    binding = AttachmentBinding(form, attachment, on_apply)
    plot = PatternPlot()

    def update_plot() -> None:
        plot.set_antenna(form.settings(), form.effective_frequency())

    form.changed.connect(update_plot)
    update_plot()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("frequency")), binding),
        PropertyPage(("Model",), _stack(form.group("model"), form.group("sector")), binding),
        PropertyPage(("Pointing",), form.group("pointing"), binding),
        PropertyPage(("Pattern",), _stack(plot, form.group("derived")), binding,
                     note="The plot follows this window's current values, before Apply."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.pattern_plot = plot
    return window
```

Change `build_radar_properties_window`:
- Its signature gains `*, antenna_targets=None, antenna_choices=None, resolve_antenna_name=None` after `parent=None`; they are passed to `RadarForm(...)`.
- `update_performance` calls `performance.update_from(settings, target_rcs_m2, target_label, form.resolved_antenna())`.
- Set `window.performance_target_rcs_m2 = target_rcs_m2` and `window.pattern_plots = [form.embedded_plot, form.linked_plot] if form.antenna_form is not None else []`.
- Update the module docstring: add "Antenna: Basic, Model, Pointing, Pattern - one AntennaForm" and "the radar's Antenna page offers Embedded or Linked (spec 3.2)".

- [ ] **Step 5: MainWindow wiring (main_window.py)**

- Remove Task 1's guard that skipped opening Properties for an ANTENNA attachment.
- In `_build_attachment_window_body`, compute `targets` before the type branches (the same list the sensor branch builds now) and add the antenna branch first:

```python
        if attachment.type is AttachmentType.ANTENNA:
            return build_antenna_properties_window(
                attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                self._apply_attachment, self,
            )
```

- In the radar branch, pass:

```python
                antenna_targets=targets,
                antenna_choices=lambda: [a.name for a in self._attachments_by_owner.get(owner, [])
                                         if a.type is AttachmentType.ANTENNA],
                resolve_antenna_name=lambda name: next(
                    (a.antenna for a in self._attachments_by_owner.get(owner, [])
                     if a.type is AttachmentType.ANTENNA and a.name == name), None),
```

- In `_build_attachment_properties_window`, after `binding.fetch = ...`:

```python
        if attachment.type is AttachmentType.ANTENNA:
            binding.name_taken = lambda name: self._antenna_name_taken(attachment.owner_marker_id, name, attachment.id)
        form = window.attachment_form
        if attachment.type is AttachmentType.RADAR and form.antenna_form is not None:
            form.open_antenna_requested.connect(
                lambda name: self._open_antenna_by_name(attachment.owner_marker_id, name)
            )
```

- Add:

```python
    def _open_antenna_by_name(self, owner_marker_id: int | None, name: str) -> None:
        """A radar window's Open antenna...: opens (or raises) the
        Properties of the owner's Antenna called name."""
        for attachment in self._attachments_by_owner.get(owner_marker_id, []):
            if attachment.type is AttachmentType.ANTENNA and attachment.name == name:
                self._open_attachment_properties(attachment.id)
                return
```

- Update `_build_attachment_properties_window`'s docstring: "Builds a radar, sensor or antenna Properties window ...".

- [ ] **Step 6: Run the tests**

Run `python verify_antenna_properties_c2t9.py`. Expected: `ALL_CHECKS_PASSED`.

Run from SCRATCH: `verify_antenna_form_c2t8.py`, `verify_attachment_forms_c1t7.py`, `verify_attachment_properties_c1t8.py`, `verify_antenna_links_c2t7.py`, `verify_workspace_smoke_t16.py`. Expected: `ALL_CHECKS_PASSED` each. A C1 script that reads the radar window's facing/sector spins needs its SCRATCH copy updated to the AntennaForm's sector fields (`form.antenna_form.facing_spin` / `sector_width_spin`, with the model set to sector); list any such change in the report. Then run the regression comparison from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/widgets/attachment_forms.py fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/main_window.py
git commit -m "feat(antennas): Antenna Properties window; radar Antenna page embeds or links an antenna, Transmitter gain follows the antenna, Performance uses it

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Insert Antenna, Object Browser antenna rows and links, Attachments page

**Files:**
- Create: `fgcore/gui/icons/antenna.svg`
- Modify: `fgcore/gui/widgets/insert_object_dialog.py`
- Modify: `fgcore/gui/widgets/object_browser_panel.py`
- Modify: `fgcore/gui/widgets/attachment_property_pages.py` (`AttachmentsPage`)
- Modify: `fgcore/gui/main_window.py` (Insert menu entry, docstrings)
- Test: `SCRATCH\verify_insert_antenna_c2t10.py`

**Interfaces:**
- Consumes:
  - Task 1: `default_attachment(AttachmentType.ANTENNA, ...)` gives "Antenna N" holding `default_antenna()`.
  - Task 7: `_attach_copy`, `_copy_attachment` / `_paste_attachment`, `_save_attachment_to_library`.
  - Task 9: Antenna Properties opens through `_open_attachment_properties`.
- Produces:
  - The Insert window lists Antenna under Radar and Sensor, with Insert Default, Define Properties and From File....
  - Insert menu entry "Antenna...".
  - Object Browser:
    - Antenna rows use the `antenna` icon.
    - A linked radar's row reads "Radar 1 → Main dish".
    - Platform/SUT menus gain "Insert Antenna".
    - An antenna's on/off entry reads "Enabled".
  - `AttachmentsPage`:
    - An "Add Antenna" button.
    - A linked radar's list text ends "→ <antenna>".

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_insert_antenna_c2t10.py` and copy it to the worktree root:

```python
"""C2 Task 10: Insert Antenna (default / define / from file), Object Browser and Attachments page antenna rows."""
import os
import sys
import tempfile
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments import library as attachment_library
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings, default_antenna
from fgcore.gui.icons import icon
from fgcore.gui.widgets.insert_object_dialog import (
    ATTACH_METHODS, METHOD_ATTACH_DEFAULT, METHOD_ATTACH_DEFINE, METHOD_ATTACH_FILE, InsertObjectDialog,
)
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

assert not icon("antenna").isNull()

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C2", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
mid = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "F1", 50.0, 10.0, None, None, None, None,
                               None, altitude_ft=0.0)
p2 = window._on_emitter_added(28.70, 77.40, MarkerKind.EMITTER_STATIC, "F2", 50.0, 10.0, None, None, None, None,
                              None, altitude_ft=0.0)

# Insert window: Antenna is offered with the three attach methods.
dialog = InsertObjectDialog([], (28.6, 77.2), None, window, attach_targets=[("SUT", SUT_OBJECT_ID), ("F1", mid)],
                            initial_owner=mid, initial_attachment_type=AttachmentType.ANTENNA)
assert dialog.selected_attachment_type() is AttachmentType.ANTENNA
dialog.close()

# Insert Default: "Antenna 1" holding the default dish, no window opened.
first = window._insert_attachment(AttachmentType.ANTENNA, METHOD_ATTACH_DEFAULT, mid)
assert first.name == "Antenna 1" and first.antenna == default_antenna()
assert window._properties_windows.window(("attachment", first.id)) is None
# Define Properties: "Antenna 2", its Properties window opens.
second = window._insert_attachment(AttachmentType.ANTENNA, METHOD_ATTACH_DEFINE, mid)
assert second.name == "Antenna 2" and window._properties_windows.window(("attachment", second.id)) is not None

# Save to Library, then From File onto the SUT.
attachment_library.LIBRARY_DIR = Path(TMP) / "library"
path = Path(TMP) / "library" / "dish.fcatt.json"
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(path), ""))
window._save_attachment_to_library(first.id)
loaded = attachment_library.load_from_file(path)
assert loaded.type is AttachmentType.ANTENNA and loaded.antenna == default_antenna()
on_sut = window._insert_attachment(AttachmentType.ANTENNA, METHOD_ATTACH_FILE, SUT_OBJECT_ID, loaded)
assert on_sut.owner_marker_id is None and on_sut.antenna == default_antenna()
# The Insert window refuses an antenna file while Radar is selected.
dialog = InsertObjectDialog([], (28.6, 77.2), None, window, attach_targets=[("SUT", SUT_OBJECT_ID)],
                            initial_owner=SUT_OBJECT_ID, initial_attachment_type=AttachmentType.RADAR)
dialog._file_edit.setText(str(path))
assert not dialog._load_chosen_file()
dialog.close()

# Object Browser: antenna icon, a linked radar shows its antenna, menus offer Insert Antenna / Enabled.
radar = window._marker_store.add_attachment(Attachment(
    type=AttachmentType.RADAR, name="Radar 1", owner_marker_id=mid,
    radar=RadarSettings("Long-range search radar", None, None, "Antenna 1")))
window._reload_attachments()
browser = window._object_browser_panel
assert browser.attachment_item(radar.id).text(0) == "Radar 1 → Antenna 1", browser.attachment_item(radar.id).text(0)
assert browser.attachment_item(first.id).text(0) == "Antenna 1"
platform_menu = browser._context_menu_for(browser._object_items[mid])
assert "Insert Antenna" in [a.text() for a in platform_menu.actions()]
antenna_menu = browser._context_menu_for(browser.attachment_item(first.id))
assert "Enabled" in [a.text() for a in antenna_menu.actions()]
# Renaming the antenna updates the radar's row (the browser rebuilds on a link change).
window._apply_attachment(replace(first, name="Main dish"))
assert browser.attachment_item(radar.id).text(0) == "Radar 1 → Main dish", browser.attachment_item(radar.id).text(0)

# Insert Antenna from the browser menu lands on the platform.
before = len(window._attachments_by_owner[mid])
next(a for a in platform_menu.actions() if a.text() == "Insert Antenna").trigger()
assert len(window._attachments_by_owner[mid]) == before + 1
assert window._attachments_by_owner[mid][-1].type is AttachmentType.ANTENNA

# Attachments page: an Add Antenna button, linked radars show their antenna.
page = window._make_attachments_page(mid)
buttons = {b.text(): b for b in page.findChildren(QPushButton)}
assert "Add Antenna" in buttons
texts = [page._list.item(i).text() for i in range(page._list.count())]
assert "Radar - Radar 1 → Main dish" in texts, texts
count = len(window._attachments_by_owner[mid])
buttons["Add Antenna"].click()
assert len(window._attachments_by_owner[mid]) == count + 1

# Copy an antenna and paste it on another platform.
window._copy_attachment(first.id)
window._paste_attachment(p2)
assert [a.name for a in window._attachments_by_owner[p2]] == ["Main dish"]
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_insert_antenna_c2t10.py`
Expected: `AssertionError` on `assert not icon("antenna").isNull()`.

- [ ] **Step 3: The antenna icon**

Create `fgcore/gui/icons/antenna.svg`: a dish on a stand, in the same stroke style and colour as `radar.svg`:

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#dce6ef" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6a11 11 0 0 0 14 14z"/><path d="M11 13l5-5"/><circle cx="17" cy="7" r="1.4" fill="#dce6ef" stroke="none"/><path d="M8 17l-3 5h8l-2-3"/></svg>
```

- [ ] **Step 4: Insert window and Insert menu**

In `insert_object_dialog.py`:
- Add `(AttachmentType.ANTENNA, "Antenna", "antenna")` to `_ATTACHED_TYPES`, after Sensor.
- Reword the three `_ATTACH_METHOD_ROWS` descriptions:
  - Insert Default: "Attach a default radar, sensor or antenna (a radar or sensor uses the platform type's Platform Library defaults). Properties don't open."
  - Define Properties: unchanged.
  - From File...: "Attach a copy of a saved radar, sensor or antenna (*.fcatt.json) from the attachment library."
- Update the class docstring's "the Radar and Sensor attachment types" to "the Radar, Sensor and Antenna attachment types", and the `select_attachment_type` / `initial_attachment_type` docstrings to name Antenna.

In `main_window.py`, add `(AttachmentType.ANTENNA, "Antenna", "antenna")` to the Insert menu's attachment loop (after Sensor), and update `_insert_attachment`'s and `_add_attachment`'s docstrings: "an attached Radar, Sensor or Antenna" / "Insert Default / Define Properties / Add Radar / Add Sensor / Add Antenna: a default radar, sensor or antenna (default_attachment)".

- [ ] **Step 5: Object Browser (object_browser_panel.py)**

- Add a module helper used by the browser and by the Attachments page:

```python
def attachment_row_text(attachment: Attachment) -> str:
    """An attachment's row text: its name, then " → <antenna>" for a
    radar linked to an Antenna attachment (spec 3.4), then " (off)" when
    it is switched off."""
    text = attachment.name
    if attachment.type is AttachmentType.RADAR and attachment.radar.antenna_link is not None:
        text += f" → {attachment.radar.antenna_link}"
    return text if attachment.enabled else f"{text} (off)"
```

- In `_add_attachment_rows`, use `row text = attachment_row_text(attachment)`.
- In `_structure_of`'s `attachments_of`, add the link to each tuple, so a rename of the linked antenna rebuilds the row: `(a.id, a.type, a.name, a.enabled, a.radar.antenna_link if a.radar is not None else None)`.
- In `_context_menu_for`, after "Insert Sensor", add:

```python
            menu.addAction(icon("antenna"), "Insert Antenna").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "antenna"))
```

  and change the Paste tooltip to "Copy a radar, sensor or antenna first (right-click it > Copy)".
- In `_attachment_menu`, the toggle text becomes:

```python
        toggle_text = {AttachmentType.RADAR: "Radiating", AttachmentType.SENSOR: "Active"}.get(attachment.type, "Enabled")
```

- Update the docstrings that list "Insert Radar, Insert Sensor" and "Radiating or Active" to include "Insert Antenna" and "Enabled (antenna)", and the module docstring's "the radar or sensor icon" to "the radar, sensor or antenna icon; a linked radar also names its antenna".

Check that MainWindow's handler for `attachment_insert_requested` turns the string into `AttachmentType(type_value)`. It does for "radar"/"sensor"; "antenna" is `AttachmentType.ANTENNA.value`.

- [ ] **Step 6: Attachments page (attachment_property_pages.py)**

In `AttachmentsPage.__init__`, add after `add_sensor`:

```python
        add_antenna = QPushButton(icon("antenna"), "Add Antenna")
        add_antenna.clicked.connect(lambda: self.add_requested.emit(AttachmentType.ANTENNA.value))
```

and include it in the button row after `add_sensor`. In `reload`, build the text as `f"{attachment.type.display_name} - {attachment_row_text(attachment)}"`, importing `attachment_row_text` from `object_browser_panel`. Remove the separate `(off)` handling there, because `attachment_row_text` adds it. Update the class docstring: "with Add Radar, Add Sensor, Add Antenna, Remove and Properties...; a linked radar's row names its antenna".

- [ ] **Step 7: Run the tests**

Run `python verify_insert_antenna_c2t10.py`. Expected: `ALL_CHECKS_PASSED`.

Run from SCRATCH: `verify_insert_attachments_c1t10.py`, `verify_browser_library_c1t9.py`, `verify_attachment_properties_c1t8.py`, `verify_antenna_links_c2t7.py`, `verify_antenna_properties_c2t9.py`, `verify_workspace_smoke_t16.py`. Expected: `ALL_CHECKS_PASSED` each. If a C1 script asserts the exact list of Insert-window types, menu entries or Attachments-page buttons, update its SCRATCH copy to include Antenna, and list the change in the report.

- [ ] **Step 8: Commit**

```bash
git add fgcore/gui/icons/antenna.svg fgcore/gui/widgets/insert_object_dialog.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/main_window.py
git commit -m "feat(antennas): Insert Antenna (default, define, from file), antenna rows and icon, linked radars name their antenna, Add Antenna on the Attachments page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Results-table gain and paint columns; the pattern plot's live SUT marker

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py`
- Modify: `fgcore/gui/main_window.py` (`_update_pattern_markers`)
- Test: `SCRATCH\verify_results_gain_c2t11.py`

**Interfaces:**
- Consumes:
  - Task 5: `AttachmentReadout.gain_rel_db`, `.main_lobe`, `.painted_age_s`, and `REASON_NOT_PAINTED`.
  - Task 6: the tick fills `_attachment_readouts`.
  - Task 9: radar windows' `pattern_plots` and `PatternPlot.set_marker_db`.
- Produces:
  - `_TABLE_COLUMNS` ends with `"Gain to target"` and `"Painted"`.
  - MainWindow `_update_pattern_markers()`, called at the end of every LOS tick.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_results_gain_c2t11.py` and copy it to the worktree root:

```python
"""C2 Task 11: Gain to target / Painted columns, and the pattern plot's live gain-to-SUT marker."""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import (
    MODEL_GAUSSIAN, SCAN_SECTOR, Attachment, AttachmentType, AntennaSettings, RadarSettings, default_radar_antenna,
    sector_antenna,
)
from fgcore.gui.widgets import emitters_panel as ep
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.los.attachment_detection import REASON_NOT_PAINTED
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

cols = ep._TABLE_COLUMNS
assert cols[-2:] == ("Gain to target", "Painted"), cols[-2:]
GAIN, PAINTED = cols.index("Gain to target"), cols.index("Painted")

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C2", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
clock = [100.0]
window._sim_elapsed_clock.now = lambda: clock[0]
mid = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "F1", 50.0, 10.0, None, None, None, None,
                               None, altitude_ft=0.0)
window._last_aircraft_position = (28.60, 77.20)
window._last_aircraft_altitude_ft = 8000.0
window._last_aircraft_heading_deg = 30.0
store = window._marker_store
rotating = store.add_attachment(Attachment(type=AttachmentType.RADAR, name="Rotating", owner_marker_id=mid,
                                           radar=RadarSettings("Long-range search radar", None,
                                                               default_radar_antenna())))
legacy = store.add_attachment(Attachment(type=AttachmentType.RADAR, name="Legacy", owner_marker_id=mid,
                                         radar=RadarSettings("Long-range search radar", None,
                                                             sector_antenna(None, None))))
away = AntennaSettings(model=MODEL_GAUSSIAN, scan=SCAN_SECTOR, az_deg=90.0, scan_width_deg=30.0, scan_period_s=4.0,
                       frequency_mhz=9500.0)
sector_scan = store.add_attachment(Attachment(type=AttachmentType.RADAR, name="Sector scan", owner_marker_id=mid,
                                              radar=RadarSettings("Long-range search radar", None, away)))
window._reload_attachments()


def tick(t):
    clock[0] = t
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()
    window._refresh_emitters_panel(28.60, 77.20, 30.0)
    item = window._emitters_panel.platform_item(mid)
    return item, {item.child(i).text(cols.index("Name")): item.child(i) for i in range(item.childCount())}


item, rows = tick(100.0)
readout = window._attachment_readouts[rotating.id]
expect = f"{readout.gain_rel_db:.1f} dB, {'main lobe' if readout.main_lobe else 'sidelobe'}"
assert rows["Rotating"].text(GAIN) == expect, (rows["Rotating"].text(GAIN), expect)
assert rows["Rotating"].text(PAINTED) == "painted 0 s ago", rows["Rotating"].text(PAINTED)
assert rows["Legacy"].text(GAIN) == "" and rows["Legacy"].text(PAINTED) == ""
assert window._attachment_readouts[sector_scan.id].reason == REASON_NOT_PAINTED
assert rows["Sector scan"].text(PAINTED) == "not painted"
assert item.text(GAIN) == "" and item.text(PAINTED) == "", "platform rows don't show the per-radar columns"
item, rows = tick(103.0)
assert rows["Rotating"].text(PAINTED) == "painted 3 s ago", rows["Rotating"].text(PAINTED)

# An open radar window's pattern plots mark the current gain toward the SUT.
window._open_attachment_properties(rotating.id)
tick(104.0)
rw = window._properties_windows.window(("attachment", rotating.id))
expected_marker = window._attachment_readouts[rotating.id].gain_rel_db
assert all(plot._marker_db == expected_marker for plot in rw.pattern_plots), expected_marker
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `python verify_results_gain_c2t11.py`
Expected: `AssertionError` on the column check.

- [ ] **Step 3: The two columns (emitters_panel.py)**

Append to `_TABLE_COLUMNS`, after `"SUT detects"`, with a comment in the file's style:

```python
    # C2 antenna patterns (docs/superpowers/specs/2026-12-11-antenna-patterns-
    # c2-design.md section 3.6), filled on a radar's own child row only: the
    # radar antenna's gain toward the SUT relative to its peak, and for a
    # scanning antenna how long ago its beam last painted the SUT. Appended
    # at the end for the same fixed-index reason as "Turn Radius (ft)".
    "Gain to target",
    "Painted",
```

Add tooltips to `_TABLE_COLUMN_TOOLTIPS`:

```python
    "Gain to target": "A radar's antenna gain toward the SUT, in dB relative to the beam's peak, and whether the SUT "
    "is inside the -3 dB main lobe or in a sidelobe. Blank for a legacy sector antenna, which has no pattern.",
    "Painted": "For a rotating or sector-scanning radar: how long ago its beam last swept over the SUT. Its Detection % "
    "is held from that paint; \"not painted\" means the beam hasn't reached the SUT recently (for example, the SUT is "
    "outside a sector scan). Blank for a fixed or tracking antenna.",
```

Add `_COL_GAIN = _TABLE_COLUMNS.index("Gain to target")` and `_COL_PAINTED = _TABLE_COLUMNS.index("Painted")` next to the other `_COL_` constants, and import `REASON_NOT_PAINTED` from `fgcore.los.attachment_detection`. In `_fill_attachment_item`'s radar branch add:

```python
            gain = readout.gain_rel_db if readout else None
            set_tree_cell(child, _COL_GAIN, "" if gain is None else
                          f"{gain:.1f} dB, {'main lobe' if readout.main_lobe else 'sidelobe'}")
            if readout is not None and readout.reason == REASON_NOT_PAINTED:
                painted = "not painted"
            elif readout is not None and readout.painted_age_s is not None:
                painted = f"painted {readout.painted_age_s:.0f} s ago"
            else:
                painted = ""
            set_tree_cell(child, _COL_PAINTED, painted)
```

and add to its docstring: "A radar also fills Gain to target (relative to peak, main lobe or sidelobe; blank for a sector antenna) and Painted (a scanning antenna's paint age, or "not painted")."

- [ ] **Step 4: Live gain-to-SUT marker (main_window.py)**

Add:

```python
    def _update_pattern_markers(self) -> None:
        """Marks the current gain toward the SUT (this tick's readout, in
        dB relative to peak) on the pattern plots of every open Properties
        window of a platform radar (spec 3.1). No marker (None) for a
        sector antenna or before the first reading. The SUT's own radars
        have no single target, so their plots show no marker."""
        for owner, attachments in self._attachments_by_owner.items():
            if owner is None:
                continue
            for attachment in attachments:
                if attachment.type is not AttachmentType.RADAR:
                    continue
                window = self._properties_windows.window(("attachment", attachment.id))
                if window is None:
                    continue
                readout = self._attachment_readouts.get(attachment.id)
                for plot in getattr(window, "pattern_plots", []):
                    plot.set_marker_db(readout.gain_rel_db if readout is not None else None)
```

Call `self._update_pattern_markers()` as the last statement of `_update_los_readings` on its normal path (after the readouts are stored). If `_update_los_readings` returns early in places where readouts are cleared, call it there too, so the markers clear with them.

- [ ] **Step 5: Run the tests**

Run `python verify_results_gain_c2t11.py`. Expected: `ALL_CHECKS_PASSED`.

Run from SCRATCH: `verify_results_tree_c1t6.py`, `verify_tick_antennas_c2t6.py`, `verify_workspace_smoke_t16.py`. Expected: `ALL_CHECKS_PASSED` each. If `verify_results_tree_c1t6.py` checks the column count, update its SCRATCH copy for the two new columns and list the change. Then run the regression comparison from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/widgets/emitters_panel.py fgcore/gui/main_window.py
git commit -m "feat(antennas): results table shows each radar's gain to target and paint age; open radar windows mark the live gain toward the SUT on the pattern plot

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Documentation, live checklist and the full regression

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`
- Create: `certification/code_walkthrough/antenna_patterns.md`, `certification/code_walkthrough/antenna_scan.md`, `certification/code_walkthrough/pattern_files.md`
- Modify: `certification/code_walkthrough/attachment_detection.md`, `certification/code_walkthrough/INDEX.md`
- Create: `docs/superpowers/plans/2026-12-11-antenna-patterns-c2-live-checklist.md`

**Interfaces:**
- Consumes: everything from Tasks 1 to 11.
- Produces: the docs, plus a clean full-suite run recorded in the report.

- [ ] **Step 1: HOW_TO_USE.md**

In `progress/HOW_TO_USE.md`, after the section "## Radars and sensors on platforms (attached objects)" and its subsections, add a section "## Antennas and antenna patterns". Write it for an operator, in the file's existing style, covering:
- What an antenna is in FlightCore:
  - Every radar has one, embedded in the radar or linked to an Antenna attachment on the same platform.
  - Radars from before this version, and radars made in the Add Emitter dialog, use the legacy sector antenna and give exactly the same numbers as before.
- The 11 models, one line each:
  - Isotropic; Gaussian; Parabolic; Rectangular; Cosine-tapered; Cosecant²; Phased array; Half-wave dipole; Helix; File (MSI/CSV); Sector (legacy).
  - Which ones can be given by beamwidth or by physical size, and that a physical size needs a frequency (the radar's own frequency when it has real RF values, otherwise the antenna's).
- Inserting an antenna:
  - Insert > Antenna..., the Object Browser's Insert Antenna, or the Attachments page's Add Antenna.
  - Insert Default gives a 1 m dish fixed straight ahead at 9500 MHz.
  - Insert Default radar now gets a 3° × 3° Gaussian beam rotating every 10 s.
- Linking:
  - Choose "Linked to <name>" on the radar's Antenna page.
  - Antenna names are unique per platform.
  - Renaming an antenna re-points its radars.
  - Deleting one gives its radars embedded copies.
  - Paste or library load onto a platform without that antenna embeds a copy (or the default antenna).
  - Save to Library always embeds the antenna.
- Pointing:
  - Fixed, Rotating (period, direction), Sector scan (centre, width, period), Track (a target).
  - A tracking phased array keeps its face and steers its beam up to the steering limit.
- Per-sweep detection:
  - A rotating or sector-scanning radar's Detection % refreshes when its beam passes the SUT and is held between paints ("Painted" column).
  - "not painted" after two scan periods plus 2 s with no paint.
- RWR:
  - The SUT hears a pattern-antenna radar out to its intercept range scaled by the antenna's gain toward it (a −30 dB sidelobe reaches about 1/32 of the range).
  - A beam sweeping over the SUT is heard at full range and held for one period plus 1 s.
- The map:
  - A beam wedge (−3 dB width).
  - For scanning radars, a faint coverage area and a sweep line.
  - View > Show Sensor Coverage toggles them.
- The results table's "Gain to target" and "Painted" columns.
- Importing a pattern:
  - The MSI Planet format (GAIN in dBd unless followed by dBi; the HORIZONTAL and VERTICAL 360 blocks; vertical angles count downward from the horizon).
  - The CSV format (az,el,gain grid or az,gain), its limits (1 MiB, 100 000 points), and that the error message names the line.
- Scenario files are now version 3; version 1 and 2 files still open.

- [ ] **Step 2: PROGRESS_LOG.md**

Add a new session entry at the top of `progress/PROGRESS_LOG.md`, numbered one above the latest session there, in the latest entry's format. It should cover:
- What C2 delivered.
- The plan rulings 1 to 17 in one line each.
- The regression result (every Detection %, Signal, SUT RWR, Emitter RWR and EOIR value identical to the C1 baseline).
- The verify scripts run.
- What stays open: the live checklist from Step 4, and C3 (Transmitters/Receivers using antennas).

- [ ] **Step 3: Code walkthrough docs**

Write one Code Walkthrough Record per new source file, following `certification/code_walkthrough/attachment_detection.md`'s exact structure:
- Status line, lines of code, requirements traced ("None currently tagged", with the INDEX scope-gap pointer).
- "1. Purpose and Role".
- "2. Walkthrough": one subsection per function or class, each with **What it does**, **Why it's built this way**, **Requirement trace** and **Observations**.
- A closing findings section.

The three records:
- `antenna_patterns.md` for `fgcore/antennas/patterns.py`:
  - Each model's formula and its textbook source (spec section 2.1).
  - The numerically checked constants: 58.9 / 50.8 / 68.1 λ/L, −17.6 / −13.3 / −23.0 dB, the J₁ check to 1e-7.
  - The floor-behind-the-aperture rule (plan ruling 4).
- `antenna_scan.md` for `fgcore/antennas/scan.py`:
  - The beam azimuth formulas.
  - The swept-arc test with its wrap handling.
  - The sector scan's turning points.
  - `SweepTracker`'s hold, expiry, frozen-time and backwards-jump rules, and `prune_untouched`.
- `pattern_files.md` for `fgcore/antennas/pattern_files.py`:
  - The two formats.
  - Every rejection rule and its line-numbered message.
  - The dBd conversion.
  - The vertical-angle convention.
  - The size and point caps.

In `attachment_detection.md`, add subsections for what C2 added:
- `BeamGain`, `is_pattern_antenna`, `is_scanning`, `antenna_frequency_mhz`, `boresight_elevation`, `antenna_boresight`, `_steering`, `beam_gain`, `beam_direction`, `scan_coverage`, `radar_result`, `rwr_result`, `_rf_with_antenna`.
- The antenna parameters of `radar_detects`, `rwr_hears`, `range_at_pd`, `pd_at_range` and `fov_wedge`.
- Update its line count.

In `INDEX.md`, add the three new rows to the table (source file, doc link, line count from `wc -l`, one-sentence summary with the main finding), update `attachment_detection.py`'s row (line count and a "C2 antenna paths" clause), and add `fgcore/antennas/` to the scope-gap paragraph's list of directories with no requirement IDs.

Record real findings, not a generic pass. Examples:
- csc² and the dipole read absolute elevation.
- A file pattern's floor is applied on top of the table.
- RWR receiving-side patterns are unchanged until C3.

- [ ] **Step 4: Live checklist**

Create `docs/superpowers/plans/2026-12-11-antenna-patterns-c2-live-checklist.md`, in the same style as `docs/superpowers/plans/2026-12-10-attached-objects-c1-live-checklist.md` (read it first). Each check has setup, the action and the expected result. Cover:
1. **Rotating radar paints per sweep.**
   - Setup: a Facility 20 km from the SUT, with Insert Default radar (Gaussian 3° × 3°, 10 s, rotating), and FlightGear flying straight and level.
   - Expected: the Facility radar's Detection % changes once per 10 s, "Painted" counts up 0 to 9 s and resets, SUT RWR stays Yes, and the map shows the sweep line passing over the SUT when the value refreshes.
2. **Narrow fixed beam.** Set the antenna to Fixed, azimuth toward the SUT's path. Detection drops to sidelobe level ("sidelobe" in Gain to target) once the SUT flies out of the beam.
3. **Sector scan.** Set a 30° sector scan pointing away from the SUT. Expected: "not painted" and Detection 0%, then normal values after re-centring it on the SUT.
4. **Linked antenna.**
   - Two radars linked to one Antenna. Edit the antenna's beamwidth: both radars' Gain to target changes.
   - Rename the antenna: both radars' rows show the new name.
   - Delete it: both radars keep working with embedded copies.
5. **Pattern import.** Import a real MSI file and a small CSV. The pattern plot shows the cuts, and a malformed file shows a line-numbered message.
6. **Scenario round trip.** Save, then reopen. Links, antennas and track targets are kept. A version 2 scenario from C1 opens with legacy sector antennas and the same Detection % as before.
7. **SUT tracking radar.** A SUT radar with a Track antenna on a platform gives "SUT detects" for that platform, and its map wedge points at the platform.

- [ ] **Step 5: Full regression and full suite**

From the worktree root:
- Run the regression comparison from Task 1 Step 1. Expected: `REGRESSION_OK`.
- Run every `verify_*.py` in SCRATCH, one at a time: copy it to the worktree root, run it, delete it.
  - Expected: each prints `ALL_CHECKS_PASSED`, except the older scripts that use their own pass word or need arguments:
    - `verify_env_sweep_a1.py` and `verify_telnet_batch_replies_a2.py` print `OK`.
    - `verify_scenery_download_b2.py` prints `PASS`.
    - `verify_dted_reader_b1.py` needs `"$SCRATCH/gdal_dted_samples.json" terrain_data/dted` and prints `PASS`.
    - `verify_los_karnataka_b3.py terrain_data/dted` and `verify_terrain_ui_b4.py terrain_data/dted` print `PASS`.
  - The exit code 127 and the 0xC0000409 Qt teardown crash after the pass line are the known harmless quirks.
- Record in the report:
  - every script's result;
  - every SCRATCH copy of an older script that a task updated (with the reason);
  - the regression line.
- Then `git status --short` must list only this task's files. The user's own uncommitted files live in the main checkout, not this worktree.

- [ ] **Step 6: graphify**

Run `graphify update .` from the worktree root. It has failed in several recent sessions (a segfault, or a silent no-op). If it errors or changes nothing under `graphify-out/` (check `git status --short graphify-out`), say so in the report and move on; don't commit `graphify-out/cache/`.

- [ ] **Step 7: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md certification/code_walkthrough/antenna_patterns.md certification/code_walkthrough/antenna_scan.md certification/code_walkthrough/pattern_files.md certification/code_walkthrough/attachment_detection.md certification/code_walkthrough/INDEX.md docs/superpowers/plans/2026-12-11-antenna-patterns-c2-live-checklist.md
git commit -m "docs(antennas): How to Use section, session log, code walkthroughs for fgcore/antennas, C2 live checklist

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

If `graphify update` changed tracked files under `graphify-out/` (not `cache/`), commit them separately with `git add graphify-out/<changed files>` and the message "chore(graphify): update graph for C2".
