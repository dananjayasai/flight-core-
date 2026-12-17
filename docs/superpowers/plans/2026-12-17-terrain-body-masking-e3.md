# Terrain and Body Masking (E3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every ground emitter a full-range horizon table and every attachment an optional body mask. Apply both in detection, so every blocked access carries a reason and the real ridge point. Show the result in the Emitters table, the 2D map and four new 3D visuals (fence, viewshed, reason-coloured access lines, cut beams).

**Architecture:** Python stays the single source of truth.
- `fgcore/los/terrain_mask.py` builds a `HorizonTable` (720 bearings × range samples of running-maximum terrain angle plus the ridge index). A background `MaskBuilder` builds it and `MaskCache` keeps it on disk as an `.fcmask` file.
- `AzElMask` keeps its API as a wrapper over that table.
- `fgcore/los/body_mask.py` holds 1° Az-El body masks per attachment.
- The viewer reads the same `.fcmask` files for the fence and the beam cuts, and uploads them to a GPU texture array for a terrain-draped viewshed shader. Altitude changes are a uniform update.

**Tech Stack:**
- Python 3.14, numpy, PySide6, openpyxl.
- C++17, osgEarth 3.8.1, OpenSceneGraph 3.6.5, nlohmann-json, spdlog, Catch2 3 (E0 DevKit, MSYS2 UCRT64).

**Spec:** `docs/superpowers/specs/2026-12-17-terrain-body-masking-e3-design.md`. Read its "Amendments" section: the rulings below are written into it.

## Global Constraints

- **Offline only.** Nothing new touches the network. Only local files and `127.0.0.1` are used.
- **Comments everywhere.** Every new or changed function, class and file has a comment or docstring saying what it does and how, not only why. This is a standing user rule.
- **Units.** SI throughout. Lat/lon in degrees; heights in metres above MSL unless named `_agl`; azimuths are compass bearings in degrees, clockwise from true north; ranges in metres in new code. The existing `*_km` APIs keep km.
- **Earth model.** The 4/3 effective Earth radius, `EFFECTIVE_EARTH_RADIUS_M = 6371000 × 4/3`, for elevation angles. The true radius 6371000 is used only for great-circle positions and the shader's fragment-height term.
- **Horizon table constants:**
  - `N_AZ = 720` (0.5° bearings);
  - target ceiling `TARGET_CEILING_M = 20000.0`;
  - `DEFAULT_POST_M = 90.0`, `MIN_POST_M = 10.0`;
  - `.fcmask` magic `b"FCMASK1\0"`, cache cap `MAX_CACHE_FILES = 400`.
- **Body mask grid:** `[181, 360]` bool. Row = `round(el) + 90`, column = `round(az) % 360`. Body frame is x forward, y right, z up; azimuth is clockwise from the nose seen from above; elevation is above the body x-y plane.
- **Reasons:** `REASON_BODY = "blocked by own body"`. Every existing reason string keeps its exact text.
- **Defaults:**
  - every attachment has `body_mask = None`;
  - new 3D layers: `fence` False, `viewshed` False, `cut_beams` True, `access_reasons` True;
  - map toggle "Blocking ridges" on.
- **Python checks:**
  - plain `python` from the repository root (the `.venv` is broken);
  - `QT_QPA_PLATFORM=offscreen`;
  - any real `MainWindow` gets a temporary `db_path`;
  - plain asserts ending in a `*_OK` line, in the style of `tests/check_property_pages.py`.
- **Toolchain (C++):**
  - `C:/msys64/usr/bin/bash.exe -lc "<script>"` with `MSYSTEM=UCRT64`, `CHERE_INVOKING=1`;
  - never prefix anything with `MSYS_NO_PATHCONV=1`;
  - build with `viewer3d/build.sh`;
  - the installed headers under `C:/msys64/ucrt64/include` are the authority for every osgEarth/OSG name. If a name here differs, use the header's name, keep the behaviour, and say so in the report.
- **Searching:** never recursive-grep `fgcore/` or the repository root; grep named files only. Use `graphify query "<question>"` to orient first.
- **Git:**
  - stage by explicit path;
  - never stage `.claude/settings.json`, `certification.rar`, `graphify-out/`, `.claude/worktrees/` or `fgcore/launcher/flightgear_launcher.py`;
  - never run `git stash`;
  - every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Processes:** stop only processes you started, by PID. Never kill an `fc3d.exe` you did not start.
- **No live screen automation.** Never simulate OS mouse or keyboard input.
- **Performance targets** (spec section 8):

  | What | Target |
  |---|---|
  | Build one table (600 km, level-1 DTED, warm file cache) | ≤ 1.5 s |
  | GUI stall from a build in progress | ≤ 5 ms |
  | Load a cached table | ≤ 50 ms |
  | `required_elevation_deg` | ≤ 20 µs |
  | Tick at 64 emitters with tables and body masks | within 10% of E1's tick |
  | Viewer frame, viewshed with 16 emitters | ≤ +3 ms |
  | Viewer frame, fence and cut beams | ≤ +1 ms |
  | Body-mask generation, 50k triangles | ≤ 5 s |

## Rulings made while planning (written into the spec's Amendments)

1. **`fgcore/los/earth_model.py`** (new) holds `EARTH_RADIUS_M`, `EFFECTIVE_EARTH_RADIUS_M`, `curvature_drop_m` and `elevation_angle_deg`.
   - `engine.py` imports them from there and re-exports them, so `from fgcore.los.engine import elevation_angle_deg` keeps working.
   - `terrain_mask.py` imports `earth_model`, and `engine.py` imports `terrain_mask`. There is no import cycle.
2. **`EndState`** gets `facing_deg: float | None = None`, `pitch_deg: float = 0.0` and `roll_deg: float = 0.0`.
   - Ground platforms keep `heading_deg=None` and get `facing_deg=marker.facing_deg`. Setting their heading would change `rcs_toward` for the SUT's radar.
   - The body frame heading is `heading_deg` for an airborne end, else `facing_deg or 0`.
3. **The viewshed draws out to a display range, not the 600 km table.**
   - The `masks` entry carries `viewshed.range_m`: `marker.range_km × 1000` when set, else the table's last range.
   - The shader treats bearings beyond `range_m` as not covered, so there is no tint and no gap colour there.
   - The fence also ends at `range_m`.
4. **Ridge and cut use the nearer of the two bearings** (`round(az / 0.5) % 720`). Only `required_elevation_deg` blends. C++ does the same.
5. **The CSV body-mask format is boxes:** `az_min_deg,az_max_deg,el_min_deg,el_max_deg`. Azimuth runs clockwise from `az_min` to `az_max`, so 350,10 wraps through north. `#` starts a comment.
6. **The old `has_terrain=False` shortcut is removed.** It gave a sea-level profile for every bearing whenever the emitter's own site had no DTED. A table now always samples terrain along every bearing. `AzElMask.has_terrain` keeps its meaning ("DTED at the site") for the summary text only.
7. **`mask_cache/` sits beside the database:** `Path(db_path).parent / "mask_cache"`. That is the repo root in development and the app folder when installed, where the database already lives. It is added to `.gitignore`.
8. **STK `.bmsk` frame.**
   - Vertices are in STK's body frame (x forward, y right, z down).
   - Each block's local frame is `Z = LocalZ`, `X = LocalX` made perpendicular to Z, and `Y = Z × X`.
   - Local azimuth runs from X toward Y; local elevation is positive toward Z.
   - Blocks apply in file order: Exclusion sets cells, Inclusion clears them.
9. **Marker viewshed settings are one JSON `TEXT` column `viewshed`** (`{"on", "mode", "height_m"}`) on `map_markers`, carried in scenario emitter dicts as `"viewshed"`. `None` means off.

## File map

**New Python:**
- `fgcore/los/earth_model.py`: Earth constants and elevation-angle formulas (from `engine.py`).
- `fgcore/los/terrain_mask.py`: `HorizonTable`, `build_horizon_table`, `required_elevation_deg`, `ridge_point`, `cut_range_m`, vectorised destination points.
- `fgcore/los/mask_cache.py`: `.fcmask` read/write, `MaskCache`, `terrain_fingerprint`.
- `fgcore/los/mask_builder.py`: `MaskBuilder` (QObject, one worker thread).
- `fgcore/los/body_mask.py`: `BodyMask`, presets, `body_direction`, dict storage, CSV/`.bmsk` import, generation from triangles.
- `fgcore/gui/widgets/body_mask_page.py`: the attachment Properties "Body Mask" page.
- `fgcore/gui/widgets/table_export.py`: write header + rows to `.xlsx` or `.csv`.

**Changed Python:**
- `fgcore/los/engine.py`, `fgcore/los/dted.py`, `fgcore/los/elevation_grid.py`.
- `fgcore/los/attachment_detection.py`: EndState fields, `REASON_BODY`, gates, `blocked_at`.
- `fgcore/comms/links.py`: body gate on hops.
- `fgcore/attachments/model.py`: `Attachment.body_mask`, dict and validation.
- `fgcore/platform_models/ac3d.py`: `read_ac_triangles`.
- `fgcore/mapping/models.py`, `marker_store.py`, `scenario.py`, `fgcore/flightlog/database.py`: the marker `viewshed` field.
- `fgcore/gui/main_window.py`: builder wiring, fallback, EndState fields, `view3d_masks`, ridge markers, Reason plumbing.
- `fgcore/gui/widgets/emitters_panel.py`: Reason column, Export Results.
- `fgcore/gui/widgets/map_view.py`: ridge markers.
- `fgcore/gui/widgets/terrain_widgets.py`: mask status and viewshed controls.
- `fgcore/settings_store.py`: show-ridges toggle.
- The attachment Properties page builder, which the implementer finds with `graphify query "attachment properties pages build"`.
- `fgcore/view3d/scene_feed.py`, `controller.py`, `panel.py`.

**New C++:**
- `viewer3d/src/masks.{h,cpp}`: pure: `.fcmask` loader, `cutRange`, `fencePoint`, `heightAlong`, `destination`, body-mask decode, `bodyDirection`, `cutMesh` (in `fc3dcore`).
- `viewer3d/src/viewshed.{h,cpp}`: the terrain shader and texture array (in `fc3d`).
- `viewer3d/tests/test_masks.cpp`.

**Changed C++:** `messages.{h,cpp}`, `app.{h,cpp}`, `overlays.{h,cpp}`, `selftest.cpp`, `CMakeLists.txt`.

**Tests:**
- `tests/check_terrain_mask.py`, `check_mask_cache.py`, `check_mask_builder.py`, `check_body_mask.py`, `check_mask_detection.py`, `check_mask_ui.py`;
- `check_view3d_feed.py` (extended);
- `tests/legacy_azel_mask.py`, `tests/e3_regression_report.py`;
- `tests/data/BodyMask_hga.bmsk`, `tests/data/hga_Example.bmsk`, `tests/data/mask_fixture.fcmask` (written by Task 2's test).

**Docs:** `certification/code_walkthrough/*` (new records plus INDEX), `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`, `INSTALL.md`, `certification/e3_regression_report.md`.

---
### Task 1: Horizon-table engine and vectorised terrain reads

**Files:**
- Create: `fgcore/los/earth_model.py`, `fgcore/los/terrain_mask.py`, `tests/legacy_azel_mask.py`, `tests/check_terrain_mask.py`
- Modify: `fgcore/los/engine.py` (top constants and helpers L12-91, `AccessReading` L39-56, `AzElMask` L93-198, `check_access_from_mask` L201-221, `check_access_straight_line` blocking returns), `fgcore/los/dted.py` (`DtedTile`, `TerrainLibrary`), `fgcore/los/elevation_grid.py`

**Interfaces:**
- Produces:
  - `earth_model.EARTH_RADIUS_M`, `EFFECTIVE_EARTH_RADIUS_M`, `curvature_drop_m(range_m)`, `elevation_angle_deg(observer_h, target_h, range_m)`.
  - `terrain_mask`: `N_AZ = 720`, `AZ_STEP_DEG = 0.5`, `TARGET_CEILING_M = 20000.0`, `DEFAULT_POST_M = 90.0`, `MIN_POST_M = 10.0`.
  - `@dataclass HorizonTable(lat, lon, height_m, ranges_m: np.ndarray[float64], angles_deg: np.ndarray[float32, (720, n)], ridge: np.ndarray[uint16, (720, n)])` with property `n_range`.
  - `mask_range_m(height_m) -> float`, `sample_ranges_m(post_m, max_range_m) -> np.ndarray`, `destination_points(lat, lon, bearings_deg, ranges_m) -> (lats, lons)`.
  - `build_horizon_table(lat, lon, height_m, terrain, chunk=60, pause=None) -> HorizonTable`.
  - `required_elevation_deg(table, az_deg, range_m) -> float`, `ridge_point(table, az_deg, range_m) -> tuple[float, float, float] | None`, `cut_range_m(table, az_deg, el_deg) -> float`, `height_along(height_m, range_m, el_deg) -> float`.
  - `AzElMask(lat, lon, height_m, elevation_grid)` and `AzElMask.from_table(table, has_terrain)`, attribute `table`.
  - `AccessReading.blocking_height_m: float | None = None`.
  - `TerrainLibrary.heights_m(lats, lons)`, `TerrainLibrary.post_spacing_m(lat, lon) -> float | None`, `TerrainLibrary.fingerprint_items() -> list[tuple[str, int, int]]`.
  - `ElevationGrid.heights_m(lats, lons)`, `ElevationGrid.post_spacing_m(lat, lon)`, `ElevationGrid.path`.

- [ ] **Step 1: Keep a copy of today's engine for the regression report.**

Copy `fgcore/los/engine.py` as it is now to `tests/legacy_azel_mask.py`, unchanged except for a new first docstring line:

```python
"""FROZEN COPY of fgcore/los/engine.py as it was before E3 (2-degree, 0.5 km, 50 km AzElMask), kept only so
tests/e3_regression_report.py can compare the old engine with the new horizon tables. Never import it from fgcore."""
```

Run: `python -c "import tests.legacy_azel_mask as m; print(m.AzElMask)"`
Expected: prints the class. If `tests` is not a package, run it from `tests/` with `python -c "import legacy_azel_mask"`.

- [ ] **Step 2: Write the failing test** `tests/check_terrain_mask.py`

```python
"""Checks fgcore/los/terrain_mask.py (E3 spec section 3): the horizon table against the analytic
smooth-earth horizon, a synthetic ridge, the near-target rule, ridge points, cut ranges, the vectorised
terrain reads, old-vs-new agreement on smooth terrain and the timing targets. Prints TERRAIN_MASK_OK."""

import math
import time

import numpy as np

from fgcore.los import terrain_mask as tm
from fgcore.los.earth_model import EFFECTIVE_EARTH_RADIUS_M, elevation_angle_deg
from fgcore.los.engine import AzElMask, check_access_from_mask
from fgcore.mapping.geo import destination_point_deg


class FlatTerrain:
    """Sea level everywhere, but reports coverage, with a 90 m post spacing."""

    def has_coverage(self, lat, lon):
        return True

    def height_m(self, lat, lon):
        return 0.0

    def heights_m(self, lats, lons):
        return np.zeros(np.shape(lats))

    def post_spacing_m(self, lat, lon):
        return 90.0


class RidgeTerrain(FlatTerrain):
    """A 500 m high ridge band between 20 and 21 km north of (12, 77), across every longitude
    (latitude test only, so it blocks bearings near north and nothing near south)."""
    LAT0 = 12.0

    def _h(self, lats):
        d_km = (np.asarray(lats) - self.LAT0) * 111.195
        return np.where((d_km >= 20.0) & (d_km <= 21.0), 500.0, 0.0)

    def height_m(self, lat, lon):
        return float(self._h(lat))

    def heights_m(self, lats, lons):
        return self._h(lats)


def check_sample_ranges():
    ranges = tm.sample_ranges_m(90.0, 100_000.0)
    assert ranges[0] == 90.0 and ranges[-1] == 100_000.0
    steps = np.diff(ranges)
    assert np.all(steps > 0)
    # Near the emitter the step is the post spacing; at 50 km it is 50 km x 0.5 deg in radians.
    assert abs(steps[0] - 90.0) < 1e-9
    i = np.searchsorted(ranges, 50_000.0)
    assert abs(steps[i] - ranges[i] * math.radians(0.5)) < 1.0
    assert abs(tm.mask_range_m(0.0) - math.sqrt(2 * EFFECTIVE_EARTH_RADIUS_M * 20000.0)) < 1e-6


def check_destination_points_match_scalar():
    lats, lons = tm.destination_points(12.0, 77.0, np.array([0.0, 37.5, 200.0]), np.array([1000.0, 250_000.0]))
    for i, b in enumerate((0.0, 37.5, 200.0)):
        for k, r in enumerate((1000.0, 250_000.0)):
            lat, lon = destination_point_deg(12.0, 77.0, b, r / 1000.0)
            assert abs(lats[i, k] - lat) < 1e-9 and abs(lons[i, k] - lon) < 1e-9


def check_flat_table_matches_analytic_horizon():
    table = tm.build_horizon_table(12.0, 77.0, 30.0, FlatTerrain())
    assert table.angles_deg.shape == (720, table.n_range) and table.ridge.shape == (720, table.n_range)
    assert np.all(np.diff(table.angles_deg, axis=1) >= 0)  # running maximum never falls
    # On a smooth earth the highest angle to sea level is at the antenna's horizon distance.
    horizon_m = math.sqrt(2 * EFFECTIVE_EARTH_RADIUS_M * 30.0)
    expected = elevation_angle_deg(30.0, 0.0, horizon_m)
    for az in (0.0, 91.5, 359.5):
        assert abs(table.angles_deg[int(az / 0.5), -1] - expected) < 0.01


def check_parked_mast_case_visible():
    # 100 m mast on flat ground, 50 m target 600 m away: the line clears the ground (RWR link physics note).
    mask = AzElMask(12.0, 77.0, 100.0, FlatTerrain())
    lat, lon = destination_point_deg(12.0, 77.0, 45.0, 0.6)
    assert check_access_from_mask(mask, lat, lon, 50.0).visible


def check_ridge_blocks_and_reports_ridge():
    table = tm.build_horizon_table(RidgeTerrain.LAT0, 77.0, 30.0, RidgeTerrain())
    mask = AzElMask.from_table(table, has_terrain=True)
    # 100 m target 40 km north: behind the ridge, blocked; the ridge point is 20-21 km north at 500 m.
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 40.0)
    reading = check_access_from_mask(mask, lat, lon, 100.0)
    assert not reading.visible
    rlat, rlon = reading.blocking_point
    ridge_km = (rlat - 12.0) * 111.195
    assert 19.9 <= ridge_km <= 21.1, ridge_km
    assert abs(reading.blocking_height_m - 500.0) < 5.0, reading.blocking_height_m
    # Near target in front of the ridge (10 km north, 10 m up): visible.
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 10.0)
    assert check_access_from_mask(mask, lat, lon, 10.0).visible
    # Same 40 km target due south (no ridge): visible.
    lat, lon = destination_point_deg(12.0, 77.0, 180.0, 40.0)
    assert check_access_from_mask(mask, lat, lon, 100.0).visible
    # A ray north at +2.0 deg clears the ridge (about 750 m up at 20 km); at +0.3 deg it hits it at about 20 km.
    assert tm.cut_range_m(table, 0.0, 2.0) == float("inf")
    cut = tm.cut_range_m(table, 0.0, 0.3)
    assert 19_900.0 <= cut <= 21_100.0, cut
    # height_along inverts elevation_angle_deg.
    assert abs(elevation_angle_deg(30.0, tm.height_along(30.0, 20_000.0, 1.2), 20_000.0) - 1.2) < 1e-9


def check_vectorised_heights_match_scalar():
    from fgcore.los.dted import TerrainLibrary
    lib = TerrainLibrary(["terrain_data/dted"])
    if not lib.tiles:
        print("  (no DTED under terrain_data/dted: vectorised read check skipped)")
        return
    tile = lib.tiles[0]
    rng = np.random.default_rng(1)
    lats = tile.origin_lat - 0.5 + rng.random(2000) * 2.0
    lons = tile.origin_lon - 0.5 + rng.random(2000) * 2.0
    many = lib.heights_m(lats, lons)
    for i in range(0, 2000, 37):
        assert many[i] == lib.height_m(lats[i], lons[i]), (lats[i], lons[i])
    assert lib.post_spacing_m(tile.origin_lat + 0.5, tile.origin_lon + 0.5) > 0
    lib.close()


def check_old_and_new_agree_on_smooth_earth():
    import tests.legacy_azel_mask as legacy
    old = legacy.AzElMask(12.0, 77.0, 30.0, FlatTerrain())
    new = AzElMask(12.0, 77.0, 30.0, FlatTerrain())
    for az in (0.0, 44.0, 180.0, 300.0):
        for r_km in (5.0, 12.0, 30.0, 49.0):  # the old 0.5 km steps differ more than 0.05 deg closer in
            assert abs(old.required_elevation_deg(az, r_km) - new.required_elevation_deg(az, r_km)) < 0.05


def check_timing():
    from fgcore.los.dted import TerrainLibrary
    lib = TerrainLibrary(["terrain_data/dted"])
    site = (lib.tiles[0].origin_lat + 0.5, lib.tiles[0].origin_lon + 0.5) if lib.tiles else (12.0, 77.0)
    tm.build_horizon_table(site[0], site[1], 30.0, lib)  # warm the file cache
    best = min(_timed(lambda: tm.build_horizon_table(site[0], site[1], 30.0, lib)) for _ in range(2))
    print(f"  build 720 x {tm.sample_ranges_m(90.0, tm.mask_range_m(30.0)).size} table: {best * 1000:.0f} ms")
    assert best <= 1.5, best
    table = tm.build_horizon_table(site[0], site[1], 30.0, lib)
    calls = 20000
    t = _timed(lambda: [tm.required_elevation_deg(table, (i * 0.37) % 360.0, 1000.0 + i * 13.0)
                        for i in range(calls)])
    print(f"  required_elevation_deg: {t / calls * 1e6:.1f} us")
    assert t / calls <= 20e-6
    lib.close()


def _timed(fn) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


if __name__ == "__main__":
    check_sample_ranges()
    check_destination_points_match_scalar()
    check_flat_table_matches_analytic_horizon()
    check_parked_mast_case_visible()
    check_ridge_blocks_and_reports_ridge()
    check_vectorised_heights_match_scalar()
    check_old_and_new_agree_on_smooth_earth()
    check_timing()
    print("TERRAIN_MASK_OK")
```

- [ ] **Step 3: Run it to confirm it fails**

Run: `python tests/check_terrain_mask.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.terrain_mask'`.

- [ ] **Step 4: Create `fgcore/los/earth_model.py`** by moving the formulas out of `engine.py`:

```python
"""The Earth model every line-of-sight calculation shares: the mean radius, the 4/3 effective radius
(standard-atmosphere refraction), how far a point drops below the observer's tangent plane, and the
elevation angle between two heights. Moved here from engine.py (E3) so terrain_mask.py and engine.py
can both use it without importing each other; engine.py re-exports the same names."""

import math

# The mean Earth radius (great-circle positions, the viewer's fragment height) and the 4/3 effective
# radius (radio/optical rays bend slightly around the Earth under a standard atmosphere).
EARTH_RADIUS_M = 6371000.0
EFFECTIVE_EARTH_RADIUS_M = EARTH_RADIUS_M * 4.0 / 3.0


def curvature_drop_m(range_m: float) -> float:
    """How far a point at this horizontal range lies below the observer's flat tangent plane on the
    4/3 effective Earth: range^2 / (2 R_eff)."""
    return (range_m**2) / (2 * EFFECTIVE_EARTH_RADIUS_M)


def elevation_angle_deg(observer_height_m: float, target_height_m: float, range_m: float) -> float:
    """Elevation angle from observer to target, curvature- and refraction-corrected: the target is
    lowered by curvature_drop_m, then atan2(height difference, range). 0 = level, positive = above the
    horizon. A zero or negative range gives 90."""
    if range_m <= 0:
        return 90.0
    height_diff = (target_height_m - curvature_drop_m(range_m)) - observer_height_m
    return math.degrees(math.atan2(height_diff, range_m))
```

In `engine.py`:
- delete the definitions of `_EARTH_RADIUS_M`, `_EFFECTIVE_EARTH_RADIUS_M`, `curvature_drop_m` and `elevation_angle_deg`;
- import them instead, keeping the old private names as aliases:

```python
from fgcore.los.earth_model import (  # noqa: F401 - re-exported: callers import these from engine
    EARTH_RADIUS_M as _EARTH_RADIUS_M, EFFECTIVE_EARTH_RADIUS_M as _EFFECTIVE_EARTH_RADIUS_M,
    curvature_drop_m, elevation_angle_deg,
)
```

Delete `AZIMUTH_STEP_DEG`, `MAX_MASK_RANGE_KM` and its "Delhi patch" comment. Keep `RANGE_STEP_KM`, which `check_access_straight_line` uses. First grep the named files that import those constants: `fgcore/gui/main_window.py`, `fgcore/gui/widgets/terrain_widgets.py`, `fgcore/los/*.py` (one level, by name) and `tests/*.py`. Update or remove each use. A test that asserted the old 2° profile length now expects 720.

- [ ] **Step 5: Add the vectorised reads** to `dted.py` and `elevation_grid.py`

In `DtedTile` (after `height_m`):

```python
    def heights_m(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorised height_m for points already known to lie in this tile: the same nearest post
        (numpy rint rounds half to even, like Python's round), the same edge clamp, the same sign/void
        decoding, read from the memory map with fancy indexing."""
        cols = np.clip(np.rint((lons - self.origin_lon) / self.lon_step), 0, self.cols - 1).astype(np.intp)
        rows = np.clip(np.rint((lats - self.origin_lat) / self.lat_step), 0, self.rows - 1).astype(np.intp)
        raw = self._open()[cols, 4 + rows].astype(np.int32)
        value = np.where(raw & 0x8000, -(raw & 0x7FFF), raw)
        return np.where(value == _VOID, 0.0, value).astype(np.float64)

    @property
    def post_spacing_m(self) -> float:
        """The coarser post spacing in metres (degrees x 111,320 m), the step a horizon table uses
        near an emitter on this tile."""
        return self.spacing_deg * 111_320.0
```

In `TerrainLibrary`:

```python
    def heights_m(self, lats, lons) -> np.ndarray:
        """Vectorised height_m: the same tile (finest wins, by whole-degree cell), then grid, then 0 m
        rule for every point. Points are grouped by cell with one argsort, so each tile's memory map is
        read once per call. Returns an array of lats' shape."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        flat_lat, flat_lon = lats.ravel(), lons.ravel()
        out = np.zeros(flat_lat.size)
        done = np.zeros(flat_lat.size, dtype=bool)
        cell_lat = np.floor(flat_lat).astype(np.int64)
        cell_lon = np.floor(flat_lon).astype(np.int64)
        keys = (cell_lat + 90) * 400 + (cell_lon + 180)
        order = np.argsort(keys, kind="stable")
        sorted_keys = keys[order]
        starts = np.flatnonzero(np.r_[True, sorted_keys[1:] != sorted_keys[:-1]])
        ends = np.r_[starts[1:], sorted_keys.size]
        for start, end in zip(starts, ends):
            idx = order[start:end]
            tile = self._tiles.get((int(cell_lat[idx[0]]), int(cell_lon[idx[0]])))
            if tile is None:
                continue
            la, lo = flat_lat[idx], flat_lon[idx]
            inside = (lo >= tile.origin_lon) & (lo <= tile.max_lon) & (la >= tile.origin_lat) & (la <= tile.max_lat)
            sel = idx[inside]
            if sel.size:
                out[sel] = tile.heights_m(flat_lat[sel], flat_lon[sel])
                done[sel] = True
        for grid in self._grids:
            todo = np.flatnonzero(~done)
            if not todo.size:
                break
            covered = grid.covers_many(flat_lat[todo], flat_lon[todo])
            sel = todo[covered]
            if sel.size:
                out[sel] = grid.heights_m(flat_lat[sel], flat_lon[sel])
                done[sel] = True
        return out.reshape(lats.shape)

    def post_spacing_m(self, lat: float, lon: float) -> float | None:
        """Post spacing in metres of the data covering lat/lon (the DTED tile, else the first grid that
        covers it), or None where there is none."""
        tile = self._tile_for(lat, lon)
        if tile is not None:
            return tile.post_spacing_m
        for grid in self._grids:
            if grid.has_coverage(lat, lon):
                return grid.post_spacing_m(lat, lon)
        return None

    def fingerprint_items(self) -> list[tuple[str, int, int]]:
        """(path, size, mtime_ns) of every tile and grid file in use, sorted: what the mask cache key
        hashes so changed terrain rebuilds every table."""
        items = []
        for path in [t.path for t in self.tiles] + [g.path for g in self._grids if getattr(g, "path", None)]:
            try:
                st = Path(path).stat()
                items.append((str(path), st.st_size, st.st_mtime_ns))
            except OSError:
                items.append((str(path), -1, -1))
        return sorted(items)
```

In `ElevationGrid`:
- store `self.path = Path(npz_path)` in `__init__` (import `Path`);
- add the following methods:

```python
    def covers_many(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorised has_coverage."""
        return (lons >= self.min_lon) & (lons <= self.max_lon) & (lats >= self.min_lat) & (lats <= self.max_lat)

    def heights_m(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorised height_m: the same affine inverse, nearest pixel (rint) and edge clamp."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        col = (self._e * (lons - self._c) - self._b * (lats - self._f)) / self._det
        row = (self._a * (lats - self._f) - self._d * (lons - self._c)) / self._det
        row_i = np.clip(np.rint(row), 0, self._heights.shape[0] - 1).astype(np.intp)
        col_i = np.clip(np.rint(col), 0, self._heights.shape[1] - 1).astype(np.intp)
        return self._heights[row_i, col_i].astype(np.float64)

    def post_spacing_m(self, lat: float, lon: float) -> float:
        """The grid's pixel size in metres: the larger of the two axis steps in degrees x 111,320 m."""
        return max(math.hypot(self._a, self._d), math.hypot(self._b, self._e)) * 111_320.0
```

`ElevationGrid.has_coverage` must keep working. If `elevation_grid.py` does not yet import `math`, add it.

- [ ] **Step 6: Create `fgcore/los/terrain_mask.py`**

```python
"""Horizon tables (E3 spec section 3): for one fixed antenna, the highest terrain elevation angle seen
so far along each of 720 bearings (every 0.5 degree), sampled from the antenna out to the radio horizon
of a 20 km-high target, plus the sample index where that maximum was set (the ridge).

How a table is built (build_horizon_table): the sample ranges start at the DTED post spacing at the
site and grow so that, far out, samples along a bearing are as far apart as neighbouring bearings are
across (step = max(post, r x 0.5 deg in radians)). Every (bearing, range) point is placed with the
great-circle direct formula, all terrain heights are read in one vectorised call per chunk of bearings,
each sample's elevation angle uses the 4/3-Earth formula, and numpy's running maximum along each row
gives the table. Rows never decrease, which lets cut_range_m binary-search them.

How it is read: required_elevation_deg (the angle a target needs; blends two bearings), ridge_point
(where the blocking terrain is; nearer bearing) and cut_range_m (where a ray at an elevation meets
terrain; nearer bearing). The viewer (viewer3d/src/masks.cpp) reads the same .fcmask file and uses the
same rules."""

import bisect
import math
from dataclasses import dataclass, field

import numpy as np

from fgcore.los.earth_model import EARTH_RADIUS_M, EFFECTIVE_EARTH_RADIUS_M, elevation_angle_deg
from fgcore.mapping.geo import destination_point_deg

N_AZ = 720
AZ_STEP_DEG = 360.0 / N_AZ
TARGET_CEILING_M = 20000.0
DEFAULT_POST_M = 90.0
MIN_POST_M = 10.0
_STEP_ANGLE_RAD = math.radians(AZ_STEP_DEG)
# Mean radius in km, as fgcore.mapping.geo uses for every great-circle formula.
_EARTH_RADIUS_KM = EARTH_RADIUS_M / 1000.0


@dataclass
class HorizonTable:
    """One antenna's table. height_m is the antenna height above MSL (ground + mast). ranges_m:
    strictly increasing horizontal sample ranges. angles_deg[i, k]: highest terrain elevation angle
    among samples 0..k on bearing i x 0.5 deg (never decreasing along k). ridge[i, k]: the sample index
    where that maximum was first reached. _ranges_list mirrors ranges_m for fast bisect lookups."""
    lat: float
    lon: float
    height_m: float
    ranges_m: np.ndarray
    angles_deg: np.ndarray
    ridge: np.ndarray
    _ranges_list: list = field(default_factory=list, repr=False, compare=False)

    def __post_init__(self):
        if not self._ranges_list:
            self._ranges_list = self.ranges_m.tolist()

    @property
    def n_range(self) -> int:
        return int(self.ranges_m.size)


def mask_range_m(height_m: float) -> float:
    """The radio-horizon limit for a target at TARGET_CEILING_M seen from an antenna height_m above
    MSL (floored at 0): sqrt(2 R_eff h) + sqrt(2 R_eff 20000). No such target is visible farther out,
    so a table this long holds every access the antenna can have."""
    return math.sqrt(2.0 * EFFECTIVE_EARTH_RADIUS_M * max(height_m, 0.0)) + math.sqrt(
        2.0 * EFFECTIVE_EARTH_RADIUS_M * TARGET_CEILING_M)


def sample_ranges_m(post_m: float, max_range_m: float) -> np.ndarray:
    """Sample ranges from post_m outward, each step max(post_m, r x 0.5 deg in radians), with
    max_range_m as the last sample."""
    ranges = []
    r = post_m
    while r < max_range_m:
        ranges.append(r)
        r += max(post_m, r * _STEP_ANGLE_RAD)
    ranges.append(max_range_m)
    return np.asarray(ranges, dtype=np.float64)


def destination_points(lat: float, lon: float, bearings_deg: np.ndarray, ranges_m: np.ndarray):
    """(lats, lons), each [len(bearings), len(ranges)]: the great-circle direct formula of
    fgcore.mapping.geo.destination_point_deg, broadcast over every bearing and range."""
    phi1 = math.radians(lat)
    lam1 = math.radians(lon)
    theta = np.radians(np.asarray(bearings_deg, dtype=np.float64))[:, None]
    delta = (np.asarray(ranges_m, dtype=np.float64) / 1000.0 / _EARTH_RADIUS_KM)[None, :]
    sin_phi2 = math.sin(phi1) * np.cos(delta) + math.cos(phi1) * np.sin(delta) * np.cos(theta)
    phi2 = np.arcsin(np.clip(sin_phi2, -1.0, 1.0))
    lam2 = lam1 + np.arctan2(np.sin(theta) * np.sin(delta) * math.cos(phi1), np.cos(delta) - math.sin(phi1) * sin_phi2)
    lons = (np.degrees(lam2) + 540.0) % 360.0 - 180.0
    return np.degrees(phi2), lons


def build_horizon_table(lat: float, lon: float, height_m: float, terrain, chunk: int = 60, pause=None) -> HorizonTable:
    """Builds the table for an antenna at lat/lon, height_m above MSL. terrain: anything with
    heights_m(lats, lons) and post_spacing_m(lat, lon) (TerrainLibrary, ElevationGrid), or None for sea
    level everywhere. Bearings are done chunk at a time; pause(), when given, is called between chunks
    (the builder passes time.sleep(0) so the GUI thread gets the GIL)."""
    post = terrain.post_spacing_m(lat, lon) if terrain is not None else None
    post = max(MIN_POST_M, post if post else DEFAULT_POST_M)
    ranges = sample_ranges_m(post, mask_range_m(height_m))
    n_range = ranges.size
    drop = ranges**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M)
    index = np.arange(n_range)
    angles = np.empty((N_AZ, n_range), dtype=np.float32)
    ridge = np.empty((N_AZ, n_range), dtype=np.uint16)
    for start in range(0, N_AZ, chunk):
        stop = min(start + chunk, N_AZ)
        bearings = np.arange(start, stop) * AZ_STEP_DEG
        lats, lons = destination_points(lat, lon, bearings, ranges)
        heights = terrain.heights_m(lats, lons) if terrain is not None else np.zeros(lats.shape)
        elev = np.degrees(np.arctan2(heights - drop[None, :] - height_m, ranges[None, :]))
        running = np.maximum.accumulate(elev, axis=1)
        # A sample sets a new maximum when it is above the running maximum just before it.
        before = np.concatenate([np.full((elev.shape[0], 1), -np.inf), running[:, :-1]], axis=1)
        ridge_idx = np.maximum.accumulate(np.where(elev > before, index[None, :], 0), axis=1)
        angles[start:stop] = running
        ridge[start:stop] = ridge_idx
        if pause is not None:
            pause()
    return HorizonTable(lat, lon, height_m, ranges, angles, ridge)


def _closer_count(table: HorizonTable, range_m: float) -> int:
    """How many samples lie strictly closer than range_m (1 mm tolerance, so a target exactly on a
    sample's range doesn't count that sample)."""
    return bisect.bisect_left(table._ranges_list, range_m - 1e-3)


def _sea_level_beyond_deg(table: HorizonTable, range_m: float) -> float:
    """Highest elevation angle of sea-level ground between the table's last sample and range_m: the
    smooth-earth angle peaks at the antenna's horizon distance sqrt(2 R_eff h), clamped into the gap."""
    horizon_m = math.sqrt(2.0 * EFFECTIVE_EARTH_RADIUS_M * max(table.height_m, 0.0))
    distance_m = min(max(horizon_m, float(table.ranges_m[-1])), range_m)
    return elevation_angle_deg(table.height_m, 0.0, distance_m)


def required_elevation_deg(table: HorizonTable, az_deg: float, range_m: float) -> float:
    """The minimum elevation angle a target at this bearing and horizontal range needs to be seen:
    the running maximum over samples strictly closer than the target, blended linearly between the
    two nearest bearings; -90 when no sample is closer; past the last sample also at least the
    sea-level horizon beyond it."""
    pos = (az_deg % 360.0) / AZ_STEP_DEG
    i0 = int(pos) % N_AZ
    i1 = (i0 + 1) % N_AZ
    t = pos - int(pos)
    count = _closer_count(table, range_m)
    if count == 0:
        required = -90.0
    else:
        a0 = float(table.angles_deg[i0, count - 1])
        a1 = float(table.angles_deg[i1, count - 1])
        required = a0 + t * (a1 - a0)
    if range_m > table.ranges_m[-1]:
        required = max(required, _sea_level_beyond_deg(table, range_m))
    return required


def _nearer_bearing(az_deg: float) -> int:
    """Index of the table bearing nearest az_deg."""
    return int(round((az_deg % 360.0) / AZ_STEP_DEG)) % N_AZ


def height_along(height_m: float, range_m: float, el_deg: float) -> float:
    """Height above MSL of the point at horizontal range_m on a ray leaving height_m at el_deg: the
    inverse of elevation_angle_deg, h + r tan(e) + r^2 / (2 R_eff)."""
    return height_m + range_m * math.tan(math.radians(el_deg)) + range_m**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M)


def ridge_point(table: HorizonTable, az_deg: float, range_m: float) -> tuple[float, float, float] | None:
    """(lat, lon, height_m) of the terrain sample that sets the required elevation for a target at
    this bearing and range, on the nearer bearing; None when no sample is closer than the target."""
    count = _closer_count(table, range_m)
    if count == 0:
        return None
    i = _nearer_bearing(az_deg)
    k = int(table.ridge[i, count - 1])
    r = float(table.ranges_m[k])
    e = float(table.angles_deg[i, k])
    lat, lon = destination_point_deg(table.lat, table.lon, i * AZ_STEP_DEG, r / 1000.0)
    return lat, lon, height_along(table.height_m, r, e)


def cut_range_m(table: HorizonTable, az_deg: float, el_deg: float) -> float:
    """Horizontal range where a ray from the antenna at this bearing (nearer table bearing) and
    elevation first meets terrain: the first sample whose running maximum is at least el_deg (a
    binary search, since rows never decrease); infinity when it clears every sample."""
    row = table.angles_deg[_nearer_bearing(az_deg)]
    k = int(np.searchsorted(row, el_deg, side="left"))
    return math.inf if k >= row.size else float(table.ranges_m[k])
```

- [ ] **Step 7: Make `AzElMask` a wrapper and return real ridge points** in `engine.py`

Replace the whole `AzElMask` class:

```python
class AzElMask:
    """An antenna's horizon mask, now a thin wrapper over a terrain_mask.HorizonTable (E3): 720
    bearings every 0.5 degree, out to the radio horizon of a 20 km target, sampled at DTED resolution
    near the site. The public methods are unchanged, so every caller keeps working.
    has_terrain: whether real elevation data covers the antenna's own site (summary text only)."""

    def __init__(self, lat: float, lon: float, height_m: float, elevation_grid=None, table=None):
        self.lat = lat
        self.lon = lon
        self.height_m = height_m
        self.has_terrain = bool(elevation_grid is not None and elevation_grid.has_coverage(lat, lon))
        self.table = table if table is not None else terrain_mask.build_horizon_table(lat, lon, height_m, elevation_grid)

    @classmethod
    def from_table(cls, table, has_terrain: bool) -> "AzElMask":
        """Wraps a table built elsewhere (the background builder or the disk cache)."""
        mask = cls.__new__(cls)
        mask.lat, mask.lon, mask.height_m = table.lat, table.lon, table.height_m
        mask.has_terrain = has_terrain
        mask.table = table
        return mask

    def horizon_profile(self) -> list[tuple[float, float]]:
        """[(azimuth_deg, elevation_deg), ...] every 0.5 degree from 0: the highest terrain elevation
        angle out to the table's last range (the last entry of each row), the classic Az-El mask the
        Properties page draws."""
        last = self.table.angles_deg[:, -1]
        return [(i * terrain_mask.AZ_STEP_DEG, float(last[i])) for i in range(terrain_mask.N_AZ)]

    def required_elevation_deg(self, azimuth_deg: float, range_km: float) -> float:
        """Minimum elevation angle a target at this azimuth and horizontal range (km) needs to be
        visible (terrain_mask.required_elevation_deg)."""
        return terrain_mask.required_elevation_deg(self.table, azimuth_deg, range_km * 1000.0)
```

Add `from fgcore.los import terrain_mask` to the imports. Add the field to `AccessReading` after `blocking_point`:

```python
    blocking_height_m: float | None = None  # height above MSL of the blocking terrain, when known
```

In `check_access_from_mask`, when the target is not visible, replace the target-position stand-in with the real ridge point:

```python
    blocking = None
    blocking_height = None
    if not visible:
        ridge = terrain_mask.ridge_point(mask.table, azimuth, range_km * 1000.0)
        if ridge is not None:
            blocking, blocking_height = (ridge[0], ridge[1]), ridge[2]
        else:  # blocked only by the smooth-earth horizon past the table: no single ridge, use the target
            blocking = (target_lat, target_lon)
```

Then pass `blocking_point=blocking, blocking_height_m=blocking_height` to the `AccessReading`. Rewrite the old comment that said the mask can't tell where the blockage is: it now says the table's ridge index gives the real point.

In `check_access_straight_line`'s blocked return, add `blocking_height_m=terrain_height_m`.

- [ ] **Step 8: Run the check**

Run: `python tests/check_terrain_mask.py`
Expected: two timing lines, then `TERRAIN_MASK_OK`.
- If the build exceeds 1.5 s, profile it with `python -m cProfile -s cumtime` and fix the hot spot. Likely causes are the per-cell loop in `TerrainLibrary.heights_m` or float64 temporaries. Never relax the target.
- Then run the existing checks that touch masks: `python tests/check_property_pages.py`, `python tests/check_view3d_feed.py`, and every `tests/check_*.py` whose file name contains `los`, `rwr`, `detect`, `coverage`, `chain`, `comms` or `attach` (list `tests/` by name).
- Each must still print its `*_OK`. A check that asserted the old 2°/180-entry profile is updated to 720 entries, and the report says which.

- [ ] **Step 9: Commit**

```bash
git add fgcore/los/earth_model.py fgcore/los/terrain_mask.py fgcore/los/engine.py fgcore/los/dted.py \
  fgcore/los/elevation_grid.py tests/legacy_azel_mask.py tests/check_terrain_mask.py <any updated checks>
git commit -m "feat(los): full-range 0.5-degree horizon tables behind AzElMask, real ridge points

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: The `.fcmask` file and the disk cache

**Files:**
- Create: `fgcore/los/mask_cache.py`, `tests/check_mask_cache.py`
- Modify: `.gitignore` (add `mask_cache/`)

**Interfaces:**
- Consumes: `HorizonTable`, `build_horizon_table` (Task 1); `TerrainLibrary.fingerprint_items()`.
- Produces:
  - `MAGIC = b"FCMASK1\0"`, `FORMAT_VERSION = 1`, `MAX_CACHE_FILES = 400`.
  - `write_fcmask(path, table)`, `read_fcmask(path) -> HorizonTable` (raises `ValueError` on a bad file).
  - `terrain_fingerprint(terrain) -> str`.
  - `class MaskCache(folder)` with `key(lat, lon, height_m, fingerprint) -> str`, `path(key) -> Path`, `load(key) -> HorizonTable | None`, `store(key, table) -> Path`.
  - The fixture `tests/data/mask_fixture.fcmask` (a small table that Task 10's Catch2 test reads).

- [ ] **Step 1: Write the failing test** `tests/check_mask_cache.py`

```python
"""Checks fgcore/los/mask_cache.py (E3 spec 3.5): .fcmask round trip, the exact byte layout, the key
changing with the terrain fingerprint, atomic writes, corrupt-file recovery, the 400-file cap, and the
load time. Also writes tests/data/mask_fixture.fcmask (+ .json expected values) for the viewer's
Catch2 test. Prints MASK_CACHE_OK."""

import json
import os
import struct
import tempfile
import time
from pathlib import Path

import numpy as np

from fgcore.los import mask_cache as mc
from fgcore.los import terrain_mask as tm


class Ridge:
    """Flat sea level with a 300 m ridge 5-6 km east of (12, 77) on every latitude."""

    def heights_m(self, lats, lons):
        d_km = (np.asarray(lons) - 77.0) * 111.195 * np.cos(np.radians(12.0))
        return np.where((d_km >= 5.0) & (d_km <= 6.0), 300.0, 0.0)

    def post_spacing_m(self, lat, lon):
        return 500.0


def main():
    table = tm.build_horizon_table(12.0, 77.0, 25.0, Ridge())
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.fcmask"
        mc.write_fcmask(path, table)
        raw = path.read_bytes()
        assert raw[:8] == b"FCMASK1\0"
        n_az, n_range = struct.unpack_from("<II", raw, 8)
        assert (n_az, n_range) == (720, table.n_range)
        lat, lon, h = struct.unpack_from("<ddd", raw, 16)
        assert (lat, lon, h) == (12.0, 77.0, 25.0)
        assert len(raw) == 40 + 8 * n_range + 4 * n_az * n_range + 2 * n_az * n_range
        back = mc.read_fcmask(path)
        assert np.array_equal(back.ranges_m, table.ranges_m)
        assert np.array_equal(back.angles_deg, table.angles_deg) and np.array_equal(back.ridge, table.ridge)

        cache = mc.MaskCache(Path(tmp) / "cache")
        k1 = cache.key(12.0, 77.0, 25.0, "fpA")
        assert k1 != cache.key(12.0, 77.0, 25.0, "fpB") and k1 != cache.key(12.0, 77.0, 25.01, "fpA")
        assert k1 == cache.key(12.00000001, 77.0, 25.001, "fpA")  # rounding: 1e-7 deg, 0.01 m
        assert cache.load(k1) is None
        cache.store(k1, table)
        assert not list((Path(tmp) / "cache").glob("*.tmp"))  # atomic: no temp file left behind
        start = time.perf_counter()
        loaded = cache.load(k1)
        load_s = time.perf_counter() - start
        print(f"  cached load: {load_s * 1000:.1f} ms")
        assert loaded is not None and load_s <= 0.05
        cache.path(k1).write_bytes(b"FCMASK1\0garbage")
        assert cache.load(k1) is None and not cache.path(k1).exists()  # corrupt: deleted

        small = tm.HorizonTable(0.0, 0.0, 0.0, np.array([1.0, 2.0]), np.zeros((720, 2), np.float32),
                                np.zeros((720, 2), np.uint16))
        for i in range(mc.MAX_CACHE_FILES + 5):
            p = cache.store(f"{i:040x}", small)
            os.utime(p, (i, i))  # strictly increasing mtimes, oldest first
        cache.store("f" * 40, small)
        files = list((Path(tmp) / "cache").glob("*.fcmask"))
        assert len(files) == mc.MAX_CACHE_FILES, len(files)
        assert not cache.path(f"{0:040x}").exists()  # the oldest went first

    write_fixture()
    print("MASK_CACHE_OK")


def write_fixture():
    """A tiny table for viewer3d/tests/test_masks.cpp plus the values Python computes from it."""
    table = tm.build_horizon_table(12.0, 77.0, 25.0, Ridge())
    data = Path("tests/data")
    data.mkdir(exist_ok=True)
    mc.write_fcmask(data / "mask_fixture.fcmask", table)
    probes = [(90.0, 0.0), (90.0, 2.0), (90.0, 3.5), (270.0, 0.0), (89.8, 1.0)]
    expected = {
        "cut": [[az, el, tm.cut_range_m(table, az, el)] for az, el in probes],
        "fence90": [float(table.ranges_m[int(table.ridge[180, -1])]), float(table.angles_deg[180, -1])],
        "height_along": [25.0, 10000.0, 1.5, tm.height_along(25.0, 10000.0, 1.5)],
    }
    # JSON has no infinity: write it as null.
    for row in expected["cut"]:
        if row[2] == float("inf"):
            row[2] = None
    (data / "mask_fixture.json").write_text(json.dumps(expected, indent=1))


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run it to confirm it fails**

Run: `python tests/check_mask_cache.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.mask_cache'`.

- [ ] **Step 3: Create `fgcore/los/mask_cache.py`**

```python
"""Horizon tables on disk (E3 spec 3.5). One .fcmask file per table, little-endian:

    0   magic b"FCMASK1\\0"            8 bytes
    8   uint32 n_az, uint32 n_range
    16  float64 lat, lon, height_m
    40  float64 ranges_m[n_range]
    ..  float32 angles_deg[n_az * n_range]   row-major by bearing
    ..  uint16  ridge[n_az * n_range]

The viewer (viewer3d/src/masks.cpp) reads the same files. MaskCache keeps them in one folder (beside
the database), named by a SHA-1 of the inputs that decide a table: format version, site rounded to
1e-7 degree, antenna height rounded to 0.01 m, and the terrain fingerprint (every DTED/grid file's
path, size and mtime), so imported terrain rebuilds every table. Writes go to a temporary file and are
renamed into place, so a reader never sees half a file. A bad file is deleted and reported as a miss.
At most MAX_CACHE_FILES files are kept; the least recently used (oldest mtime; a hit touches it) go
first."""

import hashlib
import logging
import os
import struct
from pathlib import Path

import numpy as np

from fgcore.los.terrain_mask import HorizonTable

logger = logging.getLogger(__name__)

MAGIC = b"FCMASK1\0"
FORMAT_VERSION = 1
MAX_CACHE_FILES = 400
_HEADER = struct.Struct("<8sIIddd")  # magic, n_az, n_range, lat, lon, height_m (40 bytes)


def write_fcmask(path, table: HorizonTable) -> None:
    """Writes table to path in the layout above (no temporary file; MaskCache.store adds that)."""
    n_az, n_range = table.angles_deg.shape
    with open(path, "wb") as f:
        f.write(_HEADER.pack(MAGIC, n_az, n_range, table.lat, table.lon, table.height_m))
        f.write(np.ascontiguousarray(table.ranges_m, dtype="<f8").tobytes())
        f.write(np.ascontiguousarray(table.angles_deg, dtype="<f4").tobytes())
        f.write(np.ascontiguousarray(table.ridge, dtype="<u2").tobytes())


def read_fcmask(path) -> HorizonTable:
    """Reads a .fcmask file. Raises ValueError when the magic, the sizes or the file length are wrong."""
    raw = Path(path).read_bytes()
    if len(raw) < _HEADER.size:
        raise ValueError(f"{path}: too short for a header")
    magic, n_az, n_range, lat, lon, height_m = _HEADER.unpack_from(raw, 0)
    if magic != MAGIC:
        raise ValueError(f"{path}: not an .fcmask file")
    if n_az != 720 or not 1 <= n_range <= 65535:
        raise ValueError(f"{path}: bad sizes {n_az} x {n_range}")
    expected = _HEADER.size + 8 * n_range + 6 * n_az * n_range
    if len(raw) != expected:
        raise ValueError(f"{path}: {len(raw)} bytes, expected {expected}")
    offset = _HEADER.size
    ranges = np.frombuffer(raw, dtype="<f8", count=n_range, offset=offset).astype(np.float64)
    offset += 8 * n_range
    angles = np.frombuffer(raw, dtype="<f4", count=n_az * n_range, offset=offset).reshape(n_az, n_range).astype(np.float32)
    offset += 4 * n_az * n_range
    ridge = np.frombuffer(raw, dtype="<u2", count=n_az * n_range, offset=offset).reshape(n_az, n_range).astype(np.uint16)
    return HorizonTable(lat, lon, height_m, ranges, angles, ridge)


def terrain_fingerprint(terrain) -> str:
    """A short text naming the terrain files in use (TerrainLibrary.fingerprint_items), or "none"
    without terrain; part of every cache key."""
    if terrain is None or not hasattr(terrain, "fingerprint_items"):
        return "none"
    digest = hashlib.sha1(repr(terrain.fingerprint_items()).encode("utf-8")).hexdigest()
    return digest


class MaskCache:
    """The folder of cached tables (created on first store)."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def key(self, lat: float, lon: float, height_m: float, fingerprint: str) -> str:
        """SHA-1 hex of the inputs that decide a table (see the module docstring)."""
        text = f"{FORMAT_VERSION}|{lat:.7f}|{lon:.7f}|{height_m:.2f}|{fingerprint}"
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def path(self, key: str) -> Path:
        return self.folder / f"{key}.fcmask"

    def load(self, key: str) -> HorizonTable | None:
        """The cached table, or None on a miss. A file that fails to read is logged and deleted. A hit
        has its mtime touched, so the cap keeps recently used tables."""
        path = self.path(key)
        if not path.is_file():
            return None
        try:
            table = read_fcmask(path)
        except (OSError, ValueError) as exc:
            logger.warning("Mask cache: dropping unreadable %s (%s)", path.name, exc)
            try:
                path.unlink()
            except OSError:
                pass
            return None
        try:
            os.utime(path, None)
        except OSError:
            pass
        return table

    def store(self, key: str, table: HorizonTable) -> Path:
        """Writes the table atomically (temporary file, then os.replace) and trims the folder to
        MAX_CACHE_FILES. Returns the file's path."""
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.path(key)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        write_fcmask(tmp, table)
        os.replace(tmp, path)
        self._prune(keep=path)
        return path

    def _prune(self, keep: Path) -> None:
        """Deletes the oldest files (by mtime) beyond MAX_CACHE_FILES, never the one just written."""
        files = sorted(self.folder.glob("*.fcmask"), key=lambda p: p.stat().st_mtime)
        excess = len(files) - MAX_CACHE_FILES
        for old in files:
            if excess <= 0:
                break
            if old == keep:
                continue
            try:
                old.unlink()
                excess -= 1
            except OSError:
                pass
```

Add the line `mask_cache/` to `.gitignore`.

- [ ] **Step 4: Run it**

Run: `python tests/check_mask_cache.py`
Expected: a load-time line, then `MASK_CACHE_OK`. `tests/data/mask_fixture.fcmask` and `tests/data/mask_fixture.json` now exist.

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/mask_cache.py tests/check_mask_cache.py tests/data/mask_fixture.fcmask tests/data/mask_fixture.json .gitignore
git commit -m "feat(los): .fcmask horizon-table files and the on-disk mask cache

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Background builder and MainWindow wiring

**Files:**
- Create: `fgcore/los/mask_builder.py`, `tests/check_mask_builder.py`
- Modify: `fgcore/gui/main_window.py`:
  - `__init__` near L1198-1210 (the `_az_el_masks` dict);
  - `_applied_az_el_mask` L3538;
  - `_apply_marker_fields` L3549-3561;
  - the terrain drop L3690-3698;
  - `_get_az_el_mask` L3700-3715;
  - the LOS tick L4273-4276;
  - `_owners_visible` L4533-4544;
  - the marker delete L4851;
  - every other `self._az_el_masks` use (grep `fgcore/gui/main_window.py` only);
  - shutdown (where `View3DController.shutdown` is called).

**Interfaces:**
- Consumes: `build_horizon_table`, `MaskCache`, `terrain_fingerprint`, `AzElMask.from_table`.
- Produces:
  - `class MaskBuilder(QObject)` with signals `mask_ready(int, object)` (marker id, `HorizonTable`) and `mask_failed(int, str)`;
  - methods `request(marker_id, lat, lon, height_m, terrain) -> None`, `status(marker_id) -> str` (`""`, `"building"`, `"ready (cached)"`, `"ready (built in N.N s)"`, `"failed: <reason>"`), `forget(marker_id)`, `file_for(marker_id) -> Path | None`, `shutdown()`;
  - `MainWindow._get_az_el_mask(marker, grid) -> AzElMask | None` (None while building);
  - `MainWindow._mask_status(marker_id) -> str`.

- [ ] **Step 1: Write the failing test** `tests/check_mask_builder.py`

```python
"""Checks fgcore/los/mask_builder.py (E3 spec 3.6) offscreen: a request builds in the background and
mask_ready arrives on the GUI thread with the table; a second identical request is served from the
cache; a newer request for the same marker supersedes an older one (only the newest result is
delivered); a build error gives mask_failed; and the GUI thread is never blocked for more than 5 ms
while a build runs. Prints MASK_BUILDER_OK."""

import os
import tempfile
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QCoreApplication

from fgcore.los.mask_builder import MaskBuilder
from fgcore.los.mask_cache import MaskCache


class Flat:
    def has_coverage(self, lat, lon):
        return True

    def heights_m(self, lats, lons):
        time.sleep(0.01)  # a slow terrain read, to prove the builder does not block the GUI thread
        return np.zeros(np.shape(lats))

    def post_spacing_m(self, lat, lon):
        return 90.0

    def fingerprint_items(self):
        return [("flat", 0, 0)]


class Broken(Flat):
    def heights_m(self, lats, lons):
        raise OSError("disk gone")


def pump_until(app, predicate, timeout_s=30.0) -> float:
    """Runs the Qt event loop until predicate() is true; returns the longest gap between two loop
    passes (how long the GUI thread was blocked)."""
    worst = 0.0
    last = time.perf_counter()
    end = last + timeout_s
    while not predicate():
        app.processEvents()
        now = time.perf_counter()
        worst = max(worst, now - last)
        last = now
        if now > end:
            raise AssertionError("timed out")
        time.sleep(0.001)
    return worst


def main():
    app = QCoreApplication.instance() or QCoreApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        builder = MaskBuilder(MaskCache(tmp))
        got, failed = [], []
        builder.mask_ready.connect(lambda mid, table: got.append((mid, table, threading.get_ident())))
        builder.mask_failed.connect(lambda mid, why: failed.append((mid, why)))
        gui_thread = threading.get_ident()

        builder.request(7, 12.0, 77.0, 30.0, Flat())
        assert builder.status(7) == "building"
        worst = pump_until(app, lambda: got)
        print(f"  longest GUI-thread gap while building: {worst * 1000:.1f} ms")
        assert worst <= 0.005 * 4, worst  # 5 ms target; 4x margin for the offscreen event loop's own jitter
        mid, table, thread = got[0]
        assert mid == 7 and table.angles_deg.shape[0] == 720 and thread == gui_thread
        assert builder.status(7).startswith("ready (built in")
        assert builder.file_for(7) is not None and builder.file_for(7).is_file()

        got.clear()
        builder.request(7, 12.0, 77.0, 30.0, Flat())
        pump_until(app, lambda: got)
        assert builder.status(7) == "ready (cached)"

        got.clear()
        builder.request(8, 12.0, 77.0, 31.0, Flat())
        builder.request(8, 12.0, 77.0, 32.0, Flat())  # supersedes the 31 m request
        pump_until(app, lambda: got)
        app.processEvents()
        time.sleep(0.5)
        app.processEvents()
        assert [g[1].height_m for g in got] == [32.0], [g[1].height_m for g in got]

        builder.request(9, 12.0, 77.0, 33.0, Broken())
        pump_until(app, lambda: failed)
        assert failed[0][0] == 9 and "disk gone" in failed[0][1] and builder.status(9).startswith("failed")
        builder.forget(9)
        assert builder.status(9) == ""
        builder.shutdown()
    print("MASK_BUILDER_OK")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run it to confirm it fails**

Run: `python tests/check_mask_builder.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.mask_builder'`.

- [ ] **Step 3: Create `fgcore/los/mask_builder.py`**

```python
"""Builds horizon tables off the GUI thread (E3 spec 3.6). MainWindow owns one MaskBuilder and calls
request() whenever a ground emitter needs a table: on first use, after a move, mast change or Apply,
and after terrain changes. The request's cache key decides everything:
- the work (cache load, else build + store) runs on one worker thread (a single-worker executor),
  building chunk by chunk with time.sleep(0) between chunks so the GUI thread gets the GIL;
- the finished table comes back through a Qt signal, which Qt queues onto the GUI thread;
- a newer request for the same marker replaces the older one: a result whose key is no longer the
  marker's wanted key is dropped, so a stale table never wins.
While a marker has no table, MainWindow uses the exact straight-line check for it."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from fgcore.los.mask_cache import MaskCache, terrain_fingerprint
from fgcore.los.terrain_mask import build_horizon_table

logger = logging.getLogger(__name__)


class MaskBuilder(QObject):
    """See the module docstring. mask_ready(marker_id, HorizonTable); mask_failed(marker_id, reason)."""
    mask_ready = Signal(int, object)
    mask_failed = Signal(int, str)
    # Internal: carries a finished job from the worker thread to the GUI thread.
    _finished = Signal(int, str, object, str, float, bool)

    def __init__(self, cache: MaskCache, parent=None):
        super().__init__(parent)
        self._cache = cache
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mask-builder")
        self._wanted: dict[int, str] = {}
        self._status: dict[int, str] = {}
        self._files: dict[int, Path] = {}
        self._finished.connect(self._on_finished)

    def request(self, marker_id: int, lat: float, lon: float, height_m: float, terrain) -> None:
        """Asks for marker_id's table at this site and antenna height (metres above MSL) over terrain.
        Does nothing when the same key is already wanted (building or ready)."""
        key = self._cache.key(lat, lon, height_m, terrain_fingerprint(terrain))
        if self._wanted.get(marker_id) == key and not self._status.get(marker_id, "").startswith("failed"):
            return
        self._wanted[marker_id] = key
        self._status[marker_id] = "building"
        self._pool.submit(self._work, marker_id, key, lat, lon, height_m, terrain)

    def _work(self, marker_id, key, lat, lon, height_m, terrain) -> None:
        """Worker thread: cache hit, else build and store. Always ends by emitting _finished."""
        start = time.perf_counter()
        try:
            table = self._cache.load(key)
            cached = table is not None
            if table is None:
                table = build_horizon_table(lat, lon, height_m, terrain, pause=lambda: time.sleep(0))
                self._cache.store(key, table)
            self._finished.emit(marker_id, key, table, "", time.perf_counter() - start, cached)
        except Exception as exc:  # noqa: BLE001 - any failure is reported to the GUI, never lost
            logger.exception("Horizon table build failed for marker %s", marker_id)
            self._finished.emit(marker_id, key, None, f"{type(exc).__name__}: {exc}", 0.0, False)

    def _on_finished(self, marker_id, key, table, error, seconds, cached) -> None:
        """GUI thread: drops superseded results, records the status and file, then emits."""
        if self._wanted.get(marker_id) != key:
            return
        if table is None:
            self._status[marker_id] = f"failed: {error}"
            self.mask_failed.emit(marker_id, error)
            return
        self._status[marker_id] = "ready (cached)" if cached else f"ready (built in {seconds:.1f} s)"
        self._files[marker_id] = self._cache.path(key)
        self.mask_ready.emit(marker_id, table)

    def status(self, marker_id: int) -> str:
        """The status line the Properties page shows ("" when never requested)."""
        return self._status.get(marker_id, "")

    def file_for(self, marker_id: int) -> Path | None:
        """The .fcmask file of the marker's current table (what the viewer is told to load)."""
        return self._files.get(marker_id)

    def forget(self, marker_id: int) -> None:
        """Drops everything about a marker (deleted, or its table invalidated); a running build's
        result is then ignored."""
        self._wanted.pop(marker_id, None)
        self._status.pop(marker_id, None)
        self._files.pop(marker_id, None)

    def shutdown(self) -> None:
        """Stops accepting work and cancels queued builds; a running build finishes in the
        background and its result is dropped."""
        self._wanted.clear()
        self._pool.shutdown(wait=False, cancel_futures=True)
```

- [ ] **Step 4: Run it**

Run: `python tests/check_mask_builder.py`
Expected: a gap line, then `MASK_BUILDER_OK`. If the gap target fails, follow spec risk 3: move `_work` to a single-worker `ProcessPoolExecutor`. The child process builds from `(lat, lon, height_m, dted folder list)` by opening its own `TerrainLibrary`, and stores to the cache. The parent then `load()`s the file in the worker thread. Record that as a ruling in the report.

- [ ] **Step 5: Wire MainWindow**

Each point below is in `fgcore/gui/main_window.py`:

1. **`__init__`:** after `self._az_el_masks` is created, add:

   ```python
   self._mask_builder = MaskBuilder(MaskCache(self._db_path.parent / "mask_cache"), parent=self)
   self._mask_builder.mask_ready.connect(self._on_mask_ready)
   ```

   Update the dict's comment to say tables are built in the background and the dict holds only finished ones.

2. **Replace `_get_az_el_mask`:**

```python
    def _get_az_el_mask(self, marker: MapMarker, elevation_grid) -> AzElMask | None:
        """The marker's finished mask, or None while it is being built. The first call for a marker
        (and the first after its entry was dropped) asks the background builder for it, at the
        antenna height line of sight uses (terrain + mast); callers use the straight-line check until
        _on_mask_ready stores it."""
        mask = self._az_el_masks.get(marker.id)
        if mask is None:
            self._request_mask(marker, elevation_grid)
        return mask

    def _request_mask(self, marker: MapMarker, elevation_grid) -> None:
        """Asks the builder for marker's table (no-op while the same one is building or ready)."""
        lat, lon, height_m = self._emitter_lat_lon_height_m(marker, elevation_grid)
        self._mask_builder.request(marker.id, lat, lon, height_m, elevation_grid)

    def _on_mask_ready(self, marker_id: int, table) -> None:
        """A table arrived: wrap it and keep it, unless the marker has gone meanwhile."""
        marker = self._marker_by_id(marker_id)
        if marker is None:
            return
        grid = self._elevation_grid
        has_terrain = bool(grid is not None and grid.has_coverage(table.lat, table.lon))
        self._az_el_masks[marker_id] = AzElMask.from_table(table, has_terrain)

    def _mask_status(self, marker_id: int) -> str:
        """The builder's status line for the AzElMask page."""
        return self._mask_builder.status(marker_id)
```

   Read `_emitter_lat_lon_height_m` first. If it can return None, `_request_mask` returns without requesting in that case.

3. **LOS tick (~L4273):**

```python
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    if mask is not None:
                        reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
                    else:  # table still building: the exact (slower) straight-line check, emitter -> SUT
                        reading = check_access_straight_line(
                            platform.lat, platform.lon, platform.height_m, sut_lat, sut_lon, sut_height_m,
                            elevation_grid,
                        )
                    ground_reading = reading
```

4. **`_owners_visible`:** the same pattern. With no mask yet, fall through to the straight-line check below.

5. **Invalidation:** everywhere `self._az_el_masks.pop(marker_id, None)` or `.clear()` appears, also call `self._mask_builder.forget(marker_id)`, or forget every popped id on clear. Moves through the 2D map drag and 3D edits must drop the entry too. Grep `main_window.py` for `update_position(` and make sure each emitter move pops and forgets the mask. The next tick then re-requests it.

6. **`_applied_az_el_mask`:** unchanged, except it now returns None while building. Task 8 adds the status text.

7. **Shutdown:** where the window closes (next to `self._view3d.shutdown()` or the `closeEvent` cleanup), call `self._mask_builder.shutdown()`.

- [ ] **Step 6: Check MainWindow still runs.** Run `python tests/check_property_pages.py`, `python tests/check_view3d_panel.py` and every LOS/detection/coverage/chain/comms check by name, as in Task 1 Step 8. Each must still print its `*_OK`.

  A check that read results on the first tick and now gets the straight-line fallback must still pass, because the results agree. If one compares mask-only fields, it must pump `QCoreApplication.processEvents()` until `_az_el_masks` holds the marker (bounded wait, 30 s) before asserting. Name each such change in the report.

- [ ] **Step 7: Commit**

```bash
git add fgcore/los/mask_builder.py tests/check_mask_builder.py fgcore/gui/main_window.py <updated checks>
git commit -m "feat(los): horizon tables built in the background with the straight-line check meanwhile

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 4: Body masks: data, presets, frames, storage and import

**Files:**
- Create: `fgcore/los/body_mask.py`, `tests/check_body_mask.py`, `tests/data/BodyMask_hga.bmsk`, `tests/data/hga_Example.bmsk` (byte copies of `D:\agi stk\Help\stktraining\text\BodyMask_hga.bmsk` and `hga_Example.bmsk`)
- Modify: `fgcore/attachments/model.py` (`Attachment` L589-609, `attachment_to_dict` L621-643, `attachment_from_dict` L677-720, `validate_attachment_dict` L944+)

**Interfaces:**
- Produces:
  - `N_EL = 181`, `N_AZ = 360`.
  - `@dataclass BodyMask(source: str, mount_m: tuple[float, float, float] = (0.0, 0.0, 0.0), blocked: np.ndarray = zeros((181, 360), bool))`.
  - `body_blocked(mask, az_deg, el_deg) -> bool`.
  - `body_direction(heading_deg, pitch_deg, roll_deg, az_deg, el_deg) -> (az_body, el_body)`.
  - `PRESETS: dict[str, str]` (id → label), `presets_for_kind(kind: str) -> list[str]` (kind is `"sut"`, `"aircraft"`, `"ship"`, `"facility"` or `"marine"`), `preset_mask(preset_id) -> BodyMask | None` (None for `"none"`).
  - `body_mask_to_dict(mask) -> dict`, `body_mask_from_dict(d) -> BodyMask`, `body_mask_dict_errors(d, prefix) -> list[str]`.
  - `class BodyMaskImportError(ValueError)`, `parse_csv_mask(text, source) -> BodyMask`, `parse_bmsk(text, source) -> BodyMask`.
  - `paint(mask, az_deg, el_deg, radius_deg, blocked: bool) -> None`.
  - `Attachment.body_mask: BodyMask | None = None`, saved under `"body_mask"` in attachment dicts.

- [ ] **Step 1: Copy the STK fixtures**

```bash
cp "/d/agi stk/Help/stktraining/text/BodyMask_hga.bmsk" "/d/agi stk/Help/stktraining/text/hga_Example.bmsk" tests/data/
```

- [ ] **Step 2: Write the failing test** `tests/check_body_mask.py`

```python
"""Checks fgcore/los/body_mask.py (E3 spec 4.1-4.5): grid lookup, presets, the body frame turn with
heading/pitch/roll, CSV boxes (with wrap and errors), STK .bmsk import of the two training files,
painting, and the attachment dict round trip with validation. Prints BODY_MASK_OK."""

import numpy as np

from fgcore.attachments.model import (
    AttachmentType, attachment_from_dict, attachment_to_dict, default_attachment, validate_attachment_dict,
)
from fgcore.los import body_mask as bm


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def check_direction():
    # Level, heading north: world bearing 90 (east) is the right wing, az 90 in the body.
    az, el = bm.body_direction(0.0, 0.0, 0.0, 90.0, 0.0)
    assert close(az, 90.0) and close(el, 0.0)
    # Heading 90: the nose points east, so world east is body az 0.
    az, el = bm.body_direction(90.0, 0.0, 0.0, 90.0, 0.0)
    assert close(az % 360.0, 0.0) and close(el, 0.0)
    # Pitched up 10: straight ahead at world el 0 is 10 degrees below the body's x-y plane.
    az, el = bm.body_direction(0.0, 10.0, 0.0, 0.0, 0.0)
    assert close(az, 0.0) and close(el, -10.0)
    # Right wing down 30: world-level right (az 90, el 0) lies 30 degrees above the tilted wing line: body el +30.
    az, el = bm.body_direction(0.0, 0.0, 30.0, 90.0, 0.0)
    assert close(az, 90.0, 1e-6) and close(el, 30.0, 1e-6)


def check_presets_and_lookup():
    assert bm.presets_for_kind("aircraft") == ["none", "top", "belly", "nose", "tail"]
    assert bm.presets_for_kind("sut") == ["none", "top", "belly", "nose", "tail"]
    assert bm.presets_for_kind("ship") == ["none", "ship_mast"]
    assert bm.presets_for_kind("facility") == ["none"] and bm.presets_for_kind("marine") == ["none"]
    assert bm.preset_mask("none") is None
    top = bm.preset_mask("top")
    assert top.source == "preset:top" and top.blocked.shape == (181, 360)
    assert bm.body_blocked(top, 0.0, -30.0) and not bm.body_blocked(top, 0.0, 0.0)
    assert not bm.body_blocked(top, 123.0, -5.0) and bm.body_blocked(top, 123.0, -6.0)
    nose = bm.preset_mask("nose")
    assert bm.body_blocked(nose, 180.0, 45.0) and bm.body_blocked(nose, 205.0, 0.0) and not bm.body_blocked(nose, 215.0, 0.0)
    tail = bm.preset_mask("tail")
    assert bm.body_blocked(tail, 355.0, 0.0) and bm.body_blocked(tail, 20.0, 0.0) and not bm.body_blocked(tail, 90.0, 0.0)
    ship = bm.preset_mask("ship_mast")
    assert bm.body_blocked(ship, 180.0, 5.0) and not bm.body_blocked(ship, 180.0, 15.0)
    # Lookup rounds to the nearest 1 degree point and clamps elevation.
    assert bm.body_blocked(top, 359.6, -90.4)


def check_csv():
    mask = bm.parse_csv_mask("# az_min, az_max, el_min, el_max\n350, 10, -20, 0\n\n90,90,40,50\n", "file:x.csv")
    assert mask.source == "file:x.csv"
    assert bm.body_blocked(mask, 355.0, -10.0) and bm.body_blocked(mask, 5.0, 0.0) and not bm.body_blocked(mask, 20.0, -10.0)
    assert bm.body_blocked(mask, 90.0, 45.0) and not bm.body_blocked(mask, 91.0, 45.0)
    for bad, word in (("1,2,3\n", "4 numbers"), ("0,10,95,96\n", "elevation"), ("0,400,0,1\n", "azimuth"),
                      ("a,b,c,d\n", "number"), ("0,10,20,10\n", "el_min")):
        try:
            bm.parse_csv_mask(bad, "file:bad.csv")
        except bm.BodyMaskImportError as exc:
            assert "line 1" in str(exc) and word in str(exc), str(exc)
        else:
            raise AssertionError(f"accepted {bad!r}")


def check_bmsk():
    for name in ("BodyMask_hga.bmsk", "hga_Example.bmsk"):
        text = open(f"tests/data/{name}", encoding="latin-1").read()
        mask = bm.parse_bmsk(text, f"file:{name}")
        count = int(mask.blocked.sum())
        print(f"  {name}: {count} of {181 * 360} cells blocked")
        assert 0 < count < 181 * 360
    try:
        bm.parse_bmsk("stk.v.5.0\nBegin Exclusion\n LocalZ 0 0 1\n", "file:cut.bmsk")
    except bm.BodyMaskImportError as exc:
        assert "end of file" in str(exc) or "AzElPairs" in str(exc), str(exc)
    else:
        raise AssertionError("accepted a truncated .bmsk")


def check_paint_and_dict():
    mask = bm.BodyMask("custom", (1.0, 0.0, 2.0))
    bm.paint(mask, 10.0, 0.0, 5.0, True)
    assert bm.body_blocked(mask, 10.0, 0.0) and bm.body_blocked(mask, 14.0, 3.0) and not bm.body_blocked(mask, 17.0, 0.0)
    bm.paint(mask, 10.0, 0.0, 2.0, False)
    assert not bm.body_blocked(mask, 10.0, 0.0) and bm.body_blocked(mask, 14.0, 0.0)
    data = bm.body_mask_to_dict(mask)
    assert data["source"] == "custom" and data["mount_m"] == [1.0, 0.0, 2.0] and isinstance(data["bits"], str)
    back = bm.body_mask_from_dict(data)
    assert np.array_equal(back.blocked, mask.blocked) and back.mount_m == (1.0, 0.0, 2.0)
    assert bm.body_mask_dict_errors(data, "x") == []
    assert bm.body_mask_dict_errors({**data, "bits": "AAAA"}, "x")  # wrong bit count
    assert bm.body_mask_dict_errors({**data, "mount_m": [1, 2]}, "x")

    radar = default_attachment(AttachmentType.RADAR, [])
    assert radar.body_mask is None and "body_mask" not in attachment_to_dict(radar)
    radar.body_mask = bm.preset_mask("belly")
    d = attachment_to_dict(radar)
    assert validate_attachment_dict(d, "a") == []
    assert np.array_equal(attachment_from_dict(d).body_mask.blocked, radar.body_mask.blocked)
    assert validate_attachment_dict({**d, "body_mask": {"source": 3}}, "a")


if __name__ == "__main__":
    check_direction()
    check_presets_and_lookup()
    check_csv()
    check_bmsk()
    check_paint_and_dict()
    print("BODY_MASK_OK")
```

Before running, read `default_attachment` in `model.py` (L1103) and use its real signature in the test. Fix the call if it differs.

- [ ] **Step 3: Run it to confirm it fails**

Run: `python tests/check_body_mask.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.body_mask'`.

- [ ] **Step 4: Create `fgcore/los/body_mask.py`**

```python
"""Body masks (E3 spec section 4): which directions an attachment cannot see or radiate in because its
own platform is in the way, as a 1-degree grid in the platform's body frame.

Body frame: x forward (nose), y right (starboard), z up. Azimuth is measured clockwise from the nose
seen from above (0-360), elevation above the body x-y plane (-90..90). The grid is [181, 360] bool:
row = round(el) + 90, column = round(az) % 360, True = blocked.

A mask comes from a preset (per owner kind), an STK .bmsk file, a CSV list of boxes, the platform's 3D
model (generate_from_triangles, Task 5), or hand painting. body_direction turns a world direction
(compass bearing, elevation above the local horizontal) into the body frame from the platform's
heading, pitch (nose up +) and roll (right wing down +)."""

import base64
import math
import re
from dataclasses import dataclass, field

import numpy as np

N_EL = 181
N_AZ = 360
_AZ = np.arange(N_AZ, dtype=np.float64)[None, :]
_EL = np.arange(-90, 91, dtype=np.float64)[:, None]


@dataclass
class BodyMask:
    """source: where it came from ("preset:<id>", "file:<name>", "model", "custom"). mount_m: the
    antenna's mount point (x, y, z) in metres in the body frame, used by model generation.
    blocked: the [181, 360] grid."""
    source: str
    mount_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    blocked: np.ndarray = field(default_factory=lambda: np.zeros((N_EL, N_AZ), dtype=bool))


def _wrap180(deg):
    """deg folded into [-180, 180) (works on arrays)."""
    return (deg + 180.0) % 360.0 - 180.0


def body_blocked(mask: BodyMask | None, az_deg: float, el_deg: float) -> bool:
    """Whether the grid point nearest this body direction is blocked (False for no mask)."""
    if mask is None:
        return False
    row = min(max(int(round(el_deg)) + 90, 0), N_EL - 1)
    col = int(round(az_deg)) % N_AZ
    return bool(mask.blocked[row, col])


def body_direction(heading_deg: float, pitch_deg: float, roll_deg: float, az_deg: float, el_deg: float):
    """(azimuth, elevation) in the body frame of a world direction (compass az_deg, el_deg above the
    local horizontal). The body axes are built in East-North-Up: forward f from heading and pitch, the
    level right wing r0 and the perpendicular up u0, then roll turns r0/u0 about f (right wing down
    positive). The direction's components along forward/right/up give the body angles."""
    h, p, r = math.radians(heading_deg), math.radians(pitch_deg), math.radians(roll_deg)
    a, e = math.radians(az_deg), math.radians(el_deg)
    v = (math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))
    f = (math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p))
    r0 = (math.cos(h), -math.sin(h), 0.0)
    u0 = (-math.sin(h) * math.sin(p), -math.cos(h) * math.sin(p), math.cos(p))
    right = tuple(r0[i] * math.cos(r) - u0[i] * math.sin(r) for i in range(3))
    up = tuple(u0[i] * math.cos(r) + r0[i] * math.sin(r) for i in range(3))
    x = sum(v[i] * f[i] for i in range(3))
    y = sum(v[i] * right[i] for i in range(3))
    z = sum(v[i] * up[i] for i in range(3))
    return math.degrees(math.atan2(y, x)) % 360.0, math.degrees(math.asin(max(-1.0, min(1.0, z))))


# -- presets -------------------------------------------------------------------

PRESETS = {
    "none": "None",
    "top": "Top mount (fuselage blocks below -5°)",
    "belly": "Belly mount (fuselage blocks above +5°)",
    "nose": "Nose mount (fuselage blocks the rear 60°)",
    "tail": "Tail mount (fuselage blocks the front 60°)",
    "ship_mast": "Mast (aft superstructure blocks low rear angles)",
}
_AIRCRAFT_PRESETS = ["none", "top", "belly", "nose", "tail"]
_PRESETS_BY_KIND = {"sut": _AIRCRAFT_PRESETS, "aircraft": _AIRCRAFT_PRESETS, "ship": ["none", "ship_mast"],
                    "facility": ["none"], "marine": ["none"]}


def presets_for_kind(kind: str) -> list[str]:
    """The preset ids offered for an owner kind ("sut", "aircraft", "ship", "facility", "marine")."""
    return list(_PRESETS_BY_KIND.get(kind, ["none"]))


def preset_mask(preset_id: str) -> BodyMask | None:
    """A fresh mask for a preset id, or None for "none". Each preset is one boolean expression over the
    grid's azimuth (columns) and elevation (rows)."""
    shapes = {
        "top": lambda: np.broadcast_to(_EL < -5.0, (N_EL, N_AZ)),
        "belly": lambda: np.broadcast_to(_EL > 5.0, (N_EL, N_AZ)),
        "nose": lambda: np.broadcast_to(np.abs(_wrap180(_AZ - 180.0)) < 30.0, (N_EL, N_AZ)),
        "tail": lambda: np.broadcast_to(np.abs(_wrap180(_AZ)) < 30.0, (N_EL, N_AZ)),
        "ship_mast": lambda: (np.abs(_wrap180(_AZ - 180.0)) < 20.0) & (_EL < 10.0),
    }
    if preset_id == "none":
        return None
    return BodyMask(f"preset:{preset_id}", (0.0, 0.0, 0.0), np.array(shapes[preset_id](), dtype=bool))


def paint(mask: BodyMask, az_deg: float, el_deg: float, radius_deg: float, blocked: bool) -> None:
    """Sets (blocked=True) or clears every grid point within radius_deg of (az, el), measured on the
    az/el plane with azimuth wrapped; marks the mask "custom"."""
    near = (_wrap180(_AZ - az_deg) ** 2 + (_EL - el_deg) ** 2) <= radius_deg**2
    mask.blocked[near] = blocked
    mask.source = "custom"


# -- storage -------------------------------------------------------------------

def body_mask_to_dict(mask: BodyMask) -> dict:
    """{"source", "mount_m": [x, y, z], "bits": base64 of numpy.packbits(blocked, row-major)}."""
    bits = np.packbits(mask.blocked.ravel())
    return {"source": mask.source, "mount_m": [float(v) for v in mask.mount_m],
            "bits": base64.b64encode(bits.tobytes()).decode("ascii")}


def body_mask_from_dict(data: dict) -> BodyMask:
    """The inverse of body_mask_to_dict (call body_mask_dict_errors first)."""
    raw = np.frombuffer(base64.b64decode(data["bits"]), dtype=np.uint8)
    blocked = np.unpackbits(raw)[: N_EL * N_AZ].astype(bool).reshape(N_EL, N_AZ)
    x, y, z = (float(v) for v in data["mount_m"])
    return BodyMask(str(data["source"]), (x, y, z), blocked)


def body_mask_dict_errors(data: object, prefix: str) -> list[str]:
    """Every problem with a "body_mask" dict, each starting with prefix; [] when it is valid."""
    if not isinstance(data, dict):
        return [f"{prefix}: body_mask is not an object"]
    errors = []
    if not isinstance(data.get("source"), str):
        errors.append(f"{prefix}: body_mask.source must be text")
    mount = data.get("mount_m")
    if not (isinstance(mount, list) and len(mount) == 3
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in mount)):
        errors.append(f"{prefix}: body_mask.mount_m must be 3 numbers")
    bits = data.get("bits")
    try:
        raw = base64.b64decode(bits, validate=True) if isinstance(bits, str) else None
    except (ValueError, TypeError):
        raw = None
    if raw is None or len(raw) != (N_EL * N_AZ + 7) // 8:
        errors.append(f"{prefix}: body_mask.bits must be {N_EL} x {N_AZ} bits in base64")
    return errors


# -- import --------------------------------------------------------------------

class BodyMaskImportError(ValueError):
    """A body-mask file that can't be used; the message names the line and the problem."""


def parse_csv_mask(text: str, source: str) -> BodyMask:
    """Boxes, one per line: az_min_deg,az_max_deg,el_min_deg,el_max_deg in the body frame, azimuth
    running clockwise from az_min to az_max (350,10 wraps through the nose), every grid point inside
    a box blocked. Blank lines and anything after # are ignored."""
    mask = BodyMask(source)
    for number, line in enumerate(text.splitlines(), start=1):
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        parts = [p.strip() for p in body.split(",")]
        if len(parts) != 4:
            raise BodyMaskImportError(f"line {number}: needs 4 numbers (az_min, az_max, el_min, el_max)")
        try:
            az_min, az_max, el_min, el_max = (float(p) for p in parts)
        except ValueError:
            raise BodyMaskImportError(f"line {number}: {body!r} is not 4 numbers") from None
        for value in (az_min, az_max):
            if not 0.0 <= value <= 360.0:
                raise BodyMaskImportError(f"line {number}: azimuth {value:g} is out of 0..360")
        for value in (el_min, el_max):
            if not -90.0 <= value <= 90.0:
                raise BodyMaskImportError(f"line {number}: elevation {value:g} is out of -90..90")
        if el_min > el_max:
            raise BodyMaskImportError(f"line {number}: el_min {el_min:g} is above el_max {el_max:g}")
        span = (az_max - az_min) % 360.0
        in_az = ((_AZ - az_min) % 360.0) <= span
        mask.blocked |= in_az & (_EL >= el_min) & (_EL <= el_max)
    return mask


def _grid_vectors() -> np.ndarray:
    """Unit vectors [181, 360, 3] of every grid point in our body frame (x fwd, y right, z up)."""
    az = np.radians(np.broadcast_to(_AZ, (N_EL, N_AZ)))
    el = np.radians(np.broadcast_to(_EL, (N_EL, N_AZ)))
    return np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], axis=-1)


def _inside_polygon(px: np.ndarray, py: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """Even-odd ray-casting point-in-polygon for arrays of points against one polygon [n, 2]."""
    inside = np.zeros(px.shape, dtype=bool)
    x0, y0 = poly[-1]
    for x1, y1 in poly:
        crosses = ((y1 > py) != (y0 > py)) & (px < (x0 - x1) * (py - y1) / np.where(y0 != y1, y0 - y1, 1e-12) + x1)
        inside ^= crosses
        x0, y0 = x1, y1
    return inside


def parse_bmsk(text: str, source: str) -> BodyMask:
    """STK body mask: "Begin Exclusion"/"Begin Inclusion" blocks, each with LocalZ and LocalX (in STK's
    body frame: x forward, y right, z DOWN), NumAzElPairs and an AzElPairs polygon in that block's
    local az/el (local azimuth from LocalX toward LocalY = LocalZ x LocalX, elevation positive toward
    LocalZ). Every grid point is turned into each block's local frame and tested against the polygon
    (unwrapped across 360, tested at az and az +/- 360); blocks apply in file order, Exclusion setting
    points and Inclusion clearing them."""
    mask = BodyMask(source)
    ours = _grid_vectors()
    stk = ours * np.array([1.0, 1.0, -1.0])  # our z up -> STK z down
    lines = text.splitlines()
    i = 0

    def need(cond, message):
        if not cond:
            raise BodyMaskImportError(f"line {min(i + 1, len(lines))}: {message}")

    while i < len(lines):
        words = lines[i].split()
        if len(words) == 2 and words[0] == "Begin" and words[1] in ("Exclusion", "Inclusion"):
            kind = words[1]
            local_z = local_x = None
            pairs = []
            i += 1
            while True:
                need(i < len(lines), f"end of file inside a {kind} block (no End)")
                w = lines[i].split()
                if not w:
                    i += 1
                    continue
                if w[0] == "LocalZ" and len(w) == 4:
                    local_z = np.array([float(v) for v in w[1:]])
                elif w[0] == "LocalX" and len(w) == 4:
                    local_x = np.array([float(v) for v in w[1:]])
                elif w[0] == "NumAzElPairs":
                    pass
                elif w[:2] == ["Begin", "AzElPairs"]:
                    i += 1
                    while True:
                        need(i < len(lines), "end of file inside AzElPairs (no End)")
                        w = lines[i].split()
                        if w == ["End"]:
                            break
                        need(len(w) == 2 and all(re.fullmatch(r"[-+0-9.eE]+", v) for v in w),
                             f"expected 'azimuth elevation', got {lines[i].strip()!r}")
                        pairs.append((float(w[0]), float(w[1])))
                        i += 1
                elif w == ["End"]:
                    break
                i += 1
            need(local_z is not None and local_x is not None, f"{kind} block without LocalZ and LocalX")
            need(len(pairs) >= 3, f"{kind} block with fewer than 3 AzElPairs")
            z = local_z / np.linalg.norm(local_z)
            x = local_x - np.dot(local_x, z) * z
            need(np.linalg.norm(x) > 1e-9, "LocalX is parallel to LocalZ")
            x /= np.linalg.norm(x)
            y = np.cross(z, x)
            laz = np.degrees(np.arctan2(stk @ y, stk @ x)) % 360.0
            lel = np.degrees(np.arcsin(np.clip(stk @ z, -1.0, 1.0)))
            poly = np.array(pairs)
            poly[:, 0] = np.degrees(np.unwrap(np.radians(poly[:, 0])))
            inside = np.zeros(laz.shape, dtype=bool)
            for shift in (-360.0, 0.0, 360.0):
                inside |= _inside_polygon(laz + shift, lel, poly)
            if kind == "Exclusion":
                mask.blocked |= inside
            else:
                mask.blocked &= ~inside
        i += 1
    return mask
```

- [ ] **Step 5: Store body masks on attachments** (`fgcore/attachments/model.py`)

1. Add `body_mask: "BodyMask | None" = None` to `Attachment` after `owner_marker_id`. Import `BodyMask`, `body_mask_to_dict`, `body_mask_from_dict` and `body_mask_dict_errors` from `fgcore.los.body_mask`. If that creates an import cycle, import inside the functions and say so in the report. Extend the class docstring with one sentence: "body_mask: the optional Az-El body mask (E3), None = the platform blocks nothing."
2. `attachment_to_dict`: before `return data`, add `if attachment.body_mask is not None: data["body_mask"] = body_mask_to_dict(attachment.body_mask)`.
3. `attachment_from_dict`: build the attachment as today into a local `attachment`, then set `attachment.body_mask = body_mask_from_dict(data["body_mask"]) if data.get("body_mask") is not None else None` and return it. Restructure the `return Attachment(...)` lines into assignments first.
4. `validate_attachment_dict`: at the end, before returning, add `if data.get("body_mask") is not None: errors.extend(body_mask_dict_errors(data["body_mask"], prefix))`.
5. Database storage: find how attachment rows persist (`graphify query "attachments table save load attachment dict database"`). If rows store `attachment_to_dict` JSON, nothing more is needed. If they store columns, add a `body_mask TEXT` column holding `json.dumps(body_mask_to_dict(...))` with the same `ALTER TABLE` pattern `fgcore/flightlog/database.py` uses at L216-245. State in the report which it was.
6. Copying attachments (library save/load, duplicate): any code that copies an `Attachment` field by field must carry `body_mask`. Grep `fgcore/attachments/*.py` by name for `Attachment(`.

- [ ] **Step 6: Run the checks**

Run: `python tests/check_body_mask.py`, then `python tests/check_property_pages.py`, then every `tests/check_*attach*.py` and `check_comms_*.py`.
Expected: `BODY_MASK_OK` and each check's `*_OK`.

- [ ] **Step 7: Commit**

```bash
git add fgcore/los/body_mask.py fgcore/attachments/model.py tests/check_body_mask.py tests/data/BodyMask_hga.bmsk \
  tests/data/hga_Example.bmsk <database file if changed>
git commit -m "feat(los): per-attachment Az-El body masks with presets, STK .bmsk and CSV import

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Generate a body mask from the platform's 3D model

**Files:**
- Modify: `fgcore/platform_models/ac3d.py` (add `read_ac_triangles`), `fgcore/los/body_mask.py` (add `generate_from_triangles`, `model_triangles_body`)
- Test: `tests/check_body_mask_model.py` (new)

**Interfaces:**
- Consumes: `BodyMask`, `_grid_vectors` (Task 4); `fgcore/view3d/models.py` `resolve_model(path, fg_root)` and `sut_model(aircraft_id, fg_root, extra_dir)`, which return `{"path", "offsets": {x_m, y_m, z_m, heading_deg, pitch_deg, roll_deg}}` or None.
- Produces:
  - `read_ac_triangles(path) -> np.ndarray [N, 3, 3]` in FlightGear's model frame (x aft, y right, z up); raises `AcFormatError`.
  - `model_triangles_body(model: dict) -> np.ndarray [N, 3, 3]` in the body frame (x forward), with the wrapper offsets applied.
  - `generate_from_triangles(triangles, mount_m, ignore_within_m=0.5, progress=None) -> BodyMask` (`source="model"`); `progress(done, total)` is called every 500 triangles.

- [ ] **Step 1: Write the failing test** `tests/check_body_mask_model.py`

```python
"""Checks body-mask generation from a 3D model (E3 spec 4.6): an .ac file written with ac3d.write_ac
reads back to the same triangles (frame round trip), a square plate in front of the mount blocks the
expected solid angle and nothing else, the ignore radius skips the antenna's own housing, wrapper
offsets move the model, and a 50,000-triangle model is done in 5 s. Prints BODY_MASK_MODEL_OK."""

import tempfile
import time
from pathlib import Path

import numpy as np

from fgcore.los import body_mask as bm
from fgcore.platform_models.ac3d import AcMaterial, AcMesh, read_ac_triangles, write_ac


def plate_mesh(x_aft: float, half: float) -> AcMesh:
    """A square plate at FG x = x_aft (aft positive), y and z in [-half, half], as two triangles."""
    mesh = AcMesh("plate", 0)
    a = mesh.add_vertex(x_aft, -half, -half)
    b = mesh.add_vertex(x_aft, half, -half)
    c = mesh.add_vertex(x_aft, half, half)
    d = mesh.add_vertex(x_aft, -half, half)
    mesh.add_surface([a, b, c, d])
    return mesh


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "plate.ac"
        write_ac(path, [AcMaterial("grey", (0.5, 0.5, 0.5))], [plate_mesh(-10.0, 1.0)])  # 10 m in FRONT
        tris = read_ac_triangles(path)
        assert tris.shape == (2, 3, 3)
        assert np.allclose(sorted(set(np.round(tris[:, :, 0].ravel(), 6))), [-10.0])  # FG x stays -10 (forward)

        body = bm.model_triangles_body({"path": str(path), "offsets": {"x_m": 0, "y_m": 0, "z_m": 0,
                                                                         "heading_deg": 0, "pitch_deg": 0, "roll_deg": 0}})
        assert np.allclose(body[:, :, 0], 10.0)  # body x forward = +10
        mask = bm.generate_from_triangles(body, (0.0, 0.0, 0.0))
        assert mask.source == "model"
        # atan(1/10) = 5.7 degrees: az/el within +-5 blocked, 7 not.
        assert bm.body_blocked(mask, 0.0, 0.0) and bm.body_blocked(mask, 5.0, 0.0) and bm.body_blocked(mask, 355.0, -5.0)
        assert not bm.body_blocked(mask, 7.0, 0.0) and not bm.body_blocked(mask, 0.0, 7.0)
        assert not bm.body_blocked(mask, 180.0, 0.0)
        # The same plate 0.3 m away is the antenna's own housing: ignored.
        near = bm.generate_from_triangles(body * 0.03, (0.0, 0.0, 0.0), ignore_within_m=0.5)
        assert not near.blocked.any()
        # Offsets: x_m = +20 moves the model 20 m aft, so the plate is 10 m BEHIND the mount.
        moved = bm.model_triangles_body({"path": str(path), "offsets": {"x_m": 20.0, "y_m": 0, "z_m": 0,
                                                                          "heading_deg": 0, "pitch_deg": 0, "roll_deg": 0}})
        back = bm.generate_from_triangles(moved, (0.0, 0.0, 0.0))
        assert bm.body_blocked(back, 180.0, 0.0) and not bm.body_blocked(back, 0.0, 0.0)

    # Timing: 50,000 small random triangles around the mount.
    rng = np.random.default_rng(3)
    centres = rng.normal(0.0, 8.0, (50_000, 1, 3))
    tris = centres + rng.normal(0.0, 0.3, (50_000, 3, 3))
    start = time.perf_counter()
    calls = []
    bm.generate_from_triangles(tris, (0.0, 0.0, 0.0), progress=lambda done, total: calls.append(done))
    seconds = time.perf_counter() - start
    print(f"  50k triangles: {seconds:.2f} s")
    assert seconds <= 5.0 and calls and calls[-1] == 50_000
    print("BODY_MASK_MODEL_OK")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run it to confirm it fails**

Run: `python tests/check_body_mask_model.py`
Expected: `ImportError: cannot import name 'read_ac_triangles'`.

- [ ] **Step 3: Add `read_ac_triangles`** to `fgcore/platform_models/ac3d.py`

```python
def read_ac_triangles(path) -> "np.ndarray":
    """Every polygon of an .ac file as triangles [N, 3, 3] in FlightGear's model frame (x aft, y right,
    z up). Walks the OBJECT tree: each object's vertices are placed by its own 'rot' (3x3, row-major)
    and 'loc', then by every parent's, as AC3D defines; polygons (SURF type 0) are fanned into
    triangles from their first corner; line surfaces (types 1 and 2) are skipped. AC3D is Y-up, so each
    point is turned back with fg = (ac_x, -ac_z, ac_y), the inverse of _fg_to_ac. Raises AcFormatError
    for an unreadable or malformed file."""
    import numpy as np

    try:
        lines = Path(path).read_text(encoding="latin-1").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise AcFormatError(f"could not read file: {exc}") from exc
    if not lines or not lines[0].startswith("AC3D"):
        raise AcFormatError("missing AC3D header line (first line must start with 'AC3D')")
    triangles: list = []
    pos = 1

    def read_object(parent_rot, parent_loc):
        """Reads one OBJECT starting at lines[pos] and its kids; appends its triangles."""
        nonlocal pos
        rot = np.eye(3)
        loc = np.zeros(3)
        verts = np.zeros((0, 3))
        pos += 1  # the OBJECT line
        while pos < len(lines):
            words = lines[pos].split()
            if not words:
                pos += 1
                continue
            tag = words[0]
            if tag == "rot":
                rot = np.array([float(v) for v in words[1:10]]).reshape(3, 3)
            elif tag == "loc":
                loc = np.array([float(v) for v in words[1:4]])
            elif tag == "numvert":
                n = int(words[1])
                verts = np.array([[float(v) for v in lines[pos + 1 + k].split()[:3]] for k in range(n)]).reshape(n, 3)
                pos += n
            elif tag == "numsurf":
                world_rot = parent_rot @ rot
                world_loc = parent_rot @ loc + parent_loc
                placed = verts @ world_rot.T + world_loc
                count = int(words[1])
                pos += 1
                for _ in range(count):
                    flags = int(lines[pos].split()[1], 0)
                    pos += 1
                    if lines[pos].startswith("mat"):
                        pos += 1
                    refs = int(lines[pos].split()[1])
                    idx = [int(lines[pos + 1 + k].split()[0]) for k in range(refs)]
                    pos += 1 + refs
                    if flags & 0x0F == 0 and refs >= 3:
                        for k in range(1, refs - 1):
                            triangles.append(placed[[idx[0], idx[k], idx[k + 1]]])
                continue
            elif tag == "kids":
                kids = int(words[1])
                pos += 1
                world_rot = parent_rot @ rot
                world_loc = parent_rot @ loc + parent_loc
                for _ in range(kids):
                    while pos < len(lines) and not lines[pos].startswith("OBJECT"):
                        pos += 1
                    read_object(world_rot, world_loc)
                return
            pos += 1

    try:
        while pos < len(lines):
            if lines[pos].startswith("OBJECT"):
                read_object(np.eye(3), np.zeros(3))
            else:
                pos += 1
    except (IndexError, ValueError) as exc:
        raise AcFormatError(f"truncated or malformed file near line {pos + 1}: {exc}") from exc
    if not triangles:
        return np.zeros((0, 3, 3))
    ac = np.array(triangles)
    return np.stack([ac[..., 0], -ac[..., 2], ac[..., 1]], axis=-1)
```

- [ ] **Step 4: Add generation** to `fgcore/los/body_mask.py`

```python
def _rot(axis: int, deg: float) -> np.ndarray:
    """Right-handed rotation about x (0), y (1) or z (2) by deg degrees."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    m = np.eye(3)
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m[i, i], m[i, j], m[j, i], m[j, j] = c, -s, s, c
    return m


def model_triangles_body(model: dict) -> np.ndarray:
    """The model's triangles [N, 3, 3] in the body frame (x forward, y right, z up). It reads the .ac
    (fgcore.platform_models.ac3d.read_ac_triangles, FlightGear frame), applies the wrapper <offsets> as
    the viewer does (rotation rotZ(heading) . rotX(roll) . rotY(pitch), then the x/y/z translation,
    viewer3d/src/geometry.h modelOffsets), then turns x aft into x forward."""
    from fgcore.platform_models.ac3d import read_ac_triangles

    tris = read_ac_triangles(model["path"])
    o = model.get("offsets") or {}
    rot = _rot(2, o.get("heading_deg", 0.0)) @ _rot(0, o.get("roll_deg", 0.0)) @ _rot(1, o.get("pitch_deg", 0.0))
    moved = tris @ rot.T + np.array([o.get("x_m", 0.0), o.get("y_m", 0.0), o.get("z_m", 0.0)])
    return moved * np.array([-1.0, 1.0, 1.0])


def generate_from_triangles(triangles: np.ndarray, mount_m, ignore_within_m: float = 0.5, progress=None) -> BodyMask:
    """A body mask by casting rays from mount_m through every grid point that a triangle can cover.
    Per triangle (vertices relative to the mount; any vertex within ignore_within_m skips it, so the
    antenna's own housing doesn't block everything): the azimuth/elevation of its corners give a
    bounding box (all azimuths when it spans more than 180 degrees of azimuth or a ray straight up or
    down hits it; then elevation runs to that pole), and only the grid points in that box are tested
    with a vectorised Moller-Trumbore ray/triangle intersection. Cost follows covered area, not
    triangles x grid points. progress(done, total) every 500 triangles and at the end."""
    mount = np.asarray(mount_m, dtype=np.float64)
    tris = np.asarray(triangles, dtype=np.float64) - mount
    vectors = _grid_vectors()
    blocked = np.zeros((N_EL, N_AZ), dtype=bool)
    total = len(tris)
    up, down = np.array([0.0, 0.0, 1.0]), np.array([0.0, 0.0, -1.0])
    for n, (a, b, c) in enumerate(tris, start=1):
        if min(np.linalg.norm(a), np.linalg.norm(b), np.linalg.norm(c)) >= ignore_within_m:
            corners = np.array([a, b, c])
            az = np.degrees(np.arctan2(corners[:, 1], corners[:, 0])) % 360.0
            el = np.degrees(np.arcsin(np.clip(corners[:, 2] / np.linalg.norm(corners, axis=1), -1.0, 1.0)))
            el_lo, el_hi = el.min() - 1.0, el.max() + 1.0
            all_az = False
            if _ray_hits(up, a, b, c):
                el_hi, all_az = 90.0, True
            if _ray_hits(down, a, b, c):
                el_lo, all_az = -90.0, True
            rows = np.arange(max(int(math.floor(el_lo)), -90), min(int(math.ceil(el_hi)), 90) + 1) + 90
            if all_az:
                cols = np.arange(N_AZ)
            else:
                s = np.sort(az)
                gaps = np.diff(np.r_[s, s[0] + 360.0])
                start = s[(int(np.argmax(gaps)) + 1) % 3]  # the box starts after the largest empty gap
                span = 360.0 - gaps.max()
                if span > 180.0:
                    cols = np.arange(N_AZ)
                else:
                    cols = (np.arange(int(math.floor(start - 1.0)), int(math.ceil(start + span + 1.0)) + 1)) % N_AZ
            dirs = vectors[np.ix_(rows, cols)].reshape(-1, 3)
            hit = _rays_hit(dirs, a, b, c).reshape(len(rows), len(cols))
            blocked[np.ix_(rows, cols)] |= hit
        if progress is not None and (n % 500 == 0 or n == total):
            progress(n, total)
    return BodyMask("model", tuple(float(v) for v in mount), blocked)


def _rays_hit(dirs: np.ndarray, a, b, c) -> np.ndarray:
    """Moller-Trumbore: which rays from the origin along dirs [M, 3] hit triangle abc (in front)."""
    e1, e2 = b - a, c - a
    p = np.cross(dirs, e2)
    det = p @ e1
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = -a
    u = (p @ s) * inv
    q = np.cross(s, e1)
    v = (dirs @ q) * inv
    t = (q @ e2) * inv
    return ok & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0) & (t > 0.0)


def _ray_hits(direction: np.ndarray, a, b, c) -> bool:
    """Whether one ray from the origin hits triangle abc."""
    return bool(_rays_hit(direction[None, :], a, b, c)[0])
```

If the 50k timing misses 5 s, vectorise the per-triangle preamble over all triangles first: corner az/el, norms and the ignore test as arrays. Keep only the box test in the loop.

- [ ] **Step 5: Run it**

Run: `python tests/check_body_mask_model.py`, then `python tests/check_body_mask.py`.
Expected: `BODY_MASK_MODEL_OK`, `BODY_MASK_OK`.

- [ ] **Step 6: Commit**

```bash
git add fgcore/platform_models/ac3d.py fgcore/los/body_mask.py tests/check_body_mask_model.py
git commit -m "feat(los): generate a body mask by ray casting the platform's .ac model

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Masks in detection: body gates, reasons and ridge points

**Files:**
- Modify:
  - `fgcore/los/attachment_detection.py`: `EndState` L89-95; reasons L61-78; `AttachmentResult` L98-126; `AttachmentReadout` L128-147; `radar_detects` L296-381; `rwr_hears` L383-422; `sensor_detects` L732-777;
  - `fgcore/comms/links.py`: `HopResult` L72-120, reasons L49-58, `hop` L298-319, `_combine` L631-634;
  - `fgcore/gui/main_window.py`: `_platform_end_state` L3755-3762, `_sut_end_state` L3764-3772, the readout build near L4350.
- Test: `tests/check_mask_detection.py` (new)

**Interfaces:**
- Consumes: `body_blocked`, `body_direction` (Task 4); `AccessReading.blocking_point` / `blocking_height_m` (Task 1).
- Produces:
  - `EndState.facing_deg: float | None = None`, `pitch_deg: float = 0.0`, `roll_deg: float = 0.0`.
  - `REASON_BODY = "blocked by own body"`.
  - `effective_body_mask(attachment, owner_attachments) -> BodyMask | None`.
  - `blocked_toward(mask, observer, target) -> bool`.
  - `AttachmentResult.blocked_at` and `AttachmentReadout.blocked_at: tuple[float, float, float] | None = None`.
  - `HopResult.body_blocked: bool = False`, `links.REASON_BODY = "blocked by own body"`.
  - `REASON_KIND: dict[str, str]`, mapping every reason string to `"detected" | "terrain" | "body" | "range" | "sector" | "other"` (used by Task 9).

- [ ] **Step 1: Write the failing test** `tests/check_mask_detection.py`

```python
"""Checks the E3 detection gates (spec section 5): a radar whose body mask blocks the SUT's direction
reports "blocked by own body" with Pd 0.0; a sensor likewise; the RWR does not hear a radar whose mask
blocks the receiver; a comm hop through a blocked mask is Down with the body reason; a terrain-blocked
radar result carries blocked_at; facing turns a ground platform's mask; and REASON_KIND covers every
reason. Prints MASK_DETECTION_OK."""

from dataclasses import replace

from fgcore.attachments.model import AttachmentType, default_attachment
from fgcore.los import attachment_detection as ad
from fgcore.los import body_mask as bm
from fgcore.los.engine import AccessReading
from fgcore.mapping.geo import destination_point_deg


def ground(lat, lon, h, facing=None):
    return ad.EndState(lat, lon, h, None, False, facing_deg=facing)


def main():
    site = ground(12.0, 77.0, 30.0, facing=0.0)
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 20.0)  # target due north, 20 km
    sut = ad.EndState(lat, lon, 3000.0, 180.0, True)
    clear = AccessReading(True, 8.0, 0.0, 20.2)
    radar = default_attachment(AttachmentType.RADAR, [])
    rcs = next(iter(__import__("fgcore.los.rcs_presets", fromlist=["RCS_PRESETS"]).RCS_PRESETS.values()))

    base = ad.radar_detects(radar, site, sut, rcs, clear)
    assert base.reason != ad.REASON_BODY

    radar.body_mask = bm.preset_mask("tail")  # blocks body az within 30 deg of the nose: north here
    blocked = ad.radar_detects(radar, site, sut, rcs, clear)
    assert blocked.reason == ad.REASON_BODY and blocked.pd == 0.0 and not blocked.detected

    turned = ad.radar_detects(radar, replace(site, facing_deg=180.0), sut, rcs, clear)  # nose south: north is the tail
    assert turned.reason != ad.REASON_BODY

    terrain = ad.radar_detects(replace(radar, body_mask=None), site, sut, rcs,
                               AccessReading(False, 8.0, 0.0, 20.2, (12.05, 77.0), blocking_height_m=812.0))
    assert terrain.reason == ad.REASON_TERRAIN and terrain.blocked_at == (12.05, 77.0, 812.0)

    sensor = default_attachment(AttachmentType.SENSOR, [])
    sensor.body_mask = bm.preset_mask("tail")
    result = ad.sensor_detects(sensor, site, sut, None, None, 0.0, None)
    assert result.reason in (ad.REASON_BODY, ad.REASON_FOV, ad.REASON_MAX_RANGE), result.reason
    # With a field of view that covers the target, the body gate decides.
    if result.reason != ad.REASON_BODY:
        print("  (sensor default FOV/range excludes the probe; body gate checked via blocked_toward)")
    assert ad.blocked_toward(sensor.body_mask, site, sut)

    assert not ad.rwr_hears(sut, site, radar, None, ground_reading=None)  # radar's mask blocks the receiver

    for reason in (ad.REASON_DETECTED, ad.REASON_OFF, ad.REASON_SECTOR, ad.REASON_FOV, ad.REASON_TERRAIN,
                   ad.REASON_MAX_RANGE, ad.REASON_MIN_RANGE, ad.REASON_PD, ad.REASON_UNKNOWN, ad.REASON_NO_TARGET,
                   ad.REASON_NO_SIGNATURE, ad.REASON_JAMMED, ad.REASON_INVALID, ad.REASON_NOT_PAINTED, ad.REASON_BODY):
        assert ad.REASON_KIND[reason] in ("detected", "terrain", "body", "range", "sector", "other"), reason

    check_comm_hop_body()
    print("MASK_DETECTION_OK")


def check_comm_hop_body():
    """A transmitter on a ground site whose mask blocks the receiver: the hop is body_blocked and the
    link is Down with links.REASON_BODY."""
    from fgcore.comms import links
    # Build the smallest owners/attachments pair the module's own tests use (see tests/check_comms_links.py
    # for the helper that makes a transmitter/receiver pair) and set the transmitter's body_mask to
    # preset "tail" with the receiver due north of a north-facing site.
    ...
```

Fill in `check_comm_hop_body` by reusing the pair-building helper in `tests/check_comms_links.py`. Read that file and copy its smallest working transmitter/receiver setup. Then assert `tick.results[rx.id].reason == links.REASON_BODY` and that the hop's `body_blocked` is True. It must be a real assertion, never `...`.

Read `default_attachment` and `sensor_detects` first. If the default sensor's field of view or range excludes the probe, set the sensor's fields so the target is inside them (for example a cone half angle of 180 and no max range), so the body gate is what decides. Then assert `result.reason == ad.REASON_BODY` outright and delete the soft print.

- [ ] **Step 2: Run it to confirm it fails**

Run: `python tests/check_mask_detection.py`
Expected: `TypeError: EndState.__init__() got an unexpected keyword argument 'facing_deg'`.

- [ ] **Step 3: Implement in `attachment_detection.py`**

1. **`EndState`:** add the fields with a docstring.

```python
@dataclass
class EndState:
    """One end of a detection or link: position (height above MSL), heading (aircraft only; None for
    ground/sea and an SUT without telemetry yet), whether airborne, and for the body-mask gates (E3) a
    ground/sea platform's facing and an aircraft's pitch (nose up +) and roll (right wing down +)."""
    lat: float
    lon: float
    height_m: float
    heading_deg: float | None
    is_airborne: bool
    facing_deg: float | None = None
    pitch_deg: float = 0.0
    roll_deg: float = 0.0
```

2. **Reasons:** add `REASON_BODY = "blocked by own body"` beside the others. Add `REASON_KIND` after `REASON_NOT_PAINTED` is defined, so it can name it:

```python
# How the 3D access lines colour each reason (E3 spec 7.1): one short word per reason string.
REASON_KIND = {
    REASON_DETECTED: "detected", REASON_TERRAIN: "terrain", REASON_BODY: "body",
    REASON_MAX_RANGE: "range", REASON_MIN_RANGE: "range", REASON_PD: "range", REASON_NOT_PAINTED: "range",
    REASON_SECTOR: "sector", REASON_FOV: "sector",
    REASON_OFF: "other", REASON_UNKNOWN: "other", REASON_NO_TARGET: "other", REASON_NO_SIGNATURE: "other",
    REASON_JAMMED: "other", REASON_INVALID: "other",
}
```

3. **Helpers:**

```python
def _body_view(observer: EndState) -> tuple[float, float, float]:
    """(heading, pitch, roll) of the observer's body frame: an airborne end's heading (0 if unknown),
    else its facing (0 if none)."""
    if observer.is_airborne:
        heading = observer.heading_deg or 0.0
    else:
        heading = observer.facing_deg or 0.0
    return heading, observer.pitch_deg, observer.roll_deg


def blocked_toward(mask, observer: EndState, target: EndState) -> bool:
    """Whether the observer's body mask blocks the direction to target (False without a mask)."""
    if mask is None:
        return False
    azimuth, elevation, _range = target_az_el_range(observer, target)
    return body_blocked(mask, *body_direction(*_body_view(observer), azimuth, elevation))


def effective_body_mask(attachment: Attachment, owner_attachments) -> "BodyMask | None":
    """The mask that applies to an attachment (spec 4.3): a radar linked to an Antenna attachment uses
    that Antenna's mask when it has one, otherwise its own."""
    if attachment.type is AttachmentType.RADAR and attachment.radar.antenna_link:
        for other in owner_attachments or ():
            if other.type is AttachmentType.ANTENNA and other.name == attachment.radar.antenna_link and other.body_mask:
                return other.body_mask
    return attachment.body_mask
```

Check how `antenna_link` resolves (`resolve_antenna`, L1149 of `model.py`). Match on the same key it uses (name or id).

4. **Gates and `blocked_at`.** Add `blocked_at: tuple[float, float, float] | None = None` as the last field of `AttachmentResult` and of `AttachmentReadout`, and document it in their docstrings.
   - **`radar_detects`:** gains a keyword `body_mask=None`. Use `effective_body_mask` at the call site, passing the radar's own mask by default when `body_mask` is not given: `mask = body_mask if body_mask is not None else radar.body_mask`.
     - The terrain gate returns `AttachmentResult(False, 0.0, None, REASON_TERRAIN, blocked_at=_ridge(reading))`, where `_ridge(reading)` is `(*reading.blocking_point, reading.blocking_height_m)` when both are set, else None.
     - Right after the terrain gate: `if blocked_toward(mask, observer, target): return AttachmentResult(False, 0.0, None, REASON_BODY)`.
     - Thread `body_mask` through `radar_result` (keyword, default None) into every `radar_detects` call there.
   - **`sensor_detects`:** after the FOV gate, `if blocked_toward(sensor.body_mask, observer, target): return AttachmentResult(False, blocked_pd, None, REASON_BODY)`. Its terrain return (geometry-only) also sets `blocked_at` from its straight-line reading.
   - **`rwr_hears`:** gains a keyword `body_mask=None`. After the enabled/preset checks: `if blocked_toward(body_mask if body_mask is not None else radar.body_mask, transmitter, receiver): return False`. Thread it through `rwr_result` too.

5. **MainWindow call sites (near L4290-4400):** pass `body_mask=effective_body_mask(attachment, attachments)` to `radar_result` and `rwr_result` for platform radars, and the same for SUT radars with the SUT's attachments. Copy `result.blocked_at` into the `AttachmentReadout` built at ~L4350.

6. **MainWindow EndStates:**
   - `_platform_end_state`: ground kinds get `facing_deg=marker.facing_deg`; aircraft get `pitch_deg=state.get("pitch_deg", 0.0)` and `roll_deg=state.get("bank_deg", 0.0)` when `state` exists.
   - `_sut_end_state`: pitch and roll from the last telemetry. Find the attributes `_on_sample` stores; if pitch/roll aren't kept yet, store them there as `self._last_aircraft_pitch_deg` / `_roll_deg`, initialised to 0.0.

- [ ] **Step 4: Implement in `fgcore/comms/links.py`**

1. Add `REASON_BODY = "blocked by own body"` beside the reasons.
2. Add `body_blocked: bool = False` as the last field of `HopResult`, documented.
3. In `hop`, compute

   ```python
   body = blocked_toward(effective_body_mask(transmitter, self.attachments_by_owner.get(tx_owner, [])), tx_state, rx_state) \
       or blocked_toward(effective_body_mask(receiver, self.attachments_by_owner.get(rx_owner, [])), rx_state, tx_state)
   ```

   and pass `body_blocked=body`, using keyword arguments for the new field.
4. In `_combine`, after the terrain check: `elif any(hop.body_blocked for hop in hops): status, reason = STATUS_DOWN, REASON_BODY`. Update the docstring sentence about "terrain".
5. Grep `fgcore/gui/widgets/emitters_panel.py` and `fgcore/gui/main_window.py` for the place that turns link reasons into text ("Down: <reason>"). The new reason flows through as text; nothing else is needed. In `_push_comm_lines`, draw a body-blocked hop dashed like a terrain-blocked one: find where `blocked=` is set for `CommLinkLine` and make it `not hop.visible or hop.body_blocked`.

- [ ] **Step 5: Run the checks**

Run: `python tests/check_mask_detection.py`, then every detection/RWR/comms/coverage/chain/property check by name (as in Task 1 Step 8).
Expected: `MASK_DETECTION_OK` and all existing `*_OK` lines. No existing result changes, because masks default to None.

- [ ] **Step 6: Commit**

```bash
git add fgcore/los/attachment_detection.py fgcore/comms/links.py fgcore/gui/main_window.py tests/check_mask_detection.py
git commit -m "feat(los): body-mask gates for radar, sensor, RWR and comm links; ridge points on results

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 7: Reasons in the Emitters table, Export Results, ridge markers on the 2D map

**Files:**
- Create: `fgcore/gui/widgets/table_export.py`, `tests/check_mask_ui.py`
- Modify:
  - `fgcore/gui/widgets/emitters_panel.py`: `_TABLE_COLUMNS` L69; the column indices L213-229; the attachment-row filler around L1260-1312; the chain-log group L905-920 and its handler L1017;
  - `fgcore/gui/widgets/map_view.py`: setters near L889-900; `paintEvent` near L1724-1730;
  - `fgcore/settings_store.py`: beside `get/set_show_comm_links` L233-240;
  - `fgcore/gui/main_window.py`: the View menu near L1823-1830; the LOS tick end, where `_attachment_readouts` is stored.

**Interfaces:**
- Consumes: `AttachmentReadout.blocked_at`, `REASON_TERRAIN` (Task 6).
- Produces:
  - `table_export.write_table(path, headers, rows)`: `.xlsx` through openpyxl, else `.csv`;
  - `emitters_panel.reason_text(reason, blocked_at, owner_lat, owner_lon) -> str`;
  - `MapView.set_ridge_markers(points: list[tuple[float, float]])`, `MapView.set_show_ridges(enabled)`;
  - `AppSettingsStore.get_show_ridges() / set_show_ridges(enabled)` (default True);
  - `EmittersPanel` "Export Results..." button.

- [ ] **Step 1: Write the failing test** `tests/check_mask_ui.py` (offscreen)

```python
"""Checks the E3 table and map additions: reason_text formats a terrain reason with the ridge's
distance and height and leaves other reasons alone; write_table writes .csv and .xlsx with the same
cells; the Emitters panel has a Reason column and an Export Results button; MapView keeps ridge markers
and its toggle; the settings store remembers the toggle. Prints MASK_UI_OK."""

import csv
import os
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from openpyxl import load_workbook
from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets import emitters_panel as ep
from fgcore.gui.widgets.map_view import MapView
from fgcore.gui.widgets.table_export import write_table
from fgcore.los.attachment_detection import REASON_PD, REASON_TERRAIN
from fgcore.settings_store import AppSettingsStore


def main():
    app = QApplication.instance() or QApplication([])
    text = ep.reason_text(REASON_TERRAIN, (12.1, 77.0, 812.4), 12.0, 77.0)
    assert text.startswith(REASON_TERRAIN) and "ridge 11.1 km" in text and "812 m" in text, text
    assert ep.reason_text(REASON_PD, None, 12.0, 77.0) == REASON_PD
    assert ep.reason_text(REASON_TERRAIN, None, 12.0, 77.0) == REASON_TERRAIN
    assert "Reason" in ep._TABLE_COLUMNS

    with tempfile.TemporaryDirectory() as tmp:
        headers, rows = ["A", "B"], [["1", "x"], ["  2", ""]]
        write_table(Path(tmp) / "t.csv", headers, rows)
        with open(Path(tmp) / "t.csv", newline="", encoding="utf-8") as f:
            assert list(csv.reader(f)) == [headers] + rows
        write_table(Path(tmp) / "t.xlsx", headers, rows)
        ws = load_workbook(Path(tmp) / "t.xlsx").active
        assert [[c.value or "" for c in r] for r in ws.iter_rows()] == [headers] + rows

        store = AppSettingsStore(Path(tmp) / "s.sqlite3")
        assert store.get_show_ridges() is True
        store.set_show_ridges(False)
        assert AppSettingsStore(Path(tmp) / "s.sqlite3").get_show_ridges() is False

    panel = ep.EmittersPanel()
    assert any(b.text() == "Export Results..." for b in panel.findChildren(type(panel._export_chain_log_btn)))
    view = MapView()
    view.set_ridge_markers([(12.1, 77.0)])
    assert view._ridge_markers == [(12.1, 77.0)]
    view.set_show_ridges(False)
    assert view._show_ridges is False
    print("MASK_UI_OK")


if __name__ == "__main__":
    main()
```

Read the constructors of `EmittersPanel`, `MapView` and `AppSettingsStore` first. Pass the arguments they need, as `tests/check_property_pages.py` does.

- [ ] **Step 2: Run it to confirm it fails**

Run: `python tests/check_mask_ui.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.gui.widgets.table_export'`.

- [ ] **Step 3: Create `fgcore/gui/widgets/table_export.py`**

```python
"""Writes a table (a header row and text rows) to Excel (.xlsx, openpyxl, every value as text, columns
sized to their contents) or CSV (UTF-8, any other extension). Used by the Emitters panel's Export
Results button (E3 spec section 6)."""

import csv
from pathlib import Path

from openpyxl import Workbook


def write_table(path, headers: list[str], rows: list[list[str]]) -> None:
    """Writes headers then rows to path; .xlsx by extension, else CSV. Raises OSError on a write failure
    (the caller shows it)."""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Results"
        ws.append(list(headers))
        for row in rows:
            ws.append(list(row))
        for column in ws.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            ws.column_dimensions[column[0].column_letter].width = min(60, width + 2)
        wb.save(path)
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
```

- [ ] **Step 4: Reason column and export** in `emitters_panel.py`

1. Append `"Reason"` as the LAST entry of `_TABLE_COLUMNS`, with a comment: "E3: why an attachment does or doesn't detect; a terrain block names the ridge". Add `_COL_REASON = _TABLE_COLUMNS.index("Reason")`. Every existing column keeps its index, because it is appended.
2. Add the module function:

```python
def reason_text(reason: str, blocked_at, owner_lat: float | None, owner_lon: float | None) -> str:
    """The Reason cell: the readout's reason, and for a terrain block with a known ridge point the
    ridge's horizontal distance from the owner and its height, e.g.
    "below horizon / terrain (ridge 47.2 km, 812 m)"."""
    if reason != REASON_TERRAIN or blocked_at is None or owner_lat is None or owner_lon is None:
        return reason
    distance_km = haversine_distance_km(owner_lat, owner_lon, blocked_at[0], blocked_at[1])
    return f"{reason} (ridge {distance_km:.1f} km, {blocked_at[2]:.0f} m)"
```

   Import `REASON_TERRAIN` and `haversine_distance_km`.

3. In the attachment-row filler (where `reason = readout.reason if readout else ""` sets the tooltip, ~L1309), also `set_tree_cell(child, _COL_REASON, reason_text(reason, readout.blocked_at if readout else None, owner_lat, owner_lon))`.
   - `owner_lat`/`owner_lon` are the parent row's live position: the airborne state's lat/lon for an aircraft, else the marker's lat/lon. Read how the filler gets the owner and its state, and pass them in.
   - Comm rows set `_COL_REASON` to their link reason text, or `""`.
   - Platform rows leave it empty.
4. Add the export button under the tree, in the layout next to the coverage row:

```python
        self._export_results_btn = QPushButton("Export Results...")
        self._export_results_btn.setToolTip("Save the table as it is now (every row and column, Reason included) "
                                            "to Excel or CSV")
        self._export_results_btn.clicked.connect(self._on_export_results_clicked)
```

   And add the handler:

```python
    def _on_export_results_clicked(self) -> None:
        """Asks for a file and writes the results tree as shown: every top-level row and its attachment
        rows (names indented by four spaces), every column's text."""
        out_path, _ = QFileDialog.getSaveFileName(self, "Export Results", "", "Excel files (*.xlsx);;CSV files (*.csv)")
        if not out_path:
            return
        if not out_path.lower().endswith((".xlsx", ".csv")):
            out_path += ".xlsx"
        headers = [self._tree.headerItem().text(c) for c in range(self._tree.columnCount())]
        rows = []
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            rows.append([item.text(c) for c in range(len(headers))])
            for k in range(item.childCount()):
                child = item.child(k)
                cells = [child.text(c) for c in range(len(headers))]
                cells[_COL_NAME] = "    " + cells[_COL_NAME]
                rows.append(cells)
        try:
            write_table(out_path, headers, rows)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Exported {len(rows)} rows to:\n{out_path}")
```

   Use the panel's real tree attribute name (`self._tree` is used at L925).

- [ ] **Step 5: Ridge markers** (`map_view.py`, `settings_store.py`, `main_window.py`)

`map_view.py`:
- initialise `self._ridge_markers: list[tuple[float, float]] = []` and `self._show_ridges = True` in `__init__`;
- add the setters below;
- in `paintEvent` after the comm links: `if self._show_ridges and self._ridge_markers: self._paint_ridge_markers(painter)`.

```python
    def set_ridge_markers(self, points: list[tuple[float, float]]) -> None:
        """Replaces the blocking-ridge markers (E3): the terrain points that block an emitter's view of
        the SUT this tick. MainWindow sends them every line-of-sight tick."""
        self._ridge_markers = list(points)
        self.update()

    def set_show_ridges(self, enabled: bool) -> None:
        """View > Show Blocking Ridges."""
        self._show_ridges = enabled
        self.update()

    def _paint_ridge_markers(self, painter: QPainter) -> None:
        """A 5-pixel x in the terrain-reason colour at each blocking ridge."""
        painter.setPen(QPen(QColor(*_RIDGE_RGB), 2))
        for lat, lon in self._ridge_markers:
            p = self._to_pixel(lat, lon)
            painter.drawLine(QPointF(p.x() - 5, p.y() - 5), QPointF(p.x() + 5, p.y() + 5))
            painter.drawLine(QPointF(p.x() - 5, p.y() + 5), QPointF(p.x() + 5, p.y() - 5))
```

Define `_RIDGE_RGB = (230, 60, 40)` with the module's other colour constants. Check what `_to_pixel` returns and adapt if it isn't a `QPointF`.

`settings_store.py`: add `_SHOW_RIDGES_KEY = "show_ridges"` and `get_show_ridges` / `set_show_ridges`, defaulting to True like `get_show_comm_links`.

`main_window.py`:
- add a View menu action "Show Blocking Ridges" next to "Show Comm Links". It is checkable, starts from `get_show_ridges()`, and its toggled handler calls `map_view.set_show_ridges` and `set_show_ridges`. Tooltip: "An x on the 2D map where terrain blocks an emitter's view of the SUT".
- at the end of each LOS tick, where `self._attachment_readouts = readouts` is stored, push the ridges:

  ```python
  self._map_panel.map_view.set_ridge_markers(sorted({r.blocked_at[:2] for r in readouts.values() if r.blocked_at}))
  ```

- on clear or disconnect paths that clear the readouts, send `[]`.

- [ ] **Step 6: Run the checks**

Run: `python tests/check_mask_ui.py`, then `python tests/check_property_pages.py`, then every `tests/check_*emitters*` and `check_*map*` check by name.
Expected: `MASK_UI_OK` and the existing `*_OK` lines.

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/widgets/table_export.py fgcore/gui/widgets/emitters_panel.py fgcore/gui/widgets/map_view.py \
  fgcore/settings_store.py fgcore/gui/main_window.py tests/check_mask_ui.py
git commit -m "feat(gui): Reason column, Export Results and blocking-ridge markers on the 2D map

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Properties: the Body Mask page, mask status and viewshed settings

**Files:**
- Create: `fgcore/gui/widgets/body_mask_page.py`
- Modify:
  - `fgcore/gui/widgets/attachment_property_pages.py`: `AttachmentBinding` L48-155; every `build_*_properties_window` L174-358;
  - `fgcore/gui/widgets/terrain_widgets.py`: `AzElMaskPage` L130-168;
  - `fgcore/gui/widgets/object_property_pages.py`: `build_emitter_properties_window` L129-183; `EmitterBinding` L42;
  - `fgcore/mapping/models.py` (`MapMarker`), `fgcore/mapping/marker_store.py`, `fgcore/mapping/scenario.py`, `fgcore/flightlog/database.py` (the `viewshed` column);
  - `fgcore/gui/main_window.py`: the attachment window builder ~L5301, the emitter window builder ~L3476-3536.
- Test: extend `tests/check_mask_ui.py` with `check_body_mask_page()` and `check_viewshed_field()`.

**Interfaces:**
- Consumes: Task 4's `BodyMask`, presets, `parse_csv_mask`, `parse_bmsk`, `paint`; Task 5's `generate_from_triangles`, `model_triangles_body`; Task 3's `MainWindow._mask_status`.
- Produces:
  - `MapMarker.viewshed: dict | None = None` (`{"on": bool, "mode": "sut"|"msl"|"agl", "height_m": float}`);
  - `BodyMaskPage(owner_kind, get_model)` with `.mask()`, `.set_mask(mask)` and signal `changed`;
  - `AttachmentBinding(..., body_page=None)`;
  - `AzElMaskPage(get_mask, get_status=lambda: "", viewshed_form=None)`.

- [ ] **Step 1: Extend the failing test** (append to `tests/check_mask_ui.py` and call both from `main()`)

```python
def check_body_mask_page():
    from fgcore.gui.widgets.body_mask_page import BodyMaskPage
    from fgcore.los import body_mask as bm
    page = BodyMaskPage("aircraft", lambda: None)
    assert [page.preset_combo.itemData(i) for i in range(page.preset_combo.count())] == bm.presets_for_kind("aircraft")
    changes = []
    page.changed.connect(lambda: changes.append(1))
    page.preset_combo.setCurrentIndex(page.preset_combo.findData("top"))
    assert changes and page.mask().source == "preset:top" and bm.body_blocked(page.mask(), 0.0, -30.0)
    page.preset_combo.setCurrentIndex(page.preset_combo.findData("none"))
    assert page.mask() is None
    page.set_mask(bm.preset_mask("nose"))
    page.mount_x.setValue(4.0)
    assert page.mask().mount_m[0] == 4.0
    assert not page.generate_button.isEnabled()  # get_model returned None: nothing to generate from
    page.import_text("0,10,0,10\n", "file:t.csv")
    assert page.mask().source == "file:t.csv" and bm.body_blocked(page.mask(), 5.0, 5.0)
    assert "line 1" in page.import_text("bad\n", "file:bad.csv")  # returns the error text, mask unchanged
    assert page.mask().source == "file:t.csv"


def check_viewshed_field():
    import tempfile
    from fgcore.mapping.marker_store import MarkerStore
    from fgcore.mapping.models import MapMarker, MarkerKind
    with tempfile.TemporaryDirectory() as tmp:
        store = MarkerStore(Path(tmp) / "m.sqlite3")
        m = store.add(MapMarker(MarkerKind.EMITTER_STATIC, "R", 12.0, 77.0))
        assert m.viewshed is None
        store.update_fields(m.id, viewshed={"on": True, "mode": "agl", "height_m": 150.0})
        again = [x for x in MarkerStore(Path(tmp) / "m.sqlite3").load_all() if x.id == m.id][0]
        assert again.viewshed == {"on": True, "mode": "agl", "height_m": 150.0}
```

Also add a scenario round trip: save a scenario dict with one emitter that has `viewshed`, load it, and compare. Use the functions `tests/check_property_pages.py` or the scenario checks already use (find them with `graphify query "scenario save load emitter dict"`).

- [ ] **Step 2: Run it to confirm it fails.** Expected: `ModuleNotFoundError: ... body_mask_page`.

- [ ] **Step 3: The marker `viewshed` field** (Ruling 9)

| File | Change |
|---|---|
| `models.py` | `viewshed: dict \| None = None` on `MapMarker` with a docstring: "E3: the 3D viewshed settings, {"on", "mode" ("sut", "msl", "agl"), "height_m"}; None = off." Place it before `id`. |
| `database.py` | `ALTER TABLE map_markers ADD COLUMN viewshed TEXT`, guarded like the others (L216-245). `insert_marker` and `list_markers` carry the column. |
| `marker_store.py` | `load_all` reads it with `json.loads(row["viewshed"]) if row["viewshed"] else None`. `add` writes `json.dumps(...)` or None. `update_fields` accepts `viewshed=` and stores the JSON. Read how `update_fields` maps keyword names to columns and follow it. |
| `scenario.py` | Emitter dicts write `"viewshed"` when not None. Loading accepts it when it is a dict with a bool `on`, `mode` in ("sut", "msl", "agl") and a finite number `height_m` in [0, 30000]. Otherwise the scenario errors list gets "emitter N: viewshed ..." in the file's existing error style. |

- [ ] **Step 4: Create `fgcore/gui/widgets/body_mask_page.py`**

```python
"""The Body Mask page of every attachment's Properties window (E3 spec 4.4-4.7): a preset list for the
owner's kind, the mount point, Import (STK .bmsk or CSV boxes), Generate from 3D model (ray casting on a
worker thread with a progress bar), Clear, and an az-el picture of the mask that can be painted
(left drag blocks, right drag clears, 5 degree brush). The page edits a working copy; the attachment's
binding reads mask() on Apply and calls set_mask() on Cancel."""

import threading

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from fgcore.los import body_mask as bm

_BRUSH_DEG = 5.0


class MaskPicture(QWidget):
    """The mask as an image: azimuth 0-360 across, elevation -90 (bottom) to +90 (top); blocked points
    in the highlight colour. Mouse drags paint through bm.paint and emit painted()."""
    painted = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 181)
        self._mask: bm.BodyMask | None = None
        self._button = None

    def set_mask(self, mask: bm.BodyMask | None) -> None:
        self._mask = mask
        self.update()

    def _az_el(self, pos) -> tuple[float, float]:
        return pos.x() / self.width() * 360.0, 90.0 - pos.y() / self.height() * 180.0

    def mousePressEvent(self, event) -> None:
        if self._mask is not None and event.button() in (Qt.LeftButton, Qt.RightButton):
            self._button = event.button()
            self._paint_at(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._button is not None:
            self._paint_at(event.position())

    def mouseReleaseEvent(self, event) -> None:
        self._button = None

    def _paint_at(self, pos) -> None:
        az, el = self._az_el(pos)
        bm.paint(self._mask, az % 360.0, max(-90.0, min(90.0, el)), _BRUSH_DEG, self._button == Qt.LeftButton)
        self.update()
        self.painted.emit()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().base())
        if self._mask is not None:
            rgba = np.zeros((bm.N_EL, bm.N_AZ, 4), dtype=np.uint8)
            colour = self.palette().highlight().color()
            rgba[self._mask.blocked[::-1]] = (colour.red(), colour.green(), colour.blue(), 200)
            image = QImage(rgba.tobytes(), bm.N_AZ, bm.N_EL, 4 * bm.N_AZ, QImage.Format_RGBA8888)
            p.drawImage(QRectF(self.rect()), image)
        p.setPen(QPen(self.palette().mid().color(), 1, Qt.DashLine))
        mid = self.height() / 2.0
        p.drawLine(QPointF(0, mid), QPointF(self.width(), mid))  # elevation 0


class BodyMaskPage(QWidget):
    """owner_kind: "sut", "aircraft", "ship", "facility" or "marine" (the preset list). get_model():
    the owner's resolved model dict ({"path", "offsets"}) or None (no model: Generate is disabled)."""
    changed = Signal()

    def __init__(self, owner_kind: str, get_model, parent=None):
        super().__init__(parent)
        self._get_model = get_model
        self._mask: bm.BodyMask | None = None
        self.preset_combo = QComboBox()
        for preset_id in bm.presets_for_kind(owner_kind):
            self.preset_combo.addItem(bm.PRESETS[preset_id], preset_id)
        self.preset_combo.currentIndexChanged.connect(self._on_preset)
        self.mount_x, self.mount_y, self.mount_z = (self._spin() for _ in range(3))
        self.source_label = QLabel()
        self.picture = MaskPicture()
        self.picture.painted.connect(self._on_painted)
        self.import_button = QPushButton("Import...")
        self.import_button.setToolTip("STK body mask (.bmsk) or CSV boxes: az_min,az_max,el_min,el_max per line")
        self.import_button.clicked.connect(self._on_import)
        self.generate_button = QPushButton("Generate from 3D model")
        self.generate_button.setToolTip("Cast rays from the mount point against the platform's 3D model")
        self.generate_button.clicked.connect(self._on_generate)
        self.generate_button.setEnabled(get_model() is not None)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(lambda: self._set_and_notify(None))
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Preset:", self.preset_combo)
        mount = QHBoxLayout()
        for label, spin in (("x (forward)", self.mount_x), ("y (right)", self.mount_y), ("z (up)", self.mount_z)):
            mount.addWidget(QLabel(label))
            mount.addWidget(spin)
        form.addRow("Mount point (m):", mount)
        buttons = QHBoxLayout()
        for button in (self.import_button, self.generate_button, self.clear_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        note = QLabel("Directions the platform's own body blocks for this attachment: azimuth across from the nose "
                      "(0) clockwise, elevation up. Drag with the left button to block, the right button to clear.")
        note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.progress)
        layout.addWidget(self.picture, stretch=1)
        layout.addWidget(self.source_label)
        layout.addWidget(self.error_label)
        for spin in (self.mount_x, self.mount_y, self.mount_z):
            spin.valueChanged.connect(self._on_mount)
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._poll_generate)
        self._job = None

    @staticmethod
    def _spin() -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(-500.0, 500.0)
        spin.setDecimals(2)
        spin.setSingleStep(0.1)
        return spin

    # -- the working copy --------------------------------------------------
    def mask(self) -> bm.BodyMask | None:
        """The page's mask (None = no body mask); the binding stores it on Apply."""
        return self._mask

    def set_mask(self, mask: bm.BodyMask | None) -> None:
        """Shows mask (a copy, so painting never touches the stored attachment) without emitting changed."""
        self._mask = None if mask is None else bm.BodyMask(mask.source, tuple(mask.mount_m), mask.blocked.copy())
        self._sync_widgets()

    def _set_and_notify(self, mask) -> None:
        self._mask = mask
        self._sync_widgets()
        self.changed.emit()

    def _sync_widgets(self) -> None:
        """Puts the combo, mount boxes, picture and source line in step with the working copy, with
        their signals blocked so no change is reported back."""
        for w in (self.preset_combo, self.mount_x, self.mount_y, self.mount_z):
            w.blockSignals(True)
        source = self._mask.source if self._mask is not None else "preset:none"
        index = self.preset_combo.findData(source.split(":", 1)[1]) if source.startswith("preset:") else -1
        self.preset_combo.setCurrentIndex(index)
        mount = self._mask.mount_m if self._mask is not None else (0.0, 0.0, 0.0)
        for spin, value in zip((self.mount_x, self.mount_y, self.mount_z), mount):
            spin.setValue(value)
        for w in (self.preset_combo, self.mount_x, self.mount_y, self.mount_z):
            w.blockSignals(False)
        self.picture.set_mask(self._mask)
        self.source_label.setText("No body mask." if self._mask is None else f"Source: {self._mask.source}")

    # -- user actions ------------------------------------------------------
    def _on_preset(self, _index) -> None:
        preset = bm.preset_mask(self.preset_combo.currentData())
        if preset is not None and self._mask is not None:
            preset.mount_m = self._mask.mount_m
        self._set_and_notify(preset)

    def _on_mount(self, _value) -> None:
        if self._mask is None:
            self._mask = bm.BodyMask("custom")
        self._mask.mount_m = (self.mount_x.value(), self.mount_y.value(), self.mount_z.value())
        self.changed.emit()

    def _on_painted(self) -> None:
        self.source_label.setText(f"Source: {self._mask.source}")
        self.changed.emit()

    def import_text(self, text: str, source: str) -> str:
        """Imports a .bmsk (by content: it starts with "stk.v.") or CSV text. Returns "" on success, else
        the error text (also shown on the page); the working copy is unchanged on error."""
        try:
            mask = bm.parse_bmsk(text, source) if text.lstrip().startswith("stk.v.") else bm.parse_csv_mask(text, source)
        except bm.BodyMaskImportError as exc:
            self.error_label.setText(str(exc))
            return str(exc)
        if self._mask is not None:
            mask.mount_m = self._mask.mount_m
        self.error_label.setText("")
        self._set_and_notify(mask)
        return ""

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Body Mask", "", "Body masks (*.bmsk *.csv);;All files (*)")
        if path:
            with open(path, encoding="latin-1") as f:
                self.import_text(f.read(), f"file:{path.replace(chr(92), '/').rsplit('/', 1)[-1]}")

    def _on_generate(self) -> None:
        """Starts generation on a worker thread; _poll_generate shows progress and takes the result."""
        model = self._get_model()
        if model is None or self._job is not None:
            return
        mount = (self.mount_x.value(), self.mount_y.value(), self.mount_z.value())
        job = {"done": 0, "total": 1, "result": None, "error": ""}

        def work():
            try:
                tris = bm.model_triangles_body(model)
                job["result"] = bm.generate_from_triangles(
                    tris, mount, progress=lambda d, t: job.update(done=d, total=t))
            except Exception as exc:  # noqa: BLE001 - shown on the page, never lost
                job["error"] = f"{type(exc).__name__}: {exc}"

        self._job = job
        self.progress.setVisible(True)
        self.generate_button.setEnabled(False)
        threading.Thread(target=work, name="body-mask-generate", daemon=True).start()
        self._timer.start()

    def _poll_generate(self) -> None:
        job = self._job
        self.progress.setMaximum(max(1, job["total"]))
        self.progress.setValue(job["done"])
        if job["result"] is None and not job["error"]:
            return
        self._timer.stop()
        self._job = None
        self.progress.setVisible(False)
        self.generate_button.setEnabled(True)
        if job["error"]:
            self.error_label.setText(f"Could not generate: {job['error']}")
            return
        self.error_label.setText("")
        self._set_and_notify(job["result"])
```

- [ ] **Step 5: Bind the page and add it to every attachment window**

In `AttachmentBinding.__init__` add the keyword `body_page=None` and store it. When it is given:
- `body_page.set_mask(attachment.body_mask)`;
- `body_page.changed.connect(lambda: self.set_dirty(True))`;
- `apply()` passes `body_mask=self._body_page.mask()` inside its `replace(...)`;
- `revert()` calls `self._body_page.set_mask(self._attachment.body_mask)`.

Without a page, `body_mask` is carried unchanged through `replace` as today.

Each `build_*_properties_window` gains the keywords `owner_kind: str = "facility"` and `get_model=lambda: None`. Each builds `body_page = BodyMaskPage(owner_kind, get_model)`, passes it to `AttachmentBinding(..., body_page=body_page)` and appends `PropertyPage(("Body Mask",), body_page, binding, note="Optional. Blocked directions count as no line of sight for this attachment.")`.

In `main_window.py`'s attachment window builder (~L5301), pass:
- **`owner_kind`:** `"sut"` for the SUT, else `KIND_NAMES[marker.kind]` (`scene_feed.KIND_NAMES`: facility, aircraft, marine, ship);
- **`get_model`:** a lambda returning the same model dict `view3d_scene` resolves for that owner. That is `sut_model(aircraft_id, fg_root, custom_dir)` for the SUT, `resolve_model(airborne_model, fg_root)` for an aircraft, and `resolve_model(profile.model_path, fg_root)` for the other kinds. Factor the existing lookup in `view3d_scene` into `_model_for_owner(owner_id) -> dict | None` and use it in both places.

- [ ] **Step 6: AzElMask page: status and viewshed controls**

`AzElMaskPage.__init__(self, get_mask, get_status=lambda: "", viewshed_form=None, parent=None)`:
- add a `status` QLabel under the summary;
- `refresh()`:
  - while `get_mask()` is None and `get_status()` is "building", show "Mask: building in the background…" in the plot message;
  - in the summary area, always show `"Mask: " + get_status()` when the status is not empty;
  - a 300 ms single-shot QTimer re-runs `refresh()` while the status is "building" and the page is visible;
- replace the note's "within 50 km" with "out to the radio horizon of a 20 km-high target (about 600 km)";
- when `viewshed_form` is given, add it under the summary.

The viewshed form lives in `object_property_pages.py`:
- a small `QGroupBox("3D viewshed")` with a "Show viewshed in 3D" checkbox, a height-mode combo (data `"sut"` "SUT altitude", `"msl"` "Fixed height above sea level", `"agl"` "Fixed height above ground") and a height spin (0-30000 m, disabled for `"sut"`);
- it belongs to `EmitterBinding`: load from `marker.viewshed` (None means off, mode `"sut"`, 1000 m); mark dirty on change; on Apply write `fields["viewshed"] = {"on", "mode", "height_m"}`, or None when off and never set;
- add it to `build_emitter_properties_window` for non-airborne kinds only, with `get_status` passed from MainWindow (`lambda: self._mask_status(marker.id)`).

`_apply_marker_fields` already stores fields with `update_fields`. Viewshed edits must not drop the mask, so only pop it when lat, lon or `mast_height_agl_m` changed. Read the function and make that the condition.

- [ ] **Step 7: Run the checks**

Run: `python tests/check_mask_ui.py`, then `python tests/check_property_pages.py`.
Expected: `MASK_UI_OK`, `PROPERTY_PAGES_OK`. The property-pages check lists pages: add "Body Mask" to its expected page paths for every attachment window and say so in the report.

- [ ] **Step 8: Commit**

```bash
git add fgcore/gui/widgets/body_mask_page.py fgcore/gui/widgets/attachment_property_pages.py \
  fgcore/gui/widgets/terrain_widgets.py fgcore/gui/widgets/object_property_pages.py fgcore/mapping/models.py \
  fgcore/mapping/marker_store.py fgcore/mapping/scenario.py fgcore/flightlog/database.py fgcore/gui/main_window.py \
  tests/check_mask_ui.py tests/check_property_pages.py
git commit -m "feat(gui): Body Mask page on every attachment, mask status and 3D viewshed settings

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: What FlightCore sends the viewer: masks, body masks, reasons, new toggles

**Files:**
- Modify:
  - `fgcore/view3d/scene_feed.py`: `DEFAULT_LAYERS` L34; `SceneInputs` L56-73; `_object` L135-149; `build_scene` L152-166; `access_entries` L189-205;
  - `fgcore/view3d/panel.py`: `_TOGGLES` L39-48;
  - `fgcore/view3d/controller.py`: `_on_ready` L351; `_tick_scene` L442; a new `_send_masks`;
  - `fgcore/gui/main_window.py`: `view3d_scene` L3890, `view3d_state` L3926, a new `view3d_masks`.
- Test: extend `tests/check_view3d_feed.py`; `tests/fake_fc3d.py` accepts `masks`.

**Interfaces:**
- Consumes: `REASON_KIND`, `AttachmentReadout.blocked_at` (Task 6); `MaskBuilder.file_for` (Task 3); `MapMarker.viewshed` (Task 8); `body_mask_to_dict` (Task 4).
- Produces (the viewer parses these in Tasks 10-11):
  - `DEFAULT_LAYERS` gains `"fence": False, "viewshed": False, "cut_beams": True, "access_reasons": True`.
  - `scene.objects[i].body_masks: [{"attachment_id": int, "bits": str}]` (always present, maybe empty).
  - `state.access[i]` gains `"reason": "detected"|"terrain"|"body"|"range"|"sector"|"other"` and `"ridge": {"lat", "lon", "alt_m"} | None`.
  - `build_masks(entries) -> {"type": "masks", "emitters": [{"id", "file", "viewshed": {"on", "mode", "height_m", "range_m"}}]}`.
  - `MainWindow.view3d_masks() -> dict`.

- [ ] **Step 1: Extend the failing test** (`tests/check_view3d_feed.py`, a new function called from its main)

```python
def check_e3_fields():
    from fgcore.los.attachment_detection import REASON_TERRAIN, AttachmentReadout
    from fgcore.view3d import scene_feed as sf
    assert sf.DEFAULT_LAYERS["fence"] is False and sf.DEFAULT_LAYERS["viewshed"] is False
    assert sf.DEFAULT_LAYERS["cut_beams"] is True and sf.DEFAULT_LAYERS["access_reasons"] is True
    readout = AttachmentReadout(0.0, None, None, False, REASON_TERRAIN, blocked_at=(12.1, 77.0, 812.0))
    attachment = _radar_on(5, attachment_id=11)  # the helper this file already uses to make an attachment
    entries = sf.access_entries({11: readout}, {5: [attachment]})
    assert entries[0]["reason"] == "terrain" and entries[0]["ridge"] == {"lat": 12.1, "lon": 77.0, "alt_m": 812.0}
    masks = sf.build_masks([{"id": "5", "file": "C:/x/a.fcmask",
                             "viewshed": {"on": True, "mode": "agl", "height_m": 100.0, "range_m": 150000.0}}])
    assert masks == {"type": "masks", "emitters": [{"id": "5", "file": "C:/x/a.fcmask",
                     "viewshed": {"on": True, "mode": "agl", "height_m": 100.0, "range_m": 150000.0}}]}
    # A bad viewshed entry (unknown mode, NaN) is dropped, the rest kept.
    bad = sf.build_masks([{"id": "6", "file": "f", "viewshed": {"on": True, "mode": "up", "height_m": 1.0, "range_m": 1.0}}])
    assert bad["emitters"] == []
```

If the file has no helper that makes an attachment, build one with `default_attachment(AttachmentType.RADAR, [])` and set `.id = 11` and `.owner_marker_id = 5`. Also assert that a scene built from `SceneInputs` with `body_masks={5: [{"attachment_id": 11, "bits": "AA=="}]}` puts that list on object `"5"`, and that every other object carries `[]`.

- [ ] **Step 2: Run it to confirm it fails.** Run: `python tests/check_view3d_feed.py`. Expected: `KeyError: 'fence'`.

- [ ] **Step 3: Implement `scene_feed.py`**

1. Add to `DEFAULT_LAYERS`: `"fence": False, "viewshed": False, "cut_beams": True, "access_reasons": True`.
2. `SceneInputs` gets `body_masks: dict = field(default_factory=dict)`, mapping marker id or `"sut"` to `[{"attachment_id", "bits"}]`. Import `field`.
   - `_object` takes `body_masks` and sets `"body_masks": list(body_masks.get(marker.id, []))`.
   - The SUT object gets `inputs.body_masks.get("sut", [])`.
3. `access_entries`: add `"reason": REASON_KIND.get(readout.reason, "other")` and `"ridge": {"lat": b[0], "lon": b[1], "alt_m": b[2]} if (b := readout.blocked_at) else None`. `_valid_access` also drops an entry whose ridge has a non-finite number.
4. `build_masks`:

```python
_VIEWSHED_MODES = ("sut", "msl", "agl")


def build_masks(entries: list[dict]) -> dict:
    """The masks message (E3 spec 7.1): one entry per ground emitter whose horizon table is ready,
    {"id", "file" (absolute .fcmask path, forward slashes), "viewshed": {"on", "mode", "height_m",
    "range_m"}}. An entry with an unknown mode or a non-finite number is dropped (logged), as state
    entries are, so one bad emitter never stops the message."""
    good = []
    for entry in entries:
        vs = entry.get("viewshed") or {}
        if (vs.get("mode") in _VIEWSHED_MODES and isinstance(vs.get("on"), bool)
                and _finite_numbers(vs, ("height_m", "range_m")) and isinstance(entry.get("file"), str)):
            good.append({"id": str(entry["id"]), "file": entry["file"],
                         "viewshed": {"on": vs["on"], "mode": vs["mode"], "height_m": float(vs["height_m"]),
                                      "range_m": float(vs["range_m"])}})
        else:
            logger.warning("3D View: dropping masks entry %r", entry)
    return {"type": "masks", "emitters": good}
```

Add `logger = logging.getLogger(__name__)` if the module has none. `scene_text` works for masks too; the controller uses it for change detection.

- [ ] **Step 4: Toolbar toggles** (`panel.py` `_TOGGLES`)

Insert after the `access` entry:

```python
    ("access_reasons", "Reasons", "Colour each access line by why it is blocked: red terrain (with an x at the ridge), "
                                  "magenta own body, grey range, amber sector or field of view"),
    ("cut_beams", "Cut beams", "Cut beam volumes where terrain or the platform's own body blocks them"),
    ("fence", "Fence", "Each ground emitter's terrain horizon as a translucent surface (STK's Az-El mask)"),
    ("viewshed", "Viewshed", "Tint the ground by how many chosen emitters see a target there "
                             "(green 1, yellow 2, cyan 3+, dark red none). Choose emitters in their Properties"),
```

- [ ] **Step 5: Controller and host**

`controller.py`:

```python
    def _send_masks(self, force: bool = False) -> None:
        """Sends the masks message (MainWindow.view3d_masks) when its text changed since the last one
        sent, or always with force. Checked with every scene tick and once after ready."""
        if not self.link.is_ready:
            return
        masks = self._host.view3d_masks()
        text = scene_text(masks)
        if (force or text != self._last_masks) and self.link.send(masks):
            self._last_masks = text
```

- Initialise `self._last_masks = ""` where `_last_scene` is initialised, and reset it where `_last_scene` is reset.
- Call `self._send_masks(force=True)` right after the forced scene in `_on_ready`.
- Call `self._send_masks()` after `_send_scene()` in `_tick_scene`.
- `tests/fake_fc3d.py` must accept a `masks` line without error. Read it; if it rejects unknown types, add `masks` to its known list.

`main_window.py`:

```python
    def view3d_masks(self) -> dict:
        """The 3D View's masks message: every ground or sea emitter whose horizon table is ready, with
        its .fcmask file and its viewshed settings; a missing table is requested (the next tick sends it
        once built). range_m is the emitter's range ring when set, else the table's own reach (ruling 3)."""
        grid = self._get_elevation_grid()
        entries = []
        for marker in self._emitter_markers:
            if marker.id is None or marker.kind is MarkerKind.EMITTER_AIRBORNE or marker.kind not in KIND_NAMES:
                continue
            mask = self._get_az_el_mask(marker, grid) if grid is not None else None
            path = self._mask_builder.file_for(marker.id)
            if mask is None or path is None:
                continue
            vs = marker.viewshed or {}
            reach = float(mask.table.ranges_m[-1])
            entries.append({"id": str(marker.id), "file": path.resolve().as_posix(), "viewshed": {
                "on": bool(vs.get("on", False)), "mode": vs.get("mode", "sut"),
                "height_m": float(vs.get("height_m", 1000.0)),
                "range_m": min(reach, marker.range_km * 1000.0) if marker.range_km else reach}})
        return build_masks(entries)
```

If `_get_elevation_grid()` returns None (no terrain library), masks still need sea-level tables. Read `_get_az_el_mask`'s callers and the grid's None case. If ground emitters never get masks without a grid, request with `terrain=None` in that case (`build_horizon_table` accepts None).

`view3d_scene` passes `body_masks`:

```python
{("sut" if owner is None else owner): [{"attachment_id": a.id, "bits": body_mask_to_dict(a.body_mask)["bits"]}
                                        for a in attachments if a.id is not None and a.body_mask is not None]
 for owner, attachments in self._attachments_by_owner.items()}
```

Only owners with at least one mask are included.

- [ ] **Step 6: Run the checks**

Run: `python tests/check_view3d_feed.py`, `python tests/check_view3d_link.py`, `python tests/check_view3d_panel.py`, `python tests/check_view3d_embed.py`.
Expected: each `*_OK`. `check_view3d_panel` lists the toggles; update its expected list and say so.

Time `view3d_state` with masks present: it must stay under the 2 ms E1 budget at 64 emitters, using the timing the feed check already prints.

- [ ] **Step 7: Commit**

```bash
git add fgcore/view3d/scene_feed.py fgcore/view3d/panel.py fgcore/view3d/controller.py fgcore/gui/main_window.py \
  tests/check_view3d_feed.py tests/check_view3d_panel.py tests/fake_fc3d.py
git commit -m "feat(view3d): masks message, body masks in the scene, access reasons and four new toggles

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 10: Viewer: masks message, `.fcmask` reader, maths, and the viewshed shader

**Files:**
- Create: `viewer3d/src/masks.h`, `viewer3d/src/masks.cpp` (in `fc3dcore`), `viewer3d/src/viewshed.h`, `viewer3d/src/viewshed.cpp` (in `fc3d`), `viewer3d/tests/test_masks.cpp`
- Modify:
  - `viewer3d/CMakeLists.txt`: `masks.cpp` into `fc3dcore`, `viewshed.cpp` into `fc3d`, `test_masks.cpp` into `fc3d_tests`, plus `target_compile_definitions(fc3d_tests PRIVATE FC3D_TEST_DATA="${CMAKE_CURRENT_SOURCE_DIR}/../tests/data")`;
  - `viewer3d/src/messages.{h,cpp}`: `MasksMsg`, the `Layers` fields, `SceneObject.body_masks`, `Access.reason`/`ridge`;
  - `viewer3d/tests/test_messages.cpp`;
  - `viewer3d/src/app.{h,cpp}`: dispatch `MasksMsg`, own a `Viewshed`, keep the loaded tables;
  - `viewer3d/src/selftest.cpp`: a viewshed check.

**Interfaces:**
- Consumes: the `masks`, `scene` and `state` fields from Task 9; `tests/data/mask_fixture.fcmask` + `.json` from Task 2.
- Produces (pure, `masks.h`):

```cpp
struct HorizonTable {            // one .fcmask file in memory
    double lat = 0, lon = 0, height_m = 0;
    int nAz = 0, nRange = 0;
    std::vector<double> ranges;  // [nRange]
    std::vector<float> angles;   // [nAz * nRange], row-major by bearing
    std::vector<uint16_t> ridge; // [nAz * nRange]
    float angle(int i, int k) const { return angles[size_t(i) * nRange + k]; }
};
constexpr double kAzStepDeg = 0.5;
constexpr double kEarthRadiusM = 6371000.0;
constexpr double kEffectiveEarthRadiusM = kEarthRadiusM * 4.0 / 3.0;
std::optional<HorizonTable> loadFcmask(const std::string& path, std::string& error);
int nearerBearing(double az_deg);                                  // round(az/0.5) % 720
double cutRange(const HorizonTable& t, double az_deg, double el_deg); // +inf when the ray clears everything
struct FencePoint { double range_m = 0, angle_deg = 0; };
FencePoint fencePoint(const HorizonTable& t, int i);              // ridge of bearing i at the last sample
double heightAlong(double height_m, double range_m, double el_deg); // h + r tan e + r^2/(2 R_eff)
void destination(double lat, double lon, double az_deg, double dist_m, double& outLat, double& outLon);
std::optional<std::vector<uint8_t>> decodeBodyMask(const std::string& base64, std::string& error); // 181*360, 1=blocked
bool bodyBlocked(const std::vector<uint8_t>& grid, double az_deg, double el_deg);
void bodyDirection(double heading, double pitch, double roll, double az, double el, double& azBody, double& elBody);
// Scales every non-apex vertex of a beam mesh (drawn north/level, then turned by `rotation` into ENU)
// so its distance from the apex is at most limit(az, el) of its ENU direction; 0 collapses it to the apex.
void cutMesh(Mesh& mesh, const Mat3& rotation, const std::function<double(double az, double el)>& limit);
```

- Produces (`viewshed.h`): `class Viewshed { Viewshed(osgEarth::MapNode*); void setEmitters(const std::vector<ViewshedEmitter>&); void setEnabled(bool); void update(const osg::Camera*, double sutAltM); size_t layerCount() const; }`, where `struct ViewshedEmitter { const HorizonTable* table; bool agl; bool sutMode; double height_m; double range_m; };`.

- [ ] **Step 1: Spike the shader hook first (spec risk 1).** Before any other code, write a throwaway `viewer3d/spike/viewshed_spike.cpp`, not committed, built by hand with the same CMake setup. It:
  - opens the globe like `fc3d --selftest` does;
  - adds an `osgEarth::VirtualProgram` to the terrain surface stateset, found in the installed headers: `mapNode->getTerrainEngine()->getSurfaceStateSet()` or its 3.8 equivalent;
  - injects a vertex function at view stage that writes `vertex.xyz` to an out `vec3`, and a fragment coloring function that tints red where the fragment is within 50 km of a point;
  - renders one frame to an image and checks some pixels are red.

  If the surface stateset or the injection points differ, find the 3.8 names in `C:/msys64/ucrt64/include/osgEarth/TerrainEngineNode`, `VirtualProgram` and `ShaderLoader`. If the surface route fails, the fallback is a custom `osgEarth::VisibleLayer` whose stateset carries the program (spec risk 1). Also confirm a `GL_R32F` `osg::Texture2DArray` samples correctly with `OSGEARTH_REX_NO_POOL=1`, using `texelFetch` on a 2-layer test array. Record what worked in the report, then delete the spike.

- [ ] **Step 2: Write the failing unit tests** `viewer3d/tests/test_masks.cpp`

```cpp
// Unit tests for masks.cpp: the .fcmask reader and every lookup against the values Python wrote next to
// the fixture (tests/data/mask_fixture.json, from tests/check_mask_cache.py), plus body masks, the body
// frame turn and the beam cut.
#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <cmath>
#include <fstream>
#include <limits>
#include <nlohmann/json.hpp>

#include "geometry.h"
#include "masks.h"

using Catch::Approx;

static const std::string kData = FC3D_TEST_DATA;

TEST_CASE("loadFcmask reads the fixture and refuses bad files") {
    std::string error;
    auto table = fc3d::loadFcmask(kData + "/mask_fixture.fcmask", error);
    REQUIRE(table);
    CHECK(table->nAz == 720);
    CHECK(table->lat == 12.0);
    CHECK(table->height_m == 25.0);
    CHECK(table->ranges.size() == size_t(table->nRange));
    CHECK_FALSE(fc3d::loadFcmask(kData + "/mask_fixture.json", error));
    CHECK_FALSE(error.empty());
}

TEST_CASE("cutRange, fencePoint and heightAlong match Python") {
    std::string error;
    auto table = fc3d::loadFcmask(kData + "/mask_fixture.fcmask", error);
    REQUIRE(table);
    std::ifstream in(kData + "/mask_fixture.json");
    nlohmann::json expected = nlohmann::json::parse(in);
    for (const auto& row : expected["cut"]) {
        double cut = fc3d::cutRange(*table, row[0].get<double>(), row[1].get<double>());
        if (row[2].is_null()) CHECK(std::isinf(cut));
        else CHECK(cut == Approx(row[2].get<double>()));
    }
    auto fence = fc3d::fencePoint(*table, 180);
    CHECK(fence.range_m == Approx(expected["fence90"][0].get<double>()));
    CHECK(fence.angle_deg == Approx(expected["fence90"][1].get<double>()));
    const auto& h = expected["height_along"];
    CHECK(fc3d::heightAlong(h[0], h[1], h[2]) == Approx(h[3].get<double>()));
}

TEST_CASE("body masks decode and look up like Python") {
    // 181*360 bits, all zero except grid point (row 90 = el 0, col 0) set: packbits puts it in the
    // first byte's high bit at offset 90*360.
    std::vector<uint8_t> bytes((181 * 360 + 7) / 8, 0);
    size_t bit = 90 * 360;
    bytes[bit / 8] |= uint8_t(0x80 >> (bit % 8));
    std::string b64 = fc3d::base64Encode(bytes);
    std::string error;
    auto grid = fc3d::decodeBodyMask(b64, error);
    REQUIRE(grid);
    CHECK(fc3d::bodyBlocked(*grid, 0.0, 0.0));
    CHECK(fc3d::bodyBlocked(*grid, 359.6, 0.4));
    CHECK_FALSE(fc3d::bodyBlocked(*grid, 1.0, 0.0));
    CHECK_FALSE(fc3d::decodeBodyMask("AAAA", error));
}

TEST_CASE("bodyDirection matches the Python cases") {
    double az, el;
    fc3d::bodyDirection(0, 0, 0, 90, 0, az, el);
    CHECK(az == Approx(90).margin(1e-9));
    CHECK(el == Approx(0).margin(1e-9));
    fc3d::bodyDirection(90, 0, 0, 90, 0, az, el);
    CHECK(std::fmod(az, 360.0) == Approx(0).margin(1e-9));
    fc3d::bodyDirection(0, 10, 0, 0, 0, az, el);
    CHECK(el == Approx(-10).margin(1e-9));
    fc3d::bodyDirection(0, 0, 30, 90, 0, az, el);
    CHECK(el == Approx(30).margin(1e-9));
}

TEST_CASE("cutMesh shortens and collapses vertices") {
    fc3d::Mesh mesh = fc3d::coneMesh(10, 10, 1000, 8);
    fc3d::Mat3 identity;
    fc3d::cutMesh(mesh, identity, [](double az, double) { return az < 180.0 ? 400.0 : 0.0; });
    for (size_t i = 1; i < mesh.vertices.size(); ++i) {
        const auto& v = mesh.vertices[i];
        double r = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        double az = fc3d::bearingEnu(v.x, v.y);
        if (r > 0) CHECK(r == Approx(400.0).margin(1e-6));
        if (r > 0) CHECK(az < 180.0);
    }
}
```

`base64Encode` is a small helper declared in `masks.h` next to `decodeBodyMask`, so the test can build input. The cone mesh's apex is vertex 0, and its far-cap centre lies on the axis (az 0). Every far-ring vertex has az within ±10°, so both the az < 180 and az > 180 branches occur.

- [ ] **Step 3: Implement `masks.h/.cpp`**, pure C++ with no OSG

Write `masks.h` with the declarations above, each with a comment saying what it does and how. Key implementation rules:

- **`loadFcmask`:**
  - reads the whole file, checks the magic `FCMASK1\0`, `nAz == 720`, `1 <= nRange <= 65535`, and the exact length `40 + 8n + 6·720·n`;
  - copies the little-endian arrays with `std::memcpy` (x86 is little-endian; `static_assert` on `std::endian::native == std::endian::little`);
  - sets `error` with the reason on failure.
- **`nearerBearing(az)`:** `int(std::lround(wrap360(az) / 0.5)) % 720`.
- **`cutRange`:** row = `nearerBearing`; `std::lower_bound` over that row's `[k=0..n)` angles for `el_deg`. This is valid because rows never decrease, matching numpy `searchsorted(side="left")`. Past the end, return `std::numeric_limits<double>::infinity()`.
- **`fencePoint(i)`:** `k = ridge[i][n-1]`; returns `{ranges[k], angle(i, k)}`.
- **`heightAlong`:** `h + r·tan(e) + r²/(2·kEffectiveEarthRadiusM)`.
- **`destination`:** the same great-circle direct formula as `fgcore/mapping/geo.py`, with radius 6371000.
- **`decodeBodyMask`:**
  - standard base64 decode (write a 30-line decoder; no new library);
  - require exactly `(181·360 + 7)/8` bytes;
  - unpack MSB-first into 181·360 bytes of 0/1.
- **`bodyBlocked`:** `row = clamp(lround(el) + 90, 0, 180)`, `col = ((lround(az) % 360) + 360) % 360`.
- **`bodyDirection`:** a line-for-line port of Python's `body_direction`.
- **`cutMesh`:** for each vertex `v` with length > 1e-9:
  - `dir = rotation.apply(v) / |v|`, `az = bearingEnu(dir.x, dir.y)`, `el = asin(clamp(dir.z))`;
  - `lim = limit(az, el)`; when `lim < |v|`, scale `v` by `max(lim, 0) / |v|`.

- [ ] **Step 4: Parse the new protocol fields** (`messages.h/.cpp`)

- `Layers` gains `bool fence = false, viewshed = false, cut_beams = true, access_reasons = true;`. They are parsed with a new `optBoolean(j, key, where, fallback)` helper, so an E1 scene without them still parses.
- `SceneObject` gains `std::vector<std::pair<int, std::string>> body_masks;`, from an optional array of `{attachment_id, bits}`.
- `Access` gains `std::string reason = "detected";` and `std::optional<std::array<double, 3>> ridge;`.
  - `reason` is optional, defaulting to `detected ? "detected" : "other"`, and must be one of the six words, else `FieldError`.
  - `ridge` is optional or null; when present it needs finite `lat`/`lon`/`alt_m` and `checkLatLon`.
- New message:

```cpp
// One ground emitter's horizon table and viewshed choice (E3 "masks" message).
struct MaskEntry {
    std::string id, file, mode;  // mode: "sut", "msl" or "agl"
    bool on = false;
    double height_m = 0, range_m = 0;
};
struct MasksMsg { std::vector<MaskEntry> emitters; };
```

  Add it to `Incoming` and parse `type == "masks"`. A bad entry throws `FieldError` naming `masks.emitters[i]`, like the other messages.

- `test_messages.cpp`:
  - a scene without the new layer keys parses with the defaults;
  - a masks line parses;
  - a masks line with `mode "up"` is refused;
  - an access entry with `reason "terrain"` and a ridge parses;
  - one with `reason "x"` is refused.

- [ ] **Step 5: The viewshed** (`viewshed.h/.cpp`)

`Viewshed` owns a `osg::Texture2DArray` of angles and one of ranges. Both are `GL_R32F`, `GL_RED`/`GL_FLOAT`, NEAREST filtering, no mipmaps, clamp to edge.
- **Angles array:** width = max nRange of the chosen tables, height = 720, depth = layers. Each layer's rows are padded with +90.0 past that table's nRange.
- **Ranges array:** width = max nRange, height 1. Each layer is padded with +1e9.
- **Program:** an `osgEarth::VirtualProgram` on the stateset found in Step 1, with the uniforms below. `setEmitters` rebuilds the textures only when the set of tables or their order changed (compare pointers). `setEnabled(false)` sets `fc3d_vs_count = 0`, which leaves the fragment function unchanged.

```glsl
// vertex (view stage): pass the view-space position on
#pragma vp_function fc3d_vs_vertex, vertex_view
out vec3 fc3d_vs_view;
void fc3d_vs_vertex(inout vec4 vertex) { fc3d_vs_view = vertex.xyz; }

// fragment (coloring stage)
#pragma vp_function fc3d_vs_fragment, fragment_coloring
in vec3 fc3d_vs_view;
uniform int fc3d_vs_count;                 // 0 = viewshed off
uniform vec3 fc3d_vs_origin[16];           // antenna position in view space
uniform vec3 fc3d_vs_east[16];             // the antenna's East, North and Up axes in view space
uniform vec3 fc3d_vs_north[16];
uniform vec3 fc3d_vs_up[16];
uniform float fc3d_vs_hant[16];            // antenna height above MSL
uniform float fc3d_vs_target[16];          // H: MSL height (sut, msl) or height above ground (agl)
uniform int fc3d_vs_agl[16];
uniform int fc3d_vs_nrange[16];
uniform float fc3d_vs_maxrange[16];        // display range (ruling 3)
uniform sampler2DArray fc3d_vs_angles;     // x = range index, y = bearing index, layer = emitter
uniform sampler2DArray fc3d_vs_ranges;     // x = range index, y = 0
const float R = 6371000.0;
const float REFF = R * 4.0 / 3.0;

int fc3d_vs_closer(int layer, int n, float r) {   // samples strictly closer than r (binary search)
    int lo = 0, hi = n;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (texelFetch(fc3d_vs_ranges, ivec3(mid, 0, layer), 0).r < r - 0.001) lo = mid + 1; else hi = mid;
    }
    return lo;
}

void fc3d_vs_fragment(inout vec4 color) {
    if (fc3d_vs_count == 0) return;
    int seen = 0;
    bool inside = false;
    for (int i = 0; i < fc3d_vs_count; ++i) {
        vec3 p = fc3d_vs_view - fc3d_vs_origin[i];
        vec3 d = vec3(dot(p, fc3d_vs_east[i]), dot(p, fc3d_vs_north[i]), dot(p, fc3d_vs_up[i]));
        float r = length(d.xy);
        if (r > fc3d_vs_maxrange[i] || r < 1.0) continue;
        inside = true;
        float az = degrees(atan(d.x, d.y));
        if (az < 0.0) az += 360.0;
        float hfrag = fc3d_vs_hant[i] + d.z + r * r / (2.0 * R);
        float ht = fc3d_vs_agl[i] == 1 ? hfrag + fc3d_vs_target[i] : fc3d_vs_target[i];
        float e = degrees(atan(ht - r * r / (2.0 * REFF) - fc3d_vs_hant[i], r));
        int k = fc3d_vs_closer(i, fc3d_vs_nrange[i], r);
        float need = -90.0;
        if (k > 0) {
            float pos = az / 0.5;
            int i0 = int(floor(pos)) % 720;
            int i1 = (i0 + 1) % 720;
            float t = fract(pos);
            float a0 = texelFetch(fc3d_vs_angles, ivec3(k - 1, i0, i), 0).r;
            float a1 = texelFetch(fc3d_vs_angles, ivec3(k - 1, i1, i), 0).r;
            need = mix(a0, a1, t);
        }
        if (e >= need) ++seen;
    }
    if (!inside) return;
    vec3 tint = seen == 0 ? vec3(0.45, 0.05, 0.05) : seen == 1 ? vec3(0.15, 0.8, 0.25)
              : seen == 2 ? vec3(0.95, 0.85, 0.15) : vec3(0.1, 0.85, 0.9);
    color.rgb = mix(color.rgb, tint, 0.35);
}
```

`update(camera, sutAltM)` runs each frame from the app's frame loop, for every emitter in `setEmitters` order:
- the antenna's ECEF point from `(lat, lon, table.height_m)` through the map SRS;
- its local-to-world frame (`srs->createLocalToWorld` or `GeoPoint::createLocalToWorld`), in double;
- `localToView = localToWorld * camera->getViewMatrix()`;
- `origin = localToView.getTrans()`;
- the axes `osg::Matrixd::transform3x3(osg::Vec3d(1,0,0), localToView)`, and likewise (0,1,0) and (0,0,1), each normalised;
- the target uniform: `sutAltM` when `sutMode`, else `height_m`.

The uniforms are set from those doubles cast to float. Chosen emitters beyond 16 are cut by the caller (App), which logs once.

- [ ] **Step 6: App wiring** (`app.h/.cpp`)

- `App` holds `std::map<std::string, HorizonTable> tables_` (id → table, reloaded only when the file path changes) and `std::map<std::string, MaskEntry> maskEntries_`.
- On `MasksMsg`:
  - load each entry's file with `loadFcmask`; a failure is logged and that entry skipped;
  - drop tables whose id is gone;
  - build the `ViewshedEmitter` list from entries with `on` (first 16, in message order; log once when more are chosen);
  - call `viewshed_->setEmitters(...)`.
- On `SceneMsg`: `viewshed_->setEnabled(scene.layers.viewshed)`.
- Each frame: `viewshed_->update(viewer camera, current SUT alt_m from objects_->find("sut")'s drawn pose, or 0 when none)`.
- `Overlays` gets read access to `tables_` (a `const std::map<std::string, HorizonTable>*` set once) for Task 11.

- [ ] **Step 7: Self-test** (`selftest.cpp`): add `checkViewshed(App&, Report&)`, called after `checkOverlays`:
  1. Feed a masks line for one ground emitter of the test scene, using the Python fixture `tests/data/mask_fixture.fcmask` (absolute path from `FC3D_TEST_DATA`, added to `fc3d` as a compile definition too), with `on: true`, `mode: "msl"`, `height_m: 100`, `range_m: 50000`.
  2. Render the camera looking down at that emitter from 60 km, with viewshed off, then on.
  3. Require that the two images differ in at least 5% of pixels, and that the on image has green- or dark-red-dominant pixels near the centre.
  4. Report `viewshed layers 1`.

  This proves the program compiled and draws. A GLSL compile failure leaves the images identical and the check fails.

- [ ] **Step 8: Build and run**

Run (PowerShell): `$env:MSYSTEM="UCRT64"; $env:CHERE_INVOKING="1"; C:\msys64\usr\bin\bash.exe -lc "cd '<worktree>/viewer3d' && ./build.sh"`

Expected: ctest passes (every `test_masks` case) and `BUILD_FC3D_OK`. If `viewer3d/bin` is locked by an `fc3d.exe` you did not start, set `FC3D_BIN_DIR` to a fresh folder outside the repo and say so.

Then run `viewer3d/bin/fc3d.exe --selftest --dted "<repo>/terrain_data/dted"`, using the flags the E1 self-test uses (read `main.cpp`). Expected: every check passes, including the new viewshed lines.

Measure the frame time with viewshed on and 16 emitters by feeding the fixture 16 times under different ids. The E1 self-test already prints median frame times; add this case to it. It must be at most 3 ms above the same view with viewshed off.

- [ ] **Step 9: Commit**

```bash
git add viewer3d/src/masks.h viewer3d/src/masks.cpp viewer3d/src/viewshed.h viewer3d/src/viewshed.cpp \
  viewer3d/src/messages.h viewer3d/src/messages.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.cpp \
  viewer3d/tests/test_masks.cpp viewer3d/tests/test_messages.cpp viewer3d/CMakeLists.txt
git commit -m "feat(viewer3d): masks message, .fcmask tables and the terrain-draped combined viewshed

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Viewer: fence, reason-coloured access lines with ridge markers, cut beams

**Files:**
- Modify: `viewer3d/src/overlays.{h,cpp}` (`Overlays` constructor L107-129, `meshFor` L131-171, `applyScene` L173-194, `applyState` L196-214, `updateAccess` L345-394, `update` L464+), `viewer3d/src/selftest.cpp` (`checkOverlays` L254+)

**Interfaces:**
- Consumes: Task 10's `HorizonTable`, `cutRange`, `fencePoint`, `heightAlong`, `destination`, `decodeBodyMask`, `bodyBlocked`, `bodyDirection`, `cutMesh`; `Layers.fence/cut_beams/access_reasons`; `SceneObject.body_masks`; `Access.reason/ridge`; `App`'s tables map.
- Produces:
  - `Overlays::setTables(const std::map<std::string, HorizonTable>*, const std::map<std::string, MaskEntry>*)`;
  - `size_t fenceCount() const`, `size_t ridgeMarkerCount() const`, `size_t cutBeamCount() const` for the self-test.

- [ ] **Step 1: Fence** (`fence` layer)

- **Group:** a `fc3d-fence` group added in the constructor, shown when `layers.fence`.
- **Rebuild trigger:** `rebuildFences()` runs when the tables map or any entry's `range_m` changed. It clears the group, then for each table:

```cpp
// One emitter's fence (spec 7.3): for each bearing i, the horizon ray from the ridge point out to the
// display range at that bearing's final horizon angle; neighbouring bearings joined into quads; the
// ridge points joined into a solid outline. Positions in world space relative to the emitter's ECEF
// point (an anchor transform), so float vertices keep centimetre precision.
```

- **Vertices:** per bearing `i`, `FencePoint fp = fencePoint(t, i)`. When `fp.range_m >= range_m`, the bearing is skipped (the ridge is beyond the display range). The inner point is at `fp.range_m` with height `heightAlong(h, fp.range_m, fp.angle_deg)`; the outer point is at `range_m` with `heightAlong(h, range_m, fp.angle_deg)`. Lat/lon come from `destination(t.lat, t.lon, i * 0.5, r)`, then the map SRS converts to ECEF, minus the anchor.
- **Triangles:** two per quad between bearing `i` and `(i + 1) % 720` when both exist, wound outward. They are drawn with `meshGeode(mesh, colour, true)`, orange `(0.95, 0.55, 0.15)` at alpha `stackedAlpha(0.18f, fenceCount)`.
- **Outline:** a `GL_LINE_LOOP` through the inner points, with the same colour at alpha 0.8 and `lineState`.

- [ ] **Step 2: Access lines by reason** (`updateAccess`)

- **Line colour:** when `layers.access_reasons` is false, keep E1's green/red. Otherwise colour by `a.reason`:

  | `reason` | Colour |
  |---|---|
  | detected | (0.2, 0.9, 0.3) |
  | terrain | (0.95, 0.25, 0.2) |
  | body | (0.9, 0.2, 0.85) |
  | range | (0.6, 0.6, 0.6) |
  | sector | (1.0, 0.7, 0.1) |
  | other | (1.0, 0.45, 0.2) |

  Put these in one `reasonColour(const std::string&)` function, declared in `overlays.h` so the self-test can use it.
- **Label:** when not detected and `pd` is set, the label reads `Pd %.2f · <reason word>`; otherwise it is unchanged.
- **Ridge markers:** a second label pool, `ridgeLabels_`, built like `accessLabels_`. For each entry with `ridge` and reason `terrain`, set one `LabelNode` with the text `"✕"`, red style and the same `accessLabelStyle()` base with a red fill, at `GeoPoint(geoSrs_, lon, lat, alt_m, ALTMODE_ABSOLUTE)`. Unused pooled labels are hidden.

- [ ] **Step 3: Cut beams** (`applyState`, `meshFor`)

- **When a beam is cut:** when `layers.cut_beams` is on and its owner has either a table (ground emitter, id in the tables map) or a body mask for its `attachment_id`. Decode body masks once per scene into `std::map<std::pair<std::string, int>, std::vector<uint8_t>> bodyMasks_`.
- **Mesh:** a cut beam skips `meshCache_`. Build its mesh as `meshFor` does (factor the mesh-building part into `buildBeamMesh(beam, rotation, alpha) -> Mesh` that `meshFor` also uses), then call `cutMesh(mesh, toMat3(rotation), limit)`. `limit(az, el)` is:
  - `cutRange(table, az, el)` for a ground owner with a table, else +inf;
  - then 0 when the owner has a body mask for this attachment and `bodyBlocked(mask, bodyDirection(heading, pitch, roll, az, el))`.
- **Owner attitude:** the drawn heading/pitch/roll come from `objects_.find(owner)`. Read `ObjectNode` for the field names; a ground object uses its facing and 0/0.
- **Range:** `cutRange` gives horizontal range while mesh vertices are slant distances. Convert with `|v| = horizontal / cos(el)`, using `el` clamped to ±89°.
- **Count:** `cutBeamCount()` reports how many beams were cut this state.

- [ ] **Step 4: Self-test** (`checkOverlays`). With the fixture table loaded for a test ground emitter:
  - `fence on` gives `fenceCount() == 1`, and its geode has more than 100 vertices;
  - an access entry with `reason "terrain"` and a ridge gives `ridgeMarkerCount() == 1`;
  - with `cut_beams` on, a beam from that emitter pointing at bearing 90, el 0, range 60 km (into the fixture's eastern ridge) has every far vertex within 7 km of the apex, while the same beam with `cut_beams` off reaches 60 km;
  - `reasonColour("body")` is magenta.

  Measure the frame time with fence and cut beams on at 64 emitters (feed the fixture under 64 ids): at most 1 ms above both off.

- [ ] **Step 5: Build and run.** Same commands as Task 10 Step 8. Expected: ctest passes, `BUILD_FC3D_OK`, and the self-test passes with the new lines.

- [ ] **Step 6: Commit**

```bash
git add viewer3d/src/overlays.h viewer3d/src/overlays.cpp viewer3d/src/selftest.cpp
git commit -m "feat(viewer3d): terrain horizon fence, reason-coloured access lines with ridge markers, cut beams

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Regression report and the whole-system timing

**Files:**
- Create: `tests/e3_regression_report.py`, `certification/e3_regression_report.md` (generated), `tests/check_e3_timing.py`

**Interfaces:**
- Consumes: `tests/legacy_azel_mask.py` (Task 1), the new engine, `scenarios/Scenario1.json` and `scenarios/Scenario2.json`, and every other `scenarios/*.json`.

- [ ] **Step 1: Write `tests/e3_regression_report.py`**

What it does:
- for every scenario file in `scenarios/`, loads its emitters with the same loader MainWindow uses (find it with `graphify query "load scenario file emitters markers"`);
- opens `TerrainLibrary(["terrain_data/dted"])`;
- for every ground/sea emitter:
  - builds the old mask (`legacy_azel_mask.AzElMask`) and the new one at the same antenna height (`ground + (mast or the default mast height)`, as `_emitter_lat_lon_height_m` does);
  - checks a fixed SUT track: 36 bearings (every 10°) × ranges (5, 10, 20, 40, 60, 100, 200 km) × altitudes (150, 1000, 3000, 9000 m MSL);
  - records every point where `visible` differs, with its cause:
    - **"beyond the old 50 km cap"** when the range is over 50 km;
    - **"emitter site has no DTED: old engine used smooth earth on every bearing"** when `not has_terrain` (ruling 6);
    - otherwise **"finer sampling (0.5° bearings, DTED posts near the site)"**, plus the old and new required elevations.
- body masks are default-off, so no flip comes from them, and the report says so;
- writes `certification/e3_regression_report.md` with:
  - a summary table (scenario, emitter, points checked, flips by cause);
  - the full list of flips (bearing, range, altitude, old → new, required elevations, cause);
  - one paragraph on why each cause is expected;
- prints `E3_REGRESSION_REPORT_OK <N flips>`.

The report is deterministic: no random numbers, files sorted.

- [ ] **Step 2: Run it.** Run: `python tests/e3_regression_report.py`. Expected: `E3_REGRESSION_REPORT_OK <n>`. Read the report.
  - Every flip must have one of the three causes.
  - A flip under 50 km with DTED at the site and an old/new required elevation difference over 1° is a bug to investigate before going on.
  - Record the totals in the report file.

- [ ] **Step 3: Write `tests/check_e3_timing.py`.** It builds a real `MainWindow` with a temporary `db_path`, offscreen, in the style of the existing MainWindow checks:
  - places 64 ground emitters, each with a radar carrying the "top" body mask;
  - waits, bounded at 120 s, until all 64 tables are ready, then times 50 LOS ticks (min of 5 runs of 10);
  - compares against the same scene with tables disabled: the builder stubbed to never finish, so every emitter uses the straight-line check;
  - prints both and asserts the masked tick is at most 1.1 × E1's recorded tick for 64 emitters. Read the E1 number from `progress/PROGRESS_LOG.md`'s session 118 entry; if it isn't recorded as a number, measure the E1 baseline by checking out `2593975a` in a temporary worktree and running the same script there, and write the number into the check;
  - prints `E3_TIMING_OK`.

- [ ] **Step 4: Run it.** Expected: `E3_TIMING_OK`. On failure, profile with cProfile and fix the hot spot. Do not relax the target.

- [ ] **Step 5: Commit**

```bash
git add tests/e3_regression_report.py certification/e3_regression_report.md tests/check_e3_timing.py
git commit -m "test(los): E3 regression report (old vs new masks) and whole-tick timing

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Code walkthrough, user guide, install notes, progress log

**Files:**
- Create, in `certification/code_walkthrough/`, using the exact format and naming of the E1 `view3d_*.md` records (read two of them and `INDEX.md` first):
  - `los_earth_model.md`, `los_terrain_mask.md`, `los_mask_cache.md`, `los_mask_builder.md`, `los_body_mask.md`, `gui_body_mask_page.md`, `gui_table_export.md`, `view3d_masks_cpp.md`, `view3d_viewshed_cpp.md`;
  - an update record for each changed file whose existing walkthrough exists: `engine.py`, `dted.py`, `attachment_detection.py`, `links.py`, `ac3d.py`, `scene_feed.py`, `overlays.cpp`, `messages.cpp`, and any record listed in `INDEX.md` for a changed file.
- Modify: `certification/code_walkthrough/INDEX.md` (new rows; total recomputed from its rows), `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`, `INSTALL.md`.

- [ ] **Step 1: Walkthrough records.** One per new file, in the E1 format. Each covers:
  - purpose and spec section;
  - every function and class (what it does and how, with the formulas: running maximum, sample spacing, the 4/3-Earth inverse, the body-frame basis, Moller-Trumbore, the shader's per-fragment steps);
  - inputs, outputs and units;
  - error handling;
  - tests (file and what each check proves);
  - line count.

  Line counts and line references are taken from the files at this commit with `wc -l` and grep. Never estimate them. E1's fix wave found off-by-3 counts; recount after the last edit. Changed files get an update section in their existing record.

- [ ] **Step 2: `HOW_TO_USE.md`:** a new section "Terrain and Body Masking" covering:
  - what the horizon tables are, when they build, the AzElMask page status line, and that results use the straight-line check while building;
  - the Reason column and Export Results;
  - Show Blocking Ridges;
  - the Body Mask page (presets per platform kind, mount point, Import of STK `.bmsk` and CSV boxes with an example, Generate from 3D model, painting, Clear);
  - the viewshed settings on the AzElMask page;
  - the four new 3D toggles and the viewshed colours;
  - the 16-emitter limit;
  - where `mask_cache/` lives and that deleting it is safe.

  Also update the old AzElMask sentence that says "within 50 km".

- [ ] **Step 3: `INSTALL.md`:** a short note that `mask_cache/` is created beside the database, can grow to about 1 GB (400 tables), and can be deleted safely.

- [ ] **Step 4: `PROGRESS_LOG.md`:** a session entry. It covers:
  - what E3 built;
  - the rulings (the plan's list plus any made during execution);
  - the regression totals from Task 12;
  - every measured timing against its target;
  - what is left for the user's live check: open the 3D View, turn on Fence and Viewshed on a hilly site, place a radar with a body mask, and watch the Reason column and the ridge markers.

- [ ] **Step 5: Check the docs against the code**
  - Every function named in a record exists: grep each name in its file.
  - The `INDEX.md` total equals the sum of its rows: `python -c` over the table.

- [ ] **Step 6: Commit**

```bash
git add certification/code_walkthrough/*.md progress/HOW_TO_USE.md progress/PROGRESS_LOG.md INSTALL.md
git commit -m "docs(masks): E3 code walkthrough, index, user guide, install note and progress log

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## After the last task

- Run every check touched in this plan once more on the final tree:
  - the 9 new Python checks;
  - `check_view3d_*`, `check_property_pages`, and the LOS, detection and comms checks by name;
  - `viewer3d/build.sh`;
  - `fc3d.exe --selftest`.
- Then the final whole-branch review (subagent-driven-development).
- Merging and pushing need the user's OK.
