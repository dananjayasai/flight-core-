# Code Walkthrough: the 3D View, whole design (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** the C++ viewer is 4,067 lines in `viewer3d/src` (`wc -l` over every `.h` and `.cpp`), 470 in `viewer3d/tests` and 139 in the three build files; the Python side is 1,691 lines in `fgcore/view3d` (`wc -l`: `__init__.py` 7, `beams.py` 104, `controller.py` 518, `link.py` 365, `models.py` 152, `panel.py` 303, `scene_feed.py` 242), plus the `view3d_*` methods in `fgcore/gui/main_window.py`. Per-file counts are in each unit's record.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

The 3D View shows FlightCore's scenario on an offline globe: DTED terrain, FlightCore's local map tiles, the SUT, every emitter with its 3D model, radar and sensor volumes, access lines, trails and routes, and lets the user drag or turn a ground emitter. The design is in `docs/superpowers/specs/2026-12-16-osgearth-3d-view-e1-design.md` (its Amendments are binding rulings). This record covers the whole: the two processes, the message format, two end-to-end traces, threads, performance and a map of every file. Unit records for the C++ are linked in section 8; the Python records are written in Task 12.

### 1.1 Two processes

FlightCore (Python, PySide6, one Qt main thread) and `fc3d.exe` (C++, OpenSceneGraph and osgEarth, built with the C++ DevKit's MSYS2 UCRT64 toolchain). `ViewerLink` in FlightCore starts `fc3d.exe` and exchanges JSON lines with it over a TCP connection on `127.0.0.1`. The viewer's window is a native Win32 window that FlightCore embeds in its own frame.

Why a separate program (design ruling "a"): a crash in OpenGL or osgEarth kills only the viewer, and FlightCore shows Restart; the Qt and OSG event loops stay apart (two loops owning one window's messages would fight); and the C++ toolchain stays out of FlightCore's Python build. The costs are the message protocol below and the embedding step.

### 1.2 Folder layout

- `viewer3d/CMakeLists.txt`, `build.sh`, `bundle.sh`: build ([view3d_build.md](view3d_build.md)). `build/` and `bin/` are generated and ignored.
- `viewer3d/src/`: the program. `fc3dcore` (window-free, unit-tested): `log`, `dted_index`, `messages`, `link`, `geometry`, `smoothing`. `fc3d` only: `main`, `app`, `window`, `earth`, `objects`, `camera`, `overlays`, `edit`, `selftest`.
- `viewer3d/tests/`: eight Catch2 files (`test_dted_index`, `test_messages`, `test_link`, `test_geometry`, `test_smoothing` from E1; `test_masks` from E3; `test_terrain_tiles` and `test_terrain_job` from E2).
- `fgcore/view3d/`: FlightCore's side (link, controller, panel, scene feed, beams, models).
- `installer/build.py` and `installer/selfcheck.py`: build, ship and self-check the viewer (Task 10).
- `tests/check_view3d_*.py`, `tests/fake_fc3d.py`: the Python checks and a fake viewer.

### 1.3 Start-up sequence

1. View > 3D View calls `MainWindow._open_view3d`, which clears the cached settings and calls `View3DController.open`. It shows the frame (a dock or a pop-out window, per the saved state) and calls `_start`.
2. `_start` shows "Starting 3D View...". If `viewer3d/bin/fc3d.exe` is missing it shows how to build it. Otherwise `ViewerLink.start` makes a `QTcpServer` listening on `127.0.0.1` at a port the OS picks, makes a random 16-byte token (`secrets.token_hex(16)`), and starts the process with `--port N --token T --log PATH --data-root DIR --dted-dir DIR` through `QProcess` (standard output and error go to the null device). A 15 s start timer begins.
3. `fc3d.exe`: `main` parses the arguments, `openLog`, `App::init` (offline environment, hidden 1280 x 720 window, GL context, globe, objects, overlays, camera control, handlers, `realize`), then `App::run` connects to `127.0.0.1:port` and sends `ready` with the token, the window handle `hwnd` and version `"1"`.
4. `ViewerLink` holds every new connection until its first line shows whether it is the viewer: only `{"type":"ready"}` with the right token and an integer `hwnd` is accepted. Anything else is closed. On acceptance it closes the server, so nobody else can connect, and emits `ready(hwnd)`. If no valid `ready` arrives in 15 s the process is killed and `failed` is emitted.
5. `_on_ready`: `panel.embed(hwnd)` strips the window's title bar and borders and wraps it as a `QWindow` in a window container. If `hwnd` is not a window, or one second later `_check_embed` finds it did not move into FlightCore's top-level window, `_go_standalone` tells the viewer to show its own window (`standalone`) and marks it always visible. Then the scene is sent (forced), the saved camera is sent as a `pose` camera message, `visible` is sent, and the 100 ms state timer and 500 ms scene timer start.

### 1.4 The frame

A dock (`_View3DDock`, movable and closable, not floatable, because Qt overrides a floating dock's window flags) in the main window's right dock area, or a plain top-level window after Pop out (`_View3DWindow`). F11 or the Full screen button pops a docked view out and toggles full screen; Esc leaves it. The panel has toggles (Beams, Access, Trails, Routes, Labels, Edit), a Rings choice (off, ring, dome), camera buttons and a status line. `visible` true or false follows whether the frame is shown and not minimised; the viewer draws nothing while it is false. Closing the frame (`close`) saves the state, hides the frame and calls `ViewerLink.stop`, which sends `quit` and kills that one process after 3 s if it is still alive. FlightCore's own shutdown calls `shutdown`, which waits for the process or kills it. If the user closes the viewer's own window in standalone mode, it exits with code 0, which `ViewerLink` reports as `stopped(True)` and the controller closes the 3D View.

### 1.5 Offline guarantees

- The viewer's `Map` has no network layer: `buildEarth` adds only a local `GDALElevationLayer` (a VRT file of local `.dtN` files) and `setImagery` adds only `XYZImageLayer`s whose URL is a local folder path. Cache path is empty and the default cache policy is `NO_CACHE`. GDAL's HTTP timeout is 1 s and its driver path is empty. The only socket the viewer opens is `Link`'s, to `127.0.0.1`.
- Offline evidence that exists: the self-test's `imagery` check asserts the `fc3d-basemap` layer is open with no error status, and its `terrain` check needs the DTED mosaic; Task 1 sampled `Get-NetTCPConnection` for the viewer's process every 500 ms through a whole self-test run (39 polls) and saw 0 connections, and the log held 0 lines containing `http`.
- **No firewall-blocked test was run.** The Task 1 report contains a connection-sampling check, not a blocked-network run. A run with outbound traffic blocked by a firewall would be the stronger proof and has not been done.

## 2. The message format

One JSON object per line (UTF-8, terminated by `\n`, at most 4 MiB without a newline) over the TCP connection. SI units: metres and seconds, angles in degrees, latitude and longitude in degrees. Ids are strings: `"sut"` for the SUT, otherwise the marker's database id as text (`"7"`). Every message has a string `type`. A bad line (bad JSON, unknown type, a missing or wrong-typed field, an out-of-range value) is logged and skipped on both sides, and the connection stays up: the viewer logs "skipped a bad message from FlightCore: reason" (`Link::readLoop`), FlightCore logs "skipped a bad line from the viewer" (`ViewerLink._drain_lines`). The viewer's parser refuses a whole message over one bad field, which is why FlightCore's `build_state` drops an offending entry before sending. The fields below are taken from `viewer3d/src/messages.cpp` and `fgcore/view3d/scene_feed.py`. "Req" means the viewer's parser throws if it is missing or the wrong type.

### 2.1 FlightCore to viewer

**`scene`.** Sender: `View3DController._send_scene` (built by `MainWindow.view3d_scene` and `build_scene`). When: at once after `ready`, on every toolbar change, after every `edit` message, when the view becomes visible again, and every 500 ms if the compact sorted-key JSON text changed. Receiver: `App::apply`: `ObjectSet::applyScene`, `Overlays::applyScene`, `setImagery`, label, handle and edit switches.

| Field | Type, unit | Req | What the viewer does |
|---|---|---|---|
| `type` | `"scene"` | yes | Selects the parser. |
| `objects` | list | yes | One entry per SUT or emitter. The set is diffed against what is drawn: add, rebuild on a kind change, reload on a model change, remove the missing. |
| `objects[].id` | string | yes | Key of the object. |
| `objects[].kind` | `"sut"`, `"facility"`, `"aircraft"`, `"marine"`, `"ship"` | yes | Other values refuse the message. `sut` and `aircraft` are moving kinds. |
| `objects[].name` | string | yes | Label text. |
| `objects[].lat`, `lon` | degrees or null | optional (required and range-checked for ground kinds) | Position of a ground object. Null for moving kinds. |
| `objects[].alt_m` | metres or null | optional | Parsed, always null from FlightCore, not used. |
| `objects[].mast_height_m` | metres | yes | Ground kinds: height above the drawn terrain. 0 for moving kinds. |
| `objects[].facing_deg` | degrees, clockwise from north | yes | Heading of a ground object. |
| `objects[].range_m` | metres or null | optional | Sizes rings and domes; null or 0 means none. |
| `objects[].model` | object or null | key required | null draws a coloured sphere. |
| `objects[].model.path` | string, forward slashes | yes (in model) | The `.ac` file. |
| `objects[].model.x_m`, `y_m`, `z_m` | metres | yes (in model) | Offsets of the model's XML wrapper, in its own frame. |
| `objects[].model.heading_deg`, `pitch_deg`, `roll_deg` | degrees | yes (in model) | Rotation offsets, applied by `modelOffsets`. |
| `objects[].editable` | boolean | yes | FlightCore sets it for `facility`, `marine`, `ship`. Only these can be dragged and turned. |
| `routes` | list | yes | FlightCore sends only routes with at least 2 points. |
| `routes[].owner_id` | string | yes | Whose route (colour of its kind). |
| `routes[].points[].lat`, `lon`, `alt_m` | degrees, degrees, metres above MSL | yes | A vertex, range-checked. |
| `basemap` | folder path string or null | optional | XYZ `.jpg` tiles; null or missing folder leaves a plain globe. |
| `labels_dir` | folder path or null | optional | Transparent `.png` label tiles, used only when `layers.labels` is on. |
| `layers.beams`, `access`, `trails`, `routes`, `labels`, `edit` | boolean | yes | Group visibility; `edit` turns edit mode on, `labels` also shows the name labels. |
| `layers.rings` | `"off"`, `"ring"`, `"dome"` | yes | Other values refuse the message. |
| `trail_seconds` | seconds | yes | Trail length. |

**`state`.** Sender: `View3DController._tick_state`, which calls `MainWindow.view3d_state`. When: every 100 ms while the view is visible and the link is ready. Receiver: `ObjectSet::applyState` (poses to smoothers) and `Overlays::applyState` (beams and access replaced).

| Field | Type, unit | Req | What the viewer does |
|---|---|---|---|
| `type` | `"state"` | yes | |
| `t` | seconds (FlightCore's `time.monotonic()`) | yes | Parsed; not used. The viewer times samples by their arrival. |
| `moving[].id` | string | yes | `"sut"` or an airborne emitter's id; unknown ids are ignored. |
| `moving[].lat`, `lon` | degrees | yes | Range-checked. |
| `moving[].alt_m` | metres above MSL (feet times 0.3048 on the Python side) | yes | Absolute altitude. |
| `moving[].heading_deg`, `pitch_deg`, `roll_deg` | degrees | yes | Attitude. For an aircraft emitter, roll is its `bank_deg`. |
| `beams[].owner_id` | string | yes | `"sut"` or marker id; the beam follows that object. |
| `beams[].attachment_id` | integer | yes | Read as a number, cast to `int`; not used for drawing. |
| `beams[].shape` | `"cone"` or `"sector"` | yes | Cone: elliptical, centred on `az_deg`/`el_deg`. Sector: azimuth +-`half_az_deg` by elevation `el_deg` +-`half_el_deg`. |
| `beams[].faint` | boolean | yes | Faint (alpha cap 0.12): a scan's whole coverage. |
| `beams[].az_deg` | degrees, clockwise from north | yes | Rotates the shape. |
| `beams[].half_az_deg`, `half_el_deg` | degrees | yes | Half widths (clamped in `meshFor`). |
| `beams[].el_deg` | degrees above horizontal | yes | Centre elevation. |
| `beams[].range_m` | metres | yes | Reach; a beam with 0 or less is not drawn. |
| `beams[].colour` | list of 3 numbers, 0 to 1 | yes | RGB. Wrong length refuses the message. |
| `access[].emitter_id` | string | yes | Line start. |
| `access[].attachment_id` | integer or null | optional | Not used for drawing. |
| `access[].target_id` | string | yes | Line end (FlightCore always sends `"sut"`). |
| `access[].detected` | boolean | yes | Green when true, red when false. |
| `access[].pd` | number or null | optional | Drawn as `Pd 0.87` at the line's midpoint when present. |

**`camera`.** Sender: `View3DController._send_camera` (toolbar buttons, Look at selected) and `_on_ready` (the saved camera). Receiver: `CameraControl::apply`.

| Field | Type, unit | Req | What the viewer does |
|---|---|---|---|
| `mode` | `"follow_sut"`, `"look_at"`, `"pose"` | yes | Others refuse the message. |
| `id` | string | for `look_at` | Object to fly to (5 km back, 30 degrees down, 1 s). |
| `lat`, `lon` | degrees | for `pose` | Focal point, range-checked. |
| `alt_m` | metres above MSL | for `pose` | Focal point height. |
| `heading_deg`, `pitch_deg` | degrees | for `pose` | View angles. |
| `range_m` | metres | for `pose` | Distance from the focal point; the view jumps there at once. |

`follow_sut` has no other fields: it tethers to the SUT (3 km back, 20 degrees down).

**`visible`.** Fields: `value` (boolean, required). Sender: `_update_visible`, when the frame's visibility changes and on ready. Receiver: sets `visible_`; while false `App::run` draws nothing and sleeps 50 ms per pass.

**`standalone`.** No fields. Sender: `_go_standalone`. Receiver: `App::showStandalone`.

**`quit`.** No fields. Sender: `ViewerLink.stop`. Receiver: `viewer_.setDone(true)`, so `run` ends with code 0.

### 2.2 Viewer to FlightCore

Built by the `make*` functions in `messages.cpp` and sent through `Link::send`; received by `ViewerLink._on_data`, which emits `message(dict)` for any JSON object with a string `type`, and acted on by `View3DController._on_message`.

| Message | Fields | When sent | What FlightCore does |
|---|---|---|---|
| `ready` | `token` string, `hwnd` integer (window handle), `version` string `"1"` | Once, first line, after connecting. | `ViewerLink` accepts only the right token and an integer `hwnd`; a different version logs a warning. Emits `ready(hwnd)`. |
| `selected` | `id` string | A click (press and release within 4 px) on an object. | Digits only (not `"sut"`): `MainWindow.view3d_select` selects that marker on the map and in the Object Browser. |
| `edit` (position) | `id` string, `lat`, `lon` degrees | Release of a Move drag over terrain. | `MainWindow.view3d_edit`; see trace 2. |
| `edit` (facing) | `id` string, `facing_deg` degrees, 0 up to under 360 | Release of a Rotate drag over terrain. | Same. |
| `key` | `key`: `"F11"` or `"Esc"` | Key down not used by the edit handler. | F11 toggles full screen; Esc leaves it. Ignored in standalone mode. |
| `camera_pose` | `lat`, `lon` (1e-5 degree), `alt_m`, `range_m` (1 m), `heading_deg`, `pitch_deg` (0.1 degree) | At most every 2 s and only when the rounded pose changed; once more at exit. | Validated (finite numbers) and kept for the saved state. |

## 3. Trace 1: a FlightGear telemetry sample becoming a drawn frame

1. FlightGear sends a UDP packet. `UdpTelemetryWorker` stamps `received_at` and emits `sample_received`, connected to `MainWindow._on_sample`, which stores `self._last_sut_sample = sample`. Nothing is sent to the viewer here.
2. `View3DController._state_timer` (100 ms, Qt main thread) fires `_tick_state`. If the link is ready and the view visible it calls `MainWindow.view3d_state()`.
3. `view3d_state` builds `SutState` from `_last_sut_sample` (altitude feet to metres), collects the airborne emitters' states, calls `_coverage_items()`, then `beam_shapes(...)` for each item (cone and sector entries from the attachments), and `access_entries(...)` (only if there is a SUT sample), then `build_state(StateInputs(time.monotonic(), ...))`. `view3d_state` itself converts the SUT's altitude from feet to metres (and builds `SutState`); `build_state` converts only the airborne emitters' altitudes (feet to metres, roll from `bank_deg`) and drops non-finite entries one by one (`_valid_pose`, `_valid_beam`, `_valid_access`).
4. `ViewerLink.send(message)`: `json.dumps(..., separators=(",", ":"), allow_nan=False) + "\n"` then `QTcpSocket.write`. Qt flushes it on its event loop.
5. In the viewer, `Link::readLoop` (reader thread) returns from `recv`, appends to `pending`, splits on `\n`, calls `parseLine` (`parseState`) and pushes the `StateMsg` to `inbox_` under `inboxMutex_`.
6. Render thread, the top of the next `App::run` pass: `Link::drain` moves the queue out; `now = nowSeconds()`; `App::apply(message, now)` calls `ObjectSet::applyState(state, now)`, which calls `Smoother::push(now, Pose)` for each known moving id, then `Overlays::applyState(state)` (removes old beam nodes, counts beams for `stackedAlpha`, builds each beam's cached mesh node through `meshFor`, copies the access list).
7. Same pass: `App::updateScene(start)` calls `ObjectSet::update(start - kRenderDelay, camera)` (`Smoother::at(draw_t)` interpolates between the two newest samples; sets `GeoTransform` position, `attitude` matrix from `bodyToEnu`, the label and the scale from the camera distance) then `Overlays::update(start - kRenderDelay)` (beam and follower matrices from `ObjectSet::frame`, `updateAccess`, `updateTrails`).
8. `viewer_.frame()` culls and draws (SingleThreaded) and swaps; with vsync on the swap waits for the display refresh. `camera_->poseLineIfMoved` may send a `camera_pose`.

**Time budget.**

| Hop | Time |
|---|---|
| Age of the sample when step 2 reads it | 0 up to one telemetry packet interval (FlightCore records the real interval as `_sut_packet_interval_ms`; not measured in this task). |
| Wait for the state timer | 0 to 100 ms, mean 50 ms (send period 100 ms). |
| `view3d_state` plus `build_state` plus JSON | 1.14 ms median, 1.05 ms best (`tests/check_view3d_feed.py`, budget 2 ms). |
| Loopback TCP and viewer parse | Not measured; well under 1 ms on a local connection for a message of a few kilobytes. |
| Wait for the viewer's next `drain` | 0 to one frame, about 13 ms (one frame; up to 16.7 ms with vsync at 60 Hz). |
| Render delay (`kRenderDelay`) | 100 ms, by design: the object is drawn where it was 100 ms ago, interpolated between two samples. |
| The frame itself | 12.9 to 14 ms median in the self-test (64 emitters, every layer on, vsync off, 1920 x 1080). |

Sum, excluding the sample's own age: typical about 50 + 1 + 7 + 100 + 13 = 170 ms; best about 115 ms; worst about 100 + 1 + 17 + 100 + 17 = 235 ms. These are arithmetic from the table, not an end-to-end measurement; no photodiode or timestamped-frame test was made. The image runs about 100 ms behind the newest sample by design so that it moves smoothly.

## 4. Trace 2: a 3D drag becoming a saved emitter change

1. Mouse PUSH: OSG calls `EditHandler::handle` (added before the camera manipulator). `windowPixel` gives the pixel; `pickAt(camera, objects.pickRoot(), x, y)` builds a world-space ray through `inverse(view x projection x window)`, intersects the objects group and returns the nearest node tagged `fc3d_rotate` (handle) or `fc3d_id` (body). If the object is `editable`, mode becomes Rotate (handle) or Move (body); the handler returns true so the manipulator ignores the drag.
2. DRAG: after 4 px of movement `terrainAt` shoots the same kind of ray at `mapNode`, skipping any hit under an `fc3d-` group. Move: the hit point (`GeoPoint::fromWorld`) is the target lat/lon. Rotate: `enuOffset` from the object to the hit, then `bearingEnu`, is the target facing. `showGhost(scale)` draws the translucent arrow 2 m above the ground and the degree label. Over the sky the ghost hides and a release cancels.
3. RELEASE (left): the ghost is hidden. Move: `makeEditPosition(id, lat, lon)`. Rotate: `makeEditFacing(id, wrap360(round(facing)))`. Either goes to `send_` (`App::send`), then `Link::send` writes the line to the socket. Within 4 px it is a click: `makeSelected(id)` instead.
4. FlightCore: `ViewerLink._on_data` reads bytes; `_drain_lines` parses the line and emits `message`; `View3DController._on_message` sees `type == "edit"` and calls `MainWindow.view3d_edit(message)`.
5. `view3d_edit`: `validate_edit(message, markers)` checks the id is digits and a known marker, that its kind is facility, marine or ship, that `lat`/`lon` or `facing_deg` are finite numbers (facing wrapped with `% 360`) and a position is on the Earth. It returns `(marker id, fields)`.
6. `_apply_marker_fields(marker_id, fields)`, the same function the Properties window's Apply uses: `MarkerStore.update_fields` writes the marker row to SQLite (saved); the cached Az-El mask for the marker is dropped; if lat, lon or facing changed, `_push_placed_object` sends the new placement to FlightGear (when connected); `_refresh_markers` updates the 2D map, the Object Browser and detection inputs; an emitter marks the scenario modified.
7. Still in `view3d_edit`: an open Properties window for that marker has its form updated by `update_position`, so its next Apply does not write the old position back.
8. Back in the controller: the status note is cleared, then `_send_scene(force=True)` builds a fresh scene (`view3d_scene`, `build_scene`) with the marker's stored position and sends it.
9. Viewer: `readLoop`, `parseLine`, `parseScene`, `App::apply`, `ObjectSet::applyScene`, which calls `placeGround` and moves the real object to the new position and facing. The ghost was removed at step 3, so for a short time (steps 3 to 9) the object is still drawn at its old place with no ghost. That gap was not measured; it is the Python apply time (database write, FlightGear message, map refresh) plus one scene build plus a frame.

**Refused case.** At step 5 `validate_edit` raises `EditRejected` (unknown id, an aircraft or the SUT, a value not finite, a position off the Earth). `_on_message` catches it, logs it, and sets the panel status to `Not applied: <reason>`. It still calls `_send_scene(force=True)`. The scene holds the stored position, so `placeGround` puts the object back where FlightCore has it (the drag only moved the ghost; the real object never left its place). No database row, FlightGear object or map changes.

## 5. Threads and ownership

**Viewer.** Two threads of ours plus osgEarth's own loader threads. The main thread runs `App::run`, every OSG scene-graph change, `ObjectSet`, `Overlays`, `EditHandler`, the handlers and `Link::send`/`drain`. The reader thread (`Link::readLoop`) touches only its local `pending` buffer, `inbox_` (guarded by `inboxMutex_`), the atomic `open_`, and spdlog (thread-safe). `sendMutex_` guards `socket_` between `send` and `close`; the reader keeps its own copy of the handle. The viewer runs `SingleThreaded`, so cull and draw happen on the main thread.

**FlightCore.** Qt main thread only: `QTcpServer`, `QTcpSocket`, `QProcess`, timers, the controller and the `MainWindow` calls. No Python threads are used by the 3D View.

**OSG ownership.** `root_` (`ref_ptr<Group>`) holds the `MapNode`, which holds the groups `fc3d-objects`, `fc3d-labels`, `fc3d-beams`, `fc3d-access`, `fc3d-rings`, `fc3d-trails`, `fc3d-routes` and `fc3d-ghost`. `ObjectSet` and `Overlays` also keep `ref_ptr`s to what they made. Each `ObjectNode` holds its `place`, `attitude`, `scaler`, `offsets`, `handle` and `label`. `App` owns `ObjectSet`, `CameraControl` and `Overlays` through `unique_ptr`, and the `EditHandler`, `KeyForwarder` and manipulator through `ref_ptr`.

**When groups are cleared.** Beams: every `state`. Rings and routes: when their scene key changes. Objects: removed when a scene drops them (the label with them). Trails: when the scene no longer lists the id. Access labels: pooled; hidden, never freed. Mesh cache: emptied at 512 entries. Model cache: never. At exit nothing is destroyed (`exitProcess` uses `TerminateProcess`).

## 6. Performance

Targets from the design: 60 frames per second at 1920 x 1080 with 64 emitters (16.7 ms per frame), and 2 ms per state build on the Python side.

Measured on this PC:

- Python state: median 1.141 ms, best 1.049 ms (Task 9 report, `check_view3d_feed.py`).
- Viewer self-test, 64 emitters plus 2 aircraft, every layer on, 600 frames after a 10 s warm-up, 1920 x 1080, vsync off: median 15.51 ms before the far-shell fix, 13.47 ms after it, 13.17 ms after the dome alpha change, 12.91 ms after the beam fix (Task 5); 12.86 and 14.08 ms in two Task 6 runs; 13.03 ms from the installer's self-check (Task 10; one installer-cache run read 25.51 ms). All are inside the 16.7 ms target.
- What costs most. Task 5's confirmation runs on the same scene (at the 13.2 ms stage): both beams and domes hidden 6.95 ms (terrain, models, lines, labels); domes hidden 8.91 ms; beams hidden 12.02 ms. So the domes cost about 4.3 ms of frame time (13.2 - 8.91) and the beams about 1.2 ms (13.2 - 12.02): the 40 km domes cover much of the screen and cost the most fill time. The visible colour wash, however, came from the beams (the wash colour matched the beam colour). The Task 5 report's summary line has this attribution reversed against its own timings. Translucent volumes cost fill rate: each pixel they cover is blended once per layer. The fix draws one shell per volume (front faces culled) and caps the stacked opacity at about 30% with `stackedAlpha`. Before the cap, two-sided blending at alpha 0.12 to 0.28 turned the view into a uniform wash at 64 emitters. The remaining base cost, about 7 ms, is the terrain tiles, 66 models and 66 labels.
- Costs not measured: frame time on another GPU, and interactive (vsync on) frame time.

## 7. Known limitations

- No firewall-blocked offline test was run (section 1.5).
- The latency in section 3 is estimated from per-hop figures; no end-to-end measurement exists.
- `OSGEARTH_REX_NO_POOL=1` was found against one NVIDIA driver; another GPU may behave differently. The `close` self-test step is the check.
- The exit hang that `exitProcess` works around has no known root cause.
- No requirement IDs trace to the 3D View (see `INDEX.md`'s scope-gap note).
- Per-unit limitations are in each unit's record.

## 8. File map

| File | Job | Record |
|---|---|---|
| `viewer3d/CMakeLists.txt`, `build.sh`, `bundle.sh` | Configure, build, test, install, bundle | [view3d_build.md](view3d_build.md) |
| `viewer3d/src/main.cpp`, `app.h`, `app.cpp` | Command line, `App`, frame loop, `exitProcess` | [view3d_main_app.md](view3d_main_app.md) |
| `viewer3d/src/log.*`, `window.*` | Log file; hidden Win32 window and GL context | [view3d_log_window.md](view3d_log_window.md) |
| `viewer3d/src/dted_index.*`, `earth.*` | DTED mosaic; osgEarth globe, imagery, height query | [view3d_dted_earth.md](view3d_dted_earth.md) |
| `viewer3d/src/messages.*`, `link.*` | Message parse and build; TCP link | [view3d_messages_link.md](view3d_messages_link.md) |
| `viewer3d/src/geometry.*`, `smoothing.*` | Rotations, meshes; two-sample smoothing | [view3d_geometry_smoothing.md](view3d_geometry_smoothing.md) |
| `viewer3d/src/objects.*`, `camera.*` | Object node chains, picking; camera modes and pose reports | [view3d_objects_camera.md](view3d_objects_camera.md) |
| `viewer3d/src/overlays.*` | Beams, access, rings, domes, trails, routes | [view3d_overlays.md](view3d_overlays.md) |
| `viewer3d/src/edit.*` | Drag, rotate, click, ghost | [view3d_edit.md](view3d_edit.md) |
| `viewer3d/src/selftest.*`, `viewer3d/tests/*.cpp` | `--selftest` and Catch2 tests | [view3d_selftest.md](view3d_selftest.md) |
| `fgcore/view3d/link.py` | `ViewerLink`: server, token, process, lines | Python record (Task 12) |
| `fgcore/view3d/controller.py` | `View3DController`: frames, timers, feed, viewer messages | Python record (Task 12) |
| `fgcore/view3d/panel.py` | Toolbar, embedding, message page | Python record (Task 12) |
| `fgcore/view3d/scene_feed.py` | `build_scene`, `build_state`, `access_entries`, `validate_edit` | Python record (Task 12) |
| `fgcore/view3d/beams.py` | `beam_shapes` for radar and sensor volumes | Python record (Task 12) |
| `fgcore/view3d/models.py` | `resolve_model`, `sut_model` (XML wrapper offsets) | Python record (Task 12) |
| `fgcore/gui/main_window.py` (`view3d_*`, `_open_view3d`) | Host methods the controller calls | Python record (Task 12) |
| `installer/build.py`, `installer/selfcheck.py` | Build, ship and self-check the viewer | Python record (Task 12) |
| `viewer3d/src/masks.*` (E3) | `.fcmask` tables, body masks, beam cuts | [view3d_masks_cpp.md](view3d_masks_cpp.md) |
| `viewer3d/src/viewshed.*` (E3) | The terrain-draped combined viewshed shader | [view3d_viewshed_cpp.md](view3d_viewshed_cpp.md) |

## 9. E3 (terrain and body masking) additions

E1's 3D View drew no terrain or body masking. E3 adds it: FlightCore now builds a horizon table per ground emitter (`los_terrain_mask.md`), caches it as an `.fcmask` file (`los_mask_cache.md`) and tells the viewer which files to load in a new **`masks`** message (`scene_feed.build_masks`; `MainWindow.view3d_masks`; sent by `controller._send_masks` when it changes). The `scene` message gains four layer flags and each object's encoded `body_masks`; each `state.access` entry gains `reason` and `ridge`. The viewer draws three things from these: the terrain **fence** and **cut beams** (`view3d_overlays.md` section 5), the reason-coloured access lines with ridge markers, and the **viewshed** shader (`view3d_viewshed_cpp.md`). It still calculates no line-of-sight result itself except the viewshed's per-fragment visibility test, which uses the same table and the same rules as Python. Thread note: `.fcmask` files are read on the viewer's main thread when a masks message names a changed file.

## 10. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- A separate `fc3d.exe` process means a crash in OpenGL or osgEarth kills only the viewer (FlightCore shows Restart), the Qt and OSG event loops stay apart, and the C++ toolchain stays out of FlightCore's Python build.
- The viewer's `Map` has only local layers (a DTED VRT and local XYZ tile folders), the osgEarth cache is empty with `NO_CACHE`, GDAL's HTTP time-out is 1 s, and its only socket is the loopback `Link`; a 39-poll connection sample saw 0 connections, so the viewer is built to work offline.
- `ViewerLink` accepts only one connection whose first line is a `ready` with the random 16-byte token and an integer `hwnd`, then closes the server, so no other program can connect.
- An edit is only proposed by the viewer: `validate_edit` and `_apply_marker_fields` (the same path as the Properties window) decide, and a refused edit shows "Not applied: <reason>" and the scene resend puts the object back.
- The state build costs a median 1.14 ms against a 2 ms budget, and the viewer's median frame is 12.9 to 14 ms at 64 emitters with every layer on (1920 x 1080, vsync off), inside the 16.7 ms target.
- Threads are few and clear: the reader thread touches only its buffer, `inbox_` under a mutex, an atomic and the logger; everything else (and the whole 3D View on the FlightCore side) runs on one main thread.
- The `fc3dcore` library has no window dependency and is unit-tested by eight Catch2 files (five from E1, plus `test_masks.cpp` from E3 and `test_terrain_tiles.cpp` and `test_terrain_job.cpp` from E2), and the `--selftest` mode, run both by the installer build and on the installed PC, covers the whole viewer.
- Drawing 100 ms behind the newest sample gives smooth motion from a 10 Hz feed.

**Cons and limits**

- Two processes cost a message protocol, an embedding step (`panel.embed(hwnd)`, with a standalone fallback) and extra start-up and shutdown handling.
- The sample-to-pixels delay is estimated at about 170 ms typical (115 ms best, 235 ms worst) by adding per-hop figures; no end-to-end measurement was made, and the 100 ms of it is the deliberate render delay.
- No firewall-blocked offline test was run; the offline claim rests on reading the code and one connection-sampling check.
- `OSGEARTH_REX_NO_POOL=1` was found against one NVIDIA driver and other GPUs were not tried, the exit hang that `exitProcess` works around has no known root cause, and frame time on another GPU or with vsync on was not measured.
- Between the end of an edit drag and the scene resend the object is drawn at its old place with no ghost; that gap (database write, FlightGear message, map refresh, one scene build and a frame) was not measured.
- The model cache is never emptied and the mesh cache is emptied wholesale at 512 entries, and `exitProcess` ends the process without destroying anything.
- Translucent beams and domes cost fill rate, so the frame cost grows with how much of the screen they cover (domes about 4.3 ms of 13.2 ms at 64 emitters), and a one-off installer-cache self-test run read 25.51 ms with no cause found.
- No requirement IDs trace to the 3D View, and the viewer is Windows-only (Win32 window, Winsock, `TerminateProcess`).
