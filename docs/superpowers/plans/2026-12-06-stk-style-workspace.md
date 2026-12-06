# STK-Style Workspace (Phase 0a) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace FlightCore's Live/Simulation mode chooser and five-tab main window with an STK 11-style workspace: Welcome window, New Scenario wizard, Object Browser, 2D map and 3D FlightGear tiles side by side, non-modal Properties windows, Insert Object dialog, animation toolbar with a scenario clock, and a Timeline. Also fix the bugs listed in the spec.

**Architecture:** `MainWindow` stays the single owner of live state (markers, emitters, telemetry, autopilot) and of every existing handler. Its tab/connection-bar shell is replaced by a `QMainWindow` layout: a central `QSplitter` holding the map tile and the FlightGear tile, `QDockWidget`s for the Object Browser, Timeline and the existing live panels, plus menus, toolbars and a status bar. New pure-logic modules (`scenario_info`, `scenario_clock`, `timeline_model`, the `AzElMask` horizon profile) are tested headless. New widgets (`WelcomeWindow`, `NewScenarioDialog`, `PropertiesWindow`, `InsertObjectDialog`, `AnimationToolbar`, `TimelineView`, the rewritten `ObjectBrowserPanel`) talk to `MainWindow` only through Qt signals and small public methods.

**Tech Stack:** Python 3.14 (`python` on PATH), PySide6 6.11 (QtWidgets, QtSvg), SQLite (`flightgear_logs.sqlite3`), FlightGear telnet (port 5501) and UDP telemetry (port 5500).

**Spec:** `docs/superpowers/specs/2026-12-06-stk-style-workspace-design.md`. The emitter Properties page tree is in section 6 of `docs/superpowers/specs/2026-12-06-stk-emitter-transmitter-options.md`. Executors read both.

## Global Constraints

- Nothing in FlightCore's window may overlap the embedded FlightGear view. The 2D map and 3D FlightGear view are **non-overlapping tiles in a `QSplitter`**. Only separate top-level windows (menus, dialogs, tooltips, floating docks) may appear above it.
- The embedded view must be resized explicitly (`window_embed.resize_window`) whenever its tile changes size. `FlightGearViewContainer.resizeEvent` already does this; never remove or bypass it.
- Live time can't run backwards. Step back, reverse and seek are enabled **only in Replay**.
- Fully offline, all our own work: no downloaded icon packs, fonts or web UI. Icons are SVGs written in this plan. The font is Windows' own Segoe UI. Never copy STK's installed code, help text or data files. AGI's MIT-licensed STKCodeExamples may be reused only with its copyright notice kept.
- One FlightGear process and one `AppSettingsStore`, created at startup by the startup window and handed to `MainWindow`.
- Boolean property writes to FlightGear go out as `1`/`0` or `true`/`false`, never Python's `True`/`False` text.
- Clock and speed properties: pause = `/sim/freeze/master` plus `/sim/freeze/clock`; speed = `/sim/speed-up`, one of 1, 2, 4, 8; clock jump = `/sim/time/warp` (seconds added to the real clock); clock read = `/sim/time/gmt` (`YYYY-MM-DDTHH:MM:SS`).
- Every verify script that builds a `MainWindow` passes `db_path=<a temp file>` (available from Task 2 on). It must also patch `QMessageBox` and never run a real `QDialog.exec()`, so it never blocks or touches the real database.
- Never run a recursive `grep -r` over `fgcore/`: it holds about 300,000 tracked map-tile files and the search hangs. Use `git grep --untracked -nE "pattern" -- "*.py"`, which matches file names before reading anything, or name the folders (`fgcore/gui`, `fgcore/mapping`, ...).
- Tests follow the project convention: a throwaway `verify_<name>.py` in the repo root, run with `QT_QPA_PLATFORM=offscreen`, plain `assert`s, and `ALL_CHECKS_PASSED` printed last. Delete the script after it passes; verify scripts are never committed. No pytest.
- Comments and docstrings explain **what the code does and how**, in the same full-sentence style as the surrounding code. Don't write minimal why-only comments.
- Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/cache/` or `fgcore/launcher/flightgear_launcher.py` (the user has uncommitted edits to that file in the main checkout, so this branch must not touch it). Stage by explicit path, never `git add -A` or `git add .`.
- Old scenario files (schema_version 1, without the new `meta` object) must keep loading.
- Dark theme only. One application stylesheet, `fgcore/gui/theme.qss`: 8 px spacing, 4 px corner radius, Segoe UI.
- Every dialog's buttons come from `QDialogButtonBox`, so the order is the platform's own (OK, Cancel, Apply on Windows). Field validation shows a red border plus a message under the field, never a popup.
- Commit messages end with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Rulings made while writing this plan

1. **The stylesheet is renamed** `fgcore/gui/style.qss` → `fgcore/gui/theme.qss` with `git mv`, because spec section 8 names `theme.qss`.
2. **FG_HOME check:** a problem is a missing path, a path that isn't a folder, a path under the system temp folder (`tempfile.gettempdir()`, which is how the 2026-12-06 stray test value looked), or a folder with **neither** a `Nasal` folder **nor** `fgfs.log`. The spec says "has no Nasal folder", but a fresh FG_HOME has `fgfs.log` and no `Nasal` until the emitter script is installed, so that test alone would warn on every fresh install. Cost if wrong: one banner condition to change.
3. **A no-terrain `AzElMask` uses a sea-level smooth earth** (terrain 0 m everywhere), the same assumption `check_access_straight_line` already makes, so the two LOS paths agree.
4. **Runways:** our airport CSV has no runway data. "On runway" takes an airport ICAO from our airport list plus an optional runway text field (blank = FlightGear picks the active runway). FlightGear does the runway placement through `/sim/presets/*` and telnet `run reposition`. Live check in Task 17. If FlightGear rejects the command, `_reposition_to_airport_action` raises `TelnetError` and the message reaches the status bar through the controller's error signal; the user can then place the SUT with the map's **Move SUT Here...**. There is no automatic fallback: putting an aircraft on the ground needs the terrain height there, which FlightGear's own runway placement supplies and FlightCore would only be guessing.
5. **Connection settings** (host and ports) are not persisted. Today's connection bar doesn't persist them either.
6. **`PlatformProfileStore.reset` and its only callee `database.delete_model_assignment` are deleted** as unused.
7. **The Emitters panel becomes a dock**, hidden by default. Its one-time "Airborne Emitter Setup" section moves to Scenario Properties → FlightGear (spec section 4).
8. **Numeric readouts keep a monospace face** (Cascadia Mono, falling back to Consolas; both ship with Windows), as `apLiveReadout` already does today. The spec's "one font family" means UI text.
9. **Airborne emitters follow the scenario clock.** A `SimElapsedClock` (monotonic seconds × speed, stopped while paused) replaces `time.monotonic()` for airborne path timing, so Pause and 2x affect emitters the same way they affect FlightGear.
10. **Live-only checks** (can't be verified offscreen) are listed in Task 17's live checklist: runway reposition, `/sim/freeze/clock`, 8x speed stability, FlightGear tile resizing. If 8x is unstable, drop it from `SPEED_STEPS`.
11. **Replay Timeline rows show "not recorded".** Verified: `emitter_samples` has no detection columns (session_id, wall_time, marker_id, kind, name, lat, lon, altitude_ft, heading_deg, speed_kt, bank, pitch, vs).
12. **Scenario metadata** is stored in schema-1 files as an optional top-level `meta` object: `description`, `start_utc`, `stop_utc`, `sut_aircraft`, `start_position`. Files without it still load.
13. **The map toolbar's Save/Load Scenario buttons are removed.** The File menu owns save and open. The map's right-click "Start Scenario Here" (gated on Simulation Mode today) stays, always enabled, renamed **"Move SUT Here..."**, because it's a working teleport and the spec removes nothing that works.
14. **Map selection:** clicking a marker selects it. Clicking empty map keeps the current selection, because every pan starts with a click on empty map.
15. **The map tile keeps its `ScenarioOptionsTree`** (drag/arm palette for emitters, waypoints and patterns). Only its private `setStyleSheet` call goes, replaced by `theme.qss` rules.

Rulings 16-29 are stated at the top of the task they belong to:
- **Task 10:** 16 (the SUT's Route row).
- **Task 11:** 17 (airborne position is read-only).
- **Task 12a:** 18 (button order), 19 (map points: name only), 20 (Rename while Properties is open), 21 (X = Cancel).
- **Task 12b:** 22 (no stale overwrites between the Scenario and SUT windows).
- **Task 13:** 23 (stale pause/speed poll replies are ignored for 1.5 s), 24 (live time controls need FlightGear), 25 (Keep flying lasts until reset/reopen).
- **Task 14:** 26 (what counts as "detects" on the Timeline).
- **Task 15:** 27 (waypoints and destinations), 28 (destination = airport), 29 (new names and selection).

## File Structure

**Create**
| File | Responsibility |
|---|---|
| `fgcore/mapping/scenario_info.py` | `StartPosition`, `ScenarioInfo`, default times, validation, `meta` dict round trip (pure) |
| `fgcore/scenario_clock.py` | `SPEED_STEPS`, `parse_fg_gmt`, `ScenarioClock` (UTC display clock), `SimElapsedClock` (airborne path time) (pure) |
| `fgcore/timeline_model.py` | `TimelineModel`: per-emitter detection intervals over the scenario period (pure) |
| `fgcore/gui/icons.py` | `icon(name) -> QIcon` from `fgcore/gui/icons/<name>.svg` |
| `fgcore/gui/icons/*.svg` | 39 SVG icons, our own, written by a throwaway generator |
| `fgcore/gui/widgets/welcome_window.py` | Startup window: FlightGear auto-launch/probe (moved from `ScenarioSetupWindow`), Create / Open / Recent / Quick Fly / Help / Exit |
| `fgcore/gui/widgets/field_errors.py` | `make_error_label`, `set_field_error`: the inline field-error pattern |
| `fgcore/gui/widgets/scenario_forms.py` | `AirportChoice`, `airport_choices`, `ScenarioBasicForm`, `StartPositionForm` (shared by the wizard and Properties) |
| `fgcore/gui/widgets/new_scenario_dialog.py` | New Scenario wizard |
| `fgcore/gui/widgets/emitter_form.py` | `EmitterForm`: the emitter field groups (basic, radar mode/antenna/transmitter/receiver, EOIR) shared by Add Emitter and Properties |
| `fgcore/gui/widgets/sut_signature_form.py` | `SutSignatureForm`: SUT platform, RCS, transmit and EOIR signature combos (moved out of the launcher panel) |
| `fgcore/gui/widgets/properties_window.py` | `PropertyPage`, `HostedWidgetPage`, `PropertiesWindow`, `PropertiesWindowManager` |
| `fgcore/gui/widgets/object_property_pages.py` | Emitter and map-point Properties windows (`EmitterBinding`, page builders) |
| `fgcore/gui/widgets/scenario_property_pages.py` | Scenario and SUT Properties windows |
| `fgcore/gui/widgets/insert_object_dialog.py` | Insert Object dialog |
| `fgcore/gui/widgets/animation_toolbar.py` | Animation toolbar (live and replay modes) |
| `fgcore/gui/widgets/timeline_view.py` | Timeline painter widget |
| `fgcore/gui/widgets/connection_settings_dialog.py` | Tools → Connection Settings |
| `fgcore/gui/widgets/stop_time_bar.py` | "Scenario period ended" bar |
| `docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md` | The user's live FlightGear checklist (Task 17) |

**Modify:** `fgcore/los/engine.py`, `fgcore/gui/main_window.py`, `fgcore/settings_store.py`, `fgcore/autopilot/controller.py`, `fgcore/network/telnet_client.py`, `fgcore/mapping/scenario.py`, `fgcore/mapping/marker_store.py`, `fgcore/flightlog/database.py`, `fgcore/gui/widgets/map_view.py`, `fgcore/gui/widgets/map_panel.py`, `fgcore/gui/widgets/object_browser_panel.py`, `fgcore/gui/widgets/add_emitter_dialog.py`, `fgcore/gui/widgets/platform_library_dialog.py` → `fgcore/gui/widgets/platform_library_form.py` (`git mv`), `fgcore/gui/widgets/flightgear_launcher_panel.py`, `fgcore/gui/widgets/emitters_panel.py`, `fgcore/gui/widgets/flightgear_view_container.py`, `fgcore/gui/widgets/scenario_options_tree.py`, `fgcore/platform_models/platform_profiles.py`, `fgcore/gui/app.py`, `fgcore/gui/style.qss` → `fgcore/gui/theme.qss`, `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`.

**Delete:** `fgcore/gui/widgets/scenario_setup_window.py`, `fgcore/gui/widgets/scenario_plan_dialog.py`, `fgcore/gui/widgets/replay_transport_bar.py`.

## Verify-script boilerplate (used by every GUI task)

Every GUI verify script starts with this block. It is repeated in full in each task that needs it.

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
# Never let a message box block or pop up during a verify run.
for _name in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Yes))
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")
```

---

### Task 1: AzElMask horizon profile (ground radar can see below its own antenna height)

Spec section 9, bug 1. Today `AzElMask` starts every azimuth's required elevation at 0° and, with no terrain, returns 0°. So a target below the radar's own height always counts as hidden, even over flat ground. It also takes the worst terrain angle over the full 50 km, so a near target in front of a far ridge is wrongly hidden.

**Files:**
- Modify: `fgcore/los/engine.py` (class `AzElMask`, `check_access_from_mask`, the `check_access_straight_line` docstring paragraph about AzElMask)
- Test: `verify_azel_mask.py` (repo root, throwaway)

**Interfaces:**
- Consumes: `destination_point_deg`, `elevation_angle_deg`, `_EFFECTIVE_EARTH_RADIUS_M`, `AZIMUTH_STEP_DEG`, `RANGE_STEP_KM`, `MAX_MASK_RANGE_KM` (all already in `engine.py`).
- Produces: `AzElMask(lat, lon, height_m, elevation_grid)` (same constructor); `AzElMask.required_elevation_deg(azimuth_deg: float, range_km: float) -> float` (**`range_km` is new and required**); `AzElMask.has_terrain: bool` (unchanged meaning). `check_access_from_mask` keeps its signature. The only other caller is `MainWindow._get_az_el_mask`, which only constructs it, so nothing else changes.

- [ ] **Step 1: Write the failing test**

Create `verify_azel_mask.py`:

```python
import math
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fgcore.los.engine import AzElMask, check_access_from_mask
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km, initial_bearing_deg


class NoTerrain:
    """Elevation grid with no coverage anywhere."""
    def has_coverage(self, lat, lon):
        return False
    def height_m(self, lat, lon):
        raise AssertionError("height_m must not be called without coverage")


class RidgeNorth:
    """Coverage everywhere; flat 0 m except a 300 m ridge 20-21 km from
    the origin, within +-10 degrees of north."""
    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
    def has_coverage(self, lat, lon):
        return True
    def height_m(self, lat, lon):
        d = haversine_distance_km(self.lat0, self.lon0, lat, lon)
        if d < 1e-6:
            return 0.0
        brg = initial_bearing_deg(self.lat0, self.lon0, lat, lon)
        off_north = min(brg, 360.0 - brg)
        return 300.0 if (20.0 <= d <= 21.0 and off_north <= 10.0) else 0.0


LAT0, LON0 = 20.0, 77.0

# 1. No terrain: a 500 m hilltop radar sees a 300 m target 10 km away
#    (below its own height, but above the geometric horizon). The old
#    mask returned 0 degrees and called this hidden.
mask = AzElMask(LAT0, LON0, 500.0, NoTerrain())
t_lat, t_lon = destination_point_deg(LAT0, LON0, 90.0, 10.0)
reading = check_access_from_mask(mask, t_lat, t_lon, 300.0)
assert reading.visible, f"expected visible, elevation {reading.elevation_deg}"

# 2. No terrain: a 10 m radar can't see a 100 m target 200 km away (it is
#    beyond the radio horizon, about 13 km + 41 km).
mask = AzElMask(LAT0, LON0, 10.0, NoTerrain())
t_lat, t_lon = destination_point_deg(LAT0, LON0, 45.0, 200.0)
assert not check_access_from_mask(mask, t_lat, t_lon, 100.0).visible

# 3. No terrain: same radar, 100 m target 20 km away -> visible.
t_lat, t_lon = destination_point_deg(LAT0, LON0, 45.0, 20.0)
assert check_access_from_mask(mask, t_lat, t_lon, 100.0).visible

# 4. Ridge north at 20-21 km. A 50 m target 5 km north is IN FRONT of the
#    ridge -> visible (the old mask used the whole 50 km and hid it).
mask = AzElMask(LAT0, LON0, 10.0, RidgeNorth(LAT0, LON0))
assert mask.has_terrain
t_lat, t_lon = destination_point_deg(LAT0, LON0, 0.0, 5.0)
assert check_access_from_mask(mask, t_lat, t_lon, 50.0).visible

# 5. 200 m target 30 km north, behind the 300 m ridge -> hidden.
t_lat, t_lon = destination_point_deg(LAT0, LON0, 0.0, 30.0)
assert not check_access_from_mask(mask, t_lat, t_lon, 200.0).visible

# 6. 2000 m target 30 km north clears the ridge -> visible.
assert check_access_from_mask(mask, t_lat, t_lon, 2000.0).visible

# 7. 200 m target 30 km SOUTH, no ridge that way -> visible.
t_lat, t_lon = destination_point_deg(LAT0, LON0, 180.0, 30.0)
assert check_access_from_mask(mask, t_lat, t_lon, 200.0).visible

# 8. Lookup rules: nothing closer than the first sample -> -90 degrees.
assert mask.required_elevation_deg(0.0, 0.2) == -90.0
# Required angle never decreases with range along one azimuth.
values = [mask.required_elevation_deg(0.0, r) for r in (1, 5, 19, 20.5, 22, 40, 49.9, 60, 120)]
assert all(b >= a - 1e-12 for a, b in zip(values, values[1:])), values

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_azel_mask.py`
Expected: FAIL. Either `TypeError: required_elevation_deg() takes 2 positional arguments but 3 were given` (check 8) or an `AssertionError` at check 1 (today's mask hides the 300 m target).

- [ ] **Step 3: Replace the `AzElMask` class and `check_access_from_mask` in `fgcore/los/engine.py`**

Replace the whole `class AzElMask:` block (from `class AzElMask:` down to the end of `required_elevation_deg`) with:

```python
class AzElMask:
    """A precomputed horizon profile for one fixed ground-based emitter.

    For each of AZIMUTH_STEP_DEG-spaced azimuths it stores a profile: the
    running maximum terrain elevation angle seen from the antenna at every
    RANGE_STEP_KM step out to MAX_MASK_RANGE_KM. A target is visible when
    its own elevation angle is at least the profile value for the terrain
    strictly closer than the target, so a near target in front of a far
    ridge is not hidden by that ridge.

    Terrain samples with no elevation data count as sea level (0 m), the
    same assumption check_access_straight_line makes. That gives a real
    curvature-corrected horizon everywhere: with no terrain at all, the
    profile is the smooth-earth horizon, so a radar on a mast or hill can
    see a target below its own height until the Earth's curvature hides
    it. Beyond MAX_MASK_RANGE_KM the profile is extended with sea-level
    terrain analytically (see _sea_level_beyond_mask_deg).

    Built once per emitter placement or edit; required_elevation_deg is a
    cheap lookup done on every access check against a moving target."""

    def __init__(self, lat: float, lon: float, height_m: float, elevation_grid: ElevationGrid):
        self.lat = lat
        self.lon = lon
        self.height_m = height_m
        self._num_azimuths = int(round(360.0 / AZIMUTH_STEP_DEG))
        self._num_ranges = int(round(MAX_MASK_RANGE_KM / RANGE_STEP_KM))
        # has_terrain keeps its old meaning: real elevation data exists at
        # the emitter itself. Without it every azimuth sees the same
        # sea-level profile, so it is computed once and shared.
        self.has_terrain = elevation_grid.has_coverage(lat, lon)
        if self.has_terrain:
            self._profiles = [
                self._build_profile(elevation_grid, i * AZIMUTH_STEP_DEG) for i in range(self._num_azimuths)
            ]
        else:
            sea_level_profile = self._build_profile(None, 0.0)
            self._profiles = [sea_level_profile] * self._num_azimuths

    def _build_profile(self, elevation_grid: ElevationGrid | None, azimuth_deg: float) -> list[float]:
        """Walks one azimuth outward in RANGE_STEP_KM steps. Entry k holds
        the highest terrain elevation angle among the samples at ranges
        (1..k+1) * RANGE_STEP_KM. elevation_grid=None means sea level
        everywhere (the shared no-terrain profile)."""
        profile: list[float] = []
        running_max = -90.0
        for k in range(self._num_ranges):
            range_km = (k + 1) * RANGE_STEP_KM
            terrain_height_m = 0.0
            if elevation_grid is not None:
                sample_lat, sample_lon = destination_point_deg(self.lat, self.lon, azimuth_deg, range_km)
                if elevation_grid.has_coverage(sample_lat, sample_lon):
                    terrain_height_m = elevation_grid.height_m(sample_lat, sample_lon)
            angle = elevation_angle_deg(self.height_m, terrain_height_m, range_km * 1000.0)
            if angle > running_max:
                running_max = angle
            profile.append(running_max)
        return profile

    def _profile_value(self, profile: list[float], range_km: float) -> float:
        """The profile entry covering every sample strictly closer than
        range_km. A sample exactly at the target's range doesn't count
        (the 1e-9 keeps 1.0 km / 0.5 km from rounding up to 3 samples).
        No sample closer than the target means nothing can block it:
        -90 degrees."""
        count = math.ceil(range_km / RANGE_STEP_KM - 1e-9) - 1
        count = max(0, min(len(profile), count))
        return -90.0 if count == 0 else profile[count - 1]

    def _sea_level_beyond_mask_deg(self, range_km: float) -> float:
        """Highest elevation angle of sea-level ground between
        MAX_MASK_RANGE_KM and range_km. Along a smooth earth the angle to
        sea level rises until the antenna's own horizon distance
        sqrt(2 * R_eff * h) and falls after it, so the maximum over the
        interval is at that distance clamped into the interval."""
        horizon_m = math.sqrt(2.0 * _EFFECTIVE_EARTH_RADIUS_M * max(self.height_m, 0.0))
        start_m = MAX_MASK_RANGE_KM * 1000.0
        end_m = range_km * 1000.0
        distance_m = min(max(horizon_m, start_m), end_m)
        return elevation_angle_deg(self.height_m, 0.0, distance_m)

    def required_elevation_deg(self, azimuth_deg: float, range_km: float) -> float:
        """Minimum elevation angle a target at this azimuth and horizontal
        range needs to be visible. Linearly interpolated between the two
        nearest sampled azimuths; past MAX_MASK_RANGE_KM it is also at
        least the sea-level horizon beyond the stored profile."""
        pos = (azimuth_deg % 360.0) / AZIMUTH_STEP_DEG
        i0 = int(pos) % self._num_azimuths
        i1 = (i0 + 1) % self._num_azimuths
        t = pos - int(pos)
        a0 = self._profile_value(self._profiles[i0], range_km)
        a1 = self._profile_value(self._profiles[i1], range_km)
        required = a0 + t * (a1 - a0)
        if range_km > MAX_MASK_RANGE_KM:
            required = max(required, self._sea_level_beyond_mask_deg(range_km))
        return required
```

In `check_access_from_mask`, change one line:

```python
    required_elevation = mask.required_elevation_deg(azimuth, range_km)
```

In `check_access_straight_line`'s docstring, replace the sentences from "AzElMask's own no-terrain fallback is NOT touched here" through "via this straight-line function)." with:

```
    AzElMask uses the same sea-level assumption for samples without
    terrain data, so a fixed facility and a moving pair agree about the
    radio horizon.
```

- [ ] **Step 4: Run the test and confirm it passes**

Run: `python verify_azel_mask.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 5: Check the real caller still builds a mask**

Run: `python -c "from fgcore.gui.main_window import MainWindow; print('import ok')"`
Expected: `import ok`

- [ ] **Step 6: Delete the verify script and commit**

```bash
rm verify_azel_mask.py
git add fgcore/los/engine.py
git commit -m "fix(los): AzElMask horizon profile - targets below the antenna and in front of far ridges are visible

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Temporary database for tests (`db_path`) and the FG_HOME check

Spec section 9, bug 2. On 2026-12-06 the real database's `fg_home_path` pointed at a deleted test temp folder: an earlier verify script wrote into the real database because `MainWindow` hard-codes `DB_PATH`.

**Files:**
- Modify: `fgcore/gui/main_window.py` (`MainWindow.__init__` signature and every `DB_PATH` use inside the class)
- Modify: `fgcore/gui/widgets/scenario_setup_window.py` (accept and pass `db_path`; this file is deleted in Task 8, but it must keep working until then)
- Modify: `fgcore/settings_store.py` (new `fg_home_problem`)
- Test: `verify_db_path.py`

**Interfaces:**
- Produces: `MainWindow(parent=None, flightgear_launcher=None, settings_store=None, setup_window=None, db_path: str | Path | None = None)`, storing `self._db_path: Path`. Later tasks construct `MainWindow(..., db_path=...)`.
- Produces: `fgcore.settings_store.fg_home_problem(path: str) -> str | None`, returning a one-sentence user-facing problem or `None` when the folder looks like a real FlightGear home.
- Produces: `ScenarioSetupWindow(parent=None, db_path=None)` (temporary, removed in Task 8).

- [ ] **Step 1: Write the failing test**

Create `verify_db_path.py`:

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Yes))
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from pathlib import Path
import fgcore.gui.main_window as mw
from fgcore.settings_store import fg_home_problem

real_db = mw.DB_PATH
real_mtime = real_db.stat().st_mtime if real_db.exists() else None

window = mw.MainWindow(db_path=DB)
assert window._db_path == Path(DB)
assert os.path.exists(DB), "the temp database must be created"
window._settings_store.set_fg_home_path("C:/verify-only")
assert window._settings_store.get_fg_home_path() == "C:/verify-only"
window.close()

if real_mtime is not None:
    assert real_db.stat().st_mtime == real_mtime, "the real database must not be touched"

# fg_home_problem
assert fg_home_problem("") is not None
assert fg_home_problem(os.path.join(TMP, "does-not-exist")) is not None
under_temp = os.path.join(tempfile.gettempdir(), "fc_fake_fg_home")
os.makedirs(os.path.join(under_temp, "Nasal"), exist_ok=True)
assert fg_home_problem(under_temp) is not None, "a folder under the temp dir is a stray test value"
plain = os.path.join(os.path.expanduser("~"), ".fc_verify_fg_home_plain")
os.makedirs(plain, exist_ok=True)
try:
    assert fg_home_problem(plain) is not None, "no Nasal folder and no fgfs.log"
    open(os.path.join(plain, "fgfs.log"), "w").close()
    assert fg_home_problem(plain) is None, "fgfs.log alone marks a real FlightGear home"
finally:
    import shutil
    shutil.rmtree(plain, ignore_errors=True)
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_db_path.py`
Expected: FAIL with `ImportError: cannot import name 'fg_home_problem'`.

- [ ] **Step 3: Add `fg_home_problem` to `fgcore/settings_store.py`**

Add `import tempfile` to the imports, then add this module-level function after `DEFAULT_AIRPORT_GUESS`:

```python
def fg_home_problem(path: str) -> str | None:
    """Checks whether path looks like a real FlightGear home folder
    ($FG_HOME, where FlightGear writes fgfs.log and where the emitter
    control script is installed under Nasal/). Returns a one-sentence
    description of the problem for the startup warning, or None if it
    looks fine.

    A folder under the system temp directory always counts as a problem:
    that's what a value left behind by a test run looks like (the
    2026-12-06 incident), and FlightGear never uses one. Otherwise the
    folder needs either a Nasal folder (the emitter script was installed)
    or fgfs.log (FlightGear has run with this home at least once)."""
    if not path:
        return "No FlightGear home folder is set."
    folder = Path(path)
    if not folder.is_dir():
        return f"The FlightGear home folder {path} doesn't exist."
    try:
        temp_root = Path(tempfile.gettempdir()).resolve()
        if folder.resolve().is_relative_to(temp_root):
            return f"The FlightGear home folder {path} is inside the temporary-files folder."
    except OSError:
        pass
    if not (folder / "Nasal").is_dir() and not (folder / "fgfs.log").is_file():
        return f"{path} doesn't look like a FlightGear home folder (no Nasal folder and no fgfs.log)."
    return None
```

- [ ] **Step 4: Add `db_path` to `MainWindow`**

In `fgcore/gui/main_window.py`, change the `__init__` signature to add a final keyword parameter `db_path: str | Path | None = None`, and as the first statement after `super().__init__(parent)` add:

```python
        # Every SQLite store this window opens uses this one path. Tests
        # pass a temporary file so they never write into the real
        # flightgear_logs.sqlite3 (see DB_PATH's own comment); the app
        # itself passes nothing and gets DB_PATH.
        self._db_path = Path(db_path) if db_path is not None else DB_PATH
```

Then replace every use of `DB_PATH` inside the `MainWindow` class body with `self._db_path`. These are the current lines (line numbers as of the plan's base commit): 1121 (`FlightLogger(str(DB_PATH))`), 1176 (`AppSettingsStore(DB_PATH)`), 1411, 1412, 1415, 2295, 2300, 2327, 2330, 2349, 2358, 2368, 2370, 2372, 2437, 3450. Run `grep -n "DB_PATH" fgcore/gui/main_window.py` afterwards: the only remaining hits must be the module-level definition and its comment.

- [ ] **Step 5: Pass `db_path` through `ScenarioSetupWindow`**

In `fgcore/gui/widgets/scenario_setup_window.py` change `def __init__(self, parent=None):` to `def __init__(self, parent=None, db_path=None):`, change `AppSettingsStore(DB_PATH)` to `AppSettingsStore(db_path if db_path is not None else DB_PATH)`, and add `db_path=db_path` to its `MainWindow(...)` call.

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_db_path.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the verify script and commit**

```bash
rm verify_db_path.py
git add fgcore/gui/main_window.py fgcore/gui/widgets/scenario_setup_window.py fgcore/settings_store.py
git commit -m "fix: MainWindow takes db_path so tests never write the real database; add fg_home_problem check

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Bug-sweep leftovers (placed slots, slot validation, unused reset, telnet booleans)

Spec section 9, bug 3, plus one bug found while writing this plan: `_reposition_sut_action` writes `client.set("/sim/freeze/position", True)`, and `TelnetPropertyClient.set` formats values with an f-string, so FlightGear receives the text `True`. FlightGear only reads exactly `true` or a non-zero number as true, so the position freeze around every SUT teleport has never engaged. Fixing it in `TelnetPropertyClient.set` covers every caller.

**Files:**
- Modify: `fgcore/network/telnet_client.py` (`set`)
- Modify: `fgcore/autopilot/controller.py` (`_placed_object_path` validation)
- Modify: `fgcore/gui/main_window.py` (`__init__`, `_release_placed_slot`, `_on_emitter_script_placed_path_result`, `_on_autopilot_connected`)
- Modify: `fgcore/platform_models/platform_profiles.py` (delete `reset`), `fgcore/flightlog/database.py` (delete `delete_model_assignment`)
- Test: `verify_bug_leftovers.py`

**Interfaces:**
- Produces: `TelnetPropertyClient.set(path, value)` sends `true`/`false` for a Python `bool`. Every other value type is unchanged.
- Produces: `fgcore.autopilot.controller._placed_object_path(kind_key, slot, field)` raises `ValueError` for an unknown `kind_key` or a slot outside `0..PLACED_OBJECT_SLOTS_PER_KIND-1`.
- Produces: `MainWindow._release_placed_slot(marker_id)` hands the freed slot to the oldest same-kind marker that has none.

- [ ] **Step 1: Write the failing test**

Create `verify_bug_leftovers.py`:

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Yes))
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.network.telnet_client import TelnetPropertyClient
from fgcore.autopilot import controller as ctl
from fgcore.platform_models.platform_profiles import PlatformProfileStore
from fgcore.flightlog import database

# 1. booleans go out as true/false
sent = []
client = TelnetPropertyClient.__new__(TelnetPropertyClient)
client._send = sent.append
client._batching = True  # skip the drain, which needs a socket
client.set("/sim/freeze/position", True)
client.set("/sim/freeze/position", False)
client.set("/x", 1.5)
assert sent == ["set /sim/freeze/position true", "set /sim/freeze/position false", "set /x 1.5"], sent

# 2. slot validation
assert ctl._placed_object_path("static", 0, "active").endswith("flightcore-placed-static[0]/active")
for bad in (("static", -1), ("static", ctl.PLACED_OBJECT_SLOTS_PER_KIND), ("tank", 0)):
    try:
        ctl._placed_object_path(bad[0], bad[1], "active")
    except ValueError:
        pass
    else:
        raise AssertionError(f"{bad} must raise ValueError")

# 3. unused reset removed
assert not hasattr(PlatformProfileStore, "reset")
assert not hasattr(database, "delete_model_assignment")

# 4. a 9th marker gets a slot as soon as one is freed
import fgcore.gui.main_window as mw
from fgcore.mapping.models import MarkerKind
window = mw.MainWindow(db_path=DB)
assert window._placed_script_reports_slots is None
for i in range(ctl.PLACED_OBJECT_SLOTS_PER_KIND + 1):
    window._on_emitter_added(20.0 + i * 0.01, 77.0, MarkerKind.EMITTER_STATIC, f"S{i}", 50.0, 10.0,
                             None, None, None, None, None)
static_ids = [m.id for m in window._marker_store.load_all() if m.kind is MarkerKind.EMITTER_STATIC]
assert len(static_ids) == ctl.PLACED_OBJECT_SLOTS_PER_KIND + 1
ninth = static_ids[-1]
assert ninth not in window._placed_slot_by_marker_id
freed_slot = window._placed_slot_by_marker_id[static_ids[2]][1]
window._on_marker_remove_requested(static_ids[2])
assert window._placed_slot_by_marker_id.get(ninth) == ("static", freed_slot)

# 5. a missing slots reply warns once
messages = []
window.statusBar().showMessage = lambda text, *a: messages.append(text)
window._on_emitter_script_placed_path_result("static", "Models/x.ac")
window._on_emitter_script_placed_path_result("marine", "Models/y.ac")
assert len([m for m in messages if "couldn't check" in m.lower()]) == 1, messages
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_bug_leftovers.py`
Expected: FAIL at check 1 (`set /sim/freeze/position True` in the list).

- [ ] **Step 3: Format booleans in `TelnetPropertyClient.set`**

In `fgcore/network/telnet_client.py`, replace the first line of `set`'s body with:

```python
        # FlightGear's property parser reads a bool node as true only for
        # exactly "true" or a non-zero number, so Python's str(True)
        # ("True") would silently write false. Booleans are therefore sent
        # as lowercase true/false; every other type keeps its plain text
        # form.
        if isinstance(value, bool):
            value = "true" if value else "false"
        self._send(f"set {path} {value}")
```

- [ ] **Step 4: Validate the placed-object path**

In `fgcore/autopilot/controller.py`, add `from fgcore.platform_models.emitter_script import PLACED_KIND_KEYS` to the imports (then run `python -c "import fgcore.autopilot.controller"` to confirm there is no import cycle), and replace `_placed_object_path` with:

```python
def _placed_object_path(kind_key: str, slot: int, field: str) -> str:
    """Property path of one field of one placed-object slot. Raises
    ValueError for a pool key the emitter script doesn't define or a slot
    outside 0..PLACED_OBJECT_SLOTS_PER_KIND-1: a negative index would
    otherwise build a path like [-1] that FlightGear rejects silently, so
    the write would vanish without an error."""
    if kind_key not in PLACED_KIND_KEYS:
        raise ValueError(f"unknown placed-object pool {kind_key!r}")
    if not 0 <= slot < PLACED_OBJECT_SLOTS_PER_KIND:
        raise ValueError(f"placed-object slot {slot} outside 0..{PLACED_OBJECT_SLOTS_PER_KIND - 1}")
    return f"/ai/models/flightcore-placed-{kind_key}[{slot}]/{field}"
```

- [ ] **Step 5: Delete the unused reset**

Delete `PlatformProfileStore.reset` in `fgcore/platform_models/platform_profiles.py` and `delete_model_assignment` in `fgcore/flightlog/database.py`. Confirm with `git grep --untracked -nE "delete_model_assignment|\.reset\(" -- "*.py"` that nothing referenced them.

- [ ] **Step 6: Initialise the slots flag, warn once, reuse freed slots**

In `MainWindow.__init__`, next to `self._placed_slot_by_marker_id` (around line 1208), add:

```python
        # Whether the installed emitter script answered the placed-slot
        # count query on this connection: None = no answer yet (or the
        # query failed), True = it reports slots, False = it predates
        # placed objects. Reset to None by _on_autopilot_connected.
        self._placed_script_reports_slots: bool | None = None
        # Set once the "slot query got no answer" warning has been shown
        # on this connection, so each per-kind path reply doesn't repeat it.
        self._placed_slots_unknown_warned = False
```

In `_on_autopilot_connected`, next to the existing `self._placed_script_reports_slots = None` (around line 2874), add `self._placed_slots_unknown_warned = False`.

Replace the first two lines of `_on_emitter_script_placed_path_result`'s body (`if self._placed_script_reports_slots is not True: return`) with:

```python
        if self._placed_script_reports_slots is None:
            # The slot-count reply never arrived (the query failed or timed
            # out), so there's no way to know whether this script reports
            # model paths at all. Say so once instead of skipping silently.
            if not self._placed_slots_unknown_warned:
                self._placed_slots_unknown_warned = True
                self.statusBar().showMessage(
                    "Couldn't check the installed emitter script's Static/Marine/Ship models (FlightGear didn't "
                    "answer the slot query) - model mismatch warnings are off until the next connect.",
                    15000,
                )
            return
        if self._placed_script_reports_slots is False:
            return
```

Replace `_release_placed_slot` with:

```python
    def _release_placed_slot(self, marker_id: int) -> None:
        """Frees a removed marker's slot. If another marker of the same kind
        is waiting without a slot (it was placed while all
        PLACED_OBJECT_SLOTS_PER_KIND were taken), the oldest one takes the
        freed slot and is pushed to FlightGear at once; otherwise the slot
        is parked in FlightGear now if connected (while disconnected, the
        next connect parks every slot no marker owns, see
        _on_autopilot_connected)."""
        entry = self._placed_slot_by_marker_id.pop(marker_id, None)
        if entry is None:
            return
        kind_key, _slot = entry
        waiting = next(
            (
                m for m in self._emitter_markers
                if m.id is not None and m.id != marker_id
                and _PLACED_KIND_KEYS_BY_MARKER_KIND.get(m.kind) == kind_key
                and m.id not in self._placed_slot_by_marker_id
            ),
            None,
        )
        if waiting is not None:
            self._placed_slot_by_marker_id[waiting.id] = entry
            self._push_placed_object(waiting)
            return
        if self._autopilot is not None:
            self._autopilot.clear_placed_object(*entry)
```

`self._emitter_markers` is kept in marker-id order by `_refresh_markers` (it is rebuilt from `MarkerStore.load_all()`, which lists by id), so `next(...)` picks the oldest waiting marker. If `_on_marker_remove_requested` calls `_release_placed_slot` *after* it refreshes `_emitter_markers`, the removed marker is already gone from the list; the `m.id != marker_id` test covers the other order.

- [ ] **Step 7: Run the test and confirm it passes**

Run: `python verify_bug_leftovers.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 8: Delete the verify script and commit**

```bash
rm verify_bug_leftovers.py
git add fgcore/network/telnet_client.py fgcore/autopilot/controller.py fgcore/gui/main_window.py fgcore/platform_models/platform_profiles.py fgcore/flightlog/database.py
git commit -m "fix: telnet booleans sent as true/false, placed-slot reuse and validation, slot-query warning, drop unused reset

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 4: Scenario metadata (`ScenarioInfo`) and recent-scenario settings

Spec sections 1 and 2: name, description, folder, start/stop UTC, SUT aircraft and start position, plus the 8-entry recent list. Spec "Decisions": new metadata is added as optional fields and old files keep loading.

**Files:**
- Create: `fgcore/mapping/scenario_info.py`
- Modify: `fgcore/mapping/scenario.py` (`build_scenario_dict` gains `meta`; `validate_scenario_dict` checks it when present)
- Modify: `fgcore/settings_store.py` (recent scenarios, workspace state)
- Test: `verify_scenario_info.py`

**Interfaces:**
- Consumes: `sanitize_scenario_name(name) -> str` from `fgcore/mapping/scenario.py`.
- Produces (all in `fgcore.mapping.scenario_info`):
  - `DEFAULT_PERIOD = timedelta(hours=2)`, `START_MODES = ("runway", "airborne")`, `RECENT_SCENARIOS_MAX = 8`
  - `@dataclass(frozen=True) StartPosition(mode="runway", airport_icao="", runway="", lat=None, lon=None, altitude_ft=0.0, speed_kt=0.0, heading_deg=0.0)`
  - `@dataclass ScenarioInfo(name, description="", folder="", start_utc=<default>, stop_utc=<default>, sut_aircraft="", start_position=StartPosition())` with method `file_path() -> str`
  - `default_start_utc(now: datetime | None = None) -> datetime`, `default_stop_utc(start: datetime) -> datetime`
  - `validate_scenario_info(info: ScenarioInfo) -> dict[str, str]` (field key → message; keys: `name`, `folder`, `stop_utc`, `airport`, `start_point`, `altitude_ft`, `speed_kt`, `heading_deg`)
  - `format_utc(dt) -> str` (`"06 Dec 2026 06:30:00 UTC"`), `iso_utc(dt) -> str` (`"2026-12-06T06:30:00Z"`), `parse_iso_utc(text) -> datetime`
  - `scenario_meta_dict(info) -> dict`, `scenario_info_from_dict(data: dict, path: str) -> ScenarioInfo`
- Produces (in `fgcore.mapping.scenario`): `build_scenario_dict(name, emitters, sut, background, meta: dict | None = None) -> dict`.
- Produces (on `AppSettingsStore`): `get_recent_scenarios() -> list[str]`, `add_recent_scenario(path: str) -> None`, `remove_recent_scenario(path: str) -> None`, `get_workspace_state() -> bytes | None`, `set_workspace_state(state: bytes) -> None`.

- [ ] **Step 1: Write the failing test**

Create `verify_scenario_info.py`:

```python
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta, timezone
from fgcore.mapping.scenario_info import (
    DEFAULT_PERIOD, RECENT_SCENARIOS_MAX, ScenarioInfo, StartPosition, default_start_utc, default_stop_utc,
    format_utc, iso_utc, parse_iso_utc, scenario_info_from_dict, scenario_meta_dict, validate_scenario_info,
)
from fgcore.mapping.scenario import build_scenario_dict, validate_scenario_dict
from fgcore.settings_store import AppSettingsStore

UTC = timezone.utc
# default start: rounded UP to the next half hour, seconds dropped
assert default_start_utc(datetime(2026, 12, 6, 6, 12, 5, tzinfo=UTC)) == datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
assert default_start_utc(datetime(2026, 12, 6, 6, 30, 0, tzinfo=UTC)) == datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
assert default_start_utc(datetime(2026, 12, 6, 6, 45, tzinfo=UTC)) == datetime(2026, 12, 6, 7, 0, tzinfo=UTC)
assert default_start_utc(datetime(2026, 12, 6, 23, 50, tzinfo=UTC)) == datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
start = datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
assert default_stop_utc(start) == start + DEFAULT_PERIOD == datetime(2026, 12, 6, 8, 30, tzinfo=UTC)

assert format_utc(start) == "06 Dec 2026 06:30:00 UTC"
assert iso_utc(start) == "2026-12-06T06:30:00Z"
assert parse_iso_utc("2026-12-06T06:30:00Z") == start

info = ScenarioInfo(name="Alpha", folder="C:/scen", start_utc=start, stop_utc=default_stop_utc(start),
                    start_position=StartPosition(mode="runway", airport_icao="VOBL"))
assert validate_scenario_info(info) == {}
assert info.file_path().replace("\\", "/") == "C:/scen/Alpha.json"

bad = ScenarioInfo(name="  ", folder="", start_utc=start, stop_utc=start,
                   start_position=StartPosition(mode="runway", airport_icao=""))
errors = validate_scenario_info(bad)
assert set(errors) == {"name", "folder", "stop_utc", "airport"}, errors
air = ScenarioInfo(name="B", folder="C:/s", start_utc=start, stop_utc=start + timedelta(hours=1),
                   start_position=StartPosition(mode="airborne", lat=None, lon=None, altitude_ft=0.0, speed_kt=-5.0,
                                                heading_deg=400.0))
assert set(validate_scenario_info(air)) == {"start_point", "altitude_ft", "speed_kt", "heading_deg"}

# meta round trip through a scenario dict
meta = scenario_meta_dict(info)
assert meta["start_utc"] == "2026-12-06T06:30:00Z" and meta["start_position"]["airport_icao"] == "VOBL"
data = build_scenario_dict("Alpha", [], None, None, meta=meta)
assert validate_scenario_dict(data) == []
back = scenario_info_from_dict(data, "C:/scen/Alpha.json")
assert back.name == "Alpha" and back.start_utc == start and back.start_position.airport_icao == "VOBL"
assert back.folder.replace("\\", "/") == "C:/scen"

# a bad meta is reported, an old file without meta still validates
data_bad = build_scenario_dict("A", [], None, None, meta={"start_utc": "nope", "stop_utc": "2026-12-06T06:30:00Z"})
assert any("meta" in e for e in validate_scenario_dict(data_bad))
old = {"schema_version": 1, "name": "Old", "emitters": [],
       "sut": {"lat": 12.9, "lon": 77.6, "altitude_ft": 3000.0, "heading_deg": 90.0, "speed_kt": 120.0, "teleport": True}}
assert validate_scenario_dict(old) == []
old_info = scenario_info_from_dict(old, "C:/scen/Old.json")
assert old_info.start_position.mode == "airborne" and old_info.start_position.altitude_ft == 3000.0
assert old_info.stop_utc - old_info.start_utc == DEFAULT_PERIOD

# recent scenarios: newest first, de-duplicated case-insensitively, capped
store = AppSettingsStore(os.path.join(tempfile.mkdtemp(prefix="fc_verify_"), "s.sqlite3"))
assert store.get_recent_scenarios() == []
for i in range(RECENT_SCENARIOS_MAX + 2):
    store.add_recent_scenario(f"C:/scen/s{i}.json")
recent = store.get_recent_scenarios()
assert len(recent) == RECENT_SCENARIOS_MAX and recent[0] == f"C:/scen/s{RECENT_SCENARIOS_MAX + 1}.json"
store.add_recent_scenario("c:/SCEN/s3.json")
assert store.get_recent_scenarios()[0] == "c:/SCEN/s3.json"
assert sum(1 for p in store.get_recent_scenarios() if p.lower() == "c:/scen/s3.json") == 1
store.remove_recent_scenario("C:/scen/s3.json")
assert all(p.lower() != "c:/scen/s3.json" for p in store.get_recent_scenarios())
assert store.get_workspace_state() is None
store.set_workspace_state(b"\x00\x01layout")
assert store.get_workspace_state() == b"\x00\x01layout"
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_scenario_info.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.mapping.scenario_info'`.

- [ ] **Step 3: Create `fgcore/mapping/scenario_info.py`**

```python
"""Scenario metadata for the STK-style workspace (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, sections 1-2): name,
description, folder, the scenario time period in UTC, the SUT aircraft and
where the SUT starts.

Pure data and functions, no Qt. Stored in a scenario file as an optional
top-level "meta" object (scenario_meta_dict / scenario_info_from_dict).
Files written before this existed have no "meta"; scenario_info_from_dict
fills in defaults for them, so they keep loading."""

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from fgcore.mapping.scenario import sanitize_scenario_name

DEFAULT_PERIOD = timedelta(hours=2)
START_MODES = ("runway", "airborne")
RECENT_SCENARIOS_MAX = 8
_HALF_HOUR = timedelta(minutes=30)


def default_start_utc(now: datetime | None = None) -> datetime:
    """The current UTC time rounded UP to the next whole or half hour,
    seconds dropped. A time already exactly on :00 or :30 is kept as is."""
    if now is None:
        now = datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    floor = now.replace(minute=0 if now.minute < 30 else 30, second=0, microsecond=0)
    return floor if floor == now else floor + _HALF_HOUR


def default_stop_utc(start: datetime) -> datetime:
    return start + DEFAULT_PERIOD


@dataclass(frozen=True)
class StartPosition:
    """Where the SUT starts. mode "runway": on the ground at airport_icao,
    on `runway` (blank = FlightGear picks the active runway); lat/lon hold
    the airport reference point from our airport list, used only for map
    centring. mode "airborne": in the air at lat/lon with the given
    altitude, speed and heading."""

    mode: str = "runway"
    airport_icao: str = ""
    runway: str = ""
    lat: float | None = None
    lon: float | None = None
    altitude_ft: float = 0.0
    speed_kt: float = 0.0
    heading_deg: float = 0.0


def _default_start() -> datetime:
    return default_start_utc()


@dataclass
class ScenarioInfo:
    name: str
    description: str = ""
    folder: str = ""
    start_utc: datetime = field(default_factory=_default_start)
    stop_utc: datetime = field(default_factory=lambda: default_stop_utc(_default_start()))
    sut_aircraft: str = ""
    start_position: StartPosition = field(default_factory=StartPosition)

    def file_path(self) -> str:
        """The .json file this scenario saves to: its folder plus its name
        made safe as a file name (sanitize_scenario_name)."""
        return os.path.join(self.folder, f"{sanitize_scenario_name(self.name)}.json")


def validate_scenario_info(info: ScenarioInfo) -> dict[str, str]:
    """Every problem with info, keyed by the field it belongs to, so a form
    can show each message under its own field. Empty dict = valid."""
    errors: dict[str, str] = {}
    if not info.name.strip():
        errors["name"] = "Enter a scenario name."
    if not info.folder.strip():
        errors["folder"] = "Choose a folder to save the scenario in."
    if info.stop_utc <= info.start_utc:
        errors["stop_utc"] = "Stop time must be after the start time."
    position = info.start_position
    if position.mode == "runway":
        if not position.airport_icao.strip():
            errors["airport"] = "Choose an airport."
    elif position.mode == "airborne":
        if position.lat is None or position.lon is None:
            errors["start_point"] = "Choose a start point."
        if position.altitude_ft <= 0.0:
            errors["altitude_ft"] = "An airborne start needs an altitude above 0 ft."
        if position.speed_kt < 0.0:
            errors["speed_kt"] = "Speed can't be negative."
        if not 0.0 <= position.heading_deg < 360.0:
            errors["heading_deg"] = "Heading must be between 0 and 359.9 degrees."
    else:
        errors["start_point"] = f"Unknown start mode {position.mode!r}."
    return errors


def format_utc(dt: datetime) -> str:
    """Display form used by the animation toolbar: 06 Dec 2026 06:30:00 UTC."""
    return dt.astimezone(timezone.utc).strftime("%d %b %Y %H:%M:%S UTC")


def iso_utc(dt: datetime) -> str:
    """Storage form: 2026-12-06T06:30:00Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(text: str) -> datetime:
    """Reads iso_utc's form back (a trailing Z or an explicit offset).
    Raises ValueError for anything else."""
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"time {text!r} has no UTC offset")
    return dt.astimezone(timezone.utc)


def scenario_meta_dict(info: ScenarioInfo) -> dict:
    """The "meta" object written into a scenario file."""
    position = info.start_position
    return {
        "description": info.description,
        "start_utc": iso_utc(info.start_utc),
        "stop_utc": iso_utc(info.stop_utc),
        "sut_aircraft": info.sut_aircraft,
        "start_position": {
            "mode": position.mode, "airport_icao": position.airport_icao, "runway": position.runway,
            "lat": position.lat, "lon": position.lon, "altitude_ft": position.altitude_ft,
            "speed_kt": position.speed_kt, "heading_deg": position.heading_deg,
        },
    }


def scenario_info_from_dict(data: dict, path: str) -> ScenarioInfo:
    """Builds a ScenarioInfo from an already-validated scenario dict and the
    file it was read from (its folder becomes info.folder). A file without
    "meta" gets the default period starting now; if it has a "sut" block
    (older files store the SUT's live position there), that becomes an
    airborne start position, otherwise a runway start with no airport yet."""
    meta = data.get("meta")
    folder = os.path.dirname(path)
    if isinstance(meta, dict):
        p = meta.get("start_position") or {}
        start_position = StartPosition(
            mode=p.get("mode", "runway"), airport_icao=p.get("airport_icao", ""), runway=p.get("runway", ""),
            lat=p.get("lat"), lon=p.get("lon"), altitude_ft=float(p.get("altitude_ft", 0.0)),
            speed_kt=float(p.get("speed_kt", 0.0)), heading_deg=float(p.get("heading_deg", 0.0)),
        )
        return ScenarioInfo(
            name=data["name"], description=meta.get("description", ""), folder=folder,
            start_utc=parse_iso_utc(meta["start_utc"]), stop_utc=parse_iso_utc(meta["stop_utc"]),
            sut_aircraft=meta.get("sut_aircraft", ""), start_position=start_position,
        )
    start = default_start_utc()
    sut = data.get("sut")
    if isinstance(sut, dict):
        start_position = StartPosition(
            mode="airborne", lat=sut["lat"], lon=sut["lon"], altitude_ft=float(sut["altitude_ft"]),
            speed_kt=float(sut["speed_kt"]), heading_deg=float(sut["heading_deg"]) % 360.0,
        )
    else:
        start_position = StartPosition()
    return ScenarioInfo(
        name=data["name"], folder=folder, start_utc=start, stop_utc=default_stop_utc(start),
        start_position=start_position,
    )
```

- [ ] **Step 4: Add `meta` to `fgcore/mapping/scenario.py`**

Add `from datetime import datetime` to the imports. Change `build_scenario_dict`'s signature to `def build_scenario_dict(name: str, emitters: list[dict], sut: dict | None, background: dict | None, meta: dict | None = None) -> dict:`. Add a docstring sentence: "meta is the optional scenario metadata object from fgcore.mapping.scenario_info.scenario_meta_dict; omitted when None, so a file without it looks exactly like before." Before `return data`, add:

```python
    if meta is not None:
        data["meta"] = meta
```

In `validate_scenario_dict`, before the final `return errors`, add:

```python
    meta = data.get("meta")
    if meta is not None:
        errors.extend(_validate_meta(meta))
```

Add this helper after `_validate_latlon`:

```python
def _validate_meta(meta: object) -> list[str]:
    """Checks the optional "meta" object (fgcore.mapping.scenario_info):
    both times must be ISO-8601 UTC and stop must be after start; the
    start position, if present, must be an object with a known mode.
    Parses times with datetime.fromisoformat directly rather than
    importing scenario_info, which imports this module."""
    if not isinstance(meta, dict):
        return ["'meta' must be an object"]
    errors: list[str] = []
    times = {}
    for key in ("start_utc", "stop_utc"):
        value = meta.get(key)
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("no UTC offset")
            times[key] = parsed
        except ValueError:
            errors.append(f"meta: '{key}' is not an ISO-8601 UTC time: {value!r}")
    if len(times) == 2 and times["stop_utc"] <= times["start_utc"]:
        errors.append("meta: stop_utc must be after start_utc")
    position = meta.get("start_position")
    if position is not None:
        if not isinstance(position, dict):
            errors.append("meta: 'start_position' must be an object")
        elif position.get("mode") not in ("runway", "airborne"):
            errors.append(f"meta: start_position mode must be 'runway' or 'airborne', not {position.get('mode')!r}")
    return errors
```

- [ ] **Step 5: Add recent scenarios and workspace state to `AppSettingsStore`**

In `fgcore/settings_store.py`, add `import base64` to the imports and these two keys next to the others:

```python
_RECENT_SCENARIOS_KEY = "recent_scenarios"
_WORKSPACE_STATE_KEY = "workspace_state"
```

Add `from fgcore.mapping.scenario_info import RECENT_SCENARIOS_MAX` to the imports, then run `python -c "import fgcore.settings_store"`. If that reports a circular import, move the import inside `add_recent_scenario` instead. Add these methods to `AppSettingsStore`, before `_get`:

```python
    def get_recent_scenarios(self) -> list[str]:
        """Most recently opened or saved scenario files, newest first (at
        most RECENT_SCENARIOS_MAX). Stored as a JSON list; an unreadable
        value reads as empty."""
        raw = self._get(_RECENT_SCENARIOS_KEY)
        try:
            value = json.loads(raw) if raw else []
        except ValueError:
            return []
        return [p for p in value if isinstance(p, str)]

    def add_recent_scenario(self, path: str) -> None:
        """Moves path to the front of the recent list. The same file under a
        different case or slash style (Windows paths) replaces its old
        entry instead of appearing twice."""
        key = os.path.normcase(os.path.normpath(path))
        others = [p for p in self.get_recent_scenarios() if os.path.normcase(os.path.normpath(p)) != key]
        self._set(_RECENT_SCENARIOS_KEY, json.dumps([path] + others[: RECENT_SCENARIOS_MAX - 1]))

    def remove_recent_scenario(self, path: str) -> None:
        key = os.path.normcase(os.path.normpath(path))
        kept = [p for p in self.get_recent_scenarios() if os.path.normcase(os.path.normpath(p)) != key]
        self._set(_RECENT_SCENARIOS_KEY, json.dumps(kept))

    def get_workspace_state(self) -> bytes | None:
        """The main window's saved dock and toolbar layout
        (QMainWindow.saveState), stored base64-encoded. None if never saved
        or unreadable."""
        raw = self._get(_WORKSPACE_STATE_KEY)
        if not raw:
            return None
        try:
            return base64.b64decode(raw)
        except ValueError:
            return None

    def set_workspace_state(self, state: bytes) -> None:
        self._set(_WORKSPACE_STATE_KEY, base64.b64encode(bytes(state)).decode("ascii"))
```

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_scenario_info.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the verify script and commit**

```bash
rm verify_scenario_info.py
git add fgcore/mapping/scenario_info.py fgcore/mapping/scenario.py fgcore/settings_store.py
git commit -m "feat(scenario): ScenarioInfo metadata (period, start position), optional meta in scenario files, recent list

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Scenario clock, sim speed, pause and runway start (pure clock + controller commands)

Spec section 5: FlightGear's `/sim/time/gmt` is the clock, Play/Pause maps to `/sim/freeze/master`, speeds are 1x/2x/4x/8x via `/sim/speed-up`, and the clock is set through `/sim/time/warp`. Spec section 2: the SUT starts on a runway or in the air.

**Files:**
- Create: `fgcore/scenario_clock.py`
- Modify: `fgcore/autopilot/controller.py` (constants, `compute_time_warp_for_utc`, `_set_paused_action`, `_reposition_to_airport_action`, methods `set_utc_time`, `set_sim_speed`, `set_paused`, `reposition_to_airport`)
- Modify: `fgcore/network/telnet_client.py` (`run`)
- Test: `verify_scenario_clock.py`

**Interfaces:**
- Produces (in `fgcore.scenario_clock`):
  - `SPEED_STEPS: tuple[int, ...] = (1, 2, 4, 8)`
  - `next_speed(current: int, direction: int) -> int` (direction +1 is faster, -1 is slower; clamps at both ends)
  - `parse_fg_gmt(text: str) -> datetime | None` (FlightGear's `YYYY-MM-DDTHH:MM:SS`, quoted or not, read as UTC)
  - `SYNC_TOLERANCE_SEC = 2.0`
  - `class ScenarioClock(start_utc: datetime, monotonic=time.monotonic)` with `now_utc() -> datetime`, `paused: bool`, `rate: float`, `set_paused(bool)`, `set_rate(float)`, `set_utc(datetime)`, `sync_from_flightgear(datetime) -> bool` (True if it adopted the reading)
  - `class SimElapsedClock(monotonic=time.monotonic)` with `now() -> float`, `paused`, `rate`, `set_paused(bool)`, `set_rate(float)`
- Produces (in `fgcore.autopilot.controller`): `SPEED_UP_PATH = "/sim/speed-up"`, `CLOCK_FREEZE_PATH = "/sim/freeze/clock"`, `FG_GMT_PATH = "/sim/time/gmt"`, `compute_time_warp_for_utc(target_utc, now=None) -> float`, `_set_paused_action(client, paused)`, `_reposition_to_airport_action(client, icao, runway)`, and `AutopilotController` methods `set_utc_time(target_utc: datetime)`, `set_sim_speed(multiplier: int)`, `set_paused(paused: bool)`, `reposition_to_airport(icao: str, runway: str)`.
- Produces: `TelnetPropertyClient.run(command: str) -> str` (FlightGear's reply line, for example `<completed>`).

- [ ] **Step 1: Write the failing test**

Create `verify_scenario_clock.py`:

```python
import os, sys, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta, timezone
from fgcore.scenario_clock import (
    SPEED_STEPS, SYNC_TOLERANCE_SEC, ScenarioClock, SimElapsedClock, next_speed, parse_fg_gmt,
)
from fgcore.autopilot import controller as ctl
from fgcore.network.telnet_client import TelnetPropertyClient, TelnetError

UTC = timezone.utc
assert SPEED_STEPS == (1, 2, 4, 8)
assert next_speed(1, +1) == 2 and next_speed(8, +1) == 8 and next_speed(1, -1) == 1 and next_speed(4, -1) == 2
assert next_speed(3, +1) == 4, "an off-list value snaps to the next step"
assert parse_fg_gmt("2026-12-06T06:30:05") == datetime(2026, 12, 6, 6, 30, 5, tzinfo=UTC)
assert parse_fg_gmt('"2026-12-06T06:30:05"') == datetime(2026, 12, 6, 6, 30, 5, tzinfo=UTC)
assert parse_fg_gmt("garbage") is None

t = [100.0]
mono = lambda: t[0]
start = datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
clock = ScenarioClock(start, monotonic=mono)
assert clock.paused and clock.now_utc() == start
t[0] += 10
assert clock.now_utc() == start, "a paused clock doesn't move"
clock.set_paused(False)
t[0] += 10
assert clock.now_utc() == start + timedelta(seconds=10)
clock.set_rate(4)
t[0] += 10
assert clock.now_utc() == start + timedelta(seconds=50)
clock.set_paused(True)
t[0] += 100
assert clock.now_utc() == start + timedelta(seconds=50)
clock.set_utc(start)
assert clock.now_utc() == start
assert not clock.sync_from_flightgear(start + timedelta(seconds=SYNC_TOLERANCE_SEC / 2)), "small drift ignored"
assert clock.sync_from_flightgear(start + timedelta(seconds=30))
assert clock.now_utc() == start + timedelta(seconds=30)

t[0] = 0.0
sim = SimElapsedClock(monotonic=mono)
assert not sim.paused and sim.now() == 0.0
t[0] = 5.0
assert sim.now() == 5.0
sim.set_rate(2)
t[0] = 10.0
assert sim.now() == 15.0
sim.set_paused(True)
t[0] = 50.0
assert sim.now() == 15.0
sim.set_paused(False)
t[0] = 51.0
assert sim.now() == 17.0

now = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)
assert ctl.compute_time_warp_for_utc(datetime(2026, 12, 6, 7, 0, tzinfo=UTC), now=now) == 3600.0
assert ctl.compute_time_warp_for_utc(datetime(2026, 12, 6, 5, 0, tzinfo=UTC), now=now) == -3600.0


class FakeClient:
    def __init__(self, run_reply="<completed>"):
        self.sets, self.runs, self.run_reply = [], [], run_reply
    def set(self, path, value):
        self.sets.append((path, value))
    def run(self, command):
        self.runs.append(command)
        return self.run_reply
    def batch(self):
        return contextlib.nullcontext()


fake = FakeClient()
ctl._reposition_to_airport_action(fake, "VOBL", "09")
paths = dict(fake.sets)
assert paths["/sim/presets/airport-id"] == "VOBL" and paths["/sim/presets/runway"] == "09"
assert paths["/sim/presets/runway-requested"] == "1" and paths["/sim/presets/onground"] == "1"
assert fake.runs == ["reposition"]
fake = FakeClient()
ctl._reposition_to_airport_action(fake, "VOBL", "")
assert dict(fake.sets)["/sim/presets/runway-requested"] == "0"
try:
    ctl._reposition_to_airport_action(FakeClient(run_reply="<failed>"), "VOBL", "")
except TelnetError:
    pass
else:
    raise AssertionError("a failed reposition must raise")

fake = FakeClient()
ctl._set_paused_action(fake, True)
assert dict(fake.sets) == {ctl.FULL_FREEZE_PATH: "1", ctl.CLOCK_FREEZE_PATH: "1"}
fake = FakeClient()
ctl._set_paused_action(fake, False)
assert dict(fake.sets) == {ctl.FULL_FREEZE_PATH: "0", ctl.CLOCK_FREEZE_PATH: "0"}

sent = []
client = TelnetPropertyClient.__new__(TelnetPropertyClient)
client._send = sent.append
client._read_line = lambda: "<completed>"
assert client.run("reposition") == "<completed>" and sent == ["run reposition"]
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_scenario_clock.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.scenario_clock'`.

- [ ] **Step 3: Create `fgcore/scenario_clock.py`**

```python
"""Scenario time for the animation toolbar (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 5). Pure, no Qt; the
monotonic time source is injectable so tests can drive it.

There are two clocks because they serve different needs:

- ScenarioClock is the UTC time shown in the toolbar and used to stamp
  Timeline intervals. It runs at the chosen speed while playing and stops
  while paused. It adopts FlightGear's own /sim/time/gmt whenever that
  drifts more than SYNC_TOLERANCE_SEC away: FlightGear is the authority,
  and the local extrapolation only smooths the display between 1 Hz polls.
- SimElapsedClock is a plain seconds counter for airborne-emitter paths,
  which are evaluated as "position after N seconds of flying". It also
  runs at the chosen speed and stops while paused, but it never jumps,
  because a jump would make every airborne emitter jump with it."""

import time
from datetime import datetime, timedelta, timezone
from typing import Callable

SPEED_STEPS: tuple[int, ...] = (1, 2, 4, 8)
SYNC_TOLERANCE_SEC = 2.0


def next_speed(current: int, direction: int) -> int:
    """The next SPEED_STEPS entry above (direction > 0) or below
    (direction < 0) current, clamped at both ends. A current value that
    isn't in SPEED_STEPS snaps to the nearest step in that direction."""
    if direction > 0:
        return next((s for s in SPEED_STEPS if s > current), SPEED_STEPS[-1])
    return next((s for s in reversed(SPEED_STEPS) if s < current), SPEED_STEPS[0])


def parse_fg_gmt(text: str) -> datetime | None:
    """FlightGear's /sim/time/gmt value (2026-12-06T06:30:05, sometimes
    quoted in the telnet reply) as an aware UTC datetime, or None if it
    doesn't parse."""
    cleaned = text.strip().strip('"').strip()
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc)


class ScenarioClock:
    """UTC scenario time. Stores an anchor (a UTC time plus the monotonic
    reading when it was taken) and extrapolates from it at `rate` while not
    paused. Every change of pause state or rate first re-anchors at the
    current reading, so time already elapsed is kept. Starts paused,
    matching a new scenario, which opens paused at its start time."""

    def __init__(self, start_utc: datetime, monotonic: Callable[[], float] = time.monotonic):
        self._monotonic = monotonic
        self._anchor_utc = start_utc
        self._anchor_mono = monotonic()
        self._rate = 1.0
        self._paused = True

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def rate(self) -> float:
        return self._rate

    def now_utc(self) -> datetime:
        if self._paused:
            return self._anchor_utc
        return self._anchor_utc + timedelta(seconds=(self._monotonic() - self._anchor_mono) * self._rate)

    def _rebase(self) -> None:
        self._anchor_utc = self.now_utc()
        self._anchor_mono = self._monotonic()

    def set_paused(self, paused: bool) -> None:
        self._rebase()
        self._paused = paused

    def set_rate(self, rate: float) -> None:
        self._rebase()
        self._rate = rate

    def set_utc(self, utc: datetime) -> None:
        self._anchor_utc = utc
        self._anchor_mono = self._monotonic()

    def sync_from_flightgear(self, fg_utc: datetime) -> bool:
        """Adopts FlightGear's clock if it differs from this clock by more
        than SYNC_TOLERANCE_SEC. /sim/time/gmt has one-second resolution
        and arrives 0.3-0.4 s late over telnet, so smaller differences are
        ignored; adopting them would make the display tick backwards.
        Returns whether the reading was adopted."""
        if abs((fg_utc - self.now_utc()).total_seconds()) <= SYNC_TOLERANCE_SEC:
            return False
        self.set_utc(fg_utc)
        return True


class SimElapsedClock:
    """Seconds of simulated flying for airborne-emitter paths: real
    monotonic seconds times `rate`, frozen while paused. Starts running at
    1x, which is today's behaviour (airborne emitters have always moved in
    real time)."""

    def __init__(self, monotonic: Callable[[], float] = time.monotonic):
        self._monotonic = monotonic
        self._base_sim = 0.0
        self._base_mono = monotonic()
        self._rate = 1.0
        self._paused = False

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def rate(self) -> float:
        return self._rate

    def now(self) -> float:
        if self._paused:
            return self._base_sim
        return self._base_sim + (self._monotonic() - self._base_mono) * self._rate

    def _rebase(self) -> None:
        self._base_sim = self.now()
        self._base_mono = self._monotonic()

    def set_paused(self, paused: bool) -> None:
        self._rebase()
        self._paused = paused

    def set_rate(self, rate: float) -> None:
        self._rebase()
        self._rate = rate
```

- [ ] **Step 4: Add `run` to `TelnetPropertyClient`**

In `fgcore/network/telnet_client.py`, after `get_float`, add:

```python
    def run(self, command: str) -> str:
        """Runs a FlightGear command (an "fgcommand", for example
        reposition) through the property server's `run` verb and returns
        its reply line: <completed> when the command ran, <failed>
        otherwise. The caller decides what a failure means."""
        self._send(f"run {command}")
        return self._read_line().strip()
```

- [ ] **Step 5: Add the clock, speed, pause and runway commands to `fgcore/autopilot/controller.py`**

Next to `TIME_WARP_PATH`, add:

```python
# Scenario clock and speed (animation toolbar, see fgcore/scenario_clock.py).
# /sim/speed-up multiplies FlightGear's simulation rate (flight dynamics and
# clock); FlightCore only ever writes one of fgcore.scenario_clock.
# SPEED_STEPS. /sim/freeze/clock stops the simulated clock (/sim/time/gmt)
# in the same way /sim/freeze/master stops the flight dynamics, so a paused
# scenario's time stands still too. /sim/time/gmt is read once a second for
# the toolbar clock.
SPEED_UP_PATH = "/sim/speed-up"
CLOCK_FREEZE_PATH = "/sim/freeze/clock"
FG_GMT_PATH = "/sim/time/gmt"
```

After `compute_time_warp_seconds`, add:

```python
def compute_time_warp_for_utc(target_utc: datetime, now: datetime | None = None) -> float:
    """The /sim/time/warp value (seconds added to the real system clock,
    see TIME_WARP_PATH) that puts FlightGear's simulated GMT at target_utc
    right now. Negative when target_utc is in the past."""
    if now is None:
        now = datetime.now(timezone.utc)
    return (target_utc - now).total_seconds()


def _set_paused_action(client: TelnetPropertyClient, paused: bool) -> None:
    """Freezes or releases both the flight dynamics (/sim/freeze/master)
    and the simulated clock (/sim/freeze/clock) in one burst, sent as
    "1"/"0" (see set_full_freeze's comment on why not Python bools)."""
    flag = "1" if paused else "0"
    with client.batch():
        client.set(FULL_FREEZE_PATH, flag)
        client.set(CLOCK_FREEZE_PATH, flag)


def _reposition_to_airport_action(client: TelnetPropertyClient, icao: str, runway: str) -> None:
    """Puts the SUT on the ground on a runway at icao using FlightGear's own
    start-position logic: it writes the /sim/presets/* fields the way
    FlightGear's own airport dialog does, then runs the `reposition`
    command, which re-reads them. A blank runway lets FlightGear pick the
    active runway for the current wind. The lat/lon/altitude presets are
    set to -9999 ("not given") so the airport and runway decide the
    position. Raises TelnetError if FlightGear reports that the command
    failed, so the controller's error signal reaches the UI."""
    with client.batch():
        client.set("/sim/presets/airport-id", icao)
        client.set("/sim/presets/runway", runway)
        client.set("/sim/presets/runway-requested", "1" if runway else "0")
        client.set("/sim/presets/parkpos", "")
        client.set("/sim/presets/latitude-deg", -9999)
        client.set("/sim/presets/longitude-deg", -9999)
        client.set("/sim/presets/altitude-ft", -9999)
        client.set("/sim/presets/airspeed-kt", 0)
        client.set("/sim/presets/offset-distance-nm", 0)
        client.set("/sim/presets/offset-azimuth-deg", 0)
        client.set("/sim/presets/glideslope-deg", 0)
        client.set("/sim/presets/onground", "1")
    reply = client.run("reposition")
    if "completed" not in reply:
        raise TelnetError(f"FlightGear couldn't move the aircraft to {icao} {runway}".strip() + f": {reply!r}")
```

Add these methods to `AutopilotController`, after `set_time_of_day`:

```python
    def set_utc_time(self, target_utc: datetime) -> None:
        """Jumps FlightGear's simulated clock to target_utc through
        /sim/time/warp; sun position and lighting follow. Used when a
        scenario starts or is reset to its start time."""
        warp_seconds = compute_time_warp_for_utc(target_utc)
        self._submit(lambda client: client.set(TIME_WARP_PATH, warp_seconds), "scenario_utc")

    def set_sim_speed(self, multiplier: int) -> None:
        """Sets FlightGear's simulation speed. multiplier must be one of
        fgcore.scenario_clock.SPEED_STEPS; anything else raises ValueError
        before anything reaches FlightGear."""
        if multiplier not in SPEED_STEPS:
            raise ValueError(f"speed {multiplier} not in {SPEED_STEPS}")
        self._submit(lambda client: client.set(SPEED_UP_PATH, multiplier), "sim_speed")

    def set_paused(self, paused: bool) -> None:
        """Animation toolbar Play/Pause: freezes or releases FlightGear's
        flight dynamics and clock together (see _set_paused_action)."""
        self._submit(lambda client: _set_paused_action(client, paused), "scenario_pause")

    def reposition_to_airport(self, icao: str, runway: str) -> None:
        """Puts the SUT on a runway at icao (a blank runway means
        FlightGear chooses). See _reposition_to_airport_action."""
        self._submit(lambda client: _reposition_to_airport_action(client, icao, runway), "reposition_airport")
```

Add `from fgcore.scenario_clock import SPEED_STEPS` to the module imports (`scenario_clock` imports nothing from `fgcore`, so there is no cycle). `set_full_freeze` stays as it is because other code still calls it. `set_paused` has its own label, so the two never coalesce with each other.

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_scenario_clock.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the verify script and commit**

```bash
rm verify_scenario_clock.py
git add fgcore/scenario_clock.py fgcore/autopilot/controller.py fgcore/network/telnet_client.py
git commit -m "feat(clock): scenario and sim-elapsed clocks; speed, pause, UTC and runway-start commands; telnet run

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Theme (`theme.qss`) and our own SVG icons

Spec section 8: one stylesheet that keeps the dark navy/teal look, 8 px spacing, one UI font (Segoe UI), 4 px radius, clear focus outlines and disabled states; about 30 SVG icons we draw ourselves, loaded through `QIcon`.

**Files:**
- Rename: `fgcore/gui/style.qss` → `fgcore/gui/theme.qss` (`git mv`)
- Modify: `fgcore/gui/theme.qss` (normalise radius and fonts, add the workspace rules below)
- Modify: `fgcore/gui/app.py` (load `theme.qss`, set the application font)
- Modify: `fgcore/gui/widgets/scenario_options_tree.py` (drop its `setStyleSheet`, set an object name)
- Create: `fgcore/gui/icons.py`, `fgcore/gui/icons/*.svg` (39 files, written by a throwaway generator)
- Test: `verify_theme_icons.py`

**Interfaces:**
- Produces: `fgcore.gui.icons.ICON_NAMES: tuple[str, ...]` and `fgcore.gui.icons.icon(name: str) -> QIcon` (raises `FileNotFoundError` for an unknown name). Later tasks call `icon("play")` and so on, using only names from `ICON_NAMES`.
- Produces these object names and dynamic properties, styled in `theme.qss` and used by later tasks: `QLabel#fieldError`, property `invalid="true"` on inputs, `QFrame#bannerWarning`, `QFrame#stopTimeBar`, `QLabel#clockReadout`, `QLabel#speedReadout`, `QLabel#pageTitle`, `QLabel#liveNote`, `QLabel#welcomeTitle`, `QLabel#welcomeSubtitle`, `QPushButton#welcomeAction`, `QWidget#fgPlaceholder`, `QTreeWidget#scenarioOptionsTree`, `QTreeWidget#objectBrowserTree`.

- [ ] **Step 1: Write the failing test**

Create `verify_theme_icons.py`:

```python
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.icons import ICON_NAMES, ICONS_DIR, icon

assert len(ICON_NAMES) >= 30
for name in ICON_NAMES:
    path = ICONS_DIR / f"{name}.svg"
    assert path.exists(), path
    text = path.read_text(encoding="utf-8")
    assert "http" not in text.replace('xmlns="http://www.w3.org/2000/svg"', ""), f"{name}: no external references"
    qicon = icon(name)
    assert not qicon.isNull(), name
    assert not qicon.pixmap(24, 24).isNull(), name
try:
    icon("no_such_icon")
except FileNotFoundError:
    pass
else:
    raise AssertionError("unknown icon must raise")

gui = Path("fgcore/gui")
assert (gui / "theme.qss").exists() and not (gui / "style.qss").exists()
qss = (gui / "theme.qss").read_text(encoding="utf-8")
for selector in ('[invalid="true"]', "QLabel#fieldError", "QFrame#bannerWarning", "QFrame#stopTimeBar",
                 "QLabel#clockReadout", "QDockWidget::title", "QToolBar", "QMenuBar", "QToolButton",
                 "QLabel#pageTitle", "QPushButton#welcomeAction", "QTreeWidget#scenarioOptionsTree"):
    assert selector in qss, selector
assert "Bahnschrift" not in qss, "one UI font family"
for radius in ("border-radius: 6px", "border-radius: 8px"):
    assert radius not in qss, radius

src = Path("fgcore/gui/widgets/scenario_options_tree.py").read_text(encoding="utf-8")
assert "setStyleSheet" not in src
import fgcore.gui.app as gui_app
assert gui_app._STYLE_PATH.name == "theme.qss"
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_theme_icons.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.icons'`.

- [ ] **Step 3: Generate the SVG icons**

Create a throwaway `make_icons.py` in the repo root and run it once (`python make_icons.py`). It writes 39 icons in a 24×24 grid with 1.8 px rounded strokes in the theme's text colour (`#dce6ef`); the SUT icon's fill uses the accent colour (`#52dcf5`). All shapes are original and drawn by us.

```python
from pathlib import Path

OUT = Path("fgcore/gui/icons")
OUT.mkdir(exist_ok=True)
FG = "#dce6ef"
ACCENT = "#52dcf5"
HEAD = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" '
        f'stroke="{FG}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">')
F = f'fill="{FG}" stroke="none"'
ICONS = {
    "new": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M12 11v6M9 14h6"/>',
    "open": '<path d="M3 6h6l2 2h10v11H3z"/>',
    "save": '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3"/><rect x="8" y="13" width="8" height="6"/>',
    "insert": '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M12 8v8M8 12h8"/>',
    "reset": f'<path d="M5 5v14"/><path d="M13 6l-6 6 6 6z" {F}/><path d="M20 6l-6 6 6 6z" {F}/>',
    "step_back": f'<path d="M6 6v12"/><path d="M18 6l-9 6 9 6z" {F}/>',
    "play": f'<path d="M8 5l11 7-11 7z" {F}/>',
    "pause": f'<rect x="6.5" y="5" width="4" height="14" rx="1" {F}/><rect x="13.5" y="5" width="4" height="14" rx="1" {F}/>',
    "step_forward": f'<path d="M6 6l9 6-9 6z" {F}/><path d="M18 6v12"/>',
    "reverse": f'<path d="M16 5L5 12l11 7z" {F}/>',
    "slower": f'<path d="M12 6l-7 6 7 6z" {F}/><path d="M20 6l-7 6 7 6z" {F}/>',
    "faster": f'<path d="M4 6l7 6-7 6z" {F}/><path d="M12 6l7 6-7 6z" {F}/>',
    "aircraft": f'<path d="M12 2l1.8 6.5L21 12.5v2l-7.2-2v4.6l2.2 2v1.4l-4-1-4 1v-1.4l2.2-2v-4.6L3 14.5v-2l7.2-4z" {F}/>',
    "sut": f'<circle cx="12" cy="12" r="10"/><path d="M12 5l1.3 4.6 4.7 2.6v1.4l-4.7-1.3v3l1.4 1.3v.9L12 16.8l-2.7.7v-.9l1.4-1.3v-3L6 13.6v-1.4l4.7-2.6z" fill="{ACCENT}" stroke="none"/>',
    "facility": f'<path d="M4 10a8 8 0 0 0 10 4z"/><path d="M9 12l6-6"/><circle cx="16" cy="5" r="1.5" {F}/><path d="M10 14v7M6 21h8"/>',
    "ship": '<path d="M3 15h18l-3 5H6z"/><path d="M7 15v-5h10v5"/><path d="M12 10V5M10 7h4"/>',
    "marine": '<path d="M4 16h16l-2.5 4h-11z"/><path d="M12 16V4l6 10h-6"/>',
    "waypoint": '<path d="M12 21s-6-6.2-6-11a6 6 0 0 1 12 0c0 4.8-6 11-6 11z"/><circle cx="12" cy="10" r="2"/>',
    "destination": '<path d="M6 21V4"/><path d="M6 4h11l-2 4 2 4H6"/>',
    "airport": '<path d="M9 3L6 21M15 3l3 18"/><path d="M12 5v2M12 10v3M12 16v3"/>',
    "radar": f'<circle cx="12" cy="12" r="2" {F}/><path d="M7.8 16.2a6 6 0 0 1 0-8.4M16.2 7.8a6 6 0 0 1 0 8.4"/><path d="M5 19a10 10 0 0 1 0-14M19 5a10 10 0 0 1 0 14"/>',
    "sensor": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "scenario": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c3 3 3 15 0 18c-3-3-3-15 0-18z"/>',
    "properties": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "delete": '<path d="M4 7h16M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
    "rename": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
    "zoom_to": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/><path d="M10.5 8v5M8 10.5h5"/>',
    "follow": '<rect x="3" y="7" width="13" height="10" rx="2"/><path d="M16 10l5-3v10l-5-3"/>',
    "connect": '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
    "disconnect": '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/><path d="M3 3l18 18"/>',
    "layout_split": '<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="M12 5v14"/>',
    "layout_map": '<path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/>',
    "layout_3d": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    "timeline": '<path d="M3 20h18"/><rect x="4" y="5" width="8" height="3" rx="1"/><rect x="9" y="10" width="10" height="3" rx="1"/><rect x="6" y="15" width="6" height="3" rx="1"/>',
    "help": f'<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7v.5"/><circle cx="12" cy="17" r=".8" {F}/>',
    "warning": f'<path d="M12 3l10 18H2z"/><path d="M12 10v5"/><circle cx="12" cy="18" r=".8" {F}/>',
    "launch": f'<circle cx="12" cy="12" r="9"/><path d="M10 8l6 4-6 4z" {F}/>',
    "exit": '<path d="M14 4h5v16h-5"/><path d="M10 8l-4 4 4 4M6 12h10"/>',
    "screenshot": '<rect x="3" y="6" width="18" height="13" rx="2"/><circle cx="12" cy="12.5" r="3.5"/><path d="M8 6l1.5-2h5L16 6"/>',
}
for name, body in ICONS.items():
    (OUT / f"{name}.svg").write_text(HEAD + body + "</svg>\n", encoding="utf-8")
print(len(ICONS), "icons written")
```

Expected output: `39 icons written`. Then `rm make_icons.py`.

- [ ] **Step 4: Create `fgcore/gui/icons.py`**

```python
"""FlightCore's own icon set: hand-written SVGs in fgcore/gui/icons/
(24x24, theme text colour), loaded through QIcon via Qt's SVG image
plugin. Nothing is downloaded or taken from another product. Call icon()
only after QApplication exists."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QIcon

ICONS_DIR = Path(__file__).resolve().parent / "icons"

ICON_NAMES: tuple[str, ...] = (
    "new", "open", "save", "insert", "reset", "step_back", "play", "pause", "step_forward", "reverse",
    "slower", "faster", "aircraft", "sut", "facility", "ship", "marine", "waypoint", "destination", "airport",
    "radar", "sensor", "scenario", "properties", "delete", "rename", "zoom_to", "follow", "connect",
    "disconnect", "layout_split", "layout_map", "layout_3d", "timeline", "help", "warning", "launch", "exit",
    "screenshot",
)


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    """The QIcon for fgcore/gui/icons/<name>.svg, cached so every caller
    shares one instance. Raises FileNotFoundError for a name with no
    file, so a typo fails loudly instead of showing a blank button."""
    path = ICONS_DIR / f"{name}.svg"
    if not path.is_file():
        raise FileNotFoundError(f"no icon named {name!r} in {ICONS_DIR}")
    return QIcon(str(path))
```

- [ ] **Step 5: Rename and update the stylesheet**

Run `git mv fgcore/gui/style.qss fgcore/gui/theme.qss`. Then in `theme.qss`:

1. Update the header comment's typography paragraph: UI text is Segoe UI throughout; live numeric readouts use Cascadia Mono, falling back to Consolas (both ship with Windows); corners are 4 px.
2. Replace every `border-radius: 6px;` and `border-radius: 8px;` with `border-radius: 4px;`.
3. Replace every `font-family: "Bahnschrift", "Segoe UI", sans-serif;` with `font-family: "Segoe UI", sans-serif;` (remove any other `Bahnschrift` mention too).
4. Add `QDateTimeEdit` to the four input selector lists (normal, `:hover`, `:focus`, `:disabled`) next to `QComboBox`, so date fields look like every other input.
5. Change the tab-section comment `/* -- tabs (Flight / Aircraft (SUT) / ...) */` to `/* -- tabs (dialogs and dock contents) */`.
6. Append this block at the end of the file:

```css
/* -- STK-style workspace (Phase 0a) ----------------------------------------
   Menu bar, toolbars, docks, the Object Browser tree, inline field
   validation and the welcome/properties windows. Same palette as above:
   #070b11 background, #0c141d chrome, #23374a hairlines, #52dcf5 accent. */

QMenuBar {
    background-color: #0c141d;
    border-bottom: 1px solid #23374a;
    padding: 2px 4px;
}

QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}

QMenuBar::item:selected {
    background-color: #235a76;
    color: #ffffff;
}

QToolBar {
    background-color: #0c141d;
    border: none;
    border-bottom: 1px solid #23374a;
    padding: 4px;
    spacing: 4px;
}

QToolBar::separator {
    width: 1px;
    background: #23374a;
    margin: 4px 6px;
}

QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 4px;
    color: #dce6ef;
}

QToolButton:hover {
    background-color: #172636;
    border-color: #37546e;
}

QToolButton:pressed, QToolButton:checked {
    background-color: #1e3a4c;
    border-color: #52dcf5;
}

QToolButton:focus, QPushButton:focus {
    border-color: #52dcf5;
}

QToolButton:disabled {
    color: #4c5c6c;
}

QDockWidget {
    color: #dce6ef;
}

QDockWidget::title {
    background-color: #0f1923;
    border-bottom: 1px solid #23374a;
    padding: 6px 8px;
    text-align: left;
    font-weight: 600;
}

QTreeWidget, QTreeView {
    background-color: #0a1119;
    alternate-background-color: #0d1620;
    border: 1px solid #1c2a38;
    border-radius: 4px;
}

QTreeView::item {
    padding: 3px 2px;
}

QTreeView::item:selected {
    background-color: #235a76;
    color: #ffffff;
}

QTreeView::item:hover:!selected {
    background-color: #13202d;
}

QTreeWidget#scenarioOptionsTree::item:has-children {
    border-bottom: 1px solid #23374a;
    margin-top: 4px;
}

QLineEdit[invalid="true"], QSpinBox[invalid="true"], QDoubleSpinBox[invalid="true"],
QComboBox[invalid="true"], QDateTimeEdit[invalid="true"], QPlainTextEdit[invalid="true"] {
    border: 1px solid #ff6b6b;
}

QLabel#fieldError {
    color: #ff8a8a;
    font-size: 9pt;
    padding: 0 0 2px 2px;
}

QFrame#bannerWarning, QFrame#stopTimeBar {
    background-color: #2e220b;
    border: 1px solid #c8962a;
    border-radius: 4px;
}

QFrame#bannerWarning QLabel, QFrame#stopTimeBar QLabel {
    background: transparent;
    color: #ffd98a;
}

QLabel#clockReadout, QLabel#speedReadout {
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 10.5pt;
    color: #7fe8d4;
    padding: 0 8px;
}

QLabel#pageTitle {
    font-size: 12pt;
    font-weight: 600;
    color: #eaf6ff;
    padding-bottom: 4px;
    border-bottom: 1px solid #23374a;
}

QLabel#liveNote {
    color: #8fa2b3;
    font-style: italic;
}

QLabel#welcomeTitle {
    font-size: 20pt;
    font-weight: 600;
    color: #eaf6ff;
}

QLabel#welcomeSubtitle {
    color: #8fa2b3;
}

QPushButton#welcomeAction {
    text-align: left;
    padding: 12px 16px;
    font-size: 11pt;
}

QWidget#fgPlaceholder {
    background-color: #05080c;
}
```

- [ ] **Step 6: Point `app.py` at `theme.qss` and set the font**

In `fgcore/gui/app.py`, change `_STYLE_PATH` to `Path(__file__).resolve().parent / "theme.qss"`, update the comment that mentions `style.qss`, and after creating the `QApplication` add:

```python
    # One UI font for every widget (spec section 8). Segoe UI ships with
    # Windows; nothing is downloaded. Numeric readouts pick their
    # monospace face in theme.qss.
    app.setFont(QFont("Segoe UI", 10))
```

with `from PySide6.QtGui import QFont, QIcon`. Then run `git grep --untracked -n "style.qss" -- "*.py" "progress/*.md" "docs/superpowers/specs/*.md"` and update every remaining code or comment reference to `theme.qss`. Old dated plan and spec documents stay as written.

- [ ] **Step 7: Remove the options tree's private stylesheet**

In `fgcore/gui/widgets/scenario_options_tree.py`, replace the `self.setStyleSheet(...)` call (and the comment above it) with:

```python
        # Row padding and the separator under each category root come
        # from theme.qss (QTreeWidget#scenarioOptionsTree), the one
        # application stylesheet.
        self.setObjectName("scenarioOptionsTree")
```

- [ ] **Step 8: Run the test and confirm it passes**

Run: `python verify_theme_icons.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 9: Delete the verify script and commit**

```bash
rm verify_theme_icons.py
git add fgcore/gui/theme.qss fgcore/gui/style.qss fgcore/gui/app.py fgcore/gui/icons.py fgcore/gui/icons/*.svg fgcore/gui/widgets/scenario_options_tree.py
git commit -m "feat(ui): theme.qss (one font, 4px radius, workspace rules) and our own SVG icon set

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git add fgcore/gui/style.qss` stages the deletion half of the rename.) Also stage any file whose `style.qss` reference you updated in Step 6.

---

### Task 7: Scenario forms and the New Scenario wizard

Spec section 2: Name (required, safe as a file name), Description, Location (folder, default `scenarios/`), Start/Stop UTC (default start is now rounded up to the next half hour, stop is start + 2 h, stop after start), SUT aircraft (the launcher's list), Start position (airport + runway, either On runway, the default, or Airborne with altitude, speed and heading). The same two forms are reused by the Properties window in Task 12b.

**Files:**
- Create: `fgcore/gui/widgets/field_errors.py`
- Create: `fgcore/gui/widgets/scenario_forms.py` (`AirportChoice`, `airport_choices`, `to_qdatetime`, `from_qdatetime`, `ScenarioBasicForm`, `StartPositionForm`)
- Create: `fgcore/gui/widgets/new_scenario_dialog.py`
- Test: `verify_new_scenario.py`

**Interfaces:**
- Consumes: `ScenarioInfo`, `StartPosition`, `default_start_utc`, `default_stop_utc`, `validate_scenario_info` (Task 4).
- Produces:
  - `field_errors.make_error_label() -> QLabel` and `field_errors.set_field_error(field: QWidget, error_label: QLabel, message: str | None) -> None`
  - `scenario_forms.AirportChoice(icao: str, name: str, lat: float, lon: float)` with property `label`; `airport_choices() -> list[AirportChoice]`
  - `scenario_forms.ScenarioBasicForm(show_folder: bool = True, parent=None)`: signal `changed`; methods `set_values(info: ScenarioInfo)`, `apply_to(info: ScenarioInfo) -> ScenarioInfo`, `show_errors(errors: dict[str, str])`
  - `scenario_forms.StartPositionForm(aircraft_ids: list[str], airports: list[AirportChoice], parent=None)`: signal `changed`; methods `set_values(info)`, `apply_to(info) -> ScenarioInfo`, `show_errors(errors)`, `selected_airport() -> AirportChoice | None`
  - `NewScenarioDialog(aircraft_ids: list[str], default_aircraft: str, airports: list[AirportChoice], default_airport_icao: str, default_folder: str, parent=None, now: datetime | None = None)` with `scenario_info() -> ScenarioInfo`. `accept()` refuses to close while there are errors, including "a scenario file with this name already exists in that folder".

- [ ] **Step 1: Write the failing test**

Create `verify_new_scenario.py`:

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Yes))
TMP = tempfile.mkdtemp(prefix="fc_verify_")

from datetime import datetime, timedelta, timezone
from fgcore.gui.widgets.new_scenario_dialog import NewScenarioDialog
from fgcore.gui.widgets.scenario_forms import AirportChoice, airport_choices, from_qdatetime, to_qdatetime

UTC = timezone.utc
choices = airport_choices()
assert choices and all(c.icao and c.icao == c.icao.strip() for c in choices)
dt = datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
assert from_qdatetime(to_qdatetime(dt)) == dt

airports = [AirportChoice("VOBL", "Bengaluru", 13.1979, 77.7063), AirportChoice("VABB", "Mumbai", 19.0887, 72.8679)]
dialog = NewScenarioDialog(["c172p", "f16"], "f16", airports, "VOBL", TMP, now=datetime(2026, 12, 6, 6, 12, tzinfo=UTC))
info = dialog.scenario_info()
assert info.start_utc == datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
assert info.stop_utc == info.start_utc + timedelta(hours=2)
assert info.sut_aircraft == "f16" and info.folder == TMP
assert info.start_position.mode == "runway" and info.start_position.airport_icao == "VOBL"
assert info.name  # a default name is filled in

# empty name -> stays open, error shown under the field
dialog.basic_form.name_edit.setText("   ")
dialog.accept()
assert dialog.result() != QDialog.Accepted
assert not dialog.basic_form._error_labels["name"].isHidden()
assert dialog.basic_form.name_edit.property("invalid") is True

# stop before start -> error
dialog.basic_form.name_edit.setText("Alpha")
dialog.basic_form.stop_edit.setDateTime(to_qdatetime(datetime(2026, 12, 6, 6, 0, tzinfo=UTC)))
dialog.accept()
assert dialog.result() != QDialog.Accepted
assert not dialog.basic_form._error_labels["stop_utc"].isHidden()
assert dialog.basic_form._error_labels["name"].isHidden(), "fixed field clears its error"

# airborne start
dialog.basic_form.stop_edit.setDateTime(to_qdatetime(datetime(2026, 12, 6, 9, 0, tzinfo=UTC)))
dialog.start_form.airborne_radio.setChecked(True)
dialog.start_form.altitude_spin.setValue(5000)
dialog.start_form.speed_spin.setValue(250)
dialog.start_form.heading_spin.setValue(90)
info = dialog.scenario_info()
assert info.start_position.mode == "airborne" and info.start_position.altitude_ft == 5000
assert abs(info.start_position.lat - 13.1979) < 1e-3, "airborne start defaults to the airport position"

# an existing file with the same name is refused
open(os.path.join(TMP, "Alpha.json"), "w").close()
dialog.accept()
assert dialog.result() != QDialog.Accepted
assert "exists" in dialog.basic_form._error_labels["name"].text()
dialog.basic_form.name_edit.setText("Bravo")
dialog.accept()
assert dialog.result() == QDialog.Accepted
assert dialog.scenario_info().name == "Bravo"
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_new_scenario.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.new_scenario_dialog'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/field_errors.py`**

```python
"""Inline field validation display used by every FlightCore form (spec
section 8: "a red border plus a message under the field, not a popup").
theme.qss draws any input with the dynamic property invalid="true" with
a red border and styles QLabel#fieldError as the message."""

from PySide6.QtWidgets import QLabel, QWidget


def make_error_label() -> QLabel:
    """A hidden, word-wrapped QLabel#fieldError to place under one field."""
    label = QLabel()
    label.setObjectName("fieldError")
    label.setWordWrap(True)
    label.setVisible(False)
    return label


def set_field_error(field: QWidget, error_label: QLabel, message: str | None) -> None:
    """Shows message under field and marks field invalid; None or "" clears
    both. unpolish/polish makes Qt re-read the dynamic property at once
    instead of on the next unrelated style refresh."""
    invalid = bool(message)
    field.setProperty("invalid", invalid)
    field.style().unpolish(field)
    field.style().polish(field)
    error_label.setText(message or "")
    error_label.setVisible(invalid)
```

- [ ] **Step 4: Create `fgcore/gui/widgets/scenario_forms.py`**

```python
"""The two scenario forms shared by the New Scenario wizard and the
Properties window (docs/superpowers/specs/2026-12-06-stk-style-workspace-
design.md, sections 2 and 4), so neither form is ever built twice:

- ScenarioBasicForm: name, description, folder (optional) and the time
  period in UTC.
- StartPositionForm: the SUT aircraft and where the SUT starts, either on
  a runway at an airport from our offline airport list, or airborne at a
  position, altitude, speed and heading.

Both forms only read and write ScenarioInfo values (apply_to returns an
updated copy). Validation is fgcore.mapping.scenario_info.
validate_scenario_info; show_errors puts each message under its field."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone

from PySide6.QtCore import QDateTime, Qt, QTimeZone, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QCompleter, QDateTimeEdit, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.mapping.airports import load_major_airports
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

_UTC = QTimeZone.utc()
_DATETIME_FORMAT = "dd MMM yyyy  HH:mm:ss 'UTC'"
DEFAULT_AIRBORNE_ALTITUDE_FT = 3000.0
DEFAULT_AIRBORNE_SPEED_KT = 250.0


@dataclass(frozen=True)
class AirportChoice:
    icao: str
    name: str
    lat: float
    lon: float

    @property
    def label(self) -> str:
        return f"{self.icao}  {self.name}"


def airport_choices() -> list[AirportChoice]:
    """Our offline airport list (fgcore/data/major_airports.csv through
    load_major_airports, whose marker names are "ICAO Name"), sorted by
    ICAO code."""
    choices = []
    for marker in load_major_airports():
        icao, _, name = marker.name.partition(" ")
        choices.append(AirportChoice(icao.strip(), name.strip(), marker.lat, marker.lon))
    return sorted(choices, key=lambda c: c.icao)


def to_qdatetime(dt: datetime) -> QDateTime:
    """A Python aware datetime as a UTC QDateTime (whole seconds)."""
    return QDateTime.fromSecsSinceEpoch(int(dt.timestamp()), _UTC)


def from_qdatetime(qdt: QDateTime) -> datetime:
    """A QDateTime as an aware UTC Python datetime (whole seconds)."""
    return datetime.fromtimestamp(qdt.toSecsSinceEpoch(), tz=timezone.utc)


def _utc_edit() -> QDateTimeEdit:
    edit = QDateTimeEdit()
    edit.setTimeZone(_UTC)
    edit.setDisplayFormat(_DATETIME_FORMAT)
    edit.setCalendarPopup(True)
    return edit


def _spin(minimum: float, maximum: float, decimals: int, suffix: str, value: float = 0.0) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setSuffix(suffix)
    spin.setValue(value)
    return spin


def _with_error(field: QWidget, error_label: QLabel) -> QWidget:
    """field with its error label directly under it, as one form cell."""
    cell = QWidget()
    layout = QVBoxLayout(cell)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    layout.addWidget(field)
    layout.addWidget(error_label)
    return cell


class ScenarioBasicForm(QWidget):
    """Name, description, folder and UTC start/stop. show_folder=False
    hides the folder row (the Properties window's Basic page: an open
    scenario's folder is its file's folder, changed only by Save As)."""

    changed = Signal()

    def __init__(self, show_folder: bool = True, parent=None):
        super().__init__(parent)
        self._show_folder = show_folder
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("For example: Western sector run 1")
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText("Optional notes about this scenario")
        self.description_edit.setFixedHeight(64)
        self.folder_edit = QLineEdit()
        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self._on_browse_folder)
        self.start_edit = _utc_edit()
        self.stop_edit = _utc_edit()
        self._error_labels = {key: make_error_label() for key in ("name", "folder", "stop_utc")}

        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(8)
        folder_layout.addWidget(self.folder_edit, stretch=1)
        folder_layout.addWidget(browse_button)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("Name:", _with_error(self.name_edit, self._error_labels["name"]))
        form.addRow("Description:", self.description_edit)
        if show_folder:
            form.addRow("Location:", _with_error(folder_row, self._error_labels["folder"]))
        form.addRow("Start (UTC):", self.start_edit)
        form.addRow("Stop (UTC):", _with_error(self.stop_edit, self._error_labels["stop_utc"]))

        self.name_edit.textChanged.connect(self.changed)
        self.description_edit.textChanged.connect(self.changed)
        self.folder_edit.textChanged.connect(self.changed)
        self.start_edit.dateTimeChanged.connect(self.changed)
        self.stop_edit.dateTimeChanged.connect(self.changed)

    def _on_browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose the scenario folder", self.folder_edit.text())
        if path:
            self.folder_edit.setText(path)

    def set_values(self, info: ScenarioInfo) -> None:
        """Fills every field from info without emitting `changed`."""
        widgets = (self.name_edit, self.description_edit, self.folder_edit, self.start_edit, self.stop_edit)
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.name_edit.setText(info.name)
            self.description_edit.setPlainText(info.description)
            self.folder_edit.setText(info.folder)
            self.start_edit.setDateTime(to_qdatetime(info.start_utc))
            self.stop_edit.setDateTime(to_qdatetime(info.stop_utc))
        finally:
            for widget in widgets:
                widget.blockSignals(False)

    def apply_to(self, info: ScenarioInfo) -> ScenarioInfo:
        """A copy of info with this form's fields. The folder is only taken
        from the form when the folder row is shown."""
        return replace(
            info,
            name=self.name_edit.text().strip(),
            description=self.description_edit.toPlainText().strip(),
            folder=self.folder_edit.text().strip() if self._show_folder else info.folder,
            start_utc=from_qdatetime(self.start_edit.dateTime()),
            stop_utc=from_qdatetime(self.stop_edit.dateTime()),
        )

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._error_labels["name"], errors.get("name"))
        set_field_error(self.folder_edit, self._error_labels["folder"], errors.get("folder"))
        set_field_error(self.stop_edit, self._error_labels["stop_utc"], errors.get("stop_utc"))


class StartPositionForm(QWidget):
    """SUT aircraft plus the start position. The runway page takes an
    airport (typed or picked, matched against our airport list by ICAO or
    name) and an optional runway; the airborne page takes lat/lon (filled
    from the chosen airport until edited), altitude, speed and heading."""

    changed = Signal()

    def __init__(self, aircraft_ids: list[str], airports: list[AirportChoice], parent=None):
        super().__init__(parent)
        self._airports = list(airports)
        self.aircraft_combo = QComboBox()
        self.aircraft_combo.setEditable(True)
        self.aircraft_combo.setInsertPolicy(QComboBox.NoInsert)
        self.aircraft_combo.addItems(aircraft_ids)

        self.runway_radio = QRadioButton("On a runway")
        self.airborne_radio = QRadioButton("Airborne")
        self.runway_radio.setChecked(True)
        mode_group = QButtonGroup(self)
        mode_group.addButton(self.runway_radio)
        mode_group.addButton(self.airborne_radio)

        self.airport_combo = QComboBox()
        self.airport_combo.setEditable(True)
        self.airport_combo.setInsertPolicy(QComboBox.NoInsert)
        for choice in self._airports:
            self.airport_combo.addItem(choice.label, choice)
        completer = QCompleter([c.label for c in self._airports], self.airport_combo)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.airport_combo.setCompleter(completer)
        self.runway_edit = QLineEdit()
        self.runway_edit.setPlaceholderText("Active runway (FlightGear chooses)")

        self.lat_spin = _spin(-90.0, 90.0, 5, " °")
        self.lon_spin = _spin(-180.0, 180.0, 5, " °")
        self.altitude_spin = _spin(0.0, 60000.0, 0, " ft", DEFAULT_AIRBORNE_ALTITUDE_FT)
        self.speed_spin = _spin(0.0, 2000.0, 0, " kt", DEFAULT_AIRBORNE_SPEED_KT)
        self.heading_spin = _spin(0.0, 359.9, 1, " °")
        self._error_labels = {
            key: make_error_label() for key in ("airport", "start_point", "altitude_ft", "speed_kt", "heading_deg")
        }
        # The airborne lat/lon follow the chosen airport until the user
        # edits either spin box by hand.
        self._airborne_point_edited = False

        runway_page = QWidget()
        runway_form = QFormLayout(runway_page)
        runway_form.setContentsMargins(0, 0, 0, 0)
        runway_form.setSpacing(8)
        runway_form.addRow("Runway:", self.runway_edit)

        airborne_page = QWidget()
        airborne_form = QFormLayout(airborne_page)
        airborne_form.setContentsMargins(0, 0, 0, 0)
        airborne_form.setSpacing(8)
        point_row = QWidget()
        point_layout = QHBoxLayout(point_row)
        point_layout.setContentsMargins(0, 0, 0, 0)
        point_layout.setSpacing(8)
        point_layout.addWidget(QLabel("Lat"))
        point_layout.addWidget(self.lat_spin)
        point_layout.addWidget(QLabel("Lon"))
        point_layout.addWidget(self.lon_spin)
        airborne_form.addRow("Position:", _with_error(point_row, self._error_labels["start_point"]))
        airborne_form.addRow("Altitude:", _with_error(self.altitude_spin, self._error_labels["altitude_ft"]))
        airborne_form.addRow("Speed:", _with_error(self.speed_spin, self._error_labels["speed_kt"]))
        airborne_form.addRow("Heading:", _with_error(self.heading_spin, self._error_labels["heading_deg"]))

        self._mode_stack = QStackedWidget()
        self._mode_stack.addWidget(runway_page)
        self._mode_stack.addWidget(airborne_page)

        mode_row = QWidget()
        mode_layout = QHBoxLayout(mode_row)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(16)
        mode_layout.addWidget(self.runway_radio)
        mode_layout.addWidget(self.airborne_radio)
        mode_layout.addStretch(1)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("SUT aircraft:", self.aircraft_combo)
        form.addRow("Airport:", _with_error(self.airport_combo, self._error_labels["airport"]))
        form.addRow("Start:", mode_row)
        form.addRow(self._mode_stack)

        self.runway_radio.toggled.connect(self._on_mode_toggled)
        self.airport_combo.currentIndexChanged.connect(self._on_airport_changed)
        self.lat_spin.valueChanged.connect(self._on_point_edited)
        self.lon_spin.valueChanged.connect(self._on_point_edited)
        for signal in (
            self.aircraft_combo.currentTextChanged, self.airport_combo.currentTextChanged,
            self.runway_edit.textChanged, self.altitude_spin.valueChanged, self.speed_spin.valueChanged,
            self.heading_spin.valueChanged,
        ):
            signal.connect(self.changed)

    def _on_mode_toggled(self, runway_checked: bool) -> None:
        self._mode_stack.setCurrentIndex(0 if runway_checked else 1)
        self.changed.emit()

    def _on_point_edited(self, _value: float) -> None:
        self._airborne_point_edited = True
        self.changed.emit()

    def _on_airport_changed(self, _index: int) -> None:
        self._fill_point_from_airport()
        self.changed.emit()

    def _fill_point_from_airport(self) -> None:
        """Copies the chosen airport's reference point into the airborne
        lat/lon, unless the user has already typed their own point."""
        airport = self.selected_airport()
        if airport is None or self._airborne_point_edited:
            return
        for spin, value in ((self.lat_spin, airport.lat), (self.lon_spin, airport.lon)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    def selected_airport(self) -> AirportChoice | None:
        """The airport matching the combo's text: an exact item label, or a
        leading ICAO code typed by hand (case-insensitive). None when
        nothing matches."""
        text = self.airport_combo.currentText().strip()
        if not text:
            return None
        index = self.airport_combo.findText(text)
        if index >= 0:
            return self.airport_combo.itemData(index)
        code = text.split()[0].upper()
        return next((c for c in self._airports if c.icao == code), None)

    def set_values(self, info: ScenarioInfo) -> None:
        """Fills every field from info without emitting `changed`."""
        position = info.start_position
        self.blockSignals(True)
        try:
            self.aircraft_combo.setCurrentText(info.sut_aircraft)
            match = next((c for c in self._airports if c.icao == position.airport_icao), None)
            self.airport_combo.setCurrentText(match.label if match is not None else position.airport_icao)
            self.runway_edit.setText(position.runway)
            (self.runway_radio if position.mode == "runway" else self.airborne_radio).setChecked(True)
            self._mode_stack.setCurrentIndex(0 if position.mode == "runway" else 1)
            if position.mode == "airborne" and position.lat is not None and position.lon is not None:
                for spin, value in ((self.lat_spin, position.lat), (self.lon_spin, position.lon)):
                    spin.blockSignals(True)
                    spin.setValue(value)
                    spin.blockSignals(False)
                self._airborne_point_edited = True
                self.altitude_spin.setValue(position.altitude_ft)
                self.speed_spin.setValue(position.speed_kt)
                self.heading_spin.setValue(position.heading_deg)
            else:
                self._airborne_point_edited = False
                self._fill_point_from_airport()
        finally:
            self.blockSignals(False)

    def apply_to(self, info: ScenarioInfo) -> ScenarioInfo:
        airport = self.selected_airport()
        icao = airport.icao if airport is not None else ""
        if self.runway_radio.isChecked():
            position = StartPosition(
                mode="runway", airport_icao=icao, runway=self.runway_edit.text().strip().upper(),
                lat=airport.lat if airport is not None else None, lon=airport.lon if airport is not None else None,
            )
        else:
            position = StartPosition(
                mode="airborne", airport_icao=icao, lat=self.lat_spin.value(), lon=self.lon_spin.value(),
                altitude_ft=self.altitude_spin.value(), speed_kt=self.speed_spin.value(),
                heading_deg=self.heading_spin.value(),
            )
        return replace(info, sut_aircraft=self.aircraft_combo.currentText().strip(), start_position=position)

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.airport_combo, self._error_labels["airport"], errors.get("airport"))
        set_field_error(self.lat_spin, self._error_labels["start_point"], errors.get("start_point"))
        set_field_error(self.altitude_spin, self._error_labels["altitude_ft"], errors.get("altitude_ft"))
        set_field_error(self.speed_spin, self._error_labels["speed_kt"], errors.get("speed_kt"))
        set_field_error(self.heading_spin, self._error_labels["heading_deg"], errors.get("heading_deg"))
```

Note: the airborne page's error checks only make sense in airborne mode, and `validate_scenario_info` only returns those keys in airborne mode, so stale airborne errors disappear on the next `show_errors` call.

- [ ] **Step 5: Create `fgcore/gui/widgets/new_scenario_dialog.py`**

```python
"""New Scenario wizard (docs/superpowers/specs/2026-12-06-stk-style-
workspace-design.md, section 2). One dialog: ScenarioBasicForm (name,
description, location, period) above StartPositionForm (SUT aircraft and
start position). Create stays disabled in effect until the input is
valid: accept() re-validates and shows each problem under its field
instead of closing."""

import os
from datetime import datetime

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGroupBox, QLabel, QVBoxLayout

from fgcore.gui.widgets.scenario_forms import AirportChoice, ScenarioBasicForm, StartPositionForm
from fgcore.mapping.scenario_info import (
    ScenarioInfo, StartPosition, default_start_utc, default_stop_utc, validate_scenario_info,
)

DEFAULT_SCENARIO_NAME = "Scenario1"


class NewScenarioDialog(QDialog):
    def __init__(
        self, aircraft_ids: list[str], default_aircraft: str, airports: list[AirportChoice],
        default_airport_icao: str, default_folder: str, parent=None, now: datetime | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("New Scenario")
        self.setMinimumWidth(520)
        start = default_start_utc(now)
        airport = next((a for a in airports if a.icao == default_airport_icao), None)
        self._base_info = ScenarioInfo(
            name=DEFAULT_SCENARIO_NAME, folder=default_folder, start_utc=start, stop_utc=default_stop_utc(start),
            sut_aircraft=default_aircraft,
            start_position=StartPosition(
                mode="runway", airport_icao=default_airport_icao,
                lat=airport.lat if airport is not None else None, lon=airport.lon if airport is not None else None,
            ),
        )
        self.basic_form = ScenarioBasicForm(show_folder=True)
        self.start_form = StartPositionForm(aircraft_ids, airports)
        self.basic_form.set_values(self._base_info)
        self.start_form.set_values(self._base_info)
        self.basic_form.name_edit.selectAll()

        title = QLabel("Create a scenario")
        title.setObjectName("pageTitle")
        scenario_group = QGroupBox("Scenario")
        QVBoxLayout(scenario_group).addWidget(self.basic_form)
        start_group = QGroupBox("SUT and start position")
        QVBoxLayout(start_group).addWidget(self.start_form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Create")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(title)
        layout.addWidget(scenario_group)
        layout.addWidget(start_group)
        layout.addWidget(buttons)

    def scenario_info(self) -> ScenarioInfo:
        return self.start_form.apply_to(self.basic_form.apply_to(self._base_info))

    def accept(self) -> None:
        """Validates (validate_scenario_info plus "that file already exists",
        which needs the file system and so isn't in the pure validator)
        and closes only when everything is valid."""
        info = self.scenario_info()
        errors = validate_scenario_info(info)
        if "name" not in errors and "folder" not in errors and os.path.exists(info.file_path()):
            errors["name"] = "A scenario with this name already exists in that folder."
        self.basic_form.show_errors(errors)
        self.start_form.show_errors(errors)
        if errors:
            return
        super().accept()
```

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_new_scenario.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the verify script and commit**

```bash
rm verify_new_scenario.py
git add fgcore/gui/widgets/field_errors.py fgcore/gui/widgets/scenario_forms.py fgcore/gui/widgets/new_scenario_dialog.py
git commit -m "feat(ui): New Scenario wizard with shared scenario and start-position forms, inline validation

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Welcome window and the scenario lifecycle (replaces the mode chooser)

Spec section 1: a Welcome window with Create a Scenario, Open a Scenario..., Recent scenarios (last 8; a missing file is greyed out and removed on click, with a message), Quick Fly (Live Mode), Help, Exit, and the FlightGear status line. FlightGear keeps auto-launching in the background, frozen until a scenario starts. The Scenario Plan dialog and the setup-phase map builder are retired. Spec section 3: the File menu has New, Open, Open Recent, Save, Save As, Close Scenario (back to Welcome) and Exit.

**Files:**
- Create: `fgcore/gui/widgets/welcome_window.py`
- Modify: `fgcore/gui/main_window.py` (constructor parameter `welcome_window`; scenario lifecycle methods; File menu; save/load refactor; delete `set_app_mode`, `_app_mode`, `_on_reopen_setup_window`, the "Scenario > Setup Window..." menu and the connection bar's Home button)
- Modify: `fgcore/gui/widgets/map_panel.py` (remove the Save/Load Scenario buttons and their signals, `set_scenarios_dir`, `set_simulation_mode_active`; rename `simulation_start_requested` → `move_sut_requested`)
- Modify: `fgcore/gui/widgets/map_view.py` (remove `set_simulation_mode_active` and its gating; the right-click action is always shown as "Move SUT Here..."; rename the signal; add `center_on(lat, lon)`)
- Modify: `fgcore/gui/app.py` (show `WelcomeWindow`)
- Delete: `fgcore/gui/widgets/scenario_setup_window.py`, `fgcore/gui/widgets/scenario_plan_dialog.py`
- Test: `verify_welcome_lifecycle.py`

**Interfaces:**
- Consumes: `ScenarioInfo`, `scenario_meta_dict`, `scenario_info_from_dict`, `iso_utc` (Task 4); `NewScenarioDialog`, `airport_choices` (Task 7); `AutopilotController.set_paused`, `reposition_to_airport`, `set_utc_time` (Task 5); `AppSettingsStore.get/add/remove_recent_scenario`, `fg_home_problem`, `DEFAULT_FG_HOME_GUESS` (Tasks 2, 4); `icon()` (Task 6).
- Produces on `MainWindow`:
  - constructor `MainWindow(parent=None, flightgear_launcher=None, settings_store=None, welcome_window=None, db_path=None)` (`setup_window` is renamed `welcome_window`)
  - `build_new_scenario_dialog() -> NewScenarioDialog`
  - `start_new_scenario(info: ScenarioInfo) -> bool`, `open_scenario_file(path: str) -> bool`, `start_quick_fly() -> None`
  - `save_scenario() -> bool`, `save_scenario_as() -> bool`, `close_scenario() -> bool`
  - attributes `_scenario_info: ScenarioInfo | None`, `_scenario_path: str | None`, `_scenario_start_pending: bool`, `_launched_aircraft_id: str | None`
  - `_set_scenario_modified(modified: bool)`, `_maybe_save_changes() -> bool`, `_clear_scenario_objects()`, `_read_valid_scenario(path) -> dict | None`, `_populate_scenario(data) -> bool`, `_build_scenario_data() -> dict`, `_apply_scenario_start()`
  - actions `_new_scenario_action`, `_open_scenario_action`, `_save_scenario_action`, `_save_scenario_as_action`, `_close_scenario_action`, `_exit_action`; menu `self._menus: dict[str, QMenu]` with key `"file"` (Task 9 adds the other menus to this dict)
- Produces on `MapView`: `center_on(lat: float, lon: float) -> None`; signal `move_sut_requested(float, float)` (was `simulation_start_requested`). On `MapPanel`: the forwarded signal `move_sut_requested(float, float)`.
- Produces: `WelcomeWindow(parent=None, db_path=None, auto_launch: bool = True)` with `main_window` property, `show_welcome()`, `cancel_flightgear_readiness_wait()`.

- [ ] **Step 1: Write the failing test**

Create `verify_welcome_lifecycle.py`:

```python
import os, sys, json, tempfile, importlib.util
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Yes))
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from datetime import datetime, timedelta, timezone
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

assert importlib.util.find_spec("fgcore.gui.widgets.scenario_setup_window") is None
assert importlib.util.find_spec("fgcore.gui.widgets.scenario_plan_dialog") is None

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
main = welcome.main_window
welcome.show_welcome()
assert welcome.isVisible() and not main.isVisible()
assert not hasattr(main._map_panel, "scenario_save_requested")
assert hasattr(main._map_panel.map_view, "move_sut_requested")
assert "file" in main._menus

# a recent entry whose file is gone: shown, then removed on click
missing = os.path.join(TMP, "gone.json")
main._settings_store.add_recent_scenario(missing)
welcome._refresh_recent_list()
assert welcome._recent_list.count() == 1
welcome._on_recent_activated(welcome._recent_list.item(0))
assert main._settings_store.get_recent_scenarios() == []

# create
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="Alpha", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p", start_position=StartPosition(mode="runway", airport_icao="VOBL",
                                                                        lat=13.1979, lon=77.7063))
assert welcome._create_scenario(info)
path = os.path.join(TMP, "Alpha.json")
assert os.path.exists(path) and json.load(open(path))["meta"]["start_utc"] == "2026-12-06T06:30:00Z"
assert main.isVisible() and not welcome.isVisible()
assert main._scenario_path == path and "Alpha" in main.windowTitle()
assert main._settings_store.get_recent_scenarios()[0] == path
assert main._scenario_start_pending, "no FlightGear connection: start is applied on connect"
assert not main.isWindowModified()

# modified flag
main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
assert main.isWindowModified()
assert main.save_scenario()
assert not main.isWindowModified()
assert len(json.load(open(path))["emitters"]) == 1

# save as
path2 = os.path.join(TMP, "Bravo.json")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path2, ""))
assert main.save_scenario_as()
assert main._scenario_path == path2 and os.path.exists(path2)
assert main._scenario_info.name == "Bravo"

# close back to welcome
assert main.close_scenario()
assert welcome.isVisible() and not main.isVisible()
assert main._marker_store.load_all() == []
assert main._scenario_info is None

# open (new format)
assert welcome._open_path(path)
assert main.isVisible() and main._scenario_info.name == "Alpha"
assert len([m for m in main._marker_store.load_all() if m.kind.is_emitter]) == 1
main.close_scenario()

# open an old-format file (no meta)
old_path = os.path.join(TMP, "Old.json")
json.dump({"schema_version": 1, "name": "Old", "emitters": [],
           "sut": {"lat": 12.9, "lon": 77.6, "altitude_ft": 3000.0, "heading_deg": 90.0, "speed_kt": 120.0,
                   "teleport": True}}, open(old_path, "w"))
assert welcome._open_path(old_path)
assert main._scenario_info.start_position.mode == "airborne"
main.close_scenario()

# quick fly
welcome._on_quick_fly_clicked()
assert main.isVisible() and main._scenario_path is None and "Untitled" in main.windowTitle()

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_welcome_lifecycle.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.welcome_window'`.

- [ ] **Step 3: Map changes (`map_view.py`, `map_panel.py`)**

In `fgcore/gui/widgets/map_view.py`:
- Rename the signal `simulation_start_requested = Signal(float, float)` to `move_sut_requested = Signal(float, float)`, and its emit site (around line 1431).
- Delete `set_simulation_mode_active` and the attribute it sets. In the right-click menu builder, add the action unconditionally with the text `"Move SUT Here..."` (it was only added in Simulation Mode, labelled "Start Scenario Here"), and update the comment to say it teleports the SUT to the clicked point after asking altitude, heading and speed.
- Add after `center_latlon`:

```python
    def center_on(self, lat: float, lon: float) -> None:
        """Pans the map so lat/lon is at the centre, keeping the zoom.
        Used by the Object Browser's Zoom To and when a scenario opens at
        its start position."""
        self._center_lat = lat
        self._center_lon = lon
        self._invalidate_static()
```

In `fgcore/gui/widgets/map_panel.py`:
- Rename the forwarded `simulation_start_requested` signal to `move_sut_requested` (declaration and the `self.map_view....connect(...)` line).
- Delete `scenario_save_requested`, `scenario_load_requested`, the Save Scenario.../Load Scenario... toolbar buttons and their click handlers, `set_scenarios_dir` and the attribute it sets, and `set_simulation_mode_active`.

- [ ] **Step 4: Refactor scenario save/load in `MainWindow` into reusable pieces**

In `fgcore/gui/main_window.py`:

1. Rename the constructor parameter `setup_window` to `welcome_window` and the attribute `self._setup_window` to `self._welcome_window` (uses at about lines 1184, 6395-6397).
2. Delete `set_app_mode`, `_on_reopen_setup_window`, `self._app_mode`, the `scenario_menu = self.menuBar().addMenu("Scenario")` block with `_reopen_setup_action`, the `_ConnectionBar.home_button`, its `home_requested` signal and the `home_requested.connect(...)` line.
3. Remove the `self._map_panel.scenario_save_requested.connect(...)`, `scenario_load_requested.connect(...)` and `set_scenarios_dir(...)` lines. Change `self._map_panel.simulation_start_requested.connect(self._on_simulation_start_requested)` to `self._map_panel.move_sut_requested.connect(self._on_move_sut_requested)` and rename the handler `_on_simulation_start_requested` to `_on_move_sut_requested` (update its docstring: "Map right-click Move SUT Here...").
4. Replace `_on_scenario_save_requested` with `_build_scenario_data`: keep its emitter, SUT and background collection code unchanged, and end with

```python
        info = self._scenario_info
        name = info.name if info is not None else "Untitled"
        meta = scenario_meta_dict(info) if info is not None else None
        return build_scenario_dict(name, emitters, sut, background, meta=meta)
```

   (delete its old file-writing and overwrite-prompt code; Save/Save As below own writing).
5. Split `_on_scenario_load_requested(path)` into three methods, moving its code without changing behaviour:
   - `_read_valid_scenario(self, path: str) -> dict | None`: the read, `validate_scenario_dict` and pattern dry-run part. It shows the same `QMessageBox.critical` messages and returns `None` on any failure, otherwise the dict.
   - `_clear_scenario_objects(self) -> None`: the teardown part (remove every marker through `_on_marker_remove_requested`, `_on_clear_target()`, `self._marker_store.remove_all()`, `self._refresh_markers()`). The map background is a map setting, not scenario content, so it is not cleared.
   - `_populate_scenario(self, data: dict) -> bool`: the emitter-creation and background part of the `try` block. **Remove the final `sut.teleport` reposition**: `_apply_scenario_start` now places the SUT for every file (an old file's `sut` block becomes an airborne start position through `scenario_info_from_dict`). It keeps the `except Exception` message and returns `False` there, otherwise `True`.
6. Add imports: `from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_from_dict, scenario_meta_dict`, `from fgcore.gui.widgets.new_scenario_dialog import NewScenarioDialog`, `from fgcore.gui.widgets.scenario_forms import airport_choices`, `from fgcore.gui.icons import icon`; make sure `save_scenario_file` and `QFileDialog` are imported.

- [ ] **Step 5: Add the scenario lifecycle to `MainWindow`**

In `__init__`, before the menus are built, add:

```python
        # The open scenario (docs/superpowers/specs/2026-12-06-stk-style-
        # workspace-design.md, sections 1-2). None while the Welcome window
        # is showing. _scenario_path is None for an unsaved scenario (Quick
        # Fly). _scenario_start_pending is set when a scenario opened
        # before FlightGear was connected, so _on_autopilot_connected
        # applies the start position and time once it is.
        self._scenario_info: ScenarioInfo | None = None
        self._scenario_path: str | None = None
        self._scenario_start_pending = False
        # The aircraft FlightCore last launched FlightGear with (None when
        # FlightGear was already running or hasn't been launched by us), so
        # a scenario asking for a different SUT aircraft can say a
        # FlightGear restart is needed.
        self._launched_aircraft_id: str | None = None
        self._menus: dict[str, QMenu] = {}
        self._build_file_menu()
```

In `_on_flightgear_launch_requested`, right before the launcher's launch call, add `self._launched_aircraft_id = self._flightgear_launcher_panel.aircraft()`.

At the end of `_on_autopilot_connected`, add:

```python
        if self._scenario_start_pending:
            self._apply_scenario_start()
```

Add this section to `MainWindow` (after the existing scenario helpers):

```python
    # -- scenario lifecycle (Welcome window and File menu) ---------------------

    def _build_file_menu(self) -> None:
        """File menu (spec section 3). Its New/Open/Save actions are also
        placed on the scenario toolbar (Task 9)."""
        menu = self.menuBar().addMenu("&File")
        self._menus["file"] = menu
        self._new_scenario_action = menu.addAction(icon("new"), "&New Scenario...")
        self._new_scenario_action.setShortcut(QKeySequence.New)
        self._new_scenario_action.triggered.connect(self._on_new_scenario_action)
        self._open_scenario_action = menu.addAction(icon("open"), "&Open Scenario...")
        self._open_scenario_action.setShortcut(QKeySequence.Open)
        self._open_scenario_action.triggered.connect(self._on_open_scenario_action)
        self._recent_menu = menu.addMenu("Open &Recent")
        self._recent_menu.aboutToShow.connect(self._rebuild_recent_menu)
        menu.addSeparator()
        self._save_scenario_action = menu.addAction(icon("save"), "&Save")
        self._save_scenario_action.setShortcut(QKeySequence.Save)
        self._save_scenario_action.triggered.connect(self.save_scenario)
        self._save_scenario_as_action = menu.addAction("Save &As...")
        self._save_scenario_as_action.setShortcut(QKeySequence.SaveAs)
        self._save_scenario_as_action.triggered.connect(self.save_scenario_as)
        self._close_scenario_action = menu.addAction("&Close Scenario")
        self._close_scenario_action.triggered.connect(self.close_scenario)
        menu.addSeparator()
        self._exit_action = menu.addAction(icon("exit"), "E&xit")
        self._exit_action.setShortcut(QKeySequence.Quit)
        self._exit_action.triggered.connect(self.close)

    def _rebuild_recent_menu(self) -> None:
        """Fills File > Open Recent from the stored list each time it opens.
        A file that no longer exists is shown disabled with "(missing)"."""
        self._recent_menu.clear()
        recent = self._settings_store.get_recent_scenarios()
        if not recent:
            self._recent_menu.addAction("(no recent scenarios)").setEnabled(False)
            return
        for path in recent:
            exists = os.path.exists(path)
            action = self._recent_menu.addAction(Path(path).stem + ("" if exists else "  (missing)"))
            action.setToolTip(path)
            action.setEnabled(exists)
            action.triggered.connect(lambda _checked=False, p=path: self._open_recent_path(p))

    def _open_recent_path(self, path: str) -> None:
        if self._maybe_save_changes():
            self.open_scenario_file(path)

    def build_new_scenario_dialog(self) -> NewScenarioDialog:
        """The New Scenario wizard filled with this app's choices: the
        launcher's aircraft list and current aircraft, our airport list,
        the saved default airport and the scenarios/ folder. Shared by the
        Welcome window and File > New so both open the same dialog."""
        panel = self._flightgear_launcher_panel
        return NewScenarioDialog(
            panel.available_aircraft(), panel.aircraft(), airport_choices(),
            self._settings_store.get_default_airport(), str(SCENARIOS_DIR), self,
        )

    def _on_new_scenario_action(self) -> None:
        if not self._maybe_save_changes():
            return
        dialog = self.build_new_scenario_dialog()
        if dialog.exec() == QDialog.Accepted:
            self.start_new_scenario(dialog.scenario_info())

    def _on_open_scenario_action(self) -> None:
        if not self._maybe_save_changes():
            return
        path, _filter = QFileDialog.getOpenFileName(
            self, "Open Scenario", str(SCENARIOS_DIR), "FlightCore scenarios (*.json)"
        )
        if path:
            self.open_scenario_file(path)

    def start_new_scenario(self, info: ScenarioInfo) -> bool:
        """New Scenario wizard OK. Clears the current scenario, adopts info
        and writes the new scenario file at once, so it is on disk and in
        the recent list before the first Save. Then the SUT is put at the
        start position at the scenario start time, paused
        (_apply_scenario_start). Returns False, with a message, if the file
        can't be written."""
        self._clear_scenario_objects()
        self._scenario_info = info
        self._scenario_path = info.file_path()
        try:
            os.makedirs(info.folder, exist_ok=True)
            save_scenario_file(self._scenario_path, self._build_scenario_data())
        except OSError as exc:
            QMessageBox.critical(self, "Create Scenario failed", f"Could not write {self._scenario_path}:\n{exc}")
            self._scenario_info = None
            self._scenario_path = None
            return False
        self._settings_store.add_recent_scenario(self._scenario_path)
        self._note_sut_aircraft(info.sut_aircraft)
        self._set_scenario_modified(False)
        self._apply_scenario_start()
        return True

    def open_scenario_file(self, path: str) -> bool:
        """Opens a scenario file (new or old format). The current scenario
        is cleared only after the file has been read and validated, so a bad
        file leaves the workspace as it was."""
        data = self._read_valid_scenario(path)
        if data is None:
            return False
        self._clear_scenario_objects()
        self._scenario_info = scenario_info_from_dict(data, path)
        self._scenario_path = path
        if not self._populate_scenario(data):
            self._set_scenario_modified(True)
            return False
        self._settings_store.add_recent_scenario(path)
        self._note_sut_aircraft(self._scenario_info.sut_aircraft)
        self._set_scenario_modified(False)
        self._apply_scenario_start()
        self.statusBar().showMessage(f"Scenario opened from {path}", 5000)
        return True

    def start_quick_fly(self) -> None:
        """Quick Fly (Live Mode): an unnamed, unsaved scenario with only the
        SUT, and FlightGear unfrozen at once, like Live Mode before."""
        self._clear_scenario_objects()
        now = datetime.now(timezone.utc).replace(microsecond=0)
        self._scenario_info = ScenarioInfo(
            name="Untitled", folder=str(SCENARIOS_DIR), start_utc=now, stop_utc=now + timedelta(hours=2),
        )
        self._scenario_path = None
        self._scenario_start_pending = False
        self._set_scenario_modified(False)
        if self._autopilot is not None:
            self._autopilot.set_paused(False)

    def _note_sut_aircraft(self, aircraft_id: str) -> None:
        """Selects the scenario's SUT aircraft in the launcher (so the next
        launch flies it) and says so if the running FlightGear was launched
        with a different one."""
        if not aircraft_id:
            return
        self._flightgear_launcher_panel.set_selected_aircraft(aircraft_id)
        if (
            self._flightgear_launcher.is_running
            and self._launched_aircraft_id is not None
            and self._launched_aircraft_id != aircraft_id
        ):
            self.statusBar().showMessage(
                f"This scenario's SUT is {aircraft_id}, but FlightGear is flying {self._launched_aircraft_id} - "
                "stop and relaunch FlightGear to switch.",
                15000,
            )

    def _apply_scenario_start(self) -> None:
        """Puts the SUT at the scenario's start position and FlightGear's
        clock at the scenario start time, paused (spec section 2). Runway
        starts use FlightGear's own runway placement
        (reposition_to_airport); airborne starts use the existing teleport
        (reposition_aircraft). Without a FlightGear connection nothing is
        sent yet: _scenario_start_pending makes _on_autopilot_connected
        call this again once connected."""
        info = self._scenario_info
        if info is None:
            return
        position = info.start_position
        if position.lat is not None and position.lon is not None:
            self._map_panel.map_view.center_on(position.lat, position.lon)
        if self._autopilot is None:
            self._scenario_start_pending = True
            return
        self._scenario_start_pending = False
        self._autopilot.set_paused(True)
        if position.mode == "runway":
            self._autopilot.reposition_to_airport(position.airport_icao, position.runway)
        elif position.lat is not None and position.lon is not None:
            self._autopilot.reposition_aircraft(
                position.lat, position.lon, position.altitude_ft, position.heading_deg, position.speed_kt,
            )
        self._autopilot.set_utc_time(info.start_utc)

    def _write_scenario(self, path: str) -> bool:
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            save_scenario_file(path, self._build_scenario_data())
        except OSError as exc:
            QMessageBox.critical(self, "Save Scenario failed", f"Could not write {path}:\n{exc}")
            return False
        self._settings_store.add_recent_scenario(path)
        self._set_scenario_modified(False)
        self.statusBar().showMessage(f"Scenario saved to {path}", 5000)
        return True

    def save_scenario(self) -> bool:
        """File > Save. An unsaved scenario (Quick Fly) goes to Save As."""
        if self._scenario_info is None:
            return False
        if self._scenario_path is None:
            return self.save_scenario_as()
        return self._write_scenario(self._scenario_path)

    def save_scenario_as(self) -> bool:
        """File > Save As. The chosen file's name becomes the scenario name
        and its folder the scenario folder. The file dialog asks before
        overwriting."""
        if self._scenario_info is None:
            return False
        start_dir = self._scenario_path or self._scenario_info.file_path()
        path, _filter = QFileDialog.getSaveFileName(
            self, "Save Scenario As", start_dir, "FlightCore scenarios (*.json)"
        )
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        self._scenario_info = replace(self._scenario_info, name=Path(path).stem, folder=os.path.dirname(path))
        self._scenario_path = path
        return self._write_scenario(path)

    def close_scenario(self) -> bool:
        """File > Close Scenario: offers to save, clears the scenario,
        pauses FlightGear and goes back to the Welcome window."""
        if not self._maybe_save_changes():
            return False
        self._clear_scenario_objects()
        self._scenario_info = None
        self._scenario_path = None
        self._scenario_start_pending = False
        self._set_scenario_modified(False)
        if self._autopilot is not None:
            self._autopilot.set_paused(True)
        self.hide()
        if self._welcome_window is not None:
            self._welcome_window.show_welcome()
        return True

    def _set_scenario_modified(self, modified: bool) -> None:
        """Records unsaved changes and shows them in the title bar
        ("Name* - FlightCore")."""
        self.setWindowModified(modified)
        name = self._scenario_info.name if self._scenario_info is not None else "No scenario"
        self.setWindowTitle(f"{name}[*] - FlightCore")

    def _maybe_save_changes(self) -> bool:
        """Before anything that would drop unsaved changes: asks Save /
        Discard / Cancel. Returns True when it's fine to go on."""
        if self._scenario_info is None or not self.isWindowModified():
            return True
        reply = QMessageBox.question(
            self, "Unsaved changes", f'Save changes to "{self._scenario_info.name}"?',
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save,
        )
        if reply == QMessageBox.Save:
            return self.save_scenario()
        return reply == QMessageBox.Discard
```

Add imports `from dataclasses import replace`, `from datetime import datetime, timedelta, timezone` (merge with any existing `datetime` import; the module already uses `datetime.now()` in `_on_screenshot_clicked`), `QKeySequence` (QtGui), `QMenu` and `QDialog` (QtWidgets) as needed.

Call `self._set_scenario_modified(True)` at the end of: `_on_emitter_added`, `_on_marker_remove_requested`, `_on_point_added`, `_on_airborne_route_set` and `_on_pattern_start_requested`. `open_scenario_file` and `start_new_scenario` reset it to False after populating, so loading doesn't count as a change.

In `closeEvent`, make this the very first statement:

```python
        if not self._maybe_save_changes():
            event.ignore()
            return
```

Then replace `self._setup_window` with `self._welcome_window` in the rest of `closeEvent`.

- [ ] **Step 6: Create `fgcore/gui/widgets/welcome_window.py`**

```python
"""WelcomeWindow - FlightCore's startup window (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 1). Replaces
ScenarioSetupWindow's Live/Simulation mode chooser.

It owns the app's one FlightGearLauncher and one AppSettingsStore and
builds the one MainWindow (hidden), exactly as ScenarioSetupWindow did, so
there is a single FlightGear process and a single settings connection.
It also keeps ScenarioSetupWindow's FlightGear auto-launch and telnet
readiness probe (moved here unchanged; see "When FlightGear is ready"
below) and its status line.

Buttons: Create a Scenario (New Scenario wizard), Open a Scenario (file
picker on scenarios/), Recent scenarios (last 8; a missing file is
greyed out and removed when clicked), Quick Fly (Live Mode: an unsaved
scenario with only the SUT, FlightGear unfrozen at once), How to Use
(progress/HOW_TO_USE.md in the default viewer) and Exit. Every scenario
choice hands off to MainWindow and hides this window. MainWindow's File >
Close Scenario shows it again (show_welcome).

A banner warns when the saved FlightGear home folder looks wrong
(fgcore.settings_store.fg_home_problem) and offers the default
%APPDATA%\\flightgear.org.

When FlightGear is ready: a probe connects to FlightGear's telnet port and
waits for the server's first bytes (its "Hello" banner). A TCP connect
alone isn't enough, because FlightGear opens its telnet socket before its
main loop services it. The probe is asynchronous (QTcpSocket) so this
window stays responsive. It runs once at startup, before launching
anything, so an already-running FlightGear is used instead of starting a
second fgfs.exe; after a launch it repeats every _READINESS_POLL_INTERVAL_MS
until FlightGear answers or _READINESS_GIVE_UP_SEC passes. Once FlightGear
answers: MainWindow.auto_connect(), then pause it while this window is
showing."""

import os
import time
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtNetwork import QTcpSocket
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QVBoxLayout, QWidget,
)

from fgcore.config import DEFAULT_SETTINGS
from fgcore.gui.icons import icon
from fgcore.gui.main_window import DB_PATH, SCENARIOS_DIR, MainWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.mapping.scenario_info import ScenarioInfo
from fgcore.settings_store import DEFAULT_FG_HOME_GUESS, AppSettingsStore, fg_home_problem

_READINESS_POLL_INTERVAL_MS = 1000
_READINESS_GIVE_UP_SEC = 120.0
_PROBE_GREETING_TIMEOUT_MS = 2000
_FLIGHTGEAR_GONE_STATUSES = ("Error", "Not Running", "Stopped")
HOW_TO_USE_PATH = Path(__file__).resolve().parents[3] / "progress" / "HOW_TO_USE.md"
_MISSING_COLOR = QColor("#4c5c6c")


class WelcomeWindow(QWidget):
    def __init__(self, parent=None, db_path=None, auto_launch: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Welcome to FlightCore")
        self.setMinimumSize(720, 460)
        resolved_db = db_path if db_path is not None else DB_PATH
        self._flightgear_launcher = FlightGearLauncher(self)
        self._settings_store = AppSettingsStore(resolved_db)
        self._main_window = MainWindow(
            flightgear_launcher=self._flightgear_launcher, settings_store=self._settings_store,
            welcome_window=self, db_path=resolved_db,
        )
        self._handing_off = False
        self._flightgear_settled = False
        self._flightgear_ready = False
        self._checking_for_running_flightgear = False
        self._probe_socket: QTcpSocket | None = None
        self._readiness_deadline = 0.0
        self._readiness_timer = QTimer(self)
        self._readiness_timer.setInterval(_READINESS_POLL_INTERVAL_MS)
        self._readiness_timer.timeout.connect(self._on_readiness_tick)
        self._probe_greeting_timer = QTimer(self)
        self._probe_greeting_timer.setSingleShot(True)
        self._probe_greeting_timer.setInterval(_PROBE_GREETING_TIMEOUT_MS)
        self._probe_greeting_timer.timeout.connect(self._on_probe_failed)
        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)

        self._build_ui()
        self._refresh_recent_list()
        self._refresh_fg_home_banner()
        if auto_launch:
            self._auto_launch_flightgear()
        else:
            self._status_label.setText("FlightGear: not started (auto-launch off)")

    @property
    def main_window(self) -> MainWindow:
        return self._main_window

    # -- layout ------------------------------------------------------------------

    def _build_ui(self) -> None:
        title = QLabel("FlightCore")
        title.setObjectName("welcomeTitle")
        subtitle = QLabel("Scenario workspace - FlightGear flies, FlightCore plans and analyses.")
        subtitle.setObjectName("welcomeSubtitle")

        self._banner = QFrame()
        self._banner.setObjectName("bannerWarning")
        self._banner_label = QLabel()
        self._banner_label.setWordWrap(True)
        self._use_default_home_button = QPushButton("Use the default folder")
        self._use_default_home_button.clicked.connect(self._on_use_default_fg_home)
        dismiss_button = QPushButton("Dismiss")
        dismiss_button.clicked.connect(self._banner.hide)
        banner_layout = QHBoxLayout(self._banner)
        banner_layout.setContentsMargins(8, 8, 8, 8)
        banner_layout.setSpacing(8)
        warning_icon = QLabel()
        warning_icon.setPixmap(icon("warning").pixmap(20, 20))
        banner_layout.addWidget(warning_icon)
        banner_layout.addWidget(self._banner_label, stretch=1)
        banner_layout.addWidget(self._use_default_home_button)
        banner_layout.addWidget(dismiss_button)

        actions = QVBoxLayout()
        actions.setSpacing(8)
        for text, icon_name, handler in (
            ("Create a Scenario...", "new", self._on_create_clicked),
            ("Open a Scenario...", "open", self._on_open_clicked),
            ("Quick Fly (Live Mode)", "aircraft", self._on_quick_fly_clicked),
            ("How to Use FlightCore", "help", self._on_help_clicked),
            ("Exit", "exit", self.close),
        ):
            button = QPushButton(icon(icon_name), text)
            button.setObjectName("welcomeAction")
            button.clicked.connect(handler)
            actions.addWidget(button)
        actions.addStretch(1)

        recent_title = QLabel("Recent scenarios")
        recent_title.setObjectName("pageTitle")
        self._recent_list = QListWidget()
        self._recent_list.setObjectName("recentScenarios")
        self._recent_list.itemActivated.connect(self._on_recent_activated)
        self._recent_list.itemClicked.connect(self._on_recent_activated)
        recent_column = QVBoxLayout()
        recent_column.setSpacing(8)
        recent_column.addWidget(recent_title)
        recent_column.addWidget(self._recent_list, stretch=1)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(actions, stretch=1)
        body.addLayout(recent_column, stretch=1)

        self._status_label = QLabel("FlightGear: checking...")
        self._status_label.setObjectName("apLiveReadout")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 16)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._banner)
        layout.addLayout(body, stretch=1)
        layout.addWidget(self._status_label)

    def _refresh_recent_list(self) -> None:
        """Lists the stored recent scenarios. A file that no longer exists
        is greyed out with "(missing)"; activating it removes it."""
        self._recent_list.clear()
        for path in self._settings_store.get_recent_scenarios():
            exists = os.path.exists(path)
            item = QListWidgetItem(icon("scenario"), Path(path).stem + ("" if exists else "  (missing)"))
            item.setToolTip(path)
            item.setData(256, path)  # Qt.UserRole
            if not exists:
                item.setForeground(_MISSING_COLOR)
            self._recent_list.addItem(item)
        if self._recent_list.count() == 0:
            placeholder = QListWidgetItem("No recent scenarios yet")
            placeholder.setFlags(placeholder.flags() & ~placeholder.flags())
            self._recent_list.addItem(placeholder)

    def _refresh_fg_home_banner(self) -> None:
        problem = fg_home_problem(self._settings_store.get_fg_home_path())
        if problem is None:
            self._banner.hide()
            return
        default_ok = bool(DEFAULT_FG_HOME_GUESS) and fg_home_problem(DEFAULT_FG_HOME_GUESS) is None
        self._banner_label.setText(
            problem + (f" The default is {DEFAULT_FG_HOME_GUESS}." if default_ok else
                       " Set it in Scenario Properties > FlightGear.")
        )
        self._use_default_home_button.setVisible(default_ok)
        self._banner.show()

    def _on_use_default_fg_home(self) -> None:
        self._settings_store.set_fg_home_path(DEFAULT_FG_HOME_GUESS)
        self._main_window._emitters_panel.set_fg_home_path(DEFAULT_FG_HOME_GUESS)
        self._refresh_fg_home_banner()

    def show_welcome(self) -> None:
        """Shown at startup and again by MainWindow.close_scenario."""
        self._refresh_recent_list()
        self._refresh_fg_home_banner()
        self.show()
        self.raise_()
        self.activateWindow()

    # -- scenario choices --------------------------------------------------------

    def _on_create_clicked(self) -> None:
        dialog = self._main_window.build_new_scenario_dialog()
        dialog.setParent(self, dialog.windowFlags())
        if dialog.exec() == QDialog.Accepted:
            self._create_scenario(dialog.scenario_info())

    def _create_scenario(self, info: ScenarioInfo) -> bool:
        if not self._main_window.start_new_scenario(info):
            return False
        self._hand_off()
        return True

    def _on_open_clicked(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Open Scenario", str(SCENARIOS_DIR), "FlightCore scenarios (*.json)"
        )
        if path:
            self._open_path(path)

    def _open_path(self, path: str) -> bool:
        if not self._main_window.open_scenario_file(path):
            return False
        self._hand_off()
        return True

    def _on_recent_activated(self, item: QListWidgetItem) -> None:
        path = item.data(256)
        if not path:
            return
        if not os.path.exists(path):
            QMessageBox.information(
                self, "Scenario not found", f"{path}\n\nno longer exists. It has been removed from the recent list."
            )
            self._settings_store.remove_recent_scenario(path)
            self._refresh_recent_list()
            return
        self._open_path(path)

    def _on_quick_fly_clicked(self) -> None:
        self._main_window.start_quick_fly()
        self._hand_off()

    def _on_help_clicked(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(HOW_TO_USE_PATH)))

    def _hand_off(self) -> None:
        """Shows the workspace and hides this window. Connects to
        FlightGear now if the readiness wait already finished; while it is
        still running, its own _on_flightgear_ready connects."""
        self._main_window.show()
        if self._flightgear_settled:
            self._main_window.auto_connect()
        self._handing_off = True
        self.hide()
        self._handing_off = False
```

Then copy these methods from `fgcore/gui/widgets/scenario_setup_window.py` into `WelcomeWindow` **unchanged except for the edits listed**, under a `# -- FlightGear auto-launch, readiness wait, pause --` heading: `_auto_launch_flightgear`, `_launch_flightgear_via_main_window`, `_start_readiness_wait`, `_on_readiness_tick`, `_start_telnet_probe`, `_telnet_probe_address`, `_on_probe_connected`, `_on_probe_greeting`, `_on_probe_failed`, `_end_probe`, `_on_probe_result`, `_on_flightgear_ready`, `_settle_flightgear`, `cancel_flightgear_readiness_wait`, `_on_flightgear_status_changed`. Edits:
- Every message that says "build a scenario", "Start Scenario" or "the Flight tab" changes to the FlightGear tile, for example: `"FlightGear isn't configured yet (fgfs.exe/FG_ROOT) - set it in Scenario Properties > FlightGear, then use Launch on the FlightGear tile."`, `"FlightGear didn't start - you can launch it later from the FlightGear tile."`, `f"FlightGear didn't answer within {_READINESS_GIVE_UP_SEC:.0f}s - it may still be loading. Use Connect in the status bar once it's up."`, `f"FlightGear stopped before it was ready ({status}) - launch it again from the FlightGear tile."`
- In `_on_flightgear_ready`, pause with `autopilot.set_paused(True)` (not `set_full_freeze`), and set the text to `"FlightGear is ready (paused until a scenario starts)."` when this window is visible.
- `_settle_flightgear` only stores `self._flightgear_settled = True` and `self._flightgear_ready = ready`. There is no Start button to enable any more.
- Docstrings that mention the setup window, mode cards or Simulation Mode are reworded to the Welcome window.

Finally, add these two event handlers:

```python
    def showEvent(self, event) -> None:
        """Pauses FlightGear whenever the Welcome window is shown with a live
        connection (startup, or after Close Scenario). Pausing again is a
        harmless repeat."""
        super().showEvent(event)
        autopilot = self._main_window._autopilot
        if autopilot is not None:
            autopilot.set_paused(True)

    def closeEvent(self, event) -> None:
        """Exit or the title-bar X while no scenario is open: MainWindow was
        built hidden and owns the logger thread, the controller and the
        FlightGear process, and Qt would quit without running its
        closeEvent. So the readiness wait is cancelled first (a late poll
        would build a new controller thread during exit), then MainWindow
        is closed explicitly; its closeEvent stops FlightGear. Hiding for a
        hand-off never reaches here (hide() isn't close())."""
        if not self._main_window.isVisible():
            self.cancel_flightgear_readiness_wait()
            self._main_window.close()
        super().closeEvent(event)
```

- [ ] **Step 7: Start the app with the Welcome window, delete the old setup files**

In `fgcore/gui/app.py`, import `WelcomeWindow` instead of `ScenarioSetupWindow` and replace the last lines of `main()` with:

```python
    welcome = WelcomeWindow()
    welcome.show_welcome()
    return app.exec()
```

Run `git rm fgcore/gui/widgets/scenario_setup_window.py fgcore/gui/widgets/scenario_plan_dialog.py`, then `git grep --untracked -nE "scenario_setup_window|ScenarioSetupWindow|scenario_plan_dialog|ScenarioPlanDialog|set_app_mode|simulation_start_requested|set_simulation_mode_active" -- "*.py"`. Fix every hit (comments included) so nothing refers to the removed names.

- [ ] **Step 8: Run the test and confirm it passes**

Run: `python verify_welcome_lifecycle.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 9: Delete the verify script and commit**

```bash
rm verify_welcome_lifecycle.py
git add fgcore/gui/widgets/welcome_window.py fgcore/gui/main_window.py fgcore/gui/widgets/map_panel.py fgcore/gui/widgets/map_view.py fgcore/gui/app.py
git commit -m "feat(ui): Welcome window and scenario lifecycle (new/open/recent/save/save as/close, Quick Fly); retire the mode chooser

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git rm` already staged the two deletions.)

---

### Task 9: Workspace shell (map + FlightGear tiles, docks, menus, toolbars, status bar)

Spec section 3. This replaces the five tabs and the connection bar with: menu bar; a scenario toolbar; a central splitter with the **2D map tile** and the **3D FlightGear tile** side by side; the Object Browser docked left; the live panels as docks, hidden by default; a status bar with Connect/Disconnect, FlightGear state and scenario name; Tools → Connection Settings; View → Layout presets; and the dock layout saved and restored per user. Fuel & Weather, the Route Manager and the FlightGear launcher are **not** docks: Task 12b gives each its one Properties page. Until then they are parked in a hidden holder widget.

**Files:**
- Create: `fgcore/gui/widgets/connection_settings_dialog.py`
- Modify: `fgcore/gui/widgets/flightgear_view_container.py` (placeholder with a Launch button and `launch_requested` signal)
- Modify: `fgcore/gui/widgets/emitters_panel.py` (`setup_widget()`, `open_pdw_export_dialog_for_marker()`)
- Modify: `fgcore/gui/main_window.py` (the shell itself; delete the tab/floating-window machinery)
- Test: `verify_workspace_shell.py`

**Interfaces:**
- Consumes: `icon()` (Task 6); `self._menus` and the File actions (Task 8); `AppSettingsStore.get/set_workspace_state` (Task 4).
- Produces on `MainWindow`:
  - `self._workspace_splitter: QSplitter` holding `self._map_panel` (index 0) and `self._flightgear_view_container` (index 1)
  - `self._docks: dict[str, QDockWidget]` with keys `objectBrowserDock`, `telemetryDock`, `autopilotDock`, `navigationDock`, `patternsDock`, `emittersDock`, `rwrScopeDock`, `loggingDock`, `replayDock`, `propertyTreeDock`, `consoleDock` (Task 14 adds `timelineDock`). The dock object names equal these keys.
  - `_add_dock(key, title, widget, area, visible, scroll=True) -> QDockWidget`
  - `set_workspace_layout(name: str)` for `"split"`, `"map"`, `"3d"`; `self._layout_actions: dict[str, QAction]`
  - `self._menus` gains `"edit"`, `"view"`, `"insert"`, `"scenario"`, `"analysis"`, `"tools"`, `"window"`, `"help"` (created empty-or-filled in this order, so the menu bar reads File Edit View Insert Scenario Analysis Tools Window Help)
  - `self._scenario_toolbar: QToolBar` (object name `scenarioToolbar`)
  - `self._connection_settings: ConnectionSettings`; status-bar widgets `self._connect_button`, `self._connection_status_label`, `self._fg_status_label`, `self._scenario_status_label`
  - `self._hosted_widget_holder: QWidget` (hidden; parks the environment, route manager and launcher panels until Task 12b)
  - `self._default_workspace_state: QByteArray`; `_on_reset_layout()`
- Produces: `ConnectionSettings(host: str, udp_port: int, telnet_port: int)` dataclass and `ConnectionSettingsDialog(settings: ConnectionSettings, connected: bool, parent=None)` with `settings() -> ConnectionSettings`.
- Produces on `FlightGearViewContainer`: signal `launch_requested`; `set_launch_enabled(enabled: bool)`.
- Produces on `EmittersPanel`: `setup_widget() -> QWidget` (the one-time setup section's body, no longer added to the panel's own layout); `open_pdw_export_dialog_for_marker(marker_id: int) -> None`.

- [ ] **Step 1: Write the failing test**

Create `verify_workspace_shell.py`:

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox, QDockWidget, QTabWidget, QToolBar
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Discard))
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

import fgcore.gui.main_window as mw
from fgcore.gui.widgets.connection_settings_dialog import ConnectionSettings, ConnectionSettingsDialog

window = mw.MainWindow(db_path=DB)
window.resize(1600, 900)
window.show()
app.processEvents()

assert window.findChildren(QTabWidget) == [] or all(not t.isVisible() for t in window.findChildren(QTabWidget))
assert window.centralWidget() is window._workspace_splitter
assert window._workspace_splitter.widget(0) is window._map_panel
assert window._workspace_splitter.widget(1) is window._flightgear_view_container
for attr in ("_tabs", "_connection_bar", "_flight_view_stack", "_map_float_window", "_docked_splitter"):
    assert not hasattr(window, attr), attr
assert not hasattr(mw, "_DockablePanel") and not hasattr(mw, "_FloatingPanelWindow")

menu_titles = [a.text().replace("&", "") for a in window.menuBar().actions()]
assert menu_titles == ["File", "Edit", "View", "Insert", "Scenario", "Analysis", "Tools", "Window", "Help"], menu_titles

expected_docks = {"objectBrowserDock", "telemetryDock", "autopilotDock", "navigationDock", "patternsDock",
                  "emittersDock", "rwrScopeDock", "loggingDock", "replayDock", "propertyTreeDock", "consoleDock"}
assert expected_docks <= set(window._docks)
for key, dock in window._docks.items():
    assert isinstance(dock, QDockWidget) and dock.objectName() == key
assert window._docks["objectBrowserDock"].isVisible()
assert not window._docks["telemetryDock"].isVisible()
view_texts = [a.text() for a in window._menus["view"].actions()]
assert "Telemetry" in view_texts and "Object Browser" in view_texts

# environment / route manager / launcher are not docks
for panel in (window._environment_panel, window._route_manager_panel, window._flightgear_launcher_panel):
    assert panel.parent() is window._hosted_widget_holder

# layouts
window.set_workspace_layout("map")
assert window._map_panel.isVisible() and not window._flightgear_view_container.isVisible()
window.set_workspace_layout("3d")
assert not window._map_panel.isVisible() and window._flightgear_view_container.isVisible()
window.set_workspace_layout("split")
assert window._map_panel.isVisible() and window._flightgear_view_container.isVisible()
assert window._layout_actions["split"].isChecked()

# toolbar has the File actions
toolbar = window._scenario_toolbar
assert isinstance(toolbar, QToolBar)
assert window._new_scenario_action in toolbar.actions() and window._save_scenario_action in toolbar.actions()

# status bar connection controls
assert window._connect_button.text() == "Connect"
assert window._connection_settings.telnet_port == 5501

# FG tile placeholder launch button
emitted = []
window._flightgear_view_container.launch_requested.connect(lambda: emitted.append(1))
window._flightgear_view_container._launch_button.click()
assert emitted == [1]

# connection settings dialog
dialog = ConnectionSettingsDialog(ConnectionSettings("127.0.0.1", 5500, 5501), connected=False)
dialog._host_edit.setText("10.0.0.5")
dialog._telnet_spin.setValue(6000)
s = dialog.settings()
assert (s.host, s.udp_port, s.telnet_port) == ("10.0.0.5", 5500, 6000)
locked = ConnectionSettingsDialog(ConnectionSettings("127.0.0.1", 5500, 5501), connected=True)
assert not locked._host_edit.isEnabled()

# save / restore / reset layout
window._docks["telemetryDock"].show()
window._save_workspace_state()
assert window._settings_store.get_workspace_state()
window._on_reset_layout()
app.processEvents()
assert not window._docks["telemetryDock"].isVisible()

# emitters panel setup section moved out
assert window._emitters_panel.setup_widget().parent() is not window._emitters_panel
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_workspace_shell.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.connection_settings_dialog'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/connection_settings_dialog.py`**

```python
"""Tools > Connection Settings (spec section 3): the FlightGear host, UDP
telemetry port and telnet port that used to sit in the connection bar
above the old tabs. Not persisted, same as the old bar: every launch
starts from fgcore.config.DEFAULT_SETTINGS. While connected the fields are
read-only, because changing them only takes effect on the next Connect."""

from dataclasses import dataclass

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout

from fgcore.gui.widgets.field_errors import make_error_label, set_field_error


@dataclass(frozen=True)
class ConnectionSettings:
    host: str
    udp_port: int
    telnet_port: int


class ConnectionSettingsDialog(QDialog):
    def __init__(self, settings: ConnectionSettings, connected: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connection Settings")
        self._host_edit = QLineEdit(settings.host)
        self._udp_spin = QSpinBox()
        self._udp_spin.setRange(1, 65535)
        self._udp_spin.setValue(settings.udp_port)
        self._telnet_spin = QSpinBox()
        self._telnet_spin.setRange(1, 65535)
        self._telnet_spin.setValue(settings.telnet_port)
        self._host_error = make_error_label()

        form = QFormLayout()
        form.setSpacing(8)
        form.addRow("FlightGear host:", self._host_edit)
        form.addRow("", self._host_error)
        form.addRow("Telemetry UDP port:", self._udp_spin)
        form.addRow("Telnet port:", self._telnet_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addLayout(form)
        if connected:
            note = QLabel("Disconnect first to change these.")
            note.setObjectName("liveNote")
            layout.addWidget(note)
            for widget in (self._host_edit, self._udp_spin, self._telnet_spin):
                widget.setEnabled(False)
        layout.addWidget(buttons)

    def settings(self) -> ConnectionSettings:
        return ConnectionSettings(self._host_edit.text().strip(), self._udp_spin.value(), self._telnet_spin.value())

    def accept(self) -> None:
        if not self._host_edit.text().strip():
            set_field_error(self._host_edit, self._host_error, "Enter the FlightGear host (127.0.0.1 for this PC).")
            return
        set_field_error(self._host_edit, self._host_error, None)
        super().accept()
```

- [ ] **Step 4: Give the FlightGear tile a Launch placeholder**

In `fgcore/gui/widgets/flightgear_view_container.py`, replace the plain placeholder `QLabel` with a placeholder widget (object name `fgPlaceholder`) that holds, centred: the `launch` icon at 48 px, a label `"FlightGear isn't running."` and a primary button `self._launch_button = QPushButton("Launch FlightGear")` (object name `primaryButton`). Add the signal `launch_requested = Signal()` and connect the button's `clicked` to it. Add:

```python
    def set_launch_enabled(self, enabled: bool) -> None:
        """Enables the placeholder's Launch button; MainWindow disables it
        while FlightGear is starting or running."""
        self._launch_button.setEnabled(enabled)
```

`clear()` and `set_render_window()` keep showing and hiding this placeholder exactly as they did with the old label (rename the attribute everywhere in the file). Leave `resizeEvent`, `activate`, `deactivate` and `focusInEvent` as they are.

- [ ] **Step 5: Expose the Emitters panel's setup section and PDW export**

In `fgcore/gui/widgets/emitters_panel.py`:
- Keep building `setup_body` as today, but store it as `self._setup_body` and **don't** wrap it in the `CollapsibleSection` or add it to the panel's layout (delete the `setup_group = CollapsibleSection(...)` line and `layout.addWidget(setup_group)`).
- Add:

```python
    def setup_widget(self) -> QWidget:
        """The one-time FlightGear setup controls (FG_HOME, emitter model,
        Install Emitter Control Script, Platform Library, chase view, emitter
        feed). Their signals are still this panel's own; MainWindow shows
        the widget on the Scenario Properties > FlightGear page (spec
        section 4) instead of inside this panel."""
        return self._setup_body

    def open_pdw_export_dialog_for_marker(self, marker_id: int) -> None:
        """Analysis > Export PDW for one emitter: the same dialog the
        emitter rows already open. No-op for an id this panel doesn't list."""
        marker = next((reading.marker for reading in self._readings if reading.marker.id == marker_id), None)
        if marker is not None:
            self._open_pdw_export_dialog(marker)
```

(`self._readings` is the list `refresh()` stores, one reading per listed emitter; `open_control_dialog_for_marker` finds its marker the same way.)

- [ ] **Step 6: Replace the tabs with the workspace shell in `MainWindow`**

In `fgcore/gui/main_window.py`:

1. **Delete** the classes `_ConnectionBar`, `_FloatingWindowTitleBar`, `_FloatingPanelWindow`, `_DockablePanel`, and the methods `_build_central_widget`, `_build_flight_tab`, `_build_sections_tab`, `_build_aircraft_tab`, `_build_emitters_tab`, `_build_environment_tab`, `_build_system_tab`, `_on_view_toggle_changed`, `_on_panel_toggle`, `_show_map_panel`, `_show_rwr_scope_panel`, `_show_object_browser_panel`, `_show_map_windows`. Remove `CollapsibleSection`, `QTabWidget`, `QStackedWidget` and `QButtonGroup` imports if nothing else uses them.
2. In `__init__`, replace the `self._connection_bar = _ConnectionBar()` block with:

```python
        # Host and ports for Connect (Tools > Connection Settings). Not
        # persisted: every launch starts from DEFAULT_SETTINGS, as the old
        # connection bar did.
        self._connection_settings = ConnectionSettings(
            DEFAULT_SETTINGS.fg_host, DEFAULT_SETTINGS.telemetry_udp_port, DEFAULT_SETTINGS.telnet_port,
        )
```

3. Move the creation of `self._rwr_scope_panel` (with its `set_range_km(...)` call) and of `self._object_browser_panel` (with `set_identity_registry(...)` and its `marker_double_clicked` connection) out of the deleted `_build_flight_tab` into `__init__`, next to the other panels.
4. Replace `self.setCentralWidget(self._build_central_widget())` with `self._build_workspace()`, and delete the three `self._on_panel_toggle(...)` calls at the end of `__init__`. As the **last** statement of `__init__`, add `self._restore_workspace_state()`.
5. In `_connect`, read `host`, `udp_port` and `telnet_port` from `self._connection_settings`. Where it sets the connection-bar button text and enables/disables fields, call `self._update_connection_controls(connected=True)`; in `_disconnect`, `self._update_connection_controls(connected=False)`.
6. In `_embed_flightgear_render_window`, delete `self._flightgear_view_button.setChecked(True)`; then, if the 3D tile is hidden by the "map" layout, leave it hidden. Embedding works either way.
7. Replace `_on_flightgear_status_changed`'s three `_flight_tab_*` lines with:

```python
        running_or_starting = status in ("Running", "Starting")
        self._flightgear_view_container.set_launch_enabled(not running_or_starting)
        self._stop_flightgear_action.setEnabled(running_or_starting)
        self._fg_status_label.setText(f"FlightGear: {status}")
```

8. In `closeEvent`, delete the three `..._float_window.force_close()` lines and call `self._save_workspace_state()` before `self._disconnect()`.
9. Add `from fgcore.gui.widgets.connection_settings_dialog import ConnectionSettings, ConnectionSettingsDialog`, `QDockWidget`, `QToolBar`, `QActionGroup` and `QAction` (QtGui), and `QByteArray` if needed.

Add this section:

```python
    # -- workspace shell (spec section 3) ----------------------------------------

    _WORKSPACE_STATE_VERSION = 1

    def _build_workspace(self) -> None:
        """Builds the STK-style main window: the centre splitter with the 2D
        map tile and the 3D FlightGear tile side by side (never overlapping:
        nothing can be drawn over the embedded FlightGear window), the docks,
        the menus, the scenario toolbar and the status bar.

        Fuel & Weather, the Route Manager and the FlightGear launcher are
        not docks (spec section 3): each gets exactly one home, a Properties
        page (Task 12b). Until then they are parked in a hidden holder so
        Qt keeps them alive."""
        self._hosted_widget_holder = QWidget(self)
        self._hosted_widget_holder.hide()
        holder_layout = QVBoxLayout(self._hosted_widget_holder)
        for panel in (self._environment_panel, self._route_manager_panel, self._flightgear_launcher_panel):
            holder_layout.addWidget(panel)

        self._workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._workspace_splitter.setObjectName("workspaceSplitter")
        self._workspace_splitter.setChildrenCollapsible(False)
        self._workspace_splitter.addWidget(self._map_panel)
        self._workspace_splitter.addWidget(self._flightgear_view_container)
        self._workspace_splitter.setStretchFactor(0, 1)
        self._workspace_splitter.setStretchFactor(1, 1)
        self.setCentralWidget(self._workspace_splitter)
        self._flightgear_view_container.launch_requested.connect(self._on_flightgear_launch_requested)

        self._docks: dict[str, QDockWidget] = {}
        left, right, bottom = Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea, Qt.BottomDockWidgetArea
        self._add_dock("objectBrowserDock", "Object Browser", self._object_browser_panel, left, True, scroll=False)
        right_keys = []
        for key, title, widget, scroll in (
            ("telemetryDock", "Telemetry", self._telemetry_panel, True),
            ("autopilotDock", "Autopilot", self._autopilot_panel, True),
            ("navigationDock", "Navigation", self._navigation_panel, True),
            ("patternsDock", "Patterns", self._patterns_panel, True),
            ("emittersDock", "Emitters", self._emitters_panel, True),
            ("rwrScopeDock", "RWR Scope", self._rwr_scope_panel, False),
            ("propertyTreeDock", "Property Tree", self._property_tree_panel, False),
        ):
            self._add_dock(key, title, widget, right, False, scroll=scroll)
            right_keys.append(key)
        # The replay transport bar lived under the map on the old Flight
        # tab. Until the animation toolbar takes over its controls (Task
        # 13 of the workspace plan), it sits under the session picker in
        # the Replay dock, so replay stays usable.
        replay_box = QWidget()
        replay_layout = QVBoxLayout(replay_box)
        replay_layout.setContentsMargins(0, 0, 0, 0)
        replay_layout.addWidget(self._replay_panel)
        replay_layout.addWidget(self._replay_transport_bar)
        bottom_keys = []
        for key, title, widget, scroll in (
            ("loggingDock", "Data Logging", self._logging_panel, True),
            ("replayDock", "Replay", replay_box, True),
            ("consoleDock", "Console", self._console_panel, False),
        ):
            self._add_dock(key, title, widget, bottom, False, scroll=scroll)
            bottom_keys.append(key)
        # Docks on one side share one tab group, so opening several never
        # squeezes the two tiles more than one dock's width.
        for keys in (right_keys, bottom_keys):
            for key in keys[1:]:
                self.tabifyDockWidget(self._docks[keys[0]], self._docks[key])

        self._build_menus()
        self._build_scenario_toolbar()
        self._build_status_bar()
        # The layout right after building is the "Reset Layout" target;
        # _restore_workspace_state then applies the user's saved layout.
        self._default_workspace_state = self.saveState(self._WORKSPACE_STATE_VERSION)

    def _add_dock(self, key: str, title: str, widget: QWidget, area, visible: bool, scroll: bool = True) -> QDockWidget:
        """Wraps an existing panel in a QDockWidget (tall forms inside a
        scroll area) and adds its show/hide action to the View menu. The
        dock keeps Qt's own floating behaviour: forcing window flags on a
        floating QDockWidget breaks its title bar (commit 8e59aa2b)."""
        dock = QDockWidget(title, self)
        dock.setObjectName(key)
        dock.setFeatures(
            QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable
        )
        if scroll:
            area_widget = QScrollArea()
            area_widget.setWidgetResizable(True)
            area_widget.setWidget(widget)
            dock.setWidget(area_widget)
        else:
            dock.setWidget(widget)
        self.addDockWidget(area, dock)
        dock.setVisible(visible)
        self._docks[key] = dock
        return dock

    def _build_menus(self) -> None:
        """Every menu after File, in STK's order. Later features add their
        actions to these same menus through self._menus."""
        bar = self.menuBar()
        for key, title in (
            ("edit", "&Edit"), ("view", "&View"), ("insert", "&Insert"), ("scenario", "&Scenario"),
            ("analysis", "&Analysis"), ("tools", "&Tools"), ("window", "&Window"), ("help", "&Help"),
        ):
            self._menus[key] = bar.addMenu(title)

        view = self._menus["view"]
        for dock in self._docks.values():
            view.addAction(dock.toggleViewAction())
        view.addSeparator()
        layout_menu = view.addMenu("Layout")
        layout_group = QActionGroup(self)
        self._layout_actions: dict[str, QAction] = {}
        for name, text, icon_name in (
            ("split", "2D + 3D side by side", "layout_split"),
            ("map", "2D map only", "layout_map"),
            ("3d", "3D FlightGear only", "layout_3d"),
        ):
            action = layout_menu.addAction(icon(icon_name), text)
            action.setCheckable(True)
            layout_group.addAction(action)
            action.triggered.connect(lambda _checked=False, n=name: self.set_workspace_layout(n))
            self._layout_actions[name] = action
        self._layout_actions["split"].setChecked(True)

        analysis = self._menus["analysis"]
        analysis.addAction("Coverage Figures of Merit").triggered.connect(
            lambda: self._show_dock("emittersDock")
        )
        analysis.addAction("Chains").triggered.connect(lambda: self._show_dock("emittersDock"))
        analysis.addAction("Flight Log Sessions...").triggered.connect(self._on_manage_sessions_requested)
        analysis.addAction("Export PDW...").triggered.connect(self._on_export_pdw_action)

        tools = self._menus["tools"]
        tools.addAction(icon("connect"), "Connection Settings...").triggered.connect(
            self._on_connection_settings_action
        )
        tools.addAction("Install Emitter Control Script").triggered.connect(self._on_install_emitter_script_requested)
        tools.addAction("Platform Library...").triggered.connect(self._on_platform_library_requested)
        self._stop_flightgear_action = tools.addAction("Stop FlightGear")
        self._stop_flightgear_action.setEnabled(False)
        self._stop_flightgear_action.triggered.connect(self._flightgear_launcher.stop)
        tools.addSeparator()
        tools.addAction("Property Tree").triggered.connect(lambda: self._show_dock("propertyTreeDock"))
        tools.addAction("Console").triggered.connect(lambda: self._show_dock("consoleDock"))

        file_menu = self._menus["file"]
        replay_action = QAction("Open Recorded Flight (Replay)...", self)
        replay_action.triggered.connect(lambda: self._show_dock("replayDock"))
        file_menu.insertAction(self._exit_action, replay_action)
        file_menu.insertSeparator(self._exit_action)

        self._menus["window"].addAction("Reset Layout").triggered.connect(self._on_reset_layout)

        help_menu = self._menus["help"]
        help_menu.addAction(icon("help"), "How to Use FlightCore").triggered.connect(self._on_help_how_to_use)
        help_menu.addAction("About FlightCore").triggered.connect(self._on_help_about)

    def _build_scenario_toolbar(self) -> None:
        self._scenario_toolbar = QToolBar("Scenario", self)
        self._scenario_toolbar.setObjectName("scenarioToolbar")
        self._scenario_toolbar.setIconSize(QSize(20, 20))
        for action in (self._new_scenario_action, self._open_scenario_action, self._save_scenario_action):
            self._scenario_toolbar.addAction(action)
        self.addToolBar(Qt.TopToolBarArea, self._scenario_toolbar)

    def _build_status_bar(self) -> None:
        """Status bar, right to left: Screenshot, Connect/Disconnect,
        connection state, FlightGear process state, scenario name.
        Transient messages still use showMessage on the left."""
        self._scenario_status_label = QLabel("No scenario")
        self._fg_status_label = QLabel("FlightGear: Not Running")
        self._connection_status_label = QLabel("Not connected")
        self._connect_button = QPushButton(icon("connect"), "Connect")
        self._connect_button.clicked.connect(self._on_connect_clicked)
        bar = self.statusBar()
        for widget in (self._scenario_status_label, self._fg_status_label, self._connection_status_label,
                       self._connect_button):
            bar.addPermanentWidget(widget)

    def _update_connection_controls(self, connected: bool) -> None:
        s = self._connection_settings
        self._connect_button.setText("Disconnect" if connected else "Connect")
        self._connect_button.setIcon(icon("disconnect" if connected else "connect"))
        self._connection_status_label.setText(
            f"Connected {s.host}:{s.telnet_port}" if connected else "Not connected"
        )

    def _show_dock(self, key: str) -> None:
        dock = self._docks[key]
        dock.show()
        dock.raise_()

    def set_workspace_layout(self, name: str) -> None:
        """View > Layout: both tiles ("split"), the map only ("map") or the
        FlightGear view only ("3d"). Hiding a tile hides the embedded
        FlightGear window with it; showing it again resizes the embedded
        window through FlightGearViewContainer.resizeEvent."""
        show_map = name in ("split", "map")
        show_3d = name in ("split", "3d")
        if not show_3d:
            self._flightgear_view_container.deactivate()
        self._map_panel.setVisible(show_map)
        self._flightgear_view_container.setVisible(show_3d)
        self._layout_actions[name].setChecked(True)

    def _on_connection_settings_action(self) -> None:
        dialog = ConnectionSettingsDialog(
            self._connection_settings, connected=self._telemetry_receiver is not None, parent=self
        )
        if dialog.exec() == QDialog.Accepted and self._telemetry_receiver is None:
            self._connection_settings = dialog.settings()

    def _on_export_pdw_action(self) -> None:
        marker_id = self._object_browser_panel.selected_marker_id()
        if marker_id is None:
            self.statusBar().showMessage("Select an emitter in the Object Browser first, then Analysis > Export PDW.", 6000)
            return
        self._emitters_panel.open_pdw_export_dialog_for_marker(marker_id)

    def _on_help_how_to_use(self) -> None:
        how_to_use = Path(__file__).resolve().parents[2] / "progress" / "HOW_TO_USE.md"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(how_to_use)))

    def _on_help_about(self) -> None:
        QMessageBox.about(
            self, "About FlightCore",
            "FlightCore - scenario workspace for FlightGear.\nOffline. FlightGear flies the aircraft; FlightCore "
            "plans scenarios, places emitters and analyses detection.",
        )

    def _save_workspace_state(self) -> None:
        self._settings_store.set_workspace_state(bytes(self.saveState(self._WORKSPACE_STATE_VERSION)))

    def _restore_workspace_state(self) -> None:
        state = self._settings_store.get_workspace_state()
        if state:
            self.restoreState(QByteArray(state), self._WORKSPACE_STATE_VERSION)

    def _on_reset_layout(self) -> None:
        """Window > Reset Layout: back to the layout as first built (only
        the Object Browser and the two tiles showing)."""
        self.restoreState(self._default_workspace_state, self._WORKSPACE_STATE_VERSION)
        self.set_workspace_layout("split")
```

`_on_export_pdw_action` uses `ObjectBrowserPanel.selected_marker_id()`, which Task 10 adds. **In this task**, add a minimal version to `ObjectBrowserPanel` so the code runs:

```python
    def selected_marker_id(self) -> int | None:
        """marker id of the selected tree row, or None (no selection, or a
        group row)."""
        item = self._tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
```

(Task 10 replaces it.) Import `QDesktopServices` and `QUrl` if not already imported, and `QSize`.

Also stop the embedded FlightGear window from keeping a captured mouse when focus moves to another FlightCore widget, now that both tiles are on screen together. At the end of `_build_workspace` add `QApplication.instance().focusChanged.connect(self._on_app_focus_changed)` and:

```python
    def _on_app_focus_changed(self, _old, new) -> None:
        """When keyboard focus moves to any FlightCore widget outside the
        FlightGear tile, release a mouse capture or hidden cursor FlightGear's
        own click-drag look-around may have left behind (see
        FlightGearViewContainer.deactivate). With the map and FlightGear side
        by side, this replaces the old Map/FlightGear toggle that did it."""
        container = self._flightgear_view_container
        if new is not None and new is not container and not container.isAncestorOf(new):
            container.deactivate()
```

10. Run `grep -n "_flight_tab_\|_map_view_button\|_flightgear_view_button\|_replay_view_button\|_flight_view_stack\|_map_page\|_dockable\|_float_window\|_docked_splitter\|_connection_bar\|_tabs\b" fgcore/gui/main_window.py`. It must print nothing.

- [ ] **Step 7: Run the test and confirm it passes**

Run: `python verify_workspace_shell.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 8: Smoke-check the Welcome hand-off against the new shell**

Task 8's verify script was deleted before its commit, so check the Welcome → workspace hand-off still works with this one-liner:

```bash
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; import tempfile; from PySide6.QtWidgets import QApplication; app=QApplication([]); from fgcore.gui.widgets.welcome_window import WelcomeWindow; w=WelcomeWindow(db_path=os.path.join(tempfile.mkdtemp(),'v.sqlite3'), auto_launch=False); w.show_welcome(); w._on_quick_fly_clicked(); assert w.main_window.isVisible(); print('SMOKE_OK')"
```

Expected: `SMOKE_OK`.

- [ ] **Step 9: Delete the verify script and commit**

```bash
rm verify_workspace_shell.py
git add fgcore/gui/widgets/connection_settings_dialog.py fgcore/gui/widgets/flightgear_view_container.py fgcore/gui/widgets/emitters_panel.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/main_window.py
git commit -m "feat(ui): STK-style workspace shell - map and FlightGear tiles, docks, menus, toolbar, status bar, layouts

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Object Browser tree, two-way selection, Edit menu

Spec section 4: the Object Browser is a tree with the Scenario at the root. Below it come the SUT (with its route below it) and the groups Aircraft, Facilities, Ships, Marine craft and Map points. Each emitter shows its radar and EOIR settings as child rows ("Radar - Fire-control radar", "EOIR sensor - IR search and track"), and empty groups are hidden. The context menu has Properties, Rename, Delete (with a confirmation), Zoom To and, for airborne objects, Follow in 3D. Selecting an object in the tree selects it on the map and the other way round (ruling 14: clicking a marker selects it; clicking empty map keeps the selection).

**Ruling 16 (SUT route row):** the SUT's route lives in FlightGear's route manager, not in FlightCore's markers, and the waypoints the user places already appear under Map points. So the SUT gets a single child row "Route", which opens SUT Properties › Route (Task 12b), rather than a copy of the waypoint list.

**The trap this task must avoid.** `MainWindow._refresh_markers` calls `ObjectBrowserPanel.refresh` on every airborne-emitter tick (every 250 ms while any airborne emitter flies). Today `refresh` clears and rebuilds the whole tree, which would drop the selection, the context menu and collapsed groups four times a second. The new `refresh` rebuilds only when the tree's **structure** changes (objects added, removed, renamed, sensors changed). Otherwise it only rewrites the Position column of the existing items.

**Files:**
- Modify: `fgcore/flightlog/database.py` (add `update_marker_fields`)
- Modify: `fgcore/mapping/marker_store.py` (add `update_fields`)
- Rewrite: `fgcore/gui/widgets/object_browser_panel.py`
- Modify: `fgcore/gui/widgets/map_view.py` (`marker_selected` signal, `set_selected_marker`, `selected_marker_id`, selection ring)
- Modify: `fgcore/gui/widgets/map_panel.py` (forward `marker_selected`)
- Modify: `fgcore/gui/main_window.py` (selection wiring, Edit menu, rename/delete/zoom/follow handlers)
- Test: `verify_object_browser.py`

**Interfaces:**
- Consumes: `icon()` (Task 6); `self._menus["edit"]`, `self._workspace_splitter`, `set_workspace_layout`, `_set_scenario_modified` (Tasks 8-9); `MapView.center_on` (Task 8).
- Produces:
  - `database.update_marker_fields(conn, marker_id: int, fields: dict) -> None`; `database.EDITABLE_MARKER_COLUMNS: frozenset[str]`
  - `MarkerStore.update_fields(marker_id: int, **fields) -> None`
  - `object_browser_panel.SUT_OBJECT_ID = -1`, `SCENARIO_OBJECT_ID = -2`, `SUT_ROUTE_OBJECT_ID = -3`
  - `ObjectBrowserPanel` signals `object_selected(int)`, `properties_requested(int)`, `rename_requested(int)`, `delete_requested(int)`, `zoom_to_requested(int)`, `follow_requested(int)`. The int is a marker id (always ≥ 1) or one of the three negative ids above. The old `marker_double_clicked` signal is removed; double-click now emits `properties_requested`.
  - `ObjectBrowserPanel` methods `refresh(markers, aircraft_position)`, `set_scenario_name(name)`, `set_sut_label(text)`, `selected_marker_id() -> int | None`, `set_selected_marker(marker_id: int | None)` (does not emit `object_selected`), `_context_menu_for(item) -> QMenu | None` (used by the test)
  - `MapView.marker_selected = Signal(int)`, `MapView.set_selected_marker(marker_id: int | None)`, `MapView.selected_marker_id() -> int | None`; `MapPanel.marker_selected = Signal(int)` (forwarded)
  - `MainWindow._selected_object_id: int | None`, `_on_object_properties_requested(object_id: int)` (Task 12a and 12b replace its body), `_rename_action`, `_delete_action`, `_properties_action`

- [ ] **Step 1: Write the failing test**

Create `verify_object_browser.py`:

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.flightlog import database
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.gui.widgets.object_browser_panel import (
    SCENARIO_OBJECT_ID, SUT_OBJECT_ID, SUT_ROUTE_OBJECT_ID, ObjectBrowserPanel,
)
from fgcore.gui.widgets.map_view import MapView

# --- database / store ---
store = MarkerStore(os.path.join(TMP, "store.sqlite3"))
m = store.add(MapMarker(kind=MarkerKind.EMITTER_STATIC, name="SAM 1", lat=13.0, lon=77.0, range_km=40.0,
                        mast_height_agl_m=10.0))
store.update_fields(m.id, name="SAM One", range_km=55.0, radar_preset_overrides={"pfa": 1e-5})
row = [x for x in store.load_all() if x.id == m.id][0]
assert (row.name, row.range_km, row.radar_preset_overrides) == ("SAM One", 55.0, {"pfa": 1e-5})
try:
    store.update_fields(m.id, kind="waypoint")
    raise AssertionError("kind must not be editable")
except ValueError:
    pass
store.close()

# --- panel structure ---
def mk(i, kind, name, lat, lon, radar=None, eoir=None):
    return MapMarker(kind=kind, name=name, lat=lat, lon=lon, id=i, radar_preset_id=radar, eoir_sensor_preset_id=eoir)
markers = [
    mk(1, MarkerKind.EMITTER_AIRBORNE, "Bogey", 13.1, 77.1, radar="Fire-control radar"),
    mk(2, MarkerKind.EMITTER_STATIC, "SAM", 13.2, 77.2, radar="Long-range search radar", eoir="IR search and track"),
    mk(3, MarkerKind.WAYPOINT, "WP1", 13.3, 77.3),
]
panel = ObjectBrowserPanel()
selected = []
panel.object_selected.connect(selected.append)
panel.set_scenario_name("Alpha")
panel.refresh(markers, (13.0, 77.0))
tree = panel._tree
assert tree.topLevelItemCount() == 1
root = tree.topLevelItem(0)
assert root.text(0) == "Scenario - Alpha"
rows = [root.child(i).text(0) for i in range(root.childCount())]
assert rows == ["SUT", "Aircraft (1)", "Facilities (1)", "Map points (1)"], rows
sut_item = root.child(0)
assert sut_item.childCount() == 1 and sut_item.child(0).text(0) == "Route"
sam_item = root.child(2).child(0)
assert sam_item.text(0) == "SAM"
assert [sam_item.child(i).text(0) for i in range(sam_item.childCount())] == \
    ["Radar - Long-range search radar", "EOIR sensor - IR search and track"]

# the SUT row stays even before FlightGear sends a position
panel.refresh(markers, None)
assert tree.topLevelItem(0).child(0).text(0) == "SUT"
assert tree.topLevelItem(0).child(0).text(1) == "not connected"
panel.refresh(markers, (13.0, 77.0))
root = tree.topLevelItem(0)
sam_item = root.child(2).child(0)

# selecting a sensor row selects its platform; special rows give their ids
tree.setCurrentItem(sam_item.child(0))
assert panel.selected_marker_id() == 2 and selected[-1] == 2
tree.setCurrentItem(root.child(0))
assert panel.selected_marker_id() == SUT_OBJECT_ID
tree.setCurrentItem(root.child(0).child(0))
assert panel.selected_marker_id() == SUT_ROUTE_OBJECT_ID
tree.setCurrentItem(root)
assert panel.selected_marker_id() == SCENARIO_OBJECT_ID
tree.setCurrentItem(root.child(1))
assert panel.selected_marker_id() is None, "group rows aren't objects"
tree.setCurrentItem(sam_item)

# a positions-only refresh keeps the same items and the selection
moved = [mk(1, MarkerKind.EMITTER_AIRBORNE, "Bogey", 13.15, 77.15, radar="Fire-control radar")] + markers[1:]
panel.refresh(moved, (13.01, 77.01))
assert root.child(2).child(0) is sam_item, "tree was rebuilt on a position-only change"
assert root.child(1).child(0).text(1) == "13.15000, 77.15000"
assert panel.selected_marker_id() == 2

# a structural change rebuilds but keeps the selection and collapsed groups
root.child(3).setExpanded(False)
renamed = [moved[0], mk(2, MarkerKind.EMITTER_STATIC, "SAM North", 13.2, 77.2, radar="Long-range search radar"),
           markers[2]]
panel.refresh(renamed, (13.01, 77.01))
root = tree.topLevelItem(0)
assert panel.selected_marker_id() == 2
assert root.child(2).child(0).text(0) == "SAM North"
assert not root.child(3).isExpanded()

# set_selected_marker selects without emitting
count = len(selected)
panel.set_selected_marker(3)
assert panel.selected_marker_id() == 3 and len(selected) == count

# context menus
def menu_texts(item):
    return [a.text() for a in panel._context_menu_for(item).actions() if not a.isSeparator()]
air_item = root.child(1).child(0)
assert menu_texts(air_item) == ["Properties...", "Rename...", "Delete", "Zoom To", "Follow in 3D"]
assert "Follow in 3D" not in menu_texts(root.child(2).child(0))
assert menu_texts(root.child(0)) == ["Properties...", "Zoom To"]
assert menu_texts(root.child(0).child(0)) == ["Properties..."]
assert menu_texts(root) == ["Properties..."]
assert panel._context_menu_for(root.child(1)) is None, "group rows have no menu"
follow = []
panel.follow_requested.connect(follow.append)
[a for a in panel._context_menu_for(air_item).actions() if a.text() == "Follow in 3D"][0].trigger()
assert follow == [1]

# --- map selection ---
view = MapView()
view.resize(800, 600)
view.show()
view.set_markers(markers)
picked = []
view.marker_selected.connect(picked.append)
view.center_on(13.2, 77.2)
app.processEvents()
px = view._to_pixel(13.2, 77.2)
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(px.x()), int(px.y())))
assert picked == [2] and view.selected_marker_id() == 2
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
assert view.selected_marker_id() == 2, "clicking empty map keeps the selection"
view.set_markers(markers[:1])
assert view.selected_marker_id() is None, "removing the selected marker clears the selection"

# --- MainWindow wiring ---
import fgcore.gui.main_window as mw
window = mw.MainWindow(db_path=DB)
window._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
marker_id = [x for x in window._marker_store.load_all() if x.kind.is_emitter][0].id
assert not window._delete_action.isEnabled()
window._object_browser_panel.set_selected_marker(marker_id)
assert window._object_browser_panel.selected_marker_id() == marker_id
window._on_object_selected(marker_id)
assert window._map_panel.map_view.selected_marker_id() == marker_id
assert window._delete_action.isEnabled() and window._rename_action.isEnabled()
QInputDialog.getText = staticmethod(lambda *a, **k: ("SAM Renamed", True))
window._rename_action.trigger()
assert [x for x in window._marker_store.load_all() if x.id == marker_id][0].name == "SAM Renamed"
window._delete_action.trigger()
assert all(x.id != marker_id for x in window._marker_store.load_all())
assert window._selected_object_id is None and not window._delete_action.isEnabled()
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_object_browser.py`
Expected: FAIL with `AttributeError: 'MarkerStore' object has no attribute 'update_fields'`.

- [ ] **Step 3: Add `update_marker_fields` and `MarkerStore.update_fields`**

In `fgcore/flightlog/database.py`, after `update_marker`:

```python
# Columns the Properties window may change on an existing marker. kind is
# deliberately not here: changing an object's kind would change which
# FlightGear model/slot it owns, so a different kind means delete + insert.
EDITABLE_MARKER_COLUMNS = frozenset({
    "name", "lat", "lon", "range_km", "mast_height_agl_m", "radar_preset_id", "radar_preset_overrides",
    "eoir_sensor_preset_id", "facing_deg", "sector_width_deg", "transmit_power_dbm", "antenna_gain_dbi",
    "frequency_mhz", "pulse_width_us", "pri_us", "receiver_bandwidth_mhz", "noise_figure_db",
    "system_losses_db",
})


def update_marker_fields(conn: sqlite3.Connection, marker_id: int, fields: dict) -> None:
    """Updates any of EDITABLE_MARKER_COLUMNS on one marker in one statement
    (Object Browser Rename, Properties window Apply). radar_preset_overrides
    is stored as JSON text, same as insert_marker. Raises ValueError for a
    column outside EDITABLE_MARKER_COLUMNS: the column names go into the
    SQL text, so only the fixed allow-list may ever reach it."""
    unknown = set(fields) - EDITABLE_MARKER_COLUMNS
    if unknown:
        raise ValueError(f"not editable marker columns: {sorted(unknown)}")
    if not fields:
        return
    values = dict(fields)
    if values.get("radar_preset_overrides") is not None:
        values["radar_preset_overrides"] = json.dumps(values["radar_preset_overrides"])
    columns = sorted(values)
    assignments = ", ".join(f"{column} = ?" for column in columns)
    conn.execute(
        f"UPDATE map_markers SET {assignments} WHERE id = ?",
        [values[column] for column in columns] + [marker_id],
    )
    conn.commit()
```

In `fgcore/mapping/marker_store.py`, after `update_position`:

```python
    def update_fields(self, marker_id: int, **fields) -> None:
        """Changes the given columns of one marker, for example
        update_fields(7, name="SAM North", range_km=60.0). See
        database.update_marker_fields for the editable columns."""
        database.update_marker_fields(self._conn, marker_id, fields)
```

- [ ] **Step 4: Rewrite `fgcore/gui/widgets/object_browser_panel.py`**

```python
"""ObjectBrowserPanel - the Object Browser dock (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 4): a tree with the
scenario at the root ("Scenario - <name>"), then the SUT (always shown,
with a "Route" row below it that opens SUT Properties > Route), then the
groups Aircraft (airborne emitters), Facilities (static emitters), Ships,
Marine craft and Map points (waypoints, destinations, airports). Each
emitter's sensors are child rows ("Radar - <preset>", "EOIR sensor -
<preset>"). Groups with nothing in them are hidden.

Row ids: a marker row (and its sensor rows) carries the marker id (always
>= 1); the scenario, SUT and SUT route rows carry SCENARIO_OBJECT_ID,
SUT_OBJECT_ID and SUT_ROUTE_OBJECT_ID. Group rows aren't objects.

Selecting a row emits object_selected (a sensor row selects its
platform); MainWindow mirrors that onto the map, and map clicks come back
through set_selected_marker, which selects without re-emitting. Double-
click or Properties... opens the object's Properties window. Marker rows
also have Rename..., Delete and Zoom To, plus Follow in 3D for airborne
emitters; the SUT row has Zoom To.

refresh() is called on every airborne-emitter tick (250 ms), so it
rebuilds the tree only when its structure changed (an object added,
removed or renamed, a sensor changed); otherwise it only rewrites the
Position column, keeping the selection, an open context menu and
collapsed groups untouched. A rebuild restores the selection and the
collapsed groups.

Display only: every object lives in MainWindow's MarkerStore, and this
panel keeps no copy beyond what's needed to draw the tree."""

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QMenu, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from fgcore.gui.icons import icon
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.models import MapMarker, MarkerKind

# Ids of the rows that aren't markers, used in this panel's signals (real
# marker ids start at 1, so these never collide).
SUT_OBJECT_ID = -1
SCENARIO_OBJECT_ID = -2
SUT_ROUTE_OBJECT_ID = -3

# (group key, label, marker kinds, icon name) in display order. Map
# points use one icon per kind (_POINT_ICONS) since the group mixes kinds.
_GROUPS = (
    ("aircraft", "Aircraft", (MarkerKind.EMITTER_AIRBORNE,), "aircraft"),
    ("facilities", "Facilities", (MarkerKind.EMITTER_STATIC,), "facility"),
    ("ships", "Ships", (MarkerKind.EMITTER_SHIP,), "ship"),
    ("marine", "Marine craft", (MarkerKind.EMITTER_MARINE,), "marine"),
    ("map_points", "Map points", (MarkerKind.WAYPOINT, MarkerKind.DESTINATION, MarkerKind.AIRPORT), None),
)
_POINT_ICONS = {MarkerKind.WAYPOINT: "waypoint", MarkerKind.DESTINATION: "destination", MarkerKind.AIRPORT: "airport"}

# Item data roles: the object id the row belongs to (a sensor row carries
# its platform's id) and what kind of row it is.
_ROLE_OBJECT_ID = Qt.ItemDataRole.UserRole
_ROLE_ROW_KIND = Qt.ItemDataRole.UserRole + 1
_ROW_SPECIAL, _ROW_OBJECT, _ROW_SENSOR, _ROW_GROUP = "special", "object", "sensor", "group"


def _position_text(lat: float, lon: float) -> str:
    return f"{lat:.5f}, {lon:.5f}"


def _sut_position_text(aircraft_position: tuple[float, float] | None) -> str:
    return _position_text(*aircraft_position) if aircraft_position is not None else "not connected"


class ObjectBrowserPanel(QWidget):
    object_selected = Signal(int)
    properties_requested = Signal(int)
    rename_requested = Signal(int)
    delete_requested = Signal(int)
    zoom_to_requested = Signal(int)
    follow_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._identity_registry: EmitterIdentityRegistry | None = None
        self._scenario_name = "Untitled"
        self._sut_label = "SUT"
        self._structure: tuple | None = None
        self._sut_item: QTreeWidgetItem | None = None
        # Rows by id: markers by marker id, and the scenario/SUT/SUT route
        # rows by their negative ids.
        self._object_items: dict[int, QTreeWidgetItem] = {}
        self._object_kinds: dict[int, MarkerKind] = {}
        # True while this panel changes the current item itself (rebuild,
        # set_selected_marker), so currentItemChanged doesn't echo it back
        # as a user selection.
        self._selecting_programmatically = False

        self._tree = QTreeWidget()
        self._tree.setObjectName("objectBrowserTree")
        self._tree.setHeaderLabels(["Object", "Position"])
        self._tree.setUniformRowHeights(True)
        self._tree.setSelectionMode(QTreeWidget.SingleSelection)
        self._tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self._tree.currentItemChanged.connect(self._on_current_item_changed)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.customContextMenuRequested.connect(self._on_context_menu_requested)
        self._tree.header().setStretchLastSection(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._tree)

    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        self._identity_registry = registry

    def set_scenario_name(self, name: str) -> None:
        """The root row reads "Scenario - <name>". Takes effect on the next
        refresh (it is part of the tree's structure)."""
        self._scenario_name = name

    def set_sut_label(self, text: str) -> None:
        """The SUT row's text, e.g. "SUT - c172p". Takes effect on the next
        refresh."""
        self._sut_label = text

    # -- refresh -----------------------------------------------------------------

    def _object_label(self, marker: MapMarker) -> str:
        identity = (
            self._identity_registry.get(marker.id)
            if self._identity_registry is not None and marker.id is not None
            else None
        )
        return f"{identity.label} - {marker.name}" if identity is not None else marker.name

    def _structure_of(self, markers: list[MapMarker]) -> tuple:
        """Everything that decides which rows exist and what they say,
        except positions. Equal structure means refresh only has to update
        the Position column."""
        return (
            self._scenario_name,
            self._sut_label,
            tuple(
                (m.id, m.kind, self._object_label(m), m.radar_preset_id, m.eoir_sensor_preset_id)
                for m in markers
            ),
        )

    def refresh(self, markers: list[MapMarker], aircraft_position: tuple[float, float] | None) -> None:
        known = [m for m in markers if m.id is not None and any(m.kind in kinds for _k, _l, kinds, _i in _GROUPS)]
        structure = self._structure_of(known)
        if structure == self._structure:
            self._sut_item.setText(1, _sut_position_text(aircraft_position))
            for marker in known:
                self._object_items[marker.id].setText(1, _position_text(marker.lat, marker.lon))
            return
        self._structure = structure
        self._rebuild(known, aircraft_position)

    def _special_row(self, parent, text: str, object_id: int, icon_name: str, position: str = "") -> QTreeWidgetItem:
        """Adds the scenario, SUT or SUT route row (parent None = top level)."""
        item = QTreeWidgetItem([text, position])
        item.setIcon(0, icon(icon_name))
        item.setData(0, _ROLE_OBJECT_ID, object_id)
        item.setData(0, _ROLE_ROW_KIND, _ROW_SPECIAL)
        if parent is None:
            self._tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        self._object_items[object_id] = item
        return item

    def _rebuild(self, markers: list[MapMarker], aircraft_position) -> None:
        selected_id = self.selected_marker_id()
        old_root = self._object_items.get(SCENARIO_OBJECT_ID)
        collapsed = set()
        if old_root is not None:
            for i in range(old_root.childCount()):
                child = old_root.child(i)
                if child.data(0, _ROLE_ROW_KIND) == _ROW_GROUP and not child.isExpanded():
                    collapsed.add(child.data(0, _ROLE_OBJECT_ID))
        self._selecting_programmatically = True
        try:
            self._tree.clear()
            self._object_items = {}
            self._object_kinds = {}
            root = self._special_row(None, f"Scenario - {self._scenario_name}", SCENARIO_OBJECT_ID, "scenario")
            self._sut_item = self._special_row(
                root, self._sut_label, SUT_OBJECT_ID, "sut", _sut_position_text(aircraft_position)
            )
            self._special_row(self._sut_item, "Route", SUT_ROUTE_OBJECT_ID, "waypoint")
            self._sut_item.setExpanded(True)
            for key, label, kinds, icon_name in _GROUPS:
                group_markers = [m for m in markers if m.kind in kinds]
                if not group_markers:
                    continue
                group = QTreeWidgetItem([f"{label} ({len(group_markers)})", ""])
                group.setData(0, _ROLE_OBJECT_ID, key)
                group.setData(0, _ROLE_ROW_KIND, _ROW_GROUP)
                root.addChild(group)
                for marker in group_markers:
                    item = QTreeWidgetItem([self._object_label(marker), _position_text(marker.lat, marker.lon)])
                    item.setIcon(0, icon(icon_name or _POINT_ICONS[marker.kind]))
                    item.setData(0, _ROLE_OBJECT_ID, marker.id)
                    item.setData(0, _ROLE_ROW_KIND, _ROW_OBJECT)
                    for sensor_text, sensor_icon in (
                        (f"Radar - {marker.radar_preset_id}" if marker.radar_preset_id else None, "radar"),
                        (f"EOIR sensor - {marker.eoir_sensor_preset_id}" if marker.eoir_sensor_preset_id else None,
                         "sensor"),
                    ):
                        if sensor_text is None:
                            continue
                        sensor = QTreeWidgetItem([sensor_text, ""])
                        sensor.setIcon(0, icon(sensor_icon))
                        sensor.setData(0, _ROLE_OBJECT_ID, marker.id)
                        sensor.setData(0, _ROLE_ROW_KIND, _ROW_SENSOR)
                        item.addChild(sensor)
                    group.addChild(item)
                    item.setExpanded(True)
                    self._object_items[marker.id] = item
                    self._object_kinds[marker.id] = marker.kind
                group.setExpanded(key not in collapsed)
            root.setExpanded(True)
            self._select_without_signal(selected_id)
        finally:
            self._selecting_programmatically = False

    # -- selection ---------------------------------------------------------------

    def selected_marker_id(self) -> int | None:
        """The selected row's object id: a marker id (a sensor row gives
        its platform's id), SCENARIO_OBJECT_ID, SUT_OBJECT_ID or
        SUT_ROUTE_OBJECT_ID; None when nothing or a group row is
        selected."""
        item = self._tree.currentItem()
        if item is None or item.data(0, _ROLE_ROW_KIND) == _ROW_GROUP:
            return None
        return item.data(0, _ROLE_OBJECT_ID)

    def set_selected_marker(self, marker_id: int | None) -> None:
        """Selects an object's row (or clears the selection for None, or an
        id not in the tree) without emitting object_selected - used when
        the selection came from the map."""
        self._selecting_programmatically = True
        try:
            self._select_without_signal(marker_id)
        finally:
            self._selecting_programmatically = False

    def _select_without_signal(self, marker_id: int | None) -> None:
        item = self._object_items.get(marker_id) if marker_id is not None else None
        self._tree.setCurrentItem(item)
        if item is None:
            self._tree.clearSelection()
        else:
            self._tree.scrollToItem(item)

    def _on_current_item_changed(self, current, _previous) -> None:
        if self._selecting_programmatically or current is None:
            return
        object_id = self.selected_marker_id()
        if object_id is not None:
            self.object_selected.emit(object_id)

    # -- actions -----------------------------------------------------------------

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if item.data(0, _ROLE_ROW_KIND) != _ROW_GROUP:
            self.properties_requested.emit(item.data(0, _ROLE_OBJECT_ID))

    def _context_menu_for(self, item: QTreeWidgetItem | None) -> QMenu | None:
        """The right-click menu for a row:
        - scenario or SUT route row: Properties...
        - SUT row: Properties..., Zoom To
        - marker row or one of its sensor rows: Properties..., Rename...,
          Delete, Zoom To, plus Follow in 3D for an airborne emitter
        - group row: no menu (None)."""
        if item is None or item.data(0, _ROLE_ROW_KIND) == _ROW_GROUP:
            return None
        object_id = item.data(0, _ROLE_OBJECT_ID)
        menu = QMenu(self)
        menu.addAction(icon("properties"), "Properties...").triggered.connect(
            lambda: self.properties_requested.emit(object_id)
        )
        if object_id in (SCENARIO_OBJECT_ID, SUT_ROUTE_OBJECT_ID):
            return menu
        if object_id != SUT_OBJECT_ID:
            menu.addAction(icon("rename"), "Rename...").triggered.connect(lambda: self.rename_requested.emit(object_id))
            menu.addAction(icon("delete"), "Delete").triggered.connect(lambda: self.delete_requested.emit(object_id))
        menu.addSeparator()
        menu.addAction(icon("zoom_to"), "Zoom To").triggered.connect(lambda: self.zoom_to_requested.emit(object_id))
        if self._object_kinds.get(object_id) == MarkerKind.EMITTER_AIRBORNE:
            menu.addAction(icon("follow"), "Follow in 3D").triggered.connect(
                lambda: self.follow_requested.emit(object_id)
            )
        return menu

    def _on_context_menu_requested(self, pos: QPoint) -> None:
        item = self._tree.itemAt(pos)
        if item is not None:
            self._tree.setCurrentItem(item)
        menu = self._context_menu_for(item)
        if menu is not None:
            menu.exec(self._tree.viewport().mapToGlobal(pos))
```

Delete the minimal `selected_marker_id` that Task 9 added (the version above replaces it).

- [ ] **Step 5: Map selection (`map_view.py`, `map_panel.py`)**

In `fgcore/gui/widgets/map_view.py`:
- Add the signal `marker_selected = Signal(int)` next to the other signals, with the comment `# A user-placed marker was clicked (left button). Clicking empty map does not clear the selection (ruling 14 of the workspace plan).`
- In `__init__`, add `self._selected_marker_id: int | None = None`.
- Replace the last branch of `mousePressEvent` (`if event.button() == Qt.LeftButton and not self._locked:` ...) with:

```python
        if event.button() == Qt.LeftButton:
            marker = self._marker_at(event.position())
            if marker is not None and marker.id is not None:
                self.set_selected_marker(marker.id)
                self.marker_selected.emit(marker.id)
            if not self._locked:
                self._drag_anchor_pos = event.position()
                self._drag_anchor_latlon = self._to_latlon(event.position())
```

  Selection works even when the map is locked; only panning is blocked.
- Replace `set_markers` with:

```python
    def set_markers(self, markers: list[MapMarker]) -> None:
        self._markers = markers
        if self._selected_marker_id is not None and all(m.id != self._selected_marker_id for m in markers):
            self._selected_marker_id = None
        self._invalidate_static()
```

- Add:

```python
    def set_selected_marker(self, marker_id: int | None) -> None:
        """Draws the selection ring around this marker (None clears it).
        The ring is painted on the dynamic layer, so it follows a moving
        airborne emitter without rebuilding the cached static layer."""
        self._selected_marker_id = marker_id
        self.update()

    def selected_marker_id(self) -> int | None:
        return self._selected_marker_id

    def _paint_selection(self, painter: QPainter) -> None:
        if self._selected_marker_id is None:
            return
        marker = next((m for m in self._markers if m.id == self._selected_marker_id), None)
        if marker is None:
            return
        center = self._to_pixel(marker.lat, marker.lon)
        painter.save()
        pen = QPen(QColor("#52dcf5"))
        pen.setWidthF(2.0)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, 14.0, 14.0)
        painter.restore()
```

- In `paintEvent`, call `self._paint_selection(painter)` right after `self._paint_target_line(painter)`.
- Update `_marker_at`'s docstring: it is used both by `contextMenuEvent` (Remove) and by left-click selection.
- Update `center_latlon`'s docstring: drop the ScenarioSetupWindow reference and say it returns the current map centre.

In `fgcore/gui/widgets/map_panel.py`, add `marker_selected = Signal(int)` and `self.map_view.marker_selected.connect(self.marker_selected)` next to the other forwarded signals.

- [ ] **Step 6: Wire selection, the Edit menu and the object actions in `MainWindow`**

In `fgcore/gui/main_window.py`:

1. Import `SCENARIO_OBJECT_ID`, `SUT_OBJECT_ID` and `SUT_ROUTE_OBJECT_ID` from `fgcore.gui.widgets.object_browser_panel`, and `QInputDialog`.
2. In `__init__` (before `_build_workspace`), add `self._selected_object_id: int | None = None`, with the comment `# The object selected in the Object Browser or on the map: a marker id (>= 1) or one of the Object Browser's negative ids for the scenario, SUT and SUT route rows. Drives the Edit menu.`
3. Replace `self._object_browser_panel.marker_double_clicked.connect(self._emitters_panel.open_control_dialog_for_marker)` with:

```python
        browser = self._object_browser_panel
        browser.object_selected.connect(self._on_object_selected)
        browser.properties_requested.connect(self._on_object_properties_requested)
        browser.rename_requested.connect(self._on_object_rename_requested)
        browser.delete_requested.connect(self._on_object_delete_requested)
        browser.zoom_to_requested.connect(self._on_object_zoom_to_requested)
        browser.follow_requested.connect(self._on_airborne_emitter_view_requested)
        self._map_panel.marker_selected.connect(self._on_map_marker_selected)
```

4. In `_build_menus` (Task 9), fill the Edit menu first:

```python
        edit = self._menus["edit"]
        self._rename_action = edit.addAction(icon("rename"), "Rename...")
        self._rename_action.setShortcut(QKeySequence(Qt.Key_F2))
        self._rename_action.triggered.connect(lambda: self._on_object_rename_requested(self._selected_object_id))
        self._delete_action = edit.addAction(icon("delete"), "Delete")
        self._delete_action.setShortcut(QKeySequence.Delete)
        self._delete_action.triggered.connect(lambda: self._on_object_delete_requested(self._selected_object_id))
        edit.addSeparator()
        self._properties_action = edit.addAction(icon("properties"), "Properties...")
        self._properties_action.setShortcut(QKeySequence("Alt+Return"))
        self._properties_action.triggered.connect(
            lambda: self._on_object_properties_requested(self._selected_object_id)
        )
        self._update_edit_actions()
```

5. Add this section:

```python
    # -- object selection and Object Browser actions -----------------------------

    def _on_object_selected(self, object_id: int) -> None:
        """Selection made in the Object Browser: mirrored on the map (only
        markers are drawn there; the scenario/SUT rows clear the map's
        ring)."""
        self._selected_object_id = object_id
        self._map_panel.map_view.set_selected_marker(object_id if object_id >= 1 else None)
        self._update_edit_actions()

    def _on_map_marker_selected(self, marker_id: int) -> None:
        """A marker clicked on the map: mirrored in the Object Browser."""
        self._selected_object_id = marker_id
        self._object_browser_panel.set_selected_marker(marker_id)
        self._update_edit_actions()

    def _update_edit_actions(self) -> None:
        """Rename/Delete need a marker (id >= 1); Properties also works
        for the scenario, SUT and SUT route rows."""
        has_object = self._selected_object_id is not None
        is_marker = has_object and self._selected_object_id >= 1
        self._rename_action.setEnabled(is_marker)
        self._delete_action.setEnabled(is_marker)
        self._properties_action.setEnabled(has_object)

    def _marker_by_id(self, marker_id: int) -> MapMarker | None:
        return next((m for m in self._marker_store.load_all() if m.id == marker_id), None)

    def _on_object_properties_requested(self, object_id: int | None) -> None:
        """Properties... / double-click. Until the Properties window exists
        (Task 12a/12b of the workspace plan replace this body), an airborne
        emitter opens its live control dialog, as double-click did before;
        other rows do nothing yet."""
        if object_id is None or object_id < 1:
            return
        self._emitters_panel.open_control_dialog_for_marker(object_id)

    def _on_object_rename_requested(self, object_id: int | None) -> None:
        if object_id is None or object_id < 1:
            return
        marker = self._marker_by_id(object_id)
        if marker is None:
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name:", text=marker.name)
        name = name.strip()
        if not ok or not name or name == marker.name:
            return
        self._marker_store.update_fields(object_id, name=name)
        self._refresh_markers()
        self._set_scenario_modified(True)

    def _on_object_delete_requested(self, object_id: int | None) -> None:
        if object_id is None or object_id < 1:
            return
        marker = self._marker_by_id(object_id)
        if marker is None:
            return
        reply = QMessageBox.question(
            self, "Delete object", f'Delete "{marker.name}" from the scenario?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self._on_marker_remove_requested(object_id)
        if self._selected_object_id == object_id:
            self._selected_object_id = None
            self._update_edit_actions()

    def _on_object_zoom_to_requested(self, object_id: int) -> None:
        """Zoom To: centres the map on the object (showing the map tile if
        the 3D-only layout hid it)."""
        if not self._map_panel.isVisible():
            self.set_workspace_layout("split")
        if object_id == SUT_OBJECT_ID:
            self._map_panel.map_view.center_on_aircraft()
            return
        marker = self._marker_by_id(object_id) if object_id >= 1 else None
        if marker is not None:
            self._map_panel.map_view.center_on(marker.lat, marker.lon)
```

   (`SCENARIO_OBJECT_ID` and `SUT_ROUTE_OBJECT_ID` are imported here for Task 12a/12b, which route their Properties to the Scenario and SUT windows.)

   Make sure `MapMarker` is imported from `fgcore.mapping.models`.
6. In `_refresh_markers`, before `self._object_browser_panel.refresh(...)`, set the root and SUT row texts from the scenario:

```python
        info = self._scenario_info
        self._object_browser_panel.set_scenario_name(info.name if info is not None else "No scenario")
        self._object_browser_panel.set_sut_label(
            f"SUT - {info.sut_aircraft}" if info is not None and info.sut_aircraft else "SUT"
        )
```

   Also call `self._refresh_markers()` at the end of `_set_scenario_modified` (Task 8), so a renamed scenario (Save As) shows in the tree at once.
7. In `_on_marker_remove_requested`, at its end, add:

```python
        if self._selected_object_id == marker_id:
            self._selected_object_id = None
            self._update_edit_actions()
```

8. Delete the old `marker_double_clicked` uses (`grep -n "marker_double_clicked" fgcore` must print nothing).

- [ ] **Step 7: Run the test and confirm it passes**

Run: `python verify_object_browser.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 8: Delete the verify script and commit**

```bash
rm verify_object_browser.py
git add fgcore/flightlog/database.py fgcore/mapping/marker_store.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/widgets/map_view.py fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py
git commit -m "feat(ui): Object Browser tree with groups, sensors, context menu and two-way map selection; Edit menu

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: EmitterForm - one set of emitter fields for Add Emitter and Properties

Spec section 4: the emitter Properties pages follow STK's radar page structure (Basic; Radar with Mode, Antenna, Transmitter and Receiver sub-pages; EOIR), and they "reuse the existing field widgets and validation from `AddEmitterDialog` ... moved into shared page widgets so the same form is never built twice". The page tree and exact field placement are in `docs/superpowers/specs/2026-12-06-stk-emitter-transmitter-options.md`, section 6:

- **Basic:** name, latitude, longitude, detection range ring (km).
- **Radar:** Radar type preset (or "None"), "Use real RF values" switch.
  - **Mode:** search/track, pulsed (fixed PRF); pulse width (µs), PRI (µs), PRF shown alongside (1/PRI), probability of false alarm (read-only, from the preset).
  - **Antenna:** gain (dBi), mast/antenna height (m AGL), facing (°), sector width (°). Facing and sector are for Facility, Ship and Marine craft only.
  - **Transmitter:** frequency (MHz), peak power (dBm).
  - **Receiver:** bandwidth (MHz), noise figure (dB), system losses (dB).
- **EOIR:** EOIR sensor preset.

This task builds those groups once in `EmitterForm`, and rebuilds `AddEmitterDialog` from it with its public API unchanged (MapPanel's `_on_emitter_context` keeps working as is). Task 12a puts the same groups on the Properties pages.

**Files:**
- Create: `fgcore/gui/widgets/emitter_form.py`
- Rewrite: `fgcore/gui/widgets/add_emitter_dialog.py`
- Test: `verify_emitter_form.py`

**Interfaces:**
- Consumes: `make_error_label`, `set_field_error` (Task 7, `fgcore/gui/widgets/field_errors.py`); `RADAR_PRESETS` (`fgcore/los/radar_presets.py`, keys are preset names, each `RadarPreset` has `pfa` and the 8 RF fields); `EOIR_SENSOR_PRESETS`.
- Produces:
  - `emitter_form.DEFAULT_EMITTER_RANGE_KM = 50.0`, `DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0`, `FALLBACK_RF_PRESET_NAME = "Fire-control radar"`, `RF_FIELD_NAMES` (the 8 column names), `GROUP_NAMES = ("basic", "radar", "mode", "antenna", "transmitter", "receiver", "eoir")`
  - `EmitterForm(kind: MarkerKind, default_radar_preset_id=None, default_eoir_preset_id=None, show_position: bool = False, parent=None)` (a `QObject`) with:
    - signal `changed`
    - `group(name: str) -> QWidget`
    - `name() -> str`, `lat() -> float | None`, `lon() -> float | None`, `range_km() -> float | None`, `mast_height_agl_m() -> float`, `radar_preset_id() -> str | None`, `eoir_sensor_preset_id() -> str | None`, `facing_deg() -> float | None`, `sector_width_deg() -> float | None`, `radar_rf_params() -> dict | None`
    - `set_from_marker(marker: MapMarker) -> None` (does not emit `changed`)
    - `marker_fields() -> dict` (keys are `database.EDITABLE_MARKER_COLUMNS` names; `lat`/`lon` only when `show_position` and the kind isn't airborne. **Ruling 17:** an airborne emitter's position is driven by its route or pattern every tick, so its Basic page shows latitude/longitude disabled and never writes them back.)
    - `validation_errors() -> dict[str, str]`, `show_errors(errors: dict[str, str]) -> None`
    - widget attributes `name_edit`, `lat_spin`, `lon_spin` (None unless `show_position`), `range_spin`, `mast_height_spin`, `radar_preset_combo`, `eoir_sensor_combo`, `facing_spin`, `sector_width_spin` (None for airborne), `enable_rf_checkbox`, `transmit_power_spin`, `antenna_gain_spin`, `frequency_spin`, `pulse_width_spin`, `pri_spin`, `receiver_bandwidth_spin`, `noise_figure_spin`, `system_losses_spin`, `prf_label`, `pfa_label`
  - `AddEmitterDialog(kind, parent=None, default_radar_preset_id=None, default_eoir_preset_id=None)` keeps every accessor (`name`, `range_km`, `mast_height_agl_m`, `radar_preset_id`, `eoir_sensor_preset_id`, `facing_deg`, `sector_width_deg`, `radar_rf_params`) and gains `form: EmitterForm`.

- [ ] **Step 1: Write the failing test**

Create `verify_emitter_form.py`:

```python
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDialog, QLabel
app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.emitter_form import EmitterForm, GROUP_NAMES, RF_FIELD_NAMES
from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MapMarker, MarkerKind

def labels(widget):
    return [l.text() for l in widget.findChildren(QLabel)]

form = EmitterForm(MarkerKind.EMITTER_STATIC, show_position=True)
for name in GROUP_NAMES:
    assert form.group(name) is not None, name
assert "Facing (°):" in labels(form.group("antenna")) and "Sector width (°):" in labels(form.group("antenna"))
assert "Latitude:" in labels(form.group("basic"))
airborne = EmitterForm(MarkerKind.EMITTER_AIRBORNE)
assert airborne.facing_spin is None and "Facing (°):" not in labels(airborne.group("antenna"))
assert airborne.lat_spin is None and "Latitude:" not in labels(airborne.group("basic"))
airborne_props = EmitterForm(MarkerKind.EMITTER_AIRBORNE, show_position=True)
assert not airborne_props.lat_spin.isEnabled(), "an airborne emitter's position comes from its route"
assert "lat" not in airborne_props.marker_fields() and "lon" not in airborne_props.marker_fields()

# RF switch enables only the 8 RF fields
assert not form.transmit_power_spin.isEnabled() and form.mast_height_spin.isEnabled()
form.enable_rf_checkbox.setChecked(True)
assert form.transmit_power_spin.isEnabled() and form.antenna_gain_spin.isEnabled()

# preset fills RF fields; PRF and Pfa are derived, read-only
form.radar_preset_combo.setCurrentIndex(form.radar_preset_combo.findData("Long-range search radar"))
lr = RADAR_PRESETS["Long-range search radar"]
assert form.transmit_power_spin.value() == lr.transmit_power_dbm and form.pri_spin.value() == lr.pri_us
assert form.prf_label.text() == "666.7 Hz", form.prf_label.text()
assert form.pfa_label.text() == "1e-06", form.pfa_label.text()
form.radar_preset_combo.setCurrentIndex(0)
assert form.pfa_label.text() == "- (no radar type)"

# round trip through a marker, without emitting changed
changes = []
form.changed.connect(lambda: changes.append(1))
marker = MapMarker(kind=MarkerKind.EMITTER_STATIC, name="SAM 7", lat=12.5, lon=77.25, range_km=80.0,
                   mast_height_agl_m=15.0, radar_preset_id="Fire-control radar",
                   eoir_sensor_preset_id="IR search and track", facing_deg=90.0, sector_width_deg=120.0,
                   transmit_power_dbm=80.0, antenna_gain_dbi=30.0, frequency_mhz=9000.0, pulse_width_us=1.0,
                   pri_us=250.0, receiver_bandwidth_mhz=1.0, noise_figure_db=3.0, system_losses_db=2.0, id=7)
form.set_from_marker(marker)
assert changes == [], "loading a marker is not a user change"
fields = form.marker_fields()
expected = {"name": "SAM 7", "lat": 12.5, "lon": 77.25, "range_km": 80.0, "mast_height_agl_m": 15.0,
            "radar_preset_id": "Fire-control radar", "eoir_sensor_preset_id": "IR search and track",
            "facing_deg": 90.0, "sector_width_deg": 120.0, "transmit_power_dbm": 80.0, "antenna_gain_dbi": 30.0,
            "frequency_mhz": 9000.0, "pulse_width_us": 1.0, "pri_us": 250.0, "receiver_bandwidth_mhz": 1.0,
            "noise_figure_db": 3.0, "system_losses_db": 2.0}
assert fields == expected, fields
form.range_spin.setValue(81.0)
assert changes, "editing a field emits changed"

# a marker without RF values switches RF off and stores None for all 8
plain = MapMarker(kind=MarkerKind.EMITTER_STATIC, name="Plain", lat=1.0, lon=2.0, id=8)
form.set_from_marker(plain)
assert not form.enable_rf_checkbox.isChecked()
assert all(form.marker_fields()[k] is None for k in RF_FIELD_NAMES)
assert form.marker_fields()["range_km"] is None and form.marker_fields()["radar_preset_id"] is None

# validation
form.name_edit.setText("   ")
errors = form.validation_errors()
assert errors == {"name": "Enter a name."}
form.show_errors(errors)
assert form.name_edit.property("invalid") is True

# AddEmitterDialog keeps its API
dialog = AddEmitterDialog(MarkerKind.EMITTER_SHIP, default_radar_preset_id="Fire-control radar",
                          default_eoir_preset_id="Optical tracking station")
assert dialog.radar_preset_id() == "Fire-control radar"
assert dialog.eoir_sensor_preset_id() == "Optical tracking station"
assert dialog.radar_rf_params() is None and dialog.range_km() == 50.0 and dialog.mast_height_agl_m() == 10.0
assert dialog.facing_deg() == 0.0 and dialog.sector_width_deg() == 360.0
dialog.form.enable_rf_checkbox.setChecked(True)
assert set(dialog.radar_rf_params()) == set(RF_FIELD_NAMES)
dialog.form.name_edit.setText("")
dialog.accept()
assert dialog.result() != QDialog.Accepted, "an empty name keeps the dialog open"
dialog.form.name_edit.setText("Destroyer")
dialog.accept()
assert dialog.result() == QDialog.Accepted and dialog.name() == "Destroyer"
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_emitter_form.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.emitter_form'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/emitter_form.py`**

```python
"""EmitterForm - every emitter setting's input widget, built once and
shared by AddEmitterDialog and the emitter Properties window
(docs/superpowers/specs/2026-12-06-stk-style-workspace-design.md, section
4; the page structure is docs/superpowers/specs/2026-12-06-stk-emitter-
transmitter-options.md, section 6).

The fields are the ones AddEmitterDialog always had, with the same ranges,
defaults and meaning, regrouped the way STK groups a radar:
- basic: name, latitude/longitude (Properties only - Add Emitter uses the
  clicked map point), detection range ring
- radar: radar type preset, "Use real RF values" switch
- mode: waveform (pulsed, fixed PRF - the only one FlightCore models),
  pulse width, PRI, PRF (= 1/PRI, read-only), probability of false alarm
  (read-only, from the preset)
- antenna: gain, mast/antenna height, facing and sector width (Facility,
  Ship and Marine craft only; an airborne emitter uses its own heading)
- transmitter: frequency, peak power
- receiver: bandwidth, noise figure, system losses
- eoir: EOIR sensor preset

group(name) returns each group as a widget with its own form layout. The
host (the Add Emitter dialog shows all of them; the Properties window puts
each on its own page) adds the group widgets to its layout, which
reparents them; this object only keeps references.

"Use real RF values" off (the default) means radar_rf_params() is None, so
detection keeps the preset's abstract reference-range model; on, the 8 RF
fields drive the dBm link budget (docs/superpowers/specs/2026-11-11-dbm-
radar-link-budget-design.md). Choosing a radar type refills the 8 RF fields
from that preset (or from FALLBACK_RF_PRESET_NAME for "None"), so turning
RF on starts from sensible numbers instead of zeros, which would break
every log10 in fgcore.los.detection."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QWidget

from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MapMarker, MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0
FALLBACK_RF_PRESET_NAME = "Fire-control radar"
RF_FIELD_NAMES = (
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us", "pri_us",
    "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
)
GROUP_NAMES = ("basic", "radar", "mode", "antenna", "transmitter", "receiver", "eoir")


def _spin(minimum: float, maximum: float, decimals: int, value: float, tooltip: str) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setValue(value)
    spin.setToolTip(tooltip)
    return spin


def _select_data(combo: QComboBox, data) -> None:
    """Selects the item whose data equals `data`; None (or an id no longer
    in the combo, such as a removed preset) selects the first item, which
    is always the "None" choice."""
    index = combo.findData(data) if data is not None else -1
    combo.setCurrentIndex(index if index >= 0 else 0)


def _form_widget() -> tuple[QWidget, QFormLayout]:
    widget = QWidget()
    form = QFormLayout(widget)
    form.setContentsMargins(0, 0, 0, 0)
    form.setSpacing(8)
    return widget, form


class EmitterForm(QObject):
    changed = Signal()

    def __init__(
        self, kind: MarkerKind, default_radar_preset_id: str | None = None,
        default_eoir_preset_id: str | None = None, show_position: bool = False, parent=None,
    ):
        super().__init__(parent)
        self._kind = kind
        # True while set_from_marker fills the fields, so that isn't
        # reported as a user change.
        self._loading = False

        self.name_edit = QLineEdit(kind.display_name)
        self.name_edit.selectAll()
        self._name_error = make_error_label()
        if show_position:
            self.lat_spin = _spin(-90.0, 90.0, 6, 0.0, "Latitude in decimal degrees, north positive.")
            self.lon_spin = _spin(-180.0, 180.0, 6, 0.0, "Longitude in decimal degrees, east positive.")
            if kind is MarkerKind.EMITTER_AIRBORNE:
                # An airborne emitter's position is driven by its route or
                # pattern every tick, so it is shown but not editable (and
                # marker_fields leaves it out).
                for spin in (self.lat_spin, self.lon_spin):
                    spin.setEnabled(False)
                    spin.setToolTip("Set by this aircraft's route or pattern.")
        else:
            self.lat_spin = None
            self.lon_spin = None
        self.range_spin = _spin(
            0.0, 2000.0, 1, DEFAULT_EMITTER_RANGE_KM, "Detection range ring shown on the map and 3D view. 0 = no ring."
        )
        self.mast_height_spin = _spin(
            0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M,
            "Antenna/mast height above ground - used for real line-of-sight calculations.",
        )

        self.radar_preset_combo = QComboBox()
        self.radar_preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.radar_preset_combo.addItem(preset_name, preset_name)
        self.radar_preset_combo.setToolTip(
            "Which radar-type preset this emitter uses for detection-probability modeling. "
            "'None' keeps the purely geometric line-of-sight check only."
        )
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to passively detect the SUT "
            "by its visual/thermal signature - no transmission involved. 'None' means no EOIR sensor."
        )

        if kind is not MarkerKind.EMITTER_AIRBORNE:
            self.facing_spin = _spin(
                0.0, 359.9, 1, 0.0,
                "Compass bearing this emitter's sensor faces, 0 = north. Only matters if Sector width is below 360.",
            )
            self.sector_width_spin = _spin(
                1.0, 360.0, 1, 360.0,
                "Full width of this emitter's field of regard, centred on Facing. 360 = omnidirectional.",
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None

        self.enable_rf_checkbox = QCheckBox("Use real RF values")
        self.enable_rf_checkbox.setToolTip(
            "Drive detection from the transmitter, antenna and receiver values below (dBm link budget) "
            "instead of the radar type's abstract reference range."
        )
        self.transmit_power_spin = _spin(-50.0, 120.0, 1, 0.0, "Peak transmit power, dBm.")
        self.antenna_gain_spin = _spin(-10.0, 60.0, 1, 0.0, "Antenna gain, dBi (assumed equal transmit/receive).")
        self.frequency_spin = _spin(1.0, 100000.0, 1, 1.0, "Carrier frequency, MHz.")
        self.pulse_width_spin = _spin(0.001, 1000.0, 3, 0.001, "Pulse width, microseconds.")
        self.pri_spin = _spin(0.01, 1000000.0, 2, 0.01, "Pulse repetition interval, microseconds.")
        self.receiver_bandwidth_spin = _spin(0.001, 1000.0, 3, 0.001, "Receiver (matched-filter) bandwidth, MHz.")
        self.noise_figure_spin = _spin(0.0, 30.0, 1, 0.0, "Receiver noise figure, dB.")
        self.system_losses_spin = _spin(
            0.0, 30.0, 1, 0.0, "Lumped non-free-space losses (feeder, atmospheric, etc.), dB."
        )
        self._rf_spins = {
            "transmit_power_dbm": self.transmit_power_spin, "antenna_gain_dbi": self.antenna_gain_spin,
            "frequency_mhz": self.frequency_spin, "pulse_width_us": self.pulse_width_spin, "pri_us": self.pri_spin,
            "receiver_bandwidth_mhz": self.receiver_bandwidth_spin, "noise_figure_db": self.noise_figure_spin,
            "system_losses_db": self.system_losses_spin,
        }
        for spin in self._rf_spins.values():
            spin.setEnabled(False)
        self.prf_label = QLabel()
        self.prf_label.setToolTip("Pulse repetition frequency = 1 / PRI.")
        self.pfa_label = QLabel()
        self.pfa_label.setToolTip("Probability of false alarm, set by the radar type preset.")

        self._groups = self._build_groups(kind)

        self.radar_preset_combo.currentIndexChanged.connect(self._on_radar_preset_changed)
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)
        self.pri_spin.valueChanged.connect(self._update_derived_labels)
        self.name_edit.textChanged.connect(self._emit_changed)
        for widget in (self.radar_preset_combo, self.eoir_sensor_combo):
            widget.currentIndexChanged.connect(self._emit_changed)
        self.enable_rf_checkbox.toggled.connect(self._emit_changed)
        spins = [self.range_spin, self.mast_height_spin, *self._rf_spins.values()]
        spins += [s for s in (self.lat_spin, self.lon_spin, self.facing_spin, self.sector_width_spin) if s is not None]
        for spin in spins:
            spin.valueChanged.connect(self._emit_changed)

        # Platform Profile defaults for this kind, selected after every RF
        # spin exists because a radar type change refills them.
        self._loading = True
        _select_data(self.radar_preset_combo, default_radar_preset_id)
        _select_data(self.eoir_sensor_combo, default_eoir_preset_id)
        self._apply_rf_preset_defaults()
        self._loading = False

    def _build_groups(self, kind: MarkerKind) -> dict[str, QWidget]:
        groups = {}
        widget, form = _form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._name_error)
        if self.lat_spin is not None:
            form.addRow("Latitude:", self.lat_spin)
            form.addRow("Longitude:", self.lon_spin)
        form.addRow("Detection range ring (km):", self.range_spin)
        groups["basic"] = widget

        widget, form = _form_widget()
        form.addRow("Radar type:", self.radar_preset_combo)
        form.addRow("", self.enable_rf_checkbox)
        groups["radar"] = widget

        widget, form = _form_widget()
        form.addRow("Waveform:", QLabel("Pulsed, fixed PRF (search/track)"))
        form.addRow("Pulse width (µs):", self.pulse_width_spin)
        form.addRow("PRI (µs):", self.pri_spin)
        form.addRow("PRF:", self.prf_label)
        form.addRow("Probability of false alarm:", self.pfa_label)
        groups["mode"] = widget

        widget, form = _form_widget()
        form.addRow("Gain (dBi):", self.antenna_gain_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        if self.facing_spin is not None:
            form.addRow("Facing (°):", self.facing_spin)
            form.addRow("Sector width (°):", self.sector_width_spin)
        groups["antenna"] = widget

        widget, form = _form_widget()
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("Peak power (dBm):", self.transmit_power_spin)
        groups["transmitter"] = widget

        widget, form = _form_widget()
        form.addRow("Bandwidth (MHz):", self.receiver_bandwidth_spin)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("System losses (dB):", self.system_losses_spin)
        groups["receiver"] = widget

        widget, form = _form_widget()
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        groups["eoir"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- behaviour ---------------------------------------------------------------

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _apply_rf_preset_defaults(self) -> None:
        """Fills the 8 RF fields from the selected radar type (or the
        fallback preset for "None") and updates PRF/Pfa."""
        selected = self.radar_preset_combo.currentData()
        preset = RADAR_PRESETS[selected if selected is not None else FALLBACK_RF_PRESET_NAME]
        for field_name, spin in self._rf_spins.items():
            spin.setValue(getattr(preset, field_name))
        self._update_derived_labels()

    def _on_radar_preset_changed(self, _index: int) -> None:
        self._apply_rf_preset_defaults()

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        for spin in self._rf_spins.values():
            spin.setEnabled(checked)

    def _update_derived_labels(self, *_args) -> None:
        """PRF = 1 / PRI (PRI in µs, so PRF in Hz = 1e6 / PRI), and the
        selected radar type's Pfa."""
        self.prf_label.setText(f"{1e6 / self.pri_spin.value():.1f} Hz")
        selected = self.radar_preset_combo.currentData()
        self.pfa_label.setText(f"{RADAR_PRESETS[selected].pfa:g}" if selected is not None else "- (no radar type)")

    # -- values ------------------------------------------------------------------

    def name(self) -> str:
        return self.name_edit.text().strip()

    def lat(self) -> float | None:
        return self.lat_spin.value() if self.lat_spin is not None else None

    def lon(self) -> float | None:
        return self.lon_spin.value() if self.lon_spin is not None else None

    def range_km(self) -> float | None:
        value = self.range_spin.value()
        return value if value > 0.0 else None

    def mast_height_agl_m(self) -> float:
        return self.mast_height_spin.value()

    def radar_preset_id(self) -> str | None:
        return self.radar_preset_combo.currentData()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.eoir_sensor_combo.currentData()

    def facing_deg(self) -> float | None:
        return self.facing_spin.value() if self.facing_spin is not None else None

    def sector_width_deg(self) -> float | None:
        return self.sector_width_spin.value() if self.sector_width_spin is not None else None

    def radar_rf_params(self) -> dict | None:
        """All 8 RF values as one dict, or None while "Use real RF values"
        is off - all or nothing, as the dBm link-budget design requires."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        return {field_name: spin.value() for field_name, spin in self._rf_spins.items()}

    def set_from_marker(self, marker: MapMarker) -> None:
        """Shows an existing emitter's values (Properties window). The
        radar type is selected before the RF values are written, because
        selecting it refills the RF fields from the preset."""
        self._loading = True
        try:
            self.name_edit.setText(marker.name)
            if self.lat_spin is not None:
                self.lat_spin.setValue(marker.lat)
                self.lon_spin.setValue(marker.lon)
            self.range_spin.setValue(marker.range_km or 0.0)
            self.mast_height_spin.setValue(
                marker.mast_height_agl_m if marker.mast_height_agl_m is not None else DEFAULT_EMITTER_MAST_HEIGHT_M
            )
            _select_data(self.radar_preset_combo, marker.radar_preset_id)
            _select_data(self.eoir_sensor_combo, marker.eoir_sensor_preset_id)
            if self.facing_spin is not None:
                self.facing_spin.setValue(marker.facing_deg if marker.facing_deg is not None else 0.0)
                self.sector_width_spin.setValue(
                    marker.sector_width_deg if marker.sector_width_deg is not None else 360.0
                )
            rf_enabled = marker.transmit_power_dbm is not None
            self.enable_rf_checkbox.setChecked(rf_enabled)
            if rf_enabled:
                for field_name, spin in self._rf_spins.items():
                    spin.setValue(getattr(marker, field_name))
            self._update_derived_labels()
        finally:
            self._loading = False

    def marker_fields(self) -> dict:
        """The form's values as MarkerStore.update_fields keyword
        arguments. With "Use real RF values" off all 8 RF columns are None,
        which is how the database marks an emitter without RF values."""
        rf = self.radar_rf_params()
        fields = {
            "name": self.name() or self._kind.display_name,
            "range_km": self.range_km(),
            "mast_height_agl_m": self.mast_height_agl_m(),
            "radar_preset_id": self.radar_preset_id(),
            "eoir_sensor_preset_id": self.eoir_sensor_preset_id(),
            "facing_deg": self.facing_deg(),
            "sector_width_deg": self.sector_width_deg(),
        }
        for field_name in RF_FIELD_NAMES:
            fields[field_name] = rf[field_name] if rf is not None else None
        if self.lat_spin is not None and self._kind is not MarkerKind.EMITTER_AIRBORNE:
            fields["lat"] = self.lat()
            fields["lon"] = self.lon()
        return fields

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message. The spin boxes can't hold out-of-range
        values, so only the name can be invalid."""
        return {"name": "Enter a name."} if not self.name() else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
```

- [ ] **Step 4: Rewrite `fgcore/gui/widgets/add_emitter_dialog.py`**

```python
"""AddEmitterDialog - asked when an emitter is placed (map right-click
"Add Emitter", and Insert Object's Click on 2D Map). Shows every
EmitterForm group at once, in two columns: Basic, Radar and EOIR on the
left; the radar's Mode, Antenna, Transmitter and Receiver on the right
(the same groups the emitter Properties window shows as pages). The
position is the clicked map point, so Basic has no latitude/longitude.

The accessors are unchanged from before EmitterForm existed, so
MapPanel._on_emitter_context reads the result exactly as it did. Radar
type and EOIR sensor are pre-selected from the kind's Platform Profile
(default_radar_preset_id/default_eoir_preset_id, see docs/superpowers/
specs/2026-11-17-platform-profiles-and-static-emitter-model-design.md).
OK with an empty name shows the error under the field instead of
closing."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QVBoxLayout

from fgcore.gui.widgets.emitter_form import DEFAULT_EMITTER_MAST_HEIGHT_M, DEFAULT_EMITTER_RANGE_KM, EmitterForm
from fgcore.mapping.models import MarkerKind

__all__ = ["AddEmitterDialog", "DEFAULT_EMITTER_RANGE_KM", "DEFAULT_EMITTER_MAST_HEIGHT_M"]

_LEFT_GROUPS = (("basic", "Basic"), ("radar", "Radar"), ("eoir", "EOIR"))
_RIGHT_GROUPS = (
    ("mode", "Radar - Mode"), ("antenna", "Radar - Antenna"),
    ("transmitter", "Radar - Transmitter"), ("receiver", "Radar - Receiver"),
)


class AddEmitterDialog(QDialog):
    def __init__(
        self, kind: MarkerKind, parent=None,
        default_radar_preset_id: str | None = None, default_eoir_preset_id: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Add {kind.display_name}")
        self.form = EmitterForm(
            kind, default_radar_preset_id=default_radar_preset_id,
            default_eoir_preset_id=default_eoir_preset_id, show_position=False, parent=self,
        )

        columns = QHBoxLayout()
        columns.setSpacing(16)
        for groups in (_LEFT_GROUPS, _RIGHT_GROUPS):
            column = QVBoxLayout()
            column.setSpacing(8)
            for key, title in groups:
                box = QGroupBox(title)
                box_layout = QVBoxLayout(box)
                box_layout.addWidget(self.form.group(key))
                column.addWidget(box)
            column.addStretch(1)
            columns.addLayout(column)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addLayout(columns)
        layout.addWidget(buttons)
        self.form.name_edit.setFocus()

    def accept(self) -> None:
        errors = self.form.validation_errors()
        self.form.show_errors(errors)
        if not errors:
            super().accept()

    def name(self) -> str:
        return self.form.name()

    def range_km(self) -> float | None:
        return self.form.range_km()

    def mast_height_agl_m(self) -> float:
        return self.form.mast_height_agl_m()

    def radar_preset_id(self) -> str | None:
        return self.form.radar_preset_id()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.form.eoir_sensor_preset_id()

    def facing_deg(self) -> float | None:
        return self.form.facing_deg()

    def sector_width_deg(self) -> float | None:
        return self.form.sector_width_deg()

    def radar_rf_params(self) -> dict | None:
        return self.form.radar_rf_params()
```

Then run `git grep --untracked -nE "DEFAULT_EMITTER_RANGE_KM|DEFAULT_EMITTER_MAST_HEIGHT_M|_FALLBACK_RF_PRESET_NAME" -- "*.py"`. Every import of these names from `add_emitter_dialog` keeps working through the re-export above; any use of `_FALLBACK_RF_PRESET_NAME` outside the old dialog changes to `emitter_form.FALLBACK_RF_PRESET_NAME`.

- [ ] **Step 5: Run the test and confirm it passes**

Run: `python verify_emitter_form.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 6: Delete the verify script and commit**

```bash
rm verify_emitter_form.py
git add fgcore/gui/widgets/emitter_form.py fgcore/gui/widgets/add_emitter_dialog.py
git commit -m "feat(ui): EmitterForm groups emitter fields STK-style (Basic, Radar Mode/Antenna/Transmitter/Receiver, EOIR); Add Emitter dialog built from it

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12a: Properties window framework and object Properties (emitters, map points)

Spec section 4. A Properties window has a page tree on the left, the page on the right, and OK / Apply / Cancel, with Apply enabled only when something changed. It is **non-modal**. There is one window per object: opening Properties again brings that window to the front, and deleting the object closes it. Emitter pages: Basic, Radar (Mode, Antenna, Transmitter, Receiver), EOIR, Route/Pattern (airborne only), and 3D Model (read-only, with a button to the Platform Library).

Rulings for this task (add them to the ledger):
- **Ruling 18 (button order):** every window uses `QDialogButtonBox`. On Windows that gives OK, Cancel, Apply, which is STK's own order on Windows, and it is the same in every dialog, as the spec requires.
- **Ruling 19 (map points):** waypoints, destinations and airports get a one-page Properties window: the name is editable, and the position is shown read-only. A waypoint's position is also in FlightGear's route, so moving only the marker would split the two.
- **Ruling 20 (Rename while Properties is open):** Rename on an object whose Properties window is open brings that window to the front on its Basic page, where the name is edited. A separate prompt would let the window's next Apply write the old name back.
- **Ruling 21 (title bar X):** closing a Properties window with X acts as Cancel.

**Files:**
- Create: `fgcore/gui/widgets/properties_window.py` (`EditBinding`, `PropertyPage`, `HostedWidgetPage`, `PropertiesWindow`, `PropertiesWindowManager`)
- Create: `fgcore/gui/widgets/object_property_pages.py` (`EmitterBinding`, `build_emitter_properties_window`, `build_map_point_properties_window`)
- Modify: `fgcore/gui/main_window.py`
- Test: `verify_properties_window.py`

**Interfaces:**
- Consumes: `EmitterForm` (Task 11); `MarkerStore.update_fields` (Task 10); `MainWindow._on_object_properties_requested`, `_marker_by_id`, `SUT_OBJECT_ID`/`SCENARIO_OBJECT_ID`/`SUT_ROUTE_OBJECT_ID` (Task 10); `_set_scenario_modified` (Task 8); `_push_placed_object`, `_az_el_masks` (existing).
- Produces:
  - `EditBinding(QObject)`: signal `changed`; `is_dirty()`, `set_dirty(bool)`, `validation_errors() -> dict[str, str]`, `show_errors(dict)`, `apply()`, `revert()`
  - `PropertyPage(path: tuple[str, ...], body: QWidget, binding: EditBinding | None = None, note: str | None = None)`; attributes `path`, `binding`; `release()`
  - `HostedWidgetPage(path, widgets: list[QWidget], holder: QWidget, binding=None, note=None)`; `release()` gives every widget back to `holder`'s layout
  - `PropertiesWindow(title: str, pages: list[PropertyPage], parent=None)`: `page_paths() -> list[tuple]`, `select_page(path)`, `current_page_path()`, `is_dirty()`, `apply() -> bool`; `_apply_button`
  - `PropertiesWindowManager(parent: QWidget)`: `open(key, factory, page: tuple[str, ...] | None = None) -> PropertiesWindow`, `window(key) -> PropertiesWindow | None`, `close(key)`, `close_all()`
  - `build_emitter_properties_window(marker, model_path: str, on_apply, on_open_platform_library, on_open_flight_control, parent=None) -> PropertiesWindow`
  - `build_map_point_properties_window(marker, on_apply, parent=None) -> PropertiesWindow`
  - `MainWindow._properties_windows: PropertiesWindowManager`, `_apply_marker_fields(marker_id: int, fields: dict)`, `_build_marker_properties_window(marker)`

- [ ] **Step 1: Write the failing test**

Create `verify_properties_window.py`:

```python
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox, QLabel, QLineEdit, QVBoxLayout, QWidget
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.gui.widgets.properties_window import (
    EditBinding, HostedWidgetPage, PropertiesWindow, PropertiesWindowManager, PropertyPage,
)
from fgcore.gui.widgets.object_property_pages import build_emitter_properties_window
from fgcore.mapping.models import MapMarker, MarkerKind

class TextBinding(EditBinding):
    def __init__(self, edit):
        super().__init__()
        self.edit, self.saved, self.applied = edit, edit.text(), 0
        edit.textChanged.connect(lambda _t: self.set_dirty(True))
    def validation_errors(self):
        return {} if self.edit.text() else {"text": "Enter text."}
    def apply(self):
        self.saved, self.applied = self.edit.text(), self.applied + 1
        self.set_dirty(False)
    def revert(self):
        self.edit.setText(self.saved)
        self.set_dirty(False)

edit_a, edit_b = QLineEdit("a"), QLineEdit("b")
binding_a, binding_b = TextBinding(edit_a), TextBinding(edit_b)
holder = QWidget(); QVBoxLayout(holder)
hosted = QLabel("hosted"); holder.layout().addWidget(hosted)
pages = [PropertyPage(("First",), edit_a, binding_a), PropertyPage(("First", "Child"), edit_b, binding_b),
         HostedWidgetPage(("Hosted",), [hosted], holder, note="Changes on this page apply immediately.")]
window = PropertiesWindow("Test Properties", pages)
window.show()
assert window.page_paths() == [("First",), ("First", "Child"), ("Hosted",)]
assert not window._apply_button.isEnabled()
edit_b.setText("bb")
assert window._apply_button.isEnabled() and window.is_dirty()
edit_a.setText("")
assert not window.apply(), "validation error blocks Apply"
assert window.current_page_path() == ("First",), "the page with the error is shown"
edit_a.setText("aa")
assert window.apply() and binding_a.applied == 1 and binding_b.applied == 1
assert not window._apply_button.isEnabled()
edit_b.setText("changed")
window.reject()  # Cancel reverts
assert edit_b.text() == "bb"
app.processEvents()
assert hosted.parent() is holder, "a hosted widget goes back to its holder when the window closes"

# manager: one window per key
manager = PropertiesWindowManager(None)
made = []
def factory():
    w = PropertiesWindow("W", [PropertyPage(("Only",), QLabel("x"))])
    made.append(w)
    return w
w1 = manager.open(("marker", 1), factory)
w2 = manager.open(("marker", 1), factory)
assert w1 is w2 and len(made) == 1
manager.open(("marker", 2), factory)
assert len(made) == 2
manager.close(("marker", 1))
app.processEvents()
assert manager.window(("marker", 1)) is None and manager.window(("marker", 2)) is not None
manager.close_all()
assert manager.window(("marker", 2)) is None

# emitter page tree
def emitter(kind, i):
    return MapMarker(kind=kind, name="E", lat=12.0, lon=77.0, range_km=40.0, mast_height_agl_m=10.0, id=i)
noop = lambda *a: None
static_window = build_emitter_properties_window(emitter(MarkerKind.EMITTER_STATIC, 5), "C:/m.ac", noop, noop, noop)
assert static_window.page_paths() == [("Basic",), ("Radar",), ("Radar", "Mode"), ("Radar", "Antenna"),
                                      ("Radar", "Transmitter"), ("Radar", "Receiver"), ("EOIR",), ("3D Model",)]
air_window = build_emitter_properties_window(emitter(MarkerKind.EMITTER_AIRBORNE, 6), "", noop, noop, noop)
assert ("Route/Pattern",) in air_window.page_paths()

# MainWindow: apply, cache invalidation, rename redirect, delete closes
import fgcore.gui.main_window as mw
main = mw.MainWindow(db_path=DB)
main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
marker_id = [m for m in main._marker_store.load_all() if m.kind.is_emitter][0].id
main._az_el_masks[marker_id] = object()
main._set_scenario_modified(False)
main._on_object_properties_requested(marker_id)
win = main._properties_windows.window(("marker", marker_id))
assert win is not None and win.isVisible()
main._on_object_properties_requested(marker_id)
assert main._properties_windows.window(("marker", marker_id)) is win, "second open raises the same window"
form = win._pages[0].binding._form
form.mast_height_spin.setValue(25.0)
form.range_spin.setValue(75.0)
assert win.apply()
stored = main._marker_by_id(marker_id)
assert (stored.mast_height_agl_m, stored.range_km) == (25.0, 75.0)
assert marker_id not in main._az_el_masks, "the Az-El mask is rebuilt after an edit"
assert main.isWindowModified()
win.select_page(("EOIR",))
main._on_object_rename_requested(marker_id)
assert win.current_page_path() == ("Basic",), "Rename goes to the open window's Basic page"
main._on_object_delete_requested(marker_id)
app.processEvents()
assert main._properties_windows.window(("marker", marker_id)) is None, "deleting the object closes its window"

# map point window (built directly: placing a waypoint through MainWindow also routes FlightGear)
from fgcore.gui.widgets.object_property_pages import build_map_point_properties_window
applied = []
point = MapMarker(kind=MarkerKind.WAYPOINT, name="WP1", lat=13.0, lon=77.5, id=99)
point_window = build_map_point_properties_window(point, lambda i, f: applied.append((i, f)))
assert point_window.page_paths() == [("Basic",)]
point_window.findChild(QLineEdit).setText("WP-Alpha")
assert point_window.apply() and applied == [(99, {"name": "WP-Alpha"})]

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_properties_window.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.properties_window'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/properties_window.py`**

```python
"""The STK-style Properties window (docs/superpowers/specs/2026-12-06-stk-
style-workspace-design.md, section 4): a page tree on the left, the
selected page on the right, OK / Cancel / Apply below (QDialogButtonBox's
Windows order). Apply is enabled only while something is unsaved. The
window is non-modal, so weather or route changes can be made while
flying, and it deletes itself when closed.

Pieces:
- EditBinding: one set of edits that Apply commits together. Pages that
  show parts of the same form share one binding (the emitter Basic, Radar,
  Mode, Antenna, Transmitter, Receiver and EOIR pages all show one
  EmitterForm), so Apply writes that form once. Subclasses implement
  validation_errors, show_errors, apply and revert, and call set_dirty.
- PropertyPage: a page's title, an optional note (for pages whose changes
  take effect at once, such as Fuel & Weather), and its body widget in a
  scroll area. A page without a binding is read-only or applies live.
- HostedWidgetPage: a page that shows one or more existing panels
  MainWindow owns (Fuel & Weather, the Route Manager, the FlightGear
  launcher with the emitter setup controls). The panels must outlive the
  window, so release() hands them back to their holder widget when the
  window closes.
- PropertiesWindowManager: one window per object key. open() raises an
  existing window instead of building a second one; close() is used when
  the object is deleted.

OK = Apply, then close (stays open if a field is invalid). Cancel and
the title-bar X undo the unapplied edits and close. Apply with an invalid
field shows the message under the field and switches to its page."""

from typing import Callable, Hashable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

_ROLE_PAGE_INDEX = Qt.ItemDataRole.UserRole


class EditBinding(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dirty = False

    def is_dirty(self) -> bool:
        return self._dirty

    def set_dirty(self, dirty: bool) -> None:
        if dirty != self._dirty:
            self._dirty = dirty
            self.changed.emit()

    def validation_errors(self) -> dict[str, str]:
        return {}

    def show_errors(self, errors: dict[str, str]) -> None:
        pass

    def apply(self) -> None:
        raise NotImplementedError

    def revert(self) -> None:
        raise NotImplementedError


class PropertyPage(QWidget):
    def __init__(
        self, path: tuple[str, ...], body: QWidget, binding: EditBinding | None = None, note: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.path = path
        self.binding = binding
        title = QLabel(" - ".join(path))
        title.setObjectName("pageTitle")
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        self._scroll.setWidget(body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 8)
        layout.setSpacing(8)
        layout.addWidget(title)
        if note:
            note_label = QLabel(note)
            note_label.setObjectName("liveNote")
            note_label.setWordWrap(True)
            layout.addWidget(note_label)
        layout.addWidget(self._scroll, stretch=1)

    def release(self) -> None:
        """Called once when the window closes. Plain pages own their body,
        which closes with them."""


class HostedWidgetPage(PropertyPage):
    def __init__(
        self, path: tuple[str, ...], widgets: list[QWidget], holder: QWidget, binding: EditBinding | None = None,
        note: str | None = None, parent=None,
    ):
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(16)
        for widget in widgets:
            body_layout.addWidget(widget)
            # Reparenting hides a widget (QWidget.setParent), so show it
            # again inside this page.
            widget.show()
        body_layout.addStretch(1)
        super().__init__(path, body, binding, note, parent)
        self._hosted = list(widgets)
        self._holder = holder

    def release(self) -> None:
        """Moves the panels back into the hidden holder (addWidget
        reparents them), so deleting the window doesn't delete them."""
        for widget in self._hosted:
            self._holder.layout().addWidget(widget)
        self._hosted = []


class PropertiesWindow(QDialog):
    def __init__(self, title: str, pages: list[PropertyPage], parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(780, 540)
        self._pages = pages
        self._released = False
        self._bindings: list[EditBinding] = []
        for page in pages:
            if page.binding is not None and page.binding not in self._bindings:
                self._bindings.append(page.binding)

        self._tree = QTreeWidget()
        self._tree.setObjectName("propertiesPageTree")
        self._tree.setHeaderHidden(True)
        self._tree.setFixedWidth(190)
        self._stack = QStackedWidget()
        self._items_by_path: dict[tuple[str, ...], QTreeWidgetItem] = {}
        for index, page in enumerate(pages):
            item = QTreeWidgetItem([page.path[-1]])
            item.setData(0, _ROLE_PAGE_INDEX, index)
            parent_item = self._items_by_path.get(page.path[:-1])
            if parent_item is None:
                self._tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            self._items_by_path[page.path] = item
            self._stack.addWidget(page)
        self._tree.expandAll()
        self._tree.currentItemChanged.connect(self._on_page_item_changed)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        self._apply_button = buttons.button(QDialogButtonBox.Apply)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._apply_button.clicked.connect(self.apply)

        body = QHBoxLayout()
        body.setSpacing(8)
        body.addWidget(self._tree)
        body.addWidget(self._stack, stretch=1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addLayout(body, stretch=1)
        layout.addWidget(buttons)

        for binding in self._bindings:
            binding.changed.connect(self._update_apply_button)
        if pages:
            self._tree.setCurrentItem(self._items_by_path[pages[0].path])
        self._update_apply_button()

    def page_paths(self) -> list[tuple[str, ...]]:
        return [page.path for page in self._pages]

    def select_page(self, path: tuple[str, ...]) -> None:
        item = self._items_by_path.get(tuple(path))
        if item is not None:
            self._tree.setCurrentItem(item)

    def current_page_path(self) -> tuple[str, ...] | None:
        page = self._stack.currentWidget()
        return page.path if page is not None else None

    def _on_page_item_changed(self, current, _previous) -> None:
        if current is not None:
            self._stack.setCurrentIndex(current.data(0, _ROLE_PAGE_INDEX))

    def is_dirty(self) -> bool:
        return any(binding.is_dirty() for binding in self._bindings)

    def _update_apply_button(self) -> None:
        self._apply_button.setEnabled(self.is_dirty())

    def apply(self) -> bool:
        """Validates every binding (showing each message under its field),
        and commits the changed ones only if all are valid. Returns False,
        showing the first page with a problem, otherwise True."""
        first_invalid = None
        for binding in self._bindings:
            errors = binding.validation_errors()
            binding.show_errors(errors)
            if errors and first_invalid is None:
                first_invalid = binding
        if first_invalid is not None:
            page = next(p for p in self._pages if p.binding is first_invalid)
            self.select_page(page.path)
            return False
        for binding in self._bindings:
            if binding.is_dirty():
                binding.apply()
        self._update_apply_button()
        return True

    def accept(self) -> None:
        if self.apply():
            super().accept()

    def reject(self) -> None:
        for binding in self._bindings:
            if binding.is_dirty():
                binding.revert()
        super().reject()

    def done(self, result: int) -> None:
        """Every way the window closes ends here (OK, Cancel, X, and
        PropertiesWindowManager.close), so hosted panels are handed back
        before Qt deletes the window."""
        if not self._released:
            self._released = True
            for page in self._pages:
                page.release()
        super().done(result)


class PropertiesWindowManager(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._windows: dict[Hashable, PropertiesWindow] = {}

    def open(
        self, key: Hashable, factory: Callable[[], PropertiesWindow], page: tuple[str, ...] | None = None,
    ) -> PropertiesWindow:
        """Shows key's window, building it with factory() the first time;
        a second open() just brings the existing window to the front. page
        selects a page (e.g. ("FlightGear",))."""
        window = self._windows.get(key)
        if window is None:
            window = factory()
            self._windows[key] = window
            window.finished.connect(lambda _result, k=key, w=window: self._forget(k, w))
        if page is not None:
            window.select_page(page)
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _forget(self, key: Hashable, window: PropertiesWindow) -> None:
        if self._windows.get(key) is window:
            del self._windows[key]

    def window(self, key: Hashable) -> PropertiesWindow | None:
        return self._windows.get(key)

    def close(self, key: Hashable) -> None:
        """Closes key's window without applying (the object was deleted or
        the scenario closed)."""
        window = self._windows.get(key)
        if window is not None:
            window.reject()

    def close_all(self) -> None:
        for key in list(self._windows):
            self.close(key)
```

- [ ] **Step 4: Create `fgcore/gui/widgets/object_property_pages.py`**

```python
"""Properties windows for scenario objects (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 4):

- Emitters (Aircraft, Facility, Ship, Marine craft), in STK's radar page
  structure: Basic, Radar (Mode, Antenna, Transmitter, Receiver), EOIR,
  Route/Pattern (airborne only), 3D Model. All but the last two are
  groups of one EmitterForm, committed together by one EmitterBinding.
  Route/Pattern opens the aircraft's live flight-control dialog (routes
  and patterns act immediately, so there is nothing to Apply). 3D Model
  shows the model its kind uses, read-only, with a button to the Platform
  Library where it is changed.
- Map points (waypoint, destination, airport): one Basic page with the
  name editable and the position read-only (ruling 19 of the workspace
  plan: a waypoint is also in FlightGear's route, so it isn't moved from
  here).

on_apply(marker_id, fields) is MainWindow._apply_marker_fields; fields are
MarkerStore.update_fields keyword arguments."""

from dataclasses import replace
from typing import Callable

from PySide6.QtWidgets import QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from fgcore.gui.widgets.emitter_form import EmitterForm
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
from fgcore.mapping.models import MapMarker, MarkerKind

ApplyFields = Callable[[int, dict], None]


class EmitterBinding(EditBinding):
    """Commits an EmitterForm to one marker. Keeps the last applied values
    so Cancel can put them back."""

    def __init__(self, form: EmitterForm, marker: MapMarker, on_apply: ApplyFields, parent=None):
        super().__init__(parent)
        self._form = form
        self._marker = marker
        self._on_apply = on_apply
        form.set_from_marker(marker)
        form.changed.connect(lambda: self.set_dirty(True))

    def validation_errors(self) -> dict[str, str]:
        return self._form.validation_errors()

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        fields = self._form.marker_fields()
        self._on_apply(self._marker.id, fields)
        self._marker = replace(self._marker, **fields)
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_from_marker(self._marker)
        self._form.show_errors({})
        self.set_dirty(False)


def _button_page_body(text: str, button_text: str, on_click: Callable[[], None]) -> QWidget:
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    label = QLabel(text)
    label.setWordWrap(True)
    button = QPushButton(button_text)
    button.clicked.connect(on_click)
    layout.addWidget(label)
    layout.addWidget(button)
    layout.addStretch(1)
    return body


def build_emitter_properties_window(
    marker: MapMarker, model_path: str, on_apply: ApplyFields,
    on_open_platform_library: Callable[[], None], on_open_flight_control: Callable[[int], None], parent=None,
) -> PropertiesWindow:
    form = EmitterForm(marker.kind, show_position=True)
    binding = EmitterBinding(form, marker, on_apply)
    pages = [
        PropertyPage(("Basic",), form.group("basic"), binding),
        PropertyPage(("Radar",), form.group("radar"), binding),
        PropertyPage(("Radar", "Mode"), form.group("mode"), binding),
        PropertyPage(("Radar", "Antenna"), form.group("antenna"), binding),
        PropertyPage(("Radar", "Transmitter"), form.group("transmitter"), binding),
        PropertyPage(("Radar", "Receiver"), form.group("receiver"), binding),
        PropertyPage(("EOIR",), form.group("eoir"), binding),
    ]
    if marker.kind is MarkerKind.EMITTER_AIRBORNE:
        pages.append(PropertyPage(
            ("Route/Pattern",),
            _button_page_body(
                "This aircraft's route, pattern, speed and altitude are set in its flight-control window.",
                "Open Flight Control...", lambda: on_open_flight_control(marker.id),
            ),
            note="Route and pattern commands take effect immediately.",
        ))
    model_text = model_path or "(none - this kind is shown on the map only)"
    pages.append(PropertyPage(
        ("3D Model",),
        _button_page_body(
            f"FlightGear model for every {marker.kind.display_name}:\n{model_text}\n\n"
            "Models are assigned per kind in the Platform Library.",
            "Open Platform Library...", on_open_platform_library,
        ),
    ))
    window = PropertiesWindow(f"{marker.name} - {marker.kind.display_name} Properties", pages, parent)
    binding.setParent(window)
    form.setParent(window)
    return window


class _MapPointBinding(EditBinding):
    def __init__(self, name_edit: QLineEdit, error_label: QLabel, marker: MapMarker, on_apply: ApplyFields,
                 parent=None):
        super().__init__(parent)
        self._name_edit = name_edit
        self._error_label = error_label
        self._marker = marker
        self._on_apply = on_apply
        name_edit.textChanged.connect(lambda _text: self.set_dirty(True))

    def validation_errors(self) -> dict[str, str]:
        return {"name": "Enter a name."} if not self._name_edit.text().strip() else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self._name_edit, self._error_label, errors.get("name"))

    def apply(self) -> None:
        name = self._name_edit.text().strip()
        self._on_apply(self._marker.id, {"name": name})
        self._marker = replace(self._marker, name=name)
        self.set_dirty(False)

    def revert(self) -> None:
        self._name_edit.setText(self._marker.name)
        self.show_errors({})
        self.set_dirty(False)


def build_map_point_properties_window(marker: MapMarker, on_apply: ApplyFields, parent=None) -> PropertiesWindow:
    body = QWidget()
    form = QFormLayout(body)
    form.setContentsMargins(0, 0, 0, 0)
    form.setSpacing(8)
    name_edit = QLineEdit(marker.name)
    error_label = make_error_label()
    form.addRow("Name:", name_edit)
    form.addRow("", error_label)
    form.addRow("Latitude:", QLabel(f"{marker.lat:.6f}"))
    form.addRow("Longitude:", QLabel(f"{marker.lon:.6f}"))
    binding = _MapPointBinding(name_edit, error_label, marker, on_apply)
    window = PropertiesWindow(
        f"{marker.name} - {marker.kind.display_name} Properties",
        [PropertyPage(("Basic",), body, binding)], parent,
    )
    binding.setParent(window)
    return window
```

- [ ] **Step 5: Wire Properties into `MainWindow`**

In `fgcore/gui/main_window.py`:

1. Imports: `from fgcore.gui.widgets.properties_window import PropertiesWindowManager` and `from fgcore.gui.widgets.object_property_pages import build_emitter_properties_window, build_map_point_properties_window`.
2. In `__init__`, next to `_selected_object_id`: `self._properties_windows = PropertiesWindowManager(self)` with the comment `# One non-modal Properties window per object (spec section 4), keyed ("marker", id), "scenario" or "sut".`
3. Replace the body of `_on_object_properties_requested` (Task 10 left a placeholder):

```python
    def _on_object_properties_requested(self, object_id: int | None) -> None:
        """Properties... / double-click / Edit > Properties. Markers open
        their own window here; the scenario, SUT and SUT route rows are
        handled by Task 12b's Scenario and SUT windows."""
        if object_id is None or object_id < 1:
            return
        marker = self._marker_by_id(object_id)
        if marker is not None:
            self._properties_windows.open(("marker", object_id), lambda: self._build_marker_properties_window(marker))
```

4. Add:

```python
    def _build_marker_properties_window(self, marker: MapMarker):
        if not marker.kind.is_emitter:
            return build_map_point_properties_window(marker, self._apply_marker_fields, self)
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            model_path = self._settings_store.get_emitter_model_path()
        else:
            model_path = self._platform_profile_store.get(marker.kind).model_path
        return build_emitter_properties_window(
            marker, model_path, self._apply_marker_fields, self._on_platform_library_requested,
            self._emitters_panel.open_control_dialog_for_marker, self,
        )

    def _apply_marker_fields(self, marker_id: int, fields: dict) -> None:
        """Properties window Apply for one marker: stores the fields, drops
        the emitter's cached Az-El mask (its position or mast height may
        have changed, and _get_az_el_mask would otherwise keep the old one),
        moves its FlightGear placed object if it moved or turned, and
        refreshes the map, Object Browser and detection inputs."""
        old = self._marker_by_id(marker_id)
        if old is None:
            return
        self._marker_store.update_fields(marker_id, **fields)
        self._az_el_masks.pop(marker_id, None)
        updated = self._marker_by_id(marker_id)
        if (updated.lat, updated.lon, updated.facing_deg) != (old.lat, old.lon, old.facing_deg):
            self._push_placed_object(updated)
        self._refresh_markers()
        self._set_scenario_modified(True)
```

5. At the top of `_on_object_rename_requested` (after its `object_id` guard), add ruling 20:

```python
        open_window = self._properties_windows.window(("marker", object_id))
        if open_window is not None:
            open_window.select_page(("Basic",))
            open_window.raise_()
            open_window.activateWindow()
            return
```

6. At the end of `_on_marker_remove_requested`, add `self._properties_windows.close(("marker", marker_id))`.
7. In `close_scenario` (Task 8), before `self._clear_scenario_objects()`, add `self._properties_windows.close_all()`. In `closeEvent`, after the save prompt, also call `self._properties_windows.close_all()`.
8. Replace `_get_az_el_mask`'s docstring with: `"""One mask per marker id, built on first use and cached. _apply_marker_fields drops a marker's entry when the Properties window changes it, since its position or mast height may differ; marker ids are never reused (SQLite AUTOINCREMENT), so no other invalidation is needed."""`

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_properties_window.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the verify script and commit**

```bash
rm verify_properties_window.py
git add fgcore/gui/widgets/properties_window.py fgcore/gui/widgets/object_property_pages.py fgcore/gui/main_window.py
git commit -m "feat(ui): non-modal STK-style Properties windows; emitter pages (Basic, Radar Mode/Antenna/Transmitter/Receiver, EOIR, Route/Pattern, 3D Model) and map-point page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12b: Scenario and SUT Properties (Environment, Platform Library, FlightGear, Signature, Route pages)

Spec section 4:
- **Scenario** Properties: Basic (name, description, time period), Environment (today's Fuel & Weather panel), Platform Library (today's dialog contents), FlightGear (aircraft, FG_HOME, Install Emitter Control Script).
- **SUT** Properties: Basic (aircraft, start position), Signature (SUT platform, RCS, radar and EOIR selectors), Route (the Route Manager).

Every form exists once:
- Basic pages reuse Task 7's `ScenarioBasicForm` and `StartPositionForm`.
- The Platform Library dialog becomes `PlatformLibraryForm`. The dialog is deleted, and Tools › Platform Library and every other entry point open the Scenario window's Platform Library page.
- The four SUT signature combos move out of `FlightGearLauncherPanel` into a new `SutSignatureForm`.
- Environment, Route and FlightGear host the existing panels (`HostedWidgetPage`). Their changes act immediately, as they do today, so those pages carry a note and have nothing to Apply.

Ruling for this task (add it to the ledger):
- **Ruling 22 (no stale overwrites):** the Scenario and SUT windows both edit `MainWindow._scenario_info`. Each binding builds its result from the **current** `_scenario_info` at Apply time (`form.apply_to(get_info())`) and changes only its own fields, so applying one window never undoes the other.

**Files:**
- Create: `fgcore/gui/widgets/sut_signature_form.py`
- Create: `fgcore/gui/widgets/scenario_property_pages.py`
- Rename: `fgcore/gui/widgets/platform_library_dialog.py` → `fgcore/gui/widgets/platform_library_form.py` (`git mv`, then rewrite)
- Modify: `fgcore/gui/widgets/flightgear_launcher_panel.py` (remove the SUT signature combos; two-row layout)
- Modify: `fgcore/gui/main_window.py`
- Test: `verify_scenario_sut_properties.py`

**Interfaces:**
- Consumes: `ScenarioBasicForm`, `StartPositionForm`, `airport_choices` (Task 7); `validate_scenario_info`, `ScenarioInfo` (Task 4); `EditBinding`, `PropertyPage`, `HostedWidgetPage`, `PropertiesWindow`, `PropertiesWindowManager` (Task 12a); `SCENARIO_OBJECT_ID`, `SUT_OBJECT_ID`, `SUT_ROUTE_OBJECT_ID`, `_on_object_properties_requested` (Tasks 10, 12a); `_hosted_widget_holder`, `self._menus` (Task 9); `EmittersPanel.setup_widget()` (Task 9); `_note_sut_aircraft`, `_set_scenario_modified` (Task 8).
- Produces:
  - `SutSignatureForm(QWidget)`: signals `sut_rcs_preset_changed(str)`, `sut_radar_preset_changed(str)`, `sut_eoir_signature_changed(str)`; `set_sut_rcs_preset(str)`, `set_sut_radar_preset(str)`, `set_sut_eoir_signature(str)`; `sut_platform() -> str`; attributes `platform_combo`, `rcs_combo`, `radar_combo`, `eoir_combo`
  - `PlatformLibraryForm(profiles: list[PlatformProfile], parent=None)` (`QWidget`): signal `changed`; `profiles()`, `set_profiles(profiles)`, `validation_errors() -> list[str]`, `show_errors(errors: list[str])`
  - `build_scenario_properties_window(get_info, on_apply_info, profiles, on_apply_profiles, environment_widget, flightgear_widgets, holder, parent=None) -> PropertiesWindow`
  - `build_sut_properties_window(get_info, on_apply_info, aircraft_ids, airports, signature_widget, route_widget, holder, parent=None) -> PropertiesWindow`
  - `MainWindow.open_scenario_properties(page: tuple[str, ...] | None = None)`, `open_sut_properties(page=None)`, `_apply_scenario_info(info: ScenarioInfo)`, `_apply_platform_profiles(profiles)`, `_sut_signature_form`
  - `FlightGearLauncherPanel` no longer has the `sut_*` signals, setters or combos.

- [ ] **Step 1: Write the failing test**

Create `verify_scenario_sut_properties.py`:

```python
import os, sys, tempfile
from datetime import datetime, timedelta, timezone
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.gui.widgets.sut_signature_form import SutSignatureForm
from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel
from fgcore.gui.widgets.object_browser_panel import SCENARIO_OBJECT_ID, SUT_OBJECT_ID, SUT_ROUTE_OBJECT_ID
from fgcore.los.sut_platform_presets import SUT_PLATFORM_PRESETS
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition
import importlib.util

# signature form: a platform sets all three; a hand change shows Custom
form = SutSignatureForm()
emitted = []
form.sut_rcs_preset_changed.connect(emitted.append)
platform_name, preset = next(iter(SUT_PLATFORM_PRESETS.items()))
form.platform_combo.setCurrentText(platform_name)
assert form.rcs_combo.currentText() == preset.rcs_preset_id and emitted
assert form.sut_platform() == platform_name
other_eoir = [form.eoir_combo.itemText(i) for i in range(form.eoir_combo.count())
              if form.eoir_combo.itemText(i) != preset.eoir_signature_preset_id][0]
form.eoir_combo.setCurrentText(other_eoir)
assert form.sut_platform() == "Custom"
assert not hasattr(FlightGearLauncherPanel(), "_sut_rcs_combo")
assert importlib.util.find_spec("fgcore.gui.widgets.platform_library_dialog") is None

import fgcore.gui.main_window as mw
main = mw.MainWindow(db_path=DB)
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="Alpha", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p", start_position=StartPosition(mode="runway", airport_icao="VOBL",
                                                                        lat=13.1979, lon=77.7063))
assert main.start_new_scenario(info)

# Scenario window
main._on_object_properties_requested(SCENARIO_OBJECT_ID)
scenario_window = main._properties_windows.window("scenario")
assert scenario_window.page_paths() == [("Basic",), ("Environment",), ("Platform Library",), ("FlightGear",)]
assert main._environment_panel.parent() is not main._hosted_widget_holder
# SUT window, opened from the SUT route row at the Route page
main._on_object_properties_requested(SUT_ROUTE_OBJECT_ID)
sut_window = main._properties_windows.window("sut")
assert sut_window.page_paths() == [("Basic",), ("Signature",), ("Route",)]
assert sut_window.current_page_path() == ("Route",)
main._on_object_properties_requested(SUT_OBJECT_ID)
assert main._properties_windows.window("sut") is sut_window

# apply SUT Basic, then Scenario Basic: neither undoes the other (ruling 22)
sut_basic = sut_window._pages[0].binding._form
sut_basic.airborne_radio.setChecked(True)
sut_basic.lat_spin.setValue(12.9)
sut_basic.lon_spin.setValue(77.6)
sut_basic.altitude_spin.setValue(4500.0)
assert sut_window.apply()
assert main._scenario_info.start_position.mode == "airborne"
assert main._scenario_info.start_position.altitude_ft == 4500.0
scenario_basic = scenario_window._pages[0].binding._form
scenario_basic.name_edit.setText("Alpha Two")
assert scenario_window.apply()
assert main._scenario_info.name == "Alpha Two"
assert main._scenario_info.start_position.mode == "airborne", "Scenario Apply kept the SUT start"
assert "Alpha Two" in main.windowTitle() and main.isWindowModified()

# Basic validation: stop before start blocks Apply
scenario_basic.stop_edit.setDateTime(scenario_basic.start_edit.dateTime().addSecs(-60))
assert not scenario_window.apply()
scenario_window.reject()
app.processEvents()
assert main._environment_panel.parent() is main._hosted_widget_holder, "panels go back to the holder"
assert main._scenario_info.stop_utc == start + timedelta(hours=2)

# Platform Library page: Tools > Platform Library opens it; Apply saves the profile
main._on_platform_library_requested()
scenario_window = main._properties_windows.window("scenario")
assert scenario_window.current_page_path() == ("Platform Library",)
library = scenario_window._pages[2].binding._form
combo = library._rows[MarkerKind.EMITTER_STATIC]["radar_combo"]
combo.setCurrentIndex(combo.findData("Long-range search radar"))
assert scenario_window.apply()
assert main._platform_profile_store.get(MarkerKind.EMITTER_STATIC).radar_preset_id == "Long-range search radar"
library._rows[MarkerKind.EMITTER_SHIP]["model_edit"].setText(os.path.join(TMP, "missing.ac"))
assert not scenario_window.apply(), "a missing .ac model blocks Apply"
assert library._error_label.isVisible()
scenario_window.reject()
sut_window.reject()
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_scenario_sut_properties.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.sut_signature_form'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/sut_signature_form.py`**

Move the four SUT signature combos and their logic out of `FlightGearLauncherPanel` into this widget. `set_sut_rcs_preset`, `set_sut_radar_preset`, `set_sut_eoir_signature`, `_on_sut_platform_selected` and `_sync_sut_platform_combo` move **unchanged**, except that the attributes are renamed `_sut_platform_combo` → `platform_combo`, `_sut_rcs_combo` → `rcs_combo`, `_sut_radar_combo` → `radar_combo` and `_sut_eoir_combo` → `eoir_combo`. The tooltips say "Emitters dock" instead of "Emitters tab".

```python
"""SutSignatureForm - the SUT's signature (docs/superpowers/specs/2026-12-
06-stk-style-workspace-design.md, section 4, SUT Properties > Signature):
its radar cross-section profile (how strongly it reflects radar, used by
Detection %), its transmit radar profile (what its own radar emits, used
by Emitter RWR), its IR/visual signature (used by EOIR %), and a SUT
platform picker that sets all three together
(fgcore/los/sut_platform_presets.py).

Moved out of FlightGearLauncherPanel so the form exists once. It doesn't
persist anything itself: MainWindow connects the three *_changed signals
to AppSettingsStore and restores the saved values with the set_* methods.
Changes apply immediately (detection reads the saved values every tick).
Whenever one of the three changes - by hand, by a platform, or by
MainWindow restoring settings - the platform combo re-syncs to the
matching platform name, or "Custom" when no platform matches."""

import logging

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QWidget

from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS
from fgcore.los.sut_platform_presets import SUT_PLATFORM_PRESETS, match_sut_platform

_logger = logging.getLogger(__name__)
SUT_PLATFORM_CUSTOM = "Custom"


class SutSignatureForm(QWidget):
    sut_rcs_preset_changed = Signal(str)
    sut_radar_preset_changed = Signal(str)
    sut_eoir_signature_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rcs_combo = QComboBox()
        self.rcs_combo.addItems(list(RCS_PRESETS))
        self.rcs_combo.setToolTip(
            "The SUT's radar cross-section preset, used by the Emitters dock's Detection % column to model how "
            "detectable this aircraft is."
        )
        self.rcs_combo.currentTextChanged.connect(self.sut_rcs_preset_changed)
        self.radar_combo = QComboBox()
        self.radar_combo.addItems(list(RADAR_PRESETS))
        self.radar_combo.setToolTip(
            "The SUT's own transmit radar preset, used by the Emitters dock's Emitter RWR column to model how far "
            "an emitter's antenna array can passively detect this aircraft's transmission."
        )
        self.radar_combo.currentTextChanged.connect(self.sut_radar_preset_changed)
        self.eoir_combo = QComboBox()
        self.eoir_combo.addItems(list(EOIR_SIGNATURE_PRESETS))
        self.eoir_combo.setToolTip(
            "The SUT's IR/visual signature preset, used by the Emitters dock's EOIR % column to model how "
            "detectable this aircraft is to an EOIR sensor."
        )
        self.eoir_combo.currentTextChanged.connect(self.sut_eoir_signature_changed)

        self._applying_sut_platform = False
        self.platform_combo = QComboBox()
        self.platform_combo.addItem(SUT_PLATFORM_CUSTOM)
        self.platform_combo.addItems(list(SUT_PLATFORM_PRESETS))
        self.platform_combo.setToolTip(
            "Sets the Radar profile, Transmit profile and IR/Visual signature together. "
            "'Custom' = those three were chosen individually."
        )
        self.platform_combo.currentTextChanged.connect(self._on_sut_platform_selected)
        for combo in (self.rcs_combo, self.radar_combo, self.eoir_combo):
            combo.currentTextChanged.connect(self._sync_sut_platform_combo)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("SUT platform:", self.platform_combo)
        form.addRow("Radar profile (RCS):", self.rcs_combo)
        form.addRow("Transmit profile:", self.radar_combo)
        form.addRow("IR/Visual signature:", self.eoir_combo)
        self._sync_sut_platform_combo()

    def sut_platform(self) -> str:
        return self.platform_combo.currentText()

    # set_sut_rcs_preset, set_sut_radar_preset, set_sut_eoir_signature,
    # _on_sut_platform_selected and _sync_sut_platform_combo: moved here
    # unchanged from FlightGearLauncherPanel (attribute renames above;
    # _SUT_PLATFORM_CUSTOM becomes SUT_PLATFORM_CUSTOM).
```

Write the five moved methods out in full in this file. Do not leave the comment above in the code: it only tells you what to paste.

- [ ] **Step 4: Trim `FlightGearLauncherPanel`**

In `fgcore/gui/widgets/flightgear_launcher_panel.py`:
- Delete the `sut_rcs_preset_changed`, `sut_radar_preset_changed` and `sut_eoir_signature_changed` signals, the four combos, `_applying_sut_platform`, the five methods moved in Step 3, `_SUT_PLATFORM_CUSTOM`, the now-unused preset imports and `_logger` if nothing else uses it, and the `self._sync_sut_platform_combo()` call at the end of `__init__`.
- Replace the single long `action_row` with two rows, because the panel now lives on a Properties page instead of a full-width tab:

```python
        aircraft_row = QHBoxLayout()
        aircraft_row.setSpacing(8)
        aircraft_row.addWidget(QLabel("Airport (ICAO):"))
        aircraft_row.addWidget(self._airport_edit)
        aircraft_row.addWidget(QLabel("Aircraft:"))
        aircraft_row.addWidget(self._aircraft_combo, stretch=1)
        aircraft_row.addWidget(refresh_aircraft_btn)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addWidget(self._auto_start_engine_checkbox)
        action_row.addStretch(1)
        action_row.addWidget(QLabel("Status:"))
        action_row.addWidget(self._status_label)
        action_row.addWidget(self._launch_button)
        action_row.addWidget(self._stop_button)
```

  and add `aircraft_row` before `action_row` in the panel layout.
- Update the module docstring's first line: the panel is shown on Scenario Properties > FlightGear (not "above the map on the Flight tab"), and the SUT signature now lives in `SutSignatureForm`.

- [ ] **Step 5: Turn the Platform Library dialog into a form**

Run `git mv fgcore/gui/widgets/platform_library_dialog.py fgcore/gui/widgets/platform_library_form.py`, then in the moved file:
- Rename `class PlatformLibraryDialog(QDialog)` to `class PlatformLibraryForm(QWidget)` and add `changed = Signal()`.
- In `__init__`, call `super().__init__(parent)` without `setWindowTitle`; connect every `model_edit.textChanged`, `radar_combo.currentIndexChanged` and `eoir_combo.currentIndexChanged` to `self.changed`; delete the `QDialogButtonBox`; add an error label at the top of the layout:

```python
        self._error_label = QLabel()
        self._error_label.setObjectName("fieldError")
        self._error_label.setWordWrap(True)
        self._error_label.setVisible(False)
```

  The layout becomes `layout.addWidget(self._error_label)`, `layout.addLayout(grid)`, `layout.addWidget(note)`, `layout.addStretch(1)`. The note's text changes from "'Install Emitter Control Script'" to "'Install Emitter Control Script' (Scenario Properties > FlightGear)". Airborne's model cell text changes to "Set by 'Emitter model' on the FlightGear page".
- Delete `accept()`. Keep `profiles()` and `validation_errors()` as they are. Add:

```python
    def set_profiles(self, profiles: list[PlatformProfile]) -> None:
        """Shows these profiles again (Cancel). Same kinds, same order as
        the constructor's list."""
        for profile in profiles:
            row = self._rows[profile.kind]
            if "model_edit" in row:
                row["model_edit"].setText(profile.model_path)
            row["model_path"] = profile.model_path
            for combo, preset_id in ((row["radar_combo"], profile.radar_preset_id),
                                     (row["eoir_combo"], profile.eoir_preset_id)):
                index = combo.findData(preset_id) if preset_id is not None else 0
                combo.setCurrentIndex(index if index >= 0 else 0)

    def show_errors(self, errors: list[str]) -> None:
        """The validation messages above the grid (empty list hides them)."""
        self._error_label.setText("Fix these before applying:\n" + "\n".join(errors) if errors else "")
        self._error_label.setVisible(bool(errors))
```

- Rewrite the module docstring's first paragraph to say this is the Platform Library page of Scenario Properties, and that `MainWindow._apply_platform_profiles` saves `profiles()` on Apply, which `validation_errors()` blocks while a chosen .ac is missing or invalid.
- Remove the now-unused `QDialog`, `QDialogButtonBox` and `QMessageBox` imports; add `Signal` (`PySide6.QtCore`).

- [ ] **Step 6: Create `fgcore/gui/widgets/scenario_property_pages.py`**

```python
"""Scenario and SUT Properties windows (docs/superpowers/specs/2026-12-06-
stk-style-workspace-design.md, section 4).

Scenario: Basic (ScenarioBasicForm without the folder row), Environment
(the Fuel & Weather panel, live), Platform Library (PlatformLibraryForm),
FlightGear (the FlightGear launcher panel and the emitter setup controls,
live). SUT: Basic (StartPositionForm: aircraft and start position),
Signature (SutSignatureForm, live), Route (the Route Manager, live).

Live pages host panels MainWindow owns (HostedWidgetPage) whose changes
already take effect immediately; they have nothing to Apply. The two Basic
bindings build their result from the scenario as it is at Apply time
(get_info()) and change only their own fields, so the Scenario and SUT
windows never undo each other's changes (ruling 22 of the workspace
plan). A changed start position or start time is used the next time the
scenario starts or is reset to its start; it doesn't move the aircraft
now."""

from typing import Callable

from PySide6.QtWidgets import QWidget

from fgcore.gui.widgets.platform_library_form import PlatformLibraryForm
from fgcore.gui.widgets.properties_window import EditBinding, HostedWidgetPage, PropertiesWindow, PropertyPage
from fgcore.gui.widgets.scenario_forms import AirportChoice, ScenarioBasicForm, StartPositionForm
from fgcore.mapping.scenario_info import ScenarioInfo, validate_scenario_info
from fgcore.platform_models.platform_profiles import PlatformProfile

GetInfo = Callable[[], ScenarioInfo]
ApplyInfo = Callable[[ScenarioInfo], None]

_BASIC_ERROR_KEYS = ("name", "stop_utc")
_START_ERROR_KEYS = ("airport", "start_point", "altitude_ft", "speed_kt", "heading_deg")
_LIVE_NOTE = "Changes on this page take effect immediately."


class _InfoFormBinding(EditBinding):
    """Applies one of the two scenario forms (both have set_values,
    apply_to, show_errors and changed) to the current ScenarioInfo."""

    def __init__(self, form, error_keys: tuple[str, ...], get_info: GetInfo, on_apply: ApplyInfo, parent=None):
        super().__init__(parent)
        self._form = form
        self._error_keys = error_keys
        self._get_info = get_info
        self._on_apply = on_apply
        form.set_values(get_info())
        form.changed.connect(lambda: self.set_dirty(True))

    def validation_errors(self) -> dict[str, str]:
        errors = validate_scenario_info(self._form.apply_to(self._get_info()))
        return {key: message for key, message in errors.items() if key in self._error_keys}

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        self._on_apply(self._form.apply_to(self._get_info()))
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_values(self._get_info())
        self._form.show_errors({})
        self.set_dirty(False)


class _PlatformLibraryBinding(EditBinding):
    def __init__(self, form: PlatformLibraryForm, profiles: list[PlatformProfile],
                 on_apply: Callable[[list[PlatformProfile]], None], parent=None):
        super().__init__(parent)
        self._form = form
        self._saved = profiles
        self._on_apply = on_apply
        form.changed.connect(lambda: self.set_dirty(True))

    def validation_errors(self) -> dict[str, str]:
        errors = self._form.validation_errors()
        return {"models": "\n".join(errors)} if errors else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors["models"].split("\n") if errors else [])

    def apply(self) -> None:
        self._saved = self._form.profiles()
        self._on_apply(self._saved)
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_profiles(self._saved)
        self._form.show_errors([])
        self.set_dirty(False)


def build_scenario_properties_window(
    get_info: GetInfo, on_apply_info: ApplyInfo, profiles: list[PlatformProfile],
    on_apply_profiles: Callable[[list[PlatformProfile]], None], environment_widget: QWidget,
    flightgear_widgets: list[QWidget], holder: QWidget, parent=None,
) -> PropertiesWindow:
    basic_form = ScenarioBasicForm(show_folder=False)
    basic = _InfoFormBinding(basic_form, _BASIC_ERROR_KEYS, get_info, on_apply_info)
    library_form = PlatformLibraryForm(profiles)
    library = _PlatformLibraryBinding(library_form, profiles, on_apply_profiles)
    window = PropertiesWindow(f"{get_info().name} - Scenario Properties", [
        PropertyPage(("Basic",), basic_form, basic),
        HostedWidgetPage(("Environment",), [environment_widget], holder, note=_LIVE_NOTE),
        PropertyPage(("Platform Library",), library_form, library),
        HostedWidgetPage(("FlightGear",), flightgear_widgets, holder, note=_LIVE_NOTE),
    ], parent)
    basic.setParent(window)
    library.setParent(window)
    return window


def build_sut_properties_window(
    get_info: GetInfo, on_apply_info: ApplyInfo, aircraft_ids: list[str], airports: list[AirportChoice],
    signature_widget: QWidget, route_widget: QWidget, holder: QWidget, parent=None,
) -> PropertiesWindow:
    start_form = StartPositionForm(aircraft_ids, airports)
    start = _InfoFormBinding(start_form, _START_ERROR_KEYS, get_info, on_apply_info)
    window = PropertiesWindow("SUT Properties", [
        PropertyPage(
            ("Basic",), start_form, start,
            note="The start position is used when the scenario starts or is reset to its start.",
        ),
        HostedWidgetPage(("Signature",), [signature_widget], holder, note=_LIVE_NOTE),
        HostedWidgetPage(("Route",), [route_widget], holder, note=_LIVE_NOTE),
    ], parent)
    start.setParent(window)
    return window
```

- [ ] **Step 7: Wire the Scenario and SUT windows into `MainWindow`**

In `fgcore/gui/main_window.py`:

1. Imports: `SutSignatureForm`, `PlatformLibraryForm` (only if still referenced), `build_scenario_properties_window`, `build_sut_properties_window`. Remove the `PlatformLibraryDialog` import.
2. Create `self._sut_signature_form = SutSignatureForm()` next to the other panels. Replace the three `self._flightgear_launcher_panel.sut_*_changed.connect(...)` lines with the same connections on `self._sut_signature_form`, and in `_refresh_available_aircraft` replace the three `self._flightgear_launcher_panel.set_sut_*` calls with `self._sut_signature_form.set_sut_*`.
3. In `_build_workspace` (Task 9), the hidden holder also parks the signature form and the emitter setup controls:

```python
        for panel in (self._environment_panel, self._route_manager_panel, self._flightgear_launcher_panel,
                      self._emitters_panel.setup_widget(), self._sut_signature_form):
            holder_layout.addWidget(panel)
```

4. Replace `_on_platform_library_requested`, and delete `_build_platform_library_dialog` and `_apply_platform_library`:

```python
    def _on_platform_library_requested(self) -> None:
        """Tools > Platform Library, the emitter 3D Model page's button and
        the emitter setup controls' Platform Library button: the Scenario
        Properties window at its Platform Library page."""
        self.open_scenario_properties(page=("Platform Library",))

    def _apply_platform_profiles(self, profiles: list) -> None:
        """Platform Library page Apply: saves every profile. Preset defaults
        apply to the next emitter placed; model changes need the emitter
        script re-installed and FlightGear restarted, which the status bar
        says."""
        for profile in profiles:
            self._platform_profile_store.save(profile)
        self.statusBar().showMessage(
            "Platform Library saved - for 3D model changes, use Install Emitter Control Script "
            "(Scenario Properties > FlightGear) and restart FlightGear",
            10000,
        )

    def open_scenario_properties(self, page: tuple[str, ...] | None = None) -> None:
        if self._scenario_info is None:
            return
        self._properties_windows.open("scenario", lambda: build_scenario_properties_window(
            lambda: self._scenario_info, self._apply_scenario_info,
            self._platform_profile_store.list_profiles(), self._apply_platform_profiles,
            self._environment_panel, [self._flightgear_launcher_panel, self._emitters_panel.setup_widget()],
            self._hosted_widget_holder, self,
        ), page)

    def open_sut_properties(self, page: tuple[str, ...] | None = None) -> None:
        if self._scenario_info is None:
            return
        self._properties_windows.open("sut", lambda: build_sut_properties_window(
            lambda: self._scenario_info, self._apply_scenario_info,
            self._flightgear_launcher_panel.available_aircraft(), airport_choices(),
            self._sut_signature_form, self._route_manager_panel, self._hosted_widget_holder, self,
        ), page)

    def _apply_scenario_info(self, info: ScenarioInfo) -> None:
        """Scenario or SUT Properties Basic Apply. The new start time and
        start position are used at the next start or Reset to Start."""
        self._scenario_info = info
        self._note_sut_aircraft(info.sut_aircraft)
        self._set_scenario_modified(True)
```

5. In `_on_object_properties_requested` (Task 12a), replace the early `return` for ids below 1 with:

```python
        if object_id == SCENARIO_OBJECT_ID:
            self.open_scenario_properties()
            return
        if object_id == SUT_OBJECT_ID:
            self.open_sut_properties()
            return
        if object_id == SUT_ROUTE_OBJECT_ID:
            self.open_sut_properties(page=("Route",))
            return
        if object_id is None or object_id < 1:
            return
```

   (Keep the `object_id is None` check first.)
6. Menus, in `_build_menus`:
   - Scenario menu: `"Scenario Properties..."` (icon `scenario`) → `self.open_scenario_properties`; `"SUT Properties..."` (icon `sut`) → `self.open_sut_properties`.
   - Tools menu: add `"FlightGear Settings..."` → `lambda: self.open_scenario_properties(page=("FlightGear",))` after Connection Settings.
   - Connect with `lambda: ...()` wrappers so `triggered`'s `checked` argument isn't passed in as `page`.
7. In `_clear_scenario_objects` (Task 8), call `self._properties_windows.close_all()` first, so a scenario switch never leaves a window editing the previous scenario.
8. In `_on_airborne_emitter_view_requested`, change the status text's `(Emitters panel setup)` to `(Scenario Properties > FlightGear)`.
9. Run `git grep --untracked -nE "PlatformLibraryDialog|platform_library_dialog|_build_platform_library_dialog|_apply_platform_library|_sut_rcs_combo|_sut_platform_combo" -- "*.py"`. It must print nothing.

- [ ] **Step 8: Run the test and confirm it passes**

Run: `python verify_scenario_sut_properties.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 9: Delete the verify script and commit**

```bash
rm verify_scenario_sut_properties.py
git add fgcore/gui/widgets/sut_signature_form.py fgcore/gui/widgets/scenario_property_pages.py fgcore/gui/widgets/platform_library_form.py fgcore/gui/widgets/flightgear_launcher_panel.py fgcore/gui/main_window.py
git commit -m "feat(ui): Scenario and SUT Properties (Basic, Environment, Platform Library, FlightGear, Signature, Route); one form per setting

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git mv` already staged the rename; `git add` of the new path stages the rewrite.)

---


### Task 13: Animation toolbar, scenario clock, Reset to Start, stop-time bar

Spec section 5:
- **Clock:** the scenario clock is FlightGear's `/sim/time/gmt`, shown in UTC.
- **Play/Pause:** `/sim/freeze/master` (plus `/sim/freeze/clock`, Task 5).
- **Speed:** 1x/2x/4x/8x through `/sim/speed-up`.
- **Reset to Start:** puts the SUT back at its start position, the clock back to the start time and every airborne emitter back at its route start, clears the Timeline (Task 14 adds that line), and pauses.
- **Replay:** step back, reverse and seek are enabled only in Replay mode, and the old Replay transport bar is merged into this toolbar so there is one set of time controls.
- **Stop time reached:** a non-blocking bar, "Scenario period ended", with "Extend by 1 hour" and "Keep flying (no stop time)".

Airborne emitters must follow pause and speed, so their paths run on `SimElapsedClock` (ruling 9) instead of `time.monotonic()`.

Rulings for this task (add them to the ledger):
- **Ruling 23 (stale poll replies):** the 1 Hz poll reads `/sim/freeze/master` and `/sim/speed-up` so the toolbar follows changes made inside FlightGear (its own P and a/A keys). A poll reply can be older than a command the user just gave, the same stale-read race that broke the SUT teleport (merged `8989b0ab`). So pause and speed poll replies are ignored for `_TIME_CONTROL_SETTLE_SEC = 1.5` seconds after any local Play, Pause, speed or reset.
- **Ruling 24 (live controls need FlightGear):** Play, Pause, Faster, Slower and Reset are disabled while not connected (tooltip "Connect to FlightGear first"). The clock would otherwise run on its own and disagree with FlightGear on connect. Replay controls don't need FlightGear.
- **Ruling 25 (Keep flying):** "Keep flying (no stop time)" lasts until the scenario is reset, reopened or replaced. It is not saved in the file; "Extend by 1 hour" is, because it changes the scenario's stop time.

**Files:**
- Create: `fgcore/gui/widgets/animation_toolbar.py`
- Create: `fgcore/gui/widgets/stop_time_bar.py`
- Delete: `fgcore/gui/widgets/replay_transport_bar.py`
- Modify: `fgcore/gui/main_window.py`
- Test: `verify_animation_toolbar.py`

**Interfaces:**
- Consumes: `ScenarioClock`, `SimElapsedClock`, `SPEED_STEPS`, `next_speed`, `parse_fg_gmt` (Task 5, `fgcore/scenario_clock.py`); `AutopilotController.set_paused`, `set_sim_speed`, `set_utc_time`, `get_property`; `FG_GMT_PATH`, `SPEED_UP_PATH`, `FULL_FREEZE_PATH` (`fgcore/autopilot/controller.py`); `format_utc` (Task 4); `_apply_scenario_start`, `start_quick_fly`, `close_scenario`, `_scenario_info`, `_set_scenario_modified` (Task 8); `_update_connection_controls`, `_build_workspace`, `_workspace_splitter` (Task 9); `icon()` (Task 6).
- Produces:
  - `AnimationToolbar(QToolBar)`: signals `reset_requested`, `play_requested`, `reverse_requested`, `pause_requested`, `step_requested(float)`, `faster_requested`, `slower_requested`, `seek_requested(float)`, `exit_replay_requested`; methods `mode() -> str` ("live"/"replay"), `reset_action() -> QAction` (also placed in Scenario > Reset to Start), `set_mode(mode, session_label="")`, `set_live_enabled(bool)`, `set_playing(bool)`, `set_speed_text(str)`, `set_clock_text(str)`, `set_replay_position(position_sec, duration_sec)`; module constants `REPLAY_SPEEDS = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0)`, `REPLAY_STEP_SEC = 10.0`
  - `StopTimeBar(QFrame)`: signals `extend_requested`, `keep_flying_requested`; `show_ended(stop_utc: datetime)`
  - `MainWindow`: `_animation_toolbar`, `_stop_time_bar`, `_scenario_clock`, `_sim_elapsed_clock`, `_sim_speed: int`, `_live_playing: bool`, `_stop_time_enabled: bool`, `_replay_direction: int`; methods `_set_live_playing(playing, send=True)`, `_change_sim_speed(direction)`, `reset_to_start()`, `_on_clock_display_tick()`, `_on_fg_time_property(path, value)`. `centralWidget()` becomes a container holding the stop-time bar above `_workspace_splitter`.

- [ ] **Step 1: Write the failing test**

Create `verify_animation_toolbar.py`:

```python
import os, sys, tempfile, time, inspect, importlib.util
from datetime import datetime, timedelta, timezone
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.gui.widgets.animation_toolbar import AnimationToolbar
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition
assert importlib.util.find_spec("fgcore.gui.widgets.replay_transport_bar") is None

# toolbar modes
bar = AnimationToolbar()
assert bar.mode() == "live"
assert not bar._step_back_action.isEnabled() and not bar._reverse_action.isEnabled()
assert not bar._scrub_action.isVisible()
assert not bar._play_pause_action.isEnabled(), "live controls wait for FlightGear"
assert bar.reset_action() is bar._reset_action
bar.set_live_enabled(True)
assert bar._play_pause_action.isEnabled()
events = []
for name in ("play_requested", "pause_requested", "reset_requested", "reverse_requested"):
    getattr(bar, name).connect(lambda n=name: events.append(n))
bar.step_requested.connect(lambda s: events.append(("step", s)))
bar._play_pause_action.trigger()
bar.set_playing(True)
bar._play_pause_action.trigger()
assert events == ["play_requested", "pause_requested"]
bar.set_mode("replay", "Session 3")
assert bar._step_back_action.isEnabled() and bar._reverse_action.isEnabled() and bar._scrub_action.isVisible()
bar._step_back_action.trigger()
assert events[-1] == ("step", -10.0)

class FakeAutopilot:
    def __init__(self):
        self.calls = []
    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((name, a))
    def names(self):
        return [c[0] for c in self.calls]

import fgcore.gui.main_window as mw
main = mw.MainWindow(db_path=DB)
assert main._animation_toolbar.reset_action() in main._menus["scenario"].actions()
src = inspect.getsource(mw.MainWindow)
assert not [l for l in src.splitlines() if "path_start_time" in l and "time.monotonic()" in l],     "airborne paths must start on the simulation clock"
assert src.count("path_start_time=self._sim_elapsed_clock.now()") == 2
assert '"path_start_time": self._sim_elapsed_clock.now(),' in src
tick_src = inspect.getsource(mw.MainWindow._on_airborne_emitter_tick)
assert "sim_now = self._sim_elapsed_clock.now()" in tick_src
assert 'elapsed_sec = sim_now - state["path_start_time"]' in tick_src
assert "now = time.monotonic()" in tick_src, "LOS/cross-reference/persist throttles stay on real time"
assert "_last_airborne_tick_monotonic" not in src

start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="Alpha", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p", start_position=StartPosition(mode="runway", airport_icao="VOBL",
                                                                        lat=13.1979, lon=77.7063))
assert main.start_new_scenario(info)
assert main._scenario_clock.now_utc() == start and main._scenario_clock.paused
fake = FakeAutopilot()
main._autopilot = fake
main._update_connection_controls(connected=True)
main._apply_scenario_start()
assert {"set_paused", "reposition_to_airport", "set_utc_time"} <= set(fake.names())

# play / pause drive FlightGear and both clocks
fake.calls.clear()
main._animation_toolbar._play_pause_action.trigger()
assert ("set_paused", (False,)) in fake.calls
assert not main._scenario_clock.paused and not main._sim_elapsed_clock.paused and main._live_playing
main._animation_toolbar._play_pause_action.trigger()
assert ("set_paused", (True,)) in fake.calls and main._sim_elapsed_clock.paused

# speed steps 1 -> 2 -> 4 -> 8 and stops at 8
fake.calls.clear()
for _ in range(4):
    main._animation_toolbar._faster_action.trigger()
assert [c for c in fake.calls if c[0] == "set_sim_speed"] == [("set_sim_speed", (2,)), ("set_sim_speed", (4,)),
                                                              ("set_sim_speed", (8,))]
assert main._sim_speed == 8 and main._scenario_clock.rate == 8 and main._sim_elapsed_clock.rate == 8
assert main._animation_toolbar._speed_label.text() == "8x"
main._animation_toolbar._slower_action.trigger()
assert main._sim_speed == 4

# FlightGear's clock is the authority; stale pause replies are ignored right after a local change
main._on_autopilot_property_result("get:/sim/time/gmt", "2026-12-06T09:00:00")
assert main._scenario_clock.now_utc() == datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)
main._set_live_playing(True)
main._on_autopilot_property_result("get:/sim/freeze/master", "1")
assert main._live_playing, "a reply within the settle window is ignored"
main._last_local_time_control = time.monotonic() - 10.0
main._on_autopilot_property_result("get:/sim/freeze/master", "true")
assert not main._live_playing and main._animation_toolbar._play_pause_action.text() == "Play"
main._on_autopilot_property_result("get:/sim/speed-up", "2.000000")
assert main._sim_speed == 2 and main._animation_toolbar._speed_label.text() == "2x"

# Reset to Start puts airborne paths back at their start
main._airborne_emitter_state[999] = {
    "segments": ["seg"], "path_start_time": -500.0, "route_speed_kt": 120.0, "speed_kt": 0.0,
    "path_start_lat": 1.0, "path_start_lon": 2.0, "path_start_heading_deg": 90.0,
    "lat": 5.0, "lon": 5.0, "heading_deg": 0.0, "route_index": 3,
}
fake.calls.clear()
main.reset_to_start()
state = main._airborne_emitter_state.pop(999)
assert state["path_start_time"] == main._sim_elapsed_clock.now() and state["speed_kt"] == 120.0
assert (state["lat"], state["lon"], state["route_index"]) == (1.0, 2.0, 0)
assert main._scenario_clock.now_utc() == start and not main._live_playing
assert "reposition_to_airport" in fake.names()

# stop time: pauses and shows the bar; Extend adds an hour; Keep flying stops checking
main._set_live_playing(True)
main._scenario_clock.set_utc(info.stop_utc + timedelta(seconds=1))
main._on_clock_display_tick()
assert not main._live_playing and main._stop_time_bar.isVisibleTo(main)
main._stop_time_bar._extend_button.click()
assert main._scenario_info.stop_utc == info.stop_utc + timedelta(hours=1)
assert main._live_playing and not main._stop_time_bar.isVisibleTo(main)
main._scenario_clock.set_utc(main._scenario_info.stop_utc + timedelta(seconds=1))
main._on_clock_display_tick()
main._stop_time_bar._keep_flying_button.click()
assert main._live_playing and not main._stop_time_enabled
main._on_clock_display_tick()
assert main._live_playing

# Quick Fly has no start airport and no stop time: Reset keeps the SUT where it is
main.start_quick_fly()
assert main._live_playing and not main._stop_time_enabled
fake.calls.clear()
main.reset_to_start()
assert "reposition_to_airport" not in fake.names() and "set_utc_time" in fake.names()
assert not main._stop_time_enabled and not main._live_playing

# replay: reverse play runs the position backwards and stops at 0
main._replay_has_data = lambda: True
main._apply_replay_position = lambda p: setattr(main, "_replay_position_sec", p)
main._replay_duration_sec, main._replay_position_sec, main._replay_speed = 100.0, 50.0, 2.0
main._animation_toolbar.set_mode("replay", "S")
main._animation_toolbar._reverse_action.trigger()
assert main._replay_direction == -1 and main._replay_playing
main._replay_last_tick_time = time.monotonic() - 1.0
main._on_replay_tick()
assert 47.5 < main._replay_position_sec < 48.5, main._replay_position_sec
main._replay_position_sec = 0.5
main._replay_last_tick_time = time.monotonic() - 1.0
main._on_replay_tick()
assert main._replay_position_sec == 0.0 and not main._replay_playing
main._animation_toolbar._faster_action.trigger()
assert main._replay_speed == 5.0

main._autopilot = None
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_animation_toolbar.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.animation_toolbar'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/animation_toolbar.py`**

```python
"""AnimationToolbar - the one set of time controls (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 5), in STK's order:
Reset, Step back, Reverse, Play/Pause, Step forward, Slower, speed,
Faster, then the clock.

Two modes:
- live: drives FlightGear (MainWindow turns the signals into
  /sim/freeze/*, /sim/speed-up and the start-position commands). Step
  back, Reverse and Step forward are disabled; the clock shows scenario
  UTC. Every live control is disabled until FlightGear is connected
  (set_live_enabled), because the clock follows FlightGear's.
- replay: a recorded flight is loaded. Everything is enabled, the scrub
  slider and the session name appear, the clock shows position /
  duration, and Exit Replay goes back to live. This replaces the old
  ReplayTransportBar.

The toolbar holds no time state: MainWindow decides what each signal
means in the current mode and reports back with set_playing,
set_speed_text, set_clock_text and set_replay_position."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QSlider, QToolBar

from fgcore.gui.icons import icon

REPLAY_SPEEDS = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0)
REPLAY_STEP_SEC = 10.0
_SCRUB_RESOLUTION = 1000


def format_hms(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


class AnimationToolbar(QToolBar):
    reset_requested = Signal()
    play_requested = Signal()
    reverse_requested = Signal()
    pause_requested = Signal()
    step_requested = Signal(float)
    faster_requested = Signal()
    slower_requested = Signal()
    seek_requested = Signal(float)
    exit_replay_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("Animation", parent)
        self.setObjectName("animationToolbar")
        self.setIconSize(QSize(20, 20))
        self._mode = "live"
        self._live_enabled = False
        self._playing = False
        # True while set_replay_position moves the slider, so that isn't
        # reported back as a user seek.
        self._updating_slider = False

        self._reset_action = self.addAction(icon("reset"), "Reset to Start")
        self._reset_action.triggered.connect(self.reset_requested)
        self._step_back_action = self.addAction(icon("step_back"), f"Step back {REPLAY_STEP_SEC:.0f} s")
        self._step_back_action.triggered.connect(lambda: self.step_requested.emit(-REPLAY_STEP_SEC))
        self._reverse_action = self.addAction(icon("reverse"), "Play in reverse")
        self._reverse_action.triggered.connect(self.reverse_requested)
        self._play_pause_action = self.addAction(icon("play"), "Play")
        self._play_pause_action.triggered.connect(self._on_play_pause)
        self._step_forward_action = self.addAction(icon("step_forward"), f"Step forward {REPLAY_STEP_SEC:.0f} s")
        self._step_forward_action.triggered.connect(lambda: self.step_requested.emit(REPLAY_STEP_SEC))
        self.addSeparator()
        self._slower_action = self.addAction(icon("slower"), "Slower")
        self._slower_action.triggered.connect(self.slower_requested)
        self._speed_label = QLabel("1x")
        self._speed_label.setObjectName("speedReadout")
        self._speed_label.setToolTip("Simulation speed")
        self.addWidget(self._speed_label)
        self._faster_action = self.addAction(icon("faster"), "Faster")
        self._faster_action.triggered.connect(self.faster_requested)
        self.addSeparator()
        self._clock_label = QLabel("No scenario")
        self._clock_label.setObjectName("clockReadout")
        self.addWidget(self._clock_label)

        self._scrub_slider = QSlider(Qt.Orientation.Horizontal)
        self._scrub_slider.setRange(0, _SCRUB_RESOLUTION)
        self._scrub_slider.setMinimumWidth(240)
        self._scrub_slider.setToolTip("Drag to seek in the recorded flight")
        self._scrub_slider.valueChanged.connect(self._on_scrub_moved)
        self._scrub_action = self.addWidget(self._scrub_slider)
        self._replay_label = QLabel()
        self._replay_label_action = self.addWidget(self._replay_label)
        self._exit_replay_action = self.addAction(icon("exit"), "Exit Replay")
        self._exit_replay_action.triggered.connect(self.exit_replay_requested)
        self._apply_mode()

    def mode(self) -> str:
        return self._mode

    def reset_action(self) -> QAction:
        """The Reset to Start action, so the Scenario menu can show the
        same action (same enabled state, same handler)."""
        return self._reset_action

    def set_mode(self, mode: str, session_label: str = "") -> None:
        """"live" or "replay" (with the loaded session's name)."""
        self._mode = mode
        self._replay_label.setText(f"Replay: {session_label}" if mode == "replay" else "")
        self._playing = False
        self._apply_mode()

    def set_live_enabled(self, enabled: bool) -> None:
        self._live_enabled = enabled
        self._apply_mode()

    def _apply_mode(self) -> None:
        replay = self._mode == "replay"
        live_ok = replay or self._live_enabled
        for action in (self._reset_action, self._play_pause_action, self._slower_action, self._faster_action):
            action.setEnabled(live_ok)
            action.setToolTip(action.text() if live_ok else f"{action.text()} - connect to FlightGear first")
        for action in (self._step_back_action, self._reverse_action, self._step_forward_action):
            action.setEnabled(replay)
            action.setToolTip(action.text() if replay else f"{action.text()} - replay only")
        for action in (self._scrub_action, self._replay_label_action, self._exit_replay_action):
            action.setVisible(replay)
        self.set_playing(self._playing)

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        self._play_pause_action.setIcon(icon("pause" if playing else "play"))
        self._play_pause_action.setText("Pause" if playing else "Play")

    def set_speed_text(self, text: str) -> None:
        self._speed_label.setText(text)

    def set_clock_text(self, text: str) -> None:
        self._clock_label.setText(text)

    def set_replay_position(self, position_sec: float, duration_sec: float) -> None:
        self._updating_slider = True
        try:
            fraction = position_sec / duration_sec if duration_sec > 0 else 0.0
            self._scrub_slider.setValue(int(max(0.0, min(1.0, fraction)) * _SCRUB_RESOLUTION))
        finally:
            self._updating_slider = False
        self._clock_label.setText(f"{format_hms(position_sec)} / {format_hms(duration_sec)}")

    def _on_play_pause(self) -> None:
        (self.pause_requested if self._playing else self.play_requested).emit()

    def _on_scrub_moved(self, value: int) -> None:
        if not self._updating_slider:
            self.seek_requested.emit(value / _SCRUB_RESOLUTION)
```

- [ ] **Step 4: Create `fgcore/gui/widgets/stop_time_bar.py`**

```python
"""StopTimeBar - the non-blocking "Scenario period ended" bar shown above
the map and FlightGear tiles when the live scenario clock reaches the
scenario's stop time (docs/superpowers/specs/2026-12-06-stk-style-
workspace-design.md, section 5). MainWindow has already paused FlightGear
when it appears. Extend by 1 hour moves the stop time and resumes; Keep
flying turns the stop time off until the scenario is reset or reopened,
and resumes."""

from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from fgcore.gui.icons import icon
from fgcore.mapping.scenario_info import format_utc


class StopTimeBar(QFrame):
    extend_requested = Signal()
    keep_flying_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("stopTimeBar")
        self._label = QLabel()
        self._extend_button = QPushButton("Extend by 1 hour")
        self._extend_button.setObjectName("primaryButton")
        self._extend_button.clicked.connect(self._on_extend)
        self._keep_flying_button = QPushButton("Keep flying (no stop time)")
        self._keep_flying_button.clicked.connect(self._on_keep_flying)
        warning = QLabel()
        warning.setPixmap(icon("warning").pixmap(20, 20))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)
        layout.addWidget(warning)
        layout.addWidget(self._label, stretch=1)
        layout.addWidget(self._extend_button)
        layout.addWidget(self._keep_flying_button)
        self.hide()

    def show_ended(self, stop_utc: datetime) -> None:
        self._label.setText(f"Scenario period ended at {format_utc(stop_utc)}. FlightGear is paused.")
        self.show()

    def _on_extend(self) -> None:
        self.hide()
        self.extend_requested.emit()

    def _on_keep_flying(self) -> None:
        self.hide()
        self.keep_flying_requested.emit()
```

- [ ] **Step 5: Merge the replay transport bar into the toolbar**

In `fgcore/gui/main_window.py`:

1. Delete the `ReplayTransportBar` import, `self._replay_transport_bar = ReplayTransportBar()` and its six signal connections. In `_build_workspace`, delete the `replay_box` container (Task 9) and pass `self._replay_panel` straight to the `replayDock` entry again. Run `git rm fgcore/gui/widgets/replay_transport_bar.py`.
2. Add `self._replay_direction = 1` next to the other replay state, with the comment `# +1 plays forward, -1 plays in reverse (Play in reverse on the animation toolbar).`
3. Replace each `self._replay_transport_bar.set_playback_state(pos, dur, playing)` call with `self._show_replay_state(pos, playing)`, and add:

```python
    def _show_replay_state(self, position_sec: float, playing: bool) -> None:
        """Shows the replay position and play state on the animation
        toolbar. Does nothing in live mode: a loaded recording can still be
        redrawn after Exit Replay (for example by the Replay panel's "drive
        FlightGear" checkbox), and that mustn't overwrite the live clock
        and Play/Pause button."""
        if self._animation_toolbar.mode() != "replay":
            return
        self._animation_toolbar.set_replay_position(position_sec, self._replay_duration_sec)
        self._animation_toolbar.set_playing(playing)
```

4. Replace `self._replay_transport_bar.set_loaded(False)` (failed load) with `self._animation_toolbar.set_mode("live")`, and the successful-load `set_loaded(True, label, duration)` with:

```python
        self._animation_toolbar.set_mode("replay", self._replay_panel.selected_session_label())
        self._animation_toolbar.set_speed_text(f"{self._replay_speed:g}x")
        self._replay_direction = 1
        self._show_replay_state(0.0, False)
```

5. At the end of `_on_replay_stop_requested`, add `self._leave_replay_mode()`:

```python
    def _leave_replay_mode(self) -> None:
        """Back to live controls after Exit Replay/Stop: the toolbar shows
        the live speed, play state and clock again."""
        self._animation_toolbar.set_mode("live")
        self._animation_toolbar.set_playing(self._live_playing)
        self._animation_toolbar.set_speed_text(f"{self._sim_speed}x")
        self._on_clock_display_tick()
```

6. In `_on_replay_play_requested`, replace the "restart from the beginning" check with one that respects the direction:

```python
        if self._replay_direction > 0 and self._replay_position_sec >= self._replay_duration_sec:
            self._replay_position_sec = 0.0
        elif self._replay_direction < 0 and self._replay_position_sec <= 0.0:
            self._replay_position_sec = self._replay_duration_sec
```

7. In `_on_replay_tick`, replace the position step and the end check with:

```python
        new_position = self._replay_position_sec + real_elapsed * self._replay_speed * self._replay_direction
        if self._replay_direction > 0 and new_position >= self._replay_duration_sec:
            self._apply_replay_position(self._replay_duration_sec)
            self._on_replay_pause_requested()
            self.statusBar().showMessage("Replay finished", 4000)
            return
        if self._replay_direction < 0 and new_position <= 0.0:
            self._apply_replay_position(0.0)
            self._on_replay_pause_requested()
            self.statusBar().showMessage("Reached the start of the recording", 4000)
            return
        self._apply_replay_position(new_position)
```

- [ ] **Step 6: Clocks, toolbar wiring and the stop-time bar in `MainWindow`**

1. Imports: `AnimationToolbar, REPLAY_SPEEDS`, `StopTimeBar`, `ScenarioClock, SimElapsedClock, next_speed, parse_fg_gmt` (`fgcore.scenario_clock`), `FG_GMT_PATH, FULL_FREEZE_PATH, SPEED_UP_PATH` (`fgcore.autopilot.controller`), `format_utc`.
2. In `__init__` (before `_build_workspace`):

```python
        # Scenario time (spec section 5). _scenario_clock is the UTC shown
        # on the animation toolbar and used to stamp Timeline bars; it
        # follows FlightGear's /sim/time/gmt (_on_fg_time_property).
        # _sim_elapsed_clock times airborne-emitter paths, so they stop
        # when paused and speed up with /sim/speed-up. _live_playing and
        # _sim_speed mirror what FlightGear was last told or reported.
        self._scenario_clock = ScenarioClock(datetime.now(timezone.utc).replace(microsecond=0))
        self._sim_elapsed_clock = SimElapsedClock()
        self._sim_speed = 1
        self._live_playing = False
        # False after "Keep flying (no stop time)" until the scenario is
        # reset, reopened or replaced (ruling 25).
        self._stop_time_enabled = True
        # time.monotonic() of the last local Play/Pause/speed/reset, so a
        # poll reply older than it isn't taken as FlightGear's real state
        # (ruling 23).
        self._last_local_time_control = 0.0
        self._clock_display_timer = QTimer(self)
        self._clock_display_timer.setInterval(250)
        self._clock_display_timer.timeout.connect(self._on_clock_display_tick)
        self._clock_display_timer.start()
```

   Add a module constant `_TIME_CONTROL_SETTLE_SEC = 1.5` near the other timing constants, with a comment pointing at ruling 23.
3. In `_build_workspace`, wrap the splitter with the stop-time bar, and add the animation toolbar after the scenario toolbar:

```python
        self._stop_time_bar = StopTimeBar()
        self._stop_time_bar.extend_requested.connect(self._on_stop_time_extend)
        self._stop_time_bar.keep_flying_requested.connect(self._on_stop_time_keep_flying)
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self._stop_time_bar)
        central_layout.addWidget(self._workspace_splitter, stretch=1)
        self.setCentralWidget(central)
```

   (This replaces `self.setCentralWidget(self._workspace_splitter)`.) In `_build_scenario_toolbar`, after adding the scenario toolbar:

```python
        self._animation_toolbar = AnimationToolbar(self)
        toolbar = self._animation_toolbar
        toolbar.reset_requested.connect(self._on_toolbar_reset)
        toolbar.play_requested.connect(self._on_toolbar_play)
        toolbar.reverse_requested.connect(self._on_toolbar_reverse)
        toolbar.pause_requested.connect(self._on_toolbar_pause)
        toolbar.step_requested.connect(self._on_replay_skip_requested)
        toolbar.faster_requested.connect(lambda: self._on_toolbar_speed(+1))
        toolbar.slower_requested.connect(lambda: self._on_toolbar_speed(-1))
        toolbar.seek_requested.connect(self._on_replay_seek_requested)
        toolbar.exit_replay_requested.connect(self._on_replay_stop_requested)
        self.addToolBar(Qt.TopToolBarArea, toolbar)
        # Spec section 3: Scenario > Reset to Start is the toolbar's own
        # action, so both are enabled and disabled together.
        self._menus["scenario"].addSeparator()
        self._menus["scenario"].addAction(toolbar.reset_action())
```

4. In `_update_connection_controls` (Task 9), add `self._animation_toolbar.set_live_enabled(connected)`.
5. Add the live time-control section:

```python
    # -- scenario time: animation toolbar, clocks, stop time -------------------

    def _on_toolbar_play(self) -> None:
        if self._animation_toolbar.mode() == "replay":
            self._replay_direction = 1
            self._on_replay_play_requested()
        else:
            self._set_live_playing(True)

    def _on_toolbar_reverse(self) -> None:
        self._replay_direction = -1
        self._on_replay_play_requested()

    def _on_toolbar_pause(self) -> None:
        if self._animation_toolbar.mode() == "replay":
            self._on_replay_pause_requested()
        else:
            self._set_live_playing(False)

    def _on_toolbar_reset(self) -> None:
        if self._animation_toolbar.mode() == "replay":
            self._on_replay_pause_requested()
            self._apply_replay_position(0.0)
            self._show_replay_state(0.0, False)
        else:
            self.reset_to_start()

    def _on_toolbar_speed(self, direction: int) -> None:
        if self._animation_toolbar.mode() == "replay":
            index = min(range(len(REPLAY_SPEEDS)), key=lambda i: abs(REPLAY_SPEEDS[i] - self._replay_speed))
            index = max(0, min(len(REPLAY_SPEEDS) - 1, index + direction))
            self._on_replay_speed_changed(REPLAY_SPEEDS[index])
            self._animation_toolbar.set_speed_text(f"{REPLAY_SPEEDS[index]:g}x")
        else:
            self._change_sim_speed(direction)

    def _set_live_playing(self, playing: bool, send: bool = True) -> None:
        """Play or pause the live scenario: FlightGear (when send and
        connected), both clocks and the toolbar together. send=False is
        for adopting a state FlightGear reported (_on_fg_time_property)."""
        if send:
            if self._autopilot is not None:
                self._autopilot.set_paused(not playing)
            self._last_local_time_control = time.monotonic()
        self._live_playing = playing
        self._scenario_clock.set_paused(not playing)
        self._sim_elapsed_clock.set_paused(not playing)
        if self._animation_toolbar.mode() == "live":
            self._animation_toolbar.set_playing(playing)

    def _change_sim_speed(self, direction: int) -> None:
        """Faster/Slower: the next of 1x, 2x, 4x, 8x (stops at either end)."""
        speed = next_speed(self._sim_speed, direction)
        if speed == self._sim_speed:
            return
        if self._autopilot is not None:
            self._autopilot.set_sim_speed(speed)
        self._last_local_time_control = time.monotonic()
        self._apply_sim_rate(speed)

    def _apply_sim_rate(self, rate: float) -> None:
        self._sim_speed = int(round(rate))
        self._scenario_clock.set_rate(rate)
        self._sim_elapsed_clock.set_rate(rate)
        if self._animation_toolbar.mode() == "live":
            self._animation_toolbar.set_speed_text(f"{rate:g}x")

    def reset_to_start(self) -> None:
        """Reset to Start (spec section 5): SUT back to the start position
        and the clock to the start time, paused (_apply_scenario_start);
        every airborne emitter flying a route or pattern back at its path's
        start; the stop time active again."""
        if self._scenario_info is None:
            return
        self._apply_scenario_start()
        now = self._sim_elapsed_clock.now()
        for state in self._airborne_emitter_state.values():
            if not state.get("segments"):
                continue
            state.update(
                path_start_time=now, route_index=0,
                speed_kt=state.get("route_speed_kt", state["speed_kt"]),
                lat=state["path_start_lat"], lon=state["path_start_lon"],
                heading_deg=state["path_start_heading_deg"],
            )
        self._last_local_time_control = time.monotonic()

    def _on_clock_display_tick(self) -> None:
        """4 Hz: shows the live scenario UTC on the toolbar and pauses at
        the stop time. Replay mode shows its own position instead."""
        if self._animation_toolbar.mode() != "live":
            return
        info = self._scenario_info
        if info is None:
            self._animation_toolbar.set_clock_text("No scenario")
            return
        now = self._scenario_clock.now_utc()
        self._animation_toolbar.set_clock_text(format_utc(now))
        if self._live_playing and self._stop_time_enabled and now >= info.stop_utc:
            self._set_live_playing(False)
            self._stop_time_bar.show_ended(info.stop_utc)

    def _on_stop_time_extend(self) -> None:
        self._scenario_info = replace(self._scenario_info, stop_utc=self._scenario_info.stop_utc + timedelta(hours=1))
        self._set_scenario_modified(True)
        self._set_live_playing(True)

    def _on_stop_time_keep_flying(self) -> None:
        self._stop_time_enabled = False
        self._set_live_playing(True)

    def _on_fg_time_property(self, path: str, value: str) -> None:
        """Polled /sim/time/gmt, /sim/freeze/master and /sim/speed-up. The
        clock always adopts FlightGear's time (ScenarioClock ignores
        differences within 2 s). Pause and speed replies arriving within
        _TIME_CONTROL_SETTLE_SEC of a local change may predate it and are
        ignored (ruling 23); otherwise a change made inside FlightGear
        (its P or a/A keys) is shown on the toolbar."""
        if self._scenario_info is None:
            return
        if path == FG_GMT_PATH:
            fg_utc = parse_fg_gmt(value)
            if fg_utc is not None:
                self._scenario_clock.sync_from_flightgear(fg_utc)
            return
        if time.monotonic() - self._last_local_time_control < _TIME_CONTROL_SETTLE_SEC:
            return
        if path == FULL_FREEZE_PATH:
            paused = value.strip().lower() in ("1", "true")
            if paused == self._live_playing:
                self._set_live_playing(not paused, send=False)
        elif path == SPEED_UP_PATH:
            try:
                rate = float(value)
            except ValueError:
                return
            if rate > 0 and abs(rate - self._sim_speed) > 0.01:
                self._apply_sim_rate(rate)
```

6. In `_poll_autopilot_state`, after the `AP_LIVE_POLL_PATHS` loop, add:

```python
        for path in (FG_GMT_PATH, FULL_FREEZE_PATH, SPEED_UP_PATH):
            self._autopilot.get_property(path)
```

   In `_on_autopilot_property_result`, before the final `apply_live_value` line, add:

```python
        if path in (FG_GMT_PATH, FULL_FREEZE_PATH, SPEED_UP_PATH):
            self._on_fg_time_property(path, value)
            return
```

7. Update the Task 8 lifecycle methods:
   - `_apply_scenario_start`: before the `if self._autopilot is None:` check, add `self._scenario_clock.set_utc(info.start_utc)`, `self._stop_time_enabled = self._scenario_path is not None` (an unsaved Quick Fly has no stop time), `self._stop_time_bar.hide()` and `self._set_live_playing(False, send=False)`. Replace its `self._autopilot.set_paused(True)` with `self._set_live_playing(False)`. Change `if position.mode == "runway":` to `if position.mode == "runway" and position.airport_icao:`, so Reset in Quick Fly (no start airport) leaves the SUT where it is instead of sending an empty airport to FlightGear.
   - `start_quick_fly`: replace `if self._autopilot is not None: self._autopilot.set_paused(False)` with `self._scenario_clock.set_utc(now)`, `self._stop_time_enabled = False` (Quick Fly has no stop time) and `self._set_live_playing(True)`.
   - `close_scenario`: replace `if self._autopilot is not None: self._autopilot.set_paused(True)` with `self._set_live_playing(False)` and add `self._stop_time_bar.hide()`.
   - `_on_autopilot_connected`: before the `_scenario_start_pending` check, add `self._autopilot.set_sim_speed(self._sim_speed)`, so FlightGear runs at the speed the toolbar shows.
8. Airborne paths on the simulation clock. Replace `time.monotonic()` with `self._sim_elapsed_clock.now()` at the three `path_start_time` sites (the `"path_start_time": time.monotonic(),` entry in the airborne state built around line 3966, and the two `path_start_time=time.monotonic(),` keyword arguments around lines 4048 and 4932). In `_on_airborne_emitter_tick`:
   - **Keep** `now = time.monotonic()`. Later in the same method `now` also drives real-time throttles (marker persistence, Cross-Reference refresh, LOS checks, map refresh); those must keep running while paused and must not speed up at 8x. Directly under it add:

```python
        # Simulated seconds (_sim_elapsed_clock): stands still while the
        # scenario is paused and runs 2-8x faster with /sim/speed-up, so
        # airborne emitters keep pace with FlightGear. Used only for path
        # timing and manual dead-reckoning below; the throttles further
        # down stay on real time (now).
        sim_now = self._sim_elapsed_clock.now()
```

   - rename `_last_airborne_tick_monotonic` → `_last_airborne_tick_sim_sec` (attribute and every use, including its `__init__` comment, which should now say it holds `_sim_elapsed_clock.now()` at the previous tick), and compute the manual step from `sim_now`:

```python
        if self._last_airborne_tick_sim_sec is None:
            manual_tick_elapsed_sec = _AIRBORNE_EMITTER_TICK_INTERVAL_MS / 1000.0
        else:
            # Clamped as before, but scaled by the speed: at 8x one real
            # second is eight simulated seconds.
            manual_tick_elapsed_sec = min(
                sim_now - self._last_airborne_tick_sim_sec, max(1.0, self._sim_elapsed_clock.rate)
            )
        self._last_airborne_tick_sim_sec = sim_now
```

   - `elapsed_sec = now - state["path_start_time"]` → `elapsed_sec = sim_now - state["path_start_time"]`.
   Update the comment above the clamp to say these are simulated seconds (0 while paused, eight per real second at 8x).
9. Run `grep -n "path_start_time\|_last_airborne_tick" fgcore/gui/main_window.py`. Every match must use `sim_now`, `_sim_elapsed_clock` or the renamed attribute; none may use `time.monotonic()`.

- [ ] **Step 7: Run the test and confirm it passes**

Run: `python verify_animation_toolbar.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 8: Delete the verify script and commit**

```bash
rm verify_animation_toolbar.py
git add fgcore/gui/widgets/animation_toolbar.py fgcore/gui/widgets/stop_time_bar.py fgcore/gui/main_window.py
git commit -m "feat(ui): animation toolbar (play/pause, 1-8x, reset to start, replay reverse/step/seek), FlightGear-synced scenario clock, stop-time bar; airborne paths follow pause and speed

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git rm` already staged the transport bar's deletion.)

---


### Task 14: Timeline (detection and RWR bars per emitter)

Spec section 6: the axis is the scenario period with a cursor at the current scenario time, horizontal scroll and zoom. There is one row per emitter: **red** where that emitter detects the SUT (the same per-emitter "detected" result Coverage FoM uses), **amber** where the SUT's RWR detects that emitter. Bars grow live and are never recomputed. In Replay the axis is the recording's span, clicking seeks, and the rows say "not recorded" (ruling 11: `emitter_samples` has no detection columns). Spec section 5: Reset to Start clears the Timeline.

Ruling for this task (add it to the ledger):
- **Ruling 26 (what counts as "detects"):** red = radar Pd ≥ 0.5 **or** EOIR ≥ 0.5 for that emitter. These are the thresholds `_update_los_readings` already uses for Coverage FoM's "covered". Amber = `_sut_rwr_by_marker_id`. Samples are stamped with the scenario clock's UTC, so nothing grows while paused. Stale telemetry, a disconnect or Replay mode closes every open bar, so a gap in the data never shows as a solid bar.

**Files:**
- Create: `fgcore/timeline_model.py`
- Create: `fgcore/gui/widgets/timeline_view.py`
- Modify: `fgcore/gui/main_window.py`
- Test: `verify_timeline.py`

**Interfaces:**
- Consumes: `_scenario_clock`, `_animation_toolbar.mode()`, `_on_clock_display_tick`, `_show_replay_state`, `_leave_replay_mode`, `reset_to_start` (Task 13); `_clear_scenario_objects` (Task 8); `_add_dock`, `_docks` (Task 9); `format_hms` (`fgcore.gui.widgets.animation_toolbar`, Task 13).
- Produces:
  - `fgcore.timeline_model`: `@dataclass(frozen=True) TimelineRow(marker_id: int, name: str, detect: tuple[tuple[datetime, datetime], ...], rwr: tuple[...])`; `TimelineModel` with `record(t: datetime, samples: dict[int, tuple[str, bool, bool]])`, `pause()`, `clear()`, `rows() -> list[TimelineRow]`, attribute `revision: int` (changes whenever `rows()` would)
  - `fgcore.gui.widgets.timeline_view`: `@dataclass(frozen=True) ViewRow(name, detect=(), rwr=(), note="")` (intervals in seconds from the axis origin); `TimelineView(QWidget)` with signal `time_clicked(float)` and methods `set_axis(span_sec, origin_utc)`, `set_rows(rows)`, `set_cursor(sec | None)`, `set_empty_text(text)`, `fit()`, `zoom(factor, anchor_sec=None)`, `pan(fraction)`, `x_for(sec)`, `sec_for(x)`, `band_y(row_index, channel) -> (top, height)`; `TimelinePanel(QWidget)` with attribute `view`; constants `NAME_COLUMN_WIDTH`, `HEADER_HEIGHT`, `ROW_HEIGHT`, `DETECT_COLOR`, `RWR_COLOR`
  - `MainWindow`: `_timeline_model`, `_timeline_panel`, `_timeline_shown_revision`, dock key `timelineDock`; methods `_record_timeline_sample()`, `_refresh_timeline(now)`, `_show_replay_timeline()`, `_on_timeline_time_clicked(sec)`

- [ ] **Step 1: Write the failing test**

Create `verify_timeline.py`:

```python
import os, sys, tempfile, inspect
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
TMP = tempfile.mkdtemp(prefix="fc_verify_")

from fgcore.timeline_model import TimelineModel
t0 = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
s = lambda sec: t0 + timedelta(seconds=sec)

# model: runs of "on" samples become intervals
m = TimelineModel()
m.record(s(0), {1: ("SAM 1", True, False), 2: ("Frigate", False, False)})
m.record(s(10), {1: ("SAM 1", True, True), 2: ("Frigate", False, False)})
m.record(s(20), {1: ("SAM 1", False, True), 2: ("Frigate", True, False)})
rows = m.rows()
assert [r.name for r in rows] == ["SAM 1", "Frigate"]
assert rows[0].detect == ((s(0), s(10)),) and rows[0].rwr == ((s(10), s(20)),)
assert rows[1].detect == ((s(20), s(20)),) and rows[1].rwr == ()
rev = m.revision
m.pause()
m.record(s(30), {1: ("SAM 1", False, True), 2: ("Frigate", True, False)})
assert m.rows()[0].rwr == ((s(10), s(20)), (s(30), s(30))), "pause splits a bar"
assert m.revision != rev
# a marker missing from a sample (deleted) closes its bars; a rename keeps the row
m.record(s(40), {1: ("SAM 1 renamed", False, True)})
m.record(s(50), {1: ("SAM 1 renamed", False, True), 2: ("Frigate", True, False)})
rows = m.rows()
assert rows[0].name == "SAM 1 renamed" and rows[0].rwr[-1] == (s(30), s(50))
assert rows[1].detect == ((s(20), s(20)), (s(30), s(30)), (s(50), s(50)))
# the clock stepping back slightly (FlightGear sync) never shrinks a bar
m.record(s(49), {1: ("SAM 1 renamed", False, True)})
assert m.rows()[0].rwr[-1] == (s(30), s(50))
m.clear()
assert m.rows() == []

# view: bars land where x_for says, zoom keeps the anchor still, clicks report a time
from fgcore.gui.widgets.timeline_view import (
    DETECT_COLOR, HEADER_HEIGHT, NAME_COLUMN_WIDTH, ROW_HEIGHT, RWR_COLOR, TimelinePanel, TimelineView, ViewRow,
)
view = TimelineView()
view.resize(1000, HEADER_HEIGHT + 3 * ROW_HEIGHT)
view.show()
view.set_axis(3600.0, t0)
view.set_rows([ViewRow("SAM 1", detect=((600.0, 1200.0),)), ViewRow("Frigate", rwr=((1800.0, 2400.0),))])
img = view.grab().toImage()
def color_at(sec, row, channel):
    top, height = view.band_y(row, channel)
    return img.pixelColor(int(view.x_for(sec)), top + height // 2).name()
assert color_at(900.0, 0, 0) == DETECT_COLOR
assert color_at(300.0, 0, 0) != DETECT_COLOR
assert color_at(2100.0, 1, 1) == RWR_COLOR
assert color_at(2100.0, 1, 0) != RWR_COLOR
x_before = view.x_for(900.0)
view.zoom(2.0, anchor_sec=900.0)
assert abs(view.x_for(900.0) - x_before) < 0.5 and abs(view._view_span_sec - 1800.0) < 1e-6
view.pan(10.0)
assert abs(view._view_start_sec - 1800.0) < 1e-6, "pan stops at the end of the axis"
view.fit()
assert view._view_start_sec == 0.0 and view._view_span_sec == 3600.0
clicked = []
view.time_clicked.connect(clicked.append)
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(view.x_for(1500.0)), HEADER_HEIGHT + 5))
assert len(clicked) == 1 and abs(clicked[0] - 1500.0) < 10.0
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(NAME_COLUMN_WIDTH // 2, HEADER_HEIGHT + 5))
assert len(clicked) == 1, "clicks on the name column don't seek"
panel = TimelinePanel()
assert isinstance(panel.view, TimelineView)

# MainWindow: recording, refresh, reset, replay rows
import fgcore.gui.main_window as mw
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition
main = mw.MainWindow(db_path=os.path.join(TMP, "verify.sqlite3"))
assert "timelineDock" in main._docks and main._docks["timelineDock"].isVisibleTo(main)
los_src = inspect.getsource(mw.MainWindow._update_los_readings)
assert "self._record_timeline_sample()" in los_src and "self._timeline_model.pause()" in los_src
assert "self._timeline_model.pause()" in inspect.getsource(mw.MainWindow._disconnect)
assert "self._timeline_model.clear()" in inspect.getsource(mw.MainWindow.reset_to_start)
assert "self._timeline_model.clear()" in inspect.getsource(mw.MainWindow._clear_scenario_objects)

info = ScenarioInfo(name="Alpha", folder=TMP, start_utc=t0, stop_utc=t0 + timedelta(hours=2),
                    start_position=StartPosition(mode="runway", airport_icao="VOBL", lat=13.1979, lon=77.7063))
assert main.start_new_scenario(info)
main._emitter_markers = [SimpleNamespace(id=1, name="SAM 1"), SimpleNamespace(id=2, name="Frigate")]
main._sut_detection_by_marker_id = {1: 0.9, 2: 0.1}
main._eoir_by_marker_id = {}
main._sut_rwr_by_marker_id = {1: False, 2: True}
main._record_timeline_sample()
main._scenario_clock.set_utc(t0 + timedelta(seconds=60))
main._record_timeline_sample()
main._on_clock_display_tick()
tl = main._timeline_panel.view
assert [r.name for r in tl._rows] == ["SAM 1", "Frigate"]
assert tl._rows[0].detect == ((0.0, 60.0),) and tl._rows[0].rwr == () and tl._rows[1].rwr == ((0.0, 60.0),)
assert tl._cursor_sec == 60.0 and tl._axis_span_sec == 7200.0

# not recorded in Replay mode, and the open bar is closed
main._animation_toolbar.set_mode("replay", "S")
main._scenario_clock.set_utc(t0 + timedelta(seconds=90))
main._record_timeline_sample()
main._animation_toolbar.set_mode("live")
main._record_timeline_sample()
assert main._timeline_model.rows()[0].detect == ((t0, t0 + timedelta(seconds=60)), (t0 + timedelta(seconds=90),) * 2)

main.reset_to_start()
main._on_clock_display_tick()
assert tl._rows == [] and tl._empty_text

# replay: one "not recorded" row per recorded emitter, and clicking seeks
main._replay_emitter_trajectories = {7: {"kind": "ship", "name": "Ship A", "samples": []}}
main._replay_duration_sec = 120.0
main._replay_has_data = lambda: True
seeks = []
main._apply_replay_position = seeks.append
main._animation_toolbar.set_mode("replay", "S")
main._show_replay_timeline()
assert [(r.name, r.note) for r in tl._rows] == [("Ship A", "not recorded")] and tl._axis_span_sec == 120.0
tl.time_clicked.emit(60.0)
assert seeks == [60.0]
main._leave_replay_mode()
assert tl._axis_span_sec == 7200.0 and tl._rows == []

main._emitter_markers = []
main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_timeline.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.timeline_model'`.

- [ ] **Step 3: Create `fgcore/timeline_model.py`**

```python
"""TimelineModel - the data behind the Timeline dock (docs/superpowers/
specs/2026-12-06-stk-style-workspace-design.md, section 6). Pure logic,
no Qt.

Each live detection pass (MainWindow._update_los_readings) reports, per
emitter, whether that emitter detects the SUT and whether the SUT's RWR
detects that emitter, stamped with the scenario clock's UTC. The model
keeps one row per emitter (in the order emitters first appear) and turns
each run of consecutive "on" samples into one interval [first on-sample,
last on-sample].

A bar stays open from one sample to the next until a sample says "off",
the emitter is missing from a sample (it was deleted), or pause() is
called (telemetry went stale, FlightGear disconnected, or a replay is
showing). So a gap in the data is never drawn as a solid bar. While the
scenario is paused the clock doesn't move, so samples arrive with the
same time and open bars simply don't grow."""

from dataclasses import dataclass, field
from datetime import datetime

Interval = tuple[datetime, datetime]
_DETECT, _RWR = 0, 1


@dataclass(frozen=True)
class TimelineRow:
    marker_id: int
    name: str
    detect: tuple[Interval, ...]
    rwr: tuple[Interval, ...]


@dataclass
class _Row:
    name: str
    # intervals[channel] is a list of [start, end]; open[channel] says
    # whether the last interval is still being extended.
    intervals: tuple[list[list[datetime]], list[list[datetime]]] = field(default_factory=lambda: ([], []))
    open: list[bool] = field(default_factory=lambda: [False, False])


class TimelineModel:
    def __init__(self):
        self._rows: dict[int, _Row] = {}
        # Changes whenever rows() would return something different, so the
        # view can skip rebuilding when nothing changed.
        self.revision = 0

    def record(self, t: datetime, samples: dict[int, tuple[str, bool, bool]]) -> None:
        """samples: {marker_id: (name, emitter_detects_sut, sut_rwr_detects_emitter)}
        for every emitter in this detection pass."""
        for marker_id, row in self._rows.items():
            if marker_id not in samples:
                row.open = [False, False]
        for marker_id, (name, detected, rwr) in samples.items():
            row = self._rows.get(marker_id)
            if row is None:
                row = self._rows[marker_id] = _Row(name)
            row.name = name
            for channel, on in ((_DETECT, detected), (_RWR, rwr)):
                intervals = row.intervals[channel]
                if not on:
                    row.open[channel] = False
                elif row.open[channel]:
                    # max(): a small backwards step of the clock (it adopts
                    # FlightGear's time) never shrinks a bar.
                    intervals[-1][1] = max(intervals[-1][1], t)
                else:
                    intervals.append([t, t])
                    row.open[channel] = True
        self.revision += 1

    def pause(self) -> None:
        """Closes every open bar; the next "on" sample starts a new one."""
        for row in self._rows.values():
            row.open = [False, False]

    def clear(self) -> None:
        self._rows.clear()
        self.revision += 1

    def rows(self) -> list[TimelineRow]:
        return [
            TimelineRow(
                marker_id, row.name,
                tuple((a, b) for a, b in row.intervals[_DETECT]),
                tuple((a, b) for a, b in row.intervals[_RWR]),
            )
            for marker_id, row in self._rows.items()
        ]
```

- [ ] **Step 4: Create `fgcore/gui/widgets/timeline_view.py`**

```python
"""TimelineView and TimelinePanel - the Timeline dock (docs/superpowers/
specs/2026-12-06-stk-style-workspace-design.md, section 6).

TimelineView paints one row per emitter against a time axis: a red band
(upper half of the row) where that emitter detects the SUT, an amber band
(lower half) where the SUT's RWR detects that emitter, and a cyan cursor
at the current time. Times are seconds from the axis origin: the scenario
start in live mode (tick labels in UTC) or the recording start in Replay
(tick labels as elapsed time). The widget holds no detection logic:
MainWindow turns TimelineModel rows into ViewRow values and pushes them
here, and a row with a note (Replay's "not recorded") shows the note
instead of bars.

Zoom: Ctrl+wheel around the mouse, or the panel's Zoom in/Zoom out
buttons around the centre. Pan: the plain wheel. Fit shows the whole axis
again. A left click in the plot reports the clicked time (time_clicked);
Replay uses it to seek."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from fgcore.gui.widgets.animation_toolbar import format_hms

NAME_COLUMN_WIDTH = 170
HEADER_HEIGHT = 24
ROW_HEIGHT = 24
MIN_SPAN_SEC = 60.0
_RIGHT_MARGIN = 8
_BAND_INSET = 3
_MIN_TICK_SPACING_PX = 90
_TICK_STEPS_SEC = (10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400)
_WHEEL_ZOOM_STEP = 1.25
_WHEEL_PAN_FRACTION = 0.1

# Same palette as theme.qss: background, hairlines, text, accent.
BACKGROUND_COLOR = "#070b11"
GRID_COLOR = "#23374a"
TEXT_COLOR = "#c9d6e3"
MUTED_TEXT_COLOR = "#7f93a8"
CURSOR_COLOR = "#52dcf5"
DETECT_COLOR = "#ff5d5d"
RWR_COLOR = "#ffb020"


@dataclass(frozen=True)
class ViewRow:
    """One Timeline row: intervals are (start_sec, end_sec) from the axis
    origin. A non-empty note is shown instead of bars."""

    name: str
    detect: tuple[tuple[float, float], ...] = ()
    rwr: tuple[tuple[float, float], ...] = ()
    note: str = ""


class TimelineView(QWidget):
    time_clicked = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("timelineView")
        self._rows: list[ViewRow] = []
        self._axis_span_sec = 3600.0
        self._origin_utc: datetime | None = None
        self._view_start_sec = 0.0
        self._view_span_sec = 3600.0
        # True while the whole axis is shown. set_axis then keeps it
        # fitted as the axis grows (Extend, Keep flying); zooming in clears
        # it so the user's view stays where they put it.
        self._fitted = True
        self._cursor_sec: float | None = None
        self._empty_text = ""
        self._update_height()

    # -- data ------------------------------------------------------------------

    def set_axis(self, span_sec: float, origin_utc: datetime | None) -> None:
        """The axis runs from 0 to span_sec seconds after origin_utc (None:
        label ticks as elapsed time). A new origin always refits."""
        span_sec = max(span_sec, MIN_SPAN_SEC)
        if span_sec == self._axis_span_sec and origin_utc == self._origin_utc:
            return
        if origin_utc != self._origin_utc:
            self._fitted = True
        self._axis_span_sec = span_sec
        self._origin_utc = origin_utc
        if self._fitted:
            self.fit()
        else:
            self._view_span_sec = min(self._view_span_sec, span_sec)
            self._set_view_start(self._view_start_sec)
            self.update()

    def set_rows(self, rows: list[ViewRow]) -> None:
        self._rows = list(rows)
        self._update_height()
        self.update()

    def set_cursor(self, sec: float | None) -> None:
        if sec != self._cursor_sec:
            self._cursor_sec = sec
            self.update()

    def set_empty_text(self, text: str) -> None:
        """Shown in the plot area while there are no rows."""
        if text != self._empty_text:
            self._empty_text = text
            self.update()

    def _update_height(self) -> None:
        self.setMinimumHeight(HEADER_HEIGHT + max(len(self._rows), 2) * ROW_HEIGHT)

    # -- view window -----------------------------------------------------------

    def fit(self) -> None:
        self._view_start_sec = 0.0
        self._view_span_sec = self._axis_span_sec
        self._fitted = True
        self.update()

    def zoom(self, factor: float, anchor_sec: float | None = None) -> None:
        """factor > 1 zooms in, < 1 out. anchor_sec (default: the centre of
        the view) stays at the same x position."""
        if anchor_sec is None:
            anchor_sec = self._view_start_sec + self._view_span_sec / 2.0
        ratio = (anchor_sec - self._view_start_sec) / self._view_span_sec
        self._view_span_sec = min(max(self._view_span_sec / factor, MIN_SPAN_SEC), self._axis_span_sec)
        self._set_view_start(anchor_sec - ratio * self._view_span_sec)
        self._fitted = self._view_span_sec >= self._axis_span_sec
        self.update()

    def pan(self, fraction: float) -> None:
        """Moves the view by fraction of its width (positive = later)."""
        self._set_view_start(self._view_start_sec + fraction * self._view_span_sec)
        self.update()

    def _set_view_start(self, start_sec: float) -> None:
        self._view_start_sec = min(max(start_sec, 0.0), self._axis_span_sec - self._view_span_sec)

    # -- geometry --------------------------------------------------------------

    def _plot_width(self) -> float:
        return max(1.0, self.width() - NAME_COLUMN_WIDTH - _RIGHT_MARGIN)

    def x_for(self, sec: float) -> float:
        return NAME_COLUMN_WIDTH + (sec - self._view_start_sec) / self._view_span_sec * self._plot_width()

    def sec_for(self, x: float) -> float:
        return self._view_start_sec + (x - NAME_COLUMN_WIDTH) / self._plot_width() * self._view_span_sec

    def band_y(self, row_index: int, channel: int) -> tuple[int, int]:
        """(top, height) of a row's band: channel 0 = detection (red,
        upper half), 1 = SUT RWR (amber, lower half)."""
        height = (ROW_HEIGHT - 2 * _BAND_INSET) // 2
        return HEADER_HEIGHT + row_index * ROW_HEIGHT + _BAND_INSET + channel * height, height

    def _tick_step(self) -> int:
        px_per_sec = self._plot_width() / self._view_span_sec
        for step in _TICK_STEPS_SEC:
            if step * px_per_sec >= _MIN_TICK_SPACING_PX:
                return step
        return _TICK_STEPS_SEC[-1]

    def _tick_label(self, sec: float, step: int) -> str:
        if self._origin_utc is None:
            return format_hms(sec)
        return (self._origin_utc + timedelta(seconds=sec)).strftime("%H:%M:%S" if step < 60 else "%H:%M")

    # -- painting --------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(BACKGROUND_COLOR))
        plot_left = float(NAME_COLUMN_WIDTH)
        plot_right = float(self.width() - _RIGHT_MARGIN)
        self._paint_axis(painter, plot_left, plot_right)
        for index, row in enumerate(self._rows):
            self._paint_row(painter, index, row, plot_left, plot_right)
        if not self._rows and self._empty_text:
            painter.setPen(QColor(MUTED_TEXT_COLOR))
            painter.drawText(
                QRectF(plot_left, HEADER_HEIGHT, plot_right - plot_left, self.height() - HEADER_HEIGHT),
                Qt.AlignCenter | Qt.TextWordWrap, self._empty_text,
            )
        if self._cursor_sec is not None:
            x = self.x_for(self._cursor_sec)
            if plot_left <= x <= plot_right:
                painter.setPen(QPen(QColor(CURSOR_COLOR), 1))
                painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        painter.end()

    def _paint_axis(self, painter: QPainter, plot_left: float, plot_right: float) -> None:
        painter.setPen(QColor(GRID_COLOR))
        painter.drawLine(QPointF(0, HEADER_HEIGHT - 1), QPointF(self.width(), HEADER_HEIGHT - 1))
        painter.drawLine(QPointF(plot_left - 1, 0), QPointF(plot_left - 1, self.height()))
        step = self._tick_step()
        sec = math.ceil(self._view_start_sec / step) * step
        view_end = self._view_start_sec + self._view_span_sec
        while sec <= view_end:
            x = self.x_for(sec)
            painter.setPen(QColor(GRID_COLOR))
            painter.drawLine(QPointF(x, HEADER_HEIGHT - 6), QPointF(x, self.height()))
            painter.setPen(QColor(TEXT_COLOR))
            painter.drawText(QPointF(x + 3, HEADER_HEIGHT - 8), self._tick_label(sec, step))
            sec += step

    def _paint_row(self, painter: QPainter, index: int, row: ViewRow, plot_left: float, plot_right: float) -> None:
        top = HEADER_HEIGHT + index * ROW_HEIGHT
        painter.setPen(QColor(GRID_COLOR))
        painter.drawLine(QPointF(0, top + ROW_HEIGHT - 1), QPointF(self.width(), top + ROW_HEIGHT - 1))
        painter.setPen(QColor(TEXT_COLOR))
        name = QFontMetrics(self.font()).elidedText(row.name, Qt.ElideRight, NAME_COLUMN_WIDTH - 16)
        painter.drawText(QRectF(8, top, NAME_COLUMN_WIDTH - 16, ROW_HEIGHT), Qt.AlignVCenter | Qt.AlignLeft, name)
        if row.note:
            painter.setPen(QColor(MUTED_TEXT_COLOR))
            painter.drawText(
                QRectF(plot_left + 8, top, plot_right - plot_left - 8, ROW_HEIGHT),
                Qt.AlignVCenter | Qt.AlignLeft, row.note,
            )
            return
        for channel, intervals, color in ((0, row.detect, DETECT_COLOR), (1, row.rwr, RWR_COLOR)):
            band_top, band_height = self.band_y(index, channel)
            for start_sec, end_sec in intervals:
                left = max(self.x_for(start_sec), plot_left)
                right = min(self.x_for(end_sec), plot_right)
                if right < plot_left or left > plot_right:
                    continue
                # A single sample is a zero-length interval; 2 px keeps it visible.
                painter.fillRect(QRectF(left, band_top, max(right - left, 2.0), band_height), QColor(color))

    # -- input -----------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        x = event.position().x()
        if event.button() == Qt.LeftButton and x >= NAME_COLUMN_WIDTH:
            self.time_clicked.emit(min(max(self.sec_for(x), 0.0), self._axis_span_sec))
        super().mousePressEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta()
        steps = (delta.y() or delta.x()) / 120.0
        if event.modifiers() & Qt.ControlModifier:
            x = event.position().x()
            self.zoom(_WHEEL_ZOOM_STEP ** steps, self.sec_for(x) if x >= NAME_COLUMN_WIDTH else None)
        else:
            self.pan(-_WHEEL_PAN_FRACTION * steps)
        event.accept()


class TimelinePanel(QWidget):
    """The Timeline dock's contents: a legend and Zoom in / Zoom out / Fit
    buttons above the TimelineView, which scrolls vertically when there are
    more rows than fit."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = TimelineView()
        header = QHBoxLayout()
        header.setContentsMargins(4, 2, 4, 2)
        for color, text in ((DETECT_COLOR, "Emitter detects SUT"), (RWR_COLOR, "SUT RWR detects emitter")):
            header.addWidget(QLabel(f'<span style="color:{color}">&#9632;</span> {text}'))
        header.addStretch(1)
        hint = QLabel("Wheel: scroll  ·  Ctrl+wheel: zoom")
        hint.setObjectName("mutedLabel")
        header.addWidget(hint)
        for text, slot in (("Zoom in", lambda: self.view.zoom(2.0)), ("Zoom out", lambda: self.view.zoom(0.5)),
                           ("Fit", self.view.fit)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            header.addWidget(button)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.view)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(header)
        layout.addWidget(scroll, stretch=1)
```

Append to the STK-style block at the end of `fgcore/gui/theme.qss` (Task 6), for the hint text:

```css
QLabel#mutedLabel {
    color: #7f93a8;
}
```

- [ ] **Step 5: Wire the Timeline into `MainWindow`**

In `fgcore/gui/main_window.py`:

1. Imports: `from fgcore.timeline_model import TimelineModel` and `from fgcore.gui.widgets.timeline_view import TimelinePanel, ViewRow`.
2. In `__init__`, before `_build_workspace`:

```python
        # Timeline dock (spec section 6). _timeline_model collects bars
        # from each detection pass (_record_timeline_sample);
        # _refresh_timeline pushes them to the view at 4 Hz.
        # _timeline_shown_revision is the model revision last pushed (-1 =
        # push on the next refresh, -2 = the "no scenario" text is shown).
        self._timeline_model = TimelineModel()
        self._timeline_panel = TimelinePanel()
        self._timeline_panel.view.time_clicked.connect(self._on_timeline_time_clicked)
        self._timeline_shown_revision = -1
```

3. In `_build_workspace`, make the Timeline the first bottom dock, visible, so the hidden Logging/Replay/Console docks tabify behind it:

```python
        for key, title, widget, scroll, visible in (
            ("timelineDock", "Timeline", self._timeline_panel, False, True),
            ("loggingDock", "Data Logging", self._logging_panel, True, False),
            ("replayDock", "Replay", self._replay_panel, True, False),
            ("consoleDock", "Console", self._console_panel, False, False),
        ):
            self._add_dock(key, title, widget, bottom, visible, scroll=scroll)
            bottom_keys.append(key)
```

4. In `_update_los_readings`, in the `telemetry_is_stale` branch after `self._chain_tracker.pause(time.time())`, add `self._timeline_model.pause()`. In the fresh branch, after the `if self._coverage_tracker.is_running:` block, add `self._record_timeline_sample()`. In `_disconnect`, next to its `self._chain_tracker.pause(...)` call, add `self._timeline_model.pause()`.
5. Add:

```python
    # -- Timeline ----------------------------------------------------------------

    def _record_timeline_sample(self) -> None:
        """One Timeline sample from this detection pass (ruling 26): red =
        this emitter detects the SUT (radar Pd or EOIR >= 0.5, Coverage
        FoM's thresholds), amber = the SUT's RWR detects this emitter.
        Stamped with the scenario clock, so bars don't grow while paused.
        In Replay mode nothing is recorded and open bars are closed."""
        if self._scenario_info is None:
            return
        if self._animation_toolbar.mode() != "live":
            self._timeline_model.pause()
            return
        samples = {}
        for marker in self._emitter_markers:
            if marker.id is None:
                continue
            detected = (
                (self._sut_detection_by_marker_id.get(marker.id) or 0.0) >= 0.5
                or (self._eoir_by_marker_id.get(marker.id) or 0.0) >= 0.5
            )
            samples[marker.id] = (marker.name, detected, bool(self._sut_rwr_by_marker_id.get(marker.id, False)))
        self._timeline_model.record(self._scenario_clock.now_utc(), samples)

    def _refresh_timeline(self, now: datetime | None) -> None:
        """Pushes the live Timeline to its view (4 Hz, from
        _on_clock_display_tick). The axis runs from the scenario start to
        the later of its stop time and now, so it grows after Extend or
        Keep flying. The cursor sits at now. Rows are rebuilt only when the
        model changed."""
        view = self._timeline_panel.view
        info = self._scenario_info
        if info is None or now is None:
            if self._timeline_shown_revision != -2:
                self._timeline_shown_revision = -2
                view.set_rows([])
                view.set_cursor(None)
                view.set_empty_text("Open or create a scenario to see the Timeline.")
            return
        start = info.start_utc
        view.set_axis((max(info.stop_utc, now) - start).total_seconds(), start)
        view.set_cursor((now - start).total_seconds())
        if self._timeline_model.revision == self._timeline_shown_revision:
            return
        self._timeline_shown_revision = self._timeline_model.revision

        def seconds(intervals):
            return tuple(((a - start).total_seconds(), (b - start).total_seconds()) for a, b in intervals)

        rows = [ViewRow(row.name, seconds(row.detect), seconds(row.rwr)) for row in self._timeline_model.rows()]
        view.set_rows(rows)
        view.set_empty_text(
            "" if rows else "Detection bars appear here while the scenario plays with FlightGear connected."
        )

    def _show_replay_timeline(self) -> None:
        """Replay (ruling 11): the axis is the recording's span, one row
        per recorded emitter reading "not recorded" (the flight log keeps
        positions, not detection results)."""
        view = self._timeline_panel.view
        names = [trajectory["name"] for trajectory in self._replay_emitter_trajectories.values()]
        view.set_axis(self._replay_duration_sec, None)
        view.set_rows([ViewRow(name, note="not recorded") for name in names])
        view.set_empty_text("" if names else "This recording has no emitters.")
        view.set_cursor(0.0)
        # The live rows are pushed again after Exit Replay.
        self._timeline_shown_revision = -1

    def _on_timeline_time_clicked(self, sec: float) -> None:
        """Clicking the Timeline seeks in Replay. The live clock is
        FlightGear's, so there it only explains why nothing happened."""
        if self._animation_toolbar.mode() == "replay" and self._replay_duration_sec > 0:
            self._on_replay_seek_requested(sec / self._replay_duration_sec)
        else:
            self.statusBar().showMessage("Seeking on the Timeline works in Replay. Use Reset to Start to rewind.", 4000)
```

6. Task 13 code changes:
   - In `_on_clock_display_tick`, call `self._refresh_timeline(None)` in the `info is None` branch, and `self._refresh_timeline(now)` right after `set_clock_text(format_utc(now))`.
   - In `_show_replay_state`, after the mode check, add `self._timeline_panel.view.set_cursor(position_sec)`.
   - In the successful-load code in `_on_replay_session_load_requested`, after `self._animation_toolbar.set_mode("replay", ...)`, add `self._show_replay_timeline()`.
   - In `_leave_replay_mode`, before `self._on_clock_display_tick()`, add `self._timeline_shown_revision = -1`.
   - In `reset_to_start`, after `self._apply_scenario_start()`, add `self._timeline_model.clear()`.
7. In `_clear_scenario_objects` (Task 8), add `self._timeline_model.clear()`.

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_timeline.py`
Expected: `ALL_CHECKS_PASSED`

Run `python verify_animation_toolbar.py` too, recreating it from Task 13 Step 1 if it was already deleted. Task 14 edits the same methods, and that script must still print `ALL_CHECKS_PASSED`.

- [ ] **Step 7: Delete the verify scripts and commit**

```bash
rm -f verify_timeline.py verify_animation_toolbar.py
git add fgcore/timeline_model.py fgcore/gui/widgets/timeline_view.py fgcore/gui/main_window.py fgcore/gui/theme.qss
git commit -m "feat(ui): Timeline dock - live red/amber detection bars per emitter on the scenario axis, zoom/pan/fit, replay rows and click-to-seek

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---


### Task 15: Insert Object dialog, Insert menu and map click-to-insert

Spec section 7, plus the Insert menu and toolbar entry from section 3:
- **Left, Scenario Objects:** Aircraft (airborne emitter), Facility (ground radar site), Ship, Marine craft, Waypoint, Destination.
- **Left, Attached Objects:** Radar and EOIR Sensor, greyed out with the tooltip "Coming in the next update (Phase 0b)".
- **Right, Select a Method:** Click on 2D Map (default), Define Properties, From Airport Database, Insert Default (map centre, Platform Library defaults).
- **After inserting:** the new object is selected and its Properties window opens, except for Insert Default.
- **Existing paths:** the map's right-click Add Emitter keeps working through the same `_on_emitter_added`.

Rulings for this task (add them to the ledger):
- **Ruling 27 (waypoints and destinations):** a new waypoint or destination is selected, but no Properties window opens: map points have only a name (ruling 19). A waypoint keeps the existing waypoint flow (`_on_point_added`): it asks for the altitude and speed to fly to it and adds it to FlightGear's route. So Waypoint has no Insert Default, which must not open a dialog.
- **Ruling 28 (destination = airport):** FlightGear's route manager takes a destination airport, not a point. So Destination offers only From Airport Database. It creates a `DESTINATION` marker named "ICAO Name" and calls the existing `_on_route_destination_set(icao, "")`. Without a connection, the status bar says to connect to set it on the route manager.
- **Ruling 29 (new names and selection):** inserted objects are named after their type plus the lowest unused number ("Facility 1", "Facility 2", and so on). Objects added with the map's right-click menu are now selected too, so every way of adding an object behaves the same.

**Files:**
- Create: `fgcore/gui/widgets/insert_object_dialog.py`
- Modify: `fgcore/gui/widgets/map_view.py` (`insert_click_requested`, `set_armed_insert_kind`, `_armed_insert`)
- Modify: `fgcore/gui/main_window.py`
- Test: `verify_insert_object.py`

**Interfaces:**
- Consumes: `AirportChoice`, `airport_choices()` (Task 7, `fgcore.gui.widgets.scenario_forms`); `make_error_label`, `set_field_error` (Task 7, `fgcore.gui.widgets.field_errors`); `icon()` (Task 6); `DEFAULT_EMITTER_RANGE_KM`, `DEFAULT_EMITTER_MAST_HEIGHT_M` (`fgcore.gui.widgets.add_emitter_dialog`, kept by Task 11); `_on_map_marker_selected`, `_on_object_properties_requested` (Tasks 10 and 12a); `MapView.set_selected_marker` (Task 10); `_properties_windows.window(key)` (Task 12a); `_layout_actions`, `set_workspace_layout`, `_scenario_toolbar`, `_menus` (Task 9); `_set_scenario_modified` (Task 8).
- Produces:
  - `fgcore.gui.widgets.insert_object_dialog`: constants `METHOD_MAP_CLICK = "map_click"`, `METHOD_DEFINE = "define"`, `METHOD_AIRPORT = "airport"`, `METHOD_DEFAULT = "default"`, `DEFAULT_AIRBORNE_ALTITUDE_FT = 3000.0`, `PHASE_0B_TOOLTIP`, `OBJECT_TYPES` ((kind, label, icon name) in list order), `KIND_LABELS`; functions `unique_object_name(base, existing_names) -> str`, `methods_for_kind(kind) -> tuple[str, ...]`; `InsertObjectDialog(airports, default_position, initial_kind=None, parent=None)` with `select_kind(kind)`, `selected_kind() -> MarkerKind | None`, `set_method(key)`, `method() -> str | None`, `position() -> (lat, lon)`, `altitude_ft() -> float`, `airport() -> AirportChoice | None`
  - `MapView`: signal `insert_click_requested(float, float, object)` (lat, lon, MarkerKind); `set_armed_insert_kind(kind | None)`
  - `MainWindow`: `_insert_object_action`; `open_insert_object_dialog(kind=None)`, `_insert_object(kind, method, lat=None, lon=None, altitude_ft=DEFAULT_AIRBORNE_ALTITUDE_FT, airport=None) -> int | None`, `_create_object(kind, lat, lon, altitude_ft, airport=None, open_properties=True) -> int | None`, `_on_insert_map_click(lat, lon, kind)`, `_select_new_object(marker_id)`, `_on_map_point_added(...)`, `_on_map_emitter_added(...)`. `_on_emitter_added` gains `altitude_ft: float = 3000.0` and returns the new marker id. `_on_point_added` returns the new marker id, or None if its dialog was cancelled.

- [ ] **Step 1: Write the failing test**

Create `verify_insert_object.py`:

```python
import os, sys, tempfile
from datetime import datetime, timedelta, timezone
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
TMP = tempfile.mkdtemp(prefix="fc_verify_")

from fgcore.gui.widgets.insert_object_dialog import (
    METHOD_AIRPORT, METHOD_DEFAULT, METHOD_DEFINE, METHOD_MAP_CLICK, PHASE_0B_TOOLTIP, InsertObjectDialog,
    methods_for_kind, unique_object_name,
)
from fgcore.gui.widgets.scenario_forms import AirportChoice
from fgcore.mapping.models import MarkerKind

assert unique_object_name("Facility", []) == "Facility 1"
assert unique_object_name("Facility", ["Facility 1", "Ship 1"]) == "Facility 2"
assert unique_object_name("Facility", ["Facility 2"]) == "Facility 1"
assert methods_for_kind(MarkerKind.DESTINATION) == (METHOD_AIRPORT,)
assert METHOD_DEFAULT not in methods_for_kind(MarkerKind.WAYPOINT)

airports = [AirportChoice("VABB", "Mumbai", 19.0887, 72.8679), AirportChoice("VOBL", "Bengaluru", 13.1979, 77.7063)]
dlg = InsertObjectDialog(airports, (12.0, 77.0))
assert dlg.selected_kind() is MarkerKind.EMITTER_AIRBORNE and dlg.method() == METHOD_MAP_CLICK
for key in ("radar", "eoir"):
    item = dlg._attached_items[key]
    assert not (item.flags() & Qt.ItemIsEnabled) and item.toolTip() == PHASE_0B_TOOLTIP
assert dlg._altitude_spin.isEnabled() and dlg.position() == (12.0, 77.0)
dlg.select_kind(MarkerKind.EMITTER_STATIC)
assert not dlg._altitude_spin.isEnabled(), "altitude is for aircraft only"
dlg.select_kind(MarkerKind.WAYPOINT)
assert not dlg._method_buttons[METHOD_DEFAULT].isEnabled()
dlg.select_kind(MarkerKind.DESTINATION)
assert dlg.method() == METHOD_AIRPORT and not dlg._method_buttons[METHOD_MAP_CLICK].isEnabled()
dlg._airport_combo.setCurrentText("nowhere")
dlg.accept()
assert dlg.result() != QDialog.Accepted and dlg._airport_error.text()
dlg._airport_combo.setCurrentText("vobl")
assert dlg.airport().icao == "VOBL", "a typed ICAO code is enough"
dlg.accept()
assert dlg.result() == QDialog.Accepted
dlg2 = InsertObjectDialog(airports, (12.0, 77.0), initial_kind=MarkerKind.EMITTER_SHIP)
assert dlg2.selected_kind() is MarkerKind.EMITTER_SHIP

import fgcore.gui.main_window as mw
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition


class FakeWaypointDialog:
    """Stands in for WaypointTargetDialog so _on_point_added never opens a real modal."""
    def __init__(self, *args, **kwargs):
        pass
    def exec(self):
        return QDialog.Accepted
    def altitude_ft(self):
        return 5000.0
    def speed_kt(self):
        return 150.0


mw.WaypointTargetDialog = FakeWaypointDialog
main = mw.MainWindow(db_path=os.path.join(TMP, "verify.sqlite3"))
assert main._insert_object_action in main._scenario_toolbar.actions()
assert main._insert_object_action in main._menus["insert"].actions()
assert len(main._menus["insert"].actions()) >= 8  # Insert Object..., separator, six types
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
assert main.start_new_scenario(ScenarioInfo(
    name="Alpha", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
    start_position=StartPosition(mode="runway", airport_icao="VOBL", lat=13.1979, lon=77.7063)))
markers = lambda: {m.id: m for m in main._marker_store.load_all()}

# Click on 2D Map: arms the map, the click creates "Facility 1", selects it and opens Properties
assert main._insert_object(MarkerKind.EMITTER_STATIC, METHOD_MAP_CLICK) is None
view = main._map_panel.map_view
assert view._armed_emitter_kind is MarkerKind.EMITTER_STATIC and view._armed_insert
view.resize(600, 400)
press = QMouseEvent(QEvent.MouseButtonPress, QPointF(300, 200), QPointF(300, 200), Qt.LeftButton, Qt.LeftButton,
                    Qt.NoModifier)
view.mousePressEvent(press)
assert view._armed_emitter_kind is None and not view._armed_insert
facility = next(m for m in markers().values() if m.name == "Facility 1")
assert facility.kind is MarkerKind.EMITTER_STATIC
assert main._selected_object_id == facility.id and view.selected_marker_id() == facility.id
assert main._object_browser_panel.selected_marker_id() == facility.id
assert main._properties_windows.window(("marker", facility.id)) is not None
radar_default, _eoir_default = main._platform_defaults_for_kind(MarkerKind.EMITTER_STATIC)
assert facility.radar_preset_id == radar_default

# Insert Default: map centre, no Properties window
default_id = main._insert_object(MarkerKind.EMITTER_STATIC, METHOD_DEFAULT)
assert markers()[default_id].name == "Facility 2"
center = view.center_latlon()
assert abs(markers()[default_id].lat - center[0]) < 1e-9 and abs(markers()[default_id].lon - center[1]) < 1e-9
assert main._properties_windows.window(("marker", default_id)) is None and main._selected_object_id == default_id

# Define Properties for an aircraft: typed position and altitude
aircraft_id = main._insert_object(MarkerKind.EMITTER_AIRBORNE, METHOD_DEFINE, lat=12.5, lon=77.5, altitude_ft=8000.0)
assert markers()[aircraft_id].name == "Aircraft 1" and (markers()[aircraft_id].lat, markers()[aircraft_id].lon) == (12.5, 77.5)
assert main._airborne_emitter_state[aircraft_id]["altitude_ft"] == 8000.0
assert main._properties_windows.window(("marker", aircraft_id)) is not None

# From Airport Database: a ship at the airport's reference point
ship_id = main._insert_object(MarkerKind.EMITTER_SHIP, METHOD_AIRPORT, airport=airports[1])
assert (markers()[ship_id].lat, markers()[ship_id].lon) == (13.1979, 77.7063)

# Destination: airport only, a DESTINATION marker, selected, no Properties
assert main._insert_object(MarkerKind.DESTINATION, METHOD_MAP_CLICK) is None, "map click isn't offered for a destination"
dest_id = main._insert_object(MarkerKind.DESTINATION, METHOD_AIRPORT, airport=airports[0])
assert markers()[dest_id].kind is MarkerKind.DESTINATION and markers()[dest_id].name == "VABB Mumbai"
assert main._selected_object_id == dest_id and main._properties_windows.window(("marker", dest_id)) is None

# Waypoint: the existing waypoint flow (altitude/speed asked), selected, no Properties
wp_id = main._insert_object(MarkerKind.WAYPOINT, METHOD_DEFINE, lat=13.0, lon=77.0)
assert markers()[wp_id].kind is MarkerKind.WAYPOINT and markers()[wp_id].name == "Waypoint 1"
assert main._selected_object_id == wp_id and main._properties_windows.window(("marker", wp_id)) is None

# The map's right-click Add Emitter path selects the new object too
main._on_map_emitter_added(12.1, 77.1, MarkerKind.EMITTER_MARINE, "Boat", 50.0, 10.0, None, None, None, None, None)
boat = next(m for m in markers().values() if m.name == "Boat")
assert main._selected_object_id == boat.id
assert main.isWindowModified()

main.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `python verify_insert_object.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'fgcore.gui.widgets.insert_object_dialog'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/insert_object_dialog.py`**

```python
"""InsertObjectDialog - Insert > Insert Object... (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 7), laid out like STK's
Insert STK Objects dialog: object types on the left, insert methods on
the right.

Left, Scenario Objects: Aircraft (airborne emitter), Facility (ground
radar site), Ship, Marine craft, Waypoint, Destination. Left, Attached
Objects: Radar and EOIR Sensor, greyed out until Phase 0b. Right, Select
a Method:
- Click on 2D Map (default): the dialog closes and the next click on the
  2D map places the object.
- Define Properties: latitude and longitude typed in.
- From Airport Database: at an airport from FlightCore's offline list.
- Insert Default: at the centre of the 2D map with the Platform Library's
  defaults, without opening Properties.
Aircraft also take an altitude. Not every method fits every type
(methods_for_kind): Waypoint has no Insert Default, because it always
asks for the altitude and speed to fly to it (ruling 27), and a
Destination is always an airport (ruling 28).

The dialog only collects the choice. MainWindow._insert_object creates
the object."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QCompleter, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from fgcore.gui.icons import icon
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.scenario_forms import AirportChoice
from fgcore.mapping.models import MarkerKind

METHOD_MAP_CLICK = "map_click"
METHOD_DEFINE = "define"
METHOD_AIRPORT = "airport"
METHOD_DEFAULT = "default"
DEFAULT_AIRBORNE_ALTITUDE_FT = 3000.0
PHASE_0B_TOOLTIP = "Coming in the next update (Phase 0b)"

# (kind, label, icon name), in list order. The label is also the base of
# new object names ("Facility 1").
OBJECT_TYPES = (
    (MarkerKind.EMITTER_AIRBORNE, "Aircraft", "aircraft"),
    (MarkerKind.EMITTER_STATIC, "Facility", "facility"),
    (MarkerKind.EMITTER_SHIP, "Ship", "ship"),
    (MarkerKind.EMITTER_MARINE, "Marine craft", "marine"),
    (MarkerKind.WAYPOINT, "Waypoint", "waypoint"),
    (MarkerKind.DESTINATION, "Destination", "destination"),
)
KIND_LABELS = {kind: label for kind, label, _icon_name in OBJECT_TYPES}
_ATTACHED_TYPES = (("radar", "Radar", "radar"), ("eoir", "EOIR Sensor", "sensor"))
_METHODS = (
    (METHOD_MAP_CLICK, "Click on 2D Map", "After Insert, click the 2D map where the object goes. Esc cancels."),
    (METHOD_DEFINE, "Define Properties", "Type the position. The Properties window opens next."),
    (METHOD_AIRPORT, "From Airport Database", "Place it at an airport from FlightCore's airport list."),
    (METHOD_DEFAULT, "Insert Default",
     "Place it at the centre of the 2D map with the Platform Library's defaults. Properties don't open."),
)
_METHOD_DESCRIPTIONS = {key: description for key, _text, description in _METHODS}
_ALL_METHODS = tuple(key for key, _text, _description in _METHODS)
_METHODS_BY_KIND = {
    MarkerKind.WAYPOINT: (METHOD_MAP_CLICK, METHOD_DEFINE, METHOD_AIRPORT),
    MarkerKind.DESTINATION: (METHOD_AIRPORT,),
}


def unique_object_name(base: str, existing_names) -> str:
    """base plus the lowest number not already used: "Facility 1",
    "Facility 2", ... (ruling 29)."""
    taken = set(existing_names)
    number = 1
    while f"{base} {number}" in taken:
        number += 1
    return f"{base} {number}"


def methods_for_kind(kind: MarkerKind) -> tuple[str, ...]:
    """The insert methods offered for kind, in dialog order."""
    return _METHODS_BY_KIND.get(kind, _ALL_METHODS)


def _coordinate_spin(minimum: float, maximum: float, value: float) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(6)
    spin.setSingleStep(0.01)
    spin.setValue(value)
    return spin


class InsertObjectDialog(QDialog):
    def __init__(
        self,
        airports: list[AirportChoice],
        default_position: tuple[float, float],
        initial_kind: MarkerKind | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Insert Object")
        self.setObjectName("insertObjectDialog")
        self.resize(640, 420)
        self._airports = airports

        # -- left: object types ------------------------------------------------
        self._kind_list = QListWidget()
        self._kind_list.setObjectName("insertObjectList")
        self._kind_items: dict[MarkerKind, QListWidgetItem] = {}
        self._attached_items: dict[str, QListWidgetItem] = {}
        self._add_header("Scenario Objects")
        for kind, label, icon_name in OBJECT_TYPES:
            item = QListWidgetItem(icon(icon_name), label)
            item.setData(Qt.UserRole, kind)
            self._kind_list.addItem(item)
            self._kind_items[kind] = item
        self._add_header("Attached Objects")
        for key, label, icon_name in _ATTACHED_TYPES:
            item = QListWidgetItem(icon(icon_name), label)
            # Disabled, so it is greyed and can't be chosen; item views
            # still show a disabled item's tooltip.
            item.setFlags(Qt.NoItemFlags)
            item.setToolTip(PHASE_0B_TOOLTIP)
            self._kind_list.addItem(item)
            self._attached_items[key] = item
        self._kind_list.currentItemChanged.connect(self._on_kind_changed)
        self._kind_list.itemDoubleClicked.connect(self._on_item_double_clicked)

        # -- right: methods and their inputs -----------------------------------
        method_box = QGroupBox("Select a Method")
        method_layout = QVBoxLayout(method_box)
        self._method_group = QButtonGroup(self)
        self._method_buttons: dict[str, QRadioButton] = {}
        for key, text, description in _METHODS:
            button = QRadioButton(text)
            button.setToolTip(description)
            button.toggled.connect(self._on_method_toggled)
            self._method_group.addButton(button)
            self._method_buttons[key] = button
            method_layout.addWidget(button)
        self._method_description = QLabel()
        self._method_description.setObjectName("mutedLabel")
        self._method_description.setWordWrap(True)
        method_layout.addWidget(self._method_description)

        lat, lon = default_position
        self._lat_spin = _coordinate_spin(-90.0, 90.0, lat)
        self._lon_spin = _coordinate_spin(-180.0, 180.0, lon)
        define_page = QWidget()
        define_form = QFormLayout(define_page)
        define_form.addRow("Latitude (deg):", self._lat_spin)
        define_form.addRow("Longitude (deg):", self._lon_spin)

        self._airport_combo = QComboBox()
        self._airport_combo.setEditable(True)
        self._airport_combo.setInsertPolicy(QComboBox.NoInsert)
        for choice in airports:
            self._airport_combo.addItem(choice.label, choice)
        completer = QCompleter([choice.label for choice in airports], self._airport_combo)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self._airport_combo.setCompleter(completer)
        self._airport_combo.setCurrentIndex(-1)
        self._airport_error = make_error_label()
        airport_page = QWidget()
        airport_form = QFormLayout(airport_page)
        airport_form.addRow("Airport:", self._airport_combo)
        airport_form.addRow("", self._airport_error)

        # One page of inputs per method; Click on 2D Map and Insert Default
        # need none beyond the description.
        self._pages = QStackedWidget()
        self._page_index: dict[str, int] = {}
        for key, page in ((METHOD_MAP_CLICK, QWidget()), (METHOD_DEFINE, define_page),
                          (METHOD_AIRPORT, airport_page), (METHOD_DEFAULT, QWidget())):
            self._page_index[key] = self._pages.addWidget(page)

        self._altitude_spin = QDoubleSpinBox()
        self._altitude_spin.setRange(100.0, 60000.0)
        self._altitude_spin.setDecimals(0)
        self._altitude_spin.setSingleStep(500.0)
        self._altitude_spin.setSuffix(" ft")
        self._altitude_spin.setValue(DEFAULT_AIRBORNE_ALTITUDE_FT)
        altitude_form = QFormLayout()
        altitude_form.addRow("Altitude (aircraft):", self._altitude_spin)

        right = QVBoxLayout()
        right.addWidget(method_box)
        right.addWidget(self._pages)
        right.addLayout(altitude_form)
        right.addStretch(1)
        columns = QHBoxLayout()
        columns.addWidget(self._kind_list, stretch=1)
        columns.addLayout(right, stretch=1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Insert")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(columns, stretch=1)
        layout.addWidget(buttons)

        self.select_kind(initial_kind or MarkerKind.EMITTER_AIRBORNE)

    def _add_header(self, text: str) -> None:
        """A bold, unselectable section title in the type list."""
        item = QListWidgetItem(text)
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setFlags(Qt.ItemIsEnabled)
        self._kind_list.addItem(item)

    # -- choice ----------------------------------------------------------------

    def select_kind(self, kind: MarkerKind) -> None:
        self._kind_list.setCurrentItem(self._kind_items[kind])

    def selected_kind(self) -> MarkerKind | None:
        item = self._kind_list.currentItem()
        data = item.data(Qt.UserRole) if item is not None else None
        return data if isinstance(data, MarkerKind) else None

    def set_method(self, key: str) -> None:
        self._method_buttons[key].setChecked(True)

    def method(self) -> str | None:
        return next((key for key, button in self._method_buttons.items() if button.isChecked()), None)

    def position(self) -> tuple[float, float]:
        """The Define Properties latitude and longitude."""
        return self._lat_spin.value(), self._lon_spin.value()

    def altitude_ft(self) -> float:
        return self._altitude_spin.value()

    def airport(self) -> AirportChoice | None:
        """The airport whose list label, or just ICAO code, is typed in the
        airport box; None if it matches none."""
        text = self._airport_combo.currentText().strip()
        if not text:
            return None
        index = self._airport_combo.findText(text, Qt.MatchFixedString)
        if index >= 0:
            return self._airport_combo.itemData(index)
        return next((choice for choice in self._airports if choice.icao.upper() == text.upper()), None)

    # -- reactions -------------------------------------------------------------

    def _on_kind_changed(self, current, _previous) -> None:
        """Offers only the methods that fit this type, falling back to its
        first method, and enables Altitude for aircraft only."""
        kind = self.selected_kind()
        if kind is None:
            return
        allowed = methods_for_kind(kind)
        for key, button in self._method_buttons.items():
            enabled = key in allowed
            button.setEnabled(enabled)
            button.setToolTip(_METHOD_DESCRIPTIONS[key] if enabled else f"Not available for {KIND_LABELS[kind]}")
        if self.method() not in allowed:
            self.set_method(allowed[0])
        self._altitude_spin.setEnabled(kind is MarkerKind.EMITTER_AIRBORNE)

    def _on_method_toggled(self, checked: bool) -> None:
        if not checked:
            return
        key = self.method()
        self._pages.setCurrentIndex(self._page_index[key])
        self._method_description.setText(_METHOD_DESCRIPTIONS[key])

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        """Double-clicking an object type inserts it with the chosen method, as in STK."""
        if isinstance(item.data(Qt.UserRole), MarkerKind):
            self.accept()

    def accept(self) -> None:
        if self.method() == METHOD_AIRPORT and self.airport() is None:
            set_field_error(self._airport_combo, self._airport_error, "Choose an airport from the list.")
            return
        set_field_error(self._airport_combo, self._airport_error, None)
        super().accept()
```

- [ ] **Step 4: Add the insert click to `MapView`**

In `fgcore/gui/widgets/map_view.py`:

1. Next to `emitter_context_requested`, add the signal:

```python
    # Insert Object's "Click on 2D Map" (set_armed_insert_kind): lat, lon,
    # MarkerKind. MainWindow creates the object with defaults and opens
    # its Properties, instead of the Add Emitter dialog / waypoint prompt
    # an ordinary armed click leads to.
    insert_click_requested = Signal(float, float, object)
```

2. In `__init__`, right after `self._armed_emitter_kind: MarkerKind | None = None`, add:

```python
        # True while _armed_emitter_kind was armed by set_armed_insert_kind,
        # so the click goes to insert_click_requested. Cleared by every
        # set_armed_emitter_kind call (disarming, or arming from the tree).
        self._armed_insert = False
```

3. Make `self._armed_insert = False` the first statement of `set_armed_emitter_kind`, and add after that method:

```python
    def set_armed_insert_kind(self, kind: MarkerKind | None) -> None:
        """Arms one map click for Insert Object's Click on 2D Map. Same
        crosshair, Esc-to-cancel and single-click behaviour as
        set_armed_emitter_kind, but the click is reported through
        insert_click_requested."""
        self.set_armed_emitter_kind(kind)
        self._armed_insert = kind is not None
```

4. In `mousePressEvent`, replace the armed-emitter branch with:

```python
        if event.button() == Qt.LeftButton and self._armed_emitter_kind is not None:
            lat, lon = self._to_latlon(event.position())
            if self._armed_insert:
                self.insert_click_requested.emit(lat, lon, self._armed_emitter_kind)
            else:
                self._request_marker_kind_placement(lat, lon, self._armed_emitter_kind)
            self.set_armed_emitter_kind(None)
            self.armed_kind_consumed.emit()
            return
```

- [ ] **Step 5: Insert menu, toolbar entry and object creation in `MainWindow`**

In `fgcore/gui/main_window.py`:

1. Imports:

```python
from fgcore.gui.widgets.add_emitter_dialog import DEFAULT_EMITTER_MAST_HEIGHT_M, DEFAULT_EMITTER_RANGE_KM
from fgcore.gui.widgets.insert_object_dialog import (
    DEFAULT_AIRBORNE_ALTITUDE_FT, KIND_LABELS, METHOD_AIRPORT, METHOD_DEFAULT, METHOD_MAP_CLICK, OBJECT_TYPES,
    InsertObjectDialog, methods_for_kind, unique_object_name,
)
```

   (`airport_choices` is already imported by Task 12b.)
2. In `__init__`, near the other map connections:
   - change `self._map_panel.point_added_requested.connect(self._on_point_added)` to `...connect(self._on_map_point_added)`;
   - change `self._map_panel.emitter_added_requested.connect(self._on_emitter_added)` to `...connect(self._on_map_emitter_added)`;
   - add `self._map_panel.map_view.insert_click_requested.connect(self._on_insert_map_click)`;
   - add `self._pending_insert_altitude_ft = DEFAULT_AIRBORNE_ALTITUDE_FT`, with the comment `# Insert Object's aircraft altitude, held between Click on 2D Map and the click.`
3. `_on_emitter_added`: add the keyword parameter `altitude_ft: float = 3000.0` after `radar_rf_params`, and pass it to `_register_airborne_emitter` instead of the literal `3000.0`. Add `-> int | None` as the return type, end the method with `return marker.id` (after Task 8's `_set_scenario_modified(True)`), and add to its docstring: "altitude_ft is the starting altitude of an airborne emitter (Insert Object's Altitude). Returns the new marker's id."
4. `_on_point_added`: return type `-> int | None`, `return None` when the dialog is cancelled, and `return marker.id` at the end. Add to its docstring: "Returns the new marker's id, or None if the dialog was cancelled."
5. In `_build_workspace`, right after `self._build_scenario_toolbar()`, call `self._build_insert_menu()`.
6. Add:

```python
    # -- Insert Object (spec section 7) -------------------------------------------

    def _build_insert_menu(self) -> None:
        """Insert > Insert Object... (Ctrl+I, also on the scenario toolbar)
        and one entry per object type, which opens the dialog with that
        type already chosen."""
        self._insert_object_action = QAction(icon("insert"), "Insert Object...", self)
        self._insert_object_action.setShortcut(QKeySequence("Ctrl+I"))
        self._insert_object_action.triggered.connect(lambda: self.open_insert_object_dialog())
        menu = self._menus["insert"]
        menu.addAction(self._insert_object_action)
        menu.addSeparator()
        for kind, label, icon_name in OBJECT_TYPES:
            action = menu.addAction(icon(icon_name), f"{label}...")
            action.triggered.connect(lambda _checked=False, k=kind: self.open_insert_object_dialog(k))
        self._scenario_toolbar.addSeparator()
        self._scenario_toolbar.addAction(self._insert_object_action)

    def open_insert_object_dialog(self, kind: MarkerKind | None = None) -> None:
        if self._scenario_info is None:
            self.statusBar().showMessage("Create or open a scenario first.", 5000)
            return
        dialog = InsertObjectDialog(airport_choices(), self._map_panel.map_view.center_latlon(), kind, self)
        if dialog.exec() != QDialog.Accepted:
            return
        lat, lon = dialog.position()
        self._insert_object(
            dialog.selected_kind(), dialog.method(), lat=lat, lon=lon,
            altitude_ft=dialog.altitude_ft(), airport=dialog.airport(),
        )

    def _insert_object(
        self, kind: MarkerKind, method: str, lat: float | None = None, lon: float | None = None,
        altitude_ft: float = DEFAULT_AIRBORNE_ALTITUDE_FT, airport=None,
    ) -> int | None:
        """Carries out an Insert Object choice. Click on 2D Map only arms
        the map (shown first if the layout hides it); the click finishes
        in _on_insert_map_click. Returns the new marker id, or None when
        nothing was created yet."""
        if method not in methods_for_kind(kind):
            self.statusBar().showMessage(f"A {KIND_LABELS[kind].lower()} can't be inserted that way.", 5000)
            return None
        if method == METHOD_MAP_CLICK:
            if self._layout_actions["3d"].isChecked():
                self.set_workspace_layout("split")
            self._pending_insert_altitude_ft = altitude_ft
            map_view = self._map_panel.map_view
            map_view.set_armed_insert_kind(kind)
            map_view.setFocus()
            self.statusBar().showMessage(
                f"Click the 2D map to place the {KIND_LABELS[kind].lower()}. Esc cancels.", 10000
            )
            return None
        if method == METHOD_AIRPORT:
            lat, lon = airport.lat, airport.lon
        elif method == METHOD_DEFAULT:
            lat, lon = self._map_panel.map_view.center_latlon()
        return self._create_object(kind, lat, lon, altitude_ft, airport=airport,
                                   open_properties=method != METHOD_DEFAULT)

    def _on_insert_map_click(self, lat: float, lon: float, kind: MarkerKind) -> None:
        self._create_object(kind, lat, lon, self._pending_insert_altitude_ft)

    def _create_object(
        self, kind: MarkerKind, lat: float, lon: float, altitude_ft: float, airport=None,
        open_properties: bool = True,
    ) -> int | None:
        """One new scenario object, then selected (ruling 29). Emitters get
        the Platform Library's radar and EOIR for their kind and Add
        Emitter's default range and mast height, through the same
        _on_emitter_added as the map's right-click Add Emitter; their
        Properties window opens unless open_properties is False (Insert
        Default). A waypoint goes through _on_point_added, which asks for
        the altitude and speed to fly to it (ruling 27). A destination is
        an airport set on FlightGear's route manager (ruling 28)."""
        existing_names = [marker.name for marker in self._marker_store.load_all()]
        if kind is MarkerKind.DESTINATION:
            marker = self._marker_store.add(
                MapMarker(kind=MarkerKind.DESTINATION, name=f"{airport.icao} {airport.name}", lat=lat, lon=lon)
            )
            self._refresh_markers()
            if self._autopilot is not None:
                self._on_route_destination_set(airport.icao, "")
            else:
                self.statusBar().showMessage(
                    f"Destination {airport.icao} marked on the map. Connect to FlightGear to set it on the route.",
                    8000,
                )
            self._set_scenario_modified(True)
            marker_id = marker.id
        elif kind is MarkerKind.WAYPOINT:
            marker_id = self._on_point_added(lat, lon, unique_object_name(KIND_LABELS[kind], existing_names))
        else:
            radar_preset_id, eoir_preset_id = self._platform_defaults_for_kind(kind)
            marker_id = self._on_emitter_added(
                lat, lon, kind, unique_object_name(KIND_LABELS[kind], existing_names),
                DEFAULT_EMITTER_RANGE_KM, DEFAULT_EMITTER_MAST_HEIGHT_M, radar_preset_id, eoir_preset_id,
                altitude_ft=altitude_ft,
            )
        if marker_id is None:
            return None
        self._select_new_object(marker_id)
        if open_properties and kind.is_emitter:
            self._on_object_properties_requested(marker_id)
        return marker_id

    def _select_new_object(self, marker_id: int | None) -> None:
        """Selects a just-created object on the map and in the Object Browser."""
        if marker_id is None:
            return
        self._map_panel.map_view.set_selected_marker(marker_id)
        self._on_map_marker_selected(marker_id)

    def _on_map_point_added(self, lat: float, lon: float, name: str) -> None:
        """The map's right-click Add Waypoint Here: added, then selected."""
        self._select_new_object(self._on_point_added(lat, lon, name))

    def _on_map_emitter_added(
        self, lat, lon, kind, name, range_km, mast_height_agl_m, radar_preset_id, eoir_sensor_preset_id,
        facing_deg=None, sector_width_deg=None, radar_rf_params=None,
    ) -> None:
        """The map's right-click Add Emitter (MapPanel.emitter_added_requested):
        added, then selected (ruling 29)."""
        self._select_new_object(self._on_emitter_added(
            lat, lon, kind, name, range_km, mast_height_agl_m, radar_preset_id, eoir_sensor_preset_id,
            facing_deg, sector_width_deg, radar_rf_params,
        ))
```

   Add `QAction` and `QKeySequence` to the QtGui import if they're not already imported.

- [ ] **Step 6: Run the test and confirm it passes**

Run: `python verify_insert_object.py`
Expected: `ALL_CHECKS_PASSED`

- [ ] **Step 7: Delete the verify script and commit**

```bash
rm verify_insert_object.py
git add fgcore/gui/widgets/insert_object_dialog.py fgcore/gui/widgets/map_view.py fgcore/gui/main_window.py
git commit -m "feat(ui): Insert Object dialog (click on map, define position, airport, default), Insert menu and toolbar entry; new objects are selected

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---


### Task 16: Whole-workspace smoke test and UI consistency sweep

Spec section 10 asks for an offscreen check of the whole flow. The user also asked for "a clean working UI ... check for any bugs and fix bugs". This task runs the whole workspace once, end to end, through the real `WelcomeWindow` and `MainWindow`. It checks the consistency rules every earlier task was meant to follow, and fixes whatever fails at its root.

**Files:**
- Test: `verify_workspace_smoke.py`
- Modify: whichever files the failures point to (expected: none)

**Interfaces:**
- Consumes everything Tasks 1-15 produce. Names used directly: `WelcomeWindow(db_path=..., auto_launch=False).main_window`; `start_new_scenario`, `save_scenario`, `close_scenario`, `open_scenario_file`, `build_new_scenario_dialog`, `open_scenario_properties`, `open_sut_properties`, `_on_object_properties_requested`, `_properties_windows.window/close_all`, `_insert_object`, `set_workspace_layout`, `_docks`, `_menus`, `_scenario_toolbar`, `_animation_toolbar`, `_connection_settings`, `_map_panel.map_view.set_armed_insert_kind`; `gui_app._STYLE_PATH`, `gui_app._ICONS_DIR`; `build_scenario_dict`, `save_scenario_file`.
- Produces: no new names.

- [ ] **Step 1: Write the smoke test**

Create `verify_workspace_smoke.py`:

```python
import os, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QEvent, Qt, qInstallMessageHandler
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QMessageBox, QToolButton
qt_messages = []
qInstallMessageHandler(lambda _mode, _context, message: qt_messages.append(message))
app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
TMP = tempfile.mkdtemp(prefix="fc_verify_")

# The real theme, loaded the way fgcore/gui/app.py loads it (parse errors are caught at the end)
import fgcore.gui.app as gui_app
app.setStyleSheet(gui_app._STYLE_PATH.read_text(encoding="utf-8").replace("{ICONS_DIR}", gui_app._ICONS_DIR.as_posix()))

# 1. Nothing refers to removed code (targeted folders only: fgcore/ also holds ~300k map tiles)
REMOVED = ("ReplayTransportBar", "ScenarioSetupWindow", "ScenarioPlanDialog", "PlatformLibraryDialog",
           "set_simulation_mode_active", "simulation_start_requested", "_build_flight_tab", "style.qss",
           "Bahnschrift", "_last_airborne_tick_monotonic")
sources = [ROOT / "main.py", *ROOT.glob("fgcore/*.py"), *ROOT.glob("fgcore/gui/**/*.py"), *ROOT.glob("fgcore/gui/*.qss"),
           *ROOT.glob("fgcore/mapping/*.py"), *ROOT.glob("fgcore/autopilot/*.py"),
           *ROOT.glob("fgcore/platform_models/*.py")]
for path in sources:
    text = path.read_text(encoding="utf-8")
    for name in REMOVED:
        assert name not in text, f"{path.relative_to(ROOT)} still mentions {name}"
# New widgets are styled only by theme.qss (spec section 8)
for name in ("animation_toolbar", "stop_time_bar", "timeline_view", "insert_object_dialog", "welcome_window",
             "new_scenario_dialog", "properties_window", "object_property_pages", "scenario_property_pages",
             "object_browser_panel", "emitter_form", "connection_settings_dialog"):
    text = (ROOT / "fgcore" / "gui" / "widgets" / f"{name}.py").read_text(encoding="utf-8")
    assert "setStyleSheet(" not in text, f"{name}.py styles itself instead of using theme.qss"

# 2. Welcome window -> new scenario -> objects
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.gui.widgets.insert_object_dialog import METHOD_DEFAULT, METHOD_DEFINE, InsertObjectDialog
from fgcore.gui.widgets.connection_settings_dialog import ConnectionSettingsDialog
from fgcore.gui.widgets.scenario_forms import airport_choices
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario import build_scenario_dict, save_scenario_file
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=str(Path(TMP) / "verify.sqlite3"), auto_launch=False)
main = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="Smoke", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBL", lat=13.1979, lon=77.7063))
assert main.start_new_scenario(info) and "Smoke" in main.windowTitle()
facility = main._insert_object(MarkerKind.EMITTER_STATIC, METHOD_DEFAULT)
main._insert_object(MarkerKind.EMITTER_SHIP, METHOD_DEFAULT)
main._insert_object(MarkerKind.EMITTER_AIRBORNE, METHOD_DEFINE, lat=13.3, lon=77.9, altitude_ft=6000.0)
main._properties_windows.close_all()
assert not main._animation_toolbar._play_pause_action.isEnabled(), "live time controls wait for FlightGear"

# 3. Menus: every entry has text, no shortcut is used twice
actions = []
def walk(menu):
    for action in menu.actions():
        if action.menu() is not None:
            walk(action.menu())
        elif not action.isSeparator():
            actions.append(action)
for menu_action in main.menuBar().actions():
    assert menu_action.text().replace("&", "").strip(), "every menu has a title"
    walk(menu_action.menu())
actions = list(dict.fromkeys(actions))
assert all(a.text().strip() for a in actions)
shortcuts = [a.shortcut().toString() for a in actions if not a.shortcut().isEmpty()]
assert len(shortcuts) == len(set(shortcuts)), f"a shortcut is used twice: {sorted(shortcuts)}"

# 4. Toolbars: every button has an icon and a tooltip
for toolbar in (main._scenario_toolbar, main._animation_toolbar):
    for action in toolbar.actions():
        if action.isSeparator() or not isinstance(toolbar.widgetForAction(action), QToolButton):
            continue
        assert not action.icon().isNull(), f"{toolbar.objectName()}: '{action.text()}' has no icon"
        assert action.toolTip(), f"{toolbar.objectName()}: '{action.text()}' has no tooltip"

# 5. Docks: all present, named, in View, toggle cleanly; layouts; saved state round-trips
expected_docks = {"objectBrowserDock", "telemetryDock", "autopilotDock", "navigationDock", "patternsDock",
                  "emittersDock", "rwrScopeDock", "propertyTreeDock", "timelineDock", "loggingDock", "replayDock",
                  "consoleDock"}
assert set(main._docks) == expected_docks, set(main._docks) ^ expected_docks
view_actions = set(main._menus["view"].actions())
for key, dock in main._docks.items():
    assert dock.objectName() == key and dock.toggleViewAction() in view_actions, key
    dock.toggleViewAction().trigger()
    dock.toggleViewAction().trigger()
for name, map_visible, fg_visible in (("map", True, False), ("3d", False, True), ("split", True, True)):
    main.set_workspace_layout(name)
    assert main._map_panel.isVisibleTo(main) == map_visible, name
    assert main._flightgear_view_container.isVisibleTo(main) == fg_visible, name
assert main.restoreState(main.saveState())

# 6. Every dialog and Properties window has one QDialogButtonBox (ruling 18)
dialogs = [InsertObjectDialog(airport_choices(), (13.0, 77.0), parent=main),
           ConnectionSettingsDialog(main._connection_settings, False, main), main.build_new_scenario_dialog()]
main.open_scenario_properties()
main.open_sut_properties()
main._on_object_properties_requested(facility)
dialogs += [main._properties_windows.window(key) for key in ("scenario", "sut", ("marker", facility))]
for dialog in dialogs:
    assert dialog is not None
    boxes = dialog.findChildren(QDialogButtonBox, options=Qt.FindDirectChildrenOnly)
    assert len(boxes) == 1, f"'{dialog.windowTitle()}' has {len(boxes)} button boxes"
main._properties_windows.close_all()
for dialog in dialogs[:3]:
    dialog.deleteLater()

# 7. Esc cancels an armed insert
view = main._map_panel.map_view
view.set_armed_insert_kind(MarkerKind.EMITTER_SHIP)
view.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
assert view._armed_emitter_kind is None and not view._armed_insert

# 8. Save, close back to Welcome, reopen: same objects and metadata
assert main.save_scenario()
path = main._scenario_path
saved = sorted((m.name, m.kind.value) for m in main._marker_store.load_all() if m.kind.is_emitter)
assert len(saved) == 3
assert main.close_scenario() and main._scenario_info is None
assert main.open_scenario_file(path)
assert sorted((m.name, m.kind.value) for m in main._marker_store.load_all() if m.kind.is_emitter) == saved
assert main._scenario_info.start_utc == start and main._scenario_info.start_position.airport_icao == "VOBL"

# 9. A file written before scenario metadata existed still opens
old_path = str(Path(TMP) / "old_format.json")
save_scenario_file(old_path, build_scenario_dict("Old format", [], None, None))
assert main.open_scenario_file(old_path) and main._scenario_info is not None

welcome.close()
app.processEvents()

# 10. Qt reported no stylesheet, layout or connection problems along the way
BAD = ("Could not parse", "Attempting to add", "already has a layout", "QObject::connect", "Unknown property",
       "QPainter::")
problems = [m for m in qt_messages if any(b in m for b in BAD)]
assert not problems, problems
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it**

Run: `python verify_workspace_smoke.py`
Expected: `ALL_CHECKS_PASSED`. Earlier tasks were each built to these rules, so a failure here is a real bug, most likely where two tasks meet.

- [ ] **Step 3: Fix each failure at its root**

For each failed assertion, use superpowers:systematic-debugging. Read the message and the code it names, find the cause, fix it in the file at fault, and re-run. Never weaken, skip or delete a check to make it pass. If a check itself is wrong (it asserts something the spec doesn't require), record that in the ledger as a ruling with the reason, and fix the check. Commit each fix on its own:

```bash
git add <the files you fixed>
git commit -m "fix(ui): <what was wrong, in one line>

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 4: Read through the new UI against the consistency rules**

Open each file the smoke test lists in its `setStyleSheet` check, plus `map_view.py` and `main_window.py`'s workspace sections. Check every user-visible string and control against these rules, and fix any that break them. Commit as in Step 3, or skip the commit if nothing changed.
- Labels and buttons say what happens, in sentence case ("Insert", "Extend by 1 hour"), not a bare "OK" where a more specific word fits.
- Every control that can be disabled has a tooltip saying why when it is disabled. Examples: "Play - connect to FlightGear first", and the Phase 0b items.
- Every error shows under its own field through `set_field_error`, not as a message box, except file read/write failures.
- No new widget calls `exec()` from a timer or a telemetry handler.

- [ ] **Step 5: Review the re-hosted panels (spec section 9, item 4)**

These panels were moved into docks or Properties pages without other edits, so no earlier task review read them: `telemetry_panel.py`, `autopilot_panel.py`, `navigation_panel.py`, `patterns_panel.py`, `emitters_panel.py`, `rwr_scope_panel.py`, `property_tree_panel.py`, `logging_panel.py`, `replay_panel.py`, `console_panel.py`, `environment_panel.py`, `route_manager_panel.py`, `flightgear_launcher_panel.py`, `waypoint_target_dialog.py`, `export_pdw_dialog.py`, `manage_sessions_dialog.py` (all in `fgcore/gui/widgets/`). Read each one and look for code that assumes its old home:
- `self.parent()`, `self.window()` or `parentWidget()` cast to a specific class, or a lookup of a tab index or tab text (the tabs are gone);
- a fixed minimum width over 360 px, which stops a right-hand dock from narrowing;
- a `CollapsibleSection` that now sits alone in a dock and starts collapsed, which shows an empty dock;
- `exec()` on a dialog created without a parent, which can open behind the main window;
- a `QMessageBox` used for field validation instead of `set_field_error`.

Fix each real finding in that file, re-run `verify_workspace_smoke.py`, and commit it on its own as in Step 3. Note each finding and its commit in the ledger. If a file is clean, note that too.

- [ ] **Step 6: Compile check, delete the script**

Run: `python -m compileall -q main.py fgcore/gui fgcore/mapping fgcore/autopilot fgcore/scenario_clock.py fgcore/timeline_model.py`
Expected: no output.

```bash
rm verify_workspace_smoke.py
```

There is nothing more to commit unless Steps 3-4 changed files (those fixes are already committed).

---

### Task 17: Documentation, progress log and the live FlightGear checklist

Standing project rules: `progress/PROGRESS_LOG.md` is updated every session, and `progress/HOW_TO_USE.md` whenever user-facing behaviour changes. Comments and docs explain what the code does and how. Spec section 10 lists the checks that need a real FlightGear and the user's own screen. FlightCore's developer never drives the user's screen (no simulated mouse or keyboard), so those checks are handed to the user as a checklist.

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`
- Create: `docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md`

**Interfaces:**
- Consumes: the finished UI from Tasks 1-16. Every statement in the docs must match the code: check each menu name, button text and shortcut against the source with `grep` before writing it.
- Produces: no code.

- [ ] **Step 1: Rewrite the outdated sections of `progress/HOW_TO_USE.md`**

Keep every section about features that didn't change (map tools, autopilot, emitters' detection maths, patterns, and so on), and update only where they say where things are. Make these changes in this order:

1. **"## Connecting"**: FlightCore opens the **Welcome** window, which launches FlightGear if it's installed (as before). Connect and Disconnect are on the right of the status bar. Host and ports are in **Tools > Connection Settings** and are not saved between runs.
2. **"## Startup: the Scenario Setup window"** becomes **"## Startup: the Welcome window"**:
   - **Create a Scenario** opens the New Scenario wizard: name, description, folder, start and stop time (UTC), SUT aircraft, start position (on a runway at an airport, or in the air at a point with altitude, speed and heading).
   - **Open a Scenario** and the recent list open saved `.json` files, including files saved before this update.
   - **Quick Fly** starts an unsaved scenario and unpauses FlightGear straight away, like the old Live Mode.
   - Remove the Live/Simulation mode text.
   - Keep "### The scenario options tree" (it is still on the map tile).
   - Rename "### Simulation Mode's Start Scenario Here right-click" to "### Move SUT Here... (map right-click)", and say it is always available.
3. **"## Five tabs, not one long screen"** becomes **"## The workspace"**. Cover:
   - the menu bar (File, Edit, View, Insert, Scenario, Analysis, Tools, Window, Help, with the main entries of each) and the two toolbars;
   - the Object Browser on the left;
   - the 2D map and FlightGear tiles side by side, and **View > Layout** (2D + 3D, 2D only, 3D only);
   - the docks, hidden until opened from **View**;
   - the Timeline at the bottom;
   - the status bar;
   - **Window > Reset Layout**.
   - The window layout is remembered between runs.
4. Add **"## Object Browser and Properties windows"**:
   - The tree: Scenario, SUT with its Route row, and the groups Aircraft, Facilities, Ships, Marine craft, Map points, with each emitter's Radar and EOIR sensor children.
   - Selection is shared with the map.
   - Right-click actions; F2 renames, Del deletes, Alt+Enter opens Properties.
   - Properties windows don't block the rest of the app and have a page tree. List the emitter pages: Basic, Radar, Radar > Mode, Antenna, Transmitter, Receiver, EOIR, Route/Pattern for aircraft, 3D Model. Also list the Scenario pages (Basic, Environment, Platform Library, FlightGear) and the SUT pages (Basic, Signature, Route).
   - OK, Cancel and Apply; closing the window acts as Cancel.
   - Map points have a name-only window.
5. Add **"## Insert Object"**:
   - Insert > Insert Object... (Ctrl+I, also on the toolbar), and the per-type Insert entries.
   - The six object types; Radar and EOIR Sensor are greyed out until the next update.
   - The four methods, and which types offer which method.
   - Naming ("Facility 1").
   - The new object is selected and its Properties open, except for Insert Default, waypoints and destinations.
6. Add **"## Animation toolbar and scenario time"**:
   - Reset to Start, which also appears under the Scenario menu.
   - Play/Pause and speed 1x/2x/4x/8x, which need FlightGear connected.
   - The UTC clock is FlightGear's own.
   - Changes made inside FlightGear (its P and a/A keys) show up within about a second.
   - Airborne emitters stop when paused and speed up with the scenario.
   - The stop-time bar, with Extend by 1 hour and Keep flying.
   - In Replay the same toolbar steps, plays in reverse, seeks with the slider and changes replay speed (0.5x-20x), and Exit Replay returns to live.
7. Add **"## Timeline"**:
   - Red bars where an emitter detects the SUT, and amber bars where the SUT's RWR detects that emitter.
   - Bars grow while the scenario plays and stop while it is paused or the data is stale.
   - The cursor marks the current time.
   - The wheel scrolls, Ctrl+wheel zooms, and there are Zoom in, Zoom out and Fit buttons.
   - Reset to Start and opening or creating a scenario clear it.
   - In Replay the rows say "not recorded", and clicking seeks.
8. **"## Look & feel (session 53)"**: replace with the current look: one theme file; Segoe UI for text; live numbers in Cascadia Mono, falling back to Consolas; FlightCore's own icons; fields with a problem are outlined and explained underneath.
9. **"## The Flight tab"** becomes **"## FlightGear and the map"**:
   - Launch: the FlightGear tile's **Launch FlightGear** button, and Scenario Properties > FlightGear. Stop: **Tools > Stop FlightGear**.
   - Delete "### Map / FlightGear View / Replay toggle"; the layouts replace it.
   - In "### Replay": the session is picked in the Replay dock (**File > Open Recorded Flight (Replay)...**) and played with the animation toolbar.
10. **"## Aircraft (SUT) tab"** becomes **"## Live panels"**: Telemetry, Autopilot and Navigation are docks opened from View, and the Route Manager is SUT Properties > Route.
11. **"## Emitters tab"** becomes **"## Emitters and Patterns"**: both are docks. Airborne Emitter Setup moved to Scenario Properties > FlightGear, and the Platform Library to Scenario Properties > Platform Library.
12. **"## Fuel & Weather tab"** becomes **"## Fuel & Weather (Scenario Properties > Environment)"**.
13. **"## System tab"** becomes **"## Property Tree, Data Logging, Console"**: these are docks, opened from View or Tools.
14. **"## Known limitations worth knowing about"**: add:
    - Replay Timeline rows show "not recorded", because recordings keep positions, not detections.
    - Radar and EOIR as separate attached objects come in the next update.
    - The fastest speed is 8x.

Then run:

```bash
grep -n "Scenario Setup window\|Five tabs\|Flight tab\|Simulation Mode\|Live Mode\b" progress/HOW_TO_USE.md
```

Expected: no matches, except "like the old Live Mode" in the Quick Fly sentence.

- [ ] **Step 2: Add the session entry to `progress/PROGRESS_LOG.md`**

Insert a new entry directly under the file's header block and its `---` (newest first), following the existing entries' format:
- Heading: `## 2026-12-06 (session 109) - STK-style workspace (Phase 0a)`.
- **User asks (verbatim):** "yes do everything with more updated UI make it clean without bugs check for any bugs and fix bugs and make a clean working UI aswell", "and go ahead with our plan aswell", "see more detailed options for emitters and transmitters aswell".
- **What was built:** one line per task, with its commit hash from `git log --oneline master..HEAD`.
- **Rulings:** the plan's rulings 1-29, one line each.
- **Bugs found and fixed:** from the task reviews, the final review and Task 16, each with its commit.
- **Not yet verified live:** every item of the live checklist (Step 3), marked pending.

- [ ] **Step 3: Write the live checklist**

Create `docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md`. This is for the user, who runs it on their own machine with real FlightGear. Use one checkbox per check, and for each give the expected result and what a failure means:

```markdown
# STK-style workspace - live FlightGear checklist

Run with FlightGear installed and the Emitter Control Script installed
(Scenario Properties > FlightGear). Tick each box, or note what you saw.

- [ ] **Welcome -> New -> workspace.** Create a Scenario with a runway start at
  your usual airport. Expected: the workspace opens, FlightGear (launched or
  connected) puts the aircraft on that airport's active runway, paused, and the
  toolbar clock shows the scenario start time. If the aircraft doesn't move,
  the status bar shows FlightGear's reply (plan ruling 4); use Move SUT Here...
  and report the message.
- [ ] **Clock follows FlightGear.** Press Play; within 2 s the toolbar clock and
  FlightGear's own clock (FlightGear's Environment > Time Settings) agree.
- [ ] **Pause freezes everything.** Pause: FlightGear freezes, the toolbar clock
  stops, airborne emitters stop on the map and in FlightGear's view.
  `/sim/freeze/clock` (Property Tree dock) reads true.
- [ ] **Speed 2x / 4x / 8x.** Each step: FlightGear's `/sim/speed-up` matches, the
  clock runs that much faster, airborne emitters keep pace and stay smooth in
  FlightGear. If 8x makes the flight model unstable, report it: 8x is then
  removed from `SPEED_STEPS` (plan ruling 10).
- [ ] **FlightGear's own keys.** Press P in FlightGear: the toolbar shows Play
  within about a second. Press a/A: the speed readout follows.
- [ ] **Insert a Facility by map click.** Insert > Insert Object..., Facility,
  Click on 2D Map, click the map. Expected: "Facility 1" on the map and in the
  Object Browser, selected, its Properties open; the ground radar model appears
  in FlightGear at that point.
- [ ] **Timeline bars.** Fly toward the Facility. Expected: a red bar grows on its
  row while it detects you, an amber bar while your RWR sees it; both stop
  growing while paused.
- [ ] **Stop time.** Open Scenario Properties, set the stop time a few minutes
  ahead, Apply, play past it. Expected: FlightGear pauses and the "Scenario
  period ended" bar appears; Extend by 1 hour and Keep flying both resume.
- [ ] **Reset to Start.** Expected: aircraft back on the start runway, clock back
  to the start time, airborne emitters back at their route starts, Timeline
  empty, paused.
- [ ] **FlightGear tile resizing.** Drag the splitter between the map and
  FlightGear, and switch View > Layout between all three: FlightGear's picture
  always fills its tile, and nothing draws over it.
- [ ] **Quick Fly.** From the Welcome window: FlightGear unpauses at once, no stop
  time.
- [ ] **An old scenario.** Open a scenario saved before this update: its emitters
  and SUT settings load.
- [ ] **Replay.** File > Open Recorded Flight, pick a session: the toolbar
  switches to Replay (slider, step, reverse), the Timeline shows "not recorded"
  rows, clicking the Timeline seeks, Exit Replay returns to live.
```

- [ ] **Step 4: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md
git commit -m "docs: How to Use for the STK-style workspace, session log, live FlightGear checklist

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Hand the checklist to the user**

Tell the user, in plain words, that the live checks are in `docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md` and need their machine and FlightGear. Results go into the PROGRESS_LOG entry's "Not yet verified live" list as they come in. While the user runs it, window screenshots may be taken to confirm what they see (spec section 10). Never send mouse or keyboard input to the user's screen.
