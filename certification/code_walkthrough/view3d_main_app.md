# Code Walkthrough: viewer entry point and App (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 79 (`viewer3d/src/main.cpp`) + 151 (`app.h`) + 401 (`app.cpp`), counted with `wc -l` (127 and 316 when first written; E3 added 24 and 85).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`main.cpp` reads the command line and picks one of three modes: the interactive viewer, the off-screen self-test, or a model-file check. `App` (`app.h`/`app.cpp`) owns the viewer's parts and its life cycle: it sets the offline environment, creates the hidden window and OpenGL context, builds the globe, the objects, the overlays, the camera control and the edit handler, then runs the frame loop that talks to FlightCore. It is the one place that knows the order things must happen in. The big picture and the message format are in [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 `main.cpp`

**`parseArgs(argc, argv, options, error)`** (file-local). Reads the command line as `--name value` pairs; every flag needs a value (a flag last on the line gives "missing value after X"). Known flags: `--port` and `--emitters` (parsed with `std::atoi`, so text gives 0), `--token`, `--log`, `--data-root`, `--dted-dir`, `--selftest` (the PNG path), `--load-model`. An unknown flag sets "unknown option X". Returns false on either. The arguments arrive as UTF-8, because `fc3d.manifest` sets the program's code page to UTF-8 (see [view3d_build.md](view3d_build.md)); `std::filesystem` reads a `std::string` as UTF-8 here, and with an ANSI argument it threw on a `--data-root` with non-ASCII letters.

**`main`.** In order: build `Options`; on a parse error print it to stderr and return 2 (a plain `return`, before the window exists, so no `exitProcess` is needed). `openLog(options.logPath)`. If `--load-model` was given, return `loadModelCheck(path)` (0 or 1). Otherwise build an `App` and call `init`; on failure log, print to stderr and `exitProcess(3)`. If `--selftest` was given, `exitProcess(runSelftest(app))`. If `--port` is not above 0 or `--token` is empty, log and `exitProcess(2)`. Otherwise `exitProcess(app.run())`.

Exit codes as the code sets them: 0 quit received or the user closed the standalone window; 1 the self-test or model check failed; 2 bad command line or a missing `--port`/`--token`; 3 start-up failed or the link could not be opened; 4 FlightCore's side of the link closed without a quit.

### 2.2 Process exit: `exitProcess`, `nowSeconds` (`app.h`, `app.cpp`)

**`nowSeconds()`.** Seconds on `std::chrono::steady_clock`, as a double. The viewer's own time base: the smoothers, trails and frame timing all use it. It never uses FlightCore's clock, because the two processes have different clocks.

**`exitProcess(code)`** (`[[noreturn]]`). First deletes this viewer's scratch folder `<temp>/fc3d-<process id>` (the DTED mosaic; `g_tempDir`, set by `App::init`; best effort with an `error_code`, final review fix M4), then flushes the spdlog default logger and `stdout` and calls `TerminateProcess(GetCurrentProcess(), code)`, with `std::abort()` after it that is not reached. A normal return from `main` (and `std::exit`) hung `fc3d.exe` on this PC. The suspected area is teardown of the OpenGL context and osgEarth's worker threads, but the root cause was never found. The workaround ends the process directly; every way out of `main` after the log is open goes through it. Because nothing is torn down, destructors do not run on exit.

### 2.3 `App` set-up

**`exeDir()`** (file-local static). `GetModuleFileNameW` of the running exe, parent path. Used to find the bundled `share/` and `osgPlugins-*` folders.

**`App::App(options)`** and **`~App() = default`**. The constructor stores the options; if `--dted-dir` is empty and `--data-root` is not, `dtedDir` becomes `<data-root>/terrain_data/dted`. The destructor is defaulted and defined in the `.cpp` so the `unique_ptr` members of incomplete types (`ObjectSet`, `CameraControl`, `Overlays`) can destroy.

**`App::configureOffline()`.** Must run before `osgEarth::initialize()`. Steps:

- If `<exe dir>/share/gdal` exists, set `GDAL_DATA` to it; same for `share/proj` and `PROJ_DATA`. A bare build-tree run (no `share`) keeps MSYS2's own defaults.
- `OSGEARTH_CACHE_PATH` set to the empty string, so osgEarth has no disk cache.
- **`OSGEARTH_REX_NO_POOL=1`.** Turns off the rex terrain engine's geometry pool. With it on, a camera about 1 km above the ground, with DTED loaded at elevation LOD 10 or finer, crashed the NVIDIA driver (`nvoglv64.dll`) with an access violation inside the terrain draw. The self-test's `close` step found it and passes with the pool off at full terrain detail and the same frame time. Other GPUs were not tried.
- `GDAL_DRIVER_PATH` set empty (no GDAL plugin folder), `GDAL_DISABLE_READDIR_ON_OPEN=TRUE` (do not list a folder when opening a file, but still probe for named sidecar files; E2 changed it from `EMPTY_DIR`, which hid the `.hdr` beside an imported `.flt` so every import failed to open; these settings now live in `configureGdalPaths` in `terrain_job.cpp`, shared with the terrain converter) and `GDAL_HTTP_TIMEOUT=1` second through `CPLSetConfigOption`.
- Pushes every `osgPlugins-*` folder next to the exe to the front of OSG's library search path, so the bundled `mingw_osgdb_*.dll` plugins are found.
- Logs the program folder.

**`App::init(error)`.** Returns true on success.

1. `configureOffline()`, `osgEarth::initialize()`, and `setDefaultCachePolicy(NO_CACHE)`.
2. Size: 1920 x 1080 for the self-test (`selftest` is true when `--selftest` was given), 1280 x 720 otherwise. `createHiddenWindow` and `createContext(hwnd, !selftest)` (vsync on for normal use, off for the self-test's timing; see [view3d_log_window.md](view3d_log_window.md)). A failure sets `error` and returns false.
3. Camera: graphics context, viewport, a 30 degree vertical field of view perspective with near 1 m and far 1e7 m, clear colour (0.12, 0.12, 0.14), `setSmallFeatureCullingPixelSize(-1)` (never cull small objects: a 2 m mast must stay drawn). In self-test mode the camera renders into a frame-buffer object with a 24-bit depth attachment, because the hidden window's own pixels are undefined.
4. Viewer: `SingleThreaded`, `setKeyEventSetsDone(0)` (so Esc does not quit; Esc leaves full screen), and `GL3RealizeOperation` as the realize operation. A comment records that GL "invalid enumerant" warnings meant a missing `osgdb_stbdxt` plugin.
5. Globe: `buildEarth(dtedDir, <temp>/fc3d)` makes the `MapNode` (see [view3d_dted_earth.md](view3d_dted_earth.md)); `root_` holds it and is the scene data; `setImagery(mapNode, <data-root>/fgcore/data/tile_cache, "")` adds the default basemap.
6. Manipulator: a new `EarthManipulator` with a home viewpoint at lon 76.5, lat 13.0, heading 0, pitch -60 degrees, range 600 km, applied with `setHomeViewpoint` and `setViewpoint`.
7. Parts: `ObjectSet`, then `Overlays` (needs the `ObjectSet`), then `CameraControl`. The `EditHandler` is added to the viewer **before** the `KeyForwarder`. The edit handler marks events it uses as handled, so the key forwarder skips an Esc that cancelled a drag, and the `EarthManipulator` (which runs after all handlers and ignores handled events) never orbits during an object drag.
8. `viewer_.realize()`, log "window ... ready, WxH", return true.

**`KeyForwarder`** (file-local class, an `osgGA::GUIEventHandler`). `handle` ignores everything but `KEYDOWN` that no earlier handler marked handled. F11 sends `makeKey("F11")`, Esc sends `makeKey("Esc")`; both return true. FlightCore does the full-screen toggle (the viewer has no full screen of its own except in standalone mode).

**`App::showStandalone()`.** Gives the window back a frame: `SetParent(hwnd, nullptr)`, `SetWindowLongPtrW(GWL_STYLE, WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS)`, `SetWindowPos(... SWP_FRAMECHANGED)`, `ShowWindow(SW_SHOWNORMAL)`, `SetForegroundWindow`. Used when embedding failed (the `standalone` message). First it puts an `osgViewer::WindowSizeHandler` at the front of the viewer's handler list, with its toggle-full-screen key set to F11 and its other keys disabled (window resolution up and down set to key 0, `setChangeWindowedResolution(false)`), so F11 toggles full screen in the viewer's own window; it is first so it sees F11 before `KeyForwarder` marks it handled (final review fix M1). Esc does not leave full screen there. Not checked by hand: no input was simulated.

### 2.4 `App` frame loop

**`App::apply(message, now_s)`.** Dispatches one `Incoming` variant with `std::get_if`:

- `SceneMsg`: `objects_->applyScene`, `overlays_->applyScene` (after the objects, because routes look up their owners), `setImagery` (labels folder only when `layers.labels`), store `layers_`, then labels visible, handles visible and `edit_->setEnabled` from `layers.edit`.
- `StateMsg`: `objects_->applyState(state, now_s)` then `overlays_->applyState(state)`.
- `CameraMsg`: `camera_->apply`.
- `VisibleMsg`: sets `visible_` and logs it.
- `StandaloneMsg`: `showStandalone()`.
- `QuitMsg`: logs and `viewer_.setDone(true)`.

`now_s` is the time the message was drained, not `state.t`. `StateMsg::t` is parsed and never used by the viewer.

**`App::updateScene(now_s)`.** Calls `objects_->update(now_s - kRenderDelay, camera)` then `overlays_->update(now_s - kRenderDelay)`: draw 100 ms in the past.

**`App::setSender`, `App::send`** (in `app.h`). `setSender` stores a `std::function<void(const std::string&)>`; `send` calls it if set. In `run()` it forwards to `Link::send`; in the self-test it appends to a list so the test can inspect what the viewer would have sent.

**Accessors** (`viewer`, `mapNode`, `manipulator`, `hwnd`, `options`, `layers`, `objects`, `cameraControl`, `overlays`, `edit`, `keyForwarder`). One-line getters used by the self-test and the parts; they have no logic.

**`App::run()`.** The interactive loop.

1. `Link::connect(options_.port)`. On failure log and return 3. Install the sender, send `makeReady(token, hwnd, "1")`.
2. Each pass until `viewer_.done()`: `link.drain(inbox)` (returns whether the link is still open), `now = nowSeconds()`, apply every message. If the link closed, log and break.
3. If not `visible_`: pump the Windows message queue (`PeekMessageW`, `TranslateMessage`, `DispatchMessageW`) so the window stays responsive, `Sleep(50)`, `continue`. While paused `drain` and `apply` still run, so `Smoother::push` still receives samples; only `updateScene` and drawing stop.
4. Otherwise `updateScene(start)`, `viewer_.frame()`, record the frame time in milliseconds. `camera_->poseLineIfMoved(start)` sends a `camera_pose` line when due.
5. Every 60 s it sorts the recorded frame times, logs the median and count, and clears them.
6. After the loop: if the link is still open, send one last `camera_pose` (`poseLine`), `link.close()`, remove the sender. It returns 0 when the link was open or `viewer_.done()` is true, otherwise 4. A `quit` and the socket closing can arrive in the same `drain`, and the quit wins, so a clean shutdown never reads as "link lost".

When the user closes the standalone window, OSG's window handling sets the viewer done and the loop ends with code 0; FlightCore reads exit code 0 as "the user closed the viewer" (`ViewerLink.stopped(True)`).

**`loadModelCheck(path)`.** `osgDB::readRefNodeFile`; logs and returns 1 if null, otherwise logs "model loaded" and returns 0. Used by `--load-model`.

(Final review fix M5: the `loadModelCheck` comment in `app.h` no longer claims a node count is logged.)

## 3. Known limitations

- The exit hang's root cause is undiagnosed. `TerminateProcess` skips all destructors, so nothing is cleaned up on exit, and a quit that the viewer does not honour is handled by FlightCore killing the process by PID after 3 s. The init-failure path in `main` also uses `exitProcess(3)` now, which closes the Task 1 note that it might hang at exit.
- `setImagery` keeps its "same folders" memory in function-level statics (`earth.cpp`), so a second `App` in one process would see stale state. Only one `App` exists per process.
- States drained in the same pass share one `now_s`, so two states that arrived in one frame get the same time stamp and the smoother restarts its history on the second (see [view3d_geometry_smoothing.md](view3d_geometry_smoothing.md)). At 10 states per second and 60 frames per second this is rare.
- OSG prints INFO lines to stdout and Fontconfig prints "Cannot load default config file" to stderr (label font falls back). Neither is a failure.
- Esc in full screen: FlightCore handles it. Esc after F11 from a docked view leaves the view popped out (a FlightCore behaviour, documented for the user).
- `configureOffline` sets `OSGEARTH_REX_NO_POOL` for every GPU, not only the NVIDIA one that crashed. The cost was measured at none in frame time on this PC only.

- (Fixed, final review fix M5: the comment on `loadModelCheck` in `app.h` once said it logs a node count; it now says it logs "model loaded", which matches the code.)

## 4. Verification

- `fc3d --selftest` runs `App::init` at 1920 x 1080, then loads the test scene through `App::apply`; the lines `terrain`, `imagery`, `close`, `scene` and the `perf_*` lines depend on it (see [view3d_selftest.md](view3d_selftest.md)). The `close` step is the regression check for `OSGEARTH_REX_NO_POOL`.
- `fc3d --load-model FILE` checks `loadModelCheck` (Task 1 report: the c172p model and the static ground radar model both returned 0; `--bogus 1` returned 2).
- `run()` is exercised by `tests/check_view3d_embed.py` (the real viewer embedded in a Qt frame, Task 9). `tests/check_view3d_link.py` drives the FlightCore side of the link with `tests/fake_fc3d.py`, not this code. No C++ unit test covers `run()` or `apply()` on their own.

## 5. E3 update (terrain and body masking)

- **Members** (`app.h` lines 135-141): `viewshed_` (a `Viewshed`), `tables_` (id to `HorizonTable`, reloaded only when the file changes), `maskEntries_` (id to the last masks entry with a loaded table), `maskOrder_` (their ids in message order), `sutPlaced_`, `sutAltM_`, `warnedTooManyViewsheds_`. Accessors `viewshed()` and `tables()` (lines 98, 100).
- **Set-up** (`app.cpp` lines 202-203): after the overlays, `viewshed_ = std::make_unique<Viewshed>(mapNode_.get())` and a `ViewshedUpdater` pre-draw callback on the camera (line 93; see `view3d_viewshed_cpp.md` 2.9); `overlays_->setTables(&tables_, &maskEntries_)` gives the overlays their read access.
- **`applyMasks(masks)`** (line 268) is called from the message dispatch for a `MasksMsg` (line 251). It reloads a table only when its entry's file changed (a load failure is logged and the entry skipped, never fatal), erases tables whose id left the message, clears the viewshed when any table changed (a reloaded table can keep its address, which the viewshed compares), calls `chooseViewsheds()`, then re-hands the overlays the maps so the fences rebuild.
- **Scene** (`app.cpp` line 249): the viewshed's enabled state follows the scene's `viewshed` layer.
- **`chooseViewsheds()`** (line 306) passes the viewshed the entries with `on` true in message order up to 16 (a one-time warning when more). SUT-altitude entries are left out while the SUT has no position.
- **`updateScene`** (line 324): `sutAltM_` is the SUT's drawn altitude for the SUT-altitude viewshed mode; when the SUT gains or loses its position `chooseViewsheds()` runs again (final review fix M3).
- **Known limitation:** `loadFcmask` runs on the main thread, so a changed table is a one-off frame stall (deferred).

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `App::init` is the one place that fixes the start-up order (offline environment, window, context, globe, objects, overlays, camera, edit handler, key forwarder), so the order rules live in one readable function.
- `configureOffline` clears the osgEarth cache path, sets an empty GDAL plug-in path and a 1 s GDAL HTTP time-out before `osgEarth::initialize()`, and `init` sets the `NO_CACHE` policy; no layer that reads from a server is ever added, so the viewer works with no network.
- `OSGEARTH_REX_NO_POOL=1` removed an NVIDIA driver crash (an access violation in `nvoglv64.dll`) at about 1 km altitude with fine DTED, with no frame-time cost measured, and the self-test `close` step guards it.
- `exitProcess` deletes the per-process scratch folder, flushes the log and ends the process with `TerminateProcess`, which avoids the exit hang and means every start-up failure path also ends cleanly.
- Exit codes are distinct (0 quit or closed, 1 self-test failed, 2 bad command line, 3 start-up or link failed, 4 link lost), and a quit that arrives with the socket closing wins, so a clean shutdown never reads as "link lost".
- While the view is hidden the loop still drains and applies messages, so the smoothers keep receiving samples and the scene is current when the view is shown again; only drawing stops.
- The viewer times everything on its own steady clock (`nowSeconds`), never on FlightCore's, so the two processes' clocks need not agree.
- Editing in 3D yields to the Terrain Editor: `updateEditEnabled` turns drag-to-edit off while a terrain drawing tool is live, and `reclamp()` runs after each terrain apply so objects follow new ground.

**Cons and limits**

- The exit hang's root cause was never found; `TerminateProcess` skips every destructor, and a quit the viewer does not honour is handled by FlightCore killing the process by PID after 3 s.
- `OSGEARTH_REX_NO_POOL` is set for every GPU, not only the NVIDIA one that crashed, and its cost was measured on one PC only; other GPUs were not tried.
- `setImagery` keeps its "same folders" memory in function-level statics, so a second `App` in one process would see stale state (only one exists today).
- States drained in one pass share one `now_s`, so two states that arrive in the same frame make the smoother restart its history; this is rare at 10 states per second.
- No C++ unit test covers `run()` or `apply()` on their own; they are checked by the self-test and `tests/check_view3d_embed.py`.
- `loadFcmask` runs on the main thread, so a changed mask table causes a one-off frame stall (deferred), and at most 16 viewsheds are shown (one warning when more).
- `parseArgs` reads `--port` and `--emitters` with `std::atoi`, so text becomes 0 silently.
- `showStandalone` (full screen with F11 in the viewer's own window) was never checked by hand, because no input was simulated.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 tasks 4, 5 and 10, in `viewer3d/src/app.{h,cpp}` and `main.cpp`.

- `main.cpp` accepts `--terrain-job JOB.json` and runs `runTerrainJob` before any `App` exists (no window, no GL).
- `App` owns `std::unique_ptr<TerrainLayers>` and dispatches a `TerrainMsg` to it, calling `ObjectSet::reclamp()` after each apply so placed objects follow the new ground. It also owns `terrainEdit_` (`TerrainEditHandler`), placed ahead of `edit_` in the handler list, and `updateEditEnabled()` turns E1's drag-to-edit off while a terrain drawing tool is live.
- **Global setting changed.** `configureOffline` now shares `configureGdalPaths` with the converter and sets `GDAL_DISABLE_READDIR_ON_OPEN` to `TRUE` (it was `EMPTY_DIR`): the EHdr driver finds an import's `.hdr` only by probing for the named sidecar. DTED is unaffected (the `terrain` self-test line still passes).
- The `Options` struct has `terrainJob`.
- **Checks.** The viewer self-test (`terrain_*` lines) and `viewer3d/tests/test_terrain_job.cpp`.

## Open-time changes (after E2: faster 3D View open)

- **`App::init`** logs `start-up: N ms (osgEarth A, window and GL B, map C, rest D)`: the time from entry to `realize`, split at `osgEarth::initialize` (which also creates osgEarth's own GL capability context, the first driver load), the window and GL context, `buildEarth`, and the rest.
- **`App::run`** turns on background model reads (`objects_->setAsyncModels(true)`), then sets `visible_ = false` **before** sending ready, so the viewer is paused until FlightCore's first `visible` message (sent by `View3DController._on_ready` after embedding, the scene, masks and terrain). It logs `first frame: N ms after ready, drawn in M ms` once.
- **Paused loop:** after pumping the queue it waits with `MsgWaitForMultipleObjects(0, nullptr, FALSE, 50, QS_ALLINPUT)` instead of `Sleep(50)`: it still wakes at least every 50 ms to drain the link, but a message sent to the window by another thread (FlightCore's `SetParent`, `SetWindowPos`, `SetFocus`) is answered at once.
- **Pros:** FlightCore's window no longer hangs while embedding (measured 440 to 520 ms before, 17 to 21 ms after); the first frame already shows the scene; no frame is being drawn while FlightCore re-parents and resizes the window. **Cons:** a FlightCore that never sends `visible` would leave the viewer paused (FlightCore always sends it in `_on_ready` and `_go_standalone`); the first frame comes about 0.1 s later than before (it waits for the scene instead of drawing an empty globe).
