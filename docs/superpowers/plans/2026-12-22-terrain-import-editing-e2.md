# Terrain Import and Elevation Editing (E2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The user can import their own terrain files and edit ground heights (shapes, areas, a brush and single points, with undo). Edits are saved "Everywhere" or per scenario. Every terrain consumer uses the result: line of sight, detection, RWR, coverage, comm links, horizon masks, fences, viewsheds, emitter ground heights and the 3D View.

**Architecture:** The list of edits is the truth.
- `fgcore/los/terrain_edits.py` **bakes** the edits into float32 height tiles on a fixed worldwide 1/3 arc-second grid (540 × 540 posts, 0.05° a tile). It writes only the posts an edit covers.
- `fgcore/los/layered_terrain.py` stacks the base (`TerrainLibrary`: DTED, the bundled grid, else 0 m), the imports and the baked tiles behind `TerrainLibrary`'s own interface.
- The 3D viewer reads the same tile files through one custom osgEarth elevation layer, and the imports through GDAL layers.
- Imports are converted once by `fc3d.exe --terrain-job`, which uses the GDAL the viewer already bundles.
- `fgcore/gui/terrain_edit_controller.py` owns the lists, undo/redo and a background bake worker. The Terrain Editor dock, the 2D map and the 3D View all ask it for changes.

**Tech Stack:**
- Python 3.14, numpy 2.5, PySide6.
- C++17, osgEarth 3.8, OpenSceneGraph 3.6.5, GDAL 3.13, nlohmann-json, spdlog, Catch2 3 (E0 DevKit, MSYS2 UCRT64).

**Spec:** `docs/superpowers/specs/2026-12-21-terrain-import-editing-e2-design.md`. The spec is the authority. The "Plan rulings" section below records where this plan fixes a detail the spec leaves open; every ruling is consistent with the spec.

## Global Constraints

- **Offline only.** Nothing touches the network. Only local files and `127.0.0.1` are used. No new Python or C++ dependency: everything here is numpy, PySide6, or what the viewer already links.
- **Comments everywhere.** Every new or changed function, class and file has a comment or docstring saying what it does and how, not only why. This is a standing user rule.
- **Units:**
  - heights in metres above mean sea level;
  - lat/lon in degrees (WGS84);
  - horizontal distances in metres;
  - headings and bearings in degrees clockwise from true north.
- **Edit grid:**
  - `POSTS_PER_DEG = 10800` (1/3 arc-second posts, `STEP_DEG = 1/10800`);
  - `TILE_POSTS = 540`;
  - post `(ilat, ilon) = (rint(lat × 10800), rint(lon × 10800))`, in tile `(ilat // 540, ilon // 540)`.
- **Height file format** (spec 3.3): raw little-endian float32 rows, north to south (`.flt`), a GDAL EHdr `.hdr` and a WGS84 `.prj`. Void is `-32768`. `ULXMAP`/`ULYMAP` name the centre of the upper-left post.
- **Folders:**
  - `terrain_user/` lives beside the database (`Path(db_path).parent / "terrain_user"`) and holds `terrain.json`, `imports/<id>/` and `baked/`;
  - add `terrain_user/` to `.gitignore`;
  - a check that builds a `MainWindow` passes a temporary `db_path`, so it never touches the user's terrain.
- **Limits:**
  - largest edit 50 km across (`MAX_EXTENT_M = 50000`);
  - smallest top width 15 m;
  - text import at most 5,000,000 points;
  - undo depth 100;
  - mask rebuild starts 1 s after the last change.
- **Defaults:**
  - new edits go to "This scenario";
  - the Terrain Editor dock is closed by default;
  - editing outlines show only while it is open;
  - a point edit's radius is 30 m.
- **Scenario files:** `SCHEMA_VERSION = 5`, with a top-level `terrain_edits` list. Versions 1 to 4 still load, with no edits.
- **Regression:** with no imports and no edits, `MainWindow._get_elevation_grid()` returns the plain `TerrainLibrary` and every result is identical to before E2.
- **Performance targets** (spec section 10). Each one is measured and recorded in PROGRESS_LOG. A missed target is reported with its number, never rounded away.

  | What | Target |
  |---|---|
  | Edit up to 5 km across: mouse release to new ground in 3D | ≤ 0.5 s |
  | The same edit: bake | ≤ 150 ms |
  | Longest GUI stall caused by a change | ≤ 50 ms |
  | Rebuild 64 masks in the background | ≤ 6 s |
  | Detection tick, 64 emitters, 50 edits, 2 imports | within 25% of no layers |
  | Detection tick with no imports or edits | no measurable change |
  | Viewer frame with 2 imports and 50 edits | +1 ms or less |
  | Import one 3601 × 3601 file | ≤ 10 s |

- **Python checks:**
  - plain `python` from the repository root (the `.venv` is broken);
  - `QT_QPA_PLATFORM=offscreen`;
  - plain asserts ending in one `*_OK` line, in the style of `tests/check_mask_builder.py`.
- **Real DTED in checks:** `terrain_data/` is git-ignored, so a worktree has none. Use the main checkout's tiles, found as `check_installer_selfcheck.py` finds them (`git rev-parse --git-common-dir`, then its parent `/terrain_data/dted`).
- **Toolchain (C++):**
  - run `C:/msys64/usr/bin/bash.exe -lc "<script>"` with `MSYSTEM=UCRT64`, `CHERE_INVOKING=1`, `FC3D_BIN_DIR=/c/fc3d-bin-e2`;
  - never prefix anything with `MSYS_NO_PATHCONV=1`;
  - build with `viewer3d/build.sh`;
  - avoid nested double quotes in the `-lc` string;
  - the installed headers under `C:/msys64/ucrt64/include` are the authority for every osgEarth/OSG/GDAL name. If a name here differs, use the header's name, keep the behaviour, and say so in the report.
- **Searching:** never recursive-grep `fgcore/` or the repository root; grep named files only. Orient with `graphify query "<question>"` first.
- **Git:**
  - stage by explicit path;
  - never stage `.claude/settings.json`, `certification.rar`, `graphify-out/`, `.claude/worktrees/` or `fgcore/launcher/flightgear_launcher.py`;
  - never run `git stash`;
  - every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Processes:** stop only processes you started, by PID. Never kill an `fc3d.exe` you did not start.
- **No live screen automation.** Never simulate OS mouse or keyboard input.
- **The worktree has no built viewer.** `check_view3d_embed` and the viewer part of `check_installer_selfcheck` skip there. Any task that changes C++ builds the viewer into `C:/fc3d-bin-e2` and runs the self-test from there. The final task runs those checks against a built viewer.

## Plan rulings (details the spec leaves open)

1. **Message field names.**
   - The `terrain` message lists tiles as `{"file", "ti", "tj"}` (grid indices) instead of bounds. Bounds follow exactly from the indices, which avoids float drift.
   - Viewer → FlightCore messages carry the gesture name in `tool`, exactly as spec 8.1 says: `{"type": "terrain_gesture", "tool": "click"|"line"|"polygon"|"brush", "points": [[lat, lon], ...]}`.
2. **Viewer-vs-Python height test** (spec 11). The raw reading of a baked tile in the viewer must match Python within 0.1 m at 200 posts; that is a Catch2 test on a committed fixture. The height the drawn globe gives (osgEarth's ElevationPool, sampled at the drawn tile resolution) must match within 1.0 m: osgEarth re-samples tiles onto its own grid, so creases at a shape's top edge cannot match closer.
3. **Thin shapes in the horizon table** (spec 4.4).
   - Edited ground closer than 2.5 km is read directly every 7 m along all 720 bearings.
   - Farther out, each edited tile is reduced to blocks no larger than half a bearing cell at the tile's nearest point.
   - A post at range r goes to the first sample at or beyond r, on its nearest bearing.
4. **The straight-line check** reads only the edited posts in the 7 m pass. The base keeps its 0.5 km steps, as spec 2 says.
5. **Fall-off shape.** Brush strokes and point edits use a cosine fall-off: `0.5 × (1 + cos(π d / R))`.
6. **Smoothing** pulls towards a box mean over ±`radius/4` (between 1 and 64 posts).
7. **Brush strength** is metres for raise/lower (> 0 and ≤ 500) and a fraction for smooth/flatten (> 0 and ≤ 1).
8. **Edit bounds:** an edit must stay within |lat| ≤ 80 and |lon| ≤ 179.5. Edits never cross the antimeridian.
9. **New module `fgcore/los/terrain_store.py`** (not named in the spec) holds `terrain.json` loading and saving, so the Qt controller stays small.
10. **New widget file `fgcore/gui/widgets/terrain_editor_panel.py`** holds the dock's contents.
11. **A test-only converter action, `translate`,** turns an EHdr file into another GDAL format (GeoTIFF, Erdas .img, ...), so the import checks can make a small file of every format without Python GDAL.
12. **Baked files of other scenarios** are deleted at start-up, like any unused tile. They are baked again when that scenario is opened.
13. **Spec 4.2's `edit_posts_near(...)` and `path_crosses_edits(...)`** are named `edit_block_maxima`/`edit_heights_m` and `edit_spans` here (Task 1), which is what the prototypes that verified spec 4.4 use.

## File structure

| File | Status | Holds |
|---|---|---|
| `fgcore/los/height_raster.py` | new | `HeightRaster` and `write_height_raster` (the `.flt` format) |
| `fgcore/los/dted.py` | modify | `DtedTile.grid_heights`, `TerrainLibrary.grid_heights` (bilinear grids for the bake) |
| `fgcore/los/elevation_grid.py` | modify | `ElevationGrid.grid_heights` |
| `fgcore/los/layered_terrain.py` | new | the edit grid, `LayeredTerrain` |
| `fgcore/los/terrain_edits.py` | new | edit model, validation, outlines, the bake |
| `fgcore/los/terrain_mask.py` | modify | the edited-ground raise of horizon tables |
| `fgcore/los/engine.py` | modify | the 7 m pass of `check_access_straight_line` |
| `fgcore/los/terrain_store.py` | new | `terrain.json`: imports and "Everywhere" edits |
| `fgcore/los/terrain_text.py` | new | CSV/TSV/XYZ reader |
| `fgcore/los/terrain_import.py` | new | converter jobs, the height reference check, finishing an import |
| `fgcore/gui/terrain_edit_controller.py` | new | `TerrainEditController` |
| `fgcore/gui/terrain_import_dialog.py` | new | the Import Terrain dialog |
| `fgcore/gui/widgets/terrain_editor_panel.py` | new | the Terrain Editor dock contents |
| `fgcore/gui/widgets/terrain_overlay.py` | new | 2D map tools and outlines |
| `fgcore/gui/widgets/map_view.py` | modify | hooks into the overlay |
| `fgcore/gui/main_window.py` | modify | wiring, menu, scenario, masks hold, viewer messages |
| `fgcore/mapping/scenario.py` | modify | version 5, `terrain_edits` |
| `fgcore/view3d/scene_feed.py` | modify | `build_terrain`, `build_terrain_ui`, `validate_terrain_message` |
| `fgcore/view3d/controller.py` | modify | sends `terrain`/`terrain_ui`, routes the four new viewer messages |
| `viewer3d/src/terrain_tiles.{h,cpp}` | new (fc3dcore) | reads `.flt`/`.hdr` and samples it |
| `viewer3d/src/terrain_layer.{h,cpp}` | new (fc3d) | the custom osgEarth edit layer, import layers |
| `viewer3d/src/terrain_job.{h,cpp}` | new (fc3dcore) | `--terrain-job`: inspect, convert, grid, translate |
| `viewer3d/src/terrain_edit.{h,cpp}` | new (fc3d) | 3D tools and outlines |
| `viewer3d/src/messages.{h,cpp}` | modify | the new messages |
| `viewer3d/src/app.{h,cpp}`, `main.cpp`, `earth.{h,cpp}`, `selftest.cpp`, `CMakeLists.txt` | modify | wiring, flag, tests |
| `tests/make_e2_fixture.py` | new | writes `tests/data/e2_tile_fixture.*` |
| `tests/check_layered_terrain.py`, `check_terrain_edits.py`, `check_terrain_edit_los.py`, `check_terrain_import.py`, `check_terrain_editor_ui.py`, `check_e2_timing.py` | new | the checks of spec 11 |
| `viewer3d/tests/test_terrain_tiles.cpp`, `test_terrain_job.cpp` | new | Catch2 |

---

## Task order

| # | Task | Spec | Risk checked |
|---|---|---|---|
| 1 | Python terrain layers | 3.1, 3.3, 4.1, 4.2 | |
| 2 | Edit model, validation and the bake | 4.3 | |
| 3 | Line of sight over edited ground | 4.4 | |
| 4 | Viewer elevation layers and the `terrain` message | 8.1, 8.2 | 13.1, 13.2, 13.3 |
| 5 | The converter, `fc3d --terrain-job` | 5.1 | 13.4 |
| 6 | Terrain store, controller and MainWindow wiring | 6, 7.3, 9 | |
| 7 | Import: text reader, import logic, dialog, menu | 5.2–5.4 | |
| 8 | Terrain Editor panel | 7.1 | |
| 9 | 2D map tools and outlines | 7.2 | |
| 10 | 3D tools and outlines | 7.2, 8.1 | |
| 11 | Timing, regression and installer checks | 10, 11 | |
| 12 | Documents | 12 | |

Tasks 1–3 and 6–9 need no C++ build. Tasks 4, 5, 10 and 11 build the viewer into `C:/fc3d-bin-e2`.

---

### Task 1: Python terrain layers

The `.flt` height file format, bilinear grid reads of the base, and `LayeredTerrain`, which stacks the base, the imports and the edit tiles behind `TerrainLibrary`'s interface. Nothing uses `LayeredTerrain` yet, so FlightCore's behaviour does not change in this task.

**Files:**
- Create: `fgcore/los/height_raster.py`
- Create: `fgcore/los/layered_terrain.py`
- Modify: `fgcore/los/dted.py` (add `DtedTile.grid_heights`, `TerrainLibrary.grid_heights`)
- Modify: `fgcore/los/elevation_grid.py` (add `ElevationGrid.grid_heights`)
- Modify: `.gitignore` (add `terrain_user/`)
- Test: `tests/check_layered_terrain.py`

**Interfaces:**
- Consumes: `TerrainLibrary` (`fgcore/los/dted.py`), `ElevationGrid` (`fgcore/los/elevation_grid.py`). `DtedTile` has `origin_lat`, `origin_lon`, `lat_step`, `lon_step`, `rows`, `cols`, `max_lat`, `max_lon`, `_open()` (memmap `[col, 4 + row]`, rows south to north). `TerrainLibrary` has `_tiles` (keyed by `(floor lat, floor lon)`) and `_grids`.
- Produces:
  - `height_raster.VOID = -32768.0`, `WGS84_PRJ`, `read_header(hdr_path) -> dict`, `write_height_raster(path, heights, west, north, step) -> None` (NaN is written as VOID);
  - `HeightRaster(path)` with `path`, `rows`, `cols`, `west`, `north`, `east`, `south`, `lon_step`, `lat_step`, `close()`, `post_spacing_m()`, `covers_many(lats, lons)`, `heights_m(lats, lons)` (nearest post; NaN outside or void), `grid_heights(lats_1d, lons_1d)` (bilinear, `[len(lats), len(lons)]`);
  - `DtedTile.grid_heights(lats_1d, lons_1d)`, `ElevationGrid.grid_heights(lats_1d, lons_1d)`, `TerrainLibrary.grid_heights(lats_1d, lons_1d)` (0 m where nothing covers);
  - `layered_terrain.POSTS_PER_DEG = 10800`, `STEP_DEG`, `TILE_POSTS = 540`, `STEP_M`, `tile_key(lat, lon) -> (ti, tj)`, `tile_axes(key) -> (lats north to south, lons west to east)`, `tile_bounds(key) -> (west, south, east, north)`;
  - `LayeredTerrain(base, imports, edit_tiles)`:
    - `imports`: a list of lists of `HeightRaster`, top first;
    - `edit_tiles`: a dict mapping tile key to `HeightRaster`;
    - members: `base`, `imports`, `edit_tiles`, `tiles`, `skipped`, `close()`, `heights_m`, `has_coverage`, `height_m`, `post_spacing_m`, `fingerprint_items()`, `below_edits_grid(lats_1d, lons_1d)`, `edit_heights_m(lats, lons)`, `edit_spans(lat1, lon1, lat2, lon2) -> [(t0, t1)]`, `edit_block_maxima(key, block) -> (lats, lons, heights)`.

- [ ] **Step 1: Write the check.** Create `tests/check_layered_terrain.py`:

```python
"""Checks the E2 terrain layers (spec 4.1, 4.2, 11): the .flt/.hdr round trip and HeightRaster's nearest and
bilinear reads; TerrainLibrary.grid_heights against height_m at DTED posts; LayeredTerrain's layer order
(edits over imports over the base, the top import winning), voids falling through, scalar and vectorised
reads agreeing, post_spacing_m naming the supplying layer, fingerprint_items carrying the import order; and,
with no layer on, MainWindow._get_elevation_grid returning the plain TerrainLibrary. Prints
LAYERED_TERRAIN_OK."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from fgcore.los.dted import TerrainLibrary
from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import STEP_M, LayeredTerrain, tile_axes, tile_key


def main_checkout_dted() -> Path:
    """terrain_data/dted of the main checkout (a worktree has none: the folder is git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def check_raster(tmp: Path) -> None:
    """write/read round trip, bounds, nearest reads with a void, bilinear reads, the void rule."""
    h = np.arange(12, dtype=float).reshape(3, 4)
    h[1, 1] = np.nan
    write_height_raster(tmp / "a.flt", h, 77.0, 13.0, 0.01)
    assert (tmp / "a.hdr").is_file() and (tmp / "a.prj").is_file()
    r = HeightRaster(tmp / "a.flt")
    assert (r.rows, r.cols) == (3, 4) and abs(r.east - 77.03) < 1e-12 and abs(r.south - 12.98) < 1e-12
    assert r.heights_m(np.array([13.0]), np.array([77.0]))[0] == 0.0
    assert np.isnan(r.heights_m(np.array([12.99]), np.array([77.01]))[0]), "a void reads NaN"
    assert np.isnan(r.heights_m(np.array([13.1]), np.array([77.0]))[0]), "outside reads NaN"
    # Half a step past the outer post is still covered, so abutting files leave no gap.
    assert r.heights_m(np.array([13.0049]), np.array([76.9951]))[0] == 0.0
    g = r.grid_heights(np.array([13.0, 12.995]), np.array([77.005, 77.025]))
    assert abs(g[0, 0] - 0.5) < 1e-9 and abs(g[0, 1] - 2.5) < 1e-9, g
    # (12.995, 77.005) sits between posts 0,1 (rows 0..1, cols 0..1) and post (1, 1) is void: nearest is used.
    assert g[1, 0] == 4.0, g
    bad = tmp / "b.flt"
    bad.write_bytes(b"\0" * 10)
    (tmp / "b.hdr").write_text((tmp / "a.hdr").read_text())
    try:
        HeightRaster(bad)
        raise AssertionError("a file of the wrong size opened")
    except ValueError:
        pass


def check_library_grid(base: TerrainLibrary) -> None:
    """grid_heights equals height_m exactly at DTED posts (1 arc-second here) and stays between them."""
    lats = 13.0 + np.arange(0, 60) / 3600.0
    lons = 77.5 + np.arange(0, 60) / 3600.0
    g = base.grid_heights(lats, lons)
    exact = np.array([[base.height_m(a, o) for o in lons] for a in lats])
    assert np.allclose(g, exact, atol=1e-6), np.abs(g - exact).max()
    mid = base.grid_heights(lats[:-1] + 0.5 / 3600, lons[:-1] + 0.5 / 3600)
    lo = np.minimum.reduce([exact[:-1, :-1], exact[1:, :-1], exact[:-1, 1:], exact[1:, 1:]])
    hi = np.maximum.reduce([exact[:-1, :-1], exact[1:, :-1], exact[:-1, 1:], exact[1:, 1:]])
    assert np.all(mid >= lo - 1e-9) and np.all(mid <= hi + 1e-9)
    # Outside every DTED tile and grid: 0 m, as height_m.
    assert np.all(base.grid_heights(np.array([40.0]), np.array([10.0])) == 0.0)


def check_layers(base: TerrainLibrary, tmp: Path) -> None:
    """Layer order, voids falling through, scalar = vectorised, post spacing, fingerprint order."""
    # Two imports over 13.00..13.01 N, 77.50..77.51 E: the top one is 1000 m with a void square, the
    # lower one 2000 m everywhere.
    top = np.full((11, 11), 1000.0)
    top[4:7, 4:7] = np.nan
    write_height_raster(tmp / "top.flt", top, 77.50, 13.01, 0.001)
    write_height_raster(tmp / "low.flt", np.full((11, 11), 2000.0), 77.50, 13.01, 0.001)
    imports = [[HeightRaster(tmp / "top.flt")], [HeightRaster(tmp / "low.flt")]]
    # One edit tile with a single written post of 5000 m at 13.002, 77.502.
    key = tile_key(13.002, 77.502)
    lats, lons = tile_axes(key)
    tile = np.full((540, 540), np.nan)
    r, c = int(np.argmin(abs(lats - 13.002))), int(np.argmin(abs(lons - 77.502)))
    tile[r, c] = 5000.0
    write_height_raster(tmp / "edit.flt", tile, lons[0], lats[0], 1 / 10800)
    layered = LayeredTerrain(base, imports, {key: HeightRaster(tmp / "edit.flt")})
    q_lat = np.array([lats[r], 13.005, 13.008, 13.2])
    q_lon = np.array([lons[c], 77.505, 77.508, 77.2])
    got = layered.heights_m(q_lat, q_lon)
    assert got[0] == 5000.0, "the edit wins"
    assert got[1] == 2000.0, "the top import's void falls through to the import below"
    assert got[2] == 1000.0, "the top import wins over the lower one"
    assert got[3] == base.height_m(13.2, 77.2), "outside every layer: the base"
    for i in range(4):
        assert layered.height_m(float(q_lat[i]), float(q_lon[i])) == got[i], i
    assert layered.has_coverage(13.005, 77.505) and layered.has_coverage(13.2, 77.2) == base.has_coverage(13.2, 77.2)
    assert layered.post_spacing_m(float(lats[r]), float(lons[c])) == STEP_M
    assert abs(layered.post_spacing_m(13.008, 77.508) - 0.001 * 111_320) < 1e-6
    assert layered.post_spacing_m(13.2, 77.2) == base.post_spacing_m(13.2, 77.2)
    items = layered.fingerprint_items()
    assert items[: len(base.fingerprint_items())] == base.fingerprint_items()
    assert [i[0].split(":")[1] for i in items if i[0].startswith("import:")] == ["0", "1"]
    assert items[-1][0] == "edit:edit.flt"
    swapped = LayeredTerrain(base, imports[::-1], {})
    assert swapped.heights_m(np.array([13.008]), np.array([77.508]))[0] == 2000.0
    assert swapped.fingerprint_items() != LayeredTerrain(base, imports, {}).fingerprint_items()
    # No layer at all: heights equal the base everywhere, bit for bit.
    plain = LayeredTerrain(base, [], {})
    rng = np.random.default_rng(1)
    pl, po = rng.uniform(11.5, 14.5, 5000), rng.uniform(75.5, 78.5, 5000)
    assert np.array_equal(plain.heights_m(pl, po), base.heights_m(pl, po))
    # edit_spans: a path along 13.002 N across the tile crosses it once.
    spans = layered.edit_spans(lats[r], 77.0, lats[r], 78.0)
    assert len(spans) == 1 and 0.0 < spans[0][0] < spans[0][1] < 1.0, spans
    assert layered.edit_spans(14.0, 77.0, 14.0, 78.0) == []
    bl, bo, bh = layered.edit_block_maxima(key, 10)
    assert list(bh) == [5000.0] and bl[0] == lats[r] and bo[0] == lons[c]


def check_main_window_plain() -> None:
    """With no imports and no edits, MainWindow hands out the plain TerrainLibrary (E2 spec 4.2)."""
    from PySide6.QtWidgets import QApplication

    import fgcore.gui.main_window as mw
    QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        main = mw.MainWindow(db_path=str(Path(tmp) / "plain.sqlite3"))
        try:
            grid = main._get_elevation_grid()
            assert type(grid) is TerrainLibrary, type(grid)
        finally:
            main._view3d.shutdown()
            main._mask_builder.shutdown()


if __name__ == "__main__":
    dted = main_checkout_dted()
    assert dted.is_dir(), f"expected the real DTED folder at {dted}"
    base = TerrainLibrary([dted])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        check_raster(tmp)
        check_library_grid(base)
        check_layers(base, tmp)
    if "--no-gui" not in sys.argv:
        check_main_window_plain()
    print("LAYERED_TERRAIN_OK")
```

- [ ] **Step 2: Run it; it fails.**
Run: `python tests/check_layered_terrain.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.height_raster'`.

- [ ] **Step 3: Create `fgcore/los/height_raster.py`:**

```python
"""One height file in E2's on-disk format (spec 3.3): raw little-endian float32 rows, north to south
(`.flt`), described by a GDAL EHdr text header (`.hdr`) and a WGS84 `.prj` beside it. -32768 marks a void;
heights are metres above mean sea level. Imports and baked edit tiles both use it, so Python, GDAL and the
3D viewer all read the same files.

Post convention: post (row, col) sits at lon = west + col * step, lat = north - row * step, the centre of
GDAL's pixel (row, col) (EHdr's ULXMAP/ULYMAP name the centre of the upper-left pixel). A point is covered
when it lies within half a step of the outer posts, so files that abut leave no gap between them.

HeightRaster opens a file with numpy.memmap, so a large import costs memory only for the pages it reads.
heights_m answers by nearest post (as DTED does); grid_heights answers bilinearly on a lat/lon grid (the
bake uses it so 30 m data leaves no stair steps in a 10 m tile). Voids and points outside the file are NaN."""

import os
from pathlib import Path

import numpy as np

VOID = -32768.0
# The .prj GDAL writes for EPSG:4326 (ESRI WKT), written beside every height file.
WGS84_PRJ = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
             'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')


def read_header(hdr_path) -> dict:
    """The keys of an EHdr .hdr file, upper-cased, values as text. Raises ValueError when NROWS, NCOLS,
    ULXMAP, ULYMAP, XDIM or YDIM is missing, or the pixel type is not 32-bit little-endian float."""
    keys = {}
    for line in Path(hdr_path).read_text(encoding="ascii", errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            keys[parts[0].upper()] = parts[1]
    missing = [k for k in ("NROWS", "NCOLS", "ULXMAP", "ULYMAP", "XDIM", "YDIM") if k not in keys]
    if missing:
        raise ValueError(f"{hdr_path}: header lacks {', '.join(missing)}")
    if keys.get("PIXELTYPE", "FLOAT").upper() != "FLOAT" or keys.get("NBITS", "32") != "32":
        raise ValueError(f"{hdr_path}: not 32-bit float heights")
    if keys.get("BYTEORDER", "I").upper() not in ("I", "LSBFIRST"):
        raise ValueError(f"{hdr_path}: not little-endian")
    return keys


def write_height_raster(path, heights: np.ndarray, west: float, north: float, step: float) -> None:
    """Writes heights (rows north to south, NaN = void) as path (.flt) with its .hdr and .prj. west/north:
    the lon/lat of post (0, 0); step: the post spacing in degrees (both axes). Each file goes through a
    temporary name and os.replace, so a reader never sees half a file; the .flt is renamed last."""
    path = Path(path)
    rows, cols = heights.shape
    data = np.where(np.isfinite(heights), heights, VOID).astype("<f4")
    hdr = (f"BYTEORDER I\nLAYOUT BIL\nNROWS {rows}\nNCOLS {cols}\nNBANDS 1\nNBITS 32\nPIXELTYPE FLOAT\n"
           f"BANDROWBYTES {cols * 4}\nTOTALROWBYTES {cols * 4}\nULXMAP {float(west)!r}\nULYMAP {float(north)!r}\n"
           f"XDIM {float(step)!r}\nYDIM {float(step)!r}\nNODATA {VOID:g}\n")
    for target, write in ((path.with_suffix(".hdr"), lambda p: p.write_text(hdr, encoding="ascii")),
                          (path.with_suffix(".prj"), lambda p: p.write_text(WGS84_PRJ, encoding="ascii")),
                          (path, lambda p: data.tofile(p))):
        tmp = target.with_name(target.name + f".{os.getpid()}.tmp")
        write(tmp)
        os.replace(tmp, target)


class HeightRaster:
    """One .flt/.hdr pair. Bounds (west, east, south, north) are the outer posts' positions; covered
    bounds reach half a step further (see the module docstring)."""

    def __init__(self, path):
        self.path = Path(path)
        keys = read_header(self.path.with_suffix(".hdr"))
        self.rows, self.cols = int(keys["NROWS"]), int(keys["NCOLS"])
        self.west, self.north = float(keys["ULXMAP"]), float(keys["ULYMAP"])
        self.lon_step, self.lat_step = float(keys["XDIM"]), float(keys["YDIM"])
        self.nodata = float(keys.get("NODATA", VOID))
        self.east = self.west + (self.cols - 1) * self.lon_step
        self.south = self.north - (self.rows - 1) * self.lat_step
        expected = self.rows * self.cols * 4
        size = self.path.stat().st_size
        if size != expected:
            raise ValueError(f"{self.path}: {size} bytes, expected {expected}")
        self._data: np.memmap | None = None

    def _open(self) -> np.memmap:
        """The (rows, cols) float32 memory map, opened on first read."""
        if self._data is None:
            self._data = np.memmap(self.path, dtype="<f4", mode="r", shape=(self.rows, self.cols))
        return self._data

    def close(self) -> None:
        """Drops the memory map (Windows refuses to delete a mapped file); the next read reopens it."""
        self._data = None

    @property
    def post_spacing_m(self) -> float:
        """The coarser post spacing in metres (degrees x 111,320 m), as DtedTile reports it."""
        return max(self.lon_step, self.lat_step) * 111_320.0

    def covers_many(self, lats, lons) -> np.ndarray:
        """True where a point lies within half a step of the outer posts."""
        hx, hy = self.lon_step / 2, self.lat_step / 2
        return ((lons >= self.west - hx) & (lons < self.east + hx)
                & (lats > self.south - hy) & (lats <= self.north + hy))

    def _clean(self, values: np.ndarray) -> np.ndarray:
        """float64 copy with the void value (and any non-finite value) as NaN."""
        out = values.astype(np.float64)
        out[(out == self.nodata) | ~np.isfinite(out)] = np.nan
        return out

    def heights_m(self, lats, lons) -> np.ndarray:
        """Nearest-post heights in metres (NaN for voids and for points not covered)."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        out = np.full(lats.shape, np.nan)
        inside = self.covers_many(lats, lons)
        if inside.any():
            rows = np.clip(np.rint((self.north - lats[inside]) / self.lat_step), 0, self.rows - 1).astype(np.intp)
            cols = np.clip(np.rint((lons[inside] - self.west) / self.lon_step), 0, self.cols - 1).astype(np.intp)
            out[inside] = self._clean(self._open()[rows, cols])
        return out

    def grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
        """Bilinear heights on the grid lats_1d x lons_1d (a [len(lats), len(lons)] array, NaN where not
        covered). Reads one contiguous block of posts. Where a corner post is void, the nearest post's value
        is used instead (NaN if that is void too), so a void never bleeds into its neighbours."""
        lats_1d = np.asarray(lats_1d, dtype=np.float64)
        lons_1d = np.asarray(lons_1d, dtype=np.float64)
        out = np.full((lats_1d.size, lons_1d.size), np.nan)
        hx, hy = self.lon_step / 2, self.lat_step / 2
        in_r = (lats_1d > self.south - hy) & (lats_1d <= self.north + hy)
        in_c = (lons_1d >= self.west - hx) & (lons_1d < self.east + hx)
        if not in_r.any() or not in_c.any():
            return out
        fr = np.clip((self.north - lats_1d[in_r]) / self.lat_step, 0, self.rows - 1)
        fc = np.clip((lons_1d[in_c] - self.west) / self.lon_step, 0, self.cols - 1)
        r0 = np.floor(fr).astype(np.intp)
        c0 = np.floor(fc).astype(np.intp)
        r1 = np.minimum(r0 + 1, self.rows - 1)
        c1 = np.minimum(c0 + 1, self.cols - 1)
        rlo, rhi, clo, chi = int(r0.min()), int(r1.max()), int(c0.min()), int(c1.max())
        block = self._clean(np.asarray(self._open()[rlo:rhi + 1, clo:chi + 1]))
        r0, r1, c0, c1 = r0 - rlo, r1 - rlo, c0 - clo, c1 - clo
        tr = (fr - np.floor(fr))[:, None]
        tc = (fc - np.floor(fc))[None, :]
        # A corner with zero weight must not spoil the sum even when it is void (NaN x 0 is NaN).
        value = np.zeros((r0.size, c0.size))
        bad = np.zeros(value.shape, dtype=bool)
        for rows, cols, weight in ((r0, c0, (1 - tr) * (1 - tc)), (r0, c1, (1 - tr) * tc),
                                   (r1, c0, tr * (1 - tc)), (r1, c1, tr * tc)):
            corner = block[np.ix_(rows, cols)]
            void = np.isnan(corner)
            value += np.where(void, 0.0, corner) * weight
            bad |= void & (weight > 0)
        if bad.any():
            nr = np.where(tr >= 0.5, r1[:, None], r0[:, None])
            nc = np.where(tc >= 0.5, c1[None, :], c0[None, :])
            nearest = block[np.broadcast_to(nr, value.shape), np.broadcast_to(nc, value.shape)]
            value[bad] = nearest[bad]
        out[np.ix_(in_r, in_c)] = value
        return out
```

- [ ] **Step 4: Add the three `grid_heights` methods.** Add each function below to its class, named `grid_heights`, at the end of the class:
  - `dted_tile_grid_heights` goes in `DtedTile`;
  - `elevation_grid_grid_heights` goes in `ElevationGrid`;
  - `library_grid_heights` goes in `TerrainLibrary`.

  Keep each docstring. Leave out this prototype's imports and its three closing assignment lines. Add `import numpy as np` to a file only if the file lacks it.

```python
# Methods added to fgcore/los/dted.py and fgcore/los/elevation_grid.py in Task 2 (prototyped here by
# patching them onto the classes).
import math

import numpy as np

from fgcore.los.dted import DtedTile, TerrainLibrary
from fgcore.los.elevation_grid import ElevationGrid


# --- DtedTile.grid_heights ---------------------------------------------------------------------
def dted_tile_grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
    """Bilinear heights on the grid lats_1d x lons_1d, every point already inside this tile: reads one
    contiguous block of the memory map (columns are longitudes, posts within a column run south to north),
    decodes sign and voids as height_m does (a void reads 0 m), then blends the four posts around each point.
    Returns a [len(lats), len(lons)] array."""
    fr = np.clip((np.asarray(lats_1d, dtype=np.float64) - self.origin_lat) / self.lat_step, 0, self.rows - 1)
    fc = np.clip((np.asarray(lons_1d, dtype=np.float64) - self.origin_lon) / self.lon_step, 0, self.cols - 1)
    r0 = np.floor(fr).astype(np.intp)
    c0 = np.floor(fc).astype(np.intp)
    r1 = np.minimum(r0 + 1, self.rows - 1)
    c1 = np.minimum(c0 + 1, self.cols - 1)
    rlo, rhi, clo, chi = int(r0.min()), int(r1.max()), int(c0.min()), int(c1.max())
    raw = np.asarray(self._open()[clo:chi + 1, 4 + rlo:4 + rhi + 1]).astype(np.int32)  # [col, row]
    value = np.where(raw & 0x8000, -(raw & 0x7FFF), raw)
    block = np.where(value == -32767, 0.0, value).astype(np.float64).T  # [row (south to north), col]
    r0, r1, c0, c1 = r0 - rlo, r1 - rlo, c0 - clo, c1 - clo
    # Separable bilinear: blend the two rows around each latitude, then the two columns around each
    # longitude (the same result as blending four corners, at a fraction of the cost).
    tr = (fr - np.floor(fr))[:, None]
    tc = (fc - np.floor(fc))[None, :]
    rows = block[r0] * (1 - tr) + block[r1] * tr
    return rows[:, c0] * (1 - tc) + rows[:, c1] * tc


# --- ElevationGrid.grid_heights ----------------------------------------------------------------
def elevation_grid_grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
    """Heights on the grid lats_1d x lons_1d by heights_m (nearest pixel): the bundled grid is a small
    validation patch, so bilinear blending is not worth its code here."""
    lon_g, lat_g = np.meshgrid(np.asarray(lons_1d, dtype=np.float64), np.asarray(lats_1d, dtype=np.float64))
    return self.heights_m(lat_g, lon_g)


# --- TerrainLibrary.grid_heights ---------------------------------------------------------------
def library_grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
    """Heights on the grid lats_1d x lons_1d with height_m's rule (the DTED tile of each whole-degree
    cell, bilinear; else the first grid that covers the point; else 0 m). Returns [len(lats), len(lons)]."""
    lats_1d = np.asarray(lats_1d, dtype=np.float64)
    lons_1d = np.asarray(lons_1d, dtype=np.float64)
    out = np.zeros((lats_1d.size, lons_1d.size))
    done = np.zeros(out.shape, dtype=bool)
    cell_lat = np.floor(lats_1d).astype(np.int64)
    cell_lon = np.floor(lons_1d).astype(np.int64)
    for cl in np.unique(cell_lat):
        rows = np.flatnonzero(cell_lat == cl)
        for cn in np.unique(cell_lon):
            cols = np.flatnonzero(cell_lon == cn)
            tile = self._tiles.get((int(cl), int(cn)))
            if tile is None:
                continue
            r_in = rows[(lats_1d[rows] >= tile.origin_lat) & (lats_1d[rows] <= tile.max_lat)]
            c_in = cols[(lons_1d[cols] >= tile.origin_lon) & (lons_1d[cols] <= tile.max_lon)]
            if r_in.size and c_in.size:
                out[np.ix_(r_in, c_in)] = tile.grid_heights(lats_1d[r_in], lons_1d[c_in])
                done[np.ix_(r_in, c_in)] = True
    if not done.all():
        lon_g, lat_g = np.meshgrid(lons_1d, lats_1d)
        for grid in self._grids:
            todo = ~done & grid.covers_many(lat_g, lon_g)
            if todo.any():
                out[todo] = grid.heights_m(lat_g[todo], lon_g[todo])
                done |= todo
    return out


DtedTile.grid_heights = dted_tile_grid_heights
ElevationGrid.grid_heights = elevation_grid_grid_heights
TerrainLibrary.grid_heights = library_grid_heights
```

- [ ] **Step 5: Create `fgcore/los/layered_terrain.py`:**

```python
"""The terrain every line-of-sight check reads once the user has imports or edits (E2 spec 4.2): layers,
bottom to top, the base (a TerrainLibrary: DTED, then the bundled grid, else 0 m), the enabled imports in
list order (top of the list wins), then the baked edit tiles. At any point the highest layer with a real
height wins; a void (NaN) falls through to the layer below.

LayeredTerrain has TerrainLibrary's methods (has_coverage, height_m, heights_m, post_spacing_m,
fingerprint_items, tiles, skipped, close), so nothing that uses terrain needs to know which one it has.
MainWindow hands out the plain TerrainLibrary when nothing is on, so today's code path stays unchanged.

The edit grid: baked posts lie on one fixed worldwide grid of 1/3 arc-second (POSTS_PER_DEG per degree).
A tile is TILE_POSTS x TILE_POSTS posts. Post (ilat, ilon) = (rint(lat x 10800), rint(lon x 10800));
its tile is (ilat // 540, ilon // 540). Tiles never share a post, so a lookup needs no seam rule.

Two extras serve E2 spec 4.4 (thin shapes far away): edit_spans (where a straight path crosses edited
tiles, for 7 m sampling) and edit_block_maxima (each edited tile reduced to blocks, keeping each block's
highest post, for raising a horizon table)."""

import math

import numpy as np

POSTS_PER_DEG = 10800
STEP_DEG = 1.0 / POSTS_PER_DEG
TILE_POSTS = 540
STEP_M = STEP_DEG * 111_320.0  # the post spacing post_spacing_m reports on edited ground (about 10.3 m)


def tile_key(lat: float, lon: float) -> tuple[int, int]:
    """The (lat index, lon index) of the edit tile holding the post nearest lat/lon."""
    return (int(round(lat * POSTS_PER_DEG)) // TILE_POSTS, int(round(lon * POSTS_PER_DEG)) // TILE_POSTS)


def tile_axes(key: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """(lats north to south, lons west to east) of a tile's 540 rows and 540 columns of posts."""
    ti, tj = key
    lats = (ti * TILE_POSTS + TILE_POSTS - 1 - np.arange(TILE_POSTS)) / POSTS_PER_DEG
    lons = (tj * TILE_POSTS + np.arange(TILE_POSTS)) / POSTS_PER_DEG
    return lats, lons


def tile_bounds(key: tuple[int, int]) -> tuple[float, float, float, float]:
    """(west, south, east, north) of a tile's covered area: its outer posts plus half a step."""
    lats, lons = tile_axes(key)
    h = STEP_DEG / 2
    return lons[0] - h, lats[-1] - h, lons[-1] + h, lats[0] + h


class LayeredTerrain:
    """See the module docstring. base: a TerrainLibrary. imports: one list of HeightRaster per enabled
    import, top of the list first. edit_tiles: tile key -> HeightRaster of a baked tile."""

    def __init__(self, base, imports: list, edit_tiles: dict):
        self.base = base
        self.imports = [list(files) for files in imports]
        self.edit_tiles = dict(edit_tiles)
        self._import_bounds = [self._union_bounds(files) for files in self.imports]
        self._edit_bounds = self._union_bounds([_BoundsOf(k) for k in self.edit_tiles]) if self.edit_tiles else None
        self._fingerprint = None
        self._blocks: dict = {}  # (tile key, block size) -> (lats, lons, heights) of block maxima

    @staticmethod
    def _union_bounds(rasters) -> tuple[float, float, float, float] | None:
        """(west, south, east, north) around every raster's covered area, or None for none."""
        if not rasters:
            return None
        return (min(r.west - r.lon_step / 2 for r in rasters), min(r.south - r.lat_step / 2 for r in rasters),
                max(r.east + r.lon_step / 2 for r in rasters), max(r.north + r.lat_step / 2 for r in rasters))

    # --- TerrainLibrary's interface ----------------------------------------------------------------

    @property
    def tiles(self):
        """The base's DTED tiles (Terrain Status lists them)."""
        return self.base.tiles

    @property
    def skipped(self):
        """The base's unreadable DTED files."""
        return self.base.skipped

    def close(self) -> None:
        """Releases every memory map: the base's, the imports' and the edit tiles'. Only
        MainWindow._reload_terrain calls it, before replacing DTED files."""
        self.base.close()
        for files in self.imports:
            for raster in files:
                raster.close()
        for raster in self.edit_tiles.values():
            raster.close()

    def heights_m(self, lats, lons) -> np.ndarray:
        """Vectorised heights: edit tiles first, then each import top-first, each asked only for points
        still without a height; the base (which answers 0 m where it has nothing) fills the rest."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        flat_lat, flat_lon = lats.ravel(), lons.ravel()
        out = self.edit_heights_m(flat_lat, flat_lon) if self.edit_tiles else np.full(flat_lat.size, np.nan)
        for files, bounds in zip(self.imports, self._import_bounds):
            todo = np.flatnonzero(np.isnan(out) & _inside(bounds, flat_lat, flat_lon))
            for raster in files:
                if not todo.size:
                    break
                got = raster.heights_m(flat_lat[todo], flat_lon[todo])
                ok = ~np.isnan(got)
                out[todo[ok]] = got[ok]
                todo = todo[~ok]
        todo = np.flatnonzero(np.isnan(out))
        if todo.size:
            out[todo] = self.base.heights_m(flat_lat[todo], flat_lon[todo])
        return out.reshape(lats.shape)

    def _top_height(self, lat: float, lon: float) -> tuple[float, float | None]:
        """(height, post spacing in metres) from the highest import or edit layer with a real height at
        lat/lon, or (NaN, None) when only the base has one."""
        if self.edit_tiles:
            raster = self.edit_tiles.get(tile_key(lat, lon))
            if raster is not None:
                h = float(raster.heights_m(np.array([lat]), np.array([lon]))[0])
                if not math.isnan(h):
                    return h, STEP_M
        for files, bounds in zip(self.imports, self._import_bounds):
            if not _inside(bounds, lat, lon):
                continue
            for raster in files:
                h = float(raster.heights_m(np.array([lat]), np.array([lon]))[0])
                if not math.isnan(h):
                    return h, raster.post_spacing_m
        return math.nan, None

    def has_coverage(self, lat: float, lon: float) -> bool:
        """True where an import or an edit has a real height, else the base's answer."""
        return not math.isnan(self._top_height(lat, lon)[0]) or self.base.has_coverage(lat, lon)

    def height_m(self, lat: float, lon: float) -> float:
        """The top layer's height at lat/lon (the base's, 0 m where it has nothing)."""
        h = self._top_height(lat, lon)[0]
        return self.base.height_m(lat, lon) if math.isnan(h) else h

    def post_spacing_m(self, lat: float, lon: float) -> float | None:
        """The post spacing of the layer that supplies the height at lat/lon."""
        h, spacing = self._top_height(lat, lon)
        return self.base.post_spacing_m(lat, lon) if math.isnan(h) else spacing

    def fingerprint_items(self) -> list[tuple[str, int, int]]:
        """The base's items, then each import file's (path, size, mtime) tagged with its place in the list
        (order decides which layer wins), then each edit tile's name. Tile names are hashes of their content,
        so an undo gives back the same items and the mask cache finds the old tables."""
        if self._fingerprint is None:
            items = list(self.base.fingerprint_items())
            for i, files in enumerate(self.imports):
                for raster in files:
                    try:
                        st = raster.path.stat()
                        items.append((f"import:{i}:{raster.path}", st.st_size, st.st_mtime_ns))
                    except OSError:
                        items.append((f"import:{i}:{raster.path}", -1, -1))
            items += sorted((f"edit:{r.path.name}", 0, 0) for r in self.edit_tiles.values())
            self._fingerprint = items
        return self._fingerprint

    # --- below the edits (what the bake starts from) ------------------------------------------------

    def below_edits_grid(self, lats_1d, lons_1d) -> np.ndarray:
        """Bilinear heights on a lat/lon grid from the base and the imports only (no edit tiles): what a
        bake starts from (E2 spec 4.3, step 1). The base's grid_heights answers 0 m where it has nothing."""
        out = self.base.grid_heights(lats_1d, lons_1d)
        for files in reversed(self.imports):  # bottom import first, so the top one is written last and wins
            for raster in files:
                got = raster.grid_heights(lats_1d, lons_1d)
                ok = ~np.isnan(got)
                out[ok] = got[ok]
        return out

    # --- edited ground (E2 spec 4.4) ---------------------------------------------------------------

    def edit_heights_m(self, lats, lons) -> np.ndarray:
        """Heights from the edit tiles only, NaN wherever no edit wrote a post."""
        lats = np.asarray(lats, dtype=np.float64).ravel()
        lons = np.asarray(lons, dtype=np.float64).ravel()
        out = np.full(lats.size, np.nan)
        if not self.edit_tiles:
            return out
        near = np.flatnonzero(_inside(self._edit_bounds, lats, lons))
        if not near.size:
            return out
        ti = np.rint(lats[near] * POSTS_PER_DEG).astype(np.int64) // TILE_POSTS
        tj = np.rint(lons[near] * POSTS_PER_DEG).astype(np.int64) // TILE_POSTS
        keys = ti * 100_000 + tj
        order = np.argsort(keys, kind="stable")
        sorted_keys = keys[order]
        starts = np.flatnonzero(np.r_[True, sorted_keys[1:] != sorted_keys[:-1]])
        for start, end in zip(starts, np.r_[starts[1:], sorted_keys.size]):
            idx = near[order[start:end]]
            raster = self.edit_tiles.get((int(ti[order[start]]), int(tj[order[start]])))
            if raster is not None:
                out[idx] = raster.heights_m(lats[idx], lons[idx])
        return out

    def edit_spans(self, lat1: float, lon1: float, lat2: float, lon2: float) -> list[tuple[float, float]]:
        """The parts (t0, t1), 0 <= t0 < t1 <= 1, of the straight lat/lon segment from point 1 to point 2
        that lie inside edited tiles, merged where they touch. One vectorised slab clip over every tile."""
        if not self.edit_tiles:
            return []
        b = np.array([tile_bounds(k) for k in self.edit_tiles])  # west, south, east, north
        d_lon, d_lat = lon2 - lon1, lat2 - lat1
        t0 = np.zeros(len(b))
        t1 = np.ones(len(b))
        ok = np.ones(len(b), dtype=bool)
        for start, delta, lo, hi in ((lon1, d_lon, b[:, 0], b[:, 2]), (lat1, d_lat, b[:, 1], b[:, 3])):
            if abs(delta) < 1e-15:
                ok &= (start >= lo) & (start <= hi)
                continue
            a, c = (lo - start) / delta, (hi - start) / delta
            t0 = np.maximum(t0, np.minimum(a, c))
            t1 = np.minimum(t1, np.maximum(a, c))
        ok &= t0 < t1
        spans = sorted(zip(t0[ok].tolist(), t1[ok].tolist()))
        merged: list[list[float]] = []
        for s, e in spans:
            if merged and s <= merged[-1][1] + 1e-12:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        return [(s, e) for s, e in merged]

    def edit_block_maxima(self, key: tuple[int, int], block: int):
        """(lats, lons, heights) of one edit tile reduced to block x block post blocks, each giving its
        highest written post (block must divide 540). Blocks with no written post are left out. Kept per
        (tile, block), since every horizon table asks for the same reductions."""
        cached = self._blocks.get((key, block))
        if cached is not None:
            return cached
        raster = self.edit_tiles[key]
        heights = raster._clean(np.asarray(raster._open()))
        n = TILE_POSTS // block
        work = np.where(np.isnan(heights), -np.inf, heights).reshape(n, block, n, block).transpose(0, 2, 1, 3)
        work = work.reshape(n, n, block * block)
        best = work.argmax(axis=2)
        top = np.take_along_axis(work, best[..., None], axis=2)[..., 0]
        rows = np.arange(n)[:, None] * block + best // block
        cols = np.arange(n)[None, :] * block + best % block
        keep = np.isfinite(top)
        lats_axis, lons_axis = tile_axes(key)
        result = (lats_axis[rows[keep]], lons_axis[cols[keep]], top[keep])
        self._blocks[(key, block)] = result
        return result


class _BoundsOf:
    """A tile key dressed as a raster (west/east/south/north and steps) so _union_bounds can take it."""

    def __init__(self, key):
        lats, lons = tile_axes(key)
        self.west, self.east, self.north, self.south = lons[0], lons[-1], lats[0], lats[-1]
        self.lon_step = self.lat_step = STEP_DEG


def _inside(bounds, lats, lons):
    """True where lat/lon lies inside (west, south, east, north); False everywhere for None."""
    if bounds is None:
        return np.zeros(np.shape(lats), dtype=bool) if np.ndim(lats) else False
    w, s, e, n = bounds
    return (lons >= w) & (lons <= e) & (lats >= s) & (lats <= n)
```

- [ ] **Step 6: Add the line `terrain_user/` to `.gitignore`**, next to `mask_cache/`.

- [ ] **Step 7: Run the check; it passes.**
Run: `python tests/check_layered_terrain.py`
Expected: the last line is `LAYERED_TERRAIN_OK`. The MainWindow part passes unchanged, because `_get_elevation_grid` still returns the plain library.

- [ ] **Step 8: Run the existing terrain checks; nothing changed.**
Run each of these: `python tests/check_terrain_mask.py`, `python tests/check_mask_builder.py`, `python tests/check_mask_cache.py`, `python tests/check_mask_detection.py`. Each must end with its `_OK` line.

- [ ] **Step 9: Commit**

```bash
git add fgcore/los/height_raster.py fgcore/los/layered_terrain.py fgcore/los/dted.py fgcore/los/elevation_grid.py .gitignore tests/check_layered_terrain.py
git commit -m "feat(terrain): height raster files and the layered terrain stack (E2 task 1)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Edit model, validation and the bake

The edit kinds and their fields, validation with messages in the scenario-file style, outlines and handles for drawing, and `bake_edits`, which turns an edit list into tile files. There is no Qt in this task.

**Files:**
- Create: `fgcore/los/terrain_edits.py`
- Test: `tests/check_terrain_edits.py`

**Interfaces:**
- Consumes (from Task 1): `write_height_raster`, `HeightRaster`, `POSTS_PER_DEG`, `STEP_DEG`, `TILE_POSTS`, `tile_axes`, `tile_bounds`, `tile_key`, `LayeredTerrain.below_edits_grid`.
- Produces:
  - `EDIT_KINDS`, `SHAPE_KINDS`, `AREA_OPERATIONS`, `BRUSH_OPERATIONS`, `MAX_EXTENT_M`, `M_PER_DEG`, `FORMAT_VERSION`;
  - `Field` (`key`, `label`, `low`, `high`, `default`, `unit`, `lo_open`), `FIELDS: dict[kind, list[Field]]`, `KIND_NAMES`;
  - `validate_edit(edit, prefix="edit") -> list[str]`. An empty list means valid. A message reads like `"terrain_edits[2]: 'slope_deg' must be > 0 and <= 89"` when `prefix="terrain_edits[2]"`;
  - `edit_bounds(edit) -> (west, south, east, north)`, `move_edit(edit, d_lat, d_lon) -> dict`, `edit_handle(edit) -> [lat, lon]`, `edit_outline(edit) -> [{"closed": bool, "points": [[lat, lon], ...]}]`, `new_edit_id() -> str`;
  - `bake_edits(edits, below_grid, below_fingerprint, folder) -> {tile key: Path}` (raises `OSError` when a file can't be written), `group_edits`, `group_hash`, `open_tiles(tiles) -> {key: HeightRaster}`, `prune_baked(folder, keep: set[str]) -> int`.

  Group names are the first part of each file name before `_` or `.`. A caller collects `keep` as `{path.name.split("_")[0] for path in tiles.values()}`.

- [ ] **Step 1: Write the check.** Create `tests/check_terrain_edits.py`:

```python
"""Checks the E2 edit model and bake (spec 4.3, 11): every kind against hand-worked heights; ground outside
every edit unchanged to the last bit; no seam across a tile edge; a 15 m berm at full height in every
direction; edit order and on/off; dict round trip and each validation error; groups, file reuse and the
manifest; and the bake time of a 5 km area (spec 10: <= 150 ms, printed). Prints TERRAIN_EDITS_OK.
Needs the main checkout's DTED (see main_checkout_dted)."""

import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np

from fgcore.los import terrain_edits as te
from fgcore.los.dted import TerrainLibrary
from fgcore.los.layered_terrain import LayeredTerrain, tile_axes, tile_key
from fgcore.mapping.geo import destination_point_deg

BAKE_TARGET_MS = 150.0


def main_checkout_dted() -> Path:
    """terrain_data/dted of the main checkout (a worktree has none: the folder is git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def edit(kind, **fields):
    """A valid edit of kind with the given fields (id and name made up)."""
    return {"id": f"{kind}-{len(fields)}-{abs(hash(json.dumps(fields, sort_keys=True))) % 10**6}", "name": kind,
            "enabled": True, "kind": kind, **fields}


def bake(edits, below, tmp, tag):
    """LayeredTerrain over below with edits baked into tmp/tag."""
    tiles = te.bake_edits(edits, below.below_edits_grid, tag, tmp / tag)
    return LayeredTerrain(below.base, below.imports, te.open_tiles(tiles))


def post(lat, lon):
    """(lat, lon) of the edit-grid post nearest lat/lon."""
    return round(lat * 10800) / 10800, round(lon * 10800) / 10800


def check_validation():
    """Every kind validates; each kind of mistake gives the expected message."""
    hill = edit("hill", lat=13.02, lon=77.52, height_m=50.0, top_width_m=30.0, slope_deg=25.0)
    assert te.validate_edit(hill) == []
    assert te.validate_edit({**hill, "slope_deg": 0}) == ["edit: 'slope_deg' must be > 0 and <= 89"]
    assert te.validate_edit({**hill, "slope_deg": True}) == ["edit: 'slope_deg' must be > 0 and <= 89"]
    assert te.validate_edit({**hill, "top_width_m": 14.9}) == ["edit: 'top_width_m' must be >= 15 and <= 20000"]
    assert te.validate_edit({**hill, "kind": "volcano"}) == ["edit: unknown kind 'volcano'"]
    assert te.validate_edit({**hill, "lat": 85.0}, "terrain_edits[2]") == [
        "terrain_edits[2]: lat/lon must be [lat, lon] with |lat| <= 80 and |lon| <= 179.5"]
    assert te.validate_edit({**hill, "enabled": 1}) == ["edit: 'enabled' must be true or false"]
    assert te.validate_edit({**hill, "id": ""})[0].startswith("edit: 'id' must be")
    berm = edit("berm", points=[[13.03, 77.50]], height_m=5.0, top_width_m=15.0, slope_deg=35.0)
    assert te.validate_edit(berm) == ["edit: 'points' must be a list of 2 to 500 [lat, lon] points"]
    long_berm = {**berm, "points": [[13.0, 77.0], [13.5, 77.0]]}
    assert "km across" in te.validate_edit(long_berm)[0]
    area = edit("area", points=[[13.2, 77.2], [13.2, 77.25], [13.25, 77.25]], operation="set", level_m=900.0,
                blend_m=50.0)
    assert te.validate_edit(area) == [], te.validate_edit(area)  # set needs level_m, not amount_m
    assert te.validate_edit({**area, "operation": "raise"}) == ["edit: 'amount_m' must be > 0 and <= 3000"]
    brush = edit("brush", strokes=[{"path": [[13.3, 77.3]], "radius_m": 100.0, "operation": "smooth",
                                    "strength": 2.0}])
    assert te.validate_edit(brush) == ["edit.strokes[0]: 'strength' must be > 0 and <= 1"]
    flatten = {**brush, "strokes": [{**brush["strokes"][0], "operation": "flatten", "strength": 0.5}]}
    assert te.validate_edit(flatten) == ["edit.strokes[0]: 'level_m' must be >= -500 and <= 9000"]
    # Dict round trip through JSON changes nothing.
    for e in (hill, area, brush):
        assert json.loads(json.dumps(e)) == e
    # move_edit shifts every point; the original is untouched.
    moved = te.move_edit(area, 0.01, -0.02)
    assert np.allclose(moved["points"][0], [13.21, 77.18], atol=1e-12) and area["points"][0] == [13.2, 77.2]
    assert abs(te.base_width_m(hill) - (30.0 + 2 * 50.0 / math.tan(math.radians(25.0)))) < 1e-9


def check_shapes(below, tmp):
    """Hand-worked heights for every kind; outside unchanged bit for bit."""
    lat0, lon0 = post(13.02, 77.52)
    ground = float(below.below_edits_grid(np.array([lat0]), np.array([lon0]))[0, 0])
    hill = edit("hill", lat=lat0, lon=lon0, height_m=50.0, top_width_m=30.0, slope_deg=45.0)
    t = bake([hill], below, tmp, "hill")
    assert abs(t.height_m(lat0, lon0) - (ground + 50.0)) < 1e-3
    # 15 m (top) + 20 m out along the slope at 45 deg: 30 m above the ground there.
    la, lo = post(*destination_point_deg(lat0, lon0, 90.0, 0.035))
    g = float(below.below_edits_grid(np.array([la]), np.array([lo]))[0, 0])
    r = math.hypot((lo - lon0) * te.M_PER_DEG * math.cos(math.radians(lat0)), (la - lat0) * te.M_PER_DEG)
    assert abs(t.height_m(la, lo) - (g + 50.0 - (r - 15.0))) < 1e-3
    pit = edit("pit", lat=lat0, lon=lon0, depth_m=10.0, bottom_width_m=30.0, slope_deg=35.0)
    assert abs(bake([pit], below, tmp, "pit").height_m(lat0, lon0) - (ground - 10.0)) < 1e-3
    pad = edit("pad", lat=lat0, lon=lon0, length_m=200.0, width_m=60.0, heading_deg=30.0, level_m=ground + 25.0,
               slope_deg=35.0)
    t = bake([pad], below, tmp, "pad")
    assert abs(t.height_m(lat0, lon0) - (ground + 25.0)) < 1e-3
    corner = post(*destination_point_deg(lat0, lon0, 30.0, 0.09))  # 90 m along the heading: still on the pad
    assert abs(t.height_m(*corner) - (ground + 25.0)) < 1e-3
    pt = edit("point", lat=lat0, lon=lon0, height_m=1500.0, radius_m=30.0)
    t = bake([pt], below, tmp, "point")
    assert abs(t.height_m(lat0, lon0) - 1500.0) < 1e-3
    far = post(*destination_point_deg(lat0, lon0, 0.0, 0.05))
    assert t.height_m(*far) == below.height_m(*far), "beyond the radius the ground is the base"
    sq = [[lat0 - 0.002, lon0 - 0.002], [lat0 - 0.002, lon0 + 0.002], [lat0 + 0.002, lon0 + 0.002],
          [lat0 + 0.002, lon0 - 0.002]]
    raise_ = edit("area", points=sq, operation="raise", amount_m=20.0, blend_m=0.0)
    t = bake([raise_], below, tmp, "raise")
    assert abs(t.height_m(lat0, lon0) - (ground + 20.0)) < 1e-3
    set_ = edit("area", points=sq, operation="set", level_m=777.0, blend_m=100.0)
    t = bake([set_], below, tmp, "set")
    assert abs(t.height_m(lat0, lon0) - 777.0) < 1e-3
    # 50 m outside the east edge: halfway through the 100 m blend.
    la, lo = post(lat0, lon0 + 0.002 + 50.0 / (te.M_PER_DEG * math.cos(math.radians(lat0))))
    g = float(below.below_edits_grid(np.array([la]), np.array([lo]))[0, 0])
    d = (lo - (lon0 + 0.002)) * te.M_PER_DEG * math.cos(math.radians(lat0))
    # 1 cm: the edit's flat plane is centred on its first point, 0.002 deg south of lat0.
    assert abs(t.height_m(la, lo) - (g + (1 - d / 100.0) * (777.0 - g))) < 0.01
    brush = edit("brush", strokes=[{"path": [[lat0, lon0], [lat0, lon0 + 0.001]], "radius_m": 100.0,
                                    "operation": "raise", "strength": 5.0}])
    t = bake([brush], below, tmp, "brush")
    q = post(lat0, lon0 + 0.0005)  # on the stroke's path: the full 5 m
    assert abs(t.height_m(*q) - (float(below.below_edits_grid(np.array([q[0]]), np.array([q[1]]))[0, 0]) + 5.0)) < 1e-3
    # Order matters: set to 777 then raise 20 gives 797; raise then set gives 777.
    assert abs(bake([set_, raise_], below, tmp, "o1").height_m(lat0, lon0) - 797.0) < 1e-3
    assert abs(bake([raise_, set_], below, tmp, "o2").height_m(lat0, lon0) - 777.0) < 1e-3
    # A disabled edit changes nothing.
    off = bake([{**hill, "enabled": False}], below, tmp, "off")
    assert off.edit_tiles == {}
    # Outside every edit, every height equals the layers below bit for bit.
    t = bake([hill, pad, set_, brush], below, tmp, "all")
    rng = np.random.default_rng(7)
    la_r, lo_r = rng.uniform(12.9, 13.1, 50000), rng.uniform(77.4, 77.6, 50000)
    untouched = np.isnan(t.edit_heights_m(la_r, lo_r))
    assert untouched.sum() > 40000
    assert np.array_equal(t.heights_m(la_r, lo_r)[untouched], below.heights_m(la_r, lo_r)[untouched])


def check_berms_and_seams(below, tmp):
    """A 15 m berm keeps its full height along its whole line in every direction, and a smoothed stroke
    across a tile corner leaves no step at the tile edges."""
    lat0, lon0 = 13.05, 77.55
    for bearing in range(0, 180, 15):
        a = destination_point_deg(lat0, lon0, bearing, 1.0)
        b = destination_point_deg(lat0, lon0, bearing + 180, 1.0)
        berm = edit("berm", points=[list(a), list(b)], height_m=5.0, top_width_m=15.0, slope_deg=35.0)
        t = bake([berm], below, tmp, f"berm{bearing}")
        for k in np.linspace(0.05, 0.95, 60):
            la, lo = post(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            # The post nearest the line lies within 7.3 m of it, inside the 7.5 m half top width.
            ground = float(below.below_edits_grid(np.array([la]), np.array([lo]))[0, 0])
            rise = t.height_m(la, lo) - ground
            assert abs(rise - 5.0) < 1e-3, (bearing, k, rise)
    # Smooth a stroke centred on a tile corner (posts 13.05 N, 77.55 E sit on tile boundaries).
    key = tile_key(13.05, 77.55)
    lats, lons = tile_axes(key)
    corner_lat, corner_lon = lats[0] + 0.5 / 10800, lons[0] - 0.5 / 10800  # between four tiles
    rough = edit("brush", strokes=[
        {"path": [[corner_lat, corner_lon]], "radius_m": 300.0, "operation": "raise", "strength": 40.0},
        {"path": [[corner_lat - 0.001, corner_lon - 0.001], [corner_lat + 0.001, corner_lon + 0.001]],
         "radius_m": 400.0, "operation": "smooth", "strength": 1.0}])
    t = bake([rough], below, tmp, "seam")
    assert len(t.edit_tiles) == 4, sorted(t.edit_tiles)
    # Neighbouring posts across the tile edge differ no more than neighbours inside a tile do.
    row_lats = np.full(40, lats[0])
    edge_lons = lons[0] + (np.arange(-20, 20)) / 10800
    profile = t.heights_m(row_lats, edge_lons)
    steps = np.abs(np.diff(profile))
    assert steps[19] <= 2.0 * max(steps[:19].max(), steps[20:].max()) + 1e-6, steps


def check_groups_and_files(below, tmp):
    """Separate edits form separate groups; changing one rebakes only its group; an undo finds its files;
    a missing tile file is baked again."""
    h1 = edit("hill", lat=13.02, lon=77.52, height_m=50.0, top_width_m=30.0, slope_deg=25.0)
    h2 = edit("hill", lat=13.40, lon=77.40, height_m=50.0, top_width_m=30.0, slope_deg=25.0)
    h3 = edit("hill", lat=13.0205, lon=77.5205, height_m=20.0, top_width_m=30.0, slope_deg=25.0)
    assert [[e["id"] for e in g] for g in te.group_edits([h1, h2, h3])] == [[h1["id"], h3["id"]], [h2["id"]]]
    folder = tmp / "files"
    first = te.bake_edits([h1, h2], below.below_edits_grid, "fp", folder)
    names = sorted(p.name for p in folder.glob("*.json"))
    assert len(names) == 2
    h2b = {**h2, "height_m": 60.0}
    second = te.bake_edits([h1, h2b], below.below_edits_grid, "fp", folder)
    assert {k: v for k, v in second.items() if k in first and v == first[k]}, "h1's tiles are reused"
    mtimes = {p.name: p.stat().st_mtime_ns for p in folder.glob("*.flt")}
    t0 = time.perf_counter()
    again = te.bake_edits([h1, h2], below.below_edits_grid, "fp", folder)  # "undo": all files exist
    assert again == first and (time.perf_counter() - t0) < 0.1
    assert mtimes == {p.name: p.stat().st_mtime_ns for p in folder.glob("*.flt")}, "nothing rewritten"
    victim = next(iter(first.values()))
    victim.unlink()
    assert te.bake_edits([h1, h2], below.below_edits_grid, "fp", folder) == first and victim.is_file()
    # A different terrain below gives different names.
    other = te.bake_edits([h1], below.below_edits_grid, "fp-other", folder)
    assert not set(other.values()) & set(first.values())
    keep = {te.group_hash(g, "fp") for g in te.group_edits([h1, h2])}
    te.prune_baked(folder, keep)
    assert all(p.name.split("_")[0].split(".")[0] in keep for p in folder.glob("*"))


def check_bake_time(below, tmp):
    """A 5 km x 5 km raised area bakes within BAKE_TARGET_MS (best of 3, fresh names each time)."""
    lat0, lon0 = 13.0, 77.5
    best = math.inf
    for i in range(3):
        area = edit("area", points=[[lat0, lon0], [lat0, lon0 + 0.046], [lat0 + 0.045, lon0 + 0.046],
                                    [lat0 + 0.045, lon0]], operation="raise", amount_m=20.0 + i, blend_m=50.0)
        t0 = time.perf_counter()
        te.bake_edits([area], below.below_edits_grid, "time", tmp / "time")
        best = min(best, (time.perf_counter() - t0) * 1000.0)
    print(f"bake of a 5 km area: {best:.0f} ms (target {BAKE_TARGET_MS:.0f} ms)")
    assert best <= BAKE_TARGET_MS, f"bake {best:.0f} ms > {BAKE_TARGET_MS:.0f} ms"


if __name__ == "__main__":
    dted = main_checkout_dted()
    assert dted.is_dir(), f"expected the real DTED folder at {dted}"
    below = LayeredTerrain(TerrainLibrary([dted]), [], {})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        check_validation()
        check_shapes(below, tmp)
        check_berms_and_seams(below, tmp)
        check_groups_and_files(below, tmp)
        check_bake_time(below, tmp)
    print("TERRAIN_EDITS_OK")
```

- [ ] **Step 2: Run it; it fails.**
Run: `python tests/check_terrain_edits.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.terrain_edits'`.

- [ ] **Step 3: Create `fgcore/los/terrain_edits.py`:**

```python
"""Terrain edits (E2 spec 4.3): the edit model, its validation, and the bake that turns a list of edits into
height tiles on the fixed 1/3 arc-second grid (fgcore.los.layered_terrain). No Qt.

An edit is a plain dict, treated as immutable (a change makes a new dict): "id", "name", "enabled", "kind",
then its kind's own fields. Positions are [lat, lon] lists; "points" is a list of them.

Kinds, with d the horizontal distance in metres from the edit's top (0 on the top):
- hill, pit:      at "lat"/"lon"; change = H x clamp(1 - d tan(slope) / H, 0, 1), added (hill) or taken
                  away (pit); d = max(0, r - top_width/2), r the distance from the centre.
- ridge, berm:    along "points" (2 or more); the same formula with r the distance to the line.
- pad:            a rectangle at "lat"/"lon", length along "heading_deg", width across; level_m inside;
                  outside, the ground is cut or filled to stay within d tan(slope) of the level, for up to
                  PAD_SIDE_LIMIT_M (1 km).
- area:           a polygon ("points", 3 or more); operation "set" (to level_m), "raise" or "lower" (by
                  amount_m), full inside and falling evenly to 0 over blend_m outside.
- brush:          "strokes", each {"path", "radius_m", "operation", "strength", "level_m"}: raise/lower by
                  strength metres, or pull towards the stroke's level (flatten) or the local average
                  (smooth) by the fraction strength; full on the path, 0 at radius_m (cosine fall-off).
                  Distance to the path makes the effect independent of mouse speed.
- point:          at "lat"/"lon", a new height_m: full at the point, cosine fall-off to 0 at radius_m.

The bake (bake_edits): edits whose tiles touch form a group; each group is baked on its own, starting
from the layers below (bilinear), applying its edits in list order, each on the result of the ones before.
Only the posts an edit covers are written; every other post is a void, so ground outside every edit keeps
its exact present height. A group's files are named by a SHA-1 of its edits and the terrain under them, so
files are never overwritten, an undo finds its old tiles on disk, and a mask's cache key changes exactly
when the ground does. Each group writes a manifest last, so a half-written group is simply baked again."""

import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import POSTS_PER_DEG, STEP_DEG, TILE_POSTS, tile_axes

EDIT_KINDS = ("hill", "pit", "ridge", "berm", "pad", "area", "brush", "point")
SHAPE_KINDS = ("hill", "ridge", "berm", "pit", "pad")
AREA_OPERATIONS = ("set", "raise", "lower")
BRUSH_OPERATIONS = ("raise", "lower", "smooth", "flatten")
MAX_EXTENT_M = 50_000.0
PAD_SIDE_LIMIT_M = 1000.0
MAX_POINTS = 500
MAX_STROKES = 2000
MAX_STROKE_POINTS = 2000
# Metres per degree of latitude on the 6,371 km sphere fgcore.mapping.geo uses.
M_PER_DEG = math.pi / 180.0 * 6_371_000.0
FORMAT_VERSION = 1


@dataclass(frozen=True)
class Field:
    """One number an edit kind carries: its key, the panel's label, the allowed range (lo exclusive when
    lo_open), the starting value for a new edit, the unit shown and the decimals shown."""
    key: str
    label: str
    lo: float
    hi: float
    default: float
    unit: str = "m"
    lo_open: bool = False
    decimals: int = 1


_SLOPE = Field("slope_deg", "Side slope", 0.0, 89.0, 30.0, "°", lo_open=True)
_TOP = Field("top_width_m", "Top width", 15.0, 20000.0, 30.0)
# The numbers of each kind, in the panel's order; validation and the Settings form both read this.
FIELDS: dict[str, tuple[Field, ...]] = {
    "hill": (Field("height_m", "Height", 0.0, 3000.0, 50.0, lo_open=True), _TOP,
             Field("slope_deg", "Side slope", 0.0, 89.0, 25.0, "°", lo_open=True)),
    "pit": (Field("depth_m", "Depth", 0.0, 3000.0, 10.0, lo_open=True),
            Field("bottom_width_m", "Bottom width", 15.0, 20000.0, 30.0),
            Field("slope_deg", "Side slope", 0.0, 89.0, 35.0, "°", lo_open=True)),
    "ridge": (Field("height_m", "Height", 0.0, 3000.0, 100.0, lo_open=True), _TOP, _SLOPE),
    "berm": (Field("height_m", "Height", 0.0, 3000.0, 5.0, lo_open=True),
             Field("top_width_m", "Top width", 15.0, 20000.0, 15.0),
             Field("slope_deg", "Side slope", 0.0, 89.0, 35.0, "°", lo_open=True)),
    "pad": (Field("length_m", "Length", 15.0, 20000.0, 100.0), Field("width_m", "Width", 15.0, 20000.0, 60.0),
            Field("heading_deg", "Heading", 0.0, 360.0, 0.0, "°"),
            Field("level_m", "Level above sea level", -500.0, 9000.0, 0.0),
            Field("slope_deg", "Side slope", 0.0, 89.0, 35.0, "°", lo_open=True)),
    "area": (Field("level_m", "Level above sea level", -500.0, 9000.0, 0.0),
             Field("amount_m", "Amount", 0.0, 3000.0, 10.0, lo_open=True),
             Field("blend_m", "Blend", 0.0, 5000.0, 20.0)),
    "point": (Field("height_m", "New height", -500.0, 9000.0, 0.0),
              Field("radius_m", "Radius", 15.0, 5000.0, 30.0)),
    "brush": (Field("radius_m", "Radius", 15.0, 5000.0, 100.0), Field("strength", "Strength", 0.0, 500.0, 5.0,
                                                                       "m", lo_open=True, decimals=2)),
}
KIND_NAMES = {"hill": "Hill", "pit": "Pit", "ridge": "Ridge", "berm": "Berm", "pad": "Flat pad",
              "area": "Area", "brush": "Brush", "point": "Point"}


# --- validation --------------------------------------------------------------------------------

def _is_number(value) -> bool:
    """A real finite number (bools, NaN and infinity are not)."""
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _check_field(edit: dict, field: Field, prefix: str) -> list[str]:
    """The error for one numeric field, as "<prefix>: 'key' must be > lo and <= hi", or []."""
    value = edit.get(field.key)
    low = f"> {field.lo:g}" if field.lo_open else f">= {field.lo:g}"
    message = f"{prefix}: '{field.key}' must be {low} and <= {field.hi:g}"
    if not _is_number(value):
        return [message]
    if value > field.hi or value < field.lo or (field.lo_open and value == field.lo):
        return [message]
    return []


def _check_latlon(value, where: str) -> list[str]:
    """Error for a [lat, lon] pair that is not two numbers with |lat| <= 80 and |lon| <= 179.5."""
    if (isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_number(v) for v in value)
            and abs(value[0]) <= 80.0 and abs(value[1]) <= 179.5):
        return []
    return [f"{where} must be [lat, lon] with |lat| <= 80 and |lon| <= 179.5"]


def _check_points(edit: dict, key: str, low: int, high: int, prefix: str) -> list[str]:
    """Errors for a list of [lat, lon] points under key with low..high entries."""
    points = edit.get(key)
    if not isinstance(points, list) or not low <= len(points) <= high:
        return [f"{prefix}: '{key}' must be a list of {low} to {high} [lat, lon] points"]
    errors = []
    for i, p in enumerate(points):
        errors += _check_latlon(p, f"{prefix}: {key}[{i}]")
    return errors


def validate_edit(edit, prefix: str = "edit") -> list[str]:
    """Every error in one edit dict (empty = safe to use), in the scenario loader's style. Checks the
    common keys, the kind's fields and geometry, then the extent (at most MAX_EXTENT_M across)."""
    if not isinstance(edit, dict):
        return [f"{prefix} is not an object"]
    errors = []
    if not isinstance(edit.get("id"), str) or not 0 < len(edit["id"]) <= 64:
        errors.append(f"{prefix}: 'id' must be a non-empty string of at most 64 characters")
    if not isinstance(edit.get("name"), str) or len(edit["name"]) > 100:
        errors.append(f"{prefix}: 'name' must be a string of at most 100 characters")
    if not isinstance(edit.get("enabled"), bool):
        errors.append(f"{prefix}: 'enabled' must be true or false")
    kind = edit.get("kind")
    if kind not in EDIT_KINDS:
        return errors + [f"{prefix}: unknown kind {kind!r}"]
    if kind in ("hill", "pit", "pad", "point"):
        errors += _check_latlon([edit.get("lat"), edit.get("lon")], f"{prefix}: lat/lon")
    if kind in ("ridge", "berm"):
        errors += _check_points(edit, "points", 2, MAX_POINTS, prefix)
    if kind == "area":
        errors += _check_points(edit, "points", 3, MAX_POINTS, prefix)
        if edit.get("operation") not in AREA_OPERATIONS:
            errors.append(f"{prefix}: 'operation' must be one of {', '.join(AREA_OPERATIONS)}")
        fields = [f for f in FIELDS["area"] if f.key == "blend_m"
                  or (f.key == "level_m") == (edit.get("operation") == "set")]
    elif kind == "brush":
        fields = []
        errors += _validate_strokes(edit, prefix)
    else:
        fields = FIELDS[kind]
    for field in fields:
        errors += _check_field(edit, field, prefix)
    if not errors:
        w, s, e, n = edit_bounds(edit)
        across = max((n - s) * M_PER_DEG, (e - w) * M_PER_DEG * math.cos(math.radians((n + s) / 2)))
        if across > MAX_EXTENT_M:
            errors.append(f"{prefix}: changes ground {across / 1000:.1f} km across; the most is "
                          f"{MAX_EXTENT_M / 1000:.0f} km (import larger areas instead)")
    return errors


def _validate_strokes(edit: dict, prefix: str) -> list[str]:
    """Errors in a brush edit's strokes: 1..MAX_STROKES strokes, each with a path of 1..MAX_STROKE_POINTS
    points, a radius, an operation and a strength (metres for raise/lower, a fraction 0..1 otherwise), and
    a level_m for flatten."""
    strokes = edit.get("strokes")
    if not isinstance(strokes, list) or not 1 <= len(strokes) <= MAX_STROKES:
        return [f"{prefix}: 'strokes' must be a list of 1 to {MAX_STROKES} strokes"]
    errors = []
    for i, stroke in enumerate(strokes):
        where = f"{prefix}.strokes[{i}]"
        if not isinstance(stroke, dict):
            errors.append(f"{where} is not an object")
            continue
        errors += _check_points(stroke, "path", 1, MAX_STROKE_POINTS, where)
        errors += _check_field(stroke, FIELDS["brush"][0], where)
        operation = stroke.get("operation")
        if operation not in BRUSH_OPERATIONS:
            errors.append(f"{where}: 'operation' must be one of {', '.join(BRUSH_OPERATIONS)}")
            continue
        top = 500.0 if operation in ("raise", "lower") else 1.0
        errors += _check_field(stroke, Field("strength", "Strength", 0.0, top, 0.0, lo_open=True), where)
        if operation == "flatten":
            errors += _check_field(stroke, FIELDS["area"][0], where)
    return errors


# --- geometry ----------------------------------------------------------------------------------

def _all_points(edit: dict) -> list[list[float]]:
    """Every [lat, lon] that positions the edit."""
    if "points" in edit:
        return edit["points"]
    if edit["kind"] == "brush":
        return [p for s in edit["strokes"] for p in s["path"]]
    return [[edit["lat"], edit["lon"]]]


def reach_m(edit: dict) -> float:
    """How far (metres) the edit's change reaches beyond its points: the base half-width of a shape, a
    pad's half-diagonal plus its 1 km sides, an area's blend, a point's or brush's radius."""
    kind = edit["kind"]
    if kind in ("hill", "ridge", "berm"):
        return edit["top_width_m"] / 2 + edit["height_m"] / math.tan(math.radians(edit["slope_deg"]))
    if kind == "pit":
        return edit["bottom_width_m"] / 2 + edit["depth_m"] / math.tan(math.radians(edit["slope_deg"]))
    if kind == "pad":
        return math.hypot(edit["length_m"], edit["width_m"]) / 2 + PAD_SIDE_LIMIT_M
    if kind == "area":
        return edit["blend_m"]
    if kind == "point":
        return edit["radius_m"]
    return max(s["radius_m"] for s in edit["strokes"])


def base_width_m(edit: dict) -> float:
    """The width at the foot of a hill, ridge or berm (or the top of a pit), shown in the panel."""
    return 2 * reach_m(edit)


def edit_bounds(edit: dict) -> tuple[float, float, float, float]:
    """(west, south, east, north) in degrees of all the ground the edit can change."""
    pts = np.asarray(_all_points(edit), dtype=np.float64)
    margin = reach_m(edit)
    lat_mid = float(pts[:, 0].mean())
    d_lat = margin / M_PER_DEG
    d_lon = margin / (M_PER_DEG * max(math.cos(math.radians(lat_mid)), 1e-6))
    return (float(pts[:, 1].min()) - d_lon, float(pts[:, 0].min()) - d_lat,
            float(pts[:, 1].max()) + d_lon, float(pts[:, 0].max()) + d_lat)


def move_edit(edit: dict, d_lat: float, d_lon: float) -> dict:
    """A copy of edit shifted by d_lat/d_lon degrees (every point, and every stroke's path)."""
    moved = json.loads(json.dumps(edit))
    if "lat" in moved:
        moved["lat"] += d_lat
        moved["lon"] += d_lon
    if "points" in moved:
        moved["points"] = [[a + d_lat, b + d_lon] for a, b in moved["points"]]
    for stroke in moved.get("strokes", []):
        stroke["path"] = [[a + d_lat, b + d_lon] for a, b in stroke["path"]]
    return moved


def edit_handle(edit: dict) -> list[float]:
    """The [lat, lon] of the handle that drags the edit: its position, or the mean of its points."""
    pts = np.asarray(_all_points(edit), dtype=np.float64)
    return [float(pts[:, 0].mean()), float(pts[:, 1].mean())]


def edit_outline(edit: dict) -> list[dict]:
    """The lines that draw the edit in both views: [{"closed": bool, "points": [[lat, lon], ...]}]. A hill,
    pit or point is its foot circle (48 points); a ridge or berm its centre line; a pad its rectangle; an
    area its polygon; a brush each stroke's path."""
    kind = edit["kind"]
    if kind in ("hill", "pit", "point"):
        lat0, lon0 = edit["lat"], edit["lon"]
        r = reach_m(edit)
        kx = 1.0 / (M_PER_DEG * math.cos(math.radians(lat0)))
        pts = [[lat0 + r * math.cos(a) / M_PER_DEG, lon0 + r * math.sin(a) * kx]
               for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)]
        return [{"closed": True, "points": pts}]
    if kind == "pad":
        lat0, lon0 = edit["lat"], edit["lon"]
        h = math.radians(edit["heading_deg"])
        kx = 1.0 / (M_PER_DEG * math.cos(math.radians(lat0)))
        pts = []
        for su, sv in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
            u, v = su * edit["length_m"] / 2, sv * edit["width_m"] / 2
            east, north = u * math.sin(h) + v * math.cos(h), u * math.cos(h) - v * math.sin(h)
            pts.append([lat0 + north / M_PER_DEG, lon0 + east * kx])
        return [{"closed": True, "points": pts}]
    if kind == "area":
        return [{"closed": True, "points": [list(p) for p in edit["points"]]}]
    if kind == "brush":
        return [{"closed": False, "points": [list(p) for p in s["path"]]} for s in edit["strokes"]]
    return [{"closed": False, "points": [list(p) for p in edit["points"]]}]


def new_edit_id() -> str:
    """A fresh 12-character edit id."""
    return os.urandom(6).hex()


# --- the effect of one operation on a block of posts --------------------------------------------

def _local_xy(lats_1d, lons_1d, lat0, lon0):
    """Column x (east) and row y (north) metres of a post grid, from (lat0, lon0), on a flat local plane."""
    x = (np.asarray(lons_1d) - lon0) * M_PER_DEG * math.cos(math.radians(lat0))
    y = (np.asarray(lats_1d) - lat0) * M_PER_DEG
    return x[None, :], y[:, None]


def _segment_distance(x, y, ax, ay, bx, by):
    """Distance from every (x, y) to the segment a-b, in metres."""
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else np.clip(((x - ax) * dx + (y - ay) * dy) / length2, 0.0, 1.0)
    return np.hypot(x - (ax + t * dx), y - (ay + t * dy))


def _path_distance(x, y, pts_xy, closed=False):
    """Distance from every (x, y) to a polyline (closed: back to its first point)."""
    pts = list(pts_xy) + ([pts_xy[0]] if closed else [])
    if len(pts) == 1:
        return np.hypot(x - pts[0][0], y - pts[0][1])
    out = None
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        d = _segment_distance(x, y, ax, ay, bx, by)
        out = d if out is None else np.minimum(out, d)
    return out


def _inside_polygon(x, y, pts_xy):
    """True for every (x, y) inside the polygon (even-odd rule)."""
    inside = np.zeros(np.broadcast(x, y).shape, dtype=bool)
    n = len(pts_xy)
    for i in range(n):
        (xi, yi), (xj, yj) = pts_xy[i], pts_xy[(i + 1) % n]
        if yi == yj:
            continue
        crosses = (yi > y) != (yj > y)
        x_at = (xj - xi) * (y - yi) / (yj - yi) + xi
        inside ^= crosses & (x < x_at)
    return inside


def _falloff(d, radius):
    """Cosine fall-off: 1 at d = 0, 0 at and beyond radius."""
    return np.where(d < radius, 0.5 * (1.0 + np.cos(np.pi * np.minimum(d, radius) / radius)), 0.0)


def _box_mean(values: np.ndarray, k: int) -> np.ndarray:
    """The mean over each post's (2k+1) x (2k+1) neighbourhood (edges use what is inside the array)."""
    out = values
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (k + 1, k)
        c = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
        hi = np.take(c, np.arange(2 * k + 1, c.shape[axis]), axis=axis)
        lo = np.take(c, np.arange(0, c.shape[axis] - 2 * k - 1), axis=axis)
        out = (hi - lo) / (2 * k + 1)
    return out


@dataclass
class _Op:
    """One operation of an edit: the edit itself, or one brush stroke. bounds: what it can change;
    margin: posts of surrounding ground it reads (smoothing)."""
    edit: dict
    stroke: dict | None
    bounds: tuple[float, float, float, float]
    margin: int = 0


def _ops(edit: dict) -> list[_Op]:
    """An edit's operations in order: one per brush stroke, else the edit itself."""
    if edit["kind"] != "brush":
        return [_Op(edit, None, edit_bounds(edit))]
    ops = []
    for stroke in edit["strokes"]:
        single = {"kind": "brush", "strokes": [stroke]}
        margin = max(1, min(64, round(stroke["radius_m"] / 4 / (STEP_DEG * M_PER_DEG)))) \
            if stroke["operation"] == "smooth" else 0
        ops.append(_Op(edit, stroke, edit_bounds(single), margin))
    return ops


def apply_op(op: _Op, cur: np.ndarray, lats_1d, lons_1d) -> tuple[np.ndarray, np.ndarray]:
    """(new heights, covered) for one operation on the posts lats_1d x lons_1d whose current heights are
    cur. covered marks the posts the operation writes."""
    edit, kind = op.edit, op.edit["kind"]
    pts = _all_points({"kind": "brush", "strokes": [op.stroke]} if op.stroke else edit)
    lat0, lon0 = pts[0]
    x, y = _local_xy(lats_1d, lons_1d, lat0, lon0)
    kx = M_PER_DEG * math.cos(math.radians(lat0))
    pts_xy = [((p[1] - lon0) * kx, (p[0] - lat0) * M_PER_DEG) for p in pts]
    if kind in ("hill", "pit", "ridge", "berm"):
        height = edit["depth_m"] if kind == "pit" else edit["height_m"]
        top = edit["bottom_width_m"] if kind == "pit" else edit["top_width_m"]
        r = np.hypot(x, y) if kind in ("hill", "pit") else _path_distance(x, y, pts_xy)
        d = np.maximum(r - top / 2, 0.0)
        change = height * np.clip(1.0 - d * math.tan(math.radians(edit["slope_deg"])) / height, 0.0, 1.0)
        change = np.broadcast_to(change, cur.shape)
        return (cur - change if kind == "pit" else cur + change), change > 0
    if kind == "pad":
        h = math.radians(edit["heading_deg"])
        u = x * math.sin(h) + y * math.cos(h)
        v = x * math.cos(h) - y * math.sin(h)
        d = np.hypot(np.maximum(np.abs(u) - edit["length_m"] / 2, 0), np.maximum(np.abs(v) - edit["width_m"] / 2, 0))
        d = np.broadcast_to(d, cur.shape)
        spread = d * math.tan(math.radians(edit["slope_deg"]))
        level = edit["level_m"]
        new = np.clip(cur, level - spread, level + spread)
        covered = (d <= PAD_SIDE_LIMIT_M) & ((d == 0) | (new != cur))
        return np.where(covered, new, cur), covered
    if kind == "area":
        inside = _inside_polygon(x, y, pts_xy)
        blend = edit["blend_m"]
        if blend > 0:
            d = np.where(inside, 0.0, _path_distance(x, y, pts_xy, closed=True))
            w = np.clip(1.0 - d / blend, 0.0, 1.0)
        else:
            w = inside.astype(np.float64)
        w = np.broadcast_to(w, cur.shape)
        operation = edit["operation"]
        if operation == "set":
            new = cur + w * (edit["level_m"] - cur)
        else:
            new = cur + w * (edit["amount_m"] if operation == "raise" else -edit["amount_m"])
        return new, w > 0
    if kind == "point":
        w = np.broadcast_to(_falloff(np.hypot(x, y), edit["radius_m"]), cur.shape)
        return cur + w * (edit["height_m"] - cur), w > 0
    stroke = op.stroke
    f = np.broadcast_to(_falloff(_path_distance(x, y, pts_xy), stroke["radius_m"]), cur.shape)
    operation, s = stroke["operation"], stroke["strength"]
    if operation == "raise":
        new = cur + s * f
    elif operation == "lower":
        new = cur - s * f
    elif operation == "flatten":
        new = cur + s * f * (stroke["level_m"] - cur)
    else:
        new = cur + s * f * (_box_mean(cur, op.margin) - cur)
    return new, f > 0


# --- the bake ----------------------------------------------------------------------------------

def _tiles_of(bounds, margin_posts: int = 0) -> list[tuple[int, int]]:
    """Every tile key whose posts fall inside bounds widened by margin_posts posts."""
    w, s, e, n = bounds
    lo_lat = math.floor(s * POSTS_PER_DEG) - margin_posts
    hi_lat = math.ceil(n * POSTS_PER_DEG) + margin_posts
    lo_lon = math.floor(w * POSTS_PER_DEG) - margin_posts
    hi_lon = math.ceil(e * POSTS_PER_DEG) + margin_posts
    return [(ti, tj) for ti in range(lo_lat // TILE_POSTS, hi_lat // TILE_POSTS + 1)
            for tj in range(lo_lon // TILE_POSTS, hi_lon // TILE_POSTS + 1)]


def group_edits(edits: list[dict]) -> list[list[dict]]:
    """The enabled edits split into groups whose tiles touch (union-find over shared tiles), each group in
    list order, groups ordered by their first edit."""
    enabled = [e for e in edits if e.get("enabled", True)]
    parent = list(range(len(enabled)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict = {}
    for i, edit in enumerate(enabled):
        for op in _ops(edit):
            for key in _tiles_of(op.bounds, op.margin):
                if key in owner:
                    parent[find(i)] = find(owner[key])
                else:
                    owner[key] = i
    groups: dict[int, list[dict]] = {}
    for i, edit in enumerate(enabled):
        groups.setdefault(find(i), []).append(edit)
    return sorted(groups.values(), key=lambda g: enabled.index(g[0]))


def group_hash(group: list[dict], below_fingerprint: str) -> str:
    """The 20-hex-digit name of a group's files: SHA-1 of the format version, the terrain below and the
    group's edits (sorted-key JSON)."""
    text = json.dumps([FORMAT_VERSION, below_fingerprint, group], sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]


def _bake_group(group: list[dict], below_grid) -> dict:
    """Bakes one group in memory: tile key -> (heights, covered) for every tile an operation touched.
    below_grid(lats_1d, lons_1d) gives the starting heights. Each operation computes every tile it touches
    from the state before it (smoothing reads neighbouring tiles through a padded window), then all its
    tiles are committed, so the result has no seam at a tile edge."""
    surface: dict = {}

    def tile(key):
        if key not in surface:
            lats, lons = tile_axes(key)
            surface[key] = [below_grid(lats, lons).astype(np.float64), np.zeros((TILE_POSTS, TILE_POSTS), bool)]
        return surface[key]

    for edit in group:
        for op in _ops(edit):
            w, s, e, n = op.bounds
            updates = []
            for key in _tiles_of(op.bounds):
                heights, _covered = tile(key)
                lats, lons = tile_axes(key)
                # Only the rows and columns inside the operation's bounds are computed.
                rows = np.flatnonzero((lats >= s) & (lats <= n))
                cols = np.flatnonzero((lons >= w) & (lons <= e))
                if not rows.size or not cols.size:
                    continue
                r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
                m = op.margin
                if m:
                    window = _padded_window(tile, key, r0 - m, r1 + m, c0 - m, c1 + m)
                    win_lats = (key[0] * TILE_POSTS + TILE_POSTS - 1 - np.arange(r0 - m, r1 + m)) / POSTS_PER_DEG
                    win_lons = (key[1] * TILE_POSTS + np.arange(c0 - m, c1 + m)) / POSTS_PER_DEG
                    new, cov = apply_op(op, window, win_lats, win_lons)
                    new, cov = new[m:-m, m:-m], cov[m:-m, m:-m]
                else:
                    new, cov = apply_op(op, heights[r0:r1, c0:c1], lats[r0:r1], lons[c0:c1])
                updates.append((key, r0, r1, c0, c1, new, cov))
            for key, r0, r1, c0, c1, new, cov in updates:
                heights, covered = surface[key]
                heights[r0:r1, c0:c1] = np.where(cov, new, heights[r0:r1, c0:c1])
                covered[r0:r1, c0:c1] |= cov
    return {k: v for k, v in surface.items() if v[1].any()}


def _padded_window(tile, key, r0, r1, c0, c1) -> np.ndarray:
    """Current heights of rows r0..r1-1 and columns c0..c1-1 in key's post numbering, which may run into
    the neighbouring tiles (tile(key) loads or creates each one)."""
    out = np.empty((r1 - r0, c1 - c0))
    ti, tj = key
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            # Rows count north to south, so the tile to the north (ti + 1) holds rows -540..-1.
            lo_r, lo_c = -dr * TILE_POSTS, dc * TILE_POSTS
            rr0, rr1 = max(r0, lo_r), min(r1, lo_r + TILE_POSTS)
            cc0, cc1 = max(c0, lo_c), min(c1, lo_c + TILE_POSTS)
            if rr0 >= rr1 or cc0 >= cc1:
                continue
            heights = tile((ti + dr, tj + dc))[0]
            out[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = heights[rr0 - lo_r:rr1 - lo_r, cc0 - lo_c:cc1 - lo_c]
    return out


def bake_edits(edits: list[dict], below_grid, below_fingerprint: str, folder) -> dict:
    """Bakes every enabled edit into folder and returns tile key -> .flt path of every tile in use.
    A group whose manifest and files are already on disk is reused as it is; any other is baked and
    written (tiles first, manifest last). Raises OSError when a file can't be written (the caller keeps
    the previous terrain)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tiles: dict = {}
    for group in group_edits(edits):
        name = group_hash(group, below_fingerprint)
        manifest = folder / f"{name}.json"
        found = _read_manifest(manifest, folder, name)
        if found is None:
            found = {}
            for key, (heights, covered) in _bake_group(group, below_grid).items():
                path = folder / f"{name}_{key[0]}_{key[1]}.flt"
                lats, lons = tile_axes(key)
                write_height_raster(path, np.where(covered, heights, np.nan), lons[0], lats[0], STEP_DEG)
                found[key] = path
            tmp = manifest.with_name(manifest.name + f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps({"tiles": [list(k) for k in found]}), encoding="utf-8")
            os.replace(tmp, manifest)
        tiles.update(found)
    return tiles


def _read_manifest(manifest: Path, folder: Path, name: str) -> dict | None:
    """The tiles a finished group wrote, or None when the manifest is missing or unreadable or a tile file
    is missing or the wrong size (the group is then baked again)."""
    try:
        keys = [tuple(k) for k in json.loads(manifest.read_text(encoding="utf-8"))["tiles"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    found = {}
    for ti, tj in keys:
        path = folder / f"{name}_{ti}_{tj}.flt"
        try:
            if path.stat().st_size != TILE_POSTS * TILE_POSTS * 4 or not path.with_suffix(".hdr").is_file():
                return None
        except OSError:
            return None
        found[(ti, tj)] = path
    return found


def open_tiles(tiles: dict) -> dict:
    """tile key -> HeightRaster for bake_edits' result."""
    return {key: HeightRaster(path) for key, path in tiles.items()}


def prune_baked(folder, keep: set) -> int:
    """Deletes every file in folder that belongs to no group in keep (a set of group names). Files still
    mapped are skipped (Windows refuses); they go at a later prune. Returns the number deleted."""
    deleted = 0
    for path in Path(folder).glob("*"):
        if path.name.split("_")[0].split(".")[0] in keep:
            continue
        try:
            path.unlink()
            deleted += 1
        except OSError:
            pass
    return deleted
```

- [ ] **Step 4: Run the check; it passes.**
Run: `python tests/check_terrain_edits.py`
Expected: a line `bake of a 5 km area: N ms (target 150 ms)` with N ≤ 150, then `TERRAIN_EDITS_OK`. The check itself fails if N > 150. If that happens on a loaded machine, run it again; report both numbers.

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/terrain_edits.py tests/check_terrain_edits.py
git commit -m "feat(terrain): edit model, validation and the bake (E2 task 2)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Line of sight over edited ground

The horizon table and the straight-line check also sample edited ground finely, so a thin berm far away is never stepped over (spec 4.4, plan rulings 3 and 4). A terrain without `edit_tiles` (any plain `TerrainLibrary`) takes exactly today's path.

**Files:**
- Modify: `fgcore/los/terrain_mask.py` (constants, `_range_bearing`, `edit_horizon_samples`, two lines in `build_horizon_table`)
- Modify: `fgcore/los/engine.py` (`EDIT_STEP_M`, `first_edit_block`, four lines in `check_access_straight_line`)
- Test: `tests/check_terrain_edit_los.py`

**Interfaces:**
- Consumes (Tasks 1–2): `LayeredTerrain.edit_tiles`, `edit_block_maxima`, `edit_heights_m`, `edit_spans`, `STEP_M`, `TILE_POSTS`, `tile_bounds`; `terrain_edits.bake_edits`, `open_tiles`, `validate_edit`.
- Produces:
  - `terrain_mask.NEAR_RANGE_M = 2500.0`, `NEAR_STEP_M = 7.0`, `edit_horizon_samples(lat, lon, height_m, ranges, terrain)`;
  - `engine.EDIT_STEP_M = 7.0`, `first_edit_block(lat1, lon1, h1, lat2, lon2, h2, terrain, range_m) -> (t, lat, lon, height) | None`.

- [ ] **Step 1: Write the check.** Create `tests/check_terrain_edit_los.py`:

```python
"""Checks E2's line of sight over edited ground (spec 4.4, 11): a berm 0.6, 5, 50 and 150 km from an antenna
blocks a target whose line passes just under its crest and clears one just over it, in both the horizon
table (terrain_mask.build_horizon_table + required_elevation_deg) and the straight-line check
(engine.check_access_straight_line), on three bearings across the berm, and the two agree. The margin
grows with distance (1, 1, 3, 10 m), because the two methods place points by different (both approximate)
geometry. A blocked straight-line reading names a point on the berm. A pit cut through a ridge opens the
view the ridge closed. Without edit tiles the table equals today's. Prints TERRAIN_EDIT_LOS_OK."""

import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np

from fgcore.los import engine, terrain_edits as te, terrain_mask as tm
from fgcore.los.earth_model import curvature_drop_m, elevation_angle_deg
from fgcore.los.layered_terrain import LayeredTerrain
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km, initial_bearing_deg

LAT0, LON0, MAST = 13.0, 77.0, 2.0  # the antenna: 2 m above flat sea-level ground


class Flat:
    """Sea-level ground with 30 m posts everywhere (TerrainLibrary's interface)."""
    tiles, skipped = [], []

    def has_coverage(self, lat, lon):
        return True

    def height_m(self, lat, lon):
        return 0.0

    def heights_m(self, lats, lons):
        return np.zeros(np.shape(lats))

    def grid_heights(self, lats, lons):
        return np.zeros((len(lats), len(lons)))

    def post_spacing_m(self, lat, lon):
        return 30.0

    def fingerprint_items(self):
        return []

    def close(self):
        pass


def layered(edits, tmp, tag):
    """Flat ground with edits baked."""
    base = LayeredTerrain(Flat(), [], {})
    return LayeredTerrain(Flat(), [], te.open_tiles(te.bake_edits(edits, base.below_edits_grid, tag, tmp / tag)))


def target_over(crest_m, dist_km, bearing, margin_m):
    """(lat, lon, height) of a target 1.6 x dist + 3 km out on bearing whose straight line from the antenna
    passes margin_m above crest_m at dist_km (the curvature-corrected "flattened" line)."""
    crest = destination_point_deg(LAT0, LON0, bearing, dist_km)
    tlat, tlon = destination_point_deg(LAT0, LON0, bearing, dist_km * 1.6 + 3)
    r = haversine_distance_km(LAT0, LON0, tlat, tlon) * 1000
    d = haversine_distance_km(LAT0, LON0, *crest) * 1000
    height = (crest_m + margin_m - curvature_drop_m(d) - MAST) / (d / r) + MAST + curvature_drop_m(r)
    return tlat, tlon, height


def mask_visible(table, tlat, tlon, theight):
    """What a ground emitter's table says about a target (check_access_from_mask's rule)."""
    r = haversine_distance_km(LAT0, LON0, tlat, tlon) * 1000
    need = tm.required_elevation_deg(table, initial_bearing_deg(LAT0, LON0, tlat, tlon), r)
    return elevation_angle_deg(MAST, theight, r) >= need


def check_berms(tmp):
    """Each distance and bearing: under the crest blocked, over it clear, table and line agreeing."""
    for dist_km, height, margin in ((0.6, 5.0, 1.0), (5, 5.0, 1.0), (50, 150.0, 3.0), (150, 1500.0, 10.0)):
        centre = destination_point_deg(LAT0, LON0, 45.0, dist_km)
        a = destination_point_deg(*centre, 135.0, 2.0)
        b = destination_point_deg(*centre, 315.0, 2.0)
        berm = {"id": "b", "name": "", "enabled": True, "kind": "berm", "points": [list(a), list(b)],
                "height_m": height, "top_width_m": 15.0, "slope_deg": 35.0}
        assert te.validate_edit(berm) == [], te.validate_edit(berm)
        terrain = layered([berm], tmp, f"berm{dist_km}")
        t0 = time.perf_counter()
        table = tm.build_horizon_table(LAT0, LON0, MAST, terrain)
        built = time.perf_counter() - t0
        for bearing in (44.3, 45.0, 45.6):
            for sign in (-1.0, 1.0):
                tlat, tlon, th = target_over(height, dist_km, bearing, sign * margin)
                by_mask = mask_visible(table, tlat, tlon, th)
                reading = engine.check_access_straight_line(LAT0, LON0, MAST, tlat, tlon, th, terrain)
                want = sign > 0
                assert by_mask == want and reading.visible == want, (dist_km, bearing, sign, by_mask, reading)
                if not reading.visible:
                    blat, blon = reading.blocking_point
                    off = haversine_distance_km(*centre, blat, blon) * 1000
                    # the first post above the line can sit on the slope, so anywhere from the line up to the crest
                    assert off < 2100.0 and height - margin - 1.0 < reading.blocking_height_m <= height + 0.01, (off, reading)
        print(f"berm at {dist_km} km: table built in {built:.2f} s")


def check_pit_through_ridge(tmp):
    """A 200 m ridge 3 km out hides a low target; a 50 m-wide pit cut through it reopens the view."""
    centre = destination_point_deg(LAT0, LON0, 90.0, 3.0)
    ridge = {"id": "r", "name": "", "enabled": True, "kind": "ridge",
             "points": [list(destination_point_deg(*centre, 0.0, 1.0)), list(destination_point_deg(*centre, 180.0, 1.0))],
             "height_m": 200.0, "top_width_m": 30.0, "slope_deg": 45.0}
    tlat, tlon = destination_point_deg(LAT0, LON0, 90.0, 8.0)
    gap = {"id": "g", "name": "", "enabled": True, "kind": "area",
           "points": [list(destination_point_deg(*centre, a, 0.35)) for a in (45, 135, 225, 315)],
           "operation": "set", "level_m": 0.0, "blend_m": 0.0}
    for edits, want in (([ridge], False), ([ridge, gap], True)):
        terrain = layered(edits, tmp, f"gap{len(edits)}")
        table = tm.build_horizon_table(LAT0, LON0, MAST, terrain)
        assert mask_visible(table, tlat, tlon, 20.0) == want, (len(edits), want)
        assert engine.check_access_straight_line(LAT0, LON0, MAST, tlat, tlon, 20.0, terrain).visible == want


def check_no_edits_unchanged():
    """Without edit tiles, a LayeredTerrain table equals the plain base's bit for bit."""
    plain = tm.build_horizon_table(LAT0, LON0, MAST, Flat())
    same = tm.build_horizon_table(LAT0, LON0, MAST, LayeredTerrain(Flat(), [], {}))
    assert np.array_equal(plain.angles_deg, same.angles_deg) and np.array_equal(plain.ridge, same.ridge)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        check_berms(Path(name))
        check_pit_through_ridge(Path(name))
    check_no_edits_unchanged()
    print("TERRAIN_EDIT_LOS_OK")
```

- [ ] **Step 2: Run it; it fails.**
Run: `python tests/check_terrain_edit_los.py`
Expected: an `AssertionError` in `check_berms` (today's sampling steps over the 15 m-wide berm at 50 and 150 km), or in `check_pit_through_ridge`.

- [ ] **Step 3: Add the horizon-table raise to `fgcore/los/terrain_mask.py`.**
  - Add `from fgcore.los.layered_terrain import STEP_M, TILE_POSTS, tile_bounds` to the imports.
  - Add this block after the existing constants:

```python
NEAR_RANGE_M = 2500.0     # inside this range, edited ground is sampled directly along every bearing
NEAR_STEP_M = 7.0         # ...every 7 m (less than half the 15 m smallest top width)
_BLOCK_SIZES = [d for d in range(1, TILE_POSTS + 1) if TILE_POSTS % d == 0]


def _range_bearing(lat, lon, lats, lons):
    """(ranges in metres, bearings in degrees) from (lat, lon) to each point: haversine on the 6,371 km
    sphere and the initial great-circle bearing, as fgcore.mapping.geo computes them one at a time."""
    phi1, lam1 = math.radians(lat), math.radians(lon)
    phi2, lam2 = np.radians(lats), np.radians(lons)
    dphi, dlam = phi2 - phi1, lam2 - lam1
    a = np.sin(dphi / 2) ** 2 + math.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2) ** 2
    ranges = 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    x = np.sin(dlam) * np.cos(phi2)
    y = math.cos(phi1) * np.sin(phi2) - math.sin(phi1) * np.cos(phi2) * np.cos(dlam)
    return ranges, (np.degrees(np.arctan2(x, y)) + 360.0) % 360.0


def edit_horizon_samples(lat, lon, height_m, ranges, terrain):
    """(bearing index, sample index, elevation angle) arrays for the edited ground around an antenna, or
    None when terrain has no edit tiles. Near the antenna (closer than NEAR_RANGE_M) edited posts are read
    every NEAR_STEP_M along all 720 bearings; farther out each edited tile is reduced to blocks no larger
    than half a bearing cell at the tile's nearest point, each block giving its highest post. A post at
    range r goes to the first sample at or beyond r and to its nearest bearing."""
    tiles = getattr(terrain, "edit_tiles", None)
    if not tiles:
        return None
    max_r = float(ranges[-1])
    lats_l, lons_l, heights_l, near = [], [], [], False
    for key in tiles:
        w, s, e, n = tile_bounds(key)
        r_min = float(_range_bearing(lat, lon, np.array([min(max(lat, s), n)]), np.array([min(max(lon, w), e)]))[0][0])
        if r_min > max_r:
            continue
        near |= r_min < NEAR_RANGE_M
        half_cell = max(r_min, NEAR_RANGE_M) * _STEP_ANGLE_RAD / 2
        block = max(b for b in _BLOCK_SIZES if b == 1 or b * STEP_M <= half_cell)
        la, lo, h = terrain.edit_block_maxima(key, block)
        lats_l.append(la)
        lons_l.append(lo)
        heights_l.append(h)
    if not lats_l:
        return None
    la, lo, h = np.concatenate(lats_l), np.concatenate(lons_l), np.concatenate(heights_l)
    r, az = _range_bearing(lat, lon, la, lo)
    keep = (r <= max_r) & (r >= (NEAR_RANGE_M if near else 1.0))
    r, az, h = r[keep], az[keep], h[keep]
    az_idx = np.rint(az / AZ_STEP_DEG).astype(np.int64) % N_AZ
    if near:
        steps = np.arange(NEAR_STEP_M, min(NEAR_RANGE_M, max_r), NEAR_STEP_M)
        bearings = np.arange(N_AZ) * AZ_STEP_DEG
        g_lat, g_lon = destination_points(lat, lon, bearings, steps)
        g_h = terrain.edit_heights_m(g_lat.ravel(), g_lon.ravel())
        ok = ~np.isnan(g_h)
        r = np.concatenate([r, np.broadcast_to(steps, g_lat.shape).ravel()[ok]])
        az_idx = np.concatenate([az_idx, np.repeat(np.arange(N_AZ), steps.size)[ok]])
        h = np.concatenate([h, g_h[ok]])
    k = np.minimum(np.searchsorted(ranges, r, side="left"), ranges.size - 1)
    angle = np.degrees(np.arctan2(h - r**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M) - height_m, r))
    order = np.argsort(az_idx, kind="stable")
    return az_idx[order], k[order], angle[order]
```

  Then, in `build_horizon_table`, add one line just before `for start in range(0, N_AZ, chunk):`:

```python
    extra = edit_horizon_samples(lat, lon, height_m, ranges, terrain) if terrain is not None else None  # E2
```

  And add these lines just before `running = np.maximum.accumulate(elev, axis=1)` (inside the loop):

```python
        if extra is not None:  # E2: edited ground raises the cells it falls in
            lo, hi = np.searchsorted(extra[0], [start, stop])
            np.maximum.at(elev, (extra[0][lo:hi] - start, extra[1][lo:hi]), extra[2][lo:hi])
```

  If the loop names its bounds differently from `start`/`stop`, use the loop's names. Extend the function's docstring by one sentence: edited ground (a `LayeredTerrain` with edit tiles) raises the cells it falls in, from `edit_horizon_samples`.

- [ ] **Step 4: Add the 7 m pass to `fgcore/los/engine.py`.**
  - Add `import numpy as np` if missing.
  - Make sure `EFFECTIVE_EARTH_RADIUS_M` and `curvature_drop_m` are imported from `fgcore.los.earth_model`.
  - Add after `RANGE_STEP_KM`:

```python
EDIT_STEP_M = 7.0


def first_edit_block(lat1, lon1, height1_m, lat2, lon2, height2_m, terrain, range_m):
    """(t, lat, lon, height) of the first 7 m sample of edited ground that rises above the straight
    curvature-corrected line from point 1 to point 2, or None. Only parts of the path inside edited tiles
    are sampled (terrain.edit_spans), each in one vectorised read of edited posts only."""
    spans = terrain.edit_spans(lat1, lon1, lat2, lon2) if hasattr(terrain, "edit_spans") else []
    flat2 = height2_m - curvature_drop_m(range_m)
    for t0, t1 in spans:
        n = max(2, int(math.ceil((t1 - t0) * range_m / EDIT_STEP_M)) + 1)
        ts = np.linspace(t0, t1, n)
        la, lo = lat1 + (lat2 - lat1) * ts, lon1 + (lon2 - lon1) * ts
        h = terrain.edit_heights_m(la, lo)
        d = range_m * ts
        above = (h - d**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M)) > height1_m + (flat2 - height1_m) * ts
        hit = np.flatnonzero(above & (ts > 0) & (ts < 1))
        if hit.size:
            i = hit[0]
            return float(ts[i]), float(la[i]), float(lo[i]), float(h[i])
    return None
```

  Then change `check_access_straight_line`, in four places:
  1. after `flattened_height2 = ...`, add
     `edit_hit = first_edit_block(lat1, lon1, height1_m, lat2, lon2, height2_m, elevation_grid, range_m)  # E2`;
  2. as the first statement inside `for i in range(1, steps):`, after `t` is computed, add
     `if edit_hit is not None and t > edit_hit[0]: break  # E2: the edited sample is nearer` (on two lines);
  3. after the loop, before the final visible `return`, add a blocked return at the edit hit:

```python
    if edit_hit is not None:  # E2: the first edited sample above the line blocks it
        return AccessReading(visible=False, elevation_deg=elevation, azimuth_deg=azimuth,
                             slant_range_km=_true_slant_range_km(range_km, height1_m, height2_m),
                             blocking_point=(edit_hit[1], edit_hit[2]), blocking_height_m=edit_hit[3])
```

  4. Use the function's own local names for `elevation`, `azimuth` and the slant range in that return, matching the existing blocked return in the loop. Add one docstring sentence about the 7 m pass over edited tiles.

- [ ] **Step 5: Run the check; it passes.**
Run: `python tests/check_terrain_edit_los.py`
Expected: four `berm at ... km: table built in ... s` lines, then `TERRAIN_EDIT_LOS_OK`.

- [ ] **Step 6: Run the regression checks.**
Run: `python tests/check_terrain_mask.py`, `python tests/check_mask_builder.py`, `python tests/check_mask_detection.py`, `python tests/check_comms_links.py`, `python tests/check_e3_timing.py`. Each must end `_OK`. In the E3 timing output, the LOS tick must stay within its existing limit; a plain `TerrainLibrary` has no `edit_spans`, so `first_edit_block` returns at once.

- [ ] **Step 7: Commit**

```bash
git add fgcore/los/terrain_mask.py fgcore/los/engine.py tests/check_terrain_edit_los.py
git commit -m "feat(los): sample edited ground finely in horizon tables and straight-line checks (E2 task 3)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Viewer elevation layers and the `terrain` message

The viewer reads the baked tiles through one custom osgEarth elevation layer, and each import through a GDAL layer. A `terrain` message swaps them in and redraws only the changed area. This task runs spec risks 13.1 (partial redraw), 13.2 (void edges) and 13.3 (detail) in the self-test before anything is built on top.

**Files:**
- Create: `tests/make_e2_fixture.py`, which writes `tests/data/e2_fixture/` (one baked tile and one small import) and `tests/data/e2_fixture.json`
- Create: `viewer3d/src/terrain_tiles.h`, `viewer3d/src/terrain_tiles.cpp` (fc3dcore: reading `.flt`/`.hdr`, sampling)
- Create: `viewer3d/src/terrain_layer.h`, `viewer3d/src/terrain_layer.cpp` (fc3d: the edit layer, import layers, `applyTerrain`)
- Modify: `viewer3d/src/messages.h`, `viewer3d/src/messages.cpp` (`TerrainMsg` in `Incoming`)
- Modify: `viewer3d/src/app.h`, `viewer3d/src/app.cpp` (dispatch `TerrainMsg`)
- Modify: `viewer3d/src/selftest.cpp` (`checkTerrainEdits`, `timeTerrainLayers`)
- Modify: `viewer3d/CMakeLists.txt`
- Test: `viewer3d/tests/test_terrain_tiles.cpp`, `viewer3d/tests/test_messages.cpp` (new cases)

**Interfaces:**
- Consumes (Tasks 1–2): `bake_edits`, `LayeredTerrain`, `HeightRaster`, `tile_key`, `tile_bounds`.
- Produces:
  - **The message.** FlightCore → viewer:
    `{"type": "terrain", "imports": [{"id": str, "files": [abs path, ...]}] (top first), "tiles": [{"file": abs path, "ti": int, "tj": int}], "changed": [west, south, east, north] | null}`.
    - `null` means redraw everything.
    - Both sides refuse a bad field with a message naming it, for example `terrain.tiles[3].ti: missing`.
  - **C++ (`terrain_tiles.h`, namespace `fc3d`):**

```cpp
// One .flt/.hdr height file (spec 3.3) held in memory: rows north to south, NaN for voids.
struct HeightTile {
    int rows = 0, cols = 0;
    double west = 0, north = 0, lonStep = 0, latStep = 0;  // west/north: centre of the upper-left post
    std::vector<float> heights;                          // rows * cols, NaN where the file has -32768
    double east() const { return west + (cols - 1) * lonStep; }
    double south() const { return north - (rows - 1) * latStep; }
    // Nearest-post height, as Python's HeightRaster.heights_m; NaN outside (half a post of margin) or void.
    double nearest(double lat, double lon) const;
    // Bilinear height with HeightRaster.grid_heights' void rule; NaN outside or where it gives NaN.
    double bilinear(double lat, double lon) const;
};
// Reads path (.flt) and its .hdr (NROWS, NCOLS, NBITS 32, PIXELTYPE FLOAT, BYTEORDER I, ULXMAP, ULYMAP,
// XDIM, YDIM, NODATA). False with error naming the file and the problem (missing, bad header, wrong size).
bool loadHeightTile(const std::string& path, HeightTile& out, std::string& error);
```

  - **C++ (`terrain_layer.h`):**

```cpp
// The terrain layers on the globe above the DTED base: one GDAL elevation layer per import (each over a
// VRT of its files, named "fc3d-import-<id>") and on top one EditElevationLayer ("fc3d-edits") serving the
// baked tiles. osgEarth lets the later layer win where it has data, so the order is DTED, imports bottom
// to top, edits.
class TerrainLayers {
public:
    TerrainLayers(osgEarth::MapNode* mapNode, const std::string& tempDir);
    // Applies one terrain message: rebuilds the import layers when the imports list changed, hands the
    // edit layer its new tile list (loading new files, dropping unused ones), then redraws the changed
    // area (the whole globe when changed is null or the imports changed) through
    // TerrainEngine::invalidateRegion, and clears the elevation pool so placed objects and picks read the
    // new ground. Returns the bounds redrawn (or nothing for everything). Logs and skips a file it can't
    // read; the rest still applies.
    std::optional<std::array<double, 4>> apply(const TerrainMsg& message);
    size_t tileCount() const;
};
```

- [ ] **Step 1: Write `tests/make_e2_fixture.py`.**
  - It reads the main checkout's DTED (the same `main_checkout_dted()` helper as in `tests/check_layered_terrain.py`).
  - It bakes a hill, a berm, a pit and a pad. All four sit inside the single edit tile `tile_key(13.32, 77.62)` (13.30–13.35° N, 77.60–77.65° E), each at least 600 m from the tile's edges:
    - hill at (13.335, 77.61): 60 m high, top 30 m, slope 25°;
    - berm from (13.312, 77.632) to (13.318, 77.642): 8 m high, top 15 m, slope 35°;
    - pit at (13.31, 77.61): 25 m deep, bottom 40 m, slope 35°;
    - pad at (13.335, 77.64): 300 × 150 m, heading 30°, level = the DTED height there + 15 m, slope 35°.
  - It asserts that the bake gives exactly one tile, then copies the tile's `.flt`/`.hdr`/`.prj` to `tests/data/e2_fixture/edits.flt|.hdr|.prj`.
  - It writes `tests/data/e2_fixture/import.flt|.hdr|.prj`. This is a 0.02° × 0.02° raster at 1 arc-second from (13.36, 77.60), holding the DTED height + 30 m, with a 10 × 10-post void square in its middle. Write it with `write_height_raster`; NaN gives the void.
  - It writes `tests/data/e2_fixture.json`:

```json
{"tile": {"file": "e2_fixture/edits.flt", "ti": 266, "tj": 1552},
 "import": {"id": "fixture", "files": ["e2_fixture/import.flt"]},
 "samples": [[lat, lon, edited height], ...200 posts where the edit tile has a height...],
 "outside": [[lat, lon], ...20 posts of the tile that are void...],
 "ground": [[lat, lon, LayeredTerrain(base, [import], {tile}).height_m], ...the same 200 posts...],
 "import_samples": [[lat, lon, import height], ...50 posts of the import...],
 "pictures": {"hill": [13.335, 77.61], "berm": [13.315, 77.637], "pit": [13.31, 77.61], "pad": [13.335, 77.64]},
 "edge_line": [[lat, lon, LayeredTerrain height], ...121 points every 5 m across the hill's foot...]}
```

  - Choose the samples with `numpy.random.default_rng(7)`, so a rerun writes the same file.
  - Write the real `ti`/`tj` the bake used (the values shown above are what `tile_key(13.32, 77.62)` gives; assert that).
  - Run it: `python tests/make_e2_fixture.py`. It prints `E2_FIXTURE_OK` and the four file sizes. The tile is 1,166,400 bytes.

- [ ] **Step 2: Write the failing Catch2 tests.** Create `viewer3d/tests/test_terrain_tiles.cpp`:

```cpp
// Checks terrain_tiles (E2 Task 4): the viewer reads a baked tile exactly as Python's HeightRaster does,
// within 0.1 m at 200 posts (plan ruling 2), voids read NaN, and broken files are refused with a reason.
#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <filesystem>
#include <fstream>
#include <nlohmann/json.hpp>

#include "terrain_tiles.h"

namespace fs = std::filesystem;
static const fs::path kData = FC3D_TEST_DATA;

static nlohmann::json fixture() {
    std::ifstream in(kData / "e2_fixture.json");
    return nlohmann::json::parse(in);
}

TEST_CASE("a baked tile reads as Python reads it") {
    auto f = fixture();
    fc3d::HeightTile tile;
    std::string error;
    REQUIRE(fc3d::loadHeightTile((kData / f["tile"]["file"].get<std::string>()).string(), tile, error));
    CHECK(tile.rows == 540);
    CHECK(tile.cols == 540);
    for (const auto& s : f["samples"]) {
        double h = tile.nearest(s[0].get<double>(), s[1].get<double>());
        REQUIRE_FALSE(std::isnan(h));
        CHECK(std::fabs(h - s[2].get<double>()) <= 0.1);
        CHECK(std::fabs(tile.bilinear(s[0].get<double>(), s[1].get<double>()) - s[2].get<double>()) <= 0.1);
    }
    for (const auto& p : f["outside"]) CHECK(std::isnan(tile.nearest(p[0].get<double>(), p[1].get<double>())));
    CHECK(std::isnan(tile.nearest(0.0, 0.0)));
}

TEST_CASE("an import reads as Python reads it, void square included") {
    auto f = fixture();
    fc3d::HeightTile tile;
    std::string error;
    REQUIRE(fc3d::loadHeightTile((kData / f["import"]["files"][0].get<std::string>()).string(), tile, error));
    for (const auto& s : f["import_samples"])
        CHECK(std::fabs(tile.nearest(s[0].get<double>(), s[1].get<double>()) - s[2].get<double>()) <= 0.1);
    double midLat = tile.north - (tile.rows / 2) * tile.latStep, midLon = tile.west + (tile.cols / 2) * tile.lonStep;
    CHECK(std::isnan(tile.nearest(midLat, midLon)));
}

TEST_CASE("broken height files are refused with a reason") {
    fs::path dir = fs::temp_directory_path() / "fc3d_test_terrain_tiles";
    fs::create_directories(dir);
    fc3d::HeightTile tile;
    std::string error;
    CHECK_FALSE(fc3d::loadHeightTile((dir / "missing.flt").string(), tile, error));
    CHECK(error.find("missing.flt") != std::string::npos);
    fs::copy_file(kData / "e2_fixture/edits.hdr", dir / "short.hdr", fs::copy_options::overwrite_existing);
    { std::ofstream(dir / "short.flt", std::ios::binary) << "1234"; }
    CHECK_FALSE(fc3d::loadHeightTile((dir / "short.flt").string(), tile, error));
    CHECK(error.find("size") != std::string::npos);
    { std::ofstream(dir / "bad.hdr") << "NROWS x\n"; std::ofstream(dir / "bad.flt") << "x"; }
    CHECK_FALSE(fc3d::loadHeightTile((dir / "bad.flt").string(), tile, error));
    fs::remove_all(dir);
}
```

  Add these cases to `viewer3d/tests/test_messages.cpp`. Copy the style of that file's existing `parseLine` cases:
  - a full `terrain` message parses, with imports in order, tiles with `ti`/`tj`, and `changed` both as a list and as `null`;
  - each of these is refused, with the field named in the error:
    - a missing `tiles`;
    - a `ti` that isn't an integer;
    - an empty `file`;
    - `changed` with 3 numbers;
    - `changed` with west ≥ east;
    - an import with no `files`.

  Add `tests/test_terrain_tiles.cpp` to `fc3d_tests`, and `src/terrain_tiles.cpp` to `fc3dcore`, in `CMakeLists.txt`.

- [ ] **Step 3: Build; the tests fail.**
  - Run the build (Global Constraints, toolchain).
  - Expected: a compile error, because `terrain_tiles.h` doesn't exist yet.

- [ ] **Step 4: Implement `terrain_tiles.{h,cpp}` and the `TerrainMsg` parsing.**
  - **`loadHeightTile`:**
    - parses the `.hdr` key/value lines, case-insensitively;
    - requires `NROWS`, `NCOLS`, `ULXMAP`, `ULYMAP`, `XDIM` and `YDIM`, `NBITS 32` and `BYTEORDER I`;
    - checks that the file size is `rows × cols × 4`;
    - reads the floats, turning the `NODATA` value (default -32768) into NaN.
  - **`nearest`:**
    - rounds `(north − lat) / latStep` and `(lon − west) / lonStep`;
    - returns NaN outside `[−0.5, n − 0.5)`.
  - **`bilinear`** uses the same void rule as `HeightRaster.grid_heights`:
    - a corner with zero weight is ignored;
    - if a void corner has weight, the nearest post is used, and NaN if that post is void.
  - **`TerrainMsg`** (in `messages.h`) and its parse:

```cpp
// E2: the terrain layers to show (see terrain_layer.h). imports top first.
struct ImportRef { std::string id; std::vector<std::string> files; };
struct TileRef { std::string file; int ti = 0, tj = 0; };
struct TerrainMsg {
    std::vector<ImportRef> imports;
    std::vector<TileRef> tiles;
    std::optional<std::array<double, 4>> changed;  // west, south, east, north; nothing = redraw everything
};
```

  - Add `TerrainMsg` at the end of `Incoming`.
  - Limits for the parse:
    - `ti` must be in −1600..1600 and `tj` in −3600..3600 (0.05° tiles);
    - `changed` must be 4 finite numbers with west < east and south < north, inside ±180/±90.

- [ ] **Step 5: Build and run `fc3d_tests`; the tests pass.**
Expected: `ctest` reports all tests passed. The new tests show up in `fc3d_tests --list-tests`.

- [ ] **Step 6: Implement `terrain_layer.{h,cpp}` and the App dispatch.**
  - **`EditElevationLayer`** derives from `osgEarth::ElevationLayer`. It uses the global-geodetic profile (`Profile::GLOBAL_GEODETIC`) and overrides `createHeightFieldImplementation(const TileKey&, ProgressCallback*) const`:
    - it returns an empty `GeoHeightField` when no tile overlaps the key's extent;
    - otherwise it fills a 257 × 257 `osg::HeightField` over the extent, with each post from `bilinear` of the overlapping tiles, and `NO_DATA_VALUE` (osgEarth's constant) where every tile gives NaN;
    - it guards its tile list with a mutex, because osgEarth calls it from worker threads.
  - **Data extents:** after each change, call `setDataExtents` with one `DataExtent` per tile. With no tiles, the layer reports no data anywhere.
  - **Registration:** declare the layer with osgEarth's `META_Layer` macros, as the installed headers show for a simple layer (for example `osgEarth/FlatteningLayer` or `osgEarth/MorphingLayer` if present).
  - **Import layers:** build `tempDir/import_<id>.vrt` with the existing `buildDtedVrt(files, vrt, error)`; it works for any GDAL-readable files. Then add a `GDALElevationLayer` over it.
  - **Order:** when the import list changes, remove the edit layer and every `fc3d-import-*` layer, add the imports bottom to top, then add the edit layer back.
  - **Partial redraw:** call `mapNode->getTerrainEngine()->invalidateRegion(GeoExtent(geoSRS, w, s, e, n))` with `changed` padded by one post. Use the whole-globe extent when `changed` is null.
  - **Cached heights:** clear the elevation pool after each change (`map->getElevationPool()->clear()`, or the installed header's equivalent).
  - **Placed objects:** if `ObjectSet` places ground objects with `ALTMODE_RELATIVE` `GeoTransform`s that do not follow the new ground by themselves (the self-test checks this in Step 8), add `ObjectSet::reclamp()`, which calls `setPosition` again for each ground object, and call it after `apply`.
  - **App:**
    - `App` owns a `std::unique_ptr<TerrainLayers>`, created in `init` after `buildEarth`;
    - `apply` dispatches `TerrainMsg` to it;
    - add `src/terrain_layer.cpp` to `fc3d` in `CMakeLists.txt`;
    - comment every new class and function (what it does and how).

- [ ] **Step 7: Add the self-test checks.** In `selftest.cpp`, add `checkTerrainEdits(app, report, image)` and `timeTerrainLayers(app, report)`. Call both from `runSelftest` after `timeViewshed`.
  - Paths come from `<data-root>/tests/data/e2_fixture.json`. If the file is missing, add a failed line `e2_fixture: could not load ...`, as `mask_fixture` does, and skip the rest of these checks.
  - **`checkTerrainEdits`** reports each of these as its own named line:
    1. **`terrain_apply`:**
       - send the fixture as a terrain message, with `changed` = the tile's bounds;
       - render frames until `terrainHeight` at the hill post matches its `samples` height within 1.0 m, or 5 s pass;
       - pass if it matched; report the milliseconds taken.
    2. **`terrain_heights` (ruling 2):** `terrainHeight` at all 200 `samples` posts is within 1.0 m of `ground`. Report the largest difference.
    3. **`terrain_no_flash` (risk 13.1):**
       - while the redraw of step 1 runs, sample `terrainHeight` every frame at a point 3 km outside the tile (13.29, 77.59);
       - every frame must give the same height within 0.5 m, and never "no data";
       - also compare each frame's mean image colour over the top quarter of the screen with the frame before the change: it must stay within 2%.
    4. **`terrain_edges` (risk 13.2):**
       - sample `terrainHeight` at the 121 `edge_line` points;
       - no step between neighbours may differ from the fixture's step by more than 3 m.
       - If this fails, record the numbers and apply the fallback from spec 13.2 in this task: `bake_edits` keeps one ring of unchanged posts around every covered area in the tile files. Add a `covered | ring` mask in `_bake_group`'s write, so the viewer blends inside real heights. Then rerun `check_terrain_edits.py`; ground outside an edit is still bit-identical, because those ring posts hold the below-surface heights.
    5. **`terrain_detail` (risk 13.3):**
       - look at the berm from 500 m, 2 km and 8 km camera range;
       - render 2 s at each range, then intersect the drawn scene at the berm's crest, as `edit.cpp`'s `terrainAt` does;
       - report the drawn height and its difference from 8 m above the ground at each range.
       - This line always passes: it records how close the camera must be. Write the numbers into the report for PROGRESS_LOG.
    6. **`terrain_import`:**
       - send a terrain message with the fixture import and no tiles;
       - `terrainHeight` at five `import_samples` must be within 1.0 m;
       - in the void square, the DTED height must show through, within 1.0 m of the base.
    7. **`terrain_objects`:**
       - place the self-test's facility on the hill post;
       - after the change, its world height must sit within 2 m of the new ground plus its mast.
    8. **Pictures:**
       - look at each of `pictures` from 1.5 km range at −35° pitch;
       - render 3 s, then save `<selftest png stem>_e2_<name>.png`;
       - each line passes if the image was written.
  - **`timeTerrainLayers`** (target: +1 ms or less per frame):
    - median frame time of the performance scene with no terrain layers;
    - then again with 2 imports (the fixture import twice) and 50 edit tiles, made by copying `edits.flt` into the temp folder under 50 tile positions with a rewritten `.hdr` (`ULXMAP`/`ULYMAP` of each `ti`/`tj`);
    - report both medians and the difference; the line passes when the difference is ≤ 1.0 ms.

- [ ] **Step 8: Build, then run the self-test from `C:/fc3d-bin-e2`.**

```powershell
$env:MSYSTEM='UCRT64'; $env:CHERE_INVOKING='1'; $env:FC3D_BIN_DIR='/c/fc3d-bin-e2'
& C:\msys64\usr\bin\bash.exe -lc 'cd "$(cygpath -u "$PWD")/viewer3d" && ./build.sh'
& C:\fc3d-bin-e2\fc3d.exe --selftest $env:TEMP\e2_selftest.png --data-root (Get-Location).Path --dted-dir <main checkout>\terrain_data\dted --log $env:TEMP\e2_selftest.log
```

  - Expected: `SELFTEST_OK`, with every `terrain_*` line passing.
  - Open the four `_e2_*.png` pictures with the Read tool and look for glitches: holes, spikes, seams or stair steps at shape edges. Describe what you see in the report.
  - If `terrain_apply` takes over 400 ms (the 0.5 s target minus a 150 ms bake leaves 350 ms; 400 ms allows for measurement), try spec 13.1's fallback: remove and re-add the edit layer instead of `invalidateRegion`. Keep whichever is faster, and report both numbers.

- [ ] **Step 9: Copy the built viewer into the worktree's `viewer3d/bin`.** Copy `C:/fc3d-bin-e2` (the files `build.sh` installs) to `viewer3d/bin`. That folder is git-ignored; later Python tasks use it as `VIEWER_EXE`.

- [ ] **Step 10: Commit**

```bash
git add tests/make_e2_fixture.py tests/data/e2_fixture.json tests/data/e2_fixture viewer3d/src/terrain_tiles.h viewer3d/src/terrain_tiles.cpp viewer3d/src/terrain_layer.h viewer3d/src/terrain_layer.cpp viewer3d/src/messages.h viewer3d/src/messages.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.cpp viewer3d/CMakeLists.txt viewer3d/tests/test_terrain_tiles.cpp viewer3d/tests/test_messages.cpp
git commit -m "feat(viewer3d): baked-tile and import elevation layers, the terrain message (E2 task 4)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

  If Step 6 changed `objects.{h,cpp}` or Step 7's fallback changed `fgcore/los/terrain_edits.py`, add those paths too.

---

### Task 5: The converter, `fc3d --terrain-job`

A window-free mode of the viewer program uses the GDAL the viewer already ships to inspect, convert and grid terrain files. It runs as its own process, so a bad file cannot crash FlightCore (spec 5.1). It also checks spec risk 13.4: whether linear gridding works with the bundled GDAL.

**Files:**
- Create: `viewer3d/src/terrain_job.h`, `viewer3d/src/terrain_job.cpp` (fc3dcore)
- Modify: `viewer3d/src/main.cpp` (the `--terrain-job JOB.json` flag, run before any window is made)
- Modify: `viewer3d/CMakeLists.txt`
- Test: `viewer3d/tests/test_terrain_job.cpp`

**Interfaces:**
- Produces:
  - **Command line:** `fc3d.exe --terrain-job JOB.json [--log PATH]`.
    - It writes `job["result"]`, then exits 0 (finished; the result says ok or not), 2 (bad command line or unreadable job) or 1 (crash guard: the result says `"ok": false`).
    - Progress goes to stdout, one line at a time: `PROGRESS <0..1> <text>`.
  - **Job files** (all paths absolute):

```json
{"action": "inspect", "files": ["C:/a.tif"], "samples": 2000, "result": "C:/tmp/r.json"}
{"action": "convert", "files": [{"src": "C:/a.tif", "dst": "C:/.../imports/.tmp-x/a.flt"}],
 "unit": "m" | "ft", "offset_m": 0.0, "srs": null | "EPSG:32643" | "<WKT>", "result": "..."}
{"action": "grid", "points": "C:/tmp/p.bin", "count": N, "west": w, "north": n, "step": s,
 "cols": c, "rows": r, "dst": "C:/.../g.flt", "result": "..."}
{"action": "translate", "src": "C:/x.flt", "dst": "C:/x.tif", "format": "GTiff", "result": "..."}
```

  - **Grid points:** `points` is little-endian float64 triples `(lon, lat, height)`, `count` of them.
  - **Results:**
    - `{"ok": true, "files": [...]}`. For inspect, each entry is:
      `{"file", "format", "west", "south", "east", "north", "cols", "rows", "step_x", "step_y", "srs" (WKT or ""), "geographic", "unit" ("m" | "ft" | ""), "vertical" ("ellipsoid" | "msl" | ""), "min", "max", "bands", "samples": [[lat, lon, h], ...], "refused": null | reason}`.
    - `{"ok": false, "error": text, "refused": [{"file", "reason"}]}`.
  - **Refusal reasons**, exactly:
    - `"not readable"`;
    - `"no heights"`;
    - `"no coordinate system"`;
    - `"more than one band without a clear height band"`;
    - `"heights outside -12000 to 9000 m"`.
  - **C++:**
    - `int runTerrainJob(const std::string& jobPath);` returns the exit code;
    - `bool inspectFile(const std::string& path, int samples, nlohmann::json& out);`
    - `bool convertFile(const std::string& src, const std::string& dst, double scale, double offset, const std::string& srs, std::string& error);`
    - `bool gridPoints(const std::vector<double>& lonLatH, double west, double north, double step, int cols, int rows, const std::string& dst, std::string& error);`

- [ ] **Step 1: Write the failing Catch2 tests.** Create `viewer3d/tests/test_terrain_job.cpp`. It makes its inputs with GDAL's C API in a temp folder: a MEM dataset, `GDALCreateCopy` to the format, `GDALAllRegister()` once.
  - **inspect, UTM file:**
    - a 100 × 80 GeoTIFF in EPSG:32643 (UTM 43N) at 30 m, origin E 700000 N 1470000, heights `500 + col`;
    - `inspectFile` gives `geographic == false`, `min == 500`, `max == 599`, bounds near 13.2–13.3° N / 76.8–76.9° E (within 0.05°), and 2,000 samples whose heights lie in 500..599.
  - **inspect refusals:**
    - a 3-band GeoTIFF with no band descriptions gives `"more than one band without a clear height band"`;
    - the same file with band 2 described as "Elevation" is accepted and reads band 2;
    - a file holding 20000 gives `"heights outside -12000 to 9000 m"`;
    - a GeoTIFF without SRS gives `"no coordinate system"`;
    - a text file named `.tif` gives `"not readable"`;
    - an all-nodata file gives `"no heights"`.
  - **convert, units and voids:**
    - a geographic GeoTIFF (EPSG:4326, 1/1200° spacing, 60 × 60, heights 1000 ft, with a nodata square);
    - convert with `scale = 0.3048` and `offset = 5` writes an EHdr `.flt` whose height file (read with `loadHeightTile` from Task 4) holds 309.8 m within 0.01 inside, and NaN in the nodata square;
    - its `.prj` exists, and its spacing is 1/1200°.
  - **convert, spacing floor:** a 1/36000° (0.1 arc-second) source converts at 1/10800° (no finer than 10 m), with averaged values.
  - **convert, given SRS:** the no-SRS file converts when `srs = "EPSG:32643"` is given.
  - **grid (risk 13.4):**
    - 400 scattered points on the plane `h = 100 + 2000·(lon − 77) + 1000·(lat − 13)` inside (13.0..13.01, 77.0..77.01);
    - grid at 1/3600° over (12.995..13.015, 76.995..77.015);
    - every post inside the points' convex hull matches the plane within 0.01 m, and posts outside the hull are NaN.
  - **runTerrainJob:**
    - an inspect job file writes its result JSON with `ok: true`;
    - a job with an unknown action writes `ok: false` and returns 0;
    - a missing job file returns 2.

  Add the file to `fc3d_tests`, and `src/terrain_job.cpp` to `fc3dcore`.

- [ ] **Step 2: Build; the tests fail.** Expected: a compile error, because `terrain_job.h` is missing.

- [ ] **Step 3: Implement `terrain_job.{h,cpp}`.**
  - **inspect:**
    - open with `GDALOpenEx(GDAL_OF_RASTER | GDAL_OF_READONLY)`;
    - **choose the band:** one band, or the band whose description or name contains `height`, `elev`, `dem` or `dtm` (case-insensitive);
    - **SRS:** from `GetSpatialRef()`;
    - **unit:** from the band's `GetUnitType()` (`ft`/`foot`/`feet` gives `"ft"`; `m`/`metre`/`meter` gives `"m"`);
    - **vertical:** `"ellipsoid"` when the SRS has no vertical datum but the metadata or the SRS name mentions "ellipsoid"/"WGS 84 height", `"msl"` when it names EGM96/EGM2008/MSL, else `""`;
    - **min/max:** from `ComputeRasterMinMax` (approximate allowed);
    - **samples:** read at evenly spaced pixels, skipping nodata, transformed to WGS84 lat/lon with `OGRCoordinateTransformation` (`OAMS_TRADITIONAL_GIS_ORDER` on both SRS).
  - **convert:**
    - `GDALWarp` with `-t_srs EPSG:4326 -of EHdr -ot Float32 -dstnodata -32768 -novshift`;
    - `-r average` when the source is finer than 1/10800°, else `-r bilinear`;
    - `-tr` at the source's own degree spacing, but never finer than 1/10800°;
    - `-s_srs` when the job gives `srs`;
    - then open the result in update mode and apply `h × scale + offset` to every non-nodata post, in row blocks.
    - `GDALWarp` writes `.hdr` and `.flt`; write the `.prj` from the WGS84 WKT if GDAL did not.
    - Report progress through `GDALWarpAppOptionsSetProgress` as `PROGRESS` lines.
  - **grid:**
    - `GDALGridCreate(GGA_Linear, ...)` with `GDALGridLinearOptions` (radius −1, nodata −32768) in blocks of at most 1024 × 1024 posts;
    - each block gets only the points inside it plus a margin of 5% of the block's width, and at most 250,000 points per call (beyond that, halve the block);
    - posts outside the triangulation come back as nodata; keep them as voids;
    - write the EHdr file with the GDAL EHdr driver (Float32, nodata −32768).
  - **translate:** `GDALTranslate` to the named driver (test-only, ruling 11).
  - **runTerrainJob:**
    - catches every exception and writes `{"ok": false, "error": ...}`;
    - writes the result through a `.tmp` file and a rename;
    - calls `configureOffline`'s GDAL/PROJ paths before anything else. Move the GDAL/PROJ part of `App::configureOffline` into a free function `configureGdalPaths()` in fc3dcore (`terrain_job.cpp`) that both use.
  - **main.cpp:** `--terrain-job` is read by `parseArgs` into `Options::terrainJob`. When set, `main` opens the log, calls `runTerrainJob` and exits through `exitProcess`, before any `App` exists, so no window is ever made.

- [ ] **Step 4: Build and run `fc3d_tests`; they pass.** If the grid test fails because GDAL reports that qhull is missing, record it as spec risk 13.4. Then make `gridPoints` fall back to `GGA_InverseDistanceToAPowerNearestNeighbor` (power 2, radius 3 posts, nodata elsewhere), loosen that one test to 0.5 m, and report it.

- [ ] **Step 5: Run a converter job by hand from the built copy.** Build into `C:/fc3d-bin-e2`, copy it to the worktree's `viewer3d/bin`, then write a small inspect job for `tests/data/e2_fixture/import.flt` and run `viewer3d/bin/fc3d.exe --terrain-job <job>`. Expected:
  - exit code 0;
  - `PROGRESS` lines;
  - a result with `"ok": true` and `"geographic": true`;
  - no window appears.

- [ ] **Step 6: Commit**

```bash
git add viewer3d/src/terrain_job.h viewer3d/src/terrain_job.cpp viewer3d/src/main.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/CMakeLists.txt viewer3d/tests/test_terrain_job.cpp
git commit -m "feat(viewer3d): fc3d --terrain-job converter: inspect, convert, grid (E2 task 5)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Terrain store, controller and MainWindow wiring

FlightCore starts using edits everywhere:
- `TerrainEditController` owns the lists, undo/redo and the bake worker;
- `MainWindow` hands every terrain consumer the composed terrain, drops masks on a change and holds rebuilds for 1 s;
- scenarios gain version 5 with `terrain_edits`;
- the 3D View gets the `terrain` message.

There is no UI yet; the check drives the controller directly.

**Files:**
- Create: `fgcore/los/terrain_store.py`
- Create: `fgcore/gui/terrain_edit_controller.py`
- Modify: `fgcore/los/mask_builder.py` (`forget_all(wait=True)`)
- Modify: `fgcore/mapping/scenario.py` (version 5, `terrain_edits`)
- Modify: `fgcore/gui/main_window.py`
- Modify: `fgcore/view3d/scene_feed.py` (`build_terrain`, `terrain_changed_area`, `validate_terrain_message`)
- Modify: `fgcore/view3d/controller.py` (`_send_terrain`)
- Modify: `fgcore/gui/widgets/terrain_widgets.py` (`ground_height_lines`: "(terrain)" instead of "(DTED)")
- Test: `tests/check_terrain_editor_ui.py` (controller and MainWindow parts; Task 8 adds the panel)
- Test: `tests/check_view3d_feed.py` (new cases)

**Interfaces:**
- Consumes: Tasks 1–3 (`LayeredTerrain`, `bake_edits`, `open_tiles`, `prune_baked`, `validate_edit`, `edit_bounds`, `move_edit`, `new_edit_id`, `HeightRaster`, `tile_bounds`).
- Produces:
  - **`terrain_store`:**

```python
STORE_VERSION = 1
class TerrainStore:
    """terrain_user/terrain.json: the imports list and the "Everywhere" edits (spec 3.2)."""
    def __init__(self, folder: Path): ...   # folder = terrain_user/
    folder: Path; path: Path                  # path = folder / "terrain.json"
    def load(self) -> tuple[list[dict], list[dict], str | None]:
        """(imports, everywhere edits, problem). A missing file is empty lists and None. An unreadable or
        invalid file is renamed to terrain.json.bad and gives empty lists and a problem line for the
        user. A single bad edit or import entry is dropped with a logged reason; the rest load."""
    def save(self, imports: list[dict], edits: list[dict]) -> None:
        """Writes {"version": 1, "imports": [...], "edits": [...]} through terrain.json.tmp and os.replace.
        Raises OSError on failure."""
def validate_import(entry, prefix) -> list[str]:
    """An import entry: {"id": str, "name": str, "enabled": bool, "files": [names under imports/<id>/],
    "sources": [original paths], "unit": "m"|"ft", "offset_m": number}."""
```

  - **`TerrainEditController(QObject)`:**

```python
class TerrainEditController(QObject):
    lists_changed = Signal()                 # any list, the selection or undo/redo state changed
    terrain_changed = Signal(object)         # new tiles are in use; bounds (w, s, e, n) changed, or None
    status_changed = Signal(str)             # "Updating terrain...", "" or an error line
    scenario_modified = Signal()             # a "This scenario" edit changed
    def __init__(self, folder: Path, parent=None)
    imports: list[dict]; everywhere: list[dict]; scenario: list[dict]   # read-only views (tuples ok)
    selected_id: str | None; save_to: str      # "scenario" (default) or "everywhere"
    problem: str | None                        # terrain.json problem from start-up, shown once
    def select(self, edit_id: str | None) -> None
    def add_edit(self, edit: dict) -> None                     # validated; to save_to; selected
    def add_stroke(self, stroke: dict) -> None                 # joins the selected brush entry or starts one
    def replace_edit(self, edit_id: str, edit: dict) -> None   # validated
    def delete_edit(self, edit_id: str) -> None
    def move_edit(self, edit_id: str, d_lat: float, d_lon: float) -> None
    def move_to(self, edit_id: str, place: str) -> None        # "everywhere" | "scenario"
    def reorder(self, edit_id: str, delta: int) -> None        # -1 up, +1 down, within its list
    def set_enabled(self, edit_id: str, on: bool) -> None
    def rename(self, edit_id: str, name: str) -> None
    def find(self, edit_id: str) -> tuple[str, dict] | None    # (place, edit)
    def can_undo(self) -> bool; def can_redo(self) -> bool; def undo(self) -> None; def redo(self) -> None
    def set_scenario_edits(self, edits: list[dict]) -> None    # scenario load/new: clears undo
    def scenario_edits(self) -> list[dict]
    def add_import(self, entry: dict) -> None; def remove_import(self, import_id: str) -> None
    def set_import_enabled(self, import_id: str, on: bool) -> None
    def rename_import(self, import_id: str, name: str) -> None; def move_import(self, import_id: str, delta: int) -> None
    def import_missing(self, import_id: str) -> bool           # its files are gone: skipped, marked
    def compose(self, base) -> object                          # base, or a LayeredTerrain over it
    def tiles_in_use(self) -> dict                             # tile key -> Path of the tiles compose uses
    def enabled_import_files(self) -> list[tuple[str, list[Path]]]  # (id, files), top first
    def level_inside(self, points: list, base) -> float        # mean ground height inside a polygon
    def retry(self) -> None; def wait_idle(self, timeout_s: float = 10.0) -> bool; def shutdown(self) -> None
```

  - **`MaskBuilder.forget_all(wait: bool = True)`:** with `wait=False`, it cancels and forgets without waiting. Results of builds still running are dropped, because their markers are no longer wanted.
  - **`scene_feed`:**
    - `build_terrain(imports: list[tuple[str, list[Path]]], tiles: dict) -> dict` returns the message without `changed`;
    - `terrain_changed_area(previous: dict | None, current: dict) -> tuple | None | False`:
      - `False` means nothing changed;
      - `None` means redraw everything (first send, or the imports differ);
      - otherwise the union of `tile_bounds` of tiles added or removed;
    - `validate_terrain_message(message) -> list[str]`.
  - **MainWindow:** `self._terrain` (the controller), `view3d_terrain() -> dict`, `_mask_hold_until: float`.
  - **Scenario:** `SCHEMA_VERSION = 5`, `SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3, 4, 5)`, `build_scenario_dict(..., terrain_edits=None)`.

- [ ] **Step 1: Write the check.** Create `tests/check_terrain_editor_ui.py`:

```python
"""Checks E2's terrain editing in FlightCore (spec 6, 7.3, 9, 11): the terrain.json store (round trip, a
damaged file set aside), TerrainEditController (both save places, order, on/off, undo/redo 100 deep, brush
strokes joining one entry, a newer change dropping an older bake, a failed bake keeping the old terrain),
MainWindow (the composed terrain reaching line of sight, masks dropped and held 1 s, emitter ground heights
following, scenario version 5 round trip, versions 1-4 still loading with no edits, a bad edit refusing the
whole file), and the 3D View's terrain message. Offscreen, temporary database. Prints TERRAIN_EDITOR_UI_OK."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.los.dted import TerrainLibrary
from fgcore.los.layered_terrain import LayeredTerrain
from fgcore.los.terrain_store import TerrainStore

APP = QApplication.instance() or QApplication([])
HILL = {"id": "h1", "name": "Hill 1", "enabled": True, "kind": "hill", "lat": 13.335, "lon": 77.61,
        "height_m": 60.0, "top_width_m": 30.0, "slope_deg": 25.0}


def main_checkout_dted() -> Path:
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def pump(controller, seconds=10.0):
    """Runs the Qt loop until the controller's bake is done."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents()
        if controller.wait_idle(0.01):
            APP.processEvents()
            return
    raise AssertionError("bake did not finish")


def hill(**changes):
    return {**HILL, **changes}


def check_store(tmp: Path):
    store = TerrainStore(tmp / "store")
    assert store.load() == ([], [], None)
    store.save([], [hill()])
    assert store.load()[1] == [hill()]
    store.path.write_text("{not json", encoding="utf-8")
    imports, edits, problem = store.load()
    assert imports == [] and edits == [] and problem and (store.folder / "terrain.json.bad").is_file()
    store.save([], [hill(), hill(id="bad", slope_deg=95.0)])
    assert [e["id"] for e in store.load()[1]] == ["h1"]  # one bad entry dropped, the rest kept


def check_controller(tmp: Path, base):
    from fgcore.gui.terrain_edit_controller import TerrainEditController
    c = TerrainEditController(tmp / "user")
    changes = []
    c.terrain_changed.connect(changes.append)
    assert c.compose(base) is base and c.save_to == "scenario"
    h0 = base.height_m(13.335, 77.61)
    c.add_edit(hill())
    pump(c)
    t = c.compose(base)
    assert isinstance(t, LayeredTerrain) and abs(t.height_m(13.335, 77.61) - (h0 + 60.0)) < 0.5
    assert changes and changes[-1] is not None
    assert c.scenario_edits() == [hill()] and list(c.everywhere) == []
    # Everywhere edits persist in terrain.json; scenario edits do not.
    c.move_to("h1", "everywhere")
    assert TerrainStore(tmp / "user").load()[1][0]["id"] == "h1" and c.scenario_edits() == []
    # Order and on/off.
    c.add_edit(hill(id="h2", name="Hill 2", height_m=10.0))
    pump(c)
    c.set_enabled("h1", False)
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 10.0)) < 0.5
    c.undo()
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 70.0)) < 0.5  # both on: 60 + 10 stacked
    c.redo()
    pump(c)
    # Undo is 100 deep.
    for i in range(105):
        c.rename("h2", f"n{i}")
    undone = 0
    while c.can_undo():
        c.undo()
        undone += 1
    assert undone == 100, undone
    # Brush strokes join the selected brush entry; undo removes one stroke at a time.
    stroke = {"path": [[13.31, 77.64], [13.312, 77.642]], "radius_m": 50.0, "operation": "raise",
              "strength": 5.0, "level_m": None}
    c.add_stroke(stroke)
    c.add_stroke(stroke)
    brushes = [e for e in c.scenario if e["kind"] == "brush"]
    assert len(brushes) == 1 and len(brushes[0]["strokes"]) == 2
    c.undo()
    assert len([e for e in c.scenario if e["kind"] == "brush"][0]["strokes"]) == 1
    # A newer change drops an older bake: two quick changes end in the second's terrain.
    c.replace_edit("h2", hill(id="h2", name="Hill 2", height_m=20.0))
    c.replace_edit("h2", hill(id="h2", name="Hill 2", height_m=30.0))
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 30.0)) < 0.5
    # A failed bake keeps the previous terrain and reports the reason: point the bake at a folder that
    # cannot be made (inside a plain file), then back.
    before = c.compose(base)
    good = c._baked_folder  # noqa: SLF001 - the check breaks the folder on purpose
    blocker = tmp / "blocker"
    blocker.write_text("a file, so no folder can be made inside it", encoding="utf-8")
    c._baked_folder = blocker / "baked"
    statuses = []
    c.status_changed.connect(statuses.append)
    c.replace_edit("h2", hill(id="h2", name="Hill 2", height_m=40.0))
    pump(c)
    assert c.compose(base) is before and any("Retry" in s or "failed" in s.lower() for s in statuses), statuses
    c._baked_folder = good
    c.retry()
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 40.0)) < 0.5
    c.set_scenario_edits([])
    assert not c.can_undo()
    c.shutdown()


def check_scenario_versions():
    from fgcore.mapping import scenario as sc
    assert sc.SCHEMA_VERSION == 5 and 5 in sc.SUPPORTED_SCHEMA_VERSIONS
    data = sc.build_scenario_dict("t", [], None, None, terrain_edits=[hill()])
    assert data["terrain_edits"] == [hill()] and sc.validate_scenario_dict(data) == []
    bad = dict(data, terrain_edits=[hill(), hill(slope_deg=95.0)])
    assert sc.validate_scenario_dict(bad) == ["terrain_edits[1]: 'slope_deg' must be > 0 and <= 89"]
    old = dict(data, schema_version=4)
    old.pop("terrain_edits")
    assert sc.validate_scenario_dict(old) == []


def check_main_window(tmp: Path):
    import fgcore.gui.main_window as mw
    main = mw.MainWindow(db_path=str(tmp / "mw.sqlite3"))
    try:
        base = main._get_elevation_grid()
        assert type(base) is TerrainLibrary
        h0 = base.height_m(13.335, 77.61)
        main._terrain.add_edit(hill())
        pump(main._terrain)
        grid = main._get_elevation_grid()
        assert isinstance(grid, LayeredTerrain) and abs(grid.height_m(13.335, 77.61) - (h0 + 60)) < 0.5
        # Masks are dropped and held for 1 s after a change.
        assert main._mask_hold_until > time.monotonic() and main._az_el_masks == {}
        # Scenario round trip: version 5 with the scenario edit; a fresh scenario has none.
        path = tmp / "s.fcscenario.json"
        data = main._build_scenario_data()
        assert data["schema_version"] == 5 and data["terrain_edits"][0]["id"] == "h1"
        path.write_text(json.dumps(data), encoding="utf-8")
        main._terrain.set_scenario_edits([])
        pump(main._terrain)
        assert type(main._get_elevation_grid()) is TerrainLibrary
        main._populate_scenario(json.loads(path.read_text(encoding="utf-8")))
        pump(main._terrain)
        assert isinstance(main._get_elevation_grid(), LayeredTerrain)
        # The 3D View's message lists the tile; nothing changed means nothing to send.
        msg = main.view3d_terrain()
        assert msg["type"] == "terrain" and len(msg["tiles"]) == 1 and msg["imports"] == []
    finally:
        main._view3d.shutdown()
        main._mask_builder.shutdown()
        main._terrain.shutdown()


if __name__ == "__main__":
    dted = main_checkout_dted()
    assert dted.is_dir(), dted
    base = TerrainLibrary([dted])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        check_store(tmp)
        check_controller(tmp, base)
        check_scenario_versions()
        check_main_window(tmp)
    print("TERRAIN_EDITOR_UI_OK")
```

  `check_main_window` relies on MainWindow's DTED folder holding the main checkout's tiles. When `DEFAULT_DTED_FOLDER` (inside the worktree) is empty, patch `fgcore.gui.main_window.DEFAULT_DTED_FOLDER` to `main_checkout_dted()` before building the window. Add that line at the top of `check_main_window`.

  In `tests/check_view3d_feed.py`, add cases for:
  - `build_terrain` (sorted tiles; file paths as strings);
  - `terrain_changed_area`: first send gives `None`, same lists give `False`, one tile added gives its bounds, imports changed give `None`;
  - `validate_terrain_message`, refusing a bad `ti` with `terrain.tiles[0].ti: ...`.

- [ ] **Step 2: Run it; it fails.**
Run: `python tests/check_terrain_editor_ui.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.terrain_store'`.

- [ ] **Step 3: Write `fgcore/los/terrain_store.py`** to the interface above. Entries are validated with `validate_edit(entry, f"edits[{i}]")` and `validate_import`, and each dropped entry is logged with its messages.

- [ ] **Step 4: Write `fgcore/gui/terrain_edit_controller.py`.**
  - **State:**
    - `imports`, `everywhere` (loaded from `TerrainStore`) and `scenario`, all lists of dicts, each edit treated as immutable;
    - `_undo`/`_redo` stacks of `(everywhere, scenario)` snapshots, at most 100;
    - `_baked_folder = folder / "baked"`.
  - **Every edit change** (`_change(everywhere, scenario, *, scenario_touched)`):
    1. push the old snapshot and clear redo;
    2. set the lists;
    3. save `terrain.json` when `everywhere` changed;
    4. emit `scenario_modified` when `scenario` changed;
    5. emit `lists_changed`;
    6. schedule a bake.
  - **The bake** runs on a `ThreadPoolExecutor(max_workers=1)`:
    - **Before submitting**, the GUI thread builds `below = LayeredTerrain(base, imports_rasters, {})` and `below_fp = sha1(repr(below.fingerprint_items()))`. `imports_rasters` are the `HeightRaster`s of each enabled import with all files present, top first; cache them per import id.
    - **The worker** calls `bake_edits(everywhere + scenario, below.below_edits_grid, below_fp, self._baked_folder)`, then `open_tiles(...)`.
    - **Each job** carries a generation number. The result comes back to the GUI thread through a queued `Signal(int, object, object)` (generation, tiles or None, error). A result whose generation isn't the newest is dropped, and its rasters are closed.
    - **A successful result:**
      - becomes `self._layered = LayeredTerrain(base, imports_rasters, tiles)`;
      - `terrain_changed` is emitted with the union of `edit_bounds` of edits added, removed or changed since the terrain in use, or `None` when imports changed;
      - `status_changed("")`;
      - then `prune_baked` runs when the baked folder passes 1 GB.
    - **An `OSError`** keeps the old terrain and emits `status_changed(f"Terrain update failed: {error}. Retry")`.
    - **Never close an old `LayeredTerrain`:** it would close the base. Drop the reference; Python frees its memmaps when the last user lets go (spec 6, step 3).
  - **`compose(base)`:**
    - returns `base` when no import is enabled and no edit is enabled;
    - otherwise the newest `LayeredTerrain` built over this same `base` object;
    - while the first bake for this base runs, `LayeredTerrain(base, imports_rasters, {})`, or `base` without imports.
    - A new `base` object (after `_reload_terrain`) schedules a fresh bake.
  - **At start-up**, `prune_baked(baked, keep)` runs after the first bake has finished, with `keep` the group names of the tiles in use (`{path.name.split('_')[0] for path in tiles.values()}`), so every other group's files go (plan ruling 12).
  - **`add_stroke`:**
    - when the selected edit is a brush in the current save place, append the stroke to it (a new dict) as one undo step;
    - otherwise add a new brush edit `{"kind": "brush", "name": "Brush", "strokes": [stroke]}`.
    - Undo removes one stroke at a time, because each stroke is its own snapshot.
  - **`level_inside(points, base)`:** the mean of `compose(base).heights_m` over a 1/3-arc-second grid inside the polygon, using `terrain_edits._inside_polygon` on local x/y. This is the panel's Flatten (spec 4.3).
  - **Imports:**
    - `add_import`, `remove_import`, `set_import_enabled`, `rename_import` and `move_import` change `imports` directly (not through undo), save, and bake again;
    - `remove_import` deletes `folder/imports/<id>` and, if Windows refuses because a file is still mapped, records the folder in `terrain.json` under `"delete_later"`; the controller deletes those at start-up;
    - an import whose files are missing is marked through `import_missing` and skipped.
  - **`wait_idle(timeout_s)`** returns True when no bake is queued or running (for checks).
  - **`shutdown()`** stops the pool without waiting.

- [ ] **Step 5: Wire MainWindow.**
  - **Create the controller:** in `__init__`, near the `MaskBuilder` (about line 1213), add `self._terrain = TerrainEditController(Path(self._db_path).parent / "terrain_user", self)` and `self._mask_hold_until = 0.0`. Connect:
    - `terrain_changed` → `_on_terrain_changed`;
    - `scenario_modified` → `lambda: self._set_scenario_modified(True)`;
    - `status_changed` → `self.statusBar().showMessage` (Task 8 also shows it in the panel).
  - **`_get_elevation_grid`:**
    - build the base exactly as today, then `return self._terrain.compose(self._elevation_grid)`;
    - when the base is `None`, return `None` as today;
    - change the return annotation to `TerrainLibrary | LayeredTerrain | None`, and add one docstring sentence: imports and edits are layered on top by the terrain controller, and with none on, the plain library comes back unchanged.
  - **`_on_terrain_changed(bounds)`:**
    1. `self._mask_builder.forget_all(wait=False)`;
    2. `self._az_el_masks.clear()`;
    3. `self._mask_hold_until = time.monotonic() + 1.0`;
    4. refresh whatever shows a ground height: the selected emitter's Properties page and the AzElMask page, through their existing refresh calls;
    5. mark the 2D map's static layer dirty;
    6. `self._view3d.send_terrain()`.
  - **`_get_az_el_mask`:** return `None` without requesting while `time.monotonic() < self._mask_hold_until`, so the LOS tick uses the exact straight-line check (spec 6, steps 4–5).
  - **`_on_mask_ready`:** keep reading `has_coverage` from `self._get_elevation_grid()` instead of `self._elevation_grid`.
  - **`MaskBuilder.forget_all(wait=True)`:** add the parameter. With `wait=False`, skip `wait(self._futures)` and just cancel. Update the docstring to say when each is used.
  - **Scenario files:**
    - `_build_scenario_data` passes `terrain_edits=self._terrain.scenario_edits()`;
    - `_populate_scenario` calls `self._terrain.set_scenario_edits(data.get("terrain_edits", []))`;
    - `_clear_scenario_objects` and `start_new_scenario`/`start_quick_fly` call `set_scenario_edits([])`.
  - **`view3d_terrain()`** returns `build_terrain(self._terrain.enabled_import_files(), self._terrain.tiles_in_use())`.
  - **Shutdown:** call `self._terrain.shutdown()` next to `self._mask_builder.shutdown()`.
  - **Start-up problem:** if `self._terrain.problem` is set after construction, show it once with `QTimer.singleShot(0, ...)` in a `QMessageBox.warning`, saying the file was set aside as `terrain.json.bad`.

- [ ] **Step 6: Scenario version 5** (`fgcore/mapping/scenario.py`):
  - set `SCHEMA_VERSION = 5` and `SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3, 4, 5)`;
  - `build_scenario_dict(..., terrain_edits=None)` writes `data["terrain_edits"] = list(terrain_edits or [])`;
  - `validate_scenario_dict` (for version 5 only):
    - `terrain_edits`, if present, must be a list;
    - each entry is checked with `validate_edit(entry, f"terrain_edits[{i}]")`, extending `errors`;
    - duplicate ids give `terrain_edits[i]: duplicate id 'x'`.
  - Import `validate_edit` lazily inside the function, to keep `scenario.py`'s import light.

- [ ] **Step 7: The 3D View's terrain message** (`fgcore/view3d/scene_feed.py`, `controller.py`):
  - **`build_terrain`:** tiles sorted by `(ti, tj)`, each `{"file": str(path), "ti": ti, "tj": tj}`; imports as `{"id": id, "files": [str(p) ...]}`.
  - **`View3DController.send_terrain()`** (public, also called from `_on_ready` after `_send_masks`):
    - gets `self._host.view3d_terrain()`;
    - `area = terrain_changed_area(self._last_terrain, message)`;
    - returns when `area is False`;
    - otherwise sends `{**message, "changed": list(area) if area else None}` and stores `message` in `self._last_terrain`.
    - Reset `self._last_terrain = None` wherever `_last_masks` is reset, so a restarted viewer gets everything.
  - **Validation:** `validate_terrain_message` refuses anything the viewer would refuse (same limits as Task 4). `send_terrain` logs and drops a refused message, which cannot happen with FlightCore's own data.

- [ ] **Step 8: `ground_height_lines`** says `Ground height: N m (terrain)`, because the height may now come from an import or an edit. Update any check that asserts the old text (grep `tests/` for `(DTED)`).

- [ ] **Step 9: Run the checks; they pass.**
Run:
- `python tests/check_terrain_editor_ui.py` → `TERRAIN_EDITOR_UI_OK`;
- `python tests/check_view3d_feed.py`, `python tests/check_layered_terrain.py`, `python tests/check_mask_builder.py`, `python tests/check_mask_ui.py`, `python tests/check_mask_detection.py` → each `_OK`.

Also run every `tests/check_*scenario*.py`; each must still pass with version 5.

- [ ] **Step 10: Commit**

```bash
git add fgcore/los/terrain_store.py fgcore/gui/terrain_edit_controller.py fgcore/los/mask_builder.py fgcore/mapping/scenario.py fgcore/gui/main_window.py fgcore/view3d/scene_feed.py fgcore/view3d/controller.py fgcore/gui/widgets/terrain_widgets.py tests/check_terrain_editor_ui.py tests/check_view3d_feed.py
git commit -m "feat(terrain): terrain store, edit controller, scenario v5 and terrain everywhere (E2 task 6)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

  Also add any check you updated in Step 8.

---

### Task 7: Import: text reader, import logic, dialog, menu

`Tools > Terrain > Import Terrain...` replaces Import DTED... It inspects the picked files with the converter, shows one dialog, checks the height reference, converts into a temporary folder renamed into place, and adds the import to the controller (spec 5.2–5.4).

**Files:**
- Create: `fgcore/los/terrain_text.py`
- Create: `fgcore/los/terrain_import.py`
- Create: `fgcore/gui/terrain_import_dialog.py`
- Modify: `fgcore/gui/main_window.py` (menu, `_on_import_terrain_requested`, Terrain Status lists imports and edits, Scenario Properties' terrain tuple)
- Test: `tests/check_terrain_import.py`

**Interfaces:**
- Consumes:
  - Task 5's job and result formats;
  - Task 6's `TerrainEditController.add_import` and `validate_import`'s entry format;
  - `fgcore.los.dted.import_dted_files`;
  - `VIEWER_EXE` from `fgcore/view3d/controller.py`.
- Produces:
  - **`terrain_text`:**

```python
MAX_POINTS = 5_000_000
@dataclass
class TextTable:
    header: list[str] | None      # column names when the first row isn't numbers
    rows: list[list[str]]         # the first 20 rows, for the dialog's preview
    delimiter: str | None         # ",", "\t" or None (whitespace)
    guess: dict                   # {"lat": i, "lon": i, "height": i} found from the header, or {}
    projected: bool               # the guessed columns are easting/northing (x/y), needing a coordinate system
def sniff_text(path) -> TextTable
def read_points(path, table: TextTable, columns: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]
    """(xs, ys, heights): lon/lat (or easting/northing), every row; ValueError naming the row number for a
    bad number, and ValueError past MAX_POINTS."""
def regular_grid(xs, ys, heights) -> tuple[np.ndarray, float, float, float] | None
    """(heights[rows north to south, cols], west, north, step) when the points form a full, evenly spaced
    grid with equal lat and lon spacing, else None."""
```

  - Header names (case-insensitive):
    - latitude: `lat`, `latitude`;
    - longitude: `lon`, `long`, `lng`, `longitude`;
    - height: `h`, `height`, `elev`, `elevation`, `alt`, `altitude`, `z`;
    - projected: `x`/`easting` and `y`/`northing`, which set `projected`.
  - **`terrain_import`:**

```python
class ConverterMissing(RuntimeError): ...
class ImportCancelled(RuntimeError): ...
def converter_path() -> Path | None          # env FC3D_EXE, else VIEWER_EXE, if the file exists
def run_job(job: dict, work: Path, progress=None, cancelled=lambda: False) -> dict
    """Writes work/job.json, runs `fc3d --terrain-job` (no window: CREATE_NO_WINDOW), feeds PROGRESS
    lines to progress(fraction, text), kills the process (by its own PID) when cancelled() turns True and
    raises ImportCancelled, and returns the parsed result. Raises ConverterMissing without the program."""
def inspect_files(paths, work, progress=None, cancelled=...) -> list[dict]   # one inspect entry per file
def reference_check(samples, terrain) -> tuple[float | None, float | None]
    """(median of sample height - terrain height over samples the terrain covers, suggested offset =
    -median rounded to 0.1 m) when |median| > 30 m (spec 5.3), else (median, None); (None, None) without
    covered samples. Never applied on its own."""
def needed_bytes(entries) -> int            # cols*rows*4 per file at the output spacing, + 10%
def finish_import(user_folder: Path, name: str, entries: list[dict], unit: str, offset_m: float,
                  srs: str | None, text_points=None, progress=None, cancelled=...) -> dict
    """Converts every file (or grids text points) into user_folder/imports/.tmp-<id>/, then renames that
    folder to imports/<id> and returns the import entry for TerrainEditController.add_import. Checks free
    disk space first (shutil.disk_usage) and raises OSError naming both numbers when short. Any failure or
    cancel removes the temporary folder. Source files are only read."""
```

- [ ] **Step 1: Write the check.** Create `tests/check_terrain_import.py`. It needs the built converter: `FC3D_EXE` from the environment, or `viewer3d/bin/fc3d.exe`. Without one, it runs only the parts that need no converter, prints `converter not found: converter parts skipped`, and still ends `TERRAIN_IMPORT_OK`.

  Task 11 runs it with the converter present. Its cases:
  - **Text:**
    - a CSV with a header `latitude,longitude,elevation` over a 20 × 20 regular grid gives `guess` right, and `regular_grid` gives the grid back exactly;
    - a header-less whitespace XYZ file of 500 scattered points gives `guess == {}` and `regular_grid is None`;
    - an `x,y,z` CSV gives `projected=True`;
    - row 7 holding `abc` gives `ValueError` mentioning `row 7`;
    - a file with `MAX_POINTS + 1` rows gives a `ValueError` mentioning 5,000,000. Generate it lazily, with `MAX_POINTS` patched to 1000 for speed.
  - **Formats** (converter): from one EHdr file made with `write_height_raster` (0.05° at 1 arc-second near 13.2, 77.5, holding the DTED height + 2 m, with a void square), the converter's `translate` action makes `GTiff`, `HFA` (.img), `AAIGrid` (.asc) and `SRTMHGT` (.hgt, a 1° cell; use an `N13E077.hgt` made by translating a 3601 × 3601 resample of the main checkout's DTED tile).
    - For each format, `inspect_files` then `finish_import` gives an import whose `HeightRaster` matches the source within 0.5 m at 50 posts;
    - the void square stays NaN;
    - `LayeredTerrain(base, [that import], {})` shows the base through the void.
  - **Feet and offset:** the GeoTIFF imported with `unit="ft"` and `offset_m=-10` gives `source × 0.3048 − 10` within 0.05 m.
  - **Missing coordinate system:** a GeoTIFF translated without SRS gives `refused == "no coordinate system"`, and the import succeeds with `srs="EPSG:4326"`.
  - **Ellipsoid:**
    - `reference_check` on samples 88 m above the base gives `(≈88, ≈−88)`;
    - on samples 3 m above, it gives `(≈3, None)`;
    - inspecting a file whose metadata says ellipsoid gives `vertical == "ellipsoid"`. Make it by `translate` of a GeoTIFF with metadata item `VERTICAL_DATUM=ellipsoid`; if GDAL does not carry it through, assert on `reference_check` alone and note it.
  - **Refusals:** each of the five reasons of Task 5 appears through `inspect_files` for a matching file.
  - **Cancel and leftovers:**
    - `finish_import` with `cancelled` turning True after the first `PROGRESS` raises `ImportCancelled`;
    - afterwards `imports/` holds no `.tmp-*` folder and no new import folder;
    - a failing file (the not-readable one) also leaves nothing behind;
    - free space below `needed_bytes` raises `OSError` (patch `shutil.disk_usage` to return 1 byte free) before anything is written.
  - **Timing:** import the 3601 × 3601 `.hgt` and print `import of a 3601 x 3601 file: N s (target 10 s)`. Assert N ≤ 10.
  - **Dialog (offscreen):**
    - `TerrainImportDialog` with two inspect entries shows two rows;
    - with a reference offset, it shows the warning and a "Use +88.0 m offset" button, which fills the offset field (it never fills it on its own);
    - the coordinate-system field shows only when an entry has no SRS and its numbers don't fit lat/lon.

- [ ] **Step 2: Run it; it fails.** Expected: `ModuleNotFoundError` for `fgcore.los.terrain_text`.

- [ ] **Step 3: Write `terrain_text.py` and `terrain_import.py`** to the interfaces above.
  - **Scattered text points:** `finish_import` writes them as float64 triples to `work/points.bin` and runs a `grid` job at a spacing of `max(1/10800°, 0.7 × median nearest-neighbour spacing)`, computed on a 2,000-point sample with numpy.
  - **Projected points** are converted to lat/lon by the converter: an extra `convert` of a temporary EHdr in the given SRS. If that is too awkward, grid in the projected SRS by passing `srs` in the grid job. Record which you chose in the report.
  - **Voids far from points:** after gridding, void every post whose 3 × 3 neighbourhood of 3-post cells holds no point (numpy bincount on cell indices) (spec 5.1 "voids where no points are nearby").
  - **Regular grids** are written directly with `write_height_raster`.
  - **Entry ids** come from `new_edit_id()`. File names inside the import folder are `0.flt`, `1.flt`, ... (with `.hdr`/`.prj`). `sources` keeps the original paths.

- [ ] **Step 4: Write `terrain_import_dialog.py`.** `TerrainImportDialog(entries, reference, parent)`:
  - **The table**, one row per file: name, format, area (`13.20–13.25° N, 77.50–77.55° E`), spacing in metres, height range, and the refusal in red when refused.
  - **Fields:**
    - Name (from the first file's stem);
    - Height unit (a combo, preset from the file's `unit`);
    - Height offset (a `QDoubleSpinBox`, ±10,000 m, 0.1 m steps);
    - Coordinate system (a line edit for `EPSG:xxxx` or a UTM zone like `43N`, turned into `EPSG:326xx`/`EPSG:327xx`), shown only as the spec says.
  - **The reference warning line** and its "Use offset" button. A second line warns when any entry says `vertical == "ellipsoid"`.
  - **Text files:** a column-picker row (three combos over the preview's columns) shows when the table has no complete guess, with the first rows in a small read-only table.
  - **Import/Cancel** buttons, a progress bar and a status line.
    - Import runs `finish_import` on a `QThread` worker, which reports through signals.
    - Cancel during conversion sets the cancel flag.
    - The dialog closes with `accept()` and returns the entry through `result_entry()`.

- [ ] **Step 5: MainWindow.**
  - **The `Tools > Terrain` menu**, in this order:
    - `Terrain Editor` (Task 8 connects it; add the action now, disabled, with tooltip "Arrives in the next task");
    - `Import Terrain...`;
    - `Download Region Scenery...`;
    - `Terrain Status...`.
  - **`_on_import_terrain_requested`:**
    1. a `QFileDialog.getOpenFileNames` filter of `Terrain files (*.tif *.tiff *.img *.asc *.hgt *.dem *.flt *.bil *.vrt *.csv *.txt *.xyz *.tsv *.dt0 *.dt1 *.dt2);;All files (*)`;
    2. DTED files (`.dt0`/`.dt1`/`.dt2`) go to the existing `_on_import_dted_requested` path, refactored to accept a list;
    3. the rest are inspected, with a wait cursor and a cancellable `QProgressDialog`;
    4. the dialog is shown, and on accept `self._terrain.add_import(entry)` is called;
    5. `ConverterMissing` shows: "Importing terrain needs the 3D viewer program (viewer3d/bin/fc3d.exe), which is missing. Editing terrain on the 2D map still works."
  - **Scenario Properties' terrain tuple** gets `self._on_import_terrain_requested` in place of the DTED import.
  - **`_on_terrain_status_requested`** adds the imports (name, on/off, files missing) and the number of edits in each save place to its text.

- [ ] **Step 6: Run the checks; they pass.**
Run: `$env:FC3D_EXE = "<worktree>\viewer3d\bin\fc3d.exe"; python tests/check_terrain_import.py`
Expected: the timing line, then `TERRAIN_IMPORT_OK`. Also run `python tests/check_terrain_editor_ui.py`.

- [ ] **Step 7: Commit**

```bash
git add fgcore/los/terrain_text.py fgcore/los/terrain_import.py fgcore/gui/terrain_import_dialog.py fgcore/gui/main_window.py tests/check_terrain_import.py
git commit -m "feat(terrain): Import Terrain: any GDAL raster or text points, height reference check (E2 task 7)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Terrain Editor panel

The dock that lists imports and edits, shows the selected row's numbers or a tool's starting values, and chooses where new edits are saved (spec 7.1).

**Files:**
- Create: `fgcore/gui/widgets/terrain_editor_panel.py`
- Modify: `fgcore/gui/main_window.py` (dock `terrainEditorDock`, closed by default; the `Terrain Editor` menu action; the status line)
- Test: `tests/check_terrain_editor_ui.py` (add `check_panel`)

**Interfaces:**
- Consumes: Task 6's `TerrainEditController` (every method and signal), and Task 2's `FIELDS`, `KIND_NAMES`, `base_width_m` and `validate_edit`.
- Produces:

```python
TOOLS = ("select", "hill", "ridge", "berm", "pit", "pad", "area", "brush", "point")
class TerrainEditorPanel(QWidget):
    tool_changed = Signal(str)                 # one of TOOLS; "select" when no drawing tool is active
    zoom_requested = Signal(object)            # (west, south, east, north) to show on the map
    def __init__(self, controller, terrain_source, parent=None)  # terrain_source() -> the composed terrain
    def tool(self) -> str
    def set_tool(self, tool: str) -> None
    def tool_values(self) -> dict              # the active tool's starting values, a new edit's fields
    def point_height_at(self, lat: float, lon: float) -> None   # Point tool: show the height there
    def set_mask_progress(self, done: int, total: int) -> None  # "Masks rebuilding (done of total)"; empty at 0 of 0
```

- [ ] **Step 1: Add `check_panel(tmp)` to `tests/check_terrain_editor_ui.py`** and call it from `__main__`. It builds a `MainWindow` (temporary database, DTED patched as in `check_main_window`) and asserts:
  - the dock `terrainEditorDock` exists and is hidden;
  - `Tools > Terrain` lists, in order, `Terrain Editor`, `Import Terrain...`, `Download Region Scenery...`, `Terrain Status...`;
  - triggering `Terrain Editor` shows the dock;
  - the panel's list has three top-level groups named `Imports`, `Everywhere`, `This scenario`, plus a grey line `DTED tiles in use: N`, where N equals `len(base.tiles)`;
  - `set_tool("hill")` emits `tool_changed("hill")`; the settings show the hill's starting values (height 50, top width 30, slope 25) and its base width line (`Base width: 244 m` for the defaults);
  - after `controller.add_edit(hill)` and a pump:
    - the edit's row sits under `This scenario`, with its check box ticked;
    - selecting the row shows its numbers;
    - typing `75` into Height and pressing Enter replaces the edit (the controller's edit has `height_m == 75`);
    - typing `95` into Slope is refused: the field turns red with the validation message as its tooltip, and the controller keeps 25;
  - the row's context menu has `Rename`, `Move up`, `Move down`, `Zoom to`, `Delete` and `Move to Everywhere`; triggering `Move to Everywhere` moves the row under `Everywhere`;
  - unticking the box disables the edit;
  - the `Save new edits to` radio buttons default to `This scenario`, and choosing `Everywhere` sets `controller.save_to`;
  - Undo and Redo buttons are enabled exactly when `can_undo`/`can_redo`;
  - Ctrl+Z and Ctrl+Y on the panel undo and redo;
  - the status label shows `Updating terrain...` while a bake runs, then `Masks rebuilding (k of n)` or nothing.

  Base width for the defaults is `30 + 2 × 50 / tan(25°) = 244.4` m, shown rounded to whole metres.

- [ ] **Step 2: Run it; `check_panel` fails** (no dock).

- [ ] **Step 3: Write `terrain_editor_panel.py`.** Top to bottom:
  1. **Tool row:**
     - checkable `QToolButton`s in one exclusive `QButtonGroup`: Select, Shape (with a `QMenu` of Hill, Ridge, Berm, Pit, Flat pad; the button shows the last picked shape), Area, Brush, Point;
     - then Undo and Redo, with standard `QStyle` icons and text tooltips.
  2. **The list:** a `QTreeWidget` with three group items and a check box per row.
     - Rows carry the edit or import id in `Qt.UserRole`.
     - Rebuild it on `lists_changed`, keeping the selection and scroll position.
     - Imports with missing files show `(files missing)` in grey.
     - Context menu as the check requires. Rename uses `QInputDialog`. Removing an import asks first with `QMessageBox.question` (spec 5.4).
     - A grey `QLabel` shows `DTED tiles in use: N`.
  3. **Settings:** a `QFormLayout` rebuilt for the selection.
     - **An edit:** one `QDoubleSpinBox` per `Field`, with range, unit suffix and the field's label. Changes apply on `editingFinished`:
       - build the new edit;
       - run `validate_edit`;
       - if it gives messages, mark the field red with the message as tooltip and don't apply;
       - else call `controller.replace_edit`.
     - Area and brush operations get a `QComboBox`. Area offers a `Flatten` button, which sets `operation = "set"` and `level_m = controller.level_inside(points, base)`.
     - Shapes show `Base width: N m` (from `base_width_m`).
     - **An import:** its files, area, spacing, unit and offset, read-only.
     - **A drawing tool with nothing selected:** the tool's starting values, kept per tool for the session. Brush shows radius, strength and operation; Point shows radius and the height under the last click.
  4. **Save new edits to:** two radio buttons, `Everywhere` and `This scenario`.
  5. **A status label:** controller `status_changed`, plus MainWindow's mask progress. MainWindow calls `panel.set_mask_progress(done, total)` from its mask-ready path; on `0 of 0` the label is empty.

  Shortcuts: `QShortcut(QKeySequence.Undo/Redo, self, context=Qt.WidgetWithChildrenShortcut)`. Every widget has a tooltip. Keep the layout compact: no group-box frames, 6 px spacing, as the E3 mask panel does.

- [ ] **Step 4: MainWindow.**
  - `self._add_dock("terrainEditorDock", "Terrain Editor", self._terrain_panel, Qt.RightDockWidgetArea, visible=False, scroll=True)`;
  - the menu action shows it with `_show_dock("terrainEditorDock")`;
  - the dock's `visibilityChanged` emits a new `MainWindow` signal `terrain_editing_changed(bool)`, which Tasks 9 and 10 use: outlines show only while the panel is open;
  - closing the dock sets the tool to `select`.

- [ ] **Step 5: Run the check; it passes.** `python tests/check_terrain_editor_ui.py` gives `TERRAIN_EDITOR_UI_OK`.

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/widgets/terrain_editor_panel.py fgcore/gui/main_window.py tests/check_terrain_editor_ui.py
git commit -m "feat(terrain): Terrain Editor panel (E2 task 8)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: 2D map tools and outlines

The terrain tools on the 2D map, with the gestures of spec 7.2, and the edits' outlines drawn thin with names while the panel is open.

**Files:**
- Create: `fgcore/gui/widgets/terrain_overlay.py`
- Modify: `fgcore/gui/widgets/map_view.py` (hooks only)
- Modify: `fgcore/gui/main_window.py` (connect panel ↔ overlay ↔ controller)
- Test: `tests/check_terrain_editor_ui.py` (add `check_map_tools`)

**Interfaces:**
- Consumes: Task 8's `TerrainEditorPanel.tool()`, `tool_values()`, `tool_changed` and `point_height_at`; Task 2's `edit_outline`, `edit_handle`, `move_edit` and `new_edit_id`; Task 6's controller.
- Produces:

```python
class TerrainOverlay(QObject):
    """The 2D map's terrain tools and outlines. MapView calls the four event hooks first; each returns True
    when it used the event (then MapView does nothing else with it)."""
    gesture_finished = Signal(str, list)        # tool, [[lat, lon], ...]
    edit_selected = Signal(object)              # edit id or None
    edit_moved = Signal(str, float, float)      # id, d_lat, d_lon
    def __init__(self, map_view)
    def set_active(self, on: bool) -> None      # outlines and tools only while the panel is open
    def set_tool(self, tool: str, radius_m: float = 0.0) -> None
    def set_outlines(self, outlines: list[dict]) -> None   # [{"id","name","selected","handle","lines"}]
    def mouse_press(self, event) -> bool; def mouse_move(self, event) -> bool
    def mouse_release(self, event) -> bool; def mouse_double_click(self, event) -> bool
    def key_press(self, event) -> bool          # Enter, Backspace, Esc, Delete
    def paint(self, painter) -> None            # called by MapView.paintEvent after the static layer
```

  The `gesture` of each tool:
  - `click` for hill, pit, pad and point;
  - `line` for ridge and berm;
  - `polygon` for area;
  - `brush` for brush;
  - `select` for select.

- [ ] **Step 1: Add `check_map_tools(tmp)`** to `tests/check_terrain_editor_ui.py`. It drives a `MainWindow`'s `MapView` with `QTest.mouseClick`/`mousePress`/`mouseMove`/`mouseRelease`/`keyClick` on the widget. These are Qt-synthesised events inside the offscreen app, not OS input. It asserts:
  - **Hill:** with the panel open and the Hill tool, a click at a pixel adds one hill whose `lat`/`lon` equal `map._to_latlon(pixel)` within 1e-9.
  - **Berm:**
    - three clicks, a Backspace, one more click, then Enter add a berm with 3 points;
    - Backspace removed the second;
    - a double-click finishes too.
  - **Area:** a polygon needs three points; Enter with two does nothing.
  - **Esc:**
    - during a berm, Esc drops the points and keeps the tool;
    - a second Esc returns the panel's tool to `select`.
  - **Brush:**
    - press, three moves and release add one brush edit with one stroke of at least 4 points and the panel's radius;
    - a second drag adds a second stroke to the same entry.
  - **Point:** a click calls `panel.point_height_at` and adds a point edit at that height + 0 (the user then edits the number).
  - **Select:**
    - a click on an edit's outline selects it (`controller.selected_id`);
    - dragging its handle by 50 px moves it by the matching lat/lon (`move_edit`);
    - Delete removes it.
  - **Panning:** with a drawing tool active, a right-button drag (MapView's pan button when a tool holds the left one), or a left drag that starts on no tool gesture (Select tool on empty map), still pans the map.
  - **Emitters:** clicking an emitter selects it as before when the tool is Select, and does not when a drawing tool is active.
  - **Closing the panel:** outlines are not drawn (`overlay.set_active(False)`; `paint` draws nothing), and clicks behave exactly as before E2.

- [ ] **Step 2: Run it; it fails.**

- [ ] **Step 3: Write `terrain_overlay.py`, and hook it into `map_view.py`.**
  - **In `MapView`:** `self.terrain_overlay = TerrainOverlay(self)` in `__init__`. The first line of `mousePressEvent`, `mouseMoveEvent`, `mouseReleaseEvent`, `mouseDoubleClickEvent` and `keyPressEvent` is `if self.terrain_overlay.<hook>(event): return`. `paintEvent` calls `self.terrain_overlay.paint(painter)` after the static layer and before the hover text.
  - **`_any_armed()`** also returns True when the overlay has a drawing tool, so `disarm_all` (Esc, scenario close) resets it through a new `TerrainOverlay.cancel()`.
  - **Gestures:**
    - clicks under 4 px of movement count as clicks;
    - **brush** records `_to_latlon` on every move at least 3 px from the last point, and finishes on release;
    - **double-click:** a click within `_MARKER_HIT_RADIUS_PX` of the previous point is ignored (the same double-click guard the route builder uses), and the double-click event finishes the line.
  - **Drawing** with `QPainter`:
    - outlines 1.5 px, white with a 1 px dark halo (two strokes), names in 9 pt at the handle, the selected edit in the highlight colour;
    - the gesture in progress dashed;
    - the brush circle at the cursor, its radius in pixels from metres at the cursor's latitude.
  - **Hit test for Select:** the nearest outline segment within 6 px, or the handle within 8 px.
  - **MainWindow connections:**
    - `gesture_finished(tool, points)` → `_on_terrain_gesture(tool, points)`. It builds the edit from `panel.tool_values()` and adds it with `controller.add_edit`, or `controller.add_stroke` for a brush. It is shared with Task 10's 3D gestures.
    - `edit_selected` → `controller.select`;
    - `edit_moved` → `controller.move_edit`;
    - `controller.lists_changed` → `overlay.set_outlines(self._terrain_outlines())`. `_terrain_outlines` builds the list from `edit_outline`/`edit_handle` for every enabled edit, both lists. Task 10 uses the same list for the viewer.
    - `panel.tool_changed` → `overlay.set_tool`;
    - `terrain_editing_changed` → `overlay.set_active`.
  - **Building an edit from a gesture:**
    - `click` gives `{"lat", "lon"}` for hill, pit, pad and point (point: `height_m` = ground height there);
    - `line` gives `{"points"}`; `polygon` gives `{"points"}`;
    - `brush` gives a stroke `{"path": points, "radius_m", "operation", "strength", "level_m"}`, where `level_m` is the ground height at the first point for `flatten`, else `None`;
    - an id from `new_edit_id()`, `name` = `KIND_NAMES[kind]` plus a number one higher than any existing edit of that kind, `enabled=True`.
    - An edit refused by `validate_edit` (too large, for example) is not added; its message shows in the panel's status line.

- [ ] **Step 4: Run the check; it passes.** Also run `python tests/check_map_view.py` if it exists, plus every other `tests/check_*map*.py`, to confirm nothing changed without the panel.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/terrain_overlay.py fgcore/gui/widgets/map_view.py fgcore/gui/main_window.py tests/check_terrain_editor_ui.py
git commit -m "feat(terrain): terrain tools and outlines on the 2D map (E2 task 9)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: 3D tools and outlines

The same tools and outlines in the 3D View (spec 7.2, 8.1). FlightCore sends `terrain_ui` while the panel is open. The viewer draws the outlines draped on the ground, runs the gestures, and sends `terrain_gesture`, `terrain_select`, `terrain_move` and `terrain_key`. FlightCore turns them into the same controller calls as the 2D map.

**Files:**
- Create: `viewer3d/src/terrain_edit.h`, `viewer3d/src/terrain_edit.cpp` (fc3d)
- Modify: `viewer3d/src/messages.h`, `viewer3d/src/messages.cpp` (`TerrainUiMsg`, `makeTerrainGesture`, `makeTerrainSelect`, `makeTerrainMove`, `makeTerrainKey`)
- Modify: `viewer3d/src/app.h`, `viewer3d/src/app.cpp` (`TerrainEditHandler` before `EditHandler` in the handler list)
- Modify: `viewer3d/src/selftest.cpp` (`checkTerrainTools`), `viewer3d/CMakeLists.txt`
- Modify: `fgcore/view3d/scene_feed.py` (`build_terrain_ui`, `validate_terrain_gesture`)
- Modify: `fgcore/view3d/controller.py` (send `terrain_ui`, route the four messages)
- Modify: `fgcore/gui/main_window.py` (`view3d_terrain_ui()`, `view3d_terrain_gesture/select/move/key`)
- Modify: `tests/fake_fc3d.py` (mode `terrain`)
- Test: `viewer3d/tests/test_messages.cpp`, `tests/check_view3d_feed.py`, `tests/check_view3d_link.py`

**Interfaces:**
- Consumes: Task 9's `_on_terrain_gesture` and `_terrain_outlines`; Task 8's panel tool; Task 4's message parsing and `TerrainLayers`.
- Produces, the messages exactly:
  - **FlightCore → viewer:**
    `{"type": "terrain_ui", "active": bool, "tool": {"gesture": "click"|"line"|"polygon"|"brush"|"select", "radius_m": number}, "outlines": [{"id": str, "name": str, "selected": bool, "handle": [lat, lon], "lines": [{"closed": bool, "points": [[lat, lon], ...]}]}]}`
  - **Viewer → FlightCore:**
    - `{"type": "terrain_gesture", "tool": "click"|"line"|"polygon"|"brush", "points": [[lat, lon], ...]}`;
    - `{"type": "terrain_select", "id": str | null}`;
    - `{"type": "terrain_move", "id": str, "from": [lat, lon], "to": [lat, lon]}`;
    - `{"type": "terrain_key", "key": "Delete"|"Undo"|"Redo"}`.
  - **Limits:** at most 2,000 points in a gesture, 500 outlines and 2,000 points per line. Lat/lon are finite and in range.
  - **MainWindow:**
    - `view3d_terrain_ui() -> dict`;
    - `view3d_terrain_gesture(message)`, `view3d_terrain_select(message)`, `view3d_terrain_move(message)` and `view3d_terrain_key(message)` each raise `EditRejected` with a reason for a bad message.

- [ ] **Step 1: Write the failing tests.**
  - **Catch2 (`test_messages.cpp`):**
    - `terrain_ui` parses, with every field;
    - a refused case for each limit and for a bad `gesture` name;
    - `makeTerrainGesture`, `makeTerrainSelect` (also with no id, giving `null`), `makeTerrainMove` and `makeTerrainKey` produce JSON that round-trips through nlohmann with the exact field names above.
  - **`check_view3d_feed.py`:**
    - `build_terrain_ui(active, tool, radius_m, outlines)` maps each panel tool to its gesture (hill, pit, pad, point give `click`; ridge, berm give `line`; area gives `polygon`; brush gives `brush`; select gives `select`);
    - `validate_terrain_gesture` refuses an unknown tool, a non-list `points`, 2,001 points, `lat = 91` and NaN, each with a message naming the field;
    - for `click`, it requires exactly 1 point; `line` 2 or more; `polygon` 3 or more; `brush` 1 or more.
  - **`check_view3d_link.py`:** with `FAKE_FC3D_MODE=terrain`, the fake viewer sends:
    - one `terrain_gesture` (click at 13.335, 77.61, while the panel's tool is Hill);
    - one `terrain_select` with the new edit's id;
    - one `terrain_move` by +0.001° lat;
    - one `terrain_key` Undo;
    - one malformed gesture.

    The controller then ends with one hill at 13.335/77.61 (the move was undone). The malformed gesture is logged and the panel status shows `Not applied: ...`. The fake's record file shows that `terrain` and `terrain_ui` messages were received after `ready`.

    The fake needs the id of the new edit: it reads it from the `terrain_ui` outlines it records. In `terrain` mode it waits for a `terrain_ui` with one outline before sending select.

- [ ] **Step 2: Run them; they fail.**

- [ ] **Step 3: Implement the Python side.**
  - **`View3DController`:**
    - `send_terrain_ui()` sends `self._host.view3d_terrain_ui()` when its text changed. It is called from the scene tick and from `_on_ready`, and right away on `lists_changed` and `tool_changed`; MainWindow calls it.
    - `_on_message` routes the four new types to the host. For an `EditRejected`, it sets the panel status `Not applied: ...` and resends `terrain_ui`.
  - **MainWindow:**
    - `view3d_terrain_gesture` validates, then calls `_on_terrain_gesture(message["tool"] mapped back to the panel's current tool, points)`. A gesture whose tool doesn't match the panel's current tool's gesture is refused with `EditRejected("the tool changed")`.
    - `select` calls `controller.select(id)`. An unknown id gives `EditRejected`.
    - `move` calls `controller.move_edit(id, to - from)`.
    - `key` calls `delete_edit(selected)`, `undo()` or `redo()`.
  - **`view3d_terrain_ui()`** gives `active` = the panel is open, `tool` from the panel, and `outlines` from `_terrain_outlines()`.

- [ ] **Step 4: Implement the viewer side.**
  - **`TerrainEditHandler`** (an `osgGA::GUIEventHandler`, first in the handler list, ahead of `EditHandler`):
    - While `active` is false, or the gesture is `select` with nothing under the mouse, it returns false, so the camera and emitter clicks work as today.
    - **Clicks** use `kClickTolerancePx = 4`, like `edit.cpp`. The ground point comes from `terrainAt(view, x, y)`, as `edit.cpp` finds it.
    - **`click`:** one point, sent on release.
    - **`line`/`polygon`:**
      - points are collected on clicks;
      - a double-click or Enter sends, with the minimum point counts above;
      - Backspace removes the last point;
      - Esc first drops the points; with no points, it sends nothing and returns false, so FlightCore's existing Esc handling applies. The panel's Esc → Select happens on the FlightCore side when the `key` message `Esc` arrives with no gesture in progress: extend `KeyForwarder`'s forwarding to send Esc as today, and have MainWindow's existing Esc path call `panel.set_tool("select")` when the panel is open.
    - **`brush`:** press, then drag records ground points at least 3 px apart; release sends.
    - **`select`:**
      - a click within 8 px (in screen space) of an outline line or handle sends `terrain_select` for it, or `null` on empty ground (then returns false);
      - dragging a handle moves the outline's drawing live and sends `terrain_move` on release;
      - Delete sends `terrain_key` Delete.
    - **Ctrl+Z and Ctrl+Y** send `terrain_key` Undo and Redo while `active`.
    - A drag that is not part of the gesture (right or middle button, or left on empty ground with Select) returns false, so the camera moves.
  - **Outlines:**
    - `osgEarth::FeatureNode` lines with `AltitudeSymbol::CLAMP_TO_TERRAIN` and `TECHNIQUE_DRAPE` (or `GPU`; choose by the headers, as overlays.cpp drapes rings);
    - 2 px, white with a dark outline; the selected one in the highlight colour;
    - names as `LabelNode`s at the handles, decluttered like the existing labels;
    - the gesture in progress dashed;
    - the brush circle follows the mouse on the ground.
    - Rebuild the outline nodes only when the `terrain_ui` outlines change (compare the parsed message).
  - **If the viewer closes during a gesture**, nothing is sent and nothing is kept (spec 9). FlightCore keeps only finished edits.

- [ ] **Step 5: Add the viewer self-test `checkTerrainTools`.**
  - Apply a `terrain_ui` with `active = true` and gesture `click`;
  - inject a click through the handler, with synthesized `osgGA::GUIEventAdapter` events (the way `checkEdits` already does);
  - assert that the sender got one `terrain_gesture` with one point within 5 m of the clicked ground point;
  - repeat for `line` (3 clicks and Enter) and for `select`, dragging a handle to give one `terrain_move`;
  - with `active = false`, the same click sends nothing and the camera's existing click handling runs;
  - render 2 s with one outline of each kind and save `<png stem>_e2_outlines.png`. Look at it with the Read tool: the lines lie on the ground, with no z-fighting gaps.

- [ ] **Step 6: Build, run `fc3d_tests` and the self-test, and copy the viewer to `viewer3d/bin`.** Expected: all tests pass and `SELFTEST_OK`.

- [ ] **Step 7: Run the Python checks.** `python tests/check_view3d_feed.py`, `python tests/check_view3d_link.py`, `python tests/check_view3d_panel.py` and `python tests/check_terrain_editor_ui.py` each end `_OK`. `check_view3d_embed.py` needs the built viewer: run it now that `viewer3d/bin` holds it.

- [ ] **Step 8: Commit**

```bash
git add viewer3d/src/terrain_edit.h viewer3d/src/terrain_edit.cpp viewer3d/src/messages.h viewer3d/src/messages.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.cpp viewer3d/CMakeLists.txt viewer3d/tests/test_messages.cpp fgcore/view3d/scene_feed.py fgcore/view3d/controller.py fgcore/gui/main_window.py tests/fake_fc3d.py tests/check_view3d_feed.py tests/check_view3d_link.py
git commit -m "feat(viewer3d): terrain tools and outlines in the 3D View (E2 task 10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Timing, regression and installer checks

Measures every target of spec section 10, proves that results are unchanged with no layers, and makes the installed copy's self-check run one import.

**Files:**
- Create: `tests/check_e2_timing.py`, `tests/e2_regression_probe.py`
- Modify: `installer/selfcheck.py` (`check_terrain_import`)
- Modify: `tests/check_installer_selfcheck.py`
- Modify: `installer/build.py` only if `tests/data/e2_fixture*` is not shipped already (check the bundle manifest the build writes)

**Interfaces:**
- Consumes: everything above.
- Produces: `selfcheck.check_terrain_import(app_dir) -> list[tuple[str, bool, str]]` (same shape as `check_viewer3d`).

- [ ] **Step 1: Write `tests/check_e2_timing.py`.** It prints one line per target in the form `<what>: <number> <unit> (target <target>)`, and asserts each one. It uses the real DTED and a temporary database.
  1. **Bake of a 5 km edit:** an area polygon 5 km across, with `bake_edits` timed 5 times; the median must be ≤ 150 ms.
  2. **Release to new ground in 3D:**
     - with the built viewer (`viewer3d/bin/fc3d.exe` or `FC3D_EXE`), run its self-test and read the `terrain_apply` milliseconds from its output;
     - add the bake median from item 1;
     - the sum must be ≤ 500 ms.
     - Without the viewer, print `skipped (no viewer)`. Task 11 Step 4 runs it with the viewer.
  3. **Longest GUI stall:**
     - a MainWindow with 64 ground emitters spread over 100 km, on the LOS tick;
     - a `QTimer` at 5 ms records the largest gap between its ticks over 3 s, while 10 edits are added 200 ms apart, through the controller;
     - the largest gap minus the baseline largest gap (the same 3 s without edits) must be ≤ 50 ms.
  4. **Rebuild 64 masks:**
     - after the last change, the time until all 64 `_az_el_masks` exist;
     - minus the 1 s hold, it must be ≤ 6 s.
  5. **Detection tick with layers:**
     - median time of `_update_los_readings` over 50 ticks with 64 emitters, 50 edits (small hills spread over the area) and 2 imports (two `write_height_raster` files of 0.2° each over the area), masks ready;
     - against the same scene without layers;
     - the ratio must be ≤ 1.25.
  6. **Detection tick without layers:**
     - the same median against the E1 baseline recorded in `tests/check_e3_timing.py` (LOS 33.91 ms);
     - re-measure the baseline in the same run, alternating 5 times;
     - the difference must stay within the run-to-run spread, which the check prints.
  7. **Viewer frame:** from the self-test's `timeTerrainLayers` line; the difference must be ≤ 1.0 ms.
  8. **Import of one 3601 × 3601 file:** run the `.hgt` case from `check_terrain_import.py` (import its helper); it must be ≤ 10 s.

  It ends with `E2_TIMING_OK`. A missed target fails the check, and its number is printed before the assertion.

- [ ] **Step 2: Regression check against the pre-E2 code.** Create `tests/e2_regression_probe.py`. Given a repository root as its first argument, it:
  1. puts that root first on `sys.path`;
  2. builds a `MainWindow` with a temporary database and the main checkout's DTED;
  3. loads each of `scenarios/Scenario1.json` and `scenarios/Scenario2.json` (and every other `scenarios/*.json`) plus one synthetic scenario: 20 ground emitters spread over the DTED area, each with a tracking radar, built the way `tests/check_e3_timing.py` builds its emitters;
  4. sets a fixed SUT sample, the way `check_e3_timing.py` sets `_last_sut_sample`;
  5. waits until every ground emitter's horizon mask is ready (processing Qt events, at most 30 s);
  6. runs `_update_los_readings` 5 times;
  7. prints one JSON line with every emitter/attachment/target reading: `visible`, `detection_probability`, `blocking_point` and `blocking_height_m`, with floats written by `repr`.

  In `check_e2_timing.py`, add `check_regression()`:
  - run the probe on this tree (no imports or edits: a fresh temporary database has none);
  - run it on the pre-E2 code, from `git worktree add --detach <tmp> $(git merge-base HEAD master)`, with the probe file copied there; remove that worktree afterwards with `git worktree remove --force <tmp>` (a temporary worktree this check made itself);
  - assert that the two JSON lines are identical.

  This proves spec 11's regression rule: with no imports or edits, every saved scenario gives exactly the same results as before E2.

- [ ] **Step 3: Installer self-check.**
  - **`installer/selfcheck.py`:** `check_terrain_import(app_dir)`:
    - write a 0.05° EHdr file with `write_height_raster` into a temp folder;
    - run an inspect job, a convert job and a 200-point grid job through `app_dir/viewer3d/bin/fc3d.exe --terrain-job` (the same job format as Task 5);
    - pass when all three return `ok`, and the converted file reads back within 0.5 m;
    - the grid job proves that qhull is bundled (spec risk 13.4).
    - Add it to the list of checks the installed copy runs.
  - **`tests/check_installer_selfcheck.py`:** after the existing real-viewer part, run `check_terrain_import(real_app)` with the same junctions and assert it passes. When the viewer isn't built, print that it was skipped, as the existing part does.

- [ ] **Step 4: Run the full suite against the built viewer.** With `viewer3d/bin` holding Task 10's build, run every check this plan touched or added, then the whole `tests/check_*.py` set. Use a loop that runs each file and prints its last line; report any that doesn't end `_OK`.
  - Run `ctest` in the build folder.
  - Run the viewer self-test.
  - Write all the timing numbers into the report.
  - Known flakiness: a timing check may miss on a loaded machine. Rerun it once; report both numbers.

- [ ] **Step 5: Commit**

```bash
git add tests/check_e2_timing.py tests/e2_regression_probe.py installer/selfcheck.py tests/check_installer_selfcheck.py
git commit -m "test(terrain): E2 timing targets, no-layer regression, installer import check (E2 task 11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

  Add `installer/build.py` if it changed.

---

### Task 12: Documents

**Files:**
- Create: `certification/code_walkthrough/` records for:
  - `fgcore/los/height_raster.py`, `layered_terrain.py`, `terrain_edits.py`, `terrain_store.py`, `terrain_text.py`, `terrain_import.py`;
  - `fgcore/gui/terrain_edit_controller.py`, `terrain_import_dialog.py`;
  - `fgcore/gui/widgets/terrain_editor_panel.py`, `terrain_overlay.py`;
  - `viewer3d/src/terrain_tiles`, `terrain_layer`, `terrain_job`, `terrain_edit`.
- Modify:
  - `certification/code_walkthrough/INDEX.md`;
  - the existing walkthrough records of `terrain_mask.py`, `engine.py`, `dted.py`, `mask_builder.py`, `scenario.py`, `scene_feed.py`, `controller.py`, `messages`, `app`, `selftest`, `main_window.py` and `map_view.py` (a short "E2 changes" section each);
  - `progress/HOW_TO_USE.md`, `INSTALL.md`, `progress/PROGRESS_LOG.md`.

- [ ] **Step 1: Walkthrough records.** Copy the structure of an existing record in `certification/code_walkthrough/`: read two of them first and match their headings, depth and DO-178C wording. Each new record covers:
  - purpose;
  - inputs and outputs;
  - every public function and class, with what it does and how;
  - error handling;
  - the checks that cover it.

  Add one INDEX row per new record, in INDEX's existing format.

- [ ] **Step 2: HOW_TO_USE.** Add a "Terrain Import and Editing" section:
  - opening the Terrain Editor;
  - importing a file, with the height reference warning explained (GPS heights about 85–90 m off in Karnataka);
  - one short example per tool: hill, ridge/berm, pit, flat pad, area (with Flatten), brush, point, select/move/delete;
  - the two save places;
  - undo/redo;
  - the FlightGear limit: the aircraft can fly through a hill added here.

  Update the Tools menu description, where Import DTED... became Import Terrain...

- [ ] **Step 3: INSTALL.md.** Say what `terrain_user/` holds (`terrain.json`, `imports/`, `baked/`). Say to copy it beside the database when moving to another PC; `baked/` may be left out, because it is rebuilt.

- [ ] **Step 4: PROGRESS_LOG.** Add an entry for E2 with:
  - what was built;
  - every timing number from Task 11, with each missed target reported as its number;
  - the risk results from Tasks 4 and 5 (redraw milliseconds, fallback used or not, void edges, the detail ranges, gridding);
  - the pictures looked at;
  - every plan ruling and every deviation from this plan, with its reason.

- [ ] **Step 5: Commit**

```bash
git add certification/code_walkthrough progress/HOW_TO_USE.md INSTALL.md progress/PROGRESS_LOG.md
git commit -m "docs(terrain): E2 walkthrough records, HOW_TO_USE, INSTALL and progress log (E2 task 12)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
