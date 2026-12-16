# osgEarth 3D View (Sub-project E1) Design

**Date:** 2026-12-16
**Initiative:** STK parity, sub-project E. E1 is the second of four: E0 offline installers (merged `0c832022`), **E1 osgEarth 3D view**, E3 terrain and body masking, E2 user terrain import and editing. Order E0 → E1 → E3 → E2.
**Status:** approved in brainstorming (sections 1–4), awaiting spec review.

## 1. Goal

Give FlightCore its own 3D view of the scenario: DTED terrain with the local map imagery on it, the SUT and every emitter drawn with its model, position and attitude, and the sensor volumes, access lines, range rings/domes, trails and routes on top. FlightGear's flight dynamics drive the SUT, and FlightCore's existing emitter logic drives the emitters, so the 3D view shows exactly what FlightCore already computes. Emitters can also be moved and turned in 3D, and the change flows back into FlightCore.

**Rules that bind every part of E1:**

- **Offline only.** Nothing in the viewer or the FlightCore side touches the network. All data is on disk: DTED, map tiles and models. The viewer is never handed a URL other than a local file path or `127.0.0.1`.
- **Comments everywhere.** Every C++ and Python function and class has a comment or docstring saying what it does and how (project rule, `feedback_comment_style.md`).
- **Clean and easy to use.** One menu entry, one small toolbar, sensible defaults, no extra dialogs.
- **Smooth.** See the performance targets in section 9.
- **FlightCore is the single source of truth.** The viewer saves no settings or scenario data (only its log and a temporary terrain index). It draws what FlightCore sends, and it reports what the user did.

## 2. Scope

**In scope:**

- `fc3d.exe`, a C++ viewer program (section 3).
- The FlightCore side, `fgcore/view3d/` (section 4).
- The message link between them (section 5).
- Drawing (section 6), editing in 3D (section 7), start-up, docking, window controls and failures (section 8).
- Performance and testing (sections 9–10).
- Shipping in the E0 FlightCore setup (section 11).
- A full code walkthrough and the user docs (section 12).

**Out of scope:**

- Terrain and body masking: E3. E1 draws access exactly as FlightCore already decides it, with no new masking.
- Terrain import and editing: E2.
- The STK Sensor/Transmitter/Radar/Receiver/Fonts page gaps from 2026-12-15. They get their own gap analysis.
- Any change to the 2D map's behaviour.

## 3. The viewer program: `viewer3d/` → `fc3d.exe`

- **Language and libraries:** C++17. It uses osgEarth, OpenSceneGraph and GDAL, plus nlohmann-json, spdlog and Catch2 (tests only). All of these are already in the E0 C++ DevKit (`installer/cpp-packages.txt`). It has no Qt.
- **Build:** CMake + Ninja with the DevKit's MSYS2 UCRT64 GCC. Building needs the C++ DevKit installed on the build PC (from `installer/dist/CppDevKit-Setup.exe`). A new `local_paths.json` key, `devkit_dir`, points at that install.
- **Output:**
  - `cmake --install` puts `fc3d.exe` and everything it needs at `viewer3d/bin/` (git-ignored).
  - FlightCore looks for the viewer at `<FlightCore folder>/viewer3d/bin/fc3d.exe`, which is the same relative path in the repo and in an installed copy.
- **Start-up arguments:**
  - `--port N --token T` (required);
  - `--log PATH`;
  - `--data-root PATH`: the FlightCore folder, used to find the DTED, tiles and models;
  - `--selftest OUT.png`.

**Source layout.** One unit per job; each file has a header comment saying what it owns.

| File | Owns |
|---|---|
| `src/main.cpp` | Argument parsing, start-up order, the render loop, clean shutdown. |
| `src/log.{h,cpp}` | `fc3d.log` through spdlog: start-up lines, data paths found, a frame-time line once a minute, warnings. |
| `src/link.{h,cpp}` | TCP client to `127.0.0.1:port`, newline framing, and a reader thread that queues parsed messages for the render thread. It also queues outgoing messages. |
| `src/messages.{h,cpp}` | JSON → typed structs with validation. A bad message is logged and skipped, never applied half-way. |
| `src/dted_index.{h,cpp}` | Scans `terrain_data/dted/*/*.dt2` (and `.dt1`/`.dt0`) and builds one GDAL VRT over them in the viewer's temp folder (`GDALBuildVRT`). |
| `src/earth.{h,cpp}` | The osgEarth `Map`: the elevation layer from that VRT, a local XYZ imagery layer, the label-tile overlay layer, and no cache or network sources. |
| `src/objects.{h,cpp}` | One node per SUT or emitter: model loading (a coloured marker if the model is missing), label, placement (ground-clamped or absolute), attitude. |
| `src/smoothing.{h,cpp}` | Interpolates each moving object between its last two `state` samples, drawn about 100 ms behind. Pure maths, unit-tested. |
| `src/geometry.{h,cpp}` | Builds the meshes for beam cones, sector wedges, rings, domes and tubes. Pure maths in local ENU metres, unit-tested against hand-worked numbers. |
| `src/overlays.{h,cpp}` | Turns `geometry` meshes into scene nodes: beams, access lines, rings/domes, trails, routes; layer visibility. |
| `src/camera.{h,cpp}` | Earth manipulator, follow-SUT and look-at modes, and saving/restoring the camera pose. |
| `src/edit.{h,cpp}` | Picking, dragging on terrain, the rotate handle, the ghost preview, and sending `edit`. |
| `src/selftest.{h,cpp}` | The `--selftest` off-screen run (section 10). |
| `tests/*.cpp` | Catch2 unit tests (section 10). |

- **Offline data paths.** At start-up the viewer sets `GDAL_DATA` and `PROJ_DATA` to the `share/gdal` and `share/proj` folders it was shipped with. It also clears every osgEarth cache and network setting, so nothing tries to look outside the machine.

## 4. The FlightCore side: `fgcore/view3d/`

| File | Owns |
|---|---|
| `link.py` | The viewer process and its connection. It opens a `QTcpServer` on `127.0.0.1` with an OS-chosen port and a random one-time token, then starts `fc3d.exe` with both. It accepts exactly one connection, whose `ready` message carries the right token; any other connection is closed. It reads and writes JSON lines and emits Qt signals for incoming messages. It handles the start time-out, quit, kill-by-PID and crash detection. |
| `scene_feed.py` | Builds the outgoing messages from FlightCore's live data. `scene` is sent whenever emitters, attachments, routes or the 3D toggles change. `state` is sent on every telemetry tick, hooked where `MainWindow._on_sample` already updates the 2D map. It also resolves models (below) and applies incoming `edit` messages through the same code paths the Properties pages use. |
| `panel.py` | The 3D View frame: toolbar, embedding container, docked or top-level mode, full screen, the "stopped" message with **Restart**, and saving/restoring the frame state. |

- **Model resolving** (in `scene_feed.py`):
  - **Emitters:** the model comes from the platform profile's `model_path`, which is an absolute `.ac` path or one relative to FG_ROOT. If it is a FlightGear XML wrapper, FlightCore reads its `<path>` and `<offsets>` (x/y/z, pitch/roll/heading) and sends the `.ac` path plus those offsets. Animations are ignored.
  - **SUT:** the launched aircraft's model is found the same way, from its `-set.xml` `sim/model/path`.
  - **Missing model:** if nothing resolves, `model` is null and the viewer draws a coloured marker. Marine and Ship default to no model, which is today's behaviour too.
- **Settings:** the last camera pose, the toolbar toggles, docked/floating, the window geometry and full screen are saved in FlightCore's existing settings store (`fgcore/settings_store.py`).

## 5. The link and its messages

One TCP connection on `127.0.0.1`, with UTF-8 JSON, one object per line. Every message has a `type`.

**Units:** all values are SI.
- lat/lon in degrees;
- altitudes in metres above mean sea level;
- angles in degrees, with heading clockwise from true north;
- ranges in metres;
- times in seconds of FlightCore's monotonic clock.

### FlightCore → viewer

| `type` | When | Fields |
|---|---|---|
| `scene` | On connect, and whenever anything below changes | `objects`, `routes`, `basemap`, `labels_dir`, `layers`, `trail_seconds` (below) |
| `state` | Every telemetry tick (about 10 Hz) | `t`, `moving`, `access` (below) |
| `camera` | On user request | `mode`: `follow_sut`, `look_at` (+ `id`) or `pose` (+ `lat`, `lon`, `alt_m`, `heading_deg`, `pitch_deg`, `range_m`) |
| `visible` | When the frame is minimised or restored | `value`: bool. The viewer pauses rendering while it is false. |
| `standalone` | Embedding failed (section 8) | none. The viewer shows its own top-level window. |
| `quit` | When the 3D View closes or FlightCore exits | none |

**The `scene` message:**

- **`objects`** has one entry per drawn thing:
  - **Identity and kind:**
    - `id`: the marker id, or `"sut"`;
    - `kind`: `sut`, `facility`, `aircraft`, `marine` or `ship`;
    - `name`.
  - **Position and facing:**
    - `lat`, `lon`;
    - `alt_m`: for moving objects, the start value only;
    - `mast_height_m`: ground kinds;
    - `facing_deg`.
  - **Model and editing:**
    - `model`: `{path, offsets}` or null;
    - `editable`: true for facility, marine and ship.
  - **`attachments`**, each with:
    - `id`, `type` (`radar` or `sensor`), `colour`;
    - `mount_offset_m`: x/y/z in the body frame;
    - `point_az_deg`, `point_el_deg`;
    - `beam_h_deg`, `beam_v_deg`;
    - `sector`: `{az_min, az_max, el_min, el_max}` or null;
    - `range_m`;
    - `scans`: bool.
- **`routes`** is a list of `{owner_id, points: [{lat, lon, alt_m}]}`. These are the SUT and airborne-emitter routes and patterns, as the 2D map draws them.
- **`basemap`** is the tile folder the 2D map is currently using (`fgcore/data/tile_cache…`, layout `{z}/{x}/{y}.jpg`). **`labels_dir`** is the label-tile folder, or null.
- **`layers`** has these keys:
  - `beams`: bool;
  - `access`: bool;
  - `rings`: `off`, `ring` or `dome`;
  - `trails`: bool;
  - `routes`: bool;
  - `labels`: bool;
  - `edit`: bool.

**The `state` message:**

- **`moving`** has one entry per SUT or airborne emitter: `{id, lat, lon, alt_m, heading_deg, pitch_deg, roll_deg}`. Scanning attachments also get `beams: [{attachment_id, az_deg}]`.
- **`access`** is a list of `{emitter_id, attachment_id or null, target_id, detected, pd}`, taken unchanged from FlightCore's live detection results for this tick.

### Viewer → FlightCore

| `type` | When | Fields |
|---|---|---|
| `ready` | Once the window exists and the scene graph is built | `token`, `hwnd` (the native window handle, as an integer), `version` |
| `selected` | The user clicks an object | `id` |
| `edit` | The user releases a drag or rotate | `id`, then either `lat` + `lon`, or `facing_deg` |
| `key` | F11 or Esc is pressed while the viewer has focus | `key` |
| `camera_pose` | Every 2 s while the camera is moving, and just before quitting | `lat`, `lon`, `alt_m`, `heading_deg`, `pitch_deg`, `range_m` |

- **Unknown `type` or a bad field:** the receiver logs it and skips it.
- **Edits:** FlightCore validates every `edit`, for example that the id exists and is editable, and that lat/lon are in range. It applies the edit like a Properties change and then sends a new `scene`. Nothing the viewer sends is trusted as already applied.

## 6. What is drawn and how

- **Terrain:**
  - the GDAL VRT over the DTED files;
  - where there is no DTED, the ground is at sea level;
  - the elevation detail E1 needs is modest, and DTED Level 2 is more than enough.
- **Imagery:**
  - the chosen `basemap` folder as an XYZ spherical-Mercator layer from local files, zoom 4–12 as the tile cache holds;
  - the label tiles as a second, transparent layer when `labels` is on;
  - with no tiles, the globe is a plain grey.
- **Placement:**
  - Ground kinds (facility, marine, ship) are placed at the terrain height under them plus `mast_height_m`, using the same DTED that the view draws, so they sit on the drawn ground.
  - The SUT and aircraft use their absolute `alt_m`.
- **Attitude:**
  - Moving objects use heading/pitch/roll from `state`, smoothed as in section 3.
  - Ground objects use `facing_deg` as their heading.
- **Labels:** the name above each object, in screen space so they stay readable. Hidden when `labels` is off.
- **Beams** (`beams`):
  - each attachment is drawn from its mount point in the owner's body frame, so it turns with the platform;
  - with a `sector`, it is a translucent wedge over that az/el box out to `range_m`;
  - otherwise it is a cone of `beam_h_deg` × `beam_v_deg` along the pointing direction;
  - a scanning attachment also gets a narrower, brighter cone at the `az_deg` from `state`, matching the 2D map's beam wedge.
- **Access lines** (`access`): a line from the emitter's mount point to the target for every `access` entry. It is green when `detected` is true and red when it is false, and the label shows `Pd`.
- **Rings and domes** (`rings`):
  - `ring` is a circle of `range_m` draped on the terrain around each emitter;
  - `dome` is a translucent hemisphere of `range_m`.
- **Trails** (`trails`): the path of the SUT and each aircraft over the last `trail_seconds` (default 300). Points are only added at the end, so the line is never rebuilt.
- **Routes** (`routes`): 3D polylines at their altitudes, with a small marker at each waypoint.
- **Drawing rules:**
  - translucent shapes are drawn after the solid ones and do not write depth;
  - shapes are rebuilt only when `scene` changes;
  - osgEarth pages terrain and imagery by camera distance.

## 7. Editing in 3D

- **Edit mode:**
  - The toolbar's **Edit** toggle turns it on; it is off by default, so normal camera moves are never taken over.
  - In edit mode, the editable objects (facility, marine, ship) show a rotate handle: a ring around the object at ground level.
- **Moving an object:**
  - Press on an editable object and drag. A ghost copy follows the mouse across the terrain: the ray is intersected with the drawn terrain.
  - Releasing sends `edit {id, lat, lon}`.
- **Turning an object:** drag the rotate handle. The ghost turns, with its heading shown in whole degrees, and releasing sends `edit {id, facing_deg}`.
- **Cancelling:** Esc, or releasing over empty sky.
- **Non-editable objects:** the SUT and aircraft cannot be dragged, because their positions come from FlightGear and the flight patterns. Clicking any object, in any mode, sends `selected`, and FlightCore selects it as if it had been clicked on the 2D map.
- **After the edit:** the 2D map, the Properties pages and the detection all update from FlightCore's own data, because the edit went through FlightCore.

## 8. Start-up, docking, window controls and failures

- **Opening:**
  - **View ▸ 3D View** opens the frame and starts `fc3d.exe` (section 4).
  - The frame shows "Starting 3D View…" until `ready` arrives.
  - If `ready` has not arrived within 15 s, the frame shows "3D View did not start: <reason> (see fc3d.log)". FlightCore then kills that one process, by its PID.
- **Embedding:**
  - On `ready`, FlightCore wraps the viewer's window with `QWindow.fromWinId(hwnd)` and `QWidget.createWindowContainer` inside the frame.
  - The viewer keeps rendering on its own; FlightCore never draws 3D itself.
  - If embedding fails, FlightCore sends `standalone`, the viewer shows its own top-level window instead, and the reason is logged.
- **Docked or own window:**
  - By default the frame is docked in the main window.
  - A toolbar button pops it out to a **plain top-level window**, with the normal minimise, maximise, resize and close buttons, and docks it back again.
  - It is deliberately **not** a floating `QDockWidget` (session 78 gotcha: those override the window flags).
  - The viewer's window moves with the container, so popping in or out never restarts the viewer.
- **Full screen:** F11 toggles it and Esc leaves it. The keys work from FlightCore or from the viewer (via `key`).
- **Minimising:** minimising sends `visible false`, which pauses rendering; restoring sends `visible true`.
- **Closing:**
  - Closing the frame sends `quit`. If the process is still alive after 3 s, FlightCore kills that PID.
  - **View ▸ 3D View** reopens it, restoring the last camera, toggles, dock state, size and full screen.
  - Quitting FlightCore does the same `quit` → kill sequence, so no viewer is ever left running.
- **Failures:**
  - **Viewer crash or lost connection:** the frame shows "3D View stopped (see fc3d.log). [Restart]".
  - **Missing model:** a coloured marker is drawn, with a single warning per model in `fc3d.log` and FlightCore's log.
  - **No DTED:** flat terrain at sea level.
  - **No tiles:** a grey globe.
  - **Bad message:** logged and skipped, in either direction.
  - **A connection with the wrong token:** closed.

## 9. Performance targets

These are measured on this PC and logged:

- **Frame rate:** 60 fps at 1920×1080 with the SUT, 64 emitters and every layer on. The figure is the median frame time from `fc3d.log` over one minute, flying.
- **Python side:** building one `state` message costs FlightCore at most 2 ms (measured in a Python check), so the 2D map and detection are not slowed.
- **Start-up:** from **View ▸ 3D View** to the first drawn frame within 5 s.
- **How the targets are met:**
  - shapes are rebuilt only on `scene`;
  - trails only grow;
  - translucent shapes do not write depth;
  - terrain and imagery are paged;
  - rendering pauses while minimised;
  - the reader thread parses messages off the render thread.

## 10. Testing

- **C++ unit tests** (Catch2, `viewer3d/tests/`):
  - message parsing, including broken and partial lines;
  - the smoothing maths;
  - beam, sector, ring and dome geometry against hand-worked numbers;
  - the DTED folder scan and the VRT file list.
- **`fc3d --selftest OUT.png`:**
  - renders a fixed scene off-screen: Karnataka DTED, the bundled tiles, one facility, one aircraft and one beam;
  - checks that the terrain is not flat where DTED exists, that the image is not blank, and that the objects are visible;
  - reports the frame time;
  - exits 0 on success and 1 on failure.
- **Python checks** (`tests/check_view3d_*.py`, run with plain `python` like the existing checks):
  - the content of every message type built from real FlightCore data;
  - model resolving, including FlightGear XML wrappers with offsets;
  - start, stop, crash and time-out against a fake viewer script that speaks the protocol, including the wrong-token case;
  - edits applied exactly like Properties changes;
  - the 2 ms `state` budget.
  - Any real `MainWindow` uses a temporary `db_path` (`mainwindow_db_path_hardcoded.md`).
- **Live checklist for the user:**
  - fly FlightGear with emitters set up, and check the beams and access lines against the 2D map;
  - drag and turn a facility;
  - dock and undock, use F11, minimise, close and reopen;
  - check that no `fc3d.exe` is left running after quitting.

## 11. Shipping

- **Build:** `installer/build.py` gains a step that builds `fc3d.exe` with the DevKit (`devkit_dir`). It then copies into the FlightCore setup under `{app}\viewer3d\bin`:
  - `fc3d.exe`;
  - every DLL it needs. The list is worked out automatically with MSYS2's `ldd`, keeping the UCRT64 DLLs;
  - the osgPlugins and osgEarth plugin folders it loads;
  - `share/gdal` and `share/proj`.
- **Selfcheck:** the installation self-check (`installer/selfcheck.py`) gains a line that runs `fc3d --selftest` and expects exit 0.
- **Offline:** no step of the install, or of running the viewer, uses the internet.

## 12. Documents

- **Code walkthrough** (`certification/code_walkthrough/`): one record per E1 source file, C++ and Python, in the same DO-178C format as the existing records. Each one walks every function in order and says what it does and how, with honest findings. The records are:
  - `view3d_overview.md`, which covers:
    - the whole design;
    - the message format, field by field;
    - two end-to-end traces: a FlightGear telemetry sample becoming a drawn frame, and a 3D drag becoming a saved emitter change;
  - one record per file listed in sections 3 and 4.
  - `INDEX.md` gains their rows.
- **Comments:** every function and class says what it does and how.
- **User docs:**
  - `progress/HOW_TO_USE.md` gains a "3D View" section;
  - `progress/PROGRESS_LOG.md` gets this session's entry;
  - `INSTALL.md` gains a note on the 3D View and its selfcheck line.

## 13. Risks the plan checks first

The plan's first task is a short spike that proves each of these on this PC before anything else is built on it:

- The MSYS2 osgEarth package opens a GDAL VRT over `.dt2` files and a local-file XYZ layer, with no network attempts. A firewall-blocked run plus the log is the proof.
- An osgViewer window in another process embeds in a Qt `createWindowContainer` and keeps keyboard and mouse input. If not, the fallback is the viewer's own top-level window (section 8), and E1 still ships.
- FlightGear `.ac` models load through `osgdb_ac`.

If any of these fails, the plan records the finding and its ruling before continuing.

## Amendments (from the implementation plan, `docs/superpowers/plans/2026-12-16-osgearth-3d-view-e1.md`)

These rulings were made while writing the plan. Where they differ from the sections above, the ruling wins.

1. **Beams are computed by FlightCore every tick and sent in `state.beams`.** `scene` carries no attachment list, and every beam starts at its owner's origin (attachments have no mount offset in FlightCore's model).
2. **`scene` is rebuilt every 0.5 s and sent only when its JSON text changed**, plus at once after `ready`, a toolbar change and a 3D edit. Moving objects carry no position in `scene`.
3. **`state` is sent by a 10 Hz timer** while the view is visible, not from `_on_sample`, so airborne emitters move with FlightGear off.
4. **An exit with code 0 that FlightCore did not ask for means the user closed the viewer's own window.** The 3D View then closes. Any other exit is "3D View stopped".
5. **The SUT can't be selected from 3D.** `selected "sut"` is ignored.
6. **Route altitudes:** the SUT route is drawn at the SUT's altitude rounded to 500 ft (0 m before telemetry). An airborne emitter's route is drawn at its `target_altitude_ft`, and only once it has a live state.
7. **Extra files:**
   - `fgcore/view3d/beams.py`, `models.py`, `controller.py`;
   - `viewer3d/src/app.{h,cpp}` and `window.{h,cpp}`;
   - `viewer3d/build.sh` and `bundle.sh`.
8. **The C++ DevKit is installed on the build PC at `C:\msys64`.** The FlightCore setup's stage step builds the viewer with it (`devkit_dir` in `installer/local_paths.json`).
9. **The edit ghost is a translucent arrow with a heading label**, not a copy of the model.
10. **Range rings:** a ground or sea object's ring is a `CircleNode` draped on the terrain. An aircraft's is a level loop at its altitude. A dome is a hemisphere mesh.
11. **Performance is reported by `--selftest` as INFO, not as a pass/fail line**, because frame time depends on the PC. The numbers are recorded in the progress log.
12. **Labels are osgEarth `LabelNode`s**, white with a black halo, 14 px, not decluttered.
13. **Access lines are drawn only for platform attachments' detection results against the SUT** (the SUT's own attachments target platforms, which the 2D map already shows). They stop when FlightCore disconnects.
14. **Models are scaled up so they never draw smaller than 2 px per metre**, capped at 5000×, so a distant emitter stays visible.
15. **`ViewerLink`'s signals:**
    - `ready(hwnd)`;
    - `message(dict)`;
    - `failed(reason)`: never became ready, including the 15 s start time-out;
    - `stopped(closed_by_user)`: an exit nobody asked for, after `ready`.
16. **The dock is not one of MainWindow's managed docks.** The Layout presets never move it. **View ▸ 3D View always opens** (show and raise); it never toggles.
17. **F11 and Esc are panel shortcuts in FlightCore** and `key` messages from the viewer, so they work wherever the keyboard is.
18. **Embedding is checked 1 s after `ready` and after each pop in or out**, with `GetAncestor(hwnd, GA_ROOT)`. A failure sends `standalone`.
19. **The embedding risk (section 13) is proven in the plan's Task 9** (`tests/check_view3d_embed.py`, a real viewer in a real frame), not in the first task. Embedding needs the interactive viewer (Task 4) and the Qt frame (Task 9). The standalone fallback, built in Task 4, keeps a failure from blocking E1.
20. **Walkthrough records:** a C++ header and its `.cpp` share one record, and small related units share one (for example `messages` and `link`). Every function still gets its own entry. The records are listed in the plan's Tasks 11 and 12.
