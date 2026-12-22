# Code Walkthrough: `fgcore/gui/terrain_edit_controller.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 600 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 6 and 7.3. `TerrainEditController` owns the terrain imports and the elevation edits for `MainWindow`. It holds the imports list and the "Everywhere" edits (both saved in `terrain_user/terrain.json` through `TerrainStore`), the "This scenario" edits (saved in the scenario file; `MainWindow` loads and reads them through `set_scenario_edits` / `scenario_edits`), and an undo and a redo stack of (everywhere, scenario) snapshots, at most `UNDO_DEPTH = 100` deep. Because every edit dict is immutable, a snapshot is two tuples of references.

**How a change reaches the terrain.** Every change calls `_schedule()`, which builds the terrain below the edits on the GUI thread (base plus enabled imports) and hashes it, then queues one job on a single-worker pool. The worker bakes the edits (`bake_edits`), opens the tiles, reads each tile's written box (`layered_terrain.written_info`, so the GUI thread's line-of-sight checks find it ready) and sends the result back by a queued signal tagged with a generation number. `_on_baked` (GUI thread) drops a result whose generation is not the newest, otherwise swaps in a new `LayeredTerrain` and emits `terrain_changed` with the area that changed. A failed bake keeps the old terrain and reports the reason.

`compose(base)` is what `MainWindow._get_elevation_grid` returns: the plain base while nothing is on (so today's path is untouched), else the newest `LayeredTerrain` over that same base object. An old `LayeredTerrain` is never closed (closing would close the shared base).

**Signals.** `lists_changed` (any list, the selection or the undo/redo state), `terrain_changed(bounds)` (new tiles are in use; bounds (w, s, e, n) or `None` for all), `status_changed(text)` ("Updating terrain...", "" or an error line), `scenario_modified` (a "This scenario" edit changed).

## 2. Walkthrough

### 2.1 State and helpers (lines 47-200)

`__init__` (61) loads the store and starts the start-up deletions. `_enabled`, `_import_rasters` (cached `HeightRaster`s per import, `None` when a file is missing), `_usable_imports`, `_import_sig`, `_signature` (the import list and each enabled edit minus its name; a rename never bakes) and `_has_layers` work out what the terrain depends on. `_status` (137) keeps a `terrain.json` save failure at the end of every status line until a later save succeeds; `save_problem` (144) lets a panel built later show it; `_save` (148) writes `terrain.json` and never raises. `_import_dir` (159) resolves `imports/<id>` and raises `ValueError` unless it lies strictly inside `imports/`, the only folder the controller ever deletes; `_finish_deletions` (168) removes folders an earlier `remove_import` could not delete. `find` (187), `_check` (195), `_lists` (201), `_apply` (205), `_change` (218; pushes the old snapshot, clears redo) and `_replace_in_place` (225) are the common paths.

### 2.2 Editing API (lines 237-360)

`select`, `add_edit` (validates, adds to the save place `scenario` or `everywhere`, selects), `add_stroke` (adds to the selected brush entry when it is in the save place, else to a new brush entry; each stroke is one undo step), `replace_edit`, `delete_edit`, `move_edit`, `move_to` (to the other list), `reorder`, `set_enabled`, `rename` (no bake), `can_undo`/`can_redo`, `undo`, `redo`, `set_scenario_edits` (a scenario was loaded: validates every edit, refuses duplicate ids with `ValueError` and changes nothing, clears undo and redo, does not mark the scenario modified) and `scenario_edits` (a copy for the scenario file).

### 2.3 Imports (lines 360-430)

`add_import` (366; at the top of the list, so it wins), `remove_import` (374; deletes `imports/<id>`, or lists the folder under `delete_later` when Windows refuses, and closes cached rasters only when no bake is in flight), `set_import_enabled`, `rename_import`, `move_import`, `import_missing` (a file is gone: the import is skipped and marked), `enabled_import_files` (the 3D View's terrain message).

### 2.4 Compose, bake and pruning (lines 429-575)

`compose` (429), `tiles_in_use` (453), `_schedule` (459), `_work` (484, worker thread; always ends by emitting `_baked`), `_on_baked` (500), `_changed_bounds` (519; `None` when the imports or the base changed, else the union of `edit_bounds` of every edit added, removed or changed), `_union` (536), `_prune` (541; after the first successful bake, deleting baked files of other scenarios (plan ruling 12), and later only when the folder passes 1 GB), `retry` (556), `wait_idle` (560; for checks), `shutdown` (570).

### 2.5 `level_inside(points)` (575)

The mean ground height inside a polygon over a 1/3 arc-second grid (coarser for a huge polygon), for the panel's Flatten button. It measures the ground without any edit (base plus enabled imports, nothing baked), so the level is the natural ground wherever the area sits.

## 3. Error handling

An invalid edit or import raises `ValueError` listing every problem and changes nothing. A failed bake keeps the previous terrain and shows the reason; `retry` bakes again. A save failure is logged, kept and shown but never raised (the lists stay in memory). A result from an older generation is dropped (its rasters closed). A folder that Windows will not delete is retried at the next start-up.

## 4. Known limitations

- Flatten of an area that overlaps another edit levels to the natural ground, not to that edit (documented in `level_inside`).
- Edits on a DTED-edge or void tile still pay osgEarth's first read in the viewer (see `view3d_dted_earth.md`).
- The bake pool has one worker, so a long bake delays the next one; the generation number makes sure only the newest result is used.

## 5. Verification

`tests/check_terrain_editor_ui.py` (`TERRAIN_EDITOR_UI_OK`): `check_controller` (every list operation, undo and redo depth, bake results), `check_scenario_versions`, `check_main_window` (temporary `db_path`), `check_fix_round_1` (save failure shown, a remove during a bake with a deterministic hold that fails if the close-always bug returns, unsafe ids never deleted, atomic scenario save). `tests/check_e2_timing.py` times the bake (about 41 ms for 5 km) and the rebuild.
