# Code Walkthrough: self-test and unit tests (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 17 (`viewer3d/src/selftest.h`) + 1,224 (`selftest.cpp`) + 60 (`viewer3d/tests/test_dted_index.cpp`) + 147 (`test_geometry.cpp`) + 102 (`test_link.cpp`) + 220 (`test_messages.cpp`) + 54 (`test_smoothing.cpp`), counted with `wc -l` (698 and 124 when first written; E3 added 526 and 96; `test_masks.cpp` is counted in `view3d_masks_cpp.md`).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

Two kinds of check. The eight Catch2 files (`test_dted_index`, `test_messages`, `test_link`, `test_geometry`, `test_smoothing`, `test_masks`, `test_terrain_tiles`, `test_terrain_job`) test the window-free code (`fc3dcore`) directly and run in `ctest` during `build.sh`. The self-test, `fc3d.exe --selftest OUT.png`, proves the whole viewer works on this PC without showing anything: it renders a fixed scene off-screen at 1920 x 1080, drives the real handlers with synthetic events and prints one line per check. It is also what the installer runs to prove the shipped viewer starts (Task 10). See [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 `runSelftest(app)` (`selftest.cpp`)

Returns 0 when every check passes, 1 otherwise. In order:

1. Allocates a 1920 x 1080 RGBA `osg::Image` and attaches it to the camera's colour buffer (the frame-buffer object `App::init` made). Points `App::setSender` at a list, so every line the viewer would send is captured in `sent`.
2. `lookAt` (13.2 N, 77.65 E, range 60 km, pitch -35 degrees), then `renderFor(20 s)` so terrain and imagery near the camera finish loading. Then `checkTerrain` and `checkImage`.
3. **`close` step.** `lookAt` Nandi Hills at range 3 km, pitch -60 degrees, focal point at sea level, which puts the camera about 1 km above the 1,440 m summit; renders frames for 5 s. It passes if at least one frame rendered (it asserts survival only). This view crashed the NVIDIA driver in the terrain draw before `OSGEARTH_REX_NO_POOL=1` was set.
4. `loadTestScene`, frame the scene from 3 km above the facility using `terrainHeight` for the focal altitude, `flyTestScene` for 5 s, then `checkObjects`, `checkPick`, `checkOverlays`, `checkEdits`.
5. `timePerformanceScene`, then write the PNG with `osgDB::writeImageFile`.
6. Prints every line to stdout and to the log (`selftest: ...`), then `SELFTEST_OK frame_ms=<median>` or `SELFTEST_FAILED`, flushes, clears the sender and returns.

### 2.2 Helpers (anonymous namespace)

- **`Report`**: `add(passed, name, detail)` appends `OK    name  detail` or `FAIL  name  detail` and keeps `ok` false after any failure; `info(name, detail)` appends an `INFO` line that never fails the run (used for the frame time).
- **`renderFor(app, seconds)`**: calls `viewer.frame()` in a loop until the time is up.
- **`lookAt(app, lat, lon, range, pitch, alt)`**: sets the manipulator's viewpoint instantly (heading 0).
- **`testSceneJson(app)`**: the fixed scene as a JSON string, exactly as FlightCore would send it: the SUT; facility `1` "Nandi radar" at 13.3702, 77.6835, mast 10 m, facing 45 degrees, range 40,000 m, FlightCore's static ground-radar model, editable; aircraft `2` "Bandit" with no model, range 30,000 m; two routes (the SUT's 3 points and the aircraft's 2); the basemap `<data-root>/fgcore/data/tile_cache`; all layers on, rings `ring`, edit on, trail 300 s.
- **`testStateJson(t, sutLat)`**: one state: the SUT at `sutLat`, 77.72 E, 2,500 m, heading north, pitch 2, roll 10; aircraft `2` 4 km north of the facility at 3,000 m heading 270; a 60 x 20 degree sector beam on the facility toward north-east; a 10 x 10 degree cone on the aircraft pointing west, 5 degrees down; access lines from both to the SUT with Pd 0.9 (detected) and 0.1 (not).
- **`applyJson(app, line, report, name)`**: parses with the **real** `parseLine` and applies with `App::apply`; a parse failure fails the named check. So the test scene doubles as a parser check.
- **`loadTestScene`**: applies the scene, then the first state.
- **`flyTestScene(app, report, seconds)`**: for the given time, every 100 ms applies a state with the SUT 0.0005 degree further north, and every frame calls `App::updateScene` and `viewer.frame()`. This gives the smoother two samples and grows the SUT trail.
- **`checkTerrain`**: Nandi Hills must read above 1,000 m and more than 200 m higher than Bengaluru, and the Arabian Sea point must be below 50 m if it has data (the check is lenient when the sea point has no DTED data).
- **`checkImage`**: asserts the layer `fc3d-basemap` exists with a non-error `Status`, and that the brightness (0.299 R + 0.587 G + 0.114 B) standard deviation over the frame is above 10 of 255. The layer check was added because lit relief alone could colour the frame; this is the offline-imagery evidence in the overview.
- **`checkObjects`**: three objects; the facility's model loaded (not a marker); SUT and aircraft placed; the aircraft is a marker.
- **`checkPick`**: projects the facility's bounding centre and searches square rings of radius 0 to 12 px for a pixel where `pickAt` returns id `1` as the object and not the handle (a mast and dish leave gaps at the centre). Fails if the point is off screen. Then `pick_empty`: pixel (10, 10) must find nothing.
- **`checkOverlays`**: 2 beams, 2 access entries, 2 rings, SUT trail at least 20 points, 2 routes and 5 route vertices.
- **`perfSceneJson(app, n)`**: the SUT, `n` facilities (default 64, `--emitters`) on an 8-wide grid 0.05 degree apart (about 5.5 km) around Nandi Hills, each with the radar model, a 40 km range shown as a dome and a facing of `(i x 37) % 360`; two aircraft emitters (ids 900, 901, 30 km range); routes for the SUT and aircraft 900; all layers on, rings `dome`.
- **`perfStateJson(t, n, sutLat)`**: the SUT moving north, the two aircraft flying small circles (about 5 km radius), one 60 x 20 degree sector beam per facility each turning at its own angle (36 degrees per second plus 10 degrees per facility), two cones for the aircraft, and an access line per emitter alternating detected and not.
- **`timePerformanceScene`**: applies the scene, checks `perf_overlays` (66 domes, 2 routes with 5 vertices, dome alpha within the 0.35 budget), looks at the grid from 60 km at pitch -35, then loops: a state every 6th frame (10 Hz at 60 fps), `updateScene`, `frame`. The first 10 s are warm-up (tiles and models load); the next 300 frames (`kPerfFrames`) are timed. Checks `perf_trails` (both aircraft trails at least 20 points, 66 beams and access entries, beam alpha within budget), logs `INFO performance  median X ms over 300 frames, 64 emitters, every layer on, 1920x1080` and returns the median. The text "1920x1080" is hard-coded.
- **`makeEvent(app, type, x, y, key)`**: a `GUIEventAdapter` as the handlers receive it: input range equal to the viewport, y increasing upwards, left button (mask 0 on release), the key code.
- **`feed(app, events)`**: for each event calls `EditHandler::handle`, marks the event handled if it was used, then calls the `KeyForwarder`, then `updateScene` and one frame, like the viewer's handler order.
- **`pixelOfLocal(app, id, local, x, y)`**: projects a point given in an object's ENU frame to a window pixel.
- **`pickPixel(app, id, x, y)`**: the same ring search as `checkPick`, for any id.
- **`checkEdits`**: see [view3d_edit.md](view3d_edit.md) section 4 for each line (`edit move`, `edit rotate`, `select`, `key`, `edit esc cancel`, `edit sky cancel`, `edit right button`, `edit cancel swallows`). The cancel tests use a camera pitch of -8 degrees so the top of the screen shows sky.

### 2.3 Exit

`main` calls `exitProcess(runSelftest(app))`, so the process ends by `TerminateProcess` after stdout and the log are flushed.

### 2.4 Catch2 tests (`tests/*.cpp`)

| File | Test cases | What each proves |
|---|---|---|
| `test_dted_index.cpp` | "findDtedFiles keeps the finest level per cell"; "findDtedFiles on a missing folder is empty"; "buildDtedVrt with no files fails with a reason" | A dt2 file beats a dt1 in the same cell, a `.txt` is ignored, results are sorted; a missing folder gives an empty list; an empty input fails with a message. |
| `test_geometry.cpp` | "directionEnu points along the compass"; "bodyToEnu turns FlightGear's axes into heading, pitch and roll"; "angle helpers"; "enuOffset gives metres east and north"; "coneMesh is an apex, a ring and a cap"; "sectorMesh surface, sides and full circle"; "modelOffsets matches SimGear: pitch, then roll, then heading, all right-handed"; "meshes are wound outward"; "wrap360 never returns 360"; "zero step counts still give finite meshes" | The compass and attitude conventions, the offset matrix order, mesh vertex and triangle counts, outward winding of every face, `wrap360(-1e-20) == 0`, and that zero step counts do not divide by zero. |
| `test_messages.cpp` | "scene parses objects, routes and layers"; "state parses moving poses, beams and access with null pd"; "small messages parse"; "bad lines are refused with a reason"; "outgoing lines use the protocol's names" | Every field of scene and state lands in the struct; null `pd` and `attachment_id` become empty; visible, standalone, quit and the camera modes pose and look_at parse; six kinds of bad line are refused with the field in the message; the outgoing lines use the protocol names and the right field sets. |
| `test_link.cpp` | "Link receives, skips bad lines, sends and notices close"; "Link reassembles a split line and refuses a second connect" | A real local socket pair: good lines delivered, the bad one skipped, `send` writes `line\n`, `drain` reports the close; a line split across two sends arrives whole, a second `connect` is refused. |
| `test_smoothing.cpp` | "Smoother is empty before the first sample and holds a single one"; "Smoother interpolates and clamps"; "Smoother restarts on a non-increasing time"; "interpolate crosses the date line the short way" | Empty and single-sample behaviour, interpolation and clamping at both ends, history reset, and the date-line and 350-to-10 degree short-way cases. |

## 3. Known limitations

- `terrain` accepts a missing sea height (`!haveSea ||`), so a DTED set with no sea tile does not fail that part.
- The `move` check asserts only that one edit line arrives with a distance between 10 m and 2 km, not its direction or exact value.
- `pick_empty` is a weak negative probe: terrain is not in the pick root, so any pixel without an object returns nothing.
- The `close` check asserts that frames rendered; it cannot see a GL error or a corrupted image.
- The self-test does not count GL errors. A missing `osgdb_stbdxt` plugin (see [view3d_build.md](view3d_build.md)) would not fail it.
- `buildDtedVrt`'s success path has no Catch2 test (only the self-test covers it).
- Several Catch2 gaps: no wrong-type rejection test for the message parser; no test of `shortestDelta` at exactly 180 degrees; no combined heading, pitch and roll case for `bodyToEnu`.
- Frame time is the render time of one `updateScene` plus `frame()` call; with vsync off it excludes waiting for the display. The interactive viewer runs with vsync on.
- The "1920x1080" in the performance line is a string, not read from the viewport.
- The self-test cannot run without a GPU and OpenGL driver.

## 4. Verification

- `ctest` (`fc3d_tests`) runs the Catch2 cases in section 2.4 on every `build.sh`, including the final review's "findDtedFiles finds imported tiles one folder deeper". Final fix-wave run: `BUILD_FC3D_OK`, self-test `SELFTEST_OK frame_ms=12.96`.
- `fc3d --selftest` is run by hand and by the installer (`installer/build.py` `selftest_viewer`, `installer/selfcheck.py` `check_viewer3d`). Reports: Task 1 printed "OK terrain Nandi 1441 m, Bengaluru 888 m, sea 0 m" and the imagery line; Task 5 reached `SELFTEST_OK frame_ms=12.91` with the performance scene; Task 6 reported 12.86 and 14.08 in two runs; Task 10's installer-side runs reported 13.03 and (a first run in the installer cache) 25.51.
- The self-test's own checks (the `OK`/`FAIL` lines above) are not themselves tested; they were exercised against deliberately broken inputs in Task 1 (`--data-root` without a tile cache gives `FAIL imagery` and exit code 1).

## 5. E3 update (terrain and body masking)

New self-test steps (`selftest.cpp`), all using the Python-written fixture (`tests/data/mask_fixture.fcmask`: an antenna 25 m above MSL at 12.0 N, 77.0 E, with a straight north-south ridge 5 km east) found at **`<dataRoot>/tests/data/mask_fixture.fcmask`** (`fixtureMaskPath`, line 271). This path is under the data root, not compiled in from the dev tree: the installer exports every tracked file (`git archive`), so the fixture ships with the app and the installed self-check passes on a second PC (a Task 10 review fix: the first design compiled `FC3D_TEST_DATA` into the viewer and failed on every installed PC). `FC3D_TEST_DATA` is now defined for `fc3d_tests` only (`CMakeLists.txt` line 69).

Run order in `runSelftest`: after `close`, **`checkSutViewshed`** (line 674); after `checkOverlays` and `checkEdits`, **`checkViewshed`** (line 338), **`checkMaskOverlays`** (429; when the fixture could not be loaded it reports `mask_fixture` FAIL with the path and returns, instead of crashing on the missing table), **`timeViewshed`** (696), then `timePerformanceScene`, then **`timeMaskOverlays`** (834), so the E1 `performance` INFO line is unchanged.

| Check | What it proves |
|---|---|
| `viewshed_sut` | A viewshed for the SUT's altitude is not drawn while the SUT has no position and is drawn once it has one. |
| `viewshed` | Camera 60 km above the table's antenna looking down; frames with the viewshed off and on differ in at least 5% of pixels (a shader that failed to compile changes nothing) and at least half the centre 200 x 200 pixels are tinted. **Orientation:** the 21 x 21 pixel box around ground 10 km west must be mostly green and the box 10 km east (behind the ridge) mostly dark red; a swapped east/north axis or mirrored bearing would fail. |
| `fence` | None shown with the layer off; with it on one fence with more than 100 sheet vertices; the ground below visibly tints from above. |
| `fence_outline` | Every outline segment joins neighbouring bearings' ridge points although the fixture has bearings whose ridge is past 50 km (no chord across the gaps; widest 0.6 degree). |
| `ridge` | An access line with reason `terrain` and a ridge shows one marker, placed within centimetres of the ridge point. |
| `access_reasons` / `access_e1` | With the layer on, lines are reason-coloured and a missed label carries " · <reason>"; with it off, E1's red, no suffix and no marker. |
| `cut_cache` / `cut_beams` / `cut_body` | The same state again rebuilds no cut beam, a beam turned one degree is rebuilt; a 2 x 2 degree cone at bearing 90 and 60 km long is cut to within 7 km on the fixture's 3.13 degree ridge (reaches 60 km with `cut_beams` off); a body mask blocking everything collapses the beam to its apex. |
| `reason` | `reasonColour("body")` is magenta. |
| `viewshed_layers` | The fixture fed under 16 ids gives 16 viewshed layers. |
| `viewshed_perf` (INFO, not judged) | Those 16 emitters: the median frame-time cost of turning the viewshed on (spec target +3 ms; PROGRESS_LOG records +1.2 to +1.7 ms, and later INFO-only runs vary from run to run). |
| `mask_overlays` | The 64-facility performance scene with fences and cut beams on has 64 fences and 64 cut beams. |
| `mask_perf` (INFO, not judged) | That scene with them on against off: median -0.5 to +0.6 ms over runs (spec target +1 ms). |
| `mask_perf_in_view` (INFO, not judged) | The 64 identical fences stacked in view: about +2.7 to +3.1 ms; the open decision recorded in `view3d_overlays.md` section 6. |

**Frame times never fail the run** (final review fix I2). The installer runs this self-test on the user's PC, where a slower GPU would otherwise report a working viewer as broken; only the counts above are judged. The timed frame counts (`kViewshedFrames` 120, `kPerfFrames` 300, `kMaskFrames` 150) are kept low for the installer's 180 s limit: a full run took 132 s with the earlier 300, 600 and 600, and 91 s now.

Catch2: `test_masks.cpp` (6 cases, `view3d_masks_cpp.md` section 4) and three new cases in `test_messages.cpp`.
**Note:** launched from Git Bash the self-test's frame times are distorted (a different GL environment); run it from PowerShell or a clean `PATH`, as the installer does. Mutation runs in the Task 11 report (reversed fence winding, cut limit always infinity, a ridge marker on reason body, wrong body colour, a 2 ms busy-wait while the fence is shown) each failed the intended check.

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `fc3d --selftest` renders a fixed scene off-screen at 1920 x 1080 and drives the real handlers with synthetic events, so it proves the whole viewer works on a PC without showing anything, and the installer runs the same check on the shipped copy.
- `applyJson` parses with the real `parseLine` and applies with `App::apply`, so the test scene doubles as a parser check.
- The `close` step (a camera about 1 km above Nandi Hills) is the regression guard for the NVIDIA driver crash that `OSGEARTH_REX_NO_POOL` fixed.
- E3's `viewshed` check also tests orientation: ground 10 km west of the fixture ridge must be green and 10 km east dark red, so a swapped east/north axis or mirrored bearing fails, and a shader that failed to compile fails the 5% pixel-difference test.
- Frame times never fail the run (final review fix I2), so a slower GPU on the user's PC does not report a working viewer as broken; only counts and correctness are judged.
- The fixture is read from `<dataRoot>/tests/data/mask_fixture.fcmask`, not compiled in, so the installed self-check passes on a second PC.
- Mutation runs in the Task 11 report (reversed fence winding, cut limit always infinity, wrong body colour, a 2 ms busy-wait) each failed the intended check.
- The eight Catch2 files (the five from E1, `test_masks.cpp`, `test_terrain_tiles.cpp` and `test_terrain_job.cpp`) run in `ctest` on every `build.sh` and check the window-free code without a GPU.

**Cons and limits**

- The self-test needs a GPU and an OpenGL driver, and it does not count GL errors, so a missing `osgdb_stbdxt` plugin would not fail it.
- Several checks are weak by design: `pick_empty` (terrain is not in the pick root), the `move` check (only a 10 m to 2 km distance), and the `close` check (only that a frame rendered).
- The `terrain` check accepts a missing sea height, so a DTED set with no sea tile still passes that part.
- The self-test takes about 162 s with E2's checks (it was 284.9 s before they were shortened), and the shortened waits leave less slack on a slow PC against the 250 s installer time-out.
- Frame time is one `updateScene` plus `frame()` call with vsync off, so it excludes the display wait of the interactive viewer; the `1920x1080` in the performance line is a hard-coded string, and launched from Git Bash the frame times are distorted.
- The `viewshed_perf`, `mask_perf` and `mask_perf_in_view` lines are INFO only and never judged, and the self-test's own OK or FAIL logic is not itself tested beyond a deliberately broken run in Task 1.
- Catch2 gaps remain: no wrong-type rejection test for the message parser, no `shortestDelta` at exactly 180 degrees, no combined heading, pitch and roll `bodyToEnu`, and no success test for `buildDtedVrt`.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 tasks 4, 10 and 11, in `viewer3d/src/selftest.cpp` (968 lines added). New steps, all part of the one run: `checkTerrainEdits` (`terrain_apply`, `terrain_no_flash`, `terrain_heights`, `terrain_edges`, `terrain_objects`, `terrain_detail`, `terrain_seam`, `terrain_import`, `terrain_window_read`, four `terrain_picture_*` lines with a hairline-crack count, and the INFO lines `terrain_redraw` and `terrain_read_cost`), `checkTerrainTools` (the `terrain_tools_*` lines for the 3D tools; it runs after the E3 pixel checks because its look-down render would break `viewshed` and `fence_draws`) and `timeTerrainLayers` (`terrain_perf` with 2 imports and 50 edit tiles against +1 ms; `terrain_ui_perf` with the editor open and 50 outlines against its own limit of **+2 ms**, a ruling because outlines exist only while editing and the measurement noise is about +/-0.5 ms).

**Run time.** The self-test took 284.9 s once E2's checks were in and was cut to **162.1 s** (61 OK lines, 0 FAIL) by the one-window tile read and shorter waits (`settlePicture` minimum 16 s removed; detail views, pictures and settles shortened; `terrain_objects` polls instead of waiting a fixed 8 s). `installer/selfcheck.py`'s `VIEWER_SELFTEST_TIMEOUT_S` is now **250 s** (1.5 x 162 s, rounded up). The shortened waits leave less slack on a slow PC.
**Catch2 added.** `test_terrain_job.cpp` (18 cases), `test_terrain_tiles.cpp` (3) and the terrain cases in `test_messages.cpp`.
