# Code Walkthrough: `fgcore/gui/terrain_edit_controller.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 685 (`wc -l`, at master d24a01a2)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 6 and 7.3. `TerrainEditController` owns the terrain imports and the elevation edits for `MainWindow`. It holds the imports list and the "Everywhere" edits (both saved in `terrain_user/terrain.json` through `TerrainStore`), the "This scenario" edits (saved in the scenario file; `MainWindow` loads and reads them through `set_scenario_edits` / `scenario_edits`), and an undo and a redo stack of (everywhere, scenario) snapshots, at most `UNDO_DEPTH = 100` deep. Because every edit dict is immutable, a snapshot is two tuples of references.

**How a change reaches the terrain.** Every change calls `_schedule()`, which builds the terrain below the edits on the GUI thread (base plus enabled imports) and hashes it, then queues one job on a single-worker pool. The worker bakes the edits (`bake_edits`), opens the tiles, reads each tile's written box (`layered_terrain.written_info`, so the GUI thread's line-of-sight checks find it ready) and sends the result back by a queued signal tagged with a generation number. `_on_baked` (GUI thread) drops a result whose generation is not the newest, otherwise swaps in a new `LayeredTerrain` and emits `terrain_changed` with the area that changed. A failed bake keeps the old terrain and reports the reason; the reason is kept as state (`_bake_error`, read through `bake_error()`) until a new bake starts, so the panel can show its Retry button.

**One id, one list.** Every list change goes through `_apply`, which first runs `_without_shared_ids`: a "This scenario" edit whose id is also in Everywhere is always dropped (Everywhere's copy wins, whatever the two copies' fields), so no edit is baked twice, and the user is told once in the status line.

**Removing an import.** A removed import's files are closed and deleted only once a terrain built without it is in use (`_finish_removals`, called from `_on_baked`), never while the terrain in use, a running bake or a mask build may still read them.

`compose(base)` is what `MainWindow._get_elevation_grid` returns: the plain base while nothing is on (so today's path is untouched), else the newest `LayeredTerrain` over that same base object. An old `LayeredTerrain` is never closed (closing would close the shared base).

**Signals.** `lists_changed` (any list, the selection or the undo/redo state), `terrain_changed(bounds)` (new tiles are in use; bounds (w, s, e, n) or `None` for all), `status_changed(text)` ("Updating terrain...", "" or an error line), `scenario_modified` (a "This scenario" edit changed).

## 2. Walkthrough

### 2.1 State and helpers (lines 47-232)

`__init__` (66) loads the store (its `problem` line, for example the number of invalid entries dropped, is kept for `MainWindow` to show at start-up), sets up the state and runs the start-up deletions. `_enabled`, `_import_rasters` (108; cached `HeightRaster`s per import, `None` when a file is missing; a miss is cached too, so a missing import is warned about once, and misses are forgotten at the next import change), `_usable_imports`, `_import_sig`, `_signature` (the import list and each enabled edit minus its name; a rename never bakes) and `_has_layers` work out what the terrain depends on.

`_status` (150) emits the status line: the given text, then each kept message that is set, joined by spaces: the last bake failure (`_bake_error`, until a new bake starts), the last `terrain.json` save failure (`_save_error`, until a save succeeds) and a one-off notice (`_notice`, until the next edit change, undo or redo). Because these are state, a later status such as a save's `""` cannot wipe them. `bake_error` (158) gives the current bake failure (the panel shows Retry while it is set); `save_problem` (162) lets a panel built later show a save failure; `_save` (166) writes `terrain.json` and never raises. `_import_dir` (177) resolves `imports/<id>` and raises `ValueError` unless it lies strictly inside `imports/`, the only folder the controller ever deletes; `_finish_deletions` (186) removes, at start-up, the folders listed under `delete_later`.

`find` (205), `_check` (213), `_lists` (219), `_without_shared_ids` (224; returns the scenario list without any edit whose id is in Everywhere, and how many were dropped), `_apply` (233; runs `_without_shared_ids` and, when it dropped something, logs a warning and sets the notice "N scenario edit(s) were already in Everywhere, so the scenario copy was left out (the Everywhere edit is used)"; then saves `terrain.json` when Everywhere changed, emits `scenario_modified` when the scenario list changed, emits `lists_changed` and schedules a bake), `_change` (254; clears the notice, pushes the old snapshot, clears redo) and `_replace_in_place` (263) are the common paths.

### 2.2 Editing API (lines 275-401)

`select`, `add_edit` (validates, refuses an id already in either list, adds to the save place `scenario` or `everywhere`, selects), `add_stroke` (adds to the selected brush entry when it is in the save place, else to a new brush entry; each stroke is one undo step), `replace_edit`, `delete_edit`, `move_edit`, `move_to` (to the other list), `reorder`, `set_enabled`, `rename` (no bake), `can_undo`/`can_redo`, `undo` and `redo` (each clears the notice, then restores both lists from one snapshot through `_apply`), `set_scenario_edits` (378; a scenario was loaded or started: validates every edit and refuses duplicate ids within the list with `ValueError`, changing nothing; otherwise clears undo, redo and the notice and applies the lists through `_apply`, so an id also in Everywhere is dropped there. It emits `scenario_modified` like any change, so callers that load a file reset the modified flag afterwards) and `scenario_edits` (a copy for the scenario file).

### 2.3 Imports (lines 403-497)

`_imports_changed` (403; forgets cached misses, saves, signals, schedules a bake), `add_import` (411; at the top of the list, so it wins), `remove_import` (419), `_finish_removals` (438), `set_import_enabled`, `rename_import`, `move_import`, `import_missing` (a file is gone: the import is skipped and marked), `enabled_import_files` (the 3D View's terrain message).

`remove_import` first refuses an unsafe id (`_import_dir`), then takes the import off the list, puts it with its cached rasters on `_pending_removals`, lists `imports/<id>` under `delete_later` and saves `terrain.json` at once (so a crash still has the folder deleted at the next start-up), and schedules the rebake. Its files are not touched yet. When no bake is in flight (`_inflight == 0`: the import was off, or there is no base yet), `_finish_removals` runs at once. `_finish_removals` closes each pending import's rasters and deletes its folder; a deleted folder is taken off `delete_later`, and a folder Windows refuses to delete (a file still mapped, for example by the 3D View) stays listed and is deleted at the next start-up.

### 2.4 Compose, bake and pruning (lines 498-645)

`compose` (498), `tiles_in_use` (522), `_schedule` (528; clears `_bake_error`, since a new bake is the retry, and emits "Updating terrain..."; when the last layer was just switched off it emits `terrain_changed(None)` at once), `_work` (554, worker thread; skips a job that is already out of date and always ends by emitting `_baked`), `_on_baked` (570; drops an out-of-date result and closes its rasters; on an error keeps the old terrain and sets `_bake_error`; otherwise swaps in the new `LayeredTerrain`, emits `terrain_changed`, then calls `_finish_removals` and `_prune`), `_changed_bounds` (591; `None` when the imports or the base changed, else the union of `edit_bounds` of every edit added, removed or changed), `_union` (608), `_prune` (613; after the first successful bake, deleting baked files of other scenarios (plan ruling 12), and later only when the folder passes 1 GB), `retry` (628; bakes again, for the panel's Retry button), `wait_idle` (632; for checks), `shutdown` (642).

### 2.5 `level_inside(points, base)` (647) and `natural_height(lat, lon, base)` (679)

`level_inside` gives the mean ground height inside a polygon over a 1/3 arc-second grid (coarser for a huge polygon), for the panel's Flatten button and the default level of a `set` Area. It measures the ground without any edit (`_natural`, 673: base plus enabled imports, nothing baked), so the level is the natural ground wherever the area sits. `natural_height` gives the same natural ground at one point (0 where nothing covers it), the Flat pad's starting level.

## 3. Error handling

An invalid edit or import raises `ValueError` listing every problem and changes nothing. A failed bake keeps the previous terrain and shows the reason; `retry` bakes again. A save failure is logged, kept and shown but never raised (the lists stay in memory). A result from an older generation is dropped (its rasters closed). A folder that Windows will not delete is retried at the next start-up.

## 4. Known limitations

- Flatten of an area that overlaps another edit levels to the natural ground, not to that edit (documented in `level_inside`).
- Edits on a DTED-edge or void tile still pay osgEarth's first read in the viewer (see `view3d_dted_earth.md`).
- The bake pool has one worker, so a long bake delays the next one; the generation number makes sure only the newest result is used.

## 5. Verification

`tests/check_terrain_editor_ui.py` (`TERRAIN_EDITOR_UI_OK`): `check_controller` (every list operation, undo and redo depth, bake results), `check_scenario_versions`, `check_main_window` (temporary `db_path`), `check_fix_round_1` (save failure shown, a remove during a bake with a deterministic hold that fails if the close-always bug returns, unsafe ids never deleted, atomic scenario save). `tests/check_e2_timing.py` times the bake (about 41 ms for 5 km) and the rebuild.

## 6. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- Baking runs on a single worker thread, off the GUI thread, and `_on_baked` drops any result whose generation number is not the newest, so a stale bake can never replace newer terrain. A failed bake keeps the old terrain and shows the reason, and `retry` bakes again.
- `compose(base)` returns the plain base object while nothing is switched on, so the path without edits is untouched. An old `LayeredTerrain` is never closed, because closing it would close the shared base.
- Every edit dict is immutable, so an undo snapshot is just two tuples of references, and undo and redo are cheap up to `UNDO_DEPTH = 100`.
- A rename never triggers a bake (`_signature` leaves the name out), and `_changed_bounds` limits `terrain_changed` to the edits that changed, so the 3D view rebuilds only what it needs. A 5 km area bakes in about 41 ms in `tests/check_e2_timing.py` (section 5) and 56 ms in `check_terrain_edits` at the E2 final fix wave, against a 150 ms target.
- An invalid edit or import raises `ValueError` with every problem and changes nothing. `set_scenario_edits` refuses a duplicate id within the list and changes nothing. Since the final fix wave, every list change goes through `_apply`, which drops a scenario edit whose id is also in Everywhere (`_without_shared_ids`) and says so in the status line, so one hill can never be baked twice.
- A `terrain.json` save failure is logged, kept in the status line and never raised, so the lists stay in memory. The bake failure and the one-off notice are kept the same way (`_status`), so a later save cannot wipe a failure before the user sees it.
- `remove_import` no longer deletes at once: the import's files stay until a terrain built without it is in use (`_finish_removals`, called from `_on_baked`), and the folder is listed under `delete_later` straight away, so a crash still cleans up at the next start-up. `_import_dir` raises unless the folder lies strictly inside `imports/`, the only place the controller deletes.
- `tests/check_terrain_editor_ui.py` covers the controller, including a remove during a bake held deterministically, unsafe ids never deleted, an atomic scenario save and the final-fix cases (`check_final_fixes`).

**Cons and limits**

- Flatten of an area that overlaps another edit levels to the natural ground, not to that edit (`level_inside`).
- Edits on a DTED-edge or void tile still pay osgEarth's first read in the viewer (see `view3d_dted_earth.md`).
- The bake pool has one worker, so a long bake delays the next one. Only the newest result is used and a queued job that is already out of date is skipped, but a bake that has started is not cancelled.
- Switching off the last layer can fire `terrain_changed(None)` twice, once from `_schedule` and once when the empty bake lands, so masks are rebuilt twice (E2 ledger, deferred).
- A removed import's folder that Windows refuses to delete (a file still mapped, for example by the 3D View) stays on disk until the next start-up.
- A scenario edit dropped because its id is in Everywhere stays in the scenario file until the scenario is saved, so every reopen drops it again and shows the notice again (final fix report).
- There is no cap on the number of scenario edits and no free-space check before a bake (review item M5, skipped in the final fix wave). A hostile or careless scenario with hundreds of large edits could cost minutes of CPU and many GB of disk.
- Each brush stroke re-dumps the whole brush entry in `_signature` and `_changed_bounds`, so the GUI-thread cost of a stroke grows with the number of strokes already in that entry (review item M8, skipped: fine at tens of strokes).
