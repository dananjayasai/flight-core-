# Code Walkthrough: `fgcore/los/mask_builder.py` and the MainWindow mask wiring (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 114 (`mask_builder.py`, `wc -l`); the MainWindow parts in 2.6 are counted in `view3d_panel_controller.md`.
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E3 spec 3.6. `MainWindow` used to build an `AzElMask` on the GUI thread the first time a ground emitter was checked. A full table is about 83 ms, 64 of them would freeze the window, so `MaskBuilder` does the cache load or build on one worker thread and hands the table back through a Qt signal. **While a marker has no table, line of sight uses the exact straight-line check for it**, so results never wait.

## 2. Walkthrough

### 2.1 `MaskBuilder` (line 24)

A `QObject` with signals `mask_ready(int marker_id, object table)`, `mask_failed(int, str)` and a private `_finished(...)` that carries a job from the worker thread to the GUI thread (Qt queues it). State: `_pool` (a `ThreadPoolExecutor(max_workers=1)`), `_wanted` (marker id to the key it wants), `_status` (id to text), `_files` (id to the resolved `.fcmask` path), `_futures` (submitted jobs, so `forget_all` can wait).

### 2.2 `request(marker_id, lat, lon, height_m, terrain)` (line 41)

- Returns at once when the marker's status is `"building"` (a cheap exit before computing the key; edits call `forget()` first).
- Computes the key with `terrain_fingerprint`. The library reads its files' size and time once and keeps the answer (`dted.md` section 4), so a failed marker asked again every tick costs no disk access (final review fix M1). A marker whose wanted key equals this key and whose status starts with `"failed"` is **not retried** until the key changes or `forget()` clears it (a failed build is not retried every tick).
- Otherwise records the key, sets status `"building"`, drops finished futures and submits `_work`.
- **Ruling:** a repeat request after a finish is served from the cache and **re-emits `mask_ready`** (cheap); the plan's code would have skipped it, which contradicted its own test.

### 2.3 `_work(...)` (worker thread, line 55)

Loads from the cache; on a miss calls `build_horizon_table(..., pause=lambda: time.sleep(0))` and `store`s it, passing the keys every marker currently wants as `in_use`, so the cache cap never deletes a table the 3D viewer has been told to load (final review fix M5). Always ends by emitting `_finished` (with the error text when anything raised; the exception is logged with a traceback).

### 2.4 `_on_finished(...)` (GUI thread, line 70)

Drops a result whose key is no longer the marker's wanted key (a stale table never wins). On error sets `"failed: ..."` and emits `mask_failed`. On success sets `"ready (cached)"` or `"ready (built in X.X s)"`, stores the **resolved** path once (resolving costs about 0.2 ms and the masks message asks every tick) and emits `mask_ready`.

### 2.5 `status`, `file_for`, `forget`, `forget_all`, `shutdown` (lines 83-114)

- `status(id)` is the line the AzElMask page shows; `file_for(id)` is what the 3D View is told to load.
- `forget(id)` drops all state for one marker; a running build's result is then ignored.
- `forget_all()` (terrain changed) forgets every marker, cancels queued futures and **blocks until a running build finishes** (its result is dropped), so the caller can close the terrain library without the build re-opening files. Terrain reload is rare; the wait is at most about 1.5 s.
- `shutdown()` clears the wanted keys and shuts the pool down without waiting.

### 2.6 MainWindow wiring (`fgcore/gui/main_window.py`)

- `__init__` (line 1213) builds `MaskBuilder(MaskCache(self._db_path.parent / "mask_cache"), parent=self)` and connects `mask_ready` to `_on_mask_ready`; the window's `closeEvent` path calls `shutdown()` (line 9037).
- `_get_az_el_mask(marker, grid)` (3735) returns the finished `AzElMask` or `None`, and on the first call for a marker asks `_request_mask` (3745), which gets position and antenna height from `_emitter_lat_lon_height_m` and calls `request`.
- `_on_mask_ready` (3752) ignores a marker deleted meanwhile, then stores `AzElMask.from_table(table, has_terrain)`.
- `_drop_az_el_mask` (3760) pops the mask and calls `forget`. `_apply_marker_fields` (3577) calls it only when lat, lon or mast height changed (a viewshed, name or description edit keeps the table); `_mask_status` (3766) feeds the page's status line.
- `_reload_terrain` (3720) calls `forget_all()` (3730) **first**, which waits for the running build, then closes the library and clears the state. In the other order (as it was until the final review, I1) the worker's next chunk mapped the tiles again after `close()`, and Import DTED could not replace the locked files on Windows.
- Every user of a mask handles `None`: the LOS tick and the comm-hop visibility check fall back to `check_access_straight_line` (emitter to SUT, or end to end).
- `view3d_masks()` (4020) builds the 3D View's `masks` message from `file_for`; see `view3d_panel_controller.md`.

## 3. Known limitations

- `request()` after `shutdown()` raises `RuntimeError` from `submit` (no `_closed` guard); deferred.
- The worker emits on a `QObject` that could be destroyed if the window dies mid-build; deferred.
- `request()` ignores a changed key while building unless `forget()` is called first. Every MainWindow move or edit path calls `forget` (via `_drop_az_el_mask`).
- The first ground observer without a mask makes `_owners_visible` use the straight-line check for the pair, instead of trying the next observer; deferred.

## 4. Verification

`tests/check_mask_builder.py` (prints `MASK_BUILDER_OK`), offscreen: a request builds in the background and `mask_ready` arrives on the GUI thread; a second identical request is served from the cache; a newer request for the same marker supersedes an older one (only the newest is delivered); a build error gives `mask_failed` and is not retried; `forget_all` waits for the running build; the terrain files are read once per library; the cache cap spares a table in use even when it is the oldest; and the GUI thread's longest gap while a build runs is under 5 ms (measured about 2.3 to 3 ms). The deliberate-failure case prints a logged traceback (known noise). `tests/check_view3d_panel.py` steps 16 and 17 run a real `MainWindow`: the masks message is sent when it changes and not otherwise, and `_reload_terrain` closes the terrain only after the running build has finished.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 task 11 fix round 1. **The builder now runs two worker threads, a departure from E3 spec 3.6 ("one worker thread").** `BUILD_WORKERS = 2` (it was 1).

- **Why.** E2 spec 10 requires 64 masks to rebuild within 6 s of the last edit. Measured on real DTED with 64 emitters, the plain builder alone takes 5.7 to 5.9 s with one worker, so the target could not be met even with no layer cost. Two workers take 4.0 to 4.2 s, three 3.9 s (the rest of a build holds the GIL), so two. numpy releases the GIL inside its large array operations.
- **Safety.** `MaskCache.store` now holds a lock around writing and pruning (two emitters on one spot share a key and would write the same temporary file); superseded results are still dropped by key; `forget_all` still waits for every running build before the terrain is closed.
- `forget_all(wait=True)` gained a `wait` argument: `MainWindow._on_terrain_changed` calls it with `wait=False` (an edit closes nothing), `_reload_terrain` keeps the waiting form. The parameter shadowed `concurrent.futures.wait`, which is imported as `wait_for_futures`.
- **Closed in the E2 final fix wave (`fe94f2c1`).** `MaskCache.load` now takes the same `_store_lock` as `store`, so an `os.replace` can no longer land on a table another worker is reading (before the fix this could raise `PermissionError` on Windows and mark one emitter's mask failed until the next change). The same commit made `forget_all` keep the builds that are still running in `_futures`, so a `forget_all(wait=False)` followed by a `forget_all(wait=True)` waits for them too.
- **Checks.** `tests/check_mask_builder.py` (`MASK_BUILDER_OK`) and `tests/check_e2_timing.py window` (rebuild 5.18 and 5.53 s in two runs).

## 5. Pros and cons

The strengths of the mask builder's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The cache load or build runs on worker threads (`BUILD_WORKERS = 2`) and reaches the GUI through a queued Qt signal, so the window never freezes; the GUI thread's longest gap during a build measured about 2.3 to 3 ms.
- While a marker has no table, line of sight uses the exact straight-line check (`check_access_straight_line`), so results never wait for a build.
- `_on_finished` drops a result whose key is no longer the marker's wanted key, so a stale table never wins over a newer one.
- A failed build is not retried until the key changes or `forget()` clears it, so one bad site does not repeat the work every tick.
- `_work` passes every key a marker wants as `in_use`, so the cache cap never deletes a table the 3D viewer has been told to load.
- `forget_all(wait=True)` blocks until running builds finish (including ones left running by an earlier `forget_all(wait=False)`, since `fe94f2c1`), and `_reload_terrain` calls it first, so the terrain library can be closed without a build re-opening the files (this ordering fixed a real Windows bug where Import DTED could not replace locked files).
- Two workers cut the plain builder's 64-emitter rebuild from 5.7 to 5.9 s (one worker) to about 4.0 to 4.2 s, which is what lets the E2 6 s target be met at all.

**Cons and limits**

- The E2 target is a 64-emitter rebuild within 6 s of the last edit and it measures 5.18 to 5.53 s (5.19 s at the final fix wave), a thin margin, so a slower PC can miss it.
- A third worker would not help (3.9 s against 4.0 to 4.2 s) because the rest of a build holds the GIL.
- `request()` after `shutdown()` raises `RuntimeError` from `submit`, because there is no `_closed` guard (deferred).
- The worker emits on a `QObject` that could be destroyed if the window dies mid-build (deferred).
- `request()` ignores a changed key while a marker is building unless `forget()` is called first; it relies on every MainWindow move or edit path calling `_drop_az_el_mask`.
- The first ground observer without a mask makes `_owners_visible` use the straight-line check for the pair instead of trying the next observer (deferred).
- While masks are missing, the straight-line fallback adds about 25 ms per tick (E2 Task 11 deferred minor).
