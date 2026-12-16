# osgEarth 3D View (E1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A C++ osgEarth viewer program (`fc3d.exe`) that FlightCore starts, feeds over a localhost link and shows inside its own window, drawing DTED terrain with the local map tiles, the SUT and every emitter with models and attitude, beams, access lines, rings/domes, trails and routes, and letting the user drag and turn ground emitters in 3D.

**Architecture:** `viewer3d/` is a standalone C++17 program built with the C++ DevKit's MSYS2 UCRT64 GCC (CMake + Ninja). It renders into its own hidden Win32 window, connects to FlightCore on `127.0.0.1`, sends `ready` with the window handle, and FlightCore embeds that window in a Qt frame (docked or a plain top-level window). FlightCore (`fgcore/view3d/`) stays the single source of truth: it builds `scene` / `state` JSON lines from its live data and applies the viewer's `selected` / `edit` messages through its existing Properties code path.

**Tech Stack:** C++17, osgEarth 3.8.1, OpenSceneGraph 3.6.5, GDAL 3.13.3, nlohmann-json 3.12.0, spdlog, Catch2 3.16.1 (all from the E0 C++ DevKit); Python 3.14 + PySide6 (FlightCore).

**Spec:** `docs/superpowers/specs/2026-12-16-osgearth-3d-view-e1-design.md` (read its "Amendments" section: the plan's rulings below are written into it).

## Global Constraints

- **Offline only.** Nothing in `fc3d.exe` or `fgcore/view3d/` touches the network. The viewer is only ever handed local file paths and `127.0.0.1`. No URL with `http` appears anywhere in E1 code.
- **Comments everywhere.** Every C++ and Python function, class and file has a comment or docstring saying what it does and how (not only why). This is a standing user rule.
- **Toolchain.** The C++ DevKit at `C:/msys64` (MSYS2 UCRT64). Run its tools with `C:/msys64/usr/bin/bash.exe -lc "<script>"` and the environment `MSYSTEM=UCRT64`, `CHERE_INVOKING=1`. Never prefix anything with `MSYS_NO_PATHCONV=1`. The installed headers under `C:/msys64/ucrt64/include` are the authority for every osgEarth/OSG/GDAL name. If a symbol in this plan differs from the header, use the header's name, keep the behaviour, and say so in the report.
- **Protocol.** TCP on `127.0.0.1`, UTF-8 JSON, one object per line (`\n`), and every object has a `type`.
  - **Units:** SI. Lat/lon in degrees, altitudes in metres above mean sea level, angles in degrees with heading clockwise from true north, ranges in metres.
  - **Object ids are strings:** `"sut"` or the marker id in decimal (`"12"`).
  - **Message names, exactly:**
    - FlightCore → viewer: `scene`, `state`, `camera`, `visible`, `standalone`, `quit`;
    - viewer → FlightCore: `ready`, `selected`, `edit`, `key`, `camera_pose`.
- **Paths.**
  - Viewer sources go in `viewer3d/` and the build tree in `viewer3d/build/`. The runnable program, with every DLL, plugin and data folder it needs, is installed to `viewer3d/bin/`. Both `build/` and `bin/` are git-ignored.
  - FlightCore runs `<repo root>/viewer3d/bin/fc3d.exe`.
- **Timings.**
  - start-up time-out 15 s;
  - quit grace 3 s, then kill that one PID;
  - `state` at 10 Hz;
  - `scene` checked every 0.5 s and sent only when changed;
  - `camera_pose` at most every 2 s while moving;
  - drawing runs 100 ms behind the newest `state`;
  - trails default to 300 s.
- **Performance targets** (spec section 9):
  - 60 fps (median frame ≤ 16.7 ms) at 1920×1080 with the SUT, 64 emitters and every layer on;
  - building one `state` message ≤ 2 ms in Python;
  - **View ▸ 3D View** to the first frame ≤ 5 s.
- **Python checks.**
  - Run them with plain `python` from the repository root; the `.venv` is broken.
  - Qt runs offscreen (`QT_QPA_PLATFORM=offscreen`).
  - Any real `MainWindow` gets a temporary `db_path`, never the real `flightgear_logs.sqlite3`.
  - Plain asserts, ending with a `*_OK` line, in the style of `tests/check_property_pages.py`.
- **Searching:** never recursive-grep `fgcore/` or the repository root; grep named files only.
- **Git.**
  - Stage by explicit path.
  - Never stage `.claude/settings.json`, `certification.rar`, `graphify-out/`, `.claude/worktrees/` or `fgcore/launcher/flightgear_launcher.py`.
  - Never run `git stash`.
  - Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Processes:** stop only processes you started, by PID.
- **No live screen automation.** Never simulate OS mouse or keyboard input. Feeding `osgGA` events in-process to the viewer's own handler is fine. A check that briefly shows a window is fine.
- **Windows switches** (`/VERYSILENT` and the like) are run from PowerShell, not Git Bash.

## Rulings made while planning (written into the spec's Amendments)

1. **Beams are computed by FlightCore, every tick.**
   - **What:** each radar/sensor's current volume is computed with the same functions the 2D wedges use (`beam_direction`, `scan_coverage`, `sensor_boresight`, `beamwidths_deg`, `antenna_sector`). It is sent in `state.beams` as `{owner_id, attachment_id, shape, faint, az_deg, half_az_deg, el_deg, half_el_deg, range_m, colour}`.
   - **Why:** tracking, targeted and spinning beams move every tick, and a second copy of that maths in C++ would drift.
   - **What it changes in the spec:**
     - `scene` objects carry no attachment list;
     - attachments have no mount field in FlightCore's model, so every beam starts at its owner's origin.
2. **`scene` is rebuilt every 0.5 s and sent only when its JSON text differs from the last one sent, and right after a 3D edit.** This catches every change source (Properties, map drags, attachments, basemap, toggles) without hooking each one. Moving objects carry no position in `scene`, so flying doesn't resend it.
3. **`state` is sent by a 10 Hz timer, not from `_on_sample`.** Airborne emitters then move in 3D even with FlightGear off.
4. **A viewer exit with code 0 that FlightCore didn't ask for counts as "closed by the user"** (its own window's ✕ in standalone mode). Any other exit is "3D View stopped".
5. **The SUT can't be selected from 3D.** Clicking it sends `selected "sut"`, which FlightCore ignores; only markers are selectable.
6. **The SUT route is drawn at the SUT's altitude rounded to 500 ft.** Emitter routes use each aircraft's `target_altitude_ft`.
7. **Extra files beyond the spec's tables:**
   - `fgcore/view3d/beams.py`, `models.py` and `controller.py`;
   - `viewer3d/src/app.{h,cpp}`, which applies messages and owns the parts;
   - `viewer3d/src/window.{h,cpp}`: the native window and the GL context;
   - `viewer3d/build.sh` and `viewer3d/bundle.sh`.
8. **The C++ DevKit is installed on this PC at `C:\msys64`** (Task 1) from `installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe`, because building the viewer needs it.
9. **The ghost preview is a translucent arrow with a heading label, not a copy of the model.** It's clearer and needs no model-transparency shader work.

## File map

**C++ viewer** (`viewer3d/`)

| File | Task | Responsibility |
|---|---|---|
| `CMakeLists.txt` | 1 (extended later) | Targets `fc3dcore` (pure code, unit-tested), `fc3d` (the program, WIN32 subsystem) and `fc3d_tests`. |
| `build.sh` | 1 | Configure, build, run the tests, install to `bin/`, bundle the runtime. |
| `bundle.sh` | 1 | Copies every DLL `fc3d.exe` and its plugins need, the OSG/osgEarth plugins, and `share/gdal` + `share/proj` into `bin/`. |
| `src/log.{h,cpp}` | 1 | `fc3d.log` through spdlog. |
| `src/dted_index.{h,cpp}` | 1 | DTED folder scan and GDAL VRT. |
| `src/window.{h,cpp}` | 1 | The hidden Win32 window and the OSG GL context on it. |
| `src/earth.{h,cpp}` | 1 | osgEarth map: elevation and XYZ imagery layers, terrain sampling. |
| `src/app.{h,cpp}` | 1 (extended in 4–6) | Options, start-up, the render loop, message dispatch. |
| `src/selftest.{h,cpp}` | 1 (extended in 4–6) | `--selftest` checks. |
| `src/main.cpp` | 1 | Command line → `App`. |
| `src/messages.{h,cpp}` | 2 | JSON ↔ typed structs. |
| `src/link.{h,cpp}` | 2 | Winsock TCP client with a reader thread. |
| `src/geometry.{h,cpp}` | 3 | Rotations, ENU helpers, cone/sector meshes. |
| `src/smoothing.{h,cpp}` | 3 | Pose interpolation. |
| `src/objects.{h,cpp}` | 4 | Model/marker nodes, labels, placement, attitude. |
| `src/camera.{h,cpp}` | 4 | EarthManipulator, follow / look-at / pose, `camera_pose`. |
| `src/overlays.{h,cpp}` | 5 | Beams, access lines, rings/domes, trails, routes. |
| `src/edit.{h,cpp}` | 6 | Picking, select, drag/rotate with the ghost, keys. |
| `tests/test_*.cpp` | 1–3 | Catch2 tests. |

**FlightCore side**

| File | Task | Responsibility |
|---|---|---|
| `fgcore/view3d/__init__.py` | 7 | Package marker with a docstring. |
| `fgcore/view3d/link.py` | 7 | `ViewerLink`: server, process, token, JSON lines, time-outs. |
| `tests/fake_fc3d.py` | 7 | A fake viewer speaking the protocol, for the checks. |
| `fgcore/view3d/models.py` | 8 | `.ac` / XML-wrapper / `-set.xml` model resolving. |
| `fgcore/view3d/beams.py` | 8 | 3D beam volumes from FlightCore's antenna maths. |
| `fgcore/view3d/scene_feed.py` | 8 | `SceneInputs` / `StateInputs` → `scene` / `state` dicts; access entries; edit validation. |
| `fgcore/view3d/panel.py` | 9 | The frame contents: toolbar, embed host, messages. |
| `fgcore/view3d/controller.py` | 9 | Dock/top-level frame, timers, settings, wiring. |
| `fgcore/gui/main_window.py` | 9 | View ▸ 3D View, the `view3d_*` host methods, the shared `_coverage_items`, shutdown. |
| `fgcore/gui/widgets/map_view.py` | 9 | Two read-only getters (`active_tile_dirs`, `pattern_previews`). |
| `fgcore/settings_store.py` | 9 | `get_view3d_state` / `set_view3d_state`. |
| `installer/build.py`, `installer/selfcheck.py`, `installer/flightcore.iss`, `installer/local_paths.example.json` | 10 | Building, staging and self-checking the viewer; uninstall removes `fc3d.log`. |
| `certification/code_walkthrough/*.md` | 11–12 | Code walkthrough records. |
| `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`, `INSTALL.md` | 12 | User docs. |

**Checks** (`tests/`):
- `check_view3d_link.py` (Task 7)
- `check_view3d_feed.py` (Task 8)
- `check_view3d_panel.py` (Task 9)
- `check_view3d_embed.py` (Task 9; real window)
- `check_installer_selfcheck.py` (extended in Task 10)

---

### Task 1: DevKit on this PC, viewer build skeleton, terrain and imagery self-test

This task also proves spec section 13's first and third risks: osgEarth reads the DTED VRT and local tiles with no network use, and FlightGear `.ac` models load.

**Files:**
- Create:
  - `viewer3d/CMakeLists.txt`, `viewer3d/build.sh`, `viewer3d/bundle.sh`;
  - `viewer3d/src/log.h`, `log.cpp`;
  - `viewer3d/src/dted_index.h`, `dted_index.cpp`;
  - `viewer3d/src/window.h`, `window.cpp`;
  - `viewer3d/src/earth.h`, `earth.cpp`;
  - `viewer3d/src/app.h`, `app.cpp`;
  - `viewer3d/src/selftest.h`, `selftest.cpp`;
  - `viewer3d/src/main.cpp`;
  - `viewer3d/tests/test_dted_index.cpp`.
- Modify:
  - `.gitignore`, which gains `viewer3d/build/` and `viewer3d/bin/`;
  - `.gitattributes`, which gains `viewer3d/*.sh text eol=lf`, so bash never sees a CRLF script on a Windows checkout.

**Interfaces:**
- Produces:
  - `fc3d::Options` (all command-line values);
  - `fc3d::App` with `init(std::string&)`, `viewer()`, `mapNode()`, `hwnd()`, `options()`, `runSelftest()`;
  - `fc3d::openLog(path)`;
  - `fc3d::findDtedFiles(root)`, `fc3d::buildDtedVrt(files, vrt, error)`;
  - `fc3d::buildEarth(dtedDir, tempDir)`, `fc3d::setImagery(mapNode, basemapDir, labelsDir)`, `fc3d::terrainHeight(mapNode, lat, lon, out)`;
  - `fc3d::createHiddenWindow(w, h)`, `fc3d::createContext(hwnd, vsync)`.
- Command line: `fc3d.exe` with these flags:
  - `[--port N --token T]`;
  - `[--log PATH]`;
  - `[--data-root DIR]`;
  - `[--dted-dir DIR]`;
  - `[--selftest OUT.png [--emitters N]]`;
  - `[--load-model FILE]`.

- [ ] **Step 1: Install the C++ DevKit on this PC (ruling 8)**

Check first: `Test-Path C:\msys64\ucrt64\bin\g++.exe`. If it is already `True`, skip to Step 2.

Otherwise run this from **PowerShell** (no admin needed):

```powershell
& "D:\Project jaitra\FlightGear Saves\Flight Core V2\installer\dist\CppDevKit-Setup\CppDevKit-Setup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="C:\msys64" /LOG="$env:TEMP\cppdevkit-install.log" | Out-Null
Test-Path C:\msys64\ucrt64\bin\g++.exe
Test-Path C:\msys64\ucrt64\include\osgEarth\MapNode
```

Expected: `True` twice. The install takes about 6 minutes.

- [ ] **Step 2: Ignore the build output**

Append to `.gitignore`:

```
# E1 viewer build tree and installed program (built by viewer3d/build.sh)
viewer3d/build/
viewer3d/bin/
```

Append to `.gitattributes`, after the `installer/devkit/*.sh` line:

```
viewer3d/*.sh text eol=lf
```

- [ ] **Step 3: Write the CMake project**

`viewer3d/CMakeLists.txt`:

```cmake
# fc3d - FlightCore's offline osgEarth 3D viewer (sub-project E1).
# Three targets:
#   fc3dcore   - a static library of the parts that need no window or GPU
#                (messages, link, geometry, smoothing, DTED index, log), so the
#                Catch2 tests can link them directly;
#   fc3d       - the viewer program (WIN32 subsystem: no console window when
#                FlightCore starts it);
#   fc3d_tests - the Catch2 unit tests, run by ctest.
# Built by build.sh with the C++ DevKit's MSYS2 UCRT64 toolchain.
cmake_minimum_required(VERSION 3.20)
project(fc3d LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenSceneGraph REQUIRED COMPONENTS osgDB osgGA osgUtil osgViewer osgText)
find_package(osgEarth CONFIG REQUIRED)
find_package(GDAL CONFIG REQUIRED)
find_package(nlohmann_json CONFIG REQUIRED)
find_package(spdlog CONFIG REQUIRED)
find_package(Catch2 3 CONFIG REQUIRED)

# Window-free code, unit-tested. Later tasks add messages/link/geometry/smoothing here.
add_library(fc3dcore STATIC
    src/log.cpp
    src/dted_index.cpp
)
target_include_directories(fc3dcore PUBLIC src)
target_link_libraries(fc3dcore PUBLIC nlohmann_json::nlohmann_json spdlog::spdlog GDAL::GDAL ws2_32)

# The viewer program. Later tasks add objects/camera/overlays/edit here.
add_executable(fc3d WIN32
    src/main.cpp
    src/app.cpp
    src/window.cpp
    src/earth.cpp
    src/selftest.cpp
)
target_include_directories(fc3d PRIVATE ${OPENSCENEGRAPH_INCLUDE_DIRS})
target_link_libraries(fc3d PRIVATE fc3dcore osgEarth::osgEarth ${OPENSCENEGRAPH_LIBRARIES} opengl32)

add_executable(fc3d_tests
    tests/test_dted_index.cpp
)
target_link_libraries(fc3d_tests PRIVATE fc3dcore Catch2::Catch2WithMain)

enable_testing()
add_test(NAME fc3d_tests COMMAND fc3d_tests)

install(TARGETS fc3d RUNTIME DESTINATION .)
```

- [ ] **Step 4: Write the build and bundle scripts**

`viewer3d/build.sh`:

```bash
#!/usr/bin/env bash
# Builds fc3d.exe with the C++ DevKit's MSYS2 UCRT64 toolchain, runs the
# Catch2 unit tests, installs the program into viewer3d/bin and bundles
# everything it needs to run there without MSYS2 (bundle.sh).
#
# Run from Windows (PowerShell or Python):
#   $env:MSYSTEM="UCRT64"; $env:CHERE_INVOKING="1"
#   C:\msys64\usr\bin\bash.exe -lc "cd '<repo>/viewer3d' && ./build.sh"
#
# FC3D_BUILD_DIR may point the build tree elsewhere (a path without spaces)
# if a tool ever chokes on the repository's spaces; it defaults to
# viewer3d/build.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
build_dir="${FC3D_BUILD_DIR:-$here/build}"

cmake -S "$here" -B "$build_dir" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$build_dir"
(cd "$build_dir" && ctest --output-on-failure)
rm -rf "$here/bin"
cmake --install "$build_dir" --prefix "$here/bin"
"$here/bundle.sh" "$here/bin"
echo "BUILD_FC3D_OK"
```

`viewer3d/bundle.sh`:

```bash
#!/usr/bin/env bash
# Makes viewer3d/bin self-contained, so fc3d.exe runs on a PC with no MSYS2:
#   1. copies the OpenSceneGraph and osgEarth plugins fc3d loads at run time
#      (image readers, the .ac model reader, every osgEarth plugin) into
#      bin/osgPlugins-<version>;
#   2. copies every UCRT64 DLL that fc3d.exe or those plugins depend on,
#      found with ldd (only DLLs under /ucrt64/bin; Windows' own DLLs are
#      already on every PC);
#   3. copies GDAL's and PROJ's data folders into bin/share, which
#      App::configureOffline points GDAL_DATA and PROJ_DATA at.
# Usage: bundle.sh <bin folder>
set -euo pipefail
bin="$1"
plugin_dir_name="$(basename "$(ls -d /ucrt64/bin/osgPlugins-* | head -1)")"
src_plugins="/ucrt64/bin/$plugin_dir_name"
mkdir -p "$bin/$plugin_dir_name" "$bin/share"

# 1. Plugins: OSG readers fc3d uses, plus every osgEarth plugin.
for name in osgdb_ac osgdb_jpeg osgdb_png osgdb_rgb osgdb_osg osgdb_freetype osgdb_glsl osgdb_earth; do
    if [ -f "$src_plugins/$name.dll" ]; then cp "$src_plugins/$name.dll" "$bin/$plugin_dir_name/"; fi
done
cp "$src_plugins"/osgdb_osgearth_*.dll "$bin/$plugin_dir_name/" 2>/dev/null || true
# OSG's serializer wrappers, needed by osgdb_osg.
cp -r "$src_plugins"/osgdb_serializers_osg*.dll "$bin/$plugin_dir_name/" 2>/dev/null || true
cp -r "$src_plugins"/osgdb_deprecated_osg*.dll "$bin/$plugin_dir_name/" 2>/dev/null || true

# 2. DLL closure of the program and every copied plugin, repeated until no
# new DLL appears (a newly copied DLL can need further DLLs).
while true; do
    before=$(ls "$bin"/*.dll 2>/dev/null | wc -l)
    for f in "$bin/fc3d.exe" "$bin"/*.dll "$bin/$plugin_dir_name"/*.dll; do
        [ -f "$f" ] || continue
        ldd "$f" | awk '/\/ucrt64\/bin\// {print $3}' | while read -r dll; do
            [ -f "$bin/$(basename "$dll")" ] || cp "$dll" "$bin/"
        done
    done
    after=$(ls "$bin"/*.dll 2>/dev/null | wc -l)
    [ "$before" -eq "$after" ] && break
done

# 3. GDAL and PROJ data (coordinate systems, proj.db).
rm -rf "$bin/share/gdal" "$bin/share/proj"
cp -r /ucrt64/share/gdal "$bin/share/gdal"
cp -r /ucrt64/share/proj "$bin/share/proj"
echo "bundled $(ls "$bin"/*.dll | wc -l) DLLs and $(ls "$bin/$plugin_dir_name" | wc -l) plugins"
```

- [ ] **Step 5: Write the log unit**

`viewer3d/src/log.h`:

```cpp
// fc3d.log: one plain-text log file per viewer run, written through spdlog.
// Every part of the viewer logs with spdlog::info/warn/error directly once
// openLog has made the file logger the default.
#pragma once
#include <string>

namespace fc3d {

// Makes a file logger at path (the file is emptied first, so each run has
// its own log) the default spdlog logger, flushing after every line so a
// crash never loses the last messages. An empty path logs to
// %TEMP%/fc3d.log. If the file can't be opened, logging goes nowhere and
// the viewer still runs.
void openLog(const std::string& path);

}  // namespace fc3d
```

`viewer3d/src/log.cpp`:

```cpp
// See log.h.
#include "log.h"

#include <filesystem>
#include <spdlog/sinks/basic_file_sink.h>
#include <spdlog/sinks/null_sink.h>
#include <spdlog/spdlog.h>

namespace fc3d {

void openLog(const std::string& path) {
    std::string target = path;
    if (target.empty()) {
        target = (std::filesystem::temp_directory_path() / "fc3d.log").string();
    }
    try {
        // truncate=true: each run starts an empty log.
        auto logger = spdlog::basic_logger_mt("fc3d", target, true);
        logger->set_pattern("[%Y-%m-%d %H:%M:%S.%e] [%l] %v");
        logger->flush_on(spdlog::level::info);
        spdlog::set_default_logger(logger);
    } catch (const spdlog::spdlog_ex&) {
        // No writable log file: keep running, silently.
        spdlog::set_default_logger(spdlog::null_logger_mt("fc3d-null"));
    }
}

}  // namespace fc3d
```

- [ ] **Step 6: Write the failing DTED index test**

`viewer3d/tests/test_dted_index.cpp`:

```cpp
// Unit tests for dted_index: the folder scan keeps the finest DTED level
// per 1-degree cell and ignores everything that isn't a DTED file.
#include <catch2/catch_test_macros.hpp>

#include <filesystem>
#include <fstream>

#include "dted_index.h"

namespace fs = std::filesystem;

// Creates an empty file (and its folders) under root.
static void touch(const fs::path& root, const std::string& relative) {
    fs::create_directories((root / relative).parent_path());
    std::ofstream(root / relative).put('x');
}

TEST_CASE("findDtedFiles keeps the finest level per cell") {
    fs::path root = fs::temp_directory_path() / "fc3d_test_dted";
    fs::remove_all(root);
    touch(root, "e077/n12.dt2");
    touch(root, "e077/n12.dt1");   // same cell, coarser: dropped
    touch(root, "e077/n13.dt1");
    touch(root, "e078/n12.dt0");
    touch(root, "e078/readme.txt"); // not DTED: ignored

    auto files = fc3d::findDtedFiles(root);
    REQUIRE(files.size() == 3);
    CHECK(files[0] == root / "e077" / "n12.dt2");
    CHECK(files[1] == root / "e077" / "n13.dt1");
    CHECK(files[2] == root / "e078" / "n12.dt0");
    fs::remove_all(root);
}

TEST_CASE("findDtedFiles on a missing folder is empty") {
    CHECK(fc3d::findDtedFiles(fs::temp_directory_path() / "fc3d_no_such_folder").empty());
}

TEST_CASE("buildDtedVrt with no files fails with a reason") {
    std::string error;
    CHECK_FALSE(fc3d::buildDtedVrt({}, fs::temp_directory_path() / "fc3d_empty.vrt", error));
    CHECK_FALSE(error.empty());
}
```

- [ ] **Step 7: Write the DTED index unit**

`viewer3d/src/dted_index.h`:

```cpp
// Finds FlightCore's DTED files and joins them into one GDAL VRT mosaic
// that osgEarth reads as a single elevation layer.
#pragma once
#include <filesystem>
#include <string>
#include <vector>

namespace fc3d {

// Lists the DTED files under root, laid out as root/<lon folder>/<lat file>
// (e.g. e077/n12.dt2), the layout of terrain_data/dted. Only .dt0, .dt1 and
// .dt2 files count. When a cell has several levels, only the finest is kept
// (dt2 over dt1 over dt0), the same rule as FlightCore's TerrainLibrary.
// Sorted by path; empty if root doesn't exist.
std::vector<std::filesystem::path> findDtedFiles(const std::filesystem::path& root);

// Writes a GDAL VRT at vrt that mosaics files at the highest resolution
// among them (GDALBuildVRT with -resolution highest). Returns false and
// sets error when there are no files or GDAL refuses.
bool buildDtedVrt(const std::vector<std::filesystem::path>& files, const std::filesystem::path& vrt,
                  std::string& error);

}  // namespace fc3d
```

`viewer3d/src/dted_index.cpp`:

```cpp
// See dted_index.h.
#include "dted_index.h"

#include <algorithm>
#include <map>

#include <gdal.h>
#include <gdal_utils.h>

namespace fs = std::filesystem;

namespace fc3d {

// The DTED level of an extension: 2 for .dt2, 1 for .dt1, 0 for .dt0,
// -1 for anything else (case-insensitive).
static int dtedLevel(const fs::path& file) {
    std::string ext = file.extension().string();
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (ext == ".dt2") return 2;
    if (ext == ".dt1") return 1;
    if (ext == ".dt0") return 0;
    return -1;
}

std::vector<fs::path> findDtedFiles(const fs::path& root) {
    std::vector<fs::path> result;
    std::error_code ec;
    if (!fs::is_directory(root, ec)) return result;
    // Cell key: "<lon folder>/<lat stem>", e.g. "e077/n12". Value: the finest file seen.
    std::map<std::string, std::pair<int, fs::path>> best;
    for (const auto& lonDir : fs::directory_iterator(root, ec)) {
        if (!lonDir.is_directory()) continue;
        for (const auto& entry : fs::directory_iterator(lonDir.path(), ec)) {
            int level = dtedLevel(entry.path());
            if (level < 0 || !entry.is_regular_file()) continue;
            std::string key = lonDir.path().filename().string() + "/" + entry.path().stem().string();
            auto it = best.find(key);
            if (it == best.end() || level > it->second.first) best[key] = {level, entry.path()};
        }
    }
    for (const auto& [key, value] : best) result.push_back(value.second);
    std::sort(result.begin(), result.end());
    return result;
}

bool buildDtedVrt(const std::vector<fs::path>& files, const fs::path& vrt, std::string& error) {
    if (files.empty()) {
        error = "no DTED files";
        return false;
    }
    GDALAllRegister();
    std::vector<std::string> names;
    for (const auto& f : files) names.push_back(f.string());
    std::vector<const char*> namePtrs;
    for (const auto& n : names) namePtrs.push_back(n.c_str());

    // "-resolution highest": DTED levels can differ per cell; keep the finest.
    char* argv[] = {const_cast<char*>("-resolution"), const_cast<char*>("highest"), nullptr};
    GDALBuildVRTOptions* options = GDALBuildVRTOptionsNew(argv, nullptr);
    int usageError = 0;
    fs::create_directories(vrt.parent_path());
    GDALDatasetH ds = GDALBuildVRT(vrt.string().c_str(), static_cast<int>(namePtrs.size()), nullptr,
                                   namePtrs.data(), options, &usageError);
    GDALBuildVRTOptionsFree(options);
    if (ds == nullptr || usageError) {
        error = "GDALBuildVRT failed for " + vrt.string();
        return false;
    }
    GDALClose(ds);  // writes the .vrt file
    return true;
}

}  // namespace fc3d
```

- [ ] **Step 8: Write the window unit**

`viewer3d/src/window.h`:

```cpp
// The viewer's own native Win32 window and the OpenGL context OSG renders
// into. The window starts hidden: FlightCore embeds it in its Qt frame
// (QWindow::fromWinId), or tells the viewer to show it on its own
// ("standalone").
#pragma once
#include <windows.h>

#include <osg/GraphicsContext>
#include <osg/ref_ptr>

namespace fc3d {

// Registers the "FlightCore3DView" window class once and creates a hidden,
// resizable top-level window whose client area is width x height pixels.
// CS_OWNDC gives it the private device context OpenGL needs. Returns
// nullptr on failure.
HWND createHiddenWindow(int width, int height);

// Creates OSG's Win32 graphics context on hwnd (OSG subclasses the window
// procedure, so resize, mouse and key messages reach osgViewer). 24-bit
// depth, 8-bit stencil, double-buffered; vsync on for normal use, off for
// the self-test's frame timing. nullptr on failure.
osg::ref_ptr<osg::GraphicsContext> createContext(HWND hwnd, bool vsync);

}  // namespace fc3d
```

`viewer3d/src/window.cpp`:

```cpp
// See window.h.
#include "window.h"

#include <algorithm>
#include <osgViewer/api/Win32/GraphicsWindowWin32>

namespace fc3d {

static const wchar_t* kWindowClass = L"FlightCore3DView";

HWND createHiddenWindow(int width, int height) {
    HINSTANCE instance = GetModuleHandleW(nullptr);
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.style = CS_OWNDC;
    wc.lpfnWndProc = DefWindowProcW;  // OSG replaces this once the context exists
    wc.hInstance = instance;
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.lpszClassName = kWindowClass;
    RegisterClassExW(&wc);  // fails harmlessly if already registered

    RECT rect{0, 0, width, height};
    AdjustWindowRect(&rect, WS_OVERLAPPEDWINDOW, FALSE);
    return CreateWindowExW(0, kWindowClass, L"FlightCore 3D View",
                           WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS, CW_USEDEFAULT, CW_USEDEFAULT,
                           rect.right - rect.left, rect.bottom - rect.top, nullptr, nullptr, instance, nullptr);
}

osg::ref_ptr<osg::GraphicsContext> createContext(HWND hwnd, bool vsync) {
    RECT client{};
    GetClientRect(hwnd, &client);
    osg::ref_ptr<osg::GraphicsContext::Traits> traits = new osg::GraphicsContext::Traits;
    traits->x = 0;
    traits->y = 0;
    traits->width = std::max<int>(1, client.right - client.left);
    traits->height = std::max<int>(1, client.bottom - client.top);
    traits->windowDecoration = false;
    traits->doubleBuffer = true;
    traits->vsync = vsync;
    traits->depth = 24;
    traits->stencil = 8;
    traits->inheritedWindowData = new osgViewer::GraphicsWindowWin32::WindowData(hwnd);
    return osg::GraphicsContext::createGraphicsContext(traits.get());
}

}  // namespace fc3d
```

- [ ] **Step 9: Write the earth unit**

`viewer3d/src/earth.h`:

```cpp
// The osgEarth globe: DTED elevation from one GDAL VRT, map imagery from
// FlightCore's local XYZ tile folders, nothing from the network.
#pragma once
#include <string>

#include <osg/ref_ptr>
#include <osgEarth/MapNode>

namespace fc3d {

// Builds a geocentric Map with no cache. If dtedDir holds DTED files, they
// are mosaicked into tempDir/dted.vrt and added as a GDALElevationLayer;
// otherwise the ground is at sea level everywhere (logged). Imagery is added
// later by setImagery.
osg::ref_ptr<osgEarth::MapNode> buildEarth(const std::string& dtedDir, const std::string& tempDir);

// Replaces the imagery layers: basemapDir as an XYZ spherical-Mercator layer
// of {z}/{x}/{y}.jpg tiles (zoom 4 to 12, upsampled beyond), and labelsDir,
// when not empty, as a second transparent layer of .png tiles (zoom 8 to
// 12). An empty or missing basemapDir leaves the plain grey globe. Calling
// it again with the same folders does nothing.
void setImagery(osgEarth::MapNode* mapNode, const std::string& basemapDir, const std::string& labelsDir);

// The DTED height (metres above MSL) at lat/lon, read straight from the
// elevation data (not from drawn tiles). False where there is no data.
bool terrainHeight(osgEarth::MapNode* mapNode, double lat, double lon, double& out);

}  // namespace fc3d
```

`viewer3d/src/earth.cpp`:

```cpp
// See earth.h.
#include "earth.h"

#include <filesystem>
#include <spdlog/spdlog.h>

#include <osgEarth/ElevationPool>
#include <osgEarth/GDAL>
#include <osgEarth/Map>
#include <osgEarth/XYZ>

#include "dted_index.h"

namespace fs = std::filesystem;

namespace fc3d {

// Names of the two imagery layers, so setImagery can find and replace them.
static const char* kBasemapLayer = "fc3d-basemap";
static const char* kLabelsLayer = "fc3d-labels";

osg::ref_ptr<osgEarth::MapNode> buildEarth(const std::string& dtedDir, const std::string& tempDir) {
    osg::ref_ptr<osgEarth::Map> map = new osgEarth::Map();
    auto files = findDtedFiles(dtedDir);
    if (files.empty()) {
        spdlog::warn("no DTED files under '{}': terrain is flat at sea level", dtedDir);
    } else {
        fs::path vrt = fs::path(tempDir) / "dted.vrt";
        std::string error;
        if (buildDtedVrt(files, vrt, error)) {
            osg::ref_ptr<osgEarth::GDALElevationLayer> elevation = new osgEarth::GDALElevationLayer();
            elevation->setName("fc3d-dted");
            elevation->setURL(osgEarth::URI(vrt.string()));
            map->addLayer(elevation.get());
            if (elevation->getStatus().isError()) {
                spdlog::error("DTED layer failed: {}", elevation->getStatus().message());
            } else {
                spdlog::info("DTED: {} files from '{}' via {}", files.size(), dtedDir, vrt.string());
            }
        } else {
            spdlog::error("DTED mosaic failed: {}", error);
        }
    }
    return new osgEarth::MapNode(map.get());
}

// The layer named name, or nullptr.
static osgEarth::Layer* findLayer(osgEarth::Map* map, const char* name) {
    return map->getLayerByName(name);
}

// Builds one local XYZ image layer reading dir/{z}/{x}/{y}.<extension>.
static osg::ref_ptr<osgEarth::XYZImageLayer> makeTileLayer(const std::string& name, const std::string& dir,
                                                           const std::string& extension, unsigned minLevel) {
    osg::ref_ptr<osgEarth::XYZImageLayer> layer = new osgEarth::XYZImageLayer();
    layer->setName(name);
    layer->setURL(osgEarth::URI(dir + "/{z}/{x}/{y}." + extension));
    layer->setProfile(osgEarth::Profile::create(osgEarth::Profile::SPHERICAL_MERCATOR));
    layer->setMinLevel(minLevel);
    layer->setMaxDataLevel(12);  // the tile caches hold zoom 4..12; deeper tiles are upsampled
    return layer;
}

void setImagery(osgEarth::MapNode* mapNode, const std::string& basemapDir, const std::string& labelsDir) {
    osgEarth::Map* map = mapNode->getMap();
    static std::string currentBasemap, currentLabels;
    if (basemapDir == currentBasemap && labelsDir == currentLabels && findLayer(map, kBasemapLayer)) return;
    for (const char* name : {kBasemapLayer, kLabelsLayer}) {
        if (osgEarth::Layer* old = findLayer(map, name)) map->removeLayer(old);
    }
    currentBasemap = basemapDir;
    currentLabels = labelsDir;
    std::error_code ec;
    if (basemapDir.empty() || !fs::is_directory(basemapDir, ec)) {
        spdlog::warn("no map tiles at '{}': plain globe", basemapDir);
        return;
    }
    map->addLayer(makeTileLayer(kBasemapLayer, basemapDir, "jpg", 4).get());
    spdlog::info("imagery: {}", basemapDir);
    if (!labelsDir.empty() && fs::is_directory(labelsDir, ec)) {
        map->addLayer(makeTileLayer(kLabelsLayer, labelsDir, "png", 8).get());
        spdlog::info("labels: {}", labelsDir);
    }
}

bool terrainHeight(osgEarth::MapNode* mapNode, double lat, double lon, double& out) {
    osgEarth::ElevationPool* pool = mapNode->getMap()->getElevationPool();
    osgEarth::ElevationPool::WorkingSet workingSet;
    osgEarth::GeoPoint point(mapNode->getMapSRS()->getGeographicSRS(), lon, lat, 0.0, osgEarth::ALTMODE_ABSOLUTE);
    osgEarth::ElevationSample sample = pool->getSample(point, &workingSet);
    if (!sample.hasData()) return false;
    out = sample.elevation().as(osgEarth::Units::METERS);
    return true;
}

}  // namespace fc3d
```

- [ ] **Step 10: Write the App (start-up only) and the first self-test**

`viewer3d/src/app.h`:

```cpp
// App owns the viewer's parts and its life cycle: the hidden window and GL
// context, the osgViewer, the osgEarth globe and (from later tasks) the
// objects, overlays, camera, edit handler and FlightCore link. main()
// builds one App from the command line and runs it.
#pragma once
#include <windows.h>

#include <string>

#include <osg/Group>
#include <osg/ref_ptr>
#include <osgEarth/MapNode>
#include <osgViewer/Viewer>

namespace fc3d {

// Every command-line value (see main.cpp for the flags).
struct Options {
    int port = 0;                 // --port: FlightCore's 127.0.0.1 port
    std::string token;            // --token: one-time token echoed in "ready"
    std::string logPath;          // --log
    std::string dataRoot;         // --data-root: the FlightCore folder
    std::string dtedDir;          // --dted-dir (default <data-root>/terrain_data/dted)
    std::string selftestPng;      // --selftest: run the self-test, write this PNG
    int selftestEmitters = 64;    // --emitters: emitters in the self-test's performance scene
    std::string loadModel;        // --load-model: only check that this model file loads
};

class App {
public:
    explicit App(const Options& options);

    // Sets the offline environment, creates the hidden window (1920x1080
    // for the self-test, 1280x720 otherwise) and its GL context, the viewer
    // and the globe with the default basemap
    // (<data-root>/fgcore/data/tile_cache). The self-test renders into an
    // off-screen framebuffer, so nothing ever appears on screen. False with
    // error on failure.
    bool init(std::string& error);

    osgViewer::Viewer& viewer() { return viewer_; }
    osgEarth::MapNode* mapNode() { return mapNode_.get(); }
    HWND hwnd() const { return hwnd_; }
    const Options& options() const { return options_; }

private:
    // Points GDAL/PROJ at the data bundled next to fc3d.exe, turns every
    // osgEarth cache off and adds the bundled plugin folder to OSG's search
    // path. Must run before osgEarth::initialize().
    void configureOffline();

    Options options_;
    HWND hwnd_ = nullptr;
    osgViewer::Viewer viewer_;
    osg::ref_ptr<osg::Group> root_;
    osg::ref_ptr<osgEarth::MapNode> mapNode_;
};

// --load-model: reads the model file with OSG and returns 0 if it loaded
// (with a node count logged), 1 if not.
int loadModelCheck(const std::string& path);

}  // namespace fc3d
```

`viewer3d/src/app.cpp`:

```cpp
// See app.h.
#include "app.h"

#include <cstdlib>
#include <filesystem>
#include <spdlog/spdlog.h>

#include <cpl_conv.h>
#include <osg/Camera>
#include <osgDB/ReadFile>
#include <osgDB/Registry>
#include <osgEarth/Cache>
#include <osgEarth/EarthManipulator>
#include <osgEarth/GLUtils>
#include <osgEarth/Registry>
#include <osgEarth/Viewpoint>

#include "earth.h"
#include "window.h"

namespace fs = std::filesystem;

namespace fc3d {

// The folder fc3d.exe runs from.
static fs::path exeDir() {
    wchar_t buffer[MAX_PATH];
    GetModuleFileNameW(nullptr, buffer, MAX_PATH);
    return fs::path(buffer).parent_path();
}

App::App(const Options& options) : options_(options) {
    if (options_.dtedDir.empty() && !options_.dataRoot.empty()) {
        options_.dtedDir = (fs::path(options_.dataRoot) / "terrain_data" / "dted").string();
    }
}

void App::configureOffline() {
    fs::path dir = exeDir();
    std::error_code ec;
    // Bundled data (installed copy and viewer3d/bin); a bare build-tree
    // run keeps MSYS2's own defaults.
    if (fs::is_directory(dir / "share" / "gdal", ec)) _putenv_s("GDAL_DATA", (dir / "share" / "gdal").string().c_str());
    if (fs::is_directory(dir / "share" / "proj", ec)) _putenv_s("PROJ_DATA", (dir / "share" / "proj").string().c_str());
    // No disk cache and nothing that could reach a server.
    _putenv_s("OSGEARTH_CACHE_PATH", "");
    _putenv_s("GDAL_DRIVER_PATH", "");
    CPLSetConfigOption("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR");
    CPLSetConfigOption("GDAL_HTTP_TIMEOUT", "1");
    for (const auto& entry : fs::directory_iterator(dir, ec)) {
        if (entry.is_directory() && entry.path().filename().string().rfind("osgPlugins-", 0) == 0) {
            osgDB::Registry::instance()->getLibraryFilePathList().push_front(entry.path().string());
        }
    }
    spdlog::info("program folder: {}", dir.string());
}

bool App::init(std::string& error) {
    configureOffline();
    osgEarth::initialize();
    osgEarth::Registry::instance()->setDefaultCachePolicy(osgEarth::CachePolicy::NO_CACHE);

    const bool selftest = !options_.selftestPng.empty();
    const int width = selftest ? 1920 : 1280;
    const int height = selftest ? 1080 : 720;
    hwnd_ = createHiddenWindow(width, height);
    if (!hwnd_) {
        error = "could not create the window";
        return false;
    }
    osg::ref_ptr<osg::GraphicsContext> gc = createContext(hwnd_, !selftest);
    if (!gc) {
        error = "could not create the OpenGL context";
        return false;
    }
    osg::Camera* camera = viewer_.getCamera();
    camera->setGraphicsContext(gc.get());
    camera->setViewport(0, 0, width, height);
    camera->setProjectionMatrixAsPerspective(30.0, double(width) / double(height), 1.0, 1.0e7);
    camera->setClearColor(osg::Vec4(0.12f, 0.12f, 0.14f, 1.0f));
    camera->setSmallFeatureCullingPixelSize(-1.0f);
    if (selftest) {
        // Render into an off-screen framebuffer: the hidden window's own
        // pixels are undefined, an FBO's are not.
        camera->setRenderTargetImplementation(osg::Camera::FRAME_BUFFER_OBJECT);
        camera->attach(osg::Camera::DEPTH_BUFFER, GL_DEPTH_COMPONENT24);
    }
    viewer_.setThreadingModel(osgViewer::ViewerBase::SingleThreaded);
    viewer_.setKeyEventSetsDone(0);  // Esc must not quit (it leaves full screen)
    viewer_.setRealizeOperation(new osgEarth::GL3RealizeOperation());

    fs::path tempDir = fs::temp_directory_path() / "fc3d";
    mapNode_ = buildEarth(options_.dtedDir, tempDir.string());
    root_ = new osg::Group();
    root_->addChild(mapNode_.get());
    viewer_.setSceneData(root_.get());
    std::string basemap = (fs::path(options_.dataRoot) / "fgcore" / "data" / "tile_cache").string();
    setImagery(mapNode_.get(), basemap, "");

    osg::ref_ptr<osgEarth::Util::EarthManipulator> manipulator = new osgEarth::Util::EarthManipulator();
    viewer_.setCameraManipulator(manipulator.get());
    osgEarth::Viewpoint home;
    home.focalPoint() = osgEarth::GeoPoint(mapNode_->getMapSRS()->getGeographicSRS(), 76.5, 13.0, 0.0,
                                           osgEarth::ALTMODE_ABSOLUTE);
    home.heading() = osgEarth::Angle(0.0, osgEarth::Units::DEGREES);
    home.pitch() = osgEarth::Angle(-60.0, osgEarth::Units::DEGREES);
    home.range() = osgEarth::Distance(600000.0, osgEarth::Units::METERS);
    manipulator->setHomeViewpoint(home);
    manipulator->setViewpoint(home);

    viewer_.realize();
    spdlog::info("window {:#x} ready, {}x{}", reinterpret_cast<std::uintptr_t>(hwnd_), width, height);
    return true;
}

int loadModelCheck(const std::string& path) {
    osg::ref_ptr<osg::Node> node = osgDB::readRefNodeFile(path);
    if (!node) {
        spdlog::error("model did not load: {}", path);
        return 1;
    }
    spdlog::info("model loaded: {}", path);
    return 0;
}

}  // namespace fc3d
```

`viewer3d/src/selftest.h`:

```cpp
// --selftest: proves the viewer works on this PC without showing anything.
// Each check appends one "OK  <name>  <detail>" or "FAIL <name>  <detail>"
// line to the result printed on stdout and in fc3d.log; the last line is
// "SELFTEST_OK frame_ms=<median>" or "SELFTEST_FAILED". Later tasks add
// checks to runSelftest.
#pragma once

namespace fc3d {

class App;

// Runs every check against an initialised App and writes the last
// rendered frame to options().selftestPng. Returns 0 when all checks
// pass, 1 otherwise.
int runSelftest(App& app);

}  // namespace fc3d
```

`viewer3d/src/selftest.cpp`:

```cpp
// See selftest.h.
#include "selftest.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

#include <osg/Image>
#include <osgDB/WriteFile>
#include <osgEarth/EarthManipulator>
#include <osgEarth/Viewpoint>
#include <spdlog/spdlog.h>

#include "app.h"
#include "earth.h"

namespace fc3d {

namespace {

// Collects check results and prints them at the end.
struct Report {
    std::vector<std::string> lines;
    bool ok = true;
    void add(bool passed, const std::string& name, const std::string& detail) {
        lines.push_back(std::string(passed ? "OK    " : "FAIL  ") + name + "  " + detail);
        ok = ok && passed;
    }
};

// Seconds since an arbitrary start, for frame timing.
double nowSeconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

// Renders frames for up to seconds, so terrain and imagery tiles near the
// camera finish loading.
void renderFor(App& app, double seconds) {
    double end = nowSeconds() + seconds;
    while (nowSeconds() < end && !app.viewer().done()) app.viewer().frame();
}

// Points the camera at lat/lon from range metres, looking down at pitch.
void lookAt(App& app, double lat, double lon, double range, double pitch) {
    auto* manipulator = dynamic_cast<osgEarth::Util::EarthManipulator*>(app.viewer().getCameraManipulator());
    osgEarth::Viewpoint vp;
    vp.focalPoint() = osgEarth::GeoPoint(app.mapNode()->getMapSRS()->getGeographicSRS(), lon, lat, 0.0,
                                         osgEarth::ALTMODE_ABSOLUTE);
    vp.heading() = osgEarth::Angle(0.0, osgEarth::Units::DEGREES);
    vp.pitch() = osgEarth::Angle(pitch, osgEarth::Units::DEGREES);
    vp.range() = osgEarth::Distance(range, osgEarth::Units::METERS);
    manipulator->setViewpoint(vp, 0.0);
}

// The terrain check: DTED must give Nandi Hills (about 1,450 m) well above
// Bengaluru's plateau (about 900 m), and the Arabian Sea off Mangalore must
// be near sea level. A flat or missing elevation layer fails it.
void checkTerrain(App& app, Report& report) {
    double nandi = 0, city = 0, sea = 0;
    bool haveNandi = terrainHeight(app.mapNode(), 13.3702, 77.6835, nandi);
    bool haveCity = terrainHeight(app.mapNode(), 12.95, 77.67, city);
    bool haveSea = terrainHeight(app.mapNode(), 12.90, 74.50, sea);
    char detail[160];
    std::snprintf(detail, sizeof detail, "Nandi %.0f m, Bengaluru %.0f m, sea %.0f m", nandi, city, sea);
    bool passed = haveNandi && haveCity && nandi > 1000.0 && (nandi - city) > 200.0 && (!haveSea || sea < 50.0);
    report.add(passed, "terrain", detail);
}

// The imagery check: the rendered frame must not be one flat colour. The
// spread (standard deviation) of pixel brightness must exceed 10 of 255.
void checkImage(const osg::Image* image, Report& report) {
    const unsigned char* data = image->data();
    const size_t pixels = static_cast<size_t>(image->s()) * image->t();
    double sum = 0, sumSq = 0;
    for (size_t i = 0; i < pixels; ++i) {
        double y = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
        sum += y;
        sumSq += y * y;
    }
    double mean = sum / pixels;
    double spread = std::sqrt(std::max(0.0, sumSq / pixels - mean * mean));
    char detail[96];
    std::snprintf(detail, sizeof detail, "brightness spread %.1f", spread);
    report.add(spread > 10.0, "imagery", detail);
}

}  // namespace

int runSelftest(App& app) {
    Report report;
    osg::ref_ptr<osg::Image> image = new osg::Image();
    image->allocateImage(1920, 1080, 1, GL_RGBA, GL_UNSIGNED_BYTE);
    app.viewer().getCamera()->attach(osg::Camera::COLOR_BUFFER, image.get());

    lookAt(app, 13.2, 77.65, 60000.0, -35.0);
    renderFor(app, 20.0);
    checkTerrain(app, report);
    checkImage(image.get(), report);

    // Frame time over 120 frames of the loaded scene, vsync off.
    std::vector<double> frames;
    for (int i = 0; i < 120; ++i) {
        double t0 = nowSeconds();
        app.viewer().frame();
        frames.push_back((nowSeconds() - t0) * 1000.0);
    }
    std::sort(frames.begin(), frames.end());
    double median = frames[frames.size() / 2];

    osgDB::writeImageFile(*image, app.options().selftestPng);
    for (const auto& line : report.lines) {
        std::printf("%s\n", line.c_str());
        spdlog::info("selftest: {}", line);
    }
    if (report.ok) {
        std::printf("SELFTEST_OK frame_ms=%.2f\n", median);
        spdlog::info("SELFTEST_OK frame_ms={:.2f}", median);
    } else {
        std::printf("SELFTEST_FAILED\n");
        spdlog::error("SELFTEST_FAILED");
    }
    std::fflush(stdout);
    return report.ok ? 0 : 1;
}

}  // namespace fc3d
```

`viewer3d/src/main.cpp`:

```cpp
// fc3d.exe - FlightCore's offline osgEarth 3D viewer (sub-project E1).
//
// FlightCore starts it as:
//   fc3d.exe --port N --token T --log PATH --data-root DIR --dted-dir DIR
// and it then connects back to 127.0.0.1:N (see app.cpp). Two other modes:
//   fc3d.exe --selftest OUT.png [--emitters N] --data-root DIR [--dted-dir DIR]
//       renders a fixed scene off-screen and prints SELFTEST_OK/FAILED;
//   fc3d.exe --load-model FILE
//       only checks that a model file loads.
// Exit codes: 0 success, 1 self-test or model check failed, 2 bad command
// line, 3 start-up failed.
#include <cstdio>
#include <cstdlib>
#include <string>

#include <spdlog/spdlog.h>

#include "app.h"
#include "log.h"
#include "selftest.h"

namespace {

// Reads "--name value" pairs into options. Returns false with error set
// for an unknown flag or a flag missing its value.
bool parseArgs(int argc, char** argv, fc3d::Options& options, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        std::string flag = argv[i];
        if (i + 1 >= argc) {
            error = "missing value after " + flag;
            return false;
        }
        std::string value = argv[++i];
        if (flag == "--port") options.port = std::atoi(value.c_str());
        else if (flag == "--token") options.token = value;
        else if (flag == "--log") options.logPath = value;
        else if (flag == "--data-root") options.dataRoot = value;
        else if (flag == "--dted-dir") options.dtedDir = value;
        else if (flag == "--selftest") options.selftestPng = value;
        else if (flag == "--emitters") options.selftestEmitters = std::atoi(value.c_str());
        else if (flag == "--load-model") options.loadModel = value;
        else {
            error = "unknown option " + flag;
            return false;
        }
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    fc3d::Options options;
    std::string error;
    if (!parseArgs(argc, argv, options, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 2;
    }
    fc3d::openLog(options.logPath);
    if (!options.loadModel.empty()) return fc3d::loadModelCheck(options.loadModel);

    fc3d::App app(options);
    if (!app.init(error)) {
        spdlog::error("start-up failed: {}", error);
        std::fprintf(stderr, "start-up failed: %s\n", error.c_str());
        return 3;
    }
    if (!options.selftestPng.empty()) return fc3d::runSelftest(app);
    spdlog::error("interactive mode needs --port and --token (Task 4)");
    return 2;
}
```

- [ ] **Step 11: Build. The test must fail first, then pass.**

First comment out `src/dted_index.cpp` in `fc3dcore` (leave only `src/log.cpp`) and run:

```powershell
$env:MSYSTEM="UCRT64"; $env:CHERE_INVOKING="1"
C:\msys64\usr\bin\bash.exe -lc "cd '<worktree>/viewer3d' && ./build.sh"
```

Expected: a link error, with undefined references to `fc3d::findDtedFiles` and `fc3d::buildDtedVrt`.

Restore the line and run the same command again. Expected:
- ctest prints `100% tests passed`;
- the build ends with `bundled N DLLs and M plugins` and `BUILD_FC3D_OK`.

If CMake or a tool fails because of the spaces in the path, set `FC3D_BUILD_DIR=/c/fc3d-build` and say so in the report.

- [ ] **Step 12: Run the self-test from a clean PATH (this proves the bundle is complete)**

From PowerShell, run with no MSYS2 on PATH. `<main>` is the main checkout, `D:\Project jaitra\FlightGear Saves\Flight Core V2`, which holds the git-ignored DTED.

```powershell
$env:PATH = "$env:SystemRoot\system32;$env:SystemRoot"
& "<worktree>\viewer3d\bin\fc3d.exe" --selftest "$env:TEMP\fc3d_selftest.png" --data-root "<worktree>" --dted-dir "<main>\terrain_data\dted" --log "$env:TEMP\fc3d_selftest.log" | Out-Host
$LASTEXITCODE
```

Expected:
- `OK    terrain  Nandi ~14xx m, Bengaluru ~9xx m, sea ~0 m`;
- `OK    imagery  brightness spread NN`;
- `SELFTEST_OK frame_ms=...`;
- exit `0`.

Open the PNG with the Read tool and confirm it shows textured hilly terrain. If a DLL or plugin is missing, add it to `bundle.sh` and rebuild.

- [ ] **Step 13: Prove there is no network use, and that FlightGear models load**

Start the self-test and sample its TCP connections while it renders:

```powershell
$env:PATH = "$env:SystemRoot\system32;$env:SystemRoot"
$p = Start-Process -FilePath "<worktree>\viewer3d\bin\fc3d.exe" -ArgumentList '--selftest',"$env:TEMP\fc3d_net.png",'--data-root',"`"<worktree>`"",'--dted-dir',"`"<main>\terrain_data\dted`"",'--log',"$env:TEMP\fc3d_net.log" -PassThru
$seen = @(); for ($i = 0; $i -lt 20; $i++) { $seen += Get-NetTCPConnection -OwningProcess $p.Id -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 500 }
$p.WaitForExit(); "connections seen: $($seen.Count)"; Select-String -Path "$env:TEMP\fc3d_net.log" -Pattern 'http' -SimpleMatch
```

Expected: `connections seen: 0`, and no `http` lines in the log.

Then load a real FlightGear aircraft model:

```powershell
& "<worktree>\viewer3d\bin\fc3d.exe" --load-model "D:\Project jaitra\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1\Aircraft\c172p\Models\c172p.ac" --log "$env:TEMP\fc3d_model.log"; $LASTEXITCODE
```

Expected: `0`. If that exact file doesn't exist, use any `.ac` under `fgdata_2024_1\Aircraft\c172p\Models`. Also run `--load-model` on `<worktree>\fgcore\platform_models\assets\static_emitter_ground_radar.ac`; expected `0`.

- [ ] **Step 14: Commit**

```bash
git add .gitignore .gitattributes viewer3d/CMakeLists.txt viewer3d/build.sh viewer3d/bundle.sh viewer3d/src/log.h viewer3d/src/log.cpp viewer3d/src/dted_index.h viewer3d/src/dted_index.cpp viewer3d/src/window.h viewer3d/src/window.cpp viewer3d/src/earth.h viewer3d/src/earth.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.h viewer3d/src/selftest.cpp viewer3d/src/main.cpp viewer3d/tests/test_dted_index.cpp
git commit -m "feat(view3d): fc3d viewer skeleton with offline DTED terrain, local tiles and self-test

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Run `git update-index --chmod=+x viewer3d/build.sh viewer3d/bundle.sh` before the commit, so the scripts stay executable on checkout.

---


### Task 2: Messages and the TCP link (C++)

**Files:**
- Create:
  - `viewer3d/src/messages.h`, `viewer3d/src/messages.cpp`;
  - `viewer3d/src/link.h`, `viewer3d/src/link.cpp`;
  - `viewer3d/tests/test_messages.cpp`, `viewer3d/tests/test_link.cpp`.
- Modify: `viewer3d/CMakeLists.txt`.

**Interfaces:**
- Consumes: from Task 1, only the `fc3dcore` target.
- Produces:
  - the structs `ModelRef`, `SceneObject`, `RoutePoint`, `Route`, `Layers`, `SceneMsg`, `MovingPose`, `Beam`, `Access`, `StateMsg`, `CameraMsg`, `VisibleMsg`, `StandaloneMsg`, `QuitMsg`, and the variant `Incoming`;
  - `std::optional<Incoming> parseLine(const std::string&, std::string& error)`;
  - the line builders `makeReady`, `makeSelected`, `makeEditPosition`, `makeEditFacing`, `makeKey`, `makeCameraPose`;
  - `bool sameModel(const std::optional<ModelRef>&, const std::optional<ModelRef>&)`;
  - `class Link` with `connect(int port, std::string&)`, `send(const std::string&)`, `drain(std::vector<Incoming>&)` and `close()`.

The JSON field names below are the protocol. Task 8's Python side produces exactly these:

```
scene:  {"type":"scene","objects":[{"id","kind","name","lat"|null,"lon"|null,"alt_m"|null,
          "mast_height_m","facing_deg","range_m"|null,"model":{"path","x_m","y_m","z_m",
          "heading_deg","pitch_deg","roll_deg"}|null,"editable"}],
         "routes":[{"owner_id","points":[{"lat","lon","alt_m"}]}],
         "basemap":str|null,"labels_dir":str|null,
         "layers":{"beams","access","rings":"off"|"ring"|"dome","trails","routes","labels","edit"},
         "trail_seconds":number}
state:  {"type":"state","t":number,
         "moving":[{"id","lat","lon","alt_m","heading_deg","pitch_deg","roll_deg"}],
         "beams":[{"owner_id","attachment_id","shape":"cone"|"sector","faint","az_deg","half_az_deg",
                   "el_deg","half_el_deg","range_m","colour":[r,g,b]}],
         "access":[{"emitter_id","attachment_id"|null,"target_id","detected","pd"|null}]}
camera: {"type":"camera","mode":"follow_sut"|"look_at"|"pose","id"?,"lat"?,"lon"?,"alt_m"?,
         "heading_deg"?,"pitch_deg"?,"range_m"?}
visible:{"type":"visible","value":bool}   standalone:{"type":"standalone"}   quit:{"type":"quit"}
ready:  {"type":"ready","token","hwnd":integer,"version":"1"}
selected:{"type":"selected","id"}
edit:   {"type":"edit","id","lat","lon"}  or  {"type":"edit","id","facing_deg"}
key:    {"type":"key","key":"F11"|"Esc"}
camera_pose:{"type":"camera_pose","lat","lon","alt_m","heading_deg","pitch_deg","range_m"}
```

- [ ] **Step 1: Write the failing tests**

`viewer3d/tests/test_messages.cpp`:

```cpp
// Unit tests for messages: every incoming type parses into its struct, bad
// or partial lines are refused with a reason naming the field, and the
// outgoing builders write the protocol's field names.
#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_string.hpp>

#include <nlohmann/json.hpp>

#include "messages.h"

using Catch::Matchers::ContainsSubstring;

TEST_CASE("scene parses objects, routes and layers") {
    std::string error;
    auto msg = fc3d::parseLine(
        R"({"type":"scene","objects":[)"
        R"({"id":"7","kind":"facility","name":"Radar 1","lat":13.1,"lon":77.6,"alt_m":null,)"
        R"("mast_height_m":12,"facing_deg":45,"range_m":40000,)"
        R"("model":{"path":"C:/m/r.ac","x_m":1,"y_m":0,"z_m":0,"heading_deg":0,"pitch_deg":0,"roll_deg":0},"editable":true},)"
        R"({"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,)"
        R"("mast_height_m":0,"facing_deg":0,"range_m":null,"model":null,"editable":false}],)"
        R"("routes":[{"owner_id":"sut","points":[{"lat":13,"lon":77,"alt_m":900}]}],)"
        R"("basemap":"D:/tiles","labels_dir":null,)"
        R"("layers":{"beams":true,"access":false,"rings":"dome","trails":true,"routes":true,"labels":false,"edit":true},)"
        R"("trail_seconds":120})",
        error);
    REQUIRE(msg.has_value());
    const auto& scene = std::get<fc3d::SceneMsg>(*msg);
    REQUIRE(scene.objects.size() == 2);
    CHECK(scene.objects[0].id == "7");
    CHECK(scene.objects[0].lat.value() == 13.1);
    CHECK(scene.objects[0].model->path == "C:/m/r.ac");
    CHECK(scene.objects[0].model->x_m == 1.0);
    CHECK(scene.objects[0].editable);
    CHECK_FALSE(scene.objects[1].lat.has_value());
    CHECK_FALSE(scene.objects[1].model.has_value());
    CHECK(scene.routes[0].points[0].alt_m == 900.0);
    CHECK(scene.basemap == "D:/tiles");
    CHECK(scene.labels_dir.empty());
    CHECK(scene.layers.rings == "dome");
    CHECK_FALSE(scene.layers.access);
    CHECK(scene.layers.edit);
    CHECK(scene.trail_seconds == 120.0);
}

TEST_CASE("state parses moving poses, beams and access with null pd") {
    std::string error;
    auto msg = fc3d::parseLine(
        R"({"type":"state","t":12.5,"moving":[{"id":"sut","lat":13,"lon":77,"alt_m":1000,)"
        R"("heading_deg":90,"pitch_deg":2,"roll_deg":-5}],)"
        R"("beams":[{"owner_id":"7","attachment_id":3,"shape":"cone","faint":false,"az_deg":10,)"
        R"("half_az_deg":1.5,"el_deg":2,"half_el_deg":1.5,"range_m":50000,"colour":[1,0.5,0]}],)"
        R"("access":[{"emitter_id":"7","attachment_id":3,"target_id":"sut","detected":true,"pd":0.8},)"
        R"({"emitter_id":"8","attachment_id":null,"target_id":"sut","detected":false,"pd":null}]})",
        error);
    REQUIRE(msg.has_value());
    const auto& state = std::get<fc3d::StateMsg>(*msg);
    CHECK(state.t == 12.5);
    CHECK(state.moving[0].roll_deg == -5.0);
    CHECK(state.beams[0].shape == "cone");
    CHECK(state.beams[0].colour[1] == 0.5f);
    CHECK(state.access[0].pd.value() == 0.8);
    CHECK_FALSE(state.access[1].attachment_id.has_value());
    CHECK_FALSE(state.access[1].pd.has_value());
}

TEST_CASE("small messages parse") {
    std::string error;
    CHECK(std::get<fc3d::VisibleMsg>(*fc3d::parseLine(R"({"type":"visible","value":false})", error)).value == false);
    CHECK(std::holds_alternative<fc3d::StandaloneMsg>(*fc3d::parseLine(R"({"type":"standalone"})", error)));
    CHECK(std::holds_alternative<fc3d::QuitMsg>(*fc3d::parseLine(R"({"type":"quit"})", error)));
    auto camera = std::get<fc3d::CameraMsg>(*fc3d::parseLine(
        R"({"type":"camera","mode":"pose","lat":13,"lon":77,"alt_m":0,"heading_deg":10,"pitch_deg":-40,"range_m":9000})",
        error));
    CHECK(camera.mode == "pose");
    CHECK(camera.range_m == 9000.0);
    auto lookAt = std::get<fc3d::CameraMsg>(*fc3d::parseLine(R"({"type":"camera","mode":"look_at","id":"7"})", error));
    CHECK(lookAt.id == "7");
}

TEST_CASE("bad lines are refused with a reason") {
    std::string error;
    CHECK_FALSE(fc3d::parseLine("{not json", error).has_value());
    CHECK_THAT(error, ContainsSubstring("JSON"));
    CHECK_FALSE(fc3d::parseLine(R"({"type":"teleport"})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("teleport"));
    CHECK_FALSE(fc3d::parseLine(R"({"value":1})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("type"));
    CHECK_FALSE(fc3d::parseLine(
        R"({"type":"scene","objects":[{"id":"1","name":"x","lat":1,"lon":1,"alt_m":null,"mast_height_m":0,)"
        R"("facing_deg":0,"range_m":null,"model":null,"editable":false}],"routes":[],"basemap":null,)"
        R"("labels_dir":null,"layers":{"beams":true,"access":true,"rings":"off","trails":true,"routes":true,)"
        R"("labels":true,"edit":false},"trail_seconds":300})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("kind"));
    CHECK_FALSE(fc3d::parseLine(
        R"({"type":"state","t":1,"moving":[{"id":"sut","lat":95,"lon":77,"alt_m":0,"heading_deg":0,)"
        R"("pitch_deg":0,"roll_deg":0}],"beams":[],"access":[]})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("lat"));
    CHECK_FALSE(fc3d::parseLine(R"({"type":"camera","mode":"orbit"})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("mode"));
}

TEST_CASE("outgoing lines use the protocol's names") {
    using nlohmann::json;
    auto ready = json::parse(fc3d::makeReady("abc", 0x1234, "1"));
    CHECK(ready["type"] == "ready");
    CHECK(ready["token"] == "abc");
    CHECK(ready["hwnd"] == 0x1234);
    CHECK(ready["version"] == "1");
    CHECK(json::parse(fc3d::makeSelected("7"))["id"] == "7");
    auto move = json::parse(fc3d::makeEditPosition("7", 13.5, 77.25));
    CHECK(move["type"] == "edit");
    CHECK(move["lat"] == 13.5);
    CHECK_FALSE(move.contains("facing_deg"));
    auto turn = json::parse(fc3d::makeEditFacing("7", 270.0));
    CHECK(turn["facing_deg"] == 270.0);
    CHECK_FALSE(turn.contains("lat"));
    CHECK(json::parse(fc3d::makeKey("F11"))["key"] == "F11");
    auto pose = json::parse(fc3d::makeCameraPose(13, 77, 0, 10, -40, 9000));
    CHECK(pose["type"] == "camera_pose");
    CHECK(pose["range_m"] == 9000.0);
}
```

`viewer3d/tests/test_link.cpp`:

```cpp
// Unit test for Link: connects to a listening socket on 127.0.0.1, receives
// lines (a bad one in the middle is skipped), sends a line back, and
// reports the connection closed when the server goes away.
#include <catch2/catch_test_macros.hpp>

#include <winsock2.h>
#include <ws2tcpip.h>

#include <chrono>
#include <string>
#include <thread>

#include "link.h"
#include "messages.h"

TEST_CASE("Link receives, skips bad lines, sends and notices close") {
    WSADATA wsa;
    REQUIRE(WSAStartup(MAKEWORD(2, 2), &wsa) == 0);
    SOCKET server = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    addr.sin_port = 0;
    REQUIRE(bind(server, reinterpret_cast<sockaddr*>(&addr), sizeof addr) == 0);
    REQUIRE(listen(server, 1) == 0);
    int len = sizeof addr;
    getsockname(server, reinterpret_cast<sockaddr*>(&addr), &len);
    int port = ntohs(addr.sin_port);

    fc3d::Link link;
    std::string error;
    REQUIRE(link.connect(port, error));
    SOCKET client = accept(server, nullptr, nullptr);
    REQUIRE(client != INVALID_SOCKET);

    std::string lines = "{\"type\":\"visible\",\"value\":false}\n{\"bad\n{\"type\":\"quit\"}\n";
    send(client, lines.data(), static_cast<int>(lines.size()), 0);

    std::vector<fc3d::Incoming> got;
    for (int i = 0; i < 200 && got.size() < 2; ++i) {
        link.drain(got);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    REQUIRE(got.size() == 2);
    CHECK(std::holds_alternative<fc3d::VisibleMsg>(got[0]));
    CHECK(std::holds_alternative<fc3d::QuitMsg>(got[1]));

    link.send(fc3d::makeKey("F11"));
    char buffer[256] = {};
    int n = recv(client, buffer, sizeof buffer - 1, 0);
    REQUIRE(n > 0);
    CHECK(std::string(buffer, n) == fc3d::makeKey("F11") + "\n");

    closesocket(client);
    bool open = true;
    for (int i = 0; i < 200 && open; ++i) {
        std::vector<fc3d::Incoming> none;
        open = link.drain(none);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    CHECK_FALSE(open);
    link.close();
    closesocket(server);
    WSACleanup();
}
```

Add both files to `fc3d_tests` in `viewer3d/CMakeLists.txt`:

```cmake
add_executable(fc3d_tests
    tests/test_dted_index.cpp
    tests/test_messages.cpp
    tests/test_link.cpp
)
```

- [ ] **Step 2: Run the build and see the tests fail to compile**

Run: `C:\msys64\usr\bin\bash.exe -lc "cd '<worktree>/viewer3d' && ./build.sh"` (with `MSYSTEM=UCRT64`).

Expected: a compile error, because `messages.h` and `link.h` don't exist yet.

- [ ] **Step 3: Write the messages unit**

`viewer3d/src/messages.h`:

```cpp
// The FlightCore <-> viewer protocol: one JSON object per line over
// 127.0.0.1. parseLine turns a received line into one typed message (or
// refuses it with a reason naming the field); the make* functions build
// the lines the viewer sends. Field names are documented in the E1 plan,
// Task 2, and mirrored by fgcore/view3d/scene_feed.py.
#pragma once
#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace fc3d {

// A model file plus the offsets from its FlightGear XML wrapper (metres
// and degrees, in the model's own frame).
struct ModelRef {
    std::string path;
    double x_m = 0, y_m = 0, z_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// One SUT or emitter in a scene. Moving kinds (sut, aircraft) have no
// position here; their positions come in state messages.
struct SceneObject {
    std::string id, kind, name;
    std::optional<double> lat, lon, alt_m;
    double mast_height_m = 0, facing_deg = 0;
    std::optional<double> range_m;
    std::optional<ModelRef> model;
    bool editable = false;
};

struct RoutePoint { double lat = 0, lon = 0, alt_m = 0; };
struct Route { std::string owner_id; std::vector<RoutePoint> points; };

// The toolbar's layer toggles. rings is "off", "ring" or "dome".
struct Layers {
    bool beams = true, access = true;
    std::string rings = "off";
    bool trails = true, routes = true, labels = true, edit = false;
};

struct SceneMsg {
    std::vector<SceneObject> objects;
    std::vector<Route> routes;
    std::string basemap, labels_dir;  // empty when null
    Layers layers;
    double trail_seconds = 300;
};

struct MovingPose {
    std::string id;
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// One radar/sensor volume this tick: a "cone" (elliptical, centred on
// az/el) or a "sector" (az +-half_az by el +-half_el, the volume a sector
// or scan covers). faint marks coverage drawn lighter.
struct Beam {
    std::string owner_id;
    int attachment_id = 0;
    std::string shape;
    bool faint = false;
    double az_deg = 0, half_az_deg = 0, el_deg = 0, half_el_deg = 0, range_m = 0;
    std::array<float, 3> colour{1.0f, 1.0f, 1.0f};
};

struct Access {
    std::string emitter_id;
    std::optional<int> attachment_id;
    std::string target_id;
    bool detected = false;
    std::optional<double> pd;
};

struct StateMsg {
    double t = 0;
    std::vector<MovingPose> moving;
    std::vector<Beam> beams;
    std::vector<Access> access;
};

// mode is "follow_sut", "look_at" (uses id) or "pose" (uses the numbers).
struct CameraMsg {
    std::string mode, id;
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = -45, range_m = 10000;
};

struct VisibleMsg { bool value = true; };
struct StandaloneMsg {};
struct QuitMsg {};

using Incoming = std::variant<SceneMsg, StateMsg, CameraMsg, VisibleMsg, StandaloneMsg, QuitMsg>;

// Parses one received line. Returns the message, or nothing with error set
// ("bad JSON: ...", "unknown type 'x'", "scene.objects[2].kind: missing",
// "state.moving[0].lat: out of range"). Nothing half-parsed is returned.
std::optional<Incoming> parseLine(const std::string& line, std::string& error);

// True when both are empty, or both name the same path with the same offsets.
bool sameModel(const std::optional<ModelRef>& a, const std::optional<ModelRef>& b);

// Outgoing lines, without the trailing newline (Link::send adds it).
std::string makeReady(const std::string& token, std::uint64_t hwnd, const std::string& version);
std::string makeSelected(const std::string& id);
std::string makeEditPosition(const std::string& id, double lat, double lon);
std::string makeEditFacing(const std::string& id, double facing_deg);
std::string makeKey(const std::string& key);
std::string makeCameraPose(double lat, double lon, double alt_m, double heading_deg, double pitch_deg, double range_m);

}  // namespace fc3d
```

`viewer3d/src/messages.cpp`:

```cpp
// See messages.h. Parsing uses nlohmann::json; every field read goes
// through the small helpers below, which throw FieldError naming the full
// path (e.g. "scene.objects[2].kind"), so parseLine reports exactly which
// field was wrong.
#include "messages.h"

#include <cmath>
#include <stdexcept>

#include <nlohmann/json.hpp>

namespace fc3d {

using nlohmann::json;

namespace {

// Thrown by the helpers; parseLine turns it into the error text.
struct FieldError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// The JSON value at j[key]; throws "<where>.<key>: missing" if absent.
const json& field(const json& j, const char* key, const std::string& where) {
    auto it = j.find(key);
    if (it == j.end()) throw FieldError(where + "." + key + ": missing");
    return *it;
}

// A finite number at j[key].
double num(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_number()) throw FieldError(where + "." + key + ": not a number");
    double d = v.get<double>();
    if (!std::isfinite(d)) throw FieldError(where + "." + key + ": not finite");
    return d;
}

// A number or null at j[key] (a missing key counts as null).
std::optional<double> optNum(const json& j, const char* key, const std::string& where) {
    auto it = j.find(key);
    if (it == j.end() || it->is_null()) return std::nullopt;
    return num(j, key, where);
}

// A string at j[key].
std::string str(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_string()) throw FieldError(where + "." + key + ": not a string");
    return v.get<std::string>();
}

// A string or null at j[key]; null and missing give "".
std::string optStr(const json& j, const char* key, const std::string& where) {
    auto it = j.find(key);
    if (it == j.end() || it->is_null()) return "";
    return str(j, key, where);
}

// A boolean at j[key].
bool boolean(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_boolean()) throw FieldError(where + "." + key + ": not true/false");
    return v.get<bool>();
}

// The array at j[key].
const json& array(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_array()) throw FieldError(where + "." + key + ": not a list");
    return v;
}

// Checks a latitude/longitude pair is on the Earth.
void checkLatLon(double lat, double lon, const std::string& where) {
    if (lat < -90.0 || lat > 90.0) throw FieldError(where + ".lat: out of range");
    if (lon < -180.0 || lon > 180.0) throw FieldError(where + ".lon: out of range");
}

// The "scene" message: objects, routes, imagery folders, layers, trail length.
SceneMsg parseScene(const json& j) {
    SceneMsg scene;
    const json& objects = array(j, "objects", "scene");
    for (size_t i = 0; i < objects.size(); ++i) {
        std::string where = "scene.objects[" + std::to_string(i) + "]";
        const json& o = objects[i];
        SceneObject obj;
        obj.id = str(o, "id", where);
        obj.kind = str(o, "kind", where);
        if (obj.kind != "sut" && obj.kind != "facility" && obj.kind != "aircraft" && obj.kind != "marine" &&
            obj.kind != "ship") {
            throw FieldError(where + ".kind: unknown '" + obj.kind + "'");
        }
        obj.name = str(o, "name", where);
        obj.lat = optNum(o, "lat", where);
        obj.lon = optNum(o, "lon", where);
        obj.alt_m = optNum(o, "alt_m", where);
        bool moving = obj.kind == "sut" || obj.kind == "aircraft";
        if (!moving) {
            if (!obj.lat || !obj.lon) throw FieldError(where + ".lat: missing for a ground object");
            checkLatLon(*obj.lat, *obj.lon, where);
        }
        obj.mast_height_m = num(o, "mast_height_m", where);
        obj.facing_deg = num(o, "facing_deg", where);
        obj.range_m = optNum(o, "range_m", where);
        const json& model = field(o, "model", where);
        if (!model.is_null()) {
            std::string mw = where + ".model";
            ModelRef ref;
            ref.path = str(model, "path", mw);
            ref.x_m = num(model, "x_m", mw);
            ref.y_m = num(model, "y_m", mw);
            ref.z_m = num(model, "z_m", mw);
            ref.heading_deg = num(model, "heading_deg", mw);
            ref.pitch_deg = num(model, "pitch_deg", mw);
            ref.roll_deg = num(model, "roll_deg", mw);
            obj.model = ref;
        }
        obj.editable = boolean(o, "editable", where);
        scene.objects.push_back(std::move(obj));
    }
    const json& routes = array(j, "routes", "scene");
    for (size_t i = 0; i < routes.size(); ++i) {
        std::string where = "scene.routes[" + std::to_string(i) + "]";
        Route route;
        route.owner_id = str(routes[i], "owner_id", where);
        const json& points = array(routes[i], "points", where);
        for (size_t k = 0; k < points.size(); ++k) {
            std::string pw = where + ".points[" + std::to_string(k) + "]";
            RoutePoint p{num(points[k], "lat", pw), num(points[k], "lon", pw), num(points[k], "alt_m", pw)};
            checkLatLon(p.lat, p.lon, pw);
            route.points.push_back(p);
        }
        scene.routes.push_back(std::move(route));
    }
    scene.basemap = optStr(j, "basemap", "scene");
    scene.labels_dir = optStr(j, "labels_dir", "scene");
    const json& layers = field(j, "layers", "scene");
    scene.layers.beams = boolean(layers, "beams", "scene.layers");
    scene.layers.access = boolean(layers, "access", "scene.layers");
    scene.layers.rings = str(layers, "rings", "scene.layers");
    if (scene.layers.rings != "off" && scene.layers.rings != "ring" && scene.layers.rings != "dome") {
        throw FieldError("scene.layers.rings: unknown '" + scene.layers.rings + "'");
    }
    scene.layers.trails = boolean(layers, "trails", "scene.layers");
    scene.layers.routes = boolean(layers, "routes", "scene.layers");
    scene.layers.labels = boolean(layers, "labels", "scene.layers");
    scene.layers.edit = boolean(layers, "edit", "scene.layers");
    scene.trail_seconds = num(j, "trail_seconds", "scene");
    return scene;
}

// The "state" message: moving poses, beam volumes, access results.
StateMsg parseState(const json& j) {
    StateMsg state;
    state.t = num(j, "t", "state");
    const json& moving = array(j, "moving", "state");
    for (size_t i = 0; i < moving.size(); ++i) {
        std::string where = "state.moving[" + std::to_string(i) + "]";
        const json& m = moving[i];
        MovingPose p;
        p.id = str(m, "id", where);
        p.lat = num(m, "lat", where);
        p.lon = num(m, "lon", where);
        checkLatLon(p.lat, p.lon, where);
        p.alt_m = num(m, "alt_m", where);
        p.heading_deg = num(m, "heading_deg", where);
        p.pitch_deg = num(m, "pitch_deg", where);
        p.roll_deg = num(m, "roll_deg", where);
        state.moving.push_back(p);
    }
    const json& beams = array(j, "beams", "state");
    for (size_t i = 0; i < beams.size(); ++i) {
        std::string where = "state.beams[" + std::to_string(i) + "]";
        const json& b = beams[i];
        Beam beam;
        beam.owner_id = str(b, "owner_id", where);
        beam.attachment_id = static_cast<int>(num(b, "attachment_id", where));
        beam.shape = str(b, "shape", where);
        if (beam.shape != "cone" && beam.shape != "sector") throw FieldError(where + ".shape: unknown '" + beam.shape + "'");
        beam.faint = boolean(b, "faint", where);
        beam.az_deg = num(b, "az_deg", where);
        beam.half_az_deg = num(b, "half_az_deg", where);
        beam.el_deg = num(b, "el_deg", where);
        beam.half_el_deg = num(b, "half_el_deg", where);
        beam.range_m = num(b, "range_m", where);
        const json& colour = array(b, "colour", where);
        if (colour.size() != 3) throw FieldError(where + ".colour: needs 3 numbers");
        for (int c = 0; c < 3; ++c) {
            if (!colour[c].is_number()) throw FieldError(where + ".colour: not a number");
            beam.colour[c] = colour[c].get<float>();
        }
        state.beams.push_back(beam);
    }
    const json& access = array(j, "access", "state");
    for (size_t i = 0; i < access.size(); ++i) {
        std::string where = "state.access[" + std::to_string(i) + "]";
        const json& a = access[i];
        Access entry;
        entry.emitter_id = str(a, "emitter_id", where);
        if (auto id = optNum(a, "attachment_id", where)) entry.attachment_id = static_cast<int>(*id);
        entry.target_id = str(a, "target_id", where);
        entry.detected = boolean(a, "detected", where);
        entry.pd = optNum(a, "pd", where);
        state.access.push_back(entry);
    }
    return state;
}

// The "camera" message; which fields are needed depends on the mode.
CameraMsg parseCamera(const json& j) {
    CameraMsg camera;
    camera.mode = str(j, "mode", "camera");
    if (camera.mode == "look_at") {
        camera.id = str(j, "id", "camera");
    } else if (camera.mode == "pose") {
        camera.lat = num(j, "lat", "camera");
        camera.lon = num(j, "lon", "camera");
        checkLatLon(camera.lat, camera.lon, "camera");
        camera.alt_m = num(j, "alt_m", "camera");
        camera.heading_deg = num(j, "heading_deg", "camera");
        camera.pitch_deg = num(j, "pitch_deg", "camera");
        camera.range_m = num(j, "range_m", "camera");
    } else if (camera.mode != "follow_sut") {
        throw FieldError("camera.mode: unknown '" + camera.mode + "'");
    }
    return camera;
}

}  // namespace

std::optional<Incoming> parseLine(const std::string& line, std::string& error) {
    json j;
    try {
        j = json::parse(line);
    } catch (const json::parse_error& e) {
        error = std::string("bad JSON: ") + e.what();
        return std::nullopt;
    }
    try {
        if (!j.is_object()) throw FieldError("message: not an object");
        std::string type = str(j, "type", "message");
        if (type == "scene") return Incoming{parseScene(j)};
        if (type == "state") return Incoming{parseState(j)};
        if (type == "camera") return Incoming{parseCamera(j)};
        if (type == "visible") return Incoming{VisibleMsg{boolean(j, "value", "visible")}};
        if (type == "standalone") return Incoming{StandaloneMsg{}};
        if (type == "quit") return Incoming{QuitMsg{}};
        throw FieldError("unknown type '" + type + "'");
    } catch (const FieldError& e) {
        error = e.what();
    } catch (const json::exception& e) {
        error = std::string("bad value: ") + e.what();
    }
    return std::nullopt;
}

bool sameModel(const std::optional<ModelRef>& a, const std::optional<ModelRef>& b) {
    if (a.has_value() != b.has_value()) return false;
    if (!a) return true;
    return a->path == b->path && a->x_m == b->x_m && a->y_m == b->y_m && a->z_m == b->z_m &&
           a->heading_deg == b->heading_deg && a->pitch_deg == b->pitch_deg && a->roll_deg == b->roll_deg;
}

std::string makeReady(const std::string& token, std::uint64_t hwnd, const std::string& version) {
    return json{{"type", "ready"}, {"token", token}, {"hwnd", hwnd}, {"version", version}}.dump();
}

std::string makeSelected(const std::string& id) { return json{{"type", "selected"}, {"id", id}}.dump(); }

std::string makeEditPosition(const std::string& id, double lat, double lon) {
    return json{{"type", "edit"}, {"id", id}, {"lat", lat}, {"lon", lon}}.dump();
}

std::string makeEditFacing(const std::string& id, double facing_deg) {
    return json{{"type", "edit"}, {"id", id}, {"facing_deg", facing_deg}}.dump();
}

std::string makeKey(const std::string& key) { return json{{"type", "key"}, {"key", key}}.dump(); }

std::string makeCameraPose(double lat, double lon, double alt_m, double heading_deg, double pitch_deg, double range_m) {
    return json{{"type", "camera_pose"}, {"lat", lat}, {"lon", lon}, {"alt_m", alt_m},
                {"heading_deg", heading_deg}, {"pitch_deg", pitch_deg}, {"range_m", range_m}}
        .dump();
}

}  // namespace fc3d
```

- [ ] **Step 4: Write the link unit**

`viewer3d/src/link.h`:

```cpp
// The viewer's connection to FlightCore: one TCP socket to 127.0.0.1:port.
// A reader thread splits incoming bytes into lines, parses each with
// parseLine (bad lines are logged and skipped) and queues the messages;
// the render thread collects them with drain() once per frame and sends
// with send(). Nothing here ever connects anywhere but 127.0.0.1.
#pragma once
#include <winsock2.h>

#include <atomic>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "messages.h"

namespace fc3d {

class Link {
public:
    Link() = default;
    ~Link();
    Link(const Link&) = delete;
    Link& operator=(const Link&) = delete;

    // Connects to 127.0.0.1:port (blocking; localhost answers at once) and
    // starts the reader thread. False with error set on failure.
    bool connect(int port, std::string& error);

    // Sends line plus "\n". Safe from any thread; a failed send marks the
    // link closed.
    void send(const std::string& line);

    // Appends every message received since the last call to out. Returns
    // false once the connection has closed (messages that arrived before
    // the close are still appended by that same call).
    bool drain(std::vector<Incoming>& out);

    // Closes the socket and waits for the reader thread. Idempotent.
    void close();

private:
    // The reader thread: recv, split on '\n', parse, queue; ends when the
    // socket closes.
    void readLoop();

    SOCKET socket_ = INVALID_SOCKET;
    bool wsaStarted_ = false;
    std::thread reader_;
    std::mutex inboxMutex_, sendMutex_;
    std::vector<Incoming> inbox_;
    std::atomic<bool> open_{false};
};

}  // namespace fc3d
```

`viewer3d/src/link.cpp`:

```cpp
// See link.h.
#include "link.h"

#include <ws2tcpip.h>

#include <spdlog/spdlog.h>

namespace fc3d {

Link::~Link() { close(); }

bool Link::connect(int port, std::string& error) {
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) {
        error = "WSAStartup failed";
        return false;
    }
    wsaStarted_ = true;
    socket_ = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (socket_ == INVALID_SOCKET) {
        error = "socket() failed";
        return false;
    }
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(static_cast<u_short>(port));
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    if (::connect(socket_, reinterpret_cast<sockaddr*>(&addr), sizeof addr) != 0) {
        error = "could not connect to 127.0.0.1:" + std::to_string(port);
        closesocket(socket_);
        socket_ = INVALID_SOCKET;
        return false;
    }
    BOOL noDelay = TRUE;  // small lines: send at once
    setsockopt(socket_, IPPROTO_TCP, TCP_NODELAY, reinterpret_cast<const char*>(&noDelay), sizeof noDelay);
    open_ = true;
    reader_ = std::thread(&Link::readLoop, this);
    return true;
}

void Link::readLoop() {
    std::string pending;
    char buffer[65536];
    while (true) {
        int n = recv(socket_, buffer, sizeof buffer, 0);
        if (n <= 0) break;
        pending.append(buffer, n);
        size_t start = 0, newline;
        while ((newline = pending.find('\n', start)) != std::string::npos) {
            std::string line = pending.substr(start, newline - start);
            start = newline + 1;
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (line.empty()) continue;
            std::string error;
            if (auto message = parseLine(line, error)) {
                std::lock_guard<std::mutex> lock(inboxMutex_);
                inbox_.push_back(std::move(*message));
            } else {
                spdlog::warn("skipped a bad message from FlightCore: {}", error);
            }
        }
        pending.erase(0, start);
    }
    open_ = false;
}

void Link::send(const std::string& line) {
    if (!open_) return;
    std::string data = line + "\n";
    std::lock_guard<std::mutex> lock(sendMutex_);
    size_t sent = 0;
    while (sent < data.size()) {
        int n = ::send(socket_, data.data() + sent, static_cast<int>(data.size() - sent), 0);
        if (n <= 0) {
            open_ = false;
            return;
        }
        sent += static_cast<size_t>(n);
    }
}

bool Link::drain(std::vector<Incoming>& out) {
    bool stillOpen = open_;
    std::lock_guard<std::mutex> lock(inboxMutex_);
    for (auto& message : inbox_) out.push_back(std::move(message));
    inbox_.clear();
    return stillOpen;
}

void Link::close() {
    if (socket_ != INVALID_SOCKET) {
        shutdown(socket_, SD_BOTH);
        closesocket(socket_);
        socket_ = INVALID_SOCKET;
    }
    if (reader_.joinable()) reader_.join();
    open_ = false;
    if (wsaStarted_) {
        WSACleanup();
        wsaStarted_ = false;
    }
}

}  // namespace fc3d
```

Add both to `fc3dcore`:

```cmake
add_library(fc3dcore STATIC
    src/log.cpp
    src/dted_index.cpp
    src/messages.cpp
    src/link.cpp
)
```

- [ ] **Step 5: Build. Every test must pass.**

Run `./build.sh` as in Step 2. Expected: `100% tests passed, 0 tests failed`, then `BUILD_FC3D_OK`.

- [ ] **Step 6: Commit**

```bash
git add viewer3d/CMakeLists.txt viewer3d/src/messages.h viewer3d/src/messages.cpp viewer3d/src/link.h viewer3d/src/link.cpp viewer3d/tests/test_messages.cpp viewer3d/tests/test_link.cpp
git commit -m "feat(view3d): viewer protocol parsing and the localhost link

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---


### Task 3: Geometry and smoothing (C++, pure maths)

**Files:**
- Create:
  - `viewer3d/src/geometry.h`, `viewer3d/src/geometry.cpp`;
  - `viewer3d/src/smoothing.h`, `viewer3d/src/smoothing.cpp`;
  - `viewer3d/tests/test_geometry.cpp`, `viewer3d/tests/test_smoothing.cpp`.
- Modify: `viewer3d/CMakeLists.txt`.

**Interfaces:**
- Produces:
  - `struct Vec3 {x,y,z}`; `struct Mat3` with `apply(Vec3)` and `operator*`; `struct Mesh {vertices, triangles}`; `kPi`;
  - `directionEnu(az, el)`;
  - the rotations `rotX`, `rotY`, `rotZ`, `bodyToEnu(h, p, r)` and `modelOffsets(h, p, r)`;
  - the angle helpers `wrap360`, `shortestDelta`, `bearingEnu(east, north)`, `enuOffset(lat0, lon0, lat1, lon1)`;
  - the meshes `coneMesh(half_az, half_el, range, segments)` and `sectorMesh(half_az, el_min, el_max, range, az_steps, el_steps)`;
  - `struct Pose`, `class Smoother` with `push(t, pose)` and `at(t)`, `interpolate(a, b, f)`, and `kRenderDelay = 0.1`.
- Frame conventions (used by Tasks 4–6):
  - **ENU:** x = east, y = north, z = up.
  - **FlightGear model frame:** x = aft, y = right, z = up.
  - `bodyToEnu(h, p, r) = rotZ(-h)·rotX(p)·rotY(r)·rotZ(-90°)` (column vectors).

- [ ] **Step 1: Write the failing tests**

`viewer3d/tests/test_geometry.cpp`:

```cpp
// Unit tests for geometry: every rotation and mesh against hand-worked
// numbers (directions on the compass, FlightGear's nose/right-wing axes,
// vertex and triangle counts, distances from the apex).
#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <cmath>

#include "geometry.h"

using Catch::Approx;
using fc3d::Vec3;

// Checks two vectors agree to 1e-9.
static void checkVec(const Vec3& a, const Vec3& b) {
    CHECK(a.x == Approx(b.x).margin(1e-9));
    CHECK(a.y == Approx(b.y).margin(1e-9));
    CHECK(a.z == Approx(b.z).margin(1e-9));
}

static double length(const Vec3& v) { return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z); }

TEST_CASE("directionEnu points along the compass") {
    checkVec(fc3d::directionEnu(0, 0), {0, 1, 0});
    checkVec(fc3d::directionEnu(90, 0), {1, 0, 0});
    checkVec(fc3d::directionEnu(180, 0), {0, -1, 0});
    checkVec(fc3d::directionEnu(0, 90), {0, 0, 1});
}

TEST_CASE("bodyToEnu turns FlightGear's axes into heading, pitch and roll") {
    const Vec3 nose{-1, 0, 0}, rightWing{0, 1, 0}, up{0, 0, 1};
    checkVec(fc3d::bodyToEnu(0, 0, 0).apply(nose), {0, 1, 0});
    checkVec(fc3d::bodyToEnu(0, 0, 0).apply(rightWing), {1, 0, 0});
    checkVec(fc3d::bodyToEnu(0, 0, 0).apply(up), {0, 0, 1});
    checkVec(fc3d::bodyToEnu(90, 0, 0).apply(nose), {1, 0, 0});
    checkVec(fc3d::bodyToEnu(0, 10, 0).apply(nose), fc3d::directionEnu(0, 10));
    const double r = 30.0 * fc3d::kPi / 180.0;
    checkVec(fc3d::bodyToEnu(0, 0, 30).apply(rightWing), {std::cos(r), 0, -std::sin(r)});
    checkVec(fc3d::bodyToEnu(135, 0, 0).apply(nose), fc3d::directionEnu(135, 0));
}

TEST_CASE("angle helpers") {
    CHECK(fc3d::wrap360(-10) == Approx(350));
    CHECK(fc3d::wrap360(725) == Approx(5));
    CHECK(fc3d::shortestDelta(350, 10) == Approx(20));
    CHECK(fc3d::shortestDelta(10, 350) == Approx(-20));
    CHECK(fc3d::bearingEnu(1, 0) == Approx(90));
    CHECK(fc3d::bearingEnu(0, -1) == Approx(180));
    CHECK(fc3d::bearingEnu(-1, 0) == Approx(270));
    CHECK(fc3d::bearingEnu(0, 1) == Approx(0));
}

TEST_CASE("enuOffset gives metres east and north") {
    Vec3 north = fc3d::enuOffset(12.0, 77.0, 12.01, 77.0);
    CHECK(north.y == Approx(1105.74).margin(0.5));
    CHECK(north.x == Approx(0).margin(1e-6));
    Vec3 east = fc3d::enuOffset(12.0, 77.0, 12.0, 77.01);
    CHECK(east.x == Approx(1113.2 * std::cos(12.0 * fc3d::kPi / 180.0)).margin(0.5));
    Vec3 dateline = fc3d::enuOffset(0.0, 179.99, 0.0, -179.99);
    CHECK(dateline.x == Approx(2226.4).margin(1.0));
}

TEST_CASE("coneMesh is an apex, a ring and a cap") {
    fc3d::Mesh cone = fc3d::coneMesh(10, 5, 1000, 24);
    REQUIRE(cone.vertices.size() == 26);
    CHECK(cone.triangles.size() == 2 * 24 * 3);
    checkVec(cone.vertices[0], {0, 0, 0});
    for (int i = 1; i <= 24; ++i) CHECK(length(cone.vertices[i]) == Approx(1000));
    // Ring vertex 0 (t = 0) is at +half_az, elevation 0.
    CHECK(fc3d::bearingEnu(cone.vertices[1].x, cone.vertices[1].y) == Approx(10));
    CHECK(cone.vertices[1].z == Approx(0).margin(1e-9));
    // Ring vertex 6 (t = 90 degrees) is at az 0, elevation +half_el.
    CHECK(cone.vertices[7].z == Approx(1000 * std::sin(5 * fc3d::kPi / 180)));
    checkVec(cone.vertices[25], {0, 1000, 0});
}

TEST_CASE("sectorMesh surface, sides and full circle") {
    fc3d::Mesh wedge = fc3d::sectorMesh(30, 0, 90, 5000, 12, 6);
    REQUIRE(wedge.vertices.size() == 13 * 7 + 1);
    // 144 surface + left 6 + right 6 + bottom 12 (no top: it ends at 90 degrees).
    CHECK(wedge.triangles.size() / 3 == 168);
    for (size_t i = 0; i < wedge.vertices.size() - 1; ++i) CHECK(length(wedge.vertices[i]) == Approx(5000));
    CHECK(fc3d::bearingEnu(wedge.vertices[0].x, wedge.vertices[0].y) == Approx(330));
    fc3d::Mesh dome = fc3d::sectorMesh(180, 0, 90, 5000, 12, 6);
    CHECK(dome.triangles.size() / 3 == 144 + 12);
    fc3d::Mesh band = fc3d::sectorMesh(20, -5, 25, 1000, 4, 3);
    CHECK(band.triangles.size() / 3 == 2 * 4 * 3 + 3 + 3 + 4 + 4);
}
```

`viewer3d/tests/test_smoothing.cpp`:

```cpp
// Unit tests for Smoother: empty before any sample, held at the ends,
// interpolated between, angles taking the short way round.
#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <cmath>

#include "smoothing.h"

using Catch::Approx;

static fc3d::Pose pose(double lat, double lon, double alt, double heading) {
    fc3d::Pose p;
    p.lat = lat;
    p.lon = lon;
    p.alt_m = alt;
    p.heading_deg = heading;
    return p;
}

TEST_CASE("Smoother is empty before the first sample and holds a single one") {
    fc3d::Smoother s;
    CHECK_FALSE(s.at(1.0).has_value());
    s.push(1.0, pose(13, 77, 1000, 90));
    CHECK(s.at(0.0)->lat == 13);
    CHECK(s.at(5.0)->heading_deg == 90);
}

TEST_CASE("Smoother interpolates and clamps") {
    fc3d::Smoother s;
    s.push(0.0, pose(13.0, 77.0, 1000, 350));
    s.push(1.0, pose(13.1, 77.2, 2000, 10));
    auto mid = s.at(0.5);
    CHECK(mid->lat == Approx(13.05));
    CHECK(mid->lon == Approx(77.1));
    CHECK(mid->alt_m == Approx(1500));
    CHECK(mid->heading_deg == Approx(0).margin(1e-9));
    CHECK(s.at(-1.0)->lat == Approx(13.0));
    CHECK(s.at(9.0)->lat == Approx(13.1));
}

TEST_CASE("Smoother restarts on a non-increasing time") {
    fc3d::Smoother s;
    s.push(5.0, pose(10, 70, 0, 0));
    s.push(5.0, pose(11, 71, 0, 0));
    CHECK(s.at(4.0)->lat == 11);
    CHECK(s.at(6.0)->lat == 11);
}

TEST_CASE("interpolate crosses the date line the short way") {
    auto p = fc3d::interpolate(pose(0, 179.9, 0, 0), pose(0, -179.9, 0, 0), 0.5);
    CHECK(std::abs(p.lon) == Approx(180.0));
}
```

Add `tests/test_geometry.cpp` and `tests/test_smoothing.cpp` to `fc3d_tests`, and `src/geometry.cpp` and `src/smoothing.cpp` to `fc3dcore`.

- [ ] **Step 2: Build and see the tests fail**

Run `./build.sh`. Expected: a compile error, because `geometry.h` and `smoothing.h` are not found.

- [ ] **Step 3: Write the geometry unit**

`viewer3d/src/geometry.h`:

```cpp
// Pure maths for the viewer, no OSG: 3x3 rotations between FlightGear's
// model frame and local East-North-Up (ENU), compass helpers, flat-Earth
// ENU offsets, and the cone / sector meshes the beam, dome and coverage
// overlays draw. Unit-tested in tests/test_geometry.cpp.
//
// Frames: ENU is x = east, y = north, z = up (osgEarth's local frame at a
// GeoTransform). FlightGear models use x = aft, y = right, z = up.
#pragma once
#include <vector>

namespace fc3d {

constexpr double kPi = 3.14159265358979323846;

struct Vec3 {
    double x = 0, y = 0, z = 0;
};

// A 3x3 matrix used on column vectors: apply(v) = M * v.
struct Mat3 {
    double m[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    Vec3 apply(const Vec3& v) const;
    Mat3 operator*(const Mat3& other) const;
};

// Triangles as index triples into vertices (the overlays draw both faces,
// so winding doesn't matter).
struct Mesh {
    std::vector<Vec3> vertices;
    std::vector<unsigned> triangles;
};

// Unit vector in ENU for a compass azimuth (clockwise from north) and an
// elevation above the horizontal, both in degrees.
Vec3 directionEnu(double az_deg, double el_deg);

// Right-handed rotations about the x, y and z axes by deg degrees.
Mat3 rotX(double deg);
Mat3 rotY(double deg);
Mat3 rotZ(double deg);

// FlightGear model frame -> ENU for a body at compass heading h, pitch p
// (nose up positive) and roll r (right wing down positive):
// rotZ(-h) * rotX(p) * rotY(r) * rotZ(-90). rotZ(-90) first turns the
// FlightGear nose (-x) to north and its right wing (+y) to east.
Mat3 bodyToEnu(double heading_deg, double pitch_deg, double roll_deg);

// The rotation part of a FlightGear XML <offsets> block, applied in the
// model's own frame: rotZ(heading) * rotY(pitch) * rotX(roll).
Mat3 modelOffsets(double heading_deg, double pitch_deg, double roll_deg);

// deg folded into [0, 360).
double wrap360(double deg);

// The signed turn from from_deg to to_deg the short way round, in (-180, 180].
double shortestDelta(double from_deg, double to_deg);

// Compass bearing (0..360) of a direction given in metres east and north.
double bearingEnu(double east_m, double north_m);

// Metres east (x) and north (y) from point 0 to point 1 on a local flat
// Earth (111,320 m per degree of longitude at the equator times
// cos(lat0); 110,574 m per degree of latitude). Accurate to well under 1%
// over the few kilometres a drag covers. z is 0.
Vec3 enuOffset(double lat0, double lon0, double lat1, double lon1);

// An elliptical cone from the origin out to range_m, pointing north and
// level (az 0, el 0), half_az_deg wide either side and half_el_deg high
// either side. Vertex 0 is the apex, vertices 1..segments the far ring
// (ring vertex i at angle t = 2*pi*i/segments: azimuth half_az*cos t,
// elevation half_el*sin t), the last vertex the centre of the far cap.
// 2 * segments triangles.
Mesh coneMesh(double half_az_deg, double half_el_deg, double range_m, int segments);

// A spherical sector centred on north: azimuth -half_az..+half_az, elevation
// el_min..el_max, radius range_m. Vertices: an (az_steps+1) x (el_steps+1)
// grid on the outer surface (row by row in elevation, each row west to east),
// then the apex at the origin. Triangles: the outer surface, plus flat side
// faces to the apex. The left and right sides are omitted when half_az >=
// 180 (a full circle has no sides). The bottom face is omitted when el_min
// <= -90 and the top face when el_max >= 90 (those edges collapse to a
// point).
Mesh sectorMesh(double half_az_deg, double el_min_deg, double el_max_deg, double range_m, int az_steps,
                int el_steps);

}  // namespace fc3d
```

`viewer3d/src/geometry.cpp`:

```cpp
// See geometry.h.
#include "geometry.h"

#include <cmath>

namespace fc3d {

// Degrees to radians.
static double rad(double deg) { return deg * kPi / 180.0; }

Vec3 Mat3::apply(const Vec3& v) const {
    return {m[0][0] * v.x + m[0][1] * v.y + m[0][2] * v.z, m[1][0] * v.x + m[1][1] * v.y + m[1][2] * v.z,
            m[2][0] * v.x + m[2][1] * v.y + m[2][2] * v.z};
}

Mat3 Mat3::operator*(const Mat3& o) const {
    Mat3 r;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) r.m[i][j] = m[i][0] * o.m[0][j] + m[i][1] * o.m[1][j] + m[i][2] * o.m[2][j];
    return r;
}

Vec3 directionEnu(double az_deg, double el_deg) {
    double a = rad(az_deg), e = rad(el_deg);
    return {std::sin(a) * std::cos(e), std::cos(a) * std::cos(e), std::sin(e)};
}

Mat3 rotX(double deg) {
    double c = std::cos(rad(deg)), s = std::sin(rad(deg));
    Mat3 r;
    r.m[1][1] = c; r.m[1][2] = -s;
    r.m[2][1] = s; r.m[2][2] = c;
    return r;
}

Mat3 rotY(double deg) {
    double c = std::cos(rad(deg)), s = std::sin(rad(deg));
    Mat3 r;
    r.m[0][0] = c; r.m[0][2] = s;
    r.m[2][0] = -s; r.m[2][2] = c;
    return r;
}

Mat3 rotZ(double deg) {
    double c = std::cos(rad(deg)), s = std::sin(rad(deg));
    Mat3 r;
    r.m[0][0] = c; r.m[0][1] = -s;
    r.m[1][0] = s; r.m[1][1] = c;
    return r;
}

Mat3 bodyToEnu(double heading_deg, double pitch_deg, double roll_deg) {
    return rotZ(-heading_deg) * rotX(pitch_deg) * rotY(roll_deg) * rotZ(-90.0);
}

Mat3 modelOffsets(double heading_deg, double pitch_deg, double roll_deg) {
    return rotZ(heading_deg) * rotY(pitch_deg) * rotX(roll_deg);
}

double wrap360(double deg) {
    double d = std::fmod(deg, 360.0);
    return d < 0 ? d + 360.0 : d;
}

double shortestDelta(double from_deg, double to_deg) {
    double d = wrap360(to_deg - from_deg);
    return d > 180.0 ? d - 360.0 : d;
}

double bearingEnu(double east_m, double north_m) { return wrap360(std::atan2(east_m, north_m) * 180.0 / kPi); }

Vec3 enuOffset(double lat0, double lon0, double lat1, double lon1) {
    return {shortestDelta(lon0, lon1) * 111320.0 * std::cos(rad(lat0)), (lat1 - lat0) * 110574.0, 0.0};
}

// A direction stretched to a length.
static Vec3 scaled(const Vec3& v, double k) { return {v.x * k, v.y * k, v.z * k}; }

Mesh coneMesh(double half_az_deg, double half_el_deg, double range_m, int segments) {
    Mesh mesh;
    mesh.vertices.push_back({0, 0, 0});
    for (int i = 0; i < segments; ++i) {
        double t = 2.0 * kPi * i / segments;
        mesh.vertices.push_back(scaled(directionEnu(half_az_deg * std::cos(t), half_el_deg * std::sin(t)), range_m));
    }
    const unsigned cap = static_cast<unsigned>(mesh.vertices.size());
    mesh.vertices.push_back(scaled(directionEnu(0, 0), range_m));
    for (int i = 0; i < segments; ++i) {
        unsigned a = 1 + i, b = 1 + (i + 1) % segments;
        mesh.triangles.insert(mesh.triangles.end(), {0u, a, b});   // side
        mesh.triangles.insert(mesh.triangles.end(), {cap, b, a});  // far cap
    }
    return mesh;
}

Mesh sectorMesh(double half_az_deg, double el_min_deg, double el_max_deg, double range_m, int az_steps,
                int el_steps) {
    Mesh mesh;
    const int cols = az_steps + 1;
    for (int e = 0; e <= el_steps; ++e) {
        double el = el_min_deg + (el_max_deg - el_min_deg) * e / el_steps;
        for (int a = 0; a <= az_steps; ++a) {
            double az = -half_az_deg + 2.0 * half_az_deg * a / az_steps;
            mesh.vertices.push_back(scaled(directionEnu(az, el), range_m));
        }
    }
    const unsigned apex = static_cast<unsigned>(mesh.vertices.size());
    mesh.vertices.push_back({0, 0, 0});
    auto index = [cols](int e, int a) { return static_cast<unsigned>(e * cols + a); };
    for (int e = 0; e < el_steps; ++e) {
        for (int a = 0; a < az_steps; ++a) {
            mesh.triangles.insert(mesh.triangles.end(), {index(e, a), index(e, a + 1), index(e + 1, a + 1)});
            mesh.triangles.insert(mesh.triangles.end(), {index(e, a), index(e + 1, a + 1), index(e + 1, a)});
        }
    }
    if (half_az_deg < 180.0) {
        for (int e = 0; e < el_steps; ++e) {
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(e, 0), index(e + 1, 0)});
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(e + 1, az_steps), index(e, az_steps)});
        }
    }
    if (el_min_deg > -90.0) {
        for (int a = 0; a < az_steps; ++a)
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(0, a + 1), index(0, a)});
    }
    if (el_max_deg < 90.0) {
        for (int a = 0; a < az_steps; ++a)
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(el_steps, a), index(el_steps, a + 1)});
    }
    return mesh;
}

}  // namespace fc3d
```

- [ ] **Step 4: Write the smoothing unit**

`viewer3d/src/smoothing.h`:

```cpp
// Smooth motion for moving objects. FlightCore sends a state message ten
// times a second; drawing every frame at the newest sample would jerk.
// Each moving object keeps its last two samples, timed by when they
// arrived, and is drawn kRenderDelay seconds in the past, interpolated
// between them. The image runs that much behind, but moves smoothly.
#pragma once
#include <optional>

namespace fc3d {

// How far behind the newest sample objects are drawn (spec: about 100 ms).
constexpr double kRenderDelay = 0.1;

struct Pose {
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// The pose a fraction f (0..1) of the way from a to b. Lat, alt and pitch
// are linear. Lon, heading and roll take the short way round, so 350 to 10
// degrees passes through 0, and 179.9 to -179.9 crosses the date line.
Pose interpolate(const Pose& a, const Pose& b, double f);

class Smoother {
public:
    // Adds a sample received at time_s. A time not after the newest
    // sample's restarts the history with this sample alone.
    void push(double time_s, const Pose& pose);

    // The pose at time_s: interpolated between the two samples, the older
    // one before it, the newer one after it, the only one if there is one;
    // empty before the first push.
    std::optional<Pose> at(double time_s) const;

private:
    struct Sample {
        double t;
        Pose pose;
    };
    std::optional<Sample> older_, newer_;
};

}  // namespace fc3d
```

`viewer3d/src/smoothing.cpp`:

```cpp
// See smoothing.h.
#include "smoothing.h"

#include "geometry.h"

namespace fc3d {

// lon folded into (-180, 180].
static double wrap180(double lon) {
    double w = wrap360(lon + 180.0) - 180.0;
    return w == -180.0 ? 180.0 : w;
}

Pose interpolate(const Pose& a, const Pose& b, double f) {
    Pose p;
    p.lat = a.lat + (b.lat - a.lat) * f;
    p.lon = wrap180(a.lon + shortestDelta(a.lon, b.lon) * f);
    p.alt_m = a.alt_m + (b.alt_m - a.alt_m) * f;
    p.heading_deg = wrap360(a.heading_deg + shortestDelta(a.heading_deg, b.heading_deg) * f);
    p.pitch_deg = a.pitch_deg + (b.pitch_deg - a.pitch_deg) * f;
    p.roll_deg = a.roll_deg + shortestDelta(a.roll_deg, b.roll_deg) * f;
    return p;
}

void Smoother::push(double time_s, const Pose& pose) {
    if (newer_ && time_s <= newer_->t) {
        older_.reset();
        newer_ = Sample{time_s, pose};
        return;
    }
    older_ = newer_;
    newer_ = Sample{time_s, pose};
}

std::optional<Pose> Smoother::at(double time_s) const {
    if (!newer_) return std::nullopt;
    if (!older_ || time_s >= newer_->t) return newer_->pose;
    if (time_s <= older_->t) return older_->pose;
    double f = (time_s - older_->t) / (newer_->t - older_->t);
    return interpolate(older_->pose, newer_->pose, f);
}

}  // namespace fc3d
```

- [ ] **Step 5: Build. Every test must pass.**

Run `./build.sh`. Expected: `100% tests passed`, then `BUILD_FC3D_OK`.

- [ ] **Step 6: Commit**

```bash
git add viewer3d/CMakeLists.txt viewer3d/src/geometry.h viewer3d/src/geometry.cpp viewer3d/src/smoothing.h viewer3d/src/smoothing.cpp viewer3d/tests/test_geometry.cpp viewer3d/tests/test_smoothing.cpp
git commit -m "feat(view3d): frame rotations, beam meshes and pose smoothing

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Objects, camera, the interactive viewer, and the scene self-test (C++)

This task turns the skeleton into the real viewer. It draws the SUT and emitters, connects to FlightCore, applies messages and sends `ready`, and its self-test proves that a scene loads and that clicking an object finds it.

**Files:**
- Create:
  - `viewer3d/src/objects.h`, `viewer3d/src/objects.cpp`;
  - `viewer3d/src/camera.h`, `viewer3d/src/camera.cpp`.
- Modify:
  - `viewer3d/CMakeLists.txt`;
  - `viewer3d/src/app.h`, `viewer3d/src/app.cpp`;
  - `viewer3d/src/selftest.cpp`;
  - `viewer3d/src/main.cpp`.

**Interfaces:**
- Consumes:
  - **Task 1:** `App`, `Options`, `setImagery`, `terrainHeight`.
  - **Task 2:**
    - the structs `SceneMsg`, `StateMsg`, `CameraMsg`, `Incoming`, `ModelRef`;
    - `parseLine`, `sameModel`;
    - the builders `makeReady`, `makeSelected`, `makeKey`, `makeCameraPose`;
    - `Link`.
  - **Task 3:** `Mat3`, `bodyToEnu`, `modelOffsets`, `Pose`, `Smoother`, `kRenderDelay`.
- Produces (used by Tasks 5 and 6):
  - **Free functions:**
    - `osg::Matrixd toOsg(const Mat3&)`;
    - `osg::Vec4 kindColour(const std::string&)`;
    - `bool isMovingKind(const std::string&)`;
    - `struct Pick {std::string id; bool handle;}`;
    - `Pick pickAt(const osg::Camera*, osg::Node* root, double x, double y)`: window pixels, origin bottom-left;
    - `bool projectToWindow(const osg::Camera*, const osg::Vec3d& world, double& x, double& y)`.
  - **`struct ObjectNode`**, with:
    - `info`, `place`, `attitude`, `scaler`, `offsets`, `handle`;
    - `label`, `smoother`, `pose`;
    - `placed`, `scale`, `markerOnly`.
  - **`class ObjectSet`**, with:
    - `applyScene`, `applyState(state, now_s)`, `update(draw_t, camera)`;
    - `setLabelsVisible`, `setHandlesVisible`;
    - `find(id)`, `all()`, `pickRoot()`;
    - `frame(id, Matrixd&)`: the local East-North-Up → world matrix at the object;
    - `worldCenter(id, Vec3d&)`, `mapNode()`.
  - **`class CameraControl`**, with `apply(CameraMsg, const ObjectSet&)`, `poseLine()` and `poseLineIfMoved(now_s)`.
  - **`App` additions:**
    - `run()`, `apply(const Incoming&, double now_s)`, `updateScene(double now_s)`;
    - `setSender(std::function<void(const std::string&)>)`, `send(const std::string&)`;
    - `objects()`, `cameraControl()`, `keyForwarder()`, `layers()`;
    - `double nowSeconds()`: a free function in `app.h`.

- [ ] **Step 1: Extend the CMake project**

In `viewer3d/CMakeLists.txt`, add these lines straight after `set(CMAKE_CXX_STANDARD_REQUIRED ON)`. They make `<windows.h>` leave out the old `winsock.h`, which clashes with `link.h`'s `<winsock2.h>`, and stop it defining `min`/`max` macros:

```cmake
# Lean <windows.h>: no old winsock.h (link.h uses winsock2.h) and no
# min/max macros (they break std::min/std::max).
add_compile_definitions(WIN32_LEAN_AND_MEAN NOMINMAX)
```

Replace the `fc3d` target's source list with:

```cmake
add_executable(fc3d WIN32
    src/main.cpp
    src/app.cpp
    src/window.cpp
    src/earth.cpp
    src/objects.cpp
    src/camera.cpp
    src/selftest.cpp
)
```

- [ ] **Step 2: Write the objects unit**

`viewer3d/src/objects.h`:

```cpp
// The SUT and the emitters in 3D: one chain of nodes per object, built and
// updated from scene messages, moved by state messages.
//
// Each object's chain, parent first:
//   place    osgEarth::GeoTransform - where it is. Ground kinds (facility,
//            marine, ship) use ALTMODE_RELATIVE at mast_height_m, so they
//            sit on the drawn DTED; moving kinds (sut, aircraft) use
//            ALTMODE_ABSOLUTE with the smoothed altitude. Its local frame
//            is East-North-Up (x east, y north, z up).
//   attitude osg::MatrixTransform - the body rotation: bodyToEnu(facing, 0,
//            0) for ground kinds, bodyToEnu(heading, pitch, roll) for
//            moving ones. Carries the user value "fc3d_id" that picking
//            reads.
//   scaler   osg::MatrixTransform - a uniform scale chosen every frame so a
//            model is never drawn smaller than kMinPixelsPerMetre pixels
//            per metre (never below real size, never above kMaxScale).
//   offsets  osg::MatrixTransform - the model's FlightGear XML <offsets>.
//   model    the loaded model, or a sphere in the kind's colour if the
//            model is missing.
// Also under place: the rotate handle (a flat ring at ground level; edit
// mode only, editable objects only), carrying the user value
// "fc3d_rotate". In a separate group under the MapNode: an osgEarth
// LabelNode with the object's name, kept at the object's position.
#pragma once
#include <map>
#include <set>
#include <string>

#include <osg/Camera>
#include <osg/Group>
#include <osg/MatrixTransform>
#include <osg/ref_ptr>
#include <osgEarth/GeoTransform>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>

#include "geometry.h"
#include "messages.h"
#include "smoothing.h"

namespace fc3d {

// Models are drawn at least this many pixels per metre (a 19 m jet is at
// least 38 px long), never smaller than real size, never more than
// kMaxScale times bigger.
constexpr double kMinPixelsPerMetre = 2.0;
constexpr double kMaxScale = 5000.0;
// The rotate handle rings the model: its inner radius is 1.3 x the
// model's bounding radius but at least kHandleInner metres (before
// scaling), its outer radius kHandleWidthRatio x the inner.
constexpr double kHandleInner = 22.0;
constexpr double kHandleWidthRatio = 1.35;

// Our Mat3 works on column vectors; OSG multiplies row vectors (v * M).
// The same rotation in OSG is therefore the transpose.
osg::Matrixd toOsg(const Mat3& m);

// The marker colour of each kind: sut yellow, facility red, aircraft
// orange, marine cyan, ship blue (opaque).
osg::Vec4 kindColour(const std::string& kind);

// True for "sut" and "aircraft" (positions come in state messages).
bool isMovingKind(const std::string& kind);

// Everything the viewer holds for one object.
struct ObjectNode {
    SceneObject info;                                // the last scene entry
    osg::ref_ptr<osgEarth::GeoTransform> place;
    osg::ref_ptr<osg::MatrixTransform> attitude, scaler, offsets, handle;
    osg::ref_ptr<osgEarth::LabelNode> label;
    Smoother smoother;                               // moving kinds only
    Pose pose;                                       // what is drawn now
    bool placed = false;                             // has a position to draw
    bool markerOnly = false;                         // the model was missing
    double scale = 1.0;                              // the scaler's current factor
    double handleInner = kHandleInner;               // handle radii, metres before scaling
    double handleOuter = kHandleInner * kHandleWidthRatio;
};

// What a click hit: the object's id (empty: nothing), and whether it was
// the rotate handle rather than the object itself.
struct Pick {
    std::string id;
    bool handle = false;
};

// Casts a ray through window pixel (x, y) (origin bottom-left, as OSG's
// viewport) into root's subtree with the camera's current matrices, and
// returns the nearest node carrying "fc3d_rotate" or "fc3d_id" on its
// path. root must sit under the scene root with no transforms above it.
Pick pickAt(const osg::Camera* camera, osg::Node* root, double x, double y);

// The window pixel (origin bottom-left) where world lies. False when it is
// behind the camera.
bool projectToWindow(const osg::Camera* camera, const osg::Vec3d& world, double& x, double& y);

class ObjectSet {
public:
    // Adds its two groups (objects, labels) under mapNode.
    explicit ObjectSet(osgEarth::MapNode* mapNode);

    // Creates, updates and removes objects to match scene.objects. A
    // changed kind rebuilds the object; a changed model reloads it; ground
    // objects are placed at once.
    void applyScene(const SceneMsg& scene);

    // Feeds each moving pose to its object's smoother, timed now_s. Ids
    // that aren't moving objects in the current scene are ignored.
    void applyState(const StateMsg& state, double now_s);

    // Once per frame: moves the moving objects to their smoothed pose at
    // draw_t, and rescales every object for the camera's distance.
    void update(double draw_t, const osg::Camera* camera);

    void setLabelsVisible(bool on);
    void setHandlesVisible(bool on);

    const ObjectNode* find(const std::string& id) const;
    const std::map<std::string, ObjectNode>& all() const { return objects_; }
    osg::Group* pickRoot() { return objectsRoot_.get(); }
    osgEarth::MapNode* mapNode() const { return mapNode_; }

    // The object's local East-North-Up -> world matrix. False when the id
    // is unknown or the object has no position yet.
    bool frame(const std::string& id, osg::Matrixd& out) const;

    // The world position of the centre of the object's drawn shape.
    bool worldCenter(const std::string& id, osg::Vec3d& out) const;

private:
    ObjectNode createNode(const SceneObject& info);
    void setModel(ObjectNode& node, const SceneObject& info);
    void placeGround(ObjectNode& node);
    void removeNode(ObjectNode& node);
    osg::ref_ptr<osg::Node> loadModel(const std::optional<ModelRef>& ref, const std::string& kind, bool& marker);

    osgEarth::MapNode* mapNode_;
    const osgEarth::SpatialReference* geoSrs_;
    osg::ref_ptr<osg::Group> objectsRoot_, labelsRoot_;
    std::map<std::string, ObjectNode> objects_;
    std::map<std::string, osg::ref_ptr<osg::Node>> modelCache_;  // by file path
    std::set<std::string> warnedModels_;                         // one warning per missing file
    bool handlesVisible_ = false;
};

}  // namespace fc3d
```

`viewer3d/src/objects.cpp`:

```cpp
// See objects.h.
#include "objects.h"

#include <algorithm>
#include <cmath>

#include <osg/BlendFunc>
#include <osg/Depth>
#include <osg/Geode>
#include <osg/Geometry>
#include <osg/ShapeDrawable>
#include <osg/ValueObject>
#include <osgDB/ReadFile>
#include <osgEarth/Registry>
#include <osgEarth/ShaderGenerator>
#include <osgUtil/IntersectionVisitor>
#include <osgUtil/LineSegmentIntersector>
#include <spdlog/spdlog.h>

namespace fc3d {

osg::Matrixd toOsg(const Mat3& m) {
    return osg::Matrixd(m.m[0][0], m.m[1][0], m.m[2][0], 0.0,
                        m.m[0][1], m.m[1][1], m.m[2][1], 0.0,
                        m.m[0][2], m.m[1][2], m.m[2][2], 0.0,
                        0.0, 0.0, 0.0, 1.0);
}

osg::Vec4 kindColour(const std::string& kind) {
    if (kind == "sut") return {1.0f, 0.9f, 0.2f, 1.0f};
    if (kind == "facility") return {0.9f, 0.25f, 0.25f, 1.0f};
    if (kind == "aircraft") return {1.0f, 0.55f, 0.1f, 1.0f};
    if (kind == "marine") return {0.2f, 0.8f, 0.9f, 1.0f};
    return {0.25f, 0.45f, 1.0f, 1.0f};  // ship
}

bool isMovingKind(const std::string& kind) { return kind == "sut" || kind == "aircraft"; }

namespace {

// The name label's look: white 14 px text with a black halo, centred
// 24 px above the object's position, never hidden by decluttering.
osgEarth::Style labelStyle() {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->size() = 14.0f;
    text->fill().mutable_value().color() = osgEarth::Color::White;
    text->halo().mutable_value().color() = osgEarth::Color::Black;
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_BOTTOM;
    text->pixelOffset() = osg::Vec2s(0, 24);
    text->declutter() = false;
    return style;
}

// A sphere of 8 m radius in the kind's colour, drawn when a model is
// missing. The scaler keeps it visible from any distance.
osg::ref_ptr<osg::Node> makeMarker(const std::string& kind) {
    osg::ref_ptr<osg::ShapeDrawable> sphere = new osg::ShapeDrawable(new osg::Sphere(osg::Vec3(), 8.0f));
    sphere->setColor(kindColour(kind));
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(sphere.get());
    osgEarth::Registry::shaderGenerator().run(geode.get());
    return geode;
}

// The rotate handle: a flat translucent white ring from inner to outer
// metres (48 segments, one triangle strip) in the East-North plane,
// tagged "fc3d_rotate" = id so picking can tell it from the object.
osg::ref_ptr<osg::Geode> makeHandle(const std::string& id, double inner, double outer) {
    const int segments = 48;
    osg::ref_ptr<osg::Vec3Array> vertices = new osg::Vec3Array();
    for (int i = 0; i <= segments; ++i) {
        double a = 2.0 * kPi * i / segments;
        vertices->push_back(osg::Vec3(inner * std::cos(a), inner * std::sin(a), 0.0f));
        vertices->push_back(osg::Vec3(outer * std::cos(a), outer * std::sin(a), 0.0f));
    }
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array(1);
    (*colours)[0] = osg::Vec4(1.0f, 1.0f, 1.0f, 0.55f);
    osg::ref_ptr<osg::Geometry> ring = new osg::Geometry();
    ring->setUseVertexBufferObjects(true);
    ring->setVertexArray(vertices.get());
    ring->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    ring->addPrimitiveSet(new osg::DrawArrays(GL_TRIANGLE_STRIP, 0, vertices->size()));
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(ring.get());
    osg::StateSet* ss = geode->getOrCreateStateSet();
    ss->setMode(GL_BLEND, osg::StateAttribute::ON);
    ss->setMode(GL_CULL_FACE, osg::StateAttribute::OFF);
    ss->setAttributeAndModes(new osg::Depth(osg::Depth::LEQUAL, 0.0, 1.0, false));
    ss->setRenderingHint(osg::StateSet::TRANSPARENT_BIN);
    geode->setUserValue("fc3d_rotate", id);
    osgEarth::Registry::shaderGenerator().run(geode.get());
    return geode;
}

}  // namespace

Pick pickAt(const osg::Camera* camera, osg::Node* root, double x, double y) {
    osg::ref_ptr<osgUtil::LineSegmentIntersector> picker =
        new osgUtil::LineSegmentIntersector(osgUtil::Intersector::WINDOW, x, y);
    osgUtil::IntersectionVisitor visitor(picker.get());
    visitor.pushWindowMatrix(const_cast<osg::Viewport*>(camera->getViewport()));
    visitor.pushProjectionMatrix(new osg::RefMatrix(camera->getProjectionMatrix()));
    visitor.pushViewMatrix(new osg::RefMatrix(camera->getViewMatrix()));
    visitor.pushModelMatrix(new osg::RefMatrix());
    root->accept(visitor);
    // Intersections are sorted nearest first. Walk each hit's path from the
    // leaf up to the first tagged node.
    for (const auto& hit : picker->getIntersections()) {
        for (auto it = hit.nodePath.rbegin(); it != hit.nodePath.rend(); ++it) {
            std::string id;
            if ((*it)->getUserValue("fc3d_rotate", id)) return {id, true};
            if ((*it)->getUserValue("fc3d_id", id)) return {id, false};
        }
    }
    return {};
}

bool projectToWindow(const osg::Camera* camera, const osg::Vec3d& world, double& x, double& y) {
    osg::Vec3d eyeSpace = world * camera->getViewMatrix();
    if (eyeSpace.z() >= 0.0) return false;  // OSG eye space looks down -z
    osg::Matrixd toWindow =
        camera->getViewMatrix() * camera->getProjectionMatrix() * camera->getViewport()->computeWindowMatrix();
    osg::Vec3d window = world * toWindow;
    x = window.x();
    y = window.y();
    return true;
}

ObjectSet::ObjectSet(osgEarth::MapNode* mapNode)
    : mapNode_(mapNode), geoSrs_(mapNode->getMapSRS()->getGeographicSRS()) {
    objectsRoot_ = new osg::Group();
    objectsRoot_->setName("fc3d-objects");
    labelsRoot_ = new osg::Group();
    labelsRoot_->setName("fc3d-labels");
    mapNode_->addChild(objectsRoot_.get());
    mapNode_->addChild(labelsRoot_.get());
}

osg::ref_ptr<osg::Node> ObjectSet::loadModel(const std::optional<ModelRef>& ref, const std::string& kind,
                                             bool& marker) {
    marker = false;
    if (ref && !ref->path.empty()) {
        auto cached = modelCache_.find(ref->path);
        if (cached != modelCache_.end()) return cached->second;
        osg::ref_ptr<osg::Node> node = osgDB::readRefNodeFile(ref->path);
        if (node) {
            // Turns the model's fixed-function state (textures, materials)
            // into osgEarth shaders so it draws and is lit like the terrain.
            osgEarth::Registry::shaderGenerator().run(node.get());
            modelCache_[ref->path] = node;
            spdlog::info("model loaded: {}", ref->path);
            return node;
        }
        if (warnedModels_.insert(ref->path).second) {
            spdlog::warn("model missing or unreadable: {} - drawing a marker", ref->path);
        }
    }
    marker = true;
    return makeMarker(kind);
}

void ObjectSet::setModel(ObjectNode& node, const SceneObject& info) {
    node.offsets->removeChildren(0, node.offsets->getNumChildren());
    bool marker = false;
    node.offsets->addChild(loadModel(info.model, info.kind, marker).get());
    node.markerOnly = marker;
    osg::Matrixd offsets;  // identity for markers
    if (info.model && !marker) {
        const ModelRef& m = *info.model;
        offsets = toOsg(modelOffsets(m.heading_deg, m.pitch_deg, m.roll_deg)) *
                  osg::Matrixd::translate(m.x_m, m.y_m, m.z_m);
    }
    node.offsets->setMatrix(offsets);

    // The rotate handle rings the model just outside its bounding radius.
    node.handle->removeChildren(0, node.handle->getNumChildren());
    if (info.editable) {
        const osg::BoundingSphere& bound = node.offsets->getBound();
        double radius = bound.valid() ? bound.radius() : 0.0;
        node.handleInner = std::max(kHandleInner, 1.3 * radius);
        node.handleOuter = node.handleInner * kHandleWidthRatio;
        node.handle->addChild(makeHandle(info.id, node.handleInner, node.handleOuter).get());
    }
}

ObjectNode ObjectSet::createNode(const SceneObject& info) {
    ObjectNode node;
    node.info = info;
    node.place = new osgEarth::GeoTransform();
    node.attitude = new osg::MatrixTransform();
    node.scaler = new osg::MatrixTransform();
    node.offsets = new osg::MatrixTransform();
    node.handle = new osg::MatrixTransform();
    node.place->addChild(node.attitude.get());
    node.attitude->addChild(node.scaler.get());
    node.scaler->addChild(node.offsets.get());
    node.attitude->setUserValue("fc3d_id", info.id);
    node.place->addChild(node.handle.get());
    node.handle->setNodeMask(handlesVisible_ ? ~0u : 0u);
    if (!isMovingKind(info.kind)) {
        // Relative altitude is measured from the terrain under the object.
        node.place->setTerrain(mapNode_->getTerrain());
    }
    setModel(node, info);

    node.label = new osgEarth::LabelNode(info.name, labelStyle());
    node.label->setMapNode(mapNode_);

    // Moving objects stay hidden until their first state sample.
    bool moving = isMovingKind(info.kind);
    node.place->setNodeMask(moving ? 0u : ~0u);
    node.label->setNodeMask(moving ? 0u : ~0u);
    objectsRoot_->addChild(node.place.get());
    labelsRoot_->addChild(node.label.get());
    return node;
}

void ObjectSet::placeGround(ObjectNode& node) {
    const SceneObject& info = node.info;
    osgEarth::GeoPoint point(geoSrs_, *info.lon, *info.lat, info.mast_height_m, osgEarth::ALTMODE_RELATIVE);
    node.place->setPosition(point);
    node.attitude->setMatrix(toOsg(bodyToEnu(info.facing_deg, 0.0, 0.0)));
    node.label->setPosition(point);
    node.pose = Pose{*info.lat, *info.lon, info.mast_height_m, info.facing_deg, 0.0, 0.0};
    node.placed = true;
}

void ObjectSet::removeNode(ObjectNode& node) {
    objectsRoot_->removeChild(node.place.get());
    labelsRoot_->removeChild(node.label.get());
}

void ObjectSet::applyScene(const SceneMsg& scene) {
    std::set<std::string> seen;
    for (const SceneObject& info : scene.objects) {
        seen.insert(info.id);
        auto it = objects_.find(info.id);
        if (it != objects_.end() && it->second.info.kind != info.kind) {
            removeNode(it->second);
            objects_.erase(it);
            it = objects_.end();
        }
        if (it == objects_.end()) {
            it = objects_.emplace(info.id, createNode(info)).first;
        } else if (!sameModel(it->second.info.model, info.model)) {
            setModel(it->second, info);
        }
        ObjectNode& node = it->second;
        if (node.info.name != info.name) node.label->setText(info.name);
        node.info = info;
        if (!isMovingKind(info.kind)) placeGround(node);
    }
    for (auto it = objects_.begin(); it != objects_.end();) {
        if (seen.count(it->first) == 0) {
            removeNode(it->second);
            it = objects_.erase(it);
        } else {
            ++it;
        }
    }
}

void ObjectSet::applyState(const StateMsg& state, double now_s) {
    for (const MovingPose& m : state.moving) {
        auto it = objects_.find(m.id);
        if (it == objects_.end() || !isMovingKind(it->second.info.kind)) continue;
        it->second.smoother.push(now_s, Pose{m.lat, m.lon, m.alt_m, m.heading_deg, m.pitch_deg, m.roll_deg});
    }
}

void ObjectSet::update(double draw_t, const osg::Camera* camera) {
    // Metres one pixel covers per metre of distance from the eye.
    double fovy = 30.0, aspect = 1.0, znear = 1.0, zfar = 1.0;
    camera->getProjectionMatrixAsPerspective(fovy, aspect, znear, zfar);
    double height = camera->getViewport() ? camera->getViewport()->height() : 1080.0;
    double metresPerPixelPerMetre = 2.0 * std::tan(osg::DegreesToRadians(fovy) / 2.0) / std::max(1.0, height);
    osg::Vec3d eye = osg::Vec3d() * camera->getInverseViewMatrix();

    for (auto& entry : objects_) {
        ObjectNode& node = entry.second;
        if (isMovingKind(node.info.kind)) {
            std::optional<Pose> pose = node.smoother.at(draw_t);
            if (!pose) continue;
            node.pose = *pose;
            osgEarth::GeoPoint point(geoSrs_, pose->lon, pose->lat, pose->alt_m, osgEarth::ALTMODE_ABSOLUTE);
            node.place->setPosition(point);
            node.attitude->setMatrix(toOsg(bodyToEnu(pose->heading_deg, pose->pitch_deg, pose->roll_deg)));
            node.label->setPosition(point);
            if (!node.placed) {
                node.placed = true;
                node.place->setNodeMask(~0u);
                node.label->setNodeMask(~0u);
            }
        }
        if (!node.placed) continue;
        double distance = (node.place->getMatrix().getTrans() - eye).length();
        double scale = std::clamp(kMinPixelsPerMetre * distance * metresPerPixelPerMetre, 1.0, kMaxScale);
        node.scale = scale;
        node.scaler->setMatrix(osg::Matrixd::scale(scale, scale, scale));
        // The handle lies on the ground: mast_height_m below the place.
        node.handle->setMatrix(osg::Matrixd::scale(scale, scale, scale) *
                               osg::Matrixd::translate(0.0, 0.0, -node.info.mast_height_m));
    }
}

void ObjectSet::setLabelsVisible(bool on) { labelsRoot_->setNodeMask(on ? ~0u : 0u); }

void ObjectSet::setHandlesVisible(bool on) {
    handlesVisible_ = on;
    for (auto& entry : objects_) entry.second.handle->setNodeMask(on ? ~0u : 0u);
}

const ObjectNode* ObjectSet::find(const std::string& id) const {
    auto it = objects_.find(id);
    return it == objects_.end() ? nullptr : &it->second;
}

bool ObjectSet::frame(const std::string& id, osg::Matrixd& out) const {
    const ObjectNode* node = find(id);
    if (!node || !node->placed) return false;
    out = node->place->getMatrix();
    return true;
}

bool ObjectSet::worldCenter(const std::string& id, osg::Vec3d& out) const {
    const ObjectNode* node = find(id);
    if (!node || !node->placed) return false;
    // attitude's bound is in place's local frame (a Transform's bound
    // includes its own matrix).
    const osg::BoundingSphere& bound = node->attitude->getBound();
    osg::Vec3d local = bound.valid() ? osg::Vec3d(bound.center()) : osg::Vec3d();
    out = local * node->place->getMatrix();
    return true;
}

}  // namespace fc3d
```

- [ ] **Step 3: Write the camera unit**

`viewer3d/src/camera.h`:

```cpp
// The camera: osgEarth's EarthManipulator (mouse orbit, pan and zoom), plus
// the three modes FlightCore can ask for (camera message) and the
// camera_pose reports FlightCore saves so the view can be restored.
#pragma once
#include <string>

#include <osgEarth/EarthManipulator>
#include <osgEarth/MapNode>

#include "messages.h"
#include "objects.h"

namespace fc3d {

class CameraControl {
public:
    CameraControl(osgEarth::Util::EarthManipulator* manipulator, osgEarth::MapNode* mapNode);

    // follow_sut: tethers the camera to the SUT (3 km back, 20 degrees
    //   down); panning breaks the tether (EarthManipulator's default).
    // look_at: flies to the object id, 5 km back, 30 degrees down.
    // pose: jumps to the given focal point, heading, pitch and range.
    // Unknown or unplaced objects are logged and ignored.
    void apply(const CameraMsg& msg, const ObjectSet& objects);

    // A camera_pose line for the current viewpoint, rounded (lat/lon to
    // 1e-5 degrees, altitude and range to 1 m, angles to 0.1 degree).
    std::string poseLine() const;

    // poseLine() when at least 2 s have passed since the last report and
    // the rounded pose differs from it; otherwise "".
    std::string poseLineIfMoved(double now_s);

private:
    osgEarth::Util::EarthManipulator* manipulator_;
    osgEarth::MapNode* mapNode_;
    double lastSent_ = -1.0e9;
    std::string lastLine_;
};

}  // namespace fc3d
```

`viewer3d/src/camera.cpp`:

```cpp
// See camera.h.
#include "camera.h"

#include <cmath>

#include <osgEarth/Viewpoint>
#include <spdlog/spdlog.h>

namespace fc3d {

namespace {

// value rounded to the nearest multiple of step.
double roundTo(double value, double step) { return std::round(value / step) * step; }

}  // namespace

CameraControl::CameraControl(osgEarth::Util::EarthManipulator* manipulator, osgEarth::MapNode* mapNode)
    : manipulator_(manipulator), mapNode_(mapNode) {}

void CameraControl::apply(const CameraMsg& msg, const ObjectSet& objects) {
    using osgEarth::Angle;
    using osgEarth::Distance;
    using osgEarth::Units;
    osgEarth::Viewpoint vp;
    if (msg.mode == "follow_sut") {
        const ObjectNode* sut = objects.find("sut");
        if (!sut || !sut->placed) {
            spdlog::warn("camera follow_sut: no SUT position yet");
            return;
        }
        vp.setNode(sut->attitude.get());
        vp.range() = Distance(3000.0, Units::METERS);
        vp.pitch() = Angle(-20.0, Units::DEGREES);
        manipulator_->setViewpoint(vp, 1.0);
    } else if (msg.mode == "look_at") {
        const ObjectNode* node = objects.find(msg.id);
        if (!node || !node->placed) {
            spdlog::warn("camera look_at: object '{}' not drawn", msg.id);
            return;
        }
        osgEarth::GeoPoint focal;
        focal.fromWorld(mapNode_->getMapSRS(), node->place->getMatrix().getTrans());
        vp.focalPoint() = focal;
        vp.range() = Distance(5000.0, Units::METERS);
        vp.pitch() = Angle(-30.0, Units::DEGREES);
        manipulator_->setViewpoint(vp, 1.0);
    } else {  // pose
        vp.focalPoint() = osgEarth::GeoPoint(mapNode_->getMapSRS()->getGeographicSRS(), msg.lon, msg.lat,
                                             msg.alt_m, osgEarth::ALTMODE_ABSOLUTE);
        vp.heading() = Angle(msg.heading_deg, Units::DEGREES);
        vp.pitch() = Angle(msg.pitch_deg, Units::DEGREES);
        vp.range() = Distance(msg.range_m, Units::METERS);
        manipulator_->setViewpoint(vp, 0.0);
    }
    spdlog::info("camera: {}", msg.mode);
}

std::string CameraControl::poseLine() const {
    osgEarth::Viewpoint vp = manipulator_->getViewpoint();
    osgEarth::GeoPoint focal = vp.focalPoint().get();
    // A tethered viewpoint may carry its focal point in the map SRS.
    focal = focal.transform(mapNode_->getMapSRS()->getGeographicSRS());
    return makeCameraPose(roundTo(focal.y(), 1e-5), roundTo(focal.x(), 1e-5), roundTo(focal.z(), 1.0),
                          roundTo(vp.heading()->as(osgEarth::Units::DEGREES), 0.1),
                          roundTo(vp.pitch()->as(osgEarth::Units::DEGREES), 0.1),
                          roundTo(vp.range()->as(osgEarth::Units::METERS), 1.0));
}

std::string CameraControl::poseLineIfMoved(double now_s) {
    if (now_s - lastSent_ < 2.0) return "";
    std::string line = poseLine();
    if (line == lastLine_) return "";
    lastLine_ = line;
    lastSent_ = now_s;
    return line;
}

}  // namespace fc3d
```

- [ ] **Step 4: Extend the App**

In `viewer3d/src/app.h`, replace the whole file with:

```cpp
// App owns the viewer's parts and its life cycle: the hidden window and GL
// context, the osgViewer, the osgEarth globe, the objects, the camera
// control and (from Tasks 5 and 6) the overlays and the edit handler.
// main() builds one App from the command line, then either runs the
// self-test or run(), the interactive loop connected to FlightCore.
#pragma once
#include <windows.h>

#include <functional>
#include <memory>
#include <string>

#include <osg/Group>
#include <osg/ref_ptr>
#include <osgEarth/EarthManipulator>
#include <osgEarth/MapNode>
#include <osgGA/GUIEventHandler>
#include <osgViewer/Viewer>

#include "messages.h"

namespace fc3d {

class ObjectSet;
class CameraControl;

// Seconds on a steady clock (the viewer's own time base for smoothing).
double nowSeconds();

// Every command-line value (see main.cpp for the flags).
struct Options {
    int port = 0;                 // --port: FlightCore's 127.0.0.1 port
    std::string token;            // --token: one-time token echoed in "ready"
    std::string logPath;          // --log
    std::string dataRoot;         // --data-root: the FlightCore folder
    std::string dtedDir;          // --dted-dir (default <data-root>/terrain_data/dted)
    std::string selftestPng;      // --selftest: run the self-test, write this PNG
    int selftestEmitters = 64;    // --emitters: emitters in the self-test's performance scene
    std::string loadModel;        // --load-model: only check that this model file loads
};

class App {
public:
    explicit App(const Options& options);
    ~App();

    // Sets the offline environment, creates the hidden window (1920x1080
    // for the self-test, 1280x720 otherwise) and its GL context, the viewer,
    // the globe with the default basemap
    // (<data-root>/fgcore/data/tile_cache), the objects, the camera control
    // and the F11/Esc forwarder. The self-test renders into an off-screen
    // framebuffer, so nothing ever appears on screen. False with error on
    // failure.
    bool init(std::string& error);

    // The interactive mode: connects to 127.0.0.1:port, sends ready with
    // the window handle, then loops: apply received messages, update and
    // draw a frame (or, while not visible, only keep the window's messages
    // flowing), report the camera pose every 2 s while it moves, log the
    // median frame time once a minute. Ends on quit, when the user closes
    // the standalone window (exit 0) or when FlightCore's side of the link
    // closes (exit 4); exit 3 if the link can't be opened.
    int run();

    // Applies one message from FlightCore (now_s times state samples).
    void apply(const Incoming& message, double now_s);

    // Moves and rescales everything for the frame drawn at
    // now_s - kRenderDelay.
    void updateScene(double now_s);

    // Where outgoing lines go: the link in run(), a list in the self-test.
    void setSender(std::function<void(const std::string&)> sender) { sender_ = std::move(sender); }
    void send(const std::string& line) {
        if (sender_) sender_(line);
    }

    osgViewer::Viewer& viewer() { return viewer_; }
    osgEarth::MapNode* mapNode() { return mapNode_.get(); }
    osgEarth::Util::EarthManipulator* manipulator() { return manipulator_.get(); }
    HWND hwnd() const { return hwnd_; }
    const Options& options() const { return options_; }
    const Layers& layers() const { return layers_; }
    ObjectSet& objects() { return *objects_; }
    CameraControl& cameraControl() { return *camera_; }
    osgGA::GUIEventHandler* keyForwarder() { return keys_.get(); }

private:
    // Points GDAL/PROJ at the data bundled next to fc3d.exe, turns every
    // osgEarth cache off and adds the bundled plugin folder to OSG's search
    // path. Must run before osgEarth::initialize().
    void configureOffline();

    // standalone: gives the window back its title bar and borders, takes
    // it out of any parent and shows it as a normal top-level window.
    void showStandalone();

    Options options_;
    HWND hwnd_ = nullptr;
    osgViewer::Viewer viewer_;
    osg::ref_ptr<osg::Group> root_;
    osg::ref_ptr<osgEarth::MapNode> mapNode_;
    osg::ref_ptr<osgEarth::Util::EarthManipulator> manipulator_;
    osg::ref_ptr<osgGA::GUIEventHandler> keys_;
    std::unique_ptr<ObjectSet> objects_;
    std::unique_ptr<CameraControl> camera_;
    std::function<void(const std::string&)> sender_;
    Layers layers_;
    bool visible_ = true;
};

// --load-model: reads the model file with OSG and returns 0 if it loaded
// (with a node count logged), 1 if not.
int loadModelCheck(const std::string& path);

}  // namespace fc3d
```

In `viewer3d/src/app.cpp`:

1. Add these includes after `#include "earth.h"`:

```cpp
#include <algorithm>
#include <chrono>
#include <vector>

#include "camera.h"
#include "link.h"
#include "objects.h"
#include "smoothing.h"
```

2. Add these definitions after `exeDir()`:

```cpp
double nowSeconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

namespace {

// Sends F11 and Esc key presses to FlightCore (it toggles and leaves full
// screen), unless an earlier handler already used the key (the edit
// handler uses Esc to cancel a drag).
class KeyForwarder : public osgGA::GUIEventHandler {
public:
    explicit KeyForwarder(App& app) : app_(app) {}
    bool handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter&) override {
        if (ea.getEventType() != osgGA::GUIEventAdapter::KEYDOWN || ea.getHandled()) return false;
        if (ea.getKey() == osgGA::GUIEventAdapter::KEY_F11) {
            app_.send(makeKey("F11"));
            return true;
        }
        if (ea.getKey() == osgGA::GUIEventAdapter::KEY_Escape) {
            app_.send(makeKey("Esc"));
            return true;
        }
        return false;
    }

private:
    App& app_;
};

}  // namespace

App::~App() = default;
```

3. In `App::init`, replace the block from `osg::ref_ptr<osgEarth::Util::EarthManipulator> manipulator = ...` through `manipulator->setViewpoint(home);` with:

```cpp
    manipulator_ = new osgEarth::Util::EarthManipulator();
    viewer_.setCameraManipulator(manipulator_.get());
    osgEarth::Viewpoint home;
    home.focalPoint() = osgEarth::GeoPoint(mapNode_->getMapSRS()->getGeographicSRS(), 76.5, 13.0, 0.0,
                                           osgEarth::ALTMODE_ABSOLUTE);
    home.heading() = osgEarth::Angle(0.0, osgEarth::Units::DEGREES);
    home.pitch() = osgEarth::Angle(-60.0, osgEarth::Units::DEGREES);
    home.range() = osgEarth::Distance(600000.0, osgEarth::Units::METERS);
    manipulator_->setHomeViewpoint(home);
    manipulator_->setViewpoint(home);

    objects_ = std::make_unique<ObjectSet>(mapNode_.get());
    camera_ = std::make_unique<CameraControl>(manipulator_.get(), mapNode_.get());
    keys_ = new KeyForwarder(*this);
    viewer_.addEventHandler(keys_.get());
```

4. Add these member functions before `loadModelCheck`:

```cpp
void App::showStandalone() {
    SetParent(hwnd_, nullptr);
    SetWindowLongPtrW(hwnd_, GWL_STYLE, WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS);
    SetWindowPos(hwnd_, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
    ShowWindow(hwnd_, SW_SHOWNORMAL);
    SetForegroundWindow(hwnd_);
    spdlog::info("standalone: showing the viewer's own window");
}

void App::apply(const Incoming& message, double now_s) {
    if (const auto* scene = std::get_if<SceneMsg>(&message)) {
        objects_->applyScene(*scene);
        setImagery(mapNode_.get(), scene->basemap, scene->layers.labels ? scene->labels_dir : "");
        layers_ = scene->layers;
        objects_->setLabelsVisible(layers_.labels);
        objects_->setHandlesVisible(layers_.edit);
    } else if (const auto* state = std::get_if<StateMsg>(&message)) {
        objects_->applyState(*state, now_s);
    } else if (const auto* camera = std::get_if<CameraMsg>(&message)) {
        camera_->apply(*camera, *objects_);
    } else if (const auto* visible = std::get_if<VisibleMsg>(&message)) {
        visible_ = visible->value;
        spdlog::info("visible: {}", visible_);
    } else if (std::holds_alternative<StandaloneMsg>(message)) {
        showStandalone();
    } else if (std::holds_alternative<QuitMsg>(message)) {
        spdlog::info("quit received");
        viewer_.setDone(true);
    }
}

void App::updateScene(double now_s) {
    objects_->update(now_s - kRenderDelay, viewer_.getCamera());
}

int App::run() {
    Link link;
    std::string error;
    if (!link.connect(options_.port, error)) {
        spdlog::error("cannot reach FlightCore on 127.0.0.1:{}: {}", options_.port, error);
        return 3;
    }
    setSender([&link](const std::string& line) { link.send(line); });
    send(makeReady(options_.token, reinterpret_cast<std::uintptr_t>(hwnd_), "1"));
    spdlog::info("ready sent");

    std::vector<double> frameMs;
    double lastStats = nowSeconds();
    bool linkOpen = true;
    while (!viewer_.done()) {
        std::vector<Incoming> inbox;
        linkOpen = link.drain(inbox);
        double now = nowSeconds();
        for (const Incoming& message : inbox) apply(message, now);
        if (!linkOpen) {
            spdlog::warn("FlightCore closed the link; exiting");
            break;
        }
        if (!visible_) {
            // Paused: keep the window responsive, draw nothing.
            MSG msg;
            while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            Sleep(50);
            continue;
        }
        double start = nowSeconds();
        updateScene(start);
        viewer_.frame();
        frameMs.push_back((nowSeconds() - start) * 1000.0);
        std::string pose = camera_->poseLineIfMoved(start);
        if (!pose.empty()) send(pose);
        if (start - lastStats >= 60.0 && !frameMs.empty()) {
            std::sort(frameMs.begin(), frameMs.end());
            spdlog::info("frame time: median {:.2f} ms over {} frames", frameMs[frameMs.size() / 2], frameMs.size());
            frameMs.clear();
            lastStats = start;
        }
    }
    if (linkOpen) send(camera_->poseLine());
    link.close();
    setSender(nullptr);
    return linkOpen ? 0 : 4;
}
```

The `Link::drain` contract from Task 2 still appends the messages that arrived before a close, and they are applied before the loop ends.

- [ ] **Step 5: Start the interactive mode from main**

In `viewer3d/src/main.cpp`, replace these two lines:

```cpp
    spdlog::error("interactive mode needs --port and --token (Task 4)");
    return 2;
```

with:

```cpp
    if (options.port <= 0 || options.token.empty()) {
        spdlog::error("interactive mode needs --port and --token");
        return 2;
    }
    return app.run();
```

In the header comment, change the exit codes line to `// Exit codes: 0 success, 1 self-test or model check failed, 2 bad command line, 3 start-up failed or FlightCore unreachable, 4 FlightCore closed the link.`

- [ ] **Step 6: Add the scene and pick checks to the self-test**

In `viewer3d/src/selftest.cpp`:

1. Add these includes after `#include "earth.h"`:

```cpp
#include <filesystem>

#include "messages.h"
#include "objects.h"
```

2. Delete the file's own `nowSeconds()` helper (the one in the anonymous namespace). `app.h` now provides `fc3d::nowSeconds()`.

3. Add these helpers at the end of the anonymous namespace, after `checkImage`:

```cpp
// The fixed self-test scene, as FlightCore would send it: the SUT, a
// facility at Nandi Hills with FlightCore's static ground-radar model and
// a 40 km range, and an aircraft with no model (a marker), all layers on,
// edit mode on.
std::string testSceneJson(const App& app) {
    namespace fs = std::filesystem;
    std::string root = fs::path(app.options().dataRoot).generic_string();
    std::string radar = root + "/fgcore/platform_models/assets/static_emitter_ground_radar.ac";
    return R"({"type":"scene","objects":[)"
           R"({"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,"mast_height_m":0,)"
           R"("facing_deg":0,"range_m":null,"model":null,"editable":false},)"
           R"({"id":"1","kind":"facility","name":"Nandi radar","lat":13.3702,"lon":77.6835,"alt_m":null,)"
           R"("mast_height_m":10,"facing_deg":45,"range_m":40000,"model":{"path":")" + radar +
           R"(","x_m":0,"y_m":0,"z_m":0,"heading_deg":0,"pitch_deg":0,"roll_deg":0},"editable":true},)"
           R"({"id":"2","kind":"aircraft","name":"Bandit","lat":null,"lon":null,"alt_m":null,"mast_height_m":0,)"
           R"("facing_deg":0,"range_m":30000,"model":null,"editable":false}],)"
           R"("routes":[],"basemap":")" + root + R"(/fgcore/data/tile_cache","labels_dir":null,)"
           R"("layers":{"beams":true,"access":true,"rings":"ring","trails":true,"routes":true,"labels":true,)"
           R"("edit":true},"trail_seconds":300})";
}

// One state for the test scene: the SUT 6 km south-east of the facility at
// 2,500 m heading north-east, the aircraft 4 km north of it at 3,000 m
// heading west.
std::string testStateJson(double t) {
    char line[512];
    std::snprintf(line, sizeof line,
                  R"({"type":"state","t":%.3f,"moving":[)"
                  R"({"id":"sut","lat":13.33,"lon":77.72,"alt_m":2500,"heading_deg":45,"pitch_deg":2,"roll_deg":10},)"
                  R"({"id":"2","lat":13.406,"lon":77.6835,"alt_m":3000,"heading_deg":270,"pitch_deg":0,"roll_deg":0}],)"
                  R"("beams":[],"access":[]})",
                  t);
    return line;
}

// Parses line with the real parser and applies it, failing the named check
// if the parser refuses it.
bool applyJson(App& app, const std::string& line, Report& report, const std::string& name) {
    std::string error;
    std::optional<Incoming> message = parseLine(line, error);
    if (!message) {
        report.add(false, name, "parse failed: " + error);
        return false;
    }
    app.apply(*message, nowSeconds());
    return true;
}

// Loads the test scene and two state samples 0.1 s apart, so the moving
// objects have a smoothed pose.
void loadTestScene(App& app, Report& report) {
    if (!applyJson(app, testSceneJson(app), report, "scene")) return;
    applyJson(app, testStateJson(0.0), report, "state");
    Sleep(100);
    applyJson(app, testStateJson(0.1), report, "state");
}

// The objects check: three objects, the facility's model really loaded
// (not the marker), and both moving objects placed.
void checkObjects(App& app, Report& report) {
    const ObjectNode* facility = app.objects().find("1");
    const ObjectNode* sut = app.objects().find("sut");
    const ObjectNode* aircraft = app.objects().find("2");
    bool passed = app.objects().all().size() == 3 && facility && !facility->markerOnly && sut && sut->placed &&
                  aircraft && aircraft->placed && aircraft->markerOnly;
    char detail[128];
    std::snprintf(detail, sizeof detail, "%zu objects, facility model %s, moving placed %s",
                  app.objects().all().size(), facility && !facility->markerOnly ? "loaded" : "MISSING",
                  sut && sut->placed && aircraft && aircraft->placed ? "yes" : "no");
    report.add(passed, "objects", detail);
}

// The pick check: a ray through the pixel where the facility's centre is
// drawn must find the facility's id.
void checkPick(App& app, Report& report) {
    osg::Vec3d centre;
    double x = 0, y = 0;
    bool projected = app.objects().worldCenter("1", centre) &&
                     projectToWindow(app.viewer().getCamera(), centre, x, y);
    Pick pick = projected ? pickAt(app.viewer().getCamera(), app.objects().pickRoot(), x, y) : Pick{};
    char detail[128];
    std::snprintf(detail, sizeof detail, "pixel (%.0f, %.0f) -> '%s'", x, y, pick.id.c_str());
    report.add(projected && pick.id == "1" && !pick.handle, "pick", detail);
}
```

4. Replace `runSelftest` with:

```cpp
int runSelftest(App& app) {
    Report report;
    osg::ref_ptr<osg::Image> image = new osg::Image();
    image->allocateImage(1920, 1080, 1, GL_RGBA, GL_UNSIGNED_BYTE);
    app.viewer().getCamera()->attach(osg::Camera::COLOR_BUFFER, image.get());
    std::vector<std::string> sent;
    app.setSender([&sent](const std::string& line) { sent.push_back(line); });

    // Terrain and imagery, from 60 km.
    lookAt(app, 13.2, 77.65, 60000.0, -35.0);
    renderFor(app, 20.0);
    checkTerrain(app, report);
    checkImage(image.get(), report);

    // The test scene, seen from 3 km above the facility.
    loadTestScene(app, report);
    lookAt(app, 13.3702, 77.6835, 3000.0, -60.0);
    double end = nowSeconds() + 5.0;
    while (nowSeconds() < end) {
        app.updateScene(nowSeconds());
        app.viewer().frame();
    }
    checkObjects(app, report);
    checkPick(app, report);

    // Frame time over 120 frames of the loaded scene, vsync off.
    std::vector<double> frames;
    for (int i = 0; i < 120; ++i) {
        double t0 = nowSeconds();
        app.updateScene(t0);
        app.viewer().frame();
        frames.push_back((nowSeconds() - t0) * 1000.0);
    }
    std::sort(frames.begin(), frames.end());
    double median = frames[frames.size() / 2];

    osgDB::writeImageFile(*image, app.options().selftestPng);
    for (const auto& line : report.lines) {
        std::printf("%s\n", line.c_str());
        spdlog::info("selftest: {}", line);
    }
    if (report.ok) {
        std::printf("SELFTEST_OK frame_ms=%.2f\n", median);
        spdlog::info("SELFTEST_OK frame_ms={:.2f}", median);
    } else {
        std::printf("SELFTEST_FAILED\n");
        spdlog::error("SELFTEST_FAILED");
    }
    std::fflush(stdout);
    app.setSender(nullptr);
    return report.ok ? 0 : 1;
}
```

Also add `#include <windows.h>` at the top of `selftest.cpp` (for `Sleep`).

- [ ] **Step 7: Build and run the self-test**

Build (PowerShell):

```powershell
$env:MSYSTEM="UCRT64"; $env:CHERE_INVOKING="1"
C:\msys64\usr\bin\bash.exe -lc "cd '<worktree>/viewer3d' && ./build.sh"
```

Expected: `100% tests passed`, then `BUILD_FC3D_OK`.

Then run the self-test exactly as in Task 1, Step 12 (clean PATH).

Expected:
- `OK    terrain ...` and `OK    imagery ...`;
- `OK    objects  3 objects, facility model loaded, moving placed yes`;
- `OK    pick  pixel (...) -> '1'`;
- `SELFTEST_OK frame_ms=...`;
- exit `0`.

Open the PNG with the Read tool. The last frame looks down on Nandi Hills: the red-roofed ground-radar model, an orange marker sphere and the yellow SUT marker, each with its name label.
- If the `pick` check fails, log the projected pixel and every intersection's node names, and fix the cause; don't loosen the check. Typical causes are a viewport that isn't set, or a missing user value.
- If labels are missing, check the `LabelNode`/`TextSymbol` names against `C:/msys64/ucrt64/include/osgEarth/LabelNode` and `TextSymbol`.

- [ ] **Step 8: Check the interactive mode starts and ends cleanly**

`tests/fake_fc3d.py` does not exist yet (Task 7), so check by hand with a one-off Python listener in the scratchpad. It must not be committed.

```python
# listen_once.py - accepts fc3d's connection, prints its ready line, sends quit.
import socket, subprocess, sys
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
port = srv.getsockname()[1]
proc = subprocess.Popen([sys.argv[1], "--port", str(port), "--token", "abc", "--data-root", sys.argv[2],
                         "--log", sys.argv[3]])
srv.settimeout(15); conn, _ = srv.accept(); conn.settimeout(15)
print(conn.makefile().readline().strip())
conn.sendall(b'{"type":"quit"}\n')
print("exit", proc.wait(timeout=10))
```

Run `python <scratchpad>/listen_once.py "<worktree>\viewer3d\bin\fc3d.exe" "<worktree>" "%TEMP%\fc3d_run.log"`.

Expected:
- a `{"hwnd":...,"token":"abc","type":"ready","version":"1"}` line;
- a `camera_pose` line may follow;
- `exit 0`.

- [ ] **Step 9: Commit**

```bash
git add viewer3d/CMakeLists.txt viewer3d/src/objects.h viewer3d/src/objects.cpp viewer3d/src/camera.h viewer3d/src/camera.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.cpp viewer3d/src/main.cpp
git commit -m "feat(view3d): objects with models, labels and attitude, camera modes, interactive link loop

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Overlays: beams, access lines, rings and domes, trails, routes (C++)

**Files:**
- Create: `viewer3d/src/overlays.h`, `viewer3d/src/overlays.cpp`.
- Modify:
  - `viewer3d/CMakeLists.txt`;
  - `viewer3d/src/app.h`, `viewer3d/src/app.cpp`;
  - `viewer3d/src/selftest.cpp`.

**Interfaces:**
- Consumes:
  - **Task 3:**
    - `coneMesh`, `sectorMesh`, `Mesh`;
    - `rotX`, `rotZ`;
    - `Pose`, `kRenderDelay`.
  - **Task 4:**
    - `ObjectSet` (`frame`, `find`, `all`), `ObjectNode`;
    - `toOsg`, `kindColour`, `isMovingKind`;
    - the `App` structure.
- Produces:
  - **`class Overlays`**, with:
    - `applyScene`, `applyState`, `update(draw_t)`;
    - the counters `beamCount()`, `accessCount()`, `ringCount()`, `routeCount()` and `trailPoints(id)`.
  - **`osg::ref_ptr<osg::Geode> meshGeode(const Mesh&, const osg::Vec4&)`**: a translucent mesh node. Task 6's ghost uses it.
  - **`App::overlays()`**.

How it draws:
- Every overlay sits under its own named group under the MapNode (`fc3d-beams`, `fc3d-access`, `fc3d-rings`, `fc3d-trails`, `fc3d-routes`). A layer toggle sets its group's node mask.
- Translucent shapes:
  - blend on, depth writes off, no face culling, lighting off;
  - in the transparent bin, so they draw after the solid ones.
- Lines are plain `osg::Geometry`, using vertex buffer objects, with `osg::LineWidth(2)`. Their vertices are kept relative to an anchor point (a `MatrixTransform` translation), so 32-bit floats stay precise far from the Earth's centre.
- `osgEarth::Registry::shaderGenerator().run()` is applied once to every node built, so it draws under osgEarth's shaders.

- [ ] **Step 1: Add the unit to the CMake project**

In `viewer3d/CMakeLists.txt`, add `src/overlays.cpp` to the `fc3d` target's list, after `src/camera.cpp`.

- [ ] **Step 2: Write the overlays unit**

`viewer3d/src/overlays.h`:

```cpp
// Everything drawn on top of the terrain and the objects:
//   beams   - each radar/sensor volume from state.beams: a translucent
//             cone or az/el sector from its owner's position, turned to
//             the beam's azimuth/elevation (FlightCore computes them every
//             tick, plan ruling 1). Meshes are cached by shape and size;
//             only their matrices change per frame.
//   access  - a line from each emitter to its target, green when
//             detected, red when not, labelled "Pd 0.87".
//   rings   - "ring": a circle of range_m draped on the terrain around a
//             ground object, or a level circle at an aircraft's altitude;
//             "dome": a translucent hemisphere of range_m.
//   trails  - the last trail_seconds of each moving object's drawn path;
//             points are only appended (old ones are skipped by moving the
//             draw's first index), never rebuilt.
//   routes  - the SUT's and aircraft's routes as 3D lines with a point at
//             each waypoint.
// Rings, domes and routes are rebuilt only when the scene changes them.
#pragma once
#include <deque>
#include <map>
#include <string>
#include <vector>

#include <osg/Geode>
#include <osg/Geometry>
#include <osg/Group>
#include <osg/MatrixTransform>
#include <osgEarth/CircleNode>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>

#include "geometry.h"
#include "messages.h"
#include "objects.h"

namespace fc3d {

constexpr float kBeamAlpha = 0.28f;       // a beam's fill opacity
constexpr float kFaintBeamAlpha = 0.12f;  // a scan's whole coverage, drawn lighter
constexpr float kDomeAlpha = 0.12f;       // range domes
constexpr double kTrailStepM = 20.0;      // trail points at least this far apart...
constexpr double kTrailStepS = 1.0;       // ...or this long apart

// A Mesh as a translucent node of one colour (alpha in colour.a()):
// blend on, depth writes off, both faces, unlit, transparent bin.
osg::ref_ptr<osg::Geode> meshGeode(const Mesh& mesh, const osg::Vec4& colour);

class Overlays {
public:
    // Adds the five overlay groups under mapNode. objects must outlive this.
    Overlays(osgEarth::MapNode* mapNode, const ObjectSet& objects);

    // Layer visibility, trail length, rings/domes and routes (rebuilt only
    // when their content changed), and forgetting trails of objects that
    // left the scene. Call after ObjectSet::applyScene.
    void applyScene(const SceneMsg& scene);

    // Replaces the beam list and the access list with this tick's.
    void applyState(const StateMsg& state);

    // Once per frame, after ObjectSet::update: moves beams, aircraft rings
    // and domes with their owners, redraws the access lines from the
    // owners' drawn positions, and extends the trails.
    void update(double draw_t);

    size_t beamCount() const { return beams_.size(); }
    size_t accessCount() const { return access_.size(); }
    size_t ringCount() const { return draped_.size() + following_.size(); }
    size_t routeCount() const { return routesRoot_->getNumChildren(); }
    size_t trailPoints(const std::string& id) const;

private:
    // One drawn beam: its owner, its rotation in the owner's East-North-Up
    // frame, and its transform (rotation * owner frame, set per frame).
    struct BeamDraw {
        std::string owner;
        osg::Matrixd rotation;
        osg::ref_ptr<osg::MatrixTransform> transform;
    };
    // A shape that moves with its owner (aircraft ring, any dome).
    struct Follower {
        std::string owner;
        osg::ref_ptr<osg::MatrixTransform> transform;
    };
    // One moving object's trail. vertices[first..] are drawn; times holds
    // the time of each drawn vertex, oldest first.
    struct Trail {
        osg::ref_ptr<osg::MatrixTransform> anchor;
        osg::ref_ptr<osg::Geometry> geometry;
        osg::ref_ptr<osg::Vec3Array> vertices;
        osg::ref_ptr<osg::DrawArrays> draw;
        std::deque<double> times;
        unsigned first = 0;
        osg::Vec3d anchorWorld, last;
        double lastTime = -1.0e9;
    };

    // The cached node for a beam's shape and size, and the rotation that
    // turns it from "pointing north, level" to the beam's direction.
    osg::ref_ptr<osg::Geode> meshFor(const Beam& beam, osg::Matrixd& rotation);
    void rebuildRings(const SceneMsg& scene);
    void rebuildRoutes(const SceneMsg& scene);
    void updateAccess();
    void updateTrails(double draw_t);
    Trail& trailFor(const std::string& id, const osg::Vec4& colour);

    osgEarth::MapNode* mapNode_;
    const osgEarth::SpatialReference* geoSrs_;
    const ObjectSet& objects_;
    osg::ref_ptr<osg::Group> beamsRoot_, accessRoot_, ringsRoot_, trailsRoot_, routesRoot_;
    std::map<std::string, osg::ref_ptr<osg::Geode>> meshCache_;
    std::vector<BeamDraw> beams_;
    std::vector<Access> access_;
    osg::ref_ptr<osg::MatrixTransform> accessAnchor_;
    osg::ref_ptr<osg::Geometry> accessLines_;
    std::vector<osg::ref_ptr<osgEarth::LabelNode>> accessLabels_;
    std::vector<std::string> accessLabelText_;
    std::vector<osg::ref_ptr<osgEarth::CircleNode>> draped_;
    std::vector<Follower> following_;
    std::map<std::string, Trail> trails_;
    std::string ringsKey_, routesKey_;
    double trailSeconds_ = 300.0;
};

}  // namespace fc3d
```

`viewer3d/src/overlays.cpp`:

```cpp
// See overlays.h.
#include "overlays.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <set>

#include <osg/Depth>
#include <osg/LineWidth>
#include <osg/Point>
#include <osgEarth/GLUtils>
#include <osgEarth/Registry>
#include <osgEarth/ShaderGenerator>
#include <osgEarth/Style>
#include <spdlog/spdlog.h>

namespace fc3d {

namespace {

// value rounded to the nearest multiple of step.
double roundTo(double value, double step) { return std::round(value / step) * step; }

// The translucent drawing state described in overlays.h.
void makeTranslucent(osg::StateSet* ss) {
    ss->setMode(GL_BLEND, osg::StateAttribute::ON);
    ss->setMode(GL_CULL_FACE, osg::StateAttribute::OFF);
    ss->setAttributeAndModes(new osg::Depth(osg::Depth::LEQUAL, 0.0, 1.0, false));
    ss->setRenderingHint(osg::StateSet::TRANSPARENT_BIN);
    osgEarth::GLUtils::setLighting(ss, osg::StateAttribute::OFF);
}

// An empty, growable line geometry: one colour for all of it, or (when
// perVertex) a colour per vertex. Its vertex array and DrawArrays are
// filled by the caller.
osg::ref_ptr<osg::Geometry> makeLines(GLenum mode, bool perVertex, const osg::Vec4& colour) {
    osg::ref_ptr<osg::Geometry> geometry = new osg::Geometry();
    geometry->setUseVertexBufferObjects(true);
    geometry->setDataVariance(osg::Object::DYNAMIC);
    geometry->setVertexArray(new osg::Vec3Array());
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array();
    if (perVertex) {
        geometry->setColorArray(colours.get(), osg::Array::BIND_PER_VERTEX);
    } else {
        colours->push_back(colour);
        geometry->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    }
    geometry->addPrimitiveSet(new osg::DrawArrays(mode, 0, 0));
    return geometry;
}

// Line drawing state: 2 px wide, unlit.
void lineState(osg::StateSet* ss) {
    ss->setAttributeAndModes(new osg::LineWidth(2.0f));
    osgEarth::GLUtils::setLighting(ss, osg::StateAttribute::OFF);
}

// world for a geographic point at an absolute altitude.
osg::Vec3d worldOf(const osgEarth::SpatialReference* geoSrs, double lat, double lon, double alt_m) {
    osg::Vec3d world;
    osgEarth::GeoPoint(geoSrs, lon, lat, alt_m, osgEarth::ALTMODE_ABSOLUTE).toWorld(world);
    return world;
}

// The access label look: 12 px white text with a black halo, centred.
osgEarth::Style accessLabelStyle() {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->size() = 12.0f;
    text->fill().mutable_value().color() = osgEarth::Color::White;
    text->halo().mutable_value().color() = osgEarth::Color::Black;
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_CENTER;
    text->declutter() = false;
    return style;
}

}  // namespace

osg::ref_ptr<osg::Geode> meshGeode(const Mesh& mesh, const osg::Vec4& colour) {
    osg::ref_ptr<osg::Vec3Array> vertices = new osg::Vec3Array();
    vertices->reserve(mesh.vertices.size());
    for (const Vec3& v : mesh.vertices) vertices->push_back(osg::Vec3(v.x, v.y, v.z));
    osg::ref_ptr<osg::DrawElementsUInt> triangles = new osg::DrawElementsUInt(GL_TRIANGLES);
    triangles->assign(mesh.triangles.begin(), mesh.triangles.end());
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array(1);
    (*colours)[0] = colour;
    osg::ref_ptr<osg::Geometry> geometry = new osg::Geometry();
    geometry->setUseVertexBufferObjects(true);
    geometry->setVertexArray(vertices.get());
    geometry->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    geometry->addPrimitiveSet(triangles.get());
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(geometry.get());
    makeTranslucent(geode->getOrCreateStateSet());
    osgEarth::Registry::shaderGenerator().run(geode.get());
    return geode;
}

Overlays::Overlays(osgEarth::MapNode* mapNode, const ObjectSet& objects)
    : mapNode_(mapNode), geoSrs_(mapNode->getMapSRS()->getGeographicSRS()), objects_(objects) {
    auto makeGroup = [this](const char* name) {
        osg::ref_ptr<osg::Group> group = new osg::Group();
        group->setName(name);
        mapNode_->addChild(group.get());
        return group;
    };
    beamsRoot_ = makeGroup("fc3d-beams");
    accessRoot_ = makeGroup("fc3d-access");
    ringsRoot_ = makeGroup("fc3d-rings");
    trailsRoot_ = makeGroup("fc3d-trails");
    routesRoot_ = makeGroup("fc3d-routes");

    accessAnchor_ = new osg::MatrixTransform();
    accessLines_ = makeLines(GL_LINES, true, osg::Vec4());
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(accessLines_.get());
    lineState(geode->getOrCreateStateSet());
    osgEarth::Registry::shaderGenerator().run(geode.get());
    accessAnchor_->addChild(geode.get());
    accessRoot_->addChild(accessAnchor_.get());
}

osg::ref_ptr<osg::Geode> Overlays::meshFor(const Beam& beam, osg::Matrixd& rotation) {
    float alpha = beam.faint ? kFaintBeamAlpha : kBeamAlpha;
    osg::Vec4 colour(beam.colour[0], beam.colour[1], beam.colour[2], alpha);
    double range = std::max(100.0, roundTo(beam.range_m, 100.0));
    char key[200];
    Mesh mesh;
    if (beam.shape == "sector") {
        // The elevation span is built into the sector mesh; only the
        // azimuth is a rotation.
        double halfAz = std::clamp(roundTo(beam.half_az_deg, 0.1), 0.5, 180.0);
        double halfEl = std::clamp(roundTo(beam.half_el_deg, 0.1), 0.5, 90.0);
        double elMin = std::max(-90.0, roundTo(beam.el_deg, 0.1) - halfEl);
        double elMax = std::min(90.0, roundTo(beam.el_deg, 0.1) + halfEl);
        std::snprintf(key, sizeof key, "S %.1f %.1f %.1f %.0f %.3f %.3f %.3f %.2f", halfAz, elMin, elMax, range,
                      colour.r(), colour.g(), colour.b(), alpha);
        rotation = toOsg(rotZ(-beam.az_deg));
        auto found = meshCache_.find(key);
        if (found != meshCache_.end()) return found->second;
        int azSteps = std::clamp(static_cast<int>(std::ceil(2.0 * halfAz / 5.0)), 4, 72);
        int elSteps = std::clamp(static_cast<int>(std::ceil((elMax - elMin) / 5.0)), 2, 36);
        mesh = sectorMesh(halfAz, elMin, elMax, range, azSteps, elSteps);
    } else {
        // A cone wider than 89.9 degrees isn't a cone (FlightCore never sends one).
        double halfAz = std::clamp(roundTo(beam.half_az_deg, 0.1), 0.2, 89.9);
        double halfEl = std::clamp(roundTo(beam.half_el_deg, 0.1), 0.2, 89.9);
        std::snprintf(key, sizeof key, "C %.1f %.1f %.0f %.3f %.3f %.3f %.2f", halfAz, halfEl, range, colour.r(),
                      colour.g(), colour.b(), alpha);
        // Mat3 product: first raise to the elevation, then turn to the azimuth.
        rotation = toOsg(rotZ(-beam.az_deg) * rotX(beam.el_deg));
        auto found = meshCache_.find(key);
        if (found != meshCache_.end()) return found->second;
        mesh = coneMesh(halfAz, halfEl, range, 24);
    }
    // ponytail: the cache is simply emptied past 512 shapes; an LRU would
    // keep hot shapes, needed only if attachments change size constantly.
    if (meshCache_.size() >= 512) meshCache_.clear();
    osg::ref_ptr<osg::Geode> geode = meshGeode(mesh, colour);
    meshCache_[key] = geode;
    return geode;
}

void Overlays::applyScene(const SceneMsg& scene) {
    beamsRoot_->setNodeMask(scene.layers.beams ? ~0u : 0u);
    accessRoot_->setNodeMask(scene.layers.access ? ~0u : 0u);
    ringsRoot_->setNodeMask(scene.layers.rings != "off" ? ~0u : 0u);
    trailsRoot_->setNodeMask(scene.layers.trails ? ~0u : 0u);
    routesRoot_->setNodeMask(scene.layers.routes ? ~0u : 0u);
    trailSeconds_ = std::max(1.0, scene.trail_seconds);
    rebuildRings(scene);
    rebuildRoutes(scene);
    std::set<std::string> moving;
    for (const SceneObject& o : scene.objects) {
        if (isMovingKind(o.kind)) moving.insert(o.id);
    }
    for (auto it = trails_.begin(); it != trails_.end();) {
        if (moving.count(it->first) == 0) {
            trailsRoot_->removeChild(it->second.anchor.get());
            it = trails_.erase(it);
        } else {
            ++it;
        }
    }
}

void Overlays::applyState(const StateMsg& state) {
    beamsRoot_->removeChildren(0, beamsRoot_->getNumChildren());
    beams_.clear();
    for (const Beam& beam : state.beams) {
        if (beam.range_m <= 0.0) continue;
        BeamDraw draw{beam.owner_id, osg::Matrixd(), new osg::MatrixTransform()};
        draw.transform->addChild(meshFor(beam, draw.rotation).get());
        draw.transform->setNodeMask(0u);  // shown by update() once its owner is placed
        beamsRoot_->addChild(draw.transform.get());
        beams_.push_back(draw);
    }
    access_ = state.access;
}

void Overlays::rebuildRings(const SceneMsg& scene) {
    // The key holds everything the rings depend on; equal key, same rings.
    std::string key = scene.layers.rings;
    char part[160];
    for (const SceneObject& o : scene.objects) {
        if (!o.range_m || *o.range_m <= 0.0) continue;
        std::snprintf(part, sizeof part, "|%s %s %.6f %.6f %.0f %.1f", o.id.c_str(), o.kind.c_str(),
                      o.lat.value_or(0.0), o.lon.value_or(0.0), *o.range_m, o.mast_height_m);
        key += part;
    }
    if (key == ringsKey_) return;
    ringsKey_ = key;
    ringsRoot_->removeChildren(0, ringsRoot_->getNumChildren());
    draped_.clear();
    following_.clear();
    if (scene.layers.rings == "off") return;

    for (const SceneObject& o : scene.objects) {
        if (!o.range_m || *o.range_m <= 0.0) continue;
        osg::Vec4 colour = kindColour(o.kind);
        if (scene.layers.rings == "dome") {
            colour.a() = kDomeAlpha;
            Follower follower{o.id, new osg::MatrixTransform()};
            follower.transform->addChild(meshGeode(sectorMesh(180.0, 0.0, 90.0, *o.range_m, 36, 9), colour).get());
            follower.transform->setNodeMask(0u);
            ringsRoot_->addChild(follower.transform.get());
            following_.push_back(follower);
        } else if (isMovingKind(o.kind)) {
            // A level circle in the aircraft's East-North-Up frame.
            osg::ref_ptr<osg::Geometry> loop = makeLines(GL_LINE_LOOP, false, colour);
            auto* vertices = static_cast<osg::Vec3Array*>(loop->getVertexArray());
            for (int i = 0; i < 72; ++i) {
                double a = 2.0 * kPi * i / 72.0;
                vertices->push_back(osg::Vec3(*o.range_m * std::sin(a), *o.range_m * std::cos(a), 0.0f));
            }
            static_cast<osg::DrawArrays*>(loop->getPrimitiveSet(0))->setCount(vertices->size());
            osg::ref_ptr<osg::Geode> geode = new osg::Geode();
            geode->addDrawable(loop.get());
            lineState(geode->getOrCreateStateSet());
            osgEarth::Registry::shaderGenerator().run(geode.get());
            Follower follower{o.id, new osg::MatrixTransform()};
            follower.transform->addChild(geode.get());
            follower.transform->setNodeMask(0u);
            ringsRoot_->addChild(follower.transform.get());
            following_.push_back(follower);
        } else {
            // Draped on the terrain by osgEarth (it follows every hill).
            osgEarth::Style style;
            osgEarth::LineSymbol* line = style.getOrCreate<osgEarth::LineSymbol>();
            line->stroke().mutable_value().color() = osgEarth::Color(colour);
            line->stroke().mutable_value().width() = 2.0f;
            osgEarth::AltitudeSymbol* altitude = style.getOrCreate<osgEarth::AltitudeSymbol>();
            altitude->clamping() = osgEarth::AltitudeSymbol::CLAMP_TO_TERRAIN;
            altitude->technique() = osgEarth::AltitudeSymbol::TECHNIQUE_DRAPE;
            osg::ref_ptr<osgEarth::CircleNode> circle = new osgEarth::CircleNode();
            circle->setMapNode(mapNode_);
            circle->setStyle(style);
            circle->setRadius(osgEarth::Distance(*o.range_m, osgEarth::Units::METERS));
            circle->setNumSegments(72);
            circle->setPosition(osgEarth::GeoPoint(geoSrs_, *o.lon, *o.lat, 0.0, osgEarth::ALTMODE_RELATIVE));
            ringsRoot_->addChild(circle.get());
            draped_.push_back(circle);
        }
    }
}

void Overlays::rebuildRoutes(const SceneMsg& scene) {
    std::string key;
    char part[96];
    for (const Route& route : scene.routes) {
        key += "|" + route.owner_id;
        for (const RoutePoint& p : route.points) {
            std::snprintf(part, sizeof part, " %.6f %.6f %.0f", p.lat, p.lon, p.alt_m);
            key += part;
        }
    }
    if (key == routesKey_) return;
    routesKey_ = key;
    routesRoot_->removeChildren(0, routesRoot_->getNumChildren());
    for (const Route& route : scene.routes) {
        if (route.points.empty()) continue;
        const ObjectNode* owner = objects_.find(route.owner_id);
        osg::Vec4 colour = owner ? kindColour(owner->info.kind) : osg::Vec4(1, 1, 1, 1);
        osg::Vec3d anchor = worldOf(geoSrs_, route.points[0].lat, route.points[0].lon, route.points[0].alt_m);
        osg::ref_ptr<osg::Geometry> lines = makeLines(GL_LINE_STRIP, false, colour);
        auto* vertices = static_cast<osg::Vec3Array*>(lines->getVertexArray());
        for (const RoutePoint& p : route.points) vertices->push_back(worldOf(geoSrs_, p.lat, p.lon, p.alt_m) - anchor);
        static_cast<osg::DrawArrays*>(lines->getPrimitiveSet(0))->setCount(vertices->size());
        // The same vertices again as 6 px waypoint dots.
        lines->addPrimitiveSet(new osg::DrawArrays(GL_POINTS, 0, vertices->size()));
        osg::ref_ptr<osg::Geode> geode = new osg::Geode();
        geode->addDrawable(lines.get());
        lineState(geode->getOrCreateStateSet());
        geode->getOrCreateStateSet()->setAttributeAndModes(new osg::Point(6.0f));
        osgEarth::Registry::shaderGenerator().run(geode.get());
        osg::ref_ptr<osg::MatrixTransform> transform = new osg::MatrixTransform(osg::Matrixd::translate(anchor));
        transform->addChild(geode.get());
        routesRoot_->addChild(transform.get());
    }
}

void Overlays::updateAccess() {
    auto* vertices = static_cast<osg::Vec3Array*>(accessLines_->getVertexArray());
    auto* colours = static_cast<osg::Vec4Array*>(accessLines_->getColorArray());
    vertices->clear();
    colours->clear();
    bool haveAnchor = false;
    osg::Vec3d anchor;
    size_t labelsUsed = 0;
    for (const Access& a : access_) {
        osg::Matrixd from, to;
        if (!objects_.frame(a.emitter_id, from) || !objects_.frame(a.target_id, to)) continue;
        osg::Vec3d p0 = from.getTrans(), p1 = to.getTrans();
        if (!haveAnchor) {
            anchor = p0;
            haveAnchor = true;
            accessAnchor_->setMatrix(osg::Matrixd::translate(anchor));
        }
        vertices->push_back(p0 - anchor);
        vertices->push_back(p1 - anchor);
        osg::Vec4 colour = a.detected ? osg::Vec4(0.2f, 0.9f, 0.3f, 1.0f) : osg::Vec4(0.95f, 0.25f, 0.2f, 1.0f);
        colours->push_back(colour);
        colours->push_back(colour);
        if (!a.pd) continue;
        // A pooled label at the line's midpoint; text set only when it changes.
        if (labelsUsed == accessLabels_.size()) {
            osg::ref_ptr<osgEarth::LabelNode> label = new osgEarth::LabelNode("", accessLabelStyle());
            label->setMapNode(mapNode_);
            accessRoot_->addChild(label.get());
            accessLabels_.push_back(label);
            accessLabelText_.push_back("");
        }
        char text[32];
        std::snprintf(text, sizeof text, "Pd %.2f", *a.pd);
        if (accessLabelText_[labelsUsed] != text) {
            accessLabels_[labelsUsed]->setText(text);
            accessLabelText_[labelsUsed] = text;
        }
        osgEarth::GeoPoint middle;
        middle.fromWorld(mapNode_->getMapSRS(), (p0 + p1) * 0.5);
        accessLabels_[labelsUsed]->setPosition(middle);
        accessLabels_[labelsUsed]->setNodeMask(~0u);
        ++labelsUsed;
    }
    for (size_t i = labelsUsed; i < accessLabels_.size(); ++i) accessLabels_[i]->setNodeMask(0u);
    static_cast<osg::DrawArrays*>(accessLines_->getPrimitiveSet(0))->setCount(vertices->size());
    vertices->dirty();
    colours->dirty();
    accessLines_->dirtyBound();
}

Overlays::Trail& Overlays::trailFor(const std::string& id, const osg::Vec4& colour) {
    auto found = trails_.find(id);
    if (found != trails_.end()) return found->second;
    Trail trail;
    trail.anchor = new osg::MatrixTransform();
    trail.geometry = makeLines(GL_LINE_STRIP, false, osg::Vec4(colour.r(), colour.g(), colour.b(), 0.9f));
    trail.vertices = static_cast<osg::Vec3Array*>(trail.geometry->getVertexArray());
    trail.draw = static_cast<osg::DrawArrays*>(trail.geometry->getPrimitiveSet(0));
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(trail.geometry.get());
    lineState(geode->getOrCreateStateSet());
    geode->getOrCreateStateSet()->setMode(GL_BLEND, osg::StateAttribute::ON);
    osgEarth::Registry::shaderGenerator().run(geode.get());
    trail.anchor->addChild(geode.get());
    trailsRoot_->addChild(trail.anchor.get());
    return trails_.emplace(id, trail).first->second;
}

void Overlays::updateTrails(double draw_t) {
    for (const auto& entry : objects_.all()) {
        const ObjectNode& node = entry.second;
        if (!isMovingKind(node.info.kind) || !node.placed) continue;
        Trail& trail = trailFor(entry.first, kindColour(node.info.kind));
        osg::Vec3d world = node.place->getMatrix().getTrans();
        if (trail.times.empty() && trail.vertices->empty()) {
            trail.anchorWorld = world;
            trail.anchor->setMatrix(osg::Matrixd::translate(world));
        } else if ((world - trail.last).length() < kTrailStepM && draw_t - trail.lastTime < kTrailStepS) {
            continue;
        }
        trail.vertices->push_back(world - trail.anchorWorld);
        trail.times.push_back(draw_t);
        trail.last = world;
        trail.lastTime = draw_t;
        // Points older than trail_seconds stop being drawn.
        while (!trail.times.empty() && trail.times.front() < draw_t - trailSeconds_) {
            trail.times.pop_front();
            ++trail.first;
        }
        // Now and then, really drop the skipped points.
        if (trail.first > 500) {
            trail.vertices->erase(trail.vertices->begin(), trail.vertices->begin() + trail.first);
            trail.first = 0;
        }
        trail.draw->setFirst(trail.first);
        trail.draw->setCount(trail.vertices->size() - trail.first);
        trail.vertices->dirty();
        trail.geometry->dirtyBound();
    }
}

size_t Overlays::trailPoints(const std::string& id) const {
    auto found = trails_.find(id);
    return found == trails_.end() ? 0 : found->second.times.size();
}

void Overlays::update(double draw_t) {
    for (BeamDraw& beam : beams_) {
        osg::Matrixd frame;
        if (objects_.frame(beam.owner, frame)) {
            beam.transform->setMatrix(beam.rotation * frame);
            beam.transform->setNodeMask(~0u);
        } else {
            beam.transform->setNodeMask(0u);
        }
    }
    for (Follower& follower : following_) {
        osg::Matrixd frame;
        if (objects_.frame(follower.owner, frame)) {
            follower.transform->setMatrix(frame);
            follower.transform->setNodeMask(~0u);
        } else {
            follower.transform->setNodeMask(0u);
        }
    }
    updateAccess();
    updateTrails(draw_t);
}

}  // namespace fc3d
```

- [ ] **Step 3: Wire the overlays into the App**

In `viewer3d/src/app.h`:
- add `class Overlays;` next to the other forward declarations;
- add the public accessor `Overlays& overlays() { return *overlays_; }` after `cameraControl()`;
- add the member `std::unique_ptr<Overlays> overlays_;` after `camera_`.

In `viewer3d/src/app.cpp`:
- add `#include "overlays.h"`;
- in `App::init`, after `objects_ = std::make_unique<ObjectSet>(mapNode_.get());`, add `overlays_ = std::make_unique<Overlays>(mapNode_.get(), *objects_);`;
- in `App::apply`, add `overlays_->applyScene(*scene);` straight after `objects_->applyScene(*scene);`, and change the state branch to:

```cpp
    } else if (const auto* state = std::get_if<StateMsg>(&message)) {
        objects_->applyState(*state, now_s);
        overlays_->applyState(*state);
```

- replace `App::updateScene` with:

```cpp
void App::updateScene(double now_s) {
    objects_->update(now_s - kRenderDelay, viewer_.getCamera());
    overlays_->update(now_s - kRenderDelay);
}
```

- [ ] **Step 4: Add the overlay checks and the performance scene to the self-test**

In `viewer3d/src/selftest.cpp`:

1. Add `#include "overlays.h"` after `#include "objects.h"`.

2. Add `void info(...)` to `struct Report`, after `add`. It records a line that never fails the self-test:

```cpp
    // A line that only reports (the frame time), never failing the run.
    void info(const std::string& name, const std::string& detail) { lines.push_back("INFO  " + name + "  " + detail); }
```

3. Replace `testStateJson` and `loadTestScene` with:

```cpp
// One state for the test scene. The SUT is at sutLat, 77.72 at 2,500 m,
// heading north; the aircraft is 4 km north of the facility at 3,000 m,
// heading west. The facility's radar is a 60 x 20 degree sector toward
// north-east, the aircraft's a 10 x 10 degree cone pointing west and 5
// degrees down. The facility detects the SUT (Pd 0.9); the aircraft
// doesn't (Pd 0.1).
std::string testStateJson(double t, double sutLat) {
    char line[1400];
    std::snprintf(line, sizeof line,
                  R"({"type":"state","t":%.3f,"moving":[)"
                  R"({"id":"sut","lat":%.6f,"lon":77.72,"alt_m":2500,"heading_deg":0,"pitch_deg":2,"roll_deg":10},)"
                  R"({"id":"2","lat":13.406,"lon":77.6835,"alt_m":3000,"heading_deg":270,"pitch_deg":0,"roll_deg":0}],)"
                  R"("beams":[{"owner_id":"1","attachment_id":11,"shape":"sector","faint":false,"az_deg":45,)"
                  R"("half_az_deg":30,"el_deg":10,"half_el_deg":10,"range_m":40000,"colour":[0.9,0.3,0.3]},)"
                  R"({"owner_id":"2","attachment_id":21,"shape":"cone","faint":false,"az_deg":270,"half_az_deg":5,)"
                  R"("el_deg":-5,"half_el_deg":5,"range_m":20000,"colour":[1.0,0.6,0.1]}],)"
                  R"("access":[{"emitter_id":"1","attachment_id":11,"target_id":"sut","detected":true,"pd":0.9},)"
                  R"({"emitter_id":"2","attachment_id":21,"target_id":"sut","detected":false,"pd":0.1}]})",
                  t, sutLat);
    return line;
}

// Loads the test scene and its first state.
void loadTestScene(App& app, Report& report) {
    if (!applyJson(app, testSceneJson(app), report, "scene")) return;
    applyJson(app, testStateJson(0.0, 13.33), report, "state");
}

// Draws for seconds while the SUT flies north at about 550 m/s of
// latitude (a state every 100 ms, as FlightCore sends them), so it moves,
// its trail grows and the smoother has two samples.
void flyTestScene(App& app, Report& report, double seconds) {
    double start = nowSeconds(), nextState = start;
    double sutLat = 13.33;
    while (nowSeconds() - start < seconds) {
        double now = nowSeconds();
        if (now >= nextState) {
            sutLat += 0.0005;
            applyJson(app, testStateJson(now - start, sutLat), report, "state");
            nextState += 0.1;
        }
        app.updateScene(nowSeconds());
        app.viewer().frame();
    }
}

// The overlays check: both beams and both access lines drawn, one ring per
// object with a range (the facility's draped, the aircraft's level), and a
// SUT trail of at least 20 points after flying.
void checkOverlays(App& app, Report& report) {
    Overlays& o = app.overlays();
    char detail[160];
    std::snprintf(detail, sizeof detail, "beams %zu, access %zu, rings %zu, SUT trail %zu points", o.beamCount(),
                  o.accessCount(), o.ringCount(), o.trailPoints("sut"));
    report.add(o.beamCount() == 2 && o.accessCount() == 2 && o.ringCount() == 2 && o.trailPoints("sut") >= 20,
               "overlays", detail);
}

// The performance scene (spec section 9): the SUT flying and n facilities
// on an 8-wide grid 5.5 km apart around Nandi Hills. Each facility has
// FlightCore's ground-radar model, a 40 km range shown as a dome, a
// rotating 60 x 20 degree sector beam and an access line to the SUT.
// Labels, trails and every other layer are on.
std::string perfSceneJson(const App& app, int n) {
    namespace fs = std::filesystem;
    std::string root = fs::path(app.options().dataRoot).generic_string();
    std::string radar = root + "/fgcore/platform_models/assets/static_emitter_ground_radar.ac";
    std::string json = R"({"type":"scene","objects":[)"
                       R"({"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,)"
                       R"("mast_height_m":0,"facing_deg":0,"range_m":null,"model":null,"editable":false})";
    char object[640];
    for (int i = 0; i < n; ++i) {
        std::snprintf(object, sizeof object,
                      R"(,{"id":"%d","kind":"facility","name":"Radar %d","lat":%.4f,"lon":%.4f,"alt_m":null,)"
                      R"("mast_height_m":10,"facing_deg":%d,"range_m":40000,"model":{"path":"%s","x_m":0,"y_m":0,)"
                      R"("z_m":0,"heading_deg":0,"pitch_deg":0,"roll_deg":0},"editable":true})",
                      100 + i, i + 1, 13.20 + (i / 8) * 0.05, 77.50 + (i % 8) * 0.05, (i * 37) % 360, radar.c_str());
        json += object;
    }
    json += R"(],"routes":[],"basemap":")" + root + R"(/fgcore/data/tile_cache","labels_dir":null,)"
            R"("layers":{"beams":true,"access":true,"rings":"dome","trails":true,"routes":true,"labels":true,)"
            R"("edit":false},"trail_seconds":300})";
    return json;
}

// One state for the performance scene at time t: the SUT at sutLat, every
// facility's beam turned to its own angle, every access line alternating
// detected / not detected.
std::string perfStateJson(double t, int n, double sutLat) {
    char head[256];
    std::snprintf(head, sizeof head,
                  R"({"type":"state","t":%.3f,"moving":[{"id":"sut","lat":%.6f,"lon":77.68,"alt_m":3000,)"
                  R"("heading_deg":0,"pitch_deg":0,"roll_deg":0}],"beams":[)",
                  t, sutLat);
    std::string json = head;
    char item[320];
    for (int i = 0; i < n; ++i) {
        std::snprintf(item, sizeof item,
                      R"(%s{"owner_id":"%d","attachment_id":%d,"shape":"sector","faint":false,"az_deg":%.1f,)"
                      R"("half_az_deg":30,"el_deg":10,"half_el_deg":10,"range_m":40000,"colour":[0.9,0.3,0.3]})",
                      i ? "," : "", 100 + i, 1000 + i, std::fmod(t * 36.0 + i * 10.0, 360.0));
        json += item;
    }
    json += R"(],"access":[)";
    for (int i = 0; i < n; ++i) {
        std::snprintf(item, sizeof item,
                      R"(%s{"emitter_id":"%d","attachment_id":%d,"target_id":"sut","detected":%s,"pd":%.2f})",
                      i ? "," : "", 100 + i, 1000 + i, i % 2 ? "false" : "true", i % 2 ? 0.2 : 0.8);
        json += item;
    }
    return json + "]}";
}

// Loads the performance scene, warms it up for 10 s (tiles and models
// load), then times 600 frames with a state every 6th frame (10 Hz at 60
// fps). Returns the median frame time in ms.
double timePerformanceScene(App& app, Report& report) {
    const int n = app.options().selftestEmitters;
    applyJson(app, perfSceneJson(app, n), report, "perf scene");
    lookAt(app, 13.37, 77.67, 60000.0, -35.0);
    double start = nowSeconds();
    double sutLat = 13.10;
    int frame = 0;
    std::vector<double> frames;
    while (true) {
        double now = nowSeconds();
        if (frame % 6 == 0) {
            sutLat += 0.0003;
            applyJson(app, perfStateJson(now - start, n, sutLat), report, "perf state");
        }
        app.updateScene(now);
        app.viewer().frame();
        ++frame;
        if (now - start >= 10.0) frames.push_back((nowSeconds() - now) * 1000.0);
        if (frames.size() >= 600) break;
    }
    std::sort(frames.begin(), frames.end());
    double median = frames[frames.size() / 2];
    char detail[128];
    std::snprintf(detail, sizeof detail, "median %.2f ms over %zu frames, %d emitters, every layer on, 1920x1080",
                  median, frames.size(), n);
    report.info("performance", detail);
    return median;
}
```

`#include <cmath>` is already in the file, for `std::fmod`.

4. Replace `runSelftest` with:

```cpp
int runSelftest(App& app) {
    Report report;
    osg::ref_ptr<osg::Image> image = new osg::Image();
    image->allocateImage(1920, 1080, 1, GL_RGBA, GL_UNSIGNED_BYTE);
    app.viewer().getCamera()->attach(osg::Camera::COLOR_BUFFER, image.get());
    std::vector<std::string> sent;
    app.setSender([&sent](const std::string& line) { sent.push_back(line); });

    // Terrain and imagery, from 60 km.
    lookAt(app, 13.2, 77.65, 60000.0, -35.0);
    renderFor(app, 20.0);
    checkTerrain(app, report);
    checkImage(image.get(), report);

    // The test scene seen from 3 km above the facility while the SUT flies.
    loadTestScene(app, report);
    lookAt(app, 13.3702, 77.6835, 3000.0, -60.0);
    flyTestScene(app, report, 5.0);
    checkObjects(app, report);
    checkPick(app, report);
    checkOverlays(app, report);

    // Frame time with 64 emitters and every layer on.
    double median = timePerformanceScene(app, report);

    osgDB::writeImageFile(*image, app.options().selftestPng);
    for (const auto& line : report.lines) {
        std::printf("%s\n", line.c_str());
        spdlog::info("selftest: {}", line);
    }
    if (report.ok) {
        std::printf("SELFTEST_OK frame_ms=%.2f\n", median);
        spdlog::info("SELFTEST_OK frame_ms={:.2f}", median);
    } else {
        std::printf("SELFTEST_FAILED\n");
        spdlog::error("SELFTEST_FAILED");
    }
    std::fflush(stdout);
    app.setSender(nullptr);
    return report.ok ? 0 : 1;
}
```

The PNG is now the last frame of the performance scene.

- [ ] **Step 5: Build and run the self-test**

Build, then run the self-test exactly as in Task 1, Step 12.

Expected:
- every Task 4 line still `OK`;
- `OK    overlays  beams 2, access 2, rings 2, SUT trail NN points`;
- `INFO  performance  median X ms over 600 frames, 64 emitters, ...`;
- `SELFTEST_OK frame_ms=X`;
- exit `0`.

Open the PNG with the Read tool. It should show 64 red-roofed radars on hilly textured terrain, with translucent domes, red sector beams, green and red lines to the SUT carrying `Pd` labels, a yellow SUT trail and name labels.

**Performance target (spec section 9):** `frame_ms` ≤ 16.7 on this PC. If it is higher:
- run the self-test with `--emitters 0` and `--emitters 16` to see what scales;
- fix the cause (for example, a geometry rebuilt every frame that shouldn't be, or a shader run per frame);
- report all three numbers.

Lowering the scene, or turning off a layer to pass, is not allowed.

- [ ] **Step 6: Commit**

```bash
git add viewer3d/CMakeLists.txt viewer3d/src/overlays.h viewer3d/src/overlays.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.cpp
git commit -m "feat(view3d): beams, access lines, rings and domes, trails, routes, performance self-test

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Editing in 3D: select, drag, rotate, ghost (C++)

**Files:**
- Create: `viewer3d/src/edit.h`, `viewer3d/src/edit.cpp`.
- Modify:
  - `viewer3d/CMakeLists.txt`;
  - `viewer3d/src/app.h`, `viewer3d/src/app.cpp`;
  - `viewer3d/src/selftest.cpp`.

**Interfaces:**
- Consumes:
  - **Task 3:** `enuOffset`, `bearingEnu`, `wrap360`, `Mesh`.
  - **Task 4:** `ObjectSet`, `ObjectNode` (`pose`, `scale`, `info.editable`, `handleInner`/`handleOuter`), `pickAt`, `projectToWindow`, `toOsg`, `App`.
  - **Task 5:** `meshGeode`.
  - **Task 2:** `makeSelected`, `makeEditPosition`, `makeEditFacing`.
- Produces:
  - **`class EditHandler : osgGA::GUIEventHandler`**, with `setEnabled(bool)` and `dragging()`;
  - **free functions:**
    - `windowPixel(ea, camera, x, y)`, which turns any event's coordinates into window pixels with the origin at the bottom-left;
    - `terrainAt(camera, mapNode, x, y, world)`;
  - **`App::edit()`**.

Behaviour (spec section 7):

- **Click:** a press and release within 4 px, in any mode, sends `selected <id>` for the object under the mouse.
- **Edit mode:** active while `layers.edit` is on. A press on an editable object starts a **move**; a press on its rotate handle starts a **turn**. Both consume the mouse events, so the camera doesn't orbit.
- **Ghost:** a translucent arrow with a `NNN°` label follows the drag over the drawn terrain (a ray against the terrain under the mouse).
- **Release:**
  - releasing sends `edit {id, lat, lon}` or `edit {id, facing_deg}` (whole degrees);
  - releasing over the sky cancels;
  - Esc cancels.
- **Never trusted:** nothing changes in the viewer itself. FlightCore validates and applies the edit, then sends a new `scene`.

- [ ] **Step 1: Add the unit to the CMake project**

In `viewer3d/CMakeLists.txt`, add `src/edit.cpp` to the `fc3d` target's list after `src/overlays.cpp`.

- [ ] **Step 2: Write the edit unit**

`viewer3d/src/edit.h`:

```cpp
// Mouse and keyboard editing in the 3D view (spec section 7). The handler
// runs before the camera manipulator: when it uses an event it marks it
// handled, and EarthManipulator ignores handled events, so a drag that
// moves an object never also orbits the camera.
#pragma once
#include <functional>
#include <string>

#include <osg/Camera>
#include <osg/MatrixTransform>
#include <osgEarth/GeoTransform>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>
#include <osgGA/GUIEventHandler>

#include "objects.h"

namespace fc3d {

// A press and release closer than this many pixels is a click, not a drag.
constexpr double kClickTolerancePx = 4.0;

// The event's position as window pixels with the origin at the bottom
// left (OSG's viewport convention), from its normalised coordinates, which
// already account for the event's own input range and y direction.
void windowPixel(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera, double& x, double& y);

// The nearest point of the drawn terrain under window pixel (x, y), in
// world coordinates. Ignores everything FlightCore draws on top (every
// node under a group named "fc3d-..."). False over the sky.
bool terrainAt(const osg::Camera* camera, osgEarth::MapNode* mapNode, double x, double y, osg::Vec3d& world);

class EditHandler : public osgGA::GUIEventHandler {
public:
    // send delivers each outgoing line (App::send). The ghost's nodes are
    // added under mapNode.
    EditHandler(ObjectSet& objects, osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send);

    // Edit mode on/off (the toolbar's Edit toggle, via scene.layers.edit).
    // Turning it off cancels a drag in progress.
    void setEnabled(bool on);
    bool dragging() const { return mode_ != Mode::None; }

    bool handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) override;

private:
    enum class Mode { None, Move, Rotate };

    // Points the ghost arrow at targetFacing_, at targetLat_/Lon_, sized
    // like the object being edited, labelled with the whole-degree facing.
    void showGhost(double scale);
    void hideGhost();
    void cancel(const char* why);

    ObjectSet& objects_;
    osgEarth::MapNode* mapNode_;
    std::function<void(const std::string&)> send_;
    bool enabled_ = false;

    Mode mode_ = Mode::None;
    std::string id_;                // the object being moved or turned
    bool pressed_ = false;          // a left press is in progress
    bool moved_ = false;            // ...and has moved past kClickTolerancePx
    double pressX_ = 0, pressY_ = 0;
    bool haveTarget_ = false;       // the last drag position was over terrain
    double targetLat_ = 0, targetLon_ = 0, targetFacing_ = 0;

    osg::ref_ptr<osg::Group> ghostRoot_;
    osg::ref_ptr<osgEarth::GeoTransform> ghostPlace_;
    osg::ref_ptr<osg::MatrixTransform> ghostTurn_;
    osg::ref_ptr<osgEarth::LabelNode> ghostLabel_;
};

}  // namespace fc3d
```

`viewer3d/src/edit.cpp`:

```cpp
// See edit.h.
#include "edit.h"

#include <cmath>
#include <cstdio>

#include <osg/ValueObject>
#include <osgUtil/IntersectionVisitor>
#include <osgUtil/LineSegmentIntersector>
#include <osgViewer/View>
#include <spdlog/spdlog.h>

#include "geometry.h"
#include "messages.h"
#include "overlays.h"

namespace fc3d {

namespace {

// The ghost arrow, pointing north in the East-North plane, 0.5 m above
// the ground: a head from (0, 30) to (+-12, 6) and a shaft 8 m wide down
// to y = -24. Metres before scaling.
Mesh arrowMesh() {
    Mesh mesh;
    mesh.vertices = {{0, 30, 0.5}, {-12, 6, 0.5}, {12, 6, 0.5}, {-4, 6, 0.5}, {4, 6, 0.5}, {4, -24, 0.5}, {-4, -24, 0.5}};
    mesh.triangles = {0, 1, 2, 3, 4, 5, 3, 5, 6};
    return mesh;
}

// The ghost's heading label: 14 px yellow text with a black halo.
osgEarth::Style ghostLabelStyle() {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->size() = 14.0f;
    text->fill().mutable_value().color() = osgEarth::Color::Yellow;
    text->halo().mutable_value().color() = osgEarth::Color::Black;
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_BOTTOM;
    text->pixelOffset() = osg::Vec2s(0, 30);
    text->encoding() = osgEarth::TextSymbol::ENCODING_UTF8;
    text->declutter() = false;
    return style;
}

// True when a node on path belongs to something FlightCore draws (a group
// named "fc3d-...") rather than the terrain.
bool isOverlayPath(const osg::NodePath& path) {
    for (const osg::Node* node : path) {
        if (node->getName().rfind("fc3d-", 0) == 0) return true;
    }
    return false;
}

}  // namespace

void windowPixel(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera, double& x, double& y) {
    const osg::Viewport* vp = camera->getViewport();
    x = vp->x() + (ea.getXnormalized() + 1.0) * 0.5 * vp->width();
    y = vp->y() + (ea.getYnormalized() + 1.0) * 0.5 * vp->height();
}

bool terrainAt(const osg::Camera* camera, osgEarth::MapNode* mapNode, double x, double y, osg::Vec3d& world) {
    osg::ref_ptr<osgUtil::LineSegmentIntersector> ray =
        new osgUtil::LineSegmentIntersector(osgUtil::Intersector::WINDOW, x, y);
    osgUtil::IntersectionVisitor visitor(ray.get());
    visitor.pushWindowMatrix(const_cast<osg::Viewport*>(camera->getViewport()));
    visitor.pushProjectionMatrix(new osg::RefMatrix(camera->getProjectionMatrix()));
    visitor.pushViewMatrix(new osg::RefMatrix(camera->getViewMatrix()));
    visitor.pushModelMatrix(new osg::RefMatrix());
    mapNode->accept(visitor);
    for (const auto& hit : ray->getIntersections()) {  // nearest first
        if (isOverlayPath(hit.nodePath)) continue;
        world = hit.getWorldIntersectPoint();
        return true;
    }
    return false;
}

EditHandler::EditHandler(ObjectSet& objects, osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send)
    : objects_(objects), mapNode_(mapNode), send_(std::move(send)) {
    ghostRoot_ = new osg::Group();
    ghostRoot_->setName("fc3d-ghost");
    ghostPlace_ = new osgEarth::GeoTransform();
    ghostPlace_->setTerrain(mapNode_->getTerrain());
    ghostTurn_ = new osg::MatrixTransform();
    ghostTurn_->addChild(meshGeode(arrowMesh(), osg::Vec4(1.0f, 1.0f, 1.0f, 0.5f)).get());
    ghostPlace_->addChild(ghostTurn_.get());
    ghostLabel_ = new osgEarth::LabelNode("", ghostLabelStyle());
    ghostLabel_->setMapNode(mapNode_);
    ghostRoot_->addChild(ghostPlace_.get());
    ghostRoot_->addChild(ghostLabel_.get());
    ghostRoot_->setNodeMask(0u);
    mapNode_->addChild(ghostRoot_.get());
}

void EditHandler::setEnabled(bool on) {
    if (!on && mode_ != Mode::None) cancel("edit mode turned off");
    enabled_ = on;
}

void EditHandler::showGhost(double scale) {
    osgEarth::GeoPoint point(mapNode_->getMapSRS()->getGeographicSRS(), targetLon_, targetLat_, 2.0,
                             osgEarth::ALTMODE_RELATIVE);
    ghostPlace_->setPosition(point);
    ghostTurn_->setMatrix(osg::Matrixd::scale(scale, scale, scale) * toOsg(rotZ(-targetFacing_)));
    char text[16];
    std::snprintf(text, sizeof text, "%03d\xC2\xB0", static_cast<int>(wrap360(std::round(targetFacing_))) % 360);
    ghostLabel_->setText(text);
    ghostLabel_->setPosition(point);
    ghostRoot_->setNodeMask(~0u);
}

void EditHandler::hideGhost() { ghostRoot_->setNodeMask(0u); }

void EditHandler::cancel(const char* why) {
    spdlog::info("edit of '{}' cancelled: {}", id_, why);
    mode_ = Mode::None;
    haveTarget_ = false;
    hideGhost();
}

bool EditHandler::handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) {
    using GEA = osgGA::GUIEventAdapter;
    auto* view = dynamic_cast<osgViewer::View*>(aa.asView());
    if (!view) return false;
    const osg::Camera* camera = view->getCamera();

    switch (ea.getEventType()) {
    case GEA::PUSH: {
        pressed_ = ea.getButton() == GEA::LEFT_MOUSE_BUTTON;
        moved_ = false;
        pressX_ = ea.getX();
        pressY_ = ea.getY();
        if (!pressed_ || !enabled_) return false;
        double x, y;
        windowPixel(ea, camera, x, y);
        Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
        const ObjectNode* node = pick.id.empty() ? nullptr : objects_.find(pick.id);
        if (!node || !node->info.editable) return false;
        id_ = pick.id;
        mode_ = pick.handle ? Mode::Rotate : Mode::Move;
        haveTarget_ = false;
        targetLat_ = node->pose.lat;
        targetLon_ = node->pose.lon;
        targetFacing_ = node->info.facing_deg;
        return true;  // the camera must not start orbiting
    }
    case GEA::DRAG: {
        if (pressed_ && !moved_ && std::hypot(ea.getX() - pressX_, ea.getY() - pressY_) >= kClickTolerancePx) {
            moved_ = true;
        }
        if (mode_ == Mode::None) return false;
        if (!moved_) return true;
        const ObjectNode* node = objects_.find(id_);
        if (!node) {
            cancel("object left the scene");
            return true;
        }
        double x, y;
        windowPixel(ea, camera, x, y);
        osg::Vec3d world;
        haveTarget_ = terrainAt(camera, mapNode_, x, y, world);
        if (!haveTarget_) {
            hideGhost();  // over the sky: releasing here cancels
            return true;
        }
        osgEarth::GeoPoint ground;
        ground.fromWorld(mapNode_->getMapSRS(), world);
        if (mode_ == Mode::Move) {
            targetLat_ = ground.y();
            targetLon_ = ground.x();
        } else {
            Vec3 offset = enuOffset(node->pose.lat, node->pose.lon, ground.y(), ground.x());
            targetFacing_ = bearingEnu(offset.x, offset.y);
        }
        showGhost(node->scale);
        return true;
    }
    case GEA::RELEASE: {
        bool wasClick = pressed_ && !moved_ && ea.getButton() == GEA::LEFT_MOUSE_BUTTON;
        pressed_ = false;
        if (mode_ != Mode::None) {
            Mode mode = mode_;
            mode_ = Mode::None;
            hideGhost();
            if (wasClick) {
                send_(makeSelected(id_));
            } else if (!haveTarget_) {
                spdlog::info("edit of '{}' cancelled: released over the sky", id_);
            } else if (mode == Mode::Move) {
                send_(makeEditPosition(id_, targetLat_, targetLon_));
            } else {
                send_(makeEditFacing(id_, wrap360(std::round(targetFacing_))));
            }
            return true;
        }
        if (wasClick) {
            double x, y;
            windowPixel(ea, camera, x, y);
            Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
            if (!pick.id.empty()) send_(makeSelected(pick.id));
        }
        return false;
    }
    case GEA::KEYDOWN:
        if (ea.getKey() == GEA::KEY_Escape && mode_ != Mode::None) {
            cancel("Esc");
            return true;  // used: the key forwarder must not also send Esc
        }
        return false;
    default:
        return false;
    }
}

}  // namespace fc3d
```

- [ ] **Step 3: Wire the handler into the App**

In `viewer3d/src/app.h`:
- add `class EditHandler;` to the forward declarations;
- add `EditHandler& edit() { return *edit_; }` after `overlays()`;
- add the member `osg::ref_ptr<EditHandler> edit_;` after `keys_`.

`EditHandler` is an `osg::Referenced`, so it is held by `ref_ptr`. Also include `<osg/ref_ptr>`, which `app.h` already has.

In `viewer3d/src/app.cpp`:
- add `#include "edit.h"`;
- in `App::init`, replace the two lines:

```cpp
    keys_ = new KeyForwarder(*this);
    viewer_.addEventHandler(keys_.get());
```

  with:

```cpp
    // The edit handler goes first: it marks the events it uses as handled,
    // so the key forwarder skips an Esc that cancelled a drag and the
    // EarthManipulator (which always runs after the handlers) ignores a
    // drag that moves an object.
    edit_ = new EditHandler(*objects_, mapNode_.get(), [this](const std::string& line) { send(line); });
    keys_ = new KeyForwarder(*this);
    viewer_.addEventHandler(edit_.get());
    viewer_.addEventHandler(keys_.get());
```

- in `App::apply`, after `objects_->setHandlesVisible(layers_.edit);`, add `edit_->setEnabled(layers_.edit);`.

- [ ] **Step 4: Add the edit checks to the self-test**

In `viewer3d/src/selftest.cpp`:

1. Add these includes:

```cpp
#include <nlohmann/json.hpp>
#include <osgGA/GUIEventAdapter>

#include "edit.h"
```

2. Add these helpers to the anonymous namespace, after `checkOverlays`:

```cpp
// A mouse or key event as the viewer's handlers receive it, at window
// pixel (x, y) (origin bottom-left): its input range is the viewport and
// y increases upwards, so windowPixel() maps it straight back.
osg::ref_ptr<osgGA::GUIEventAdapter> makeEvent(App& app, osgGA::GUIEventAdapter::EventType type, double x, double y,
                                              int key = 0) {
    using GEA = osgGA::GUIEventAdapter;
    const osg::Viewport* vp = app.viewer().getCamera()->getViewport();
    osg::ref_ptr<GEA> ea = new GEA();
    ea->setEventType(type);
    ea->setInputRange(vp->x(), vp->y(), vp->x() + vp->width(), vp->y() + vp->height());
    ea->setMouseYOrientation(GEA::Y_INCREASING_UPWARDS);
    ea->setX(x);
    ea->setY(y);
    ea->setButton(GEA::LEFT_MOUSE_BUTTON);
    ea->setButtonMask(type == GEA::RELEASE ? 0 : GEA::LEFT_MOUSE_BUTTON);
    ea->setKey(key);
    return ea;
}

// Feeds events to the edit handler (then the key forwarder, as the viewer
// would), drawing one frame after each so the scene stays current.
void feed(App& app, const std::vector<osg::ref_ptr<osgGA::GUIEventAdapter>>& events) {
    for (const auto& ea : events) {
        bool used = app.edit().handle(*ea, app.viewer());
        if (used) ea->setHandled(true);
        app.keyForwarder()->handle(*ea, app.viewer());
        app.updateScene(nowSeconds());
        app.viewer().frame();
    }
}

// The window pixel of a point given in an object's East-North-Up frame
// (metres), or false if it is off screen.
bool pixelOfLocal(App& app, const std::string& id, const osg::Vec3d& local, double& x, double& y) {
    osg::Matrixd frame;
    return app.objects().frame(id, frame) && projectToWindow(app.viewer().getCamera(), local * frame, x, y);
}

// The edit checks (spec section 7), with the test scene's facility "1"
// (editable) and aircraft "2" (not editable) and edit mode on:
//   move   - press on the facility, drag 60 px right, release: one edit
//            line with a position 10 m to 2 km from where it was;
//   rotate - press on its rotate handle (east side), drag to well north
//            of it, release: one edit line with a facing of 0 +- 20;
//   click  - press and release on the aircraft: selected "2";
//   key    - F11 down: a key line "F11".
void checkEdits(App& app, Report& report, std::vector<std::string>& sent) {
    using GEA = osgGA::GUIEventAdapter;
    using nlohmann::json;
    const ObjectNode* facility = app.objects().find("1");
    if (!facility) {
        report.add(false, "edit", "facility missing");
        return;
    }

    // Move.
    sent.clear();
    osg::Vec3d centre;
    double x = 0, y = 0;
    bool onScreen = app.objects().worldCenter("1", centre) && projectToWindow(app.viewer().getCamera(), centre, x, y);
    feed(app, {makeEvent(app, GEA::PUSH, x, y), makeEvent(app, GEA::DRAG, x + 20, y),
               makeEvent(app, GEA::DRAG, x + 40, y), makeEvent(app, GEA::DRAG, x + 60, y),
               makeEvent(app, GEA::RELEASE, x + 60, y)});
    bool moveOk = false;
    char detail[200] = "no edit sent";
    if (onScreen && sent.size() == 1) {
        json j = json::parse(sent[0]);
        if (j.value("type", "") == "edit" && j.value("id", "") == "1" && j.contains("lat")) {
            Vec3 d = enuOffset(13.3702, 77.6835, j["lat"].get<double>(), j["lon"].get<double>());
            double metres = std::hypot(d.x, d.y);
            moveOk = metres > 10.0 && metres < 2000.0;
            std::snprintf(detail, sizeof detail, "moved %.0f m", metres);
        }
    }
    report.add(moveOk, "edit move", detail);

    // Rotate: from the handle's east side to a point north of the object.
    sent.clear();
    facility = app.objects().find("1");
    double s = facility->scale, mast = facility->info.mast_height_m;
    double mid = 0.5 * (facility->handleInner + facility->handleOuter) * s;
    double hx = 0, hy = 0, nx = 0, ny = 0;
    bool handleOnScreen = pixelOfLocal(app, "1", osg::Vec3d(mid, 0.0, -mast), hx, hy) &&
                          pixelOfLocal(app, "1", osg::Vec3d(0.0, 3.0 * mid, -mast), nx, ny);
    feed(app, {makeEvent(app, GEA::PUSH, hx, hy), makeEvent(app, GEA::DRAG, (hx + nx) / 2, (hy + ny) / 2),
               makeEvent(app, GEA::DRAG, nx, ny), makeEvent(app, GEA::RELEASE, nx, ny)});
    bool rotateOk = false;
    std::snprintf(detail, sizeof detail, "no edit sent");
    if (handleOnScreen && sent.size() == 1) {
        json j = json::parse(sent[0]);
        if (j.value("type", "") == "edit" && j.value("id", "") == "1" && j.contains("facing_deg")) {
            double facing = j["facing_deg"].get<double>();
            rotateOk = std::min(facing, 360.0 - facing) <= 20.0;
            std::snprintf(detail, sizeof detail, "facing %.0f", facing);
        }
    }
    report.add(rotateOk, "edit rotate", detail);

    // Click on the aircraft (look at it first: it is 4 km north).
    sent.clear();
    lookAt(app, 13.406, 77.6835, 3000.0, -60.0);
    renderFor(app, 2.0);
    app.updateScene(nowSeconds());
    app.viewer().frame();
    bool aircraftOnScreen =
        app.objects().worldCenter("2", centre) && projectToWindow(app.viewer().getCamera(), centre, x, y);
    feed(app, {makeEvent(app, GEA::PUSH, x, y), makeEvent(app, GEA::RELEASE, x, y)});
    bool clickOk = aircraftOnScreen && sent.size() == 1 && sent[0] == makeSelected("2");
    report.add(clickOk, "select", sent.empty() ? "nothing sent" : sent[0]);

    // F11.
    sent.clear();
    feed(app, {makeEvent(app, GEA::KEYDOWN, 0, 0, GEA::KEY_F11)});
    report.add(sent.size() == 1 && sent[0] == makeKey("F11"), "key", sent.empty() ? "nothing sent" : sent[0]);
}
```

`flyTestScene` keeps the SUT state flowing only while it runs. The edit checks run after it, so the SUT's smoother holds its last pose and nothing moves.

3. In `runSelftest`, add the line `checkEdits(app, report, sent);` straight after `checkOverlays(app, report);`.

- [ ] **Step 5: Build and run the self-test**

Build, then run the self-test exactly as in Task 1, Step 12.

Expected, in addition to every earlier line:
- `OK    edit move  moved NNN m`;
- `OK    edit rotate  facing N` (within 20 of 0);
- `OK    select  {"id":"2","type":"selected"}`;
- `OK    key  {"key":"F11","type":"key"}`;
- `SELFTEST_OK frame_ms=...`;
- exit `0`.

If `edit rotate` reports a Move instead, the model covers the handle: log the pick result at the handle pixel and fix the handle size or the pick order. Don't loosen the check. If the terrain ray finds nothing, log the intersections' node names and check that every FlightCore group is named `fc3d-...`.

- [ ] **Step 6: Commit**

```bash
git add viewer3d/CMakeLists.txt viewer3d/src/edit.h viewer3d/src/edit.cpp viewer3d/src/app.h viewer3d/src/app.cpp viewer3d/src/selftest.cpp
git commit -m "feat(view3d): select, drag and rotate emitters in 3D with a ghost preview

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: The FlightCore end of the link (Python)

**Files:**
- Create:
  - `fgcore/view3d/__init__.py`;
  - `fgcore/view3d/link.py`;
  - `tests/fake_fc3d.py`;
  - `tests/check_view3d_link.py`.

**Interfaces:**
- Consumes: the protocol from Task 2, in particular the `ready` line `{"type":"ready","token","hwnd","version":"1"}`.
- Produces: `ViewerLink(command, start_timeout_ms=15000, quit_grace_ms=3000, env=None, parent=None)`, a `QObject`.
  - **Signals:**
    - `ready(int hwnd)`;
    - `message(dict)`;
    - `failed(str reason)`: it never became ready;
    - `stopped(bool closed_by_user)`: an exit nobody asked for, after `ready` (ruling 4).
  - **Methods:**
    - `start(extra_args: list[str])`;
    - `send(dict) -> bool`;
    - `stop()`;
    - `stop_blocking()`.
  - **Properties:** `running`, `is_ready`, `pid`.
  - **Module constants:** `START_TIMEOUT_MS = 15000`, `QUIT_GRACE_MS = 3000`, `PROTOCOL_VERSION = "1"`.

- [ ] **Step 1: Write the fake viewer**

`tests/fake_fc3d.py`:

```python
"""A stand-in for fc3d.exe in the Python checks. It speaks the viewer's
side of the 3D View protocol (docs/superpowers/plans/
2026-12-16-osgearth-3d-view-e1.md, Task 2) without drawing anything.

Started like the real viewer (--port N --token T, other flags ignored).
FAKE_FC3D_MODE picks its behaviour:
    ok          connect, send ready (hwnd 12345), read lines until quit, exit 0
    silent      never connect (FlightCore's start time-out must fire)
    badtoken    connect and send ready with a wrong token, then wait
    crash       send ready, then exit with code 3 after 0.5 s
    userclose   send ready, then exit 0 after 0.5 s (the user closed it)
    ignorequit  send ready, then ignore quit (FlightCore must kill it)
    chatty      send ready, then one of each viewer message, one bad line
                and one unknown type, then behave like ok
FAKE_FC3D_RECORD, when set, is a file each received line is appended to.
Exits 4 when FlightCore closes the connection (as fc3d.exe does)."""

import json
import os
import socket
import sys
import time


def send(sock: socket.socket, message: dict) -> None:
    """Writes one JSON line."""
    sock.sendall((json.dumps(message) + "\n").encode("utf-8"))


def main() -> int:
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    port, token = int(args["--port"]), args["--token"]
    mode = os.environ.get("FAKE_FC3D_MODE", "ok")
    record = os.environ.get("FAKE_FC3D_RECORD")
    if mode == "silent":
        time.sleep(60)
        return 0
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    if mode == "badtoken":
        send(sock, {"type": "ready", "token": "wrong", "hwnd": 1, "version": "1"})
        time.sleep(60)
        return 0
    send(sock, {"type": "ready", "token": token, "hwnd": 12345, "version": "1"})
    if mode in ("crash", "userclose"):
        time.sleep(0.5)
        return 3 if mode == "crash" else 0
    if mode == "chatty":
        send(sock, {"type": "selected", "id": "7"})
        send(sock, {"type": "edit", "id": "7", "lat": 13.1, "lon": 77.2})
        send(sock, {"type": "edit", "id": "7", "facing_deg": 90})
        send(sock, {"type": "key", "key": "F11"})
        send(sock, {"type": "camera_pose", "lat": 13.0, "lon": 77.0, "alt_m": 900.0, "heading_deg": 10.0,
                    "pitch_deg": -40.0, "range_m": 5000.0})
        sock.sendall(b"this is not json\n")
        send(sock, {"type": "mystery"})
    sock.settimeout(None)
    for line in sock.makefile("r", encoding="utf-8"):
        if record:
            with open(record, "a", encoding="utf-8") as f:
                f.write(line)
        message = json.loads(line)
        if message.get("type") == "quit" and mode != "ignorequit":
            return 0
    if mode == "ignorequit":
        time.sleep(60)
    return 4


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Write the failing check**

`tests/check_view3d_link.py`:

```python
"""Self-check of fgcore/view3d/link.py (sub-project E1, spec sections 5
and 8) against tests/fake_fc3d.py: a normal start, send and quit; the
start time-out; a connection with the wrong token; a crash; the user
closing the viewer; a viewer that ignores quit (killed by PID); viewer
messages in, bad lines skipped; stop_blocking. Run from the repository
root:

    python tests/check_view3d_link.py

Qt runs offscreen with no window. Prints VIEW3D_LINK_OK when every check
passes and stops at the first failing assert otherwise."""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from fgcore.view3d.link import ViewerLink  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_fc3d.py")
app = QCoreApplication.instance() or QCoreApplication([])


def wait_until(predicate, timeout_s: float) -> bool:
    """Runs the Qt event loop until predicate() is true or timeout_s passes."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


class Recorder:
    """Collects every signal one ViewerLink emits."""

    def __init__(self, link: ViewerLink):
        self.ready: list[int] = []
        self.messages: list[dict] = []
        self.failed: list[str] = []
        self.stopped: list[bool] = []
        link.ready.connect(self.ready.append)
        link.message.connect(self.messages.append)
        link.failed.connect(self.failed.append)
        link.stopped.connect(self.stopped.append)


def start(mode: str, record: str | None = None, **kwargs) -> tuple[ViewerLink, Recorder]:
    """A ViewerLink running the fake viewer in mode."""
    env = {"FAKE_FC3D_MODE": mode}
    if record:
        env["FAKE_FC3D_RECORD"] = record
    link = ViewerLink([sys.executable, FAKE], env=env, **kwargs)
    recorder = Recorder(link)
    link.start(["--log", "unused.log"])
    return link, recorder


tmp = tempfile.mkdtemp(prefix="view3d_link_")

# 1. Normal start: ready with the viewer's hwnd; a sent message arrives; stop
#    sends quit and the process ends with no stopped signal.
record = os.path.join(tmp, "ok.txt")
link, rec = start("ok", record)
assert wait_until(lambda: rec.ready, 10), "no ready from the fake viewer"
assert rec.ready == [12345] and link.is_ready and link.running and link.pid > 0
assert link.send({"type": "visible", "value": True})
pid = link.pid
link.stop()
assert wait_until(lambda: not link.running, 5), "viewer still running after quit"
assert rec.stopped == [] and rec.failed == []
lines = Path(record).read_text(encoding="utf-8").splitlines()
assert lines == ['{"type":"visible","value":true}', '{"type":"quit"}'], lines
assert not link.send({"type": "quit"}), "send after stop must refuse"
print("ok start/send/quit: pid", pid)

# 2. Silent viewer: the start time-out fires, the reason says so, the
#    process is killed.
link, rec = start("silent", start_timeout_ms=1500)
assert wait_until(lambda: rec.failed, 5), "no failure from the start time-out"
assert "did not answer within 1.5 s" in rec.failed[0], rec.failed
assert wait_until(lambda: not link.running, 5), "silent viewer not killed"
assert rec.ready == [] and rec.stopped == []
print("ok start time-out")

# 3. Wrong token: the connection is refused, never ready, then the time-out.
link, rec = start("badtoken", start_timeout_ms=1500)
assert wait_until(lambda: rec.failed, 5)
assert rec.ready == [] and not link.is_ready
assert wait_until(lambda: not link.running, 5)
print("ok wrong token refused")

# 4. Crash after ready: stopped(False).
link, rec = start("crash")
assert wait_until(lambda: rec.stopped, 10), "no stopped signal after a crash"
assert rec.ready == [12345] and rec.stopped == [False] and rec.failed == []
print("ok crash reported")

# 5. The user closes the viewer (exit 0 nobody asked for): stopped(True).
link, rec = start("userclose")
assert wait_until(lambda: rec.stopped, 10)
assert rec.stopped == [True]
print("ok closed by the user")

# 6. A viewer that ignores quit is killed after the grace period.
link, rec = start("ignorequit", quit_grace_ms=500)
assert wait_until(lambda: rec.ready, 10)
link.stop()
assert wait_until(lambda: not link.running, 5), "viewer that ignores quit was not killed"
assert rec.stopped == []
print("ok killed after quit grace")

# 7. Viewer messages arrive in order; the bad line is skipped; the unknown
#    type is still passed on (the controller ignores types it doesn't know).
link, rec = start("chatty")
assert wait_until(lambda: len(rec.messages) >= 6, 10), rec.messages
types = [m["type"] for m in rec.messages]
assert types == ["selected", "edit", "edit", "key", "camera_pose", "mystery"], types
link.stop()
assert wait_until(lambda: not link.running, 5)
print("ok messages in, bad line skipped")

# 8. stop_blocking returns only once the process is gone, even when the
#    viewer ignores quit.
link, rec = start("ignorequit", quit_grace_ms=500)
assert wait_until(lambda: rec.ready, 10)
t0 = time.monotonic()
link.stop_blocking()
assert not link.running and time.monotonic() - t0 < 4.0
print("ok stop_blocking")

print("VIEW3D_LINK_OK")
```

- [ ] **Step 3: Run it and see it fail**

Run: `python tests/check_view3d_link.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.view3d'`.

- [ ] **Step 4: Write the package marker and the link**

`fgcore/view3d/__init__.py`:

```python
"""FlightCore's 3D View (sub-project E1): the FlightCore side of the
offline osgEarth viewer fc3d.exe (viewer3d/). link.py runs the viewer
process and its 127.0.0.1 connection, models.py and beams.py turn
FlightCore data into what the viewer draws, scene_feed.py builds the
scene/state messages, panel.py and controller.py are the 3D View frame
in the main window. See docs/superpowers/specs/
2026-12-16-osgearth-3d-view-e1-design.md."""
```

`fgcore/view3d/link.py`:

```python
"""The 3D viewer process and its connection (spec sections 4, 5 and 8).

ViewerLink listens on 127.0.0.1 at a port the OS picks, makes a random
one-time token, and starts the viewer with --port and --token (plus any
extra arguments). The viewer connects back and its first line must be
{"type": "ready", "token": <the token>, "hwnd": <int>, ...}; any other
connection or first line is closed. After that every line is one JSON
message: incoming ones are emitted as message(dict), outgoing ones are
written by send(dict).

Failures, all reported once:
- no valid ready within start_timeout_ms (15 s): failed("...did not
  answer within 15 s"), and the process is killed;
- the process can't start, or exits before ready: failed(reason);
- after ready, an exit nobody asked for: stopped(True) when it exited
  with code 0 (the user closed the viewer's own window, plan ruling 4),
  stopped(False) for anything else (crash, lost connection).
stop() sends quit and kills that one process if it is still alive after
quit_grace_ms (3 s); an asked-for stop emits nothing."""

import json
import logging
import secrets

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer, QTcpSocket

logger = logging.getLogger(__name__)

START_TIMEOUT_MS = 15000
QUIT_GRACE_MS = 3000
PROTOCOL_VERSION = "1"
# A line longer than this without a newline is not the protocol: dropped.
_MAX_LINE_BYTES = 4 * 1024 * 1024


def _disconnect_all(signal) -> None:
    """Disconnects every slot from a Qt signal; a signal with none is
    fine (PySide6 raises or warns for that case, depending on version)."""
    try:
        signal.disconnect()
    except (RuntimeError, TypeError):
        pass


class ViewerLink(QObject):
    ready = Signal(int)
    message = Signal(dict)
    failed = Signal(str)
    stopped = Signal(bool)

    def __init__(self, command: list[str], start_timeout_ms: int = START_TIMEOUT_MS,
                 quit_grace_ms: int = QUIT_GRACE_MS, env: dict[str, str] | None = None, parent=None):
        """command is the program and its leading arguments ([fc3d.exe], or
        [python, fake_fc3d.py] in the checks); env adds environment
        variables for the viewer."""
        super().__init__(parent)
        self._command = list(command)
        self._start_timeout_ms = start_timeout_ms
        self._quit_grace_ms = quit_grace_ms
        self._env = dict(env or {})
        self._server: QTcpServer | None = None
        self._process: QProcess | None = None
        self._socket: QTcpSocket | None = None
        self._pending: dict[QTcpSocket, bytearray] = {}
        self._buffer = bytearray()
        self._token = ""
        self._is_ready = False
        self._stopping = False
        self._failed = False
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._on_start_timeout)
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._kill)

    @property
    def running(self) -> bool:
        """True while the viewer process exists."""
        return self._process is not None and self._process.state() != QProcess.NotRunning

    @property
    def is_ready(self) -> bool:
        """True from a valid ready line until the process ends."""
        return self._is_ready

    @property
    def pid(self) -> int:
        """The viewer's process id, 0 when there is none."""
        return int(self._process.processId()) if self._process is not None else 0

    def start(self, extra_args: list[str]) -> None:
        """Listens, makes the token and starts the viewer. Reports
        problems through failed(), never by raising (except when already
        running, a programming error)."""
        if self._process is not None:
            raise RuntimeError("ViewerLink.start: the viewer is already running")
        self._is_ready = self._stopping = self._failed = False
        self._buffer = bytearray()
        self._server = QTcpServer(self)
        if not self._server.listen(QHostAddress(QHostAddress.LocalHost), 0):
            reason = f"could not listen on 127.0.0.1: {self._server.errorString()}"
            self._server = None
            self.failed.emit(reason)
            return
        self._server.newConnection.connect(self._on_new_connection)
        self._token = secrets.token_hex(16)
        process = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        for key, value in self._env.items():
            environment.insert(key, value)
        process.setProcessEnvironment(environment)
        process.setStandardOutputFile(QProcess.nullDevice())
        process.setStandardErrorFile(QProcess.nullDevice())
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_process_error)
        self._process = process
        args = self._command[1:] + ["--port", str(self._server.serverPort()), "--token", self._token]
        args += list(extra_args)
        logger.info("3D View: starting %s on port %d", self._command[0], self._server.serverPort())
        process.start(self._command[0], args)
        self._start_timer.start(self._start_timeout_ms)

    def send(self, message: dict) -> bool:
        """Writes one compact JSON line to the viewer. False (nothing sent)
        before ready or after the connection is gone."""
        if self._socket is None or not self._is_ready or self._socket.state() != QTcpSocket.ConnectedState:
            return False
        line = json.dumps(message, separators=(",", ":")) + "\n"
        self._socket.write(line.encode("utf-8"))
        return True

    def stop(self) -> None:
        """Asks the viewer to quit, and kills that one process if it is
        still running after the quit grace period. Emits nothing."""
        if not self.running:
            self._close_network()
            return
        self._stopping = True
        self._start_timer.stop()
        if self.send({"type": "quit"}):
            self._socket.flush()
        self._kill_timer.start(self._quit_grace_ms)

    def stop_blocking(self) -> None:
        """stop(), then waits for the process to end, killing it after the
        grace period. For FlightCore's own shutdown, when no event loop
        will run afterwards."""
        if not self.running:
            self._close_network()
            return
        self.stop()
        if self._socket is not None:
            self._socket.waitForBytesWritten(500)
        process = self._process
        if not process.waitForFinished(self._quit_grace_ms):
            logger.warning("3D View: viewer (pid %d) ignored quit; killing it", self.pid)
            process.kill()
            process.waitForFinished(2000)

    # -- connection handling -----------------------------------------------

    def _on_new_connection(self) -> None:
        """Holds each new connection until its first line shows whether it
        is our viewer. Once one is accepted, any other is closed at once."""
        while self._server is not None and self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if self._is_ready:
                sock.abort()
                continue
            self._pending[sock] = bytearray()
            sock.readyRead.connect(lambda s=sock: self._on_pending_data(s))
            sock.disconnected.connect(lambda s=sock: self._pending.pop(s, None))

    def _on_pending_data(self, sock: QTcpSocket) -> None:
        """Checks a held connection's first line: a ready message with our
        token and an integer hwnd accepts it (and closes the server, so no
        one else can connect); anything else closes it."""
        buffer = self._pending.get(sock)
        if buffer is None or self._is_ready:
            return
        buffer += bytes(sock.readAll())
        if b"\n" not in buffer:
            if len(buffer) > _MAX_LINE_BYTES:
                self._pending.pop(sock, None)
                sock.abort()
            return
        line, _, rest = bytes(buffer).partition(b"\n")
        try:
            first = json.loads(line)
        except ValueError:
            first = None
        hwnd = first.get("hwnd") if isinstance(first, dict) else None
        if not (isinstance(first, dict) and first.get("type") == "ready" and first.get("token") == self._token
                and isinstance(hwnd, int) and not isinstance(hwnd, bool)):
            logger.warning("3D View: refused a connection without the right ready line")
            self._pending.pop(sock, None)
            sock.abort()
            return
        del self._pending[sock]
        _disconnect_all(sock.readyRead)
        for other in list(self._pending):
            other.abort()
        self._pending.clear()
        self._socket = sock
        self._buffer = bytearray(rest)
        sock.readyRead.connect(self._on_data)
        sock.disconnected.connect(self._on_socket_lost)
        self._server.close()
        self._is_ready = True
        self._start_timer.stop()
        if first.get("version") != PROTOCOL_VERSION:
            logger.warning("3D View: viewer speaks protocol %r, FlightCore %r", first.get("version"),
                           PROTOCOL_VERSION)
        logger.info("3D View: viewer ready (pid %d, window %#x)", self.pid, hwnd)
        self.ready.emit(hwnd)
        self._drain_lines()

    def _on_data(self) -> None:
        """Appends received bytes and emits every complete line."""
        if self._socket is None:
            return
        self._buffer += bytes(self._socket.readAll())
        self._drain_lines()

    def _drain_lines(self) -> None:
        """Emits message(dict) for each complete line holding a JSON object
        with a string type; logs and skips anything else."""
        while b"\n" in self._buffer:
            line, _, rest = bytes(self._buffer).partition(b"\n")
            self._buffer = bytearray(rest)
            try:
                message = json.loads(line)
            except ValueError:
                message = None
            if isinstance(message, dict) and isinstance(message.get("type"), str):
                self.message.emit(message)
            else:
                logger.warning("3D View: skipped a bad line from the viewer: %r", line[:200])
        if len(self._buffer) > _MAX_LINE_BYTES:
            logger.warning("3D View: dropped %d bytes without a line end", len(self._buffer))
            self._buffer = bytearray()

    def _on_socket_lost(self) -> None:
        """The connection closed. The viewer exits on its own when it
        loses the link; if it hasn't after the grace period, it is killed."""
        if self.running and not self._stopping:
            logger.warning("3D View: connection to the viewer lost")
            self._kill_timer.start(self._quit_grace_ms)

    # -- process handling ----------------------------------------------------

    def _on_start_timeout(self) -> None:
        if not self._is_ready:
            self._fail(f"the viewer did not answer within {self._start_timeout_ms / 1000:g} s")

    def _fail(self, reason: str) -> None:
        """Reports a failed start once, kills the process and closes the
        network side."""
        if self._failed:
            return
        self._failed = True
        self._stopping = True
        self._start_timer.stop()
        logger.error("3D View did not start: %s", reason)
        self._kill()
        self._close_network()
        self.failed.emit(reason)

    def _kill(self) -> None:
        """Kills our viewer process (only that one PID), if still running."""
        if self.running:
            logger.warning("3D View: killing viewer pid %d", self.pid)
            self._process.kill()

    def _on_process_error(self, error) -> None:
        """QProcess could not start the program at all (finished never
        comes for that case)."""
        if error == QProcess.FailedToStart:
            reason = f"could not start {self._command[0]}: {self._process.errorString()}"
            self._process = None
            self._fail(reason)

    def _on_finished(self, exit_code: int, exit_status) -> None:
        """The process ended: tidy up, then report it unless it was asked
        for or already reported."""
        self._kill_timer.stop()
        self._start_timer.stop()
        was_ready, asked, already_failed = self._is_ready, self._stopping, self._failed
        self._close_network()
        if self._process is not None:
            self._process.deleteLater()
        self._process = None
        self._is_ready = False
        logger.info("3D View: viewer exited with code %d", exit_code)
        if asked or already_failed:
            return
        if not was_ready:
            self._failed = True
            self.failed.emit(f"the viewer exited before it was ready (exit code {exit_code})")
            return
        self.stopped.emit(exit_status == QProcess.NormalExit and exit_code == 0)

    def _close_network(self) -> None:
        """Closes the server, the accepted connection and any held one."""
        for sock in list(self._pending):
            sock.abort()
        self._pending.clear()
        if self._socket is not None:
            _disconnect_all(self._socket.disconnected)
            self._socket.abort()
            self._socket.deleteLater()
            self._socket = None
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
```

- [ ] **Step 5: Run the check**

Run: `python tests/check_view3d_link.py`

Expected: eight `ok ...` lines, then `VIEW3D_LINK_OK`. Check with `tasklist` that no `python.exe` started by the check is left running. Only the checks' own fake viewers should ever appear there, and the check stops them all.

- [ ] **Step 6: Check it against the real viewer too**

Write a scratchpad script, not committed. It starts `ViewerLink(["<worktree>/viewer3d/bin/fc3d.exe"])` with `["--data-root", "<worktree>", "--dted-dir", "<main>/terrain_data/dted", "--log", "%TEMP%/fc3d_link.log"]`, waits for `ready`, prints the hwnd, then calls `stop()` and waits until it is no longer `running`.

Expected:
- a non-zero hwnd within 5 s;
- the process ends within 3 s, with no `failed` and no `stopped` signal;
- the log ends with `quit received`.

- [ ] **Step 7: Commit**

```bash
git add fgcore/view3d/__init__.py fgcore/view3d/link.py tests/fake_fc3d.py tests/check_view3d_link.py
git commit -m "feat(view3d): FlightCore-side viewer link with token, time-outs and kill-by-PID

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: What FlightCore sends: models, beams, scene and state (Python)

**Files:**
- Create:
  - `fgcore/view3d/models.py`;
  - `fgcore/view3d/beams.py`;
  - `fgcore/view3d/scene_feed.py`;
  - `tests/check_view3d_feed.py`.

**Interfaces:**
- Consumes:
  - **`fgcore.los.attachment_detection`:** `EndState`, `fov_wedge`, `beam_direction`, `scan_coverage`, `is_pattern_antenna`, `is_scanning`, `antenna_frequency_mhz`, `boresight_elevation`, `sensor_boresight`, `AttachmentReadout`;
  - **`fgcore.antennas.patterns`:** `beamwidths_deg`;
  - **`fgcore.attachments.model`:** `Attachment`, `AttachmentType`, `FOV_CONIC`;
  - **`fgcore.mapping.models`:** `MapMarker`, `MarkerKind`.
- Produces:
  - **`models.py`:**
    - `resolve_model(path, fg_root) -> dict | None`, returning `{"path","x_m","y_m","z_m","heading_deg","pitch_deg","roll_deg"}`;
    - `sut_model(aircraft_id, fg_root, extra_dir) -> dict | None`.
  - **`beams.py`:**
    - `beam_shapes(owner_id, attachment, observer, now_s, ref_az_el, antenna, radius_m) -> list[dict]`;
    - `RADAR_COLOUR`, `SENSOR_COLOUR`.
  - **`scene_feed.py`:**
    - the dataclasses `SceneInputs`, `StateInputs`, `SutState`;
    - `build_scene(SceneInputs) -> dict`, `build_state(StateInputs) -> dict`;
    - `access_entries(readouts, attachments_by_owner) -> list[dict]`;
    - `route_points(latlons, alt_m)`, `sut_route_alt_m(altitude_ft)`;
    - `validate_edit(message, markers_by_id) -> tuple[int, dict]`, which raises `EditRejected`;
    - `scene_text(scene) -> str`;
    - the constants `KIND_NAMES`, `EDITABLE_KINDS`, `DEFAULT_LAYERS`.

- [ ] **Step 1: Write the failing check**

`tests/check_view3d_feed.py`:

```python
"""Self-check of what FlightCore sends the 3D viewer (sub-project E1,
spec sections 4 to 7 and 9): model resolving (plain .ac, FlightGear XML
wrappers with offsets, nested wrappers, the launched aircraft's
-set.xml), the 3D beam volumes, the scene and state messages field by
field, access entries, edit validation and the 2 ms state budget. Run
from the repository root:

    python tests/check_view3d_feed.py

Pure functions only: no Qt, no database. Prints VIEW3D_FEED_OK when every
check passes and stops at the first failing assert otherwise."""

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fgcore.attachments.model import (  # noqa: E402
    FOV_RECTANGULAR, POINT_FIXED, Attachment, AttachmentType, RadarSettings, SensorSettings,
    default_radar_antenna, sector_antenna,
)
from fgcore.los.attachment_detection import AttachmentReadout, EndState  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.view3d.beams import RADAR_COLOUR, SENSOR_COLOUR, beam_shapes  # noqa: E402
from fgcore.view3d.models import resolve_model, sut_model  # noqa: E402
from fgcore.view3d.scene_feed import (  # noqa: E402
    DEFAULT_LAYERS, EditRejected, SceneInputs, StateInputs, SutState, access_entries, build_scene, build_state,
    route_points, scene_text, sut_route_alt_m, validate_edit,
)

FG_ROOT = r"D:\Project jaitra\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1"

# -- 1. Model resolving (spec section 4) ---------------------------------------

tmp = Path(tempfile.mkdtemp(prefix="view3d_feed_"))
(tmp / "Models").mkdir()
(tmp / "Models" / "plane.ac").write_text("AC3Db\n", encoding="utf-8")
(tmp / "Models" / "plane.xml").write_text(
    "<PropertyList><path>plane.ac</path><offsets><x-m>1.5</x-m><z-m>-0.5</z-m>"
    "<heading-deg>180</heading-deg><pitch-deg>-3</pitch-deg></offsets>"
    "<model><offsets><x-m>99</x-m></offsets></model></PropertyList>", encoding="utf-8")
(tmp / "Models" / "outer.xml").write_text(
    "<PropertyList><path>plane.xml</path><offsets><y-m>2</y-m></offsets></PropertyList>", encoding="utf-8")

plain = resolve_model(str(tmp / "Models" / "plane.ac"), "")
assert plain == {"path": (tmp / "Models" / "plane.ac").as_posix(), "x_m": 0.0, "y_m": 0.0, "z_m": 0.0,
                 "heading_deg": 0.0, "pitch_deg": 0.0, "roll_deg": 0.0}, plain
wrapped = resolve_model("Models/plane.xml", str(tmp))  # relative to FG_ROOT
assert wrapped["path"] == (tmp / "Models" / "plane.ac").as_posix()
# Only the wrapper's own top-level <offsets> count, not a sub-model's.
assert (wrapped["x_m"], wrapped["y_m"], wrapped["z_m"]) == (1.5, 0.0, -0.5), wrapped
assert (wrapped["heading_deg"], wrapped["pitch_deg"], wrapped["roll_deg"]) == (180.0, -3.0, 0.0), wrapped
nested = resolve_model(str(tmp / "Models" / "outer.xml"), "")
assert nested["path"] == wrapped["path"] and nested["x_m"] == 1.5 and nested["y_m"] == 2.0, nested
assert resolve_model("", str(tmp)) is None
assert resolve_model("Models/missing.xml", str(tmp)) is None
assert resolve_model(str(tmp / "Models" / "nothing.ac"), "") is None
if os.path.isdir(FG_ROOT):
    f15 = resolve_model("Models/Aircraft/F-15-lowpoly.xml", FG_ROOT)
    assert f15 is not None and f15["path"].endswith("Models/Aircraft/F-15-lowpoly.ac"), f15
    c172 = sut_model("c172p", FG_ROOT, "")
    assert c172 is not None and c172["path"].endswith("c172p/Models/c172-common.ac"), c172
    assert c172["pitch_deg"] == -3.0, c172
    assert sut_model("no-such-aircraft", FG_ROOT, "") is None
    print("ok real FlightGear models:", f15["path"], c172["path"])
print("ok model resolving")

# -- 2. Beam volumes (plan ruling 1) -------------------------------------------

ground = EndState(13.0, 77.0, 900.0, None, False)
airborne = EndState(13.0, 77.0, 3000.0, 90.0, True)

rotating = Attachment(AttachmentType.RADAR, "Search", radar=RadarSettings(
    preset_id="Long-range search radar", antenna=default_radar_antenna()), id=11, owner_marker_id=5)
shapes = beam_shapes("5", rotating, ground, 2.5, None, None, 50000.0)
assert len(shapes) == 2, shapes
cone, coverage = shapes
assert cone == {"owner_id": "5", "attachment_id": 11, "shape": "cone", "faint": False, "az_deg": 90.0,
                "half_az_deg": 1.5, "el_deg": 0.0, "half_el_deg": 1.5, "range_m": 50000.0,
                "colour": RADAR_COLOUR}, cone
assert coverage["shape"] == "sector" and coverage["faint"] and coverage["az_deg"] == 0.0
assert coverage["half_az_deg"] == 180.0 and coverage["half_el_deg"] == 1.5

sector = Attachment(AttachmentType.RADAR, "Sector", radar=RadarSettings(
    preset_id="Long-range search radar", antenna=sector_antenna(30.0, 60.0)), id=12, owner_marker_id=5)
(wedge,) = beam_shapes("5", sector, ground, 0.0, None, None, 40000.0)
assert (wedge["shape"], wedge["az_deg"], wedge["half_az_deg"], wedge["el_deg"], wedge["half_el_deg"]) == (
    "sector", 30.0, 30.0, 45.0, 45.0), wedge
all_round = Attachment(AttachmentType.RADAR, "Round", radar=RadarSettings(preset_id="Long-range search radar"),
                       id=13, owner_marker_id=5)
assert beam_shapes("5", all_round, ground, 0.0, None, None, 40000.0) == []

conic = Attachment(AttachmentType.SENSOR, "EO", sensor=SensorSettings(
    cone_half_angle_deg=20.0, pointing=POINT_FIXED, fixed_az_deg=10.0, fixed_el_deg=5.0), id=14, owner_marker_id=6)
(eo,) = beam_shapes("6", conic, airborne, 0.0, None, None, 20000.0)
# On an aircraft a fixed azimuth is nose-relative: heading 90 + 10.
assert (eo["shape"], eo["az_deg"], eo["el_deg"], eo["half_az_deg"], eo["colour"]) == (
    "cone", 100.0, 5.0, 20.0, SENSOR_COLOUR), eo
box = Attachment(AttachmentType.SENSOR, "IR", sensor=SensorSettings(
    fov_shape=FOV_RECTANGULAR, horizontal_half_angle_deg=15.0, vertical_half_angle_deg=8.0, pointing=POINT_FIXED),
    id=15, owner_marker_id=6)
(ir,) = beam_shapes("6", box, ground, 0.0, None, None, 20000.0)
assert (ir["shape"], ir["half_az_deg"], ir["half_el_deg"]) == ("sector", 15.0, 8.0), ir
sphere = Attachment(AttachmentType.SENSOR, "All", sensor=SensorSettings(pointing=POINT_FIXED), id=16,
                    owner_marker_id=6)
assert beam_shapes("6", sphere, ground, 0.0, None, None, 20000.0) == []
targeted = Attachment(AttachmentType.SENSOR, "Track", sensor=SensorSettings(cone_half_angle_deg=5.0), id=17,
                      owner_marker_id=6)
assert beam_shapes("6", targeted, ground, 0.0, None, None, 20000.0) == []  # no target known
(tracked,) = beam_shapes("6", targeted, ground, 0.0, (200.0, 12.0), None, 20000.0)
assert (tracked["az_deg"], tracked["el_deg"]) == (200.0, 12.0)
print("ok beam volumes")

# -- 3. The scene message (spec section 5) -------------------------------------

markers = [
    MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.1, 77.2, range_km=40.0, mast_height_agl_m=12.0,
              facing_deg=45.0, id=5),
    MapMarker(MarkerKind.EMITTER_AIRBORNE, "Bandit", 13.3, 77.4, range_km=30.0, id=6),
    MapMarker(MarkerKind.EMITTER_MARINE, "Boat", 12.9, 74.6, id=7),
    MapMarker(MarkerKind.EMITTER_SHIP, "Frigate", 12.8, 74.5, range_km=60.0, facing_deg=None, id=8),
]
radar_model = {"path": "C:/m/radar.ac", "x_m": 0.0, "y_m": 0.0, "z_m": 0.0, "heading_deg": 0.0,
               "pitch_deg": 0.0, "roll_deg": 0.0}
inputs = SceneInputs(
    markers=markers, models={5: radar_model, 6: None, 7: None, 8: None}, sut_name="SUT - c172p",
    sut_model=None, routes=[("sut", [(13.0, 77.0, 1524.0), (13.1, 77.1, 1524.0)]), ("6", [(13.0, 77.0, 3000.0)])],
    basemap="C:/fc/fgcore/data/tile_cache", labels_dir=None, layers=dict(DEFAULT_LAYERS), trail_seconds=300.0,
    default_mast_height_m=10.0,
)
scene = build_scene(inputs)
assert scene["type"] == "scene"
assert set(scene) == {"type", "objects", "routes", "basemap", "labels_dir", "layers", "trail_seconds"}
ids = [o["id"] for o in scene["objects"]]
assert ids == ["sut", "5", "6", "7", "8"], ids
keys = {"id", "kind", "name", "lat", "lon", "alt_m", "mast_height_m", "facing_deg", "range_m", "model", "editable"}
assert all(set(o) == keys for o in scene["objects"])
sut_obj, sam, bandit, boat, frigate = scene["objects"]
assert sut_obj["kind"] == "sut" and sut_obj["lat"] is None and not sut_obj["editable"]
assert (sam["kind"], sam["lat"], sam["lon"], sam["mast_height_m"], sam["facing_deg"], sam["range_m"]) == (
    "facility", 13.1, 77.2, 12.0, 45.0, 40000.0)
assert sam["model"] == radar_model and sam["editable"]
assert bandit["kind"] == "aircraft" and bandit["lat"] is None and not bandit["editable"]
assert boat["kind"] == "marine" and boat["mast_height_m"] == 10.0 and boat["range_m"] is None and boat["editable"]
assert frigate["kind"] == "ship" and frigate["facing_deg"] == 0.0
assert scene["routes"] == [{"owner_id": "sut", "points": [{"lat": 13.0, "lon": 77.0, "alt_m": 1524.0},
                                                          {"lat": 13.1, "lon": 77.1, "alt_m": 1524.0}]}]
assert scene["layers"] == DEFAULT_LAYERS and scene["layers"]["rings"] == "off" and not scene["layers"]["edit"]
assert scene_text(scene) == scene_text(json.loads(json.dumps(scene)))  # stable text for change detection
assert route_points([(13.0, 77.0)], 100.0) == [(13.0, 77.0, 100.0)]
assert sut_route_alt_m(5240.0) == 5000.0 * 0.3048 and sut_route_alt_m(5260.0) == 5500.0 * 0.3048
print("ok scene message")

# -- 4. The state message ------------------------------------------------------

state = build_state(StateInputs(
    t=12.5, sut=SutState(13.0, 77.0, 1500.0, 270.0, 3.0, -15.0),
    airborne={6: {"lat": 13.3, "lon": 77.4, "altitude_ft": 10000.0, "heading_deg": 90.0, "pitch_deg": 2.0,
                  "bank_deg": 25.0}},
    beams=[cone], access=[],
))
assert set(state) == {"type", "t", "moving", "beams", "access"} and state["type"] == "state" and state["t"] == 12.5
sut_pose, bandit_pose = state["moving"]
assert sut_pose == {"id": "sut", "lat": 13.0, "lon": 77.0, "alt_m": 1500.0, "heading_deg": 270.0,
                    "pitch_deg": 3.0, "roll_deg": -15.0}, sut_pose
assert bandit_pose == {"id": "6", "lat": 13.3, "lon": 77.4, "alt_m": 3048.0, "heading_deg": 90.0,
                       "pitch_deg": 2.0, "roll_deg": 25.0}, bandit_pose
assert state["beams"] == [cone]
assert build_state(StateInputs(t=0.0, sut=None, airborne={}, beams=[], access=[]))["moving"] == []
print("ok state message")

# -- 5. Access entries ---------------------------------------------------------

readouts = {11: AttachmentReadout(0.87, -80.0, True, True, "detected"),
            14: AttachmentReadout(None, None, None, False, "no line of sight")}
by_owner = {5: [rotating], 6: [conic], None: [Attachment(AttachmentType.RADAR, "Own", id=99)]}
assert access_entries(readouts, by_owner) == [
    {"emitter_id": "5", "attachment_id": 11, "target_id": "sut", "detected": True, "pd": 0.87},
    {"emitter_id": "6", "attachment_id": 14, "target_id": "sut", "detected": False, "pd": None},
]
print("ok access entries")

# -- 6. Edit validation (spec section 5: nothing from the viewer is trusted) --

by_id = {m.id: m for m in markers}
assert validate_edit({"type": "edit", "id": "5", "lat": 13.2, "lon": 77.3}, by_id) == (5, {"lat": 13.2, "lon": 77.3})
assert validate_edit({"type": "edit", "id": "7", "facing_deg": 370.0}, by_id) == (7, {"facing_deg": 10.0})
for bad in (
    {"type": "edit", "id": "99", "lat": 13.0, "lon": 77.0},          # unknown
    {"type": "edit", "id": "6", "lat": 13.0, "lon": 77.0},           # aircraft: not editable
    {"type": "edit", "id": "sut", "facing_deg": 10.0},               # the SUT
    {"type": "edit", "id": "5", "lat": 91.0, "lon": 77.0},           # off the Earth
    {"type": "edit", "id": "5", "lat": 13.0, "lon": 181.0},
    {"type": "edit", "id": "5", "lat": True, "lon": 77.0},           # a bool is not a number
    {"type": "edit", "id": "5", "facing_deg": float("nan")},
    {"type": "edit", "id": "5"},                                     # nothing to change
    {"type": "edit", "id": 5, "facing_deg": 10.0},                   # id must be a string
):
    try:
        validate_edit(bad, by_id)
    except EditRejected:
        continue
    raise AssertionError(f"accepted a bad edit: {bad}")
print("ok edit validation")

# -- 7. The 2 ms state budget (spec section 9) ---------------------------------
# A full tick's worth: 64 rotating radars' beams computed and a state with
# the SUT, 64 aircraft, 128 beams and 64 access entries built and turned
# into JSON text.

radars = [Attachment(AttachmentType.RADAR, f"R{i}", radar=RadarSettings(
    preset_id="Long-range search radar", antenna=default_radar_antenna()), id=1000 + i, owner_marker_id=i)
    for i in range(64)]
airborne_states = {i: {"lat": 13.0 + i * 0.01, "lon": 77.0, "altitude_ft": 9000.0, "heading_deg": 10.0,
                       "pitch_deg": 0.0, "bank_deg": 0.0} for i in range(64)}
runs = 200
start = time.perf_counter()
for n in range(runs):
    beams = []
    for i, radar in enumerate(radars):
        beams += beam_shapes(str(i), radar, ground, n * 0.1, None, None, 40000.0)
    access = [{"emitter_id": str(i), "attachment_id": 1000 + i, "target_id": "sut", "detected": i % 2 == 0,
               "pd": 0.5} for i in range(64)]
    message = build_state(StateInputs(t=n * 0.1, sut=SutState(13.0, 77.0, 1500.0, 0.0, 0.0, 0.0),
                                      airborne=airborne_states, beams=beams, access=access))
    json.dumps(message, separators=(",", ":"))
per_tick_ms = (time.perf_counter() - start) * 1000.0 / runs
print(f"state tick: {per_tick_ms:.3f} ms (budget 2 ms)")
assert per_tick_ms <= 2.0, per_tick_ms

print("VIEW3D_FEED_OK")
```

- [ ] **Step 2: Run it and see it fail**

Run: `python tests/check_view3d_feed.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.view3d.beams'`.

- [ ] **Step 3: Write the model resolver**

`fgcore/view3d/models.py`:

```python
"""Which 3D model file the viewer loads for each object (spec section 4).

FlightGear models are an .ac file, or a FlightGear XML wrapper
(<PropertyList> with a <path> to the .ac, or to another wrapper, and an
<offsets> block placing it in the aircraft frame). The viewer gets the
final .ac path plus the summed offsets of the wrappers' own top-level
<offsets> blocks. Animations, sub-models (<model> children) and their
offsets are ignored: E1 draws the static model.

Paths in a wrapper are relative to the wrapper's own folder first, then
to FG_ROOT, as FlightGear resolves them. Everything is read from local
files only and cached, since the same few models are asked for on every
scene rebuild."""

import logging
import os
import xml.etree.ElementTree as ET
from functools import lru_cache

logger = logging.getLogger(__name__)

_MAX_WRAPPER_DEPTH = 3
_OFFSET_TAGS = (("x_m", "x-m"), ("y_m", "y-m"), ("z_m", "z-m"), ("heading_deg", "heading-deg"),
                ("pitch_deg", "pitch-deg"), ("roll_deg", "roll-deg"))


def _zero_offsets() -> dict:
    return {key: 0.0 for key, _tag in _OFFSET_TAGS}


def _read_offsets(root: ET.Element) -> dict:
    """The wrapper's top-level <offsets> values (missing or unreadable
    ones count as 0)."""
    offsets = _zero_offsets()
    block = root.find("offsets")
    if block is None:
        return offsets
    for key, tag in _OFFSET_TAGS:
        text = block.findtext(tag)
        try:
            offsets[key] = float(text) if text is not None else 0.0
        except ValueError:
            logger.warning("3D View: bad <%s> %r in a model wrapper", tag, text)
    return offsets


def _find(path: str, base_dir: str, fg_root: str) -> str | None:
    """path as an existing file: absolute as given, else relative to
    base_dir, else relative to fg_root."""
    if os.path.isabs(path):
        return path if os.path.isfile(path) else None
    for folder in (base_dir, fg_root):
        if folder:
            candidate = os.path.normpath(os.path.join(folder, path))
            if os.path.isfile(candidate):
                return candidate
    return None


def _resolve_file(path: str, fg_root: str, depth: int) -> dict | None:
    """An existing model file's result: an XML wrapper is followed (its
    offsets added to the inner result), anything else is the model."""
    if not path.lower().endswith(".xml"):
        return {"path": path.replace("\\", "/"), **_zero_offsets()}
    if depth >= _MAX_WRAPPER_DEPTH:
        logger.warning("3D View: model wrappers nested too deep at %s", path)
        return None
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as error:
        logger.warning("3D View: can't read model wrapper %s: %s", path, error)
        return None
    inner = (root.findtext("path") or "").strip()
    found = _find(inner, os.path.dirname(path), fg_root) if inner else None
    if found is None:
        logger.warning("3D View: model wrapper %s names a missing model %r", path, inner)
        return None
    result = _resolve_file(found, fg_root, depth + 1)
    if result is None:
        return None
    own = _read_offsets(root)
    return {"path": result["path"], **{key: result[key] + own[key] for key in own}}


@lru_cache(maxsize=256)
def resolve_model(path: str, fg_root: str) -> dict | None:
    """The model to draw for path (absolute, or relative to fg_root), as
    {"path", "x_m", "y_m", "z_m", "heading_deg", "pitch_deg", "roll_deg"}
    with forward slashes in path. None when path is empty or nothing
    readable is found (the viewer then draws a coloured marker)."""
    if not path:
        return None
    found = _find(path, "", fg_root)
    if found is None:
        logger.warning("3D View: model not found: %s", path)
        return None
    return _resolve_file(found, fg_root, 0)


def _set_files(aircraft_id: str, fg_root: str, extra_dir: str) -> list[str]:
    """Every <aircraft_id>-set.xml under fg_root/Aircraft/*/ and
    extra_dir/*/ (FlightGear's own aircraft layout)."""
    found = []
    for base in (os.path.join(fg_root, "Aircraft") if fg_root else "", extra_dir):
        if not base or not os.path.isdir(base):
            continue
        for folder in sorted(os.listdir(base)):
            candidate = os.path.join(base, folder, f"{aircraft_id}-set.xml")
            if os.path.isfile(candidate):
                found.append(candidate)
    return found


def _model_path_in(set_file: str, depth: int = 0) -> str | None:
    """sim/model/path from a -set.xml, following its PropertyList
    include= files (the c172p keeps it in c172p-main.xml). The file's
    own value wins over an included one's."""
    try:
        root = ET.parse(set_file).getroot()
    except (ET.ParseError, OSError):
        return None
    own = root.findtext("sim/model/path")
    if own:
        return own.strip()
    include = root.get("include")
    if include and depth < _MAX_WRAPPER_DEPTH:
        return _model_path_in(os.path.join(os.path.dirname(set_file), include), depth + 1)
    return None


@lru_cache(maxsize=16)
def sut_model(aircraft_id: str, fg_root: str, extra_dir: str) -> dict | None:
    """The launched aircraft's model: its -set.xml's sim/model/path,
    resolved like resolve_model. The path is relative to FG_ROOT
    ("Aircraft/c172p/Models/c172p.xml"); for an aircraft outside FG_ROOT
    the "Aircraft/<folder>/" part is mapped to its own folder."""
    if not aircraft_id:
        return None
    for set_file in _set_files(aircraft_id, fg_root, extra_dir):
        model_path = _model_path_in(set_file)
        if not model_path:
            continue
        candidates = [model_path]
        parts = model_path.replace("\\", "/").split("/", 2)
        if len(parts) == 3 and parts[0] == "Aircraft":
            candidates.append(os.path.join(os.path.dirname(set_file), parts[2]))
        for candidate in candidates:
            result = resolve_model(candidate, fg_root)
            if result is not None:
                return result
    logger.warning("3D View: no model found for aircraft %r", aircraft_id)
    return None
```

- [ ] **Step 4: Write the beam volumes**

`fgcore/view3d/beams.py`:

```python
"""The 3D beam volumes (plan ruling 1): the same attachment maths the 2D
map's wedges use (fov_wedge, beam_direction, scan_coverage,
sensor_boresight, beamwidths_deg), extended with elevation, as the
viewer's state.beams entries.

Per enabled attachment:
- radar with a sector antenna narrower than all-round: a "sector" of
  that width, from the horizon to the zenith (centre elevation 45, half
  45), as the 2D wedge but in 3D;
- radar with a pattern antenna: a "cone" of its -3 dB beamwidths where
  the beam points now (nothing when the beam is all-round or its target
  is unknown), plus for a rotating or sector-scanning beam a faint
  "sector" over its whole scan at the beam's elevation;
- sensor: a "cone" of its half angle (rectangular: a "sector" of its
  horizontal by vertical half angles) along its boresight; nothing for a
  180 degree cone or an unknown boresight.
Cones wider than 89.9 degrees are drawn at 89.9 (a wider "cone" isn't a
cone)."""

from fgcore.antennas.patterns import beamwidths_deg
from fgcore.attachments.model import FOV_CONIC, Attachment, AttachmentType, AntennaSettings
from fgcore.los.attachment_detection import (
    EndState, antenna_frequency_mhz, beam_direction, boresight_elevation, fov_wedge, is_pattern_antenna,
    is_scanning, scan_coverage, sensor_boresight,
)

RADAR_COLOUR = [0.95, 0.3, 0.25]
SENSOR_COLOUR = [0.3, 0.85, 0.55]
_MAX_CONE_HALF_DEG = 89.9
# A sector antenna covers the sky above its sector: horizon (0) to zenith (90).
_SECTOR_EL_CENTRE_DEG = 45.0
_SECTOR_EL_HALF_DEG = 45.0


def _shape(owner_id: str, attachment_id: int, shape: str, faint: bool, az: float, half_az: float, el: float,
           half_el: float, range_m: float, colour: list[float]) -> dict:
    """One state.beams entry, angles rounded to 0.001 degree."""
    return {"owner_id": owner_id, "attachment_id": attachment_id, "shape": shape, "faint": faint,
            "az_deg": round(az % 360.0, 3), "half_az_deg": round(half_az, 3), "el_deg": round(el, 3),
            "half_el_deg": round(half_el, 3), "range_m": float(range_m), "colour": colour}


def _radar_shapes(owner_id: str, attachment: Attachment, observer: EndState, now_s: float,
                  ref_az_el: tuple[float, float] | None, antenna: AntennaSettings | None, radius_m: float) -> list[dict]:
    """A radar's volumes (see the module docstring). antenna is the
    resolved antenna (None: the radar's own embedded antenna)."""
    settings = attachment.radar
    resolved = antenna if antenna is not None else settings.antenna
    if not is_pattern_antenna(resolved):
        wedge = fov_wedge(attachment, observer, now_s, ref_az_el, antenna)
        if wedge is None:
            return []
        return [_shape(owner_id, attachment.id, "sector", False, wedge[0], wedge[1], _SECTOR_EL_CENTRE_DEG,
                       _SECTOR_EL_HALF_DEG, radius_m, RADAR_COLOUR)]
    try:
        direction = beam_direction(resolved, observer, now_s, ref_az_el)
        az_bw, el_bw = beamwidths_deg(resolved, antenna_frequency_mhz(settings, resolved))
    except (ValueError, OverflowError, ZeroDivisionError):
        return []  # values the pattern maths can't take: the 2D map draws nothing either
    shapes = []
    if direction is not None and az_bw < 360.0:
        shapes.append(_shape(owner_id, attachment.id, "cone", False, direction[0],
                             min(az_bw / 2.0, _MAX_CONE_HALF_DEG), direction[1],
                             min(el_bw / 2.0, _MAX_CONE_HALF_DEG), radius_m, RADAR_COLOUR))
    if is_scanning(resolved):
        coverage = scan_coverage(resolved, observer)
        if coverage is not None:
            shapes.append(_shape(owner_id, attachment.id, "sector", True, coverage[0], coverage[1],
                                 boresight_elevation(resolved), min(el_bw / 2.0, 90.0), radius_m, RADAR_COLOUR))
    return shapes


def _sensor_shapes(owner_id: str, attachment: Attachment, observer: EndState, now_s: float,
                   ref_az_el: tuple[float, float] | None, radius_m: float) -> list[dict]:
    """A sensor's field of view (see the module docstring)."""
    settings = attachment.sensor
    boresight = sensor_boresight(attachment, observer, now_s, ref_az_el)
    if boresight is None:
        return []
    az, el = boresight
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return []
        half = min(settings.cone_half_angle_deg, _MAX_CONE_HALF_DEG)
        return [_shape(owner_id, attachment.id, "cone", False, az, half, el, half, radius_m, SENSOR_COLOUR)]
    return [_shape(owner_id, attachment.id, "sector", False, az, settings.horizontal_half_angle_deg, el,
                   settings.vertical_half_angle_deg, radius_m, SENSOR_COLOUR)]


def beam_shapes(owner_id: str, attachment: Attachment, observer: EndState, now_s: float,
                ref_az_el: tuple[float, float] | None, antenna: AntennaSettings | None,
                radius_m: float) -> list[dict]:
    """Every state.beams entry for one attachment on its owner (owner_id
    "sut" or the marker id) at observer, at FlightCore's simulation time
    now_s. ref_az_el is its track or targeted target's direction (None when
    unknown); radius_m is how far the volume reaches. Disabled attachments
    and types other than radar and sensor give []."""
    if not attachment.enabled or attachment.id is None:
        return []
    if attachment.type is AttachmentType.RADAR:
        return _radar_shapes(owner_id, attachment, observer, now_s, ref_az_el, antenna, radius_m)
    if attachment.type is AttachmentType.SENSOR:
        return _sensor_shapes(owner_id, attachment, observer, now_s, ref_az_el, radius_m)
    return []
```

- [ ] **Step 5: Write the scene feed**

`fgcore/view3d/scene_feed.py`:

```python
"""The scene and state messages FlightCore sends the viewer (spec
section 5, field names in the E1 plan's Task 2), built from plain
snapshots of FlightCore's data. MainWindow gathers the snapshots
(SceneInputs every 0.5 s, StateInputs every 100 ms; plan rulings 2 and 3)
and these pure functions turn them into dicts, so all of it is checked
without Qt (tests/check_view3d_feed.py).

Also here: access_entries (this tick's detection results as access lines)
and validate_edit, which checks an edit from the viewer before
MainWindow applies it through the Properties code path. Nothing the
viewer sends is trusted."""

import json
import math
from dataclasses import dataclass

from fgcore.attachments.model import Attachment
from fgcore.los.attachment_detection import AttachmentReadout
from fgcore.mapping.models import MapMarker, MarkerKind

_FT_TO_M = 0.3048

# FlightCore's emitter kinds as the viewer names them.
KIND_NAMES = {
    MarkerKind.EMITTER_STATIC: "facility",
    MarkerKind.EMITTER_AIRBORNE: "aircraft",
    MarkerKind.EMITTER_MARINE: "marine",
    MarkerKind.EMITTER_SHIP: "ship",
}
# Ground and sea objects can be dragged and turned in 3D; the SUT and
# aircraft follow FlightGear and their patterns (spec section 7).
EDITABLE_KINDS = frozenset({"facility", "marine", "ship"})
# The toolbar's toggles before the user changes any.
DEFAULT_LAYERS = {"beams": True, "access": True, "rings": "off", "trails": True, "routes": True, "labels": True,
                  "edit": False}
# The SUT route is drawn at the SUT's altitude rounded to this (plan ruling 6).
SUT_ROUTE_ALT_STEP_FT = 500.0


class EditRejected(ValueError):
    """An edit from the viewer that FlightCore won't apply (the message
    says why; it is logged)."""


@dataclass
class SutState:
    """The SUT's last telemetry: degrees and metres above MSL."""
    lat: float
    lon: float
    alt_m: float
    heading_deg: float
    pitch_deg: float
    roll_deg: float


@dataclass
class SceneInputs:
    """Everything a scene message is built from.
    markers: the emitter markers (MainWindow._emitter_markers);
    models: marker id -> resolved model dict or None;
    routes: (owner id, [(lat, lon, alt_m), ...]) per drawn route;
    layers: the toolbar toggles (DEFAULT_LAYERS' keys)."""
    markers: list[MapMarker]
    models: dict[int, dict | None]
    sut_name: str
    sut_model: dict | None
    routes: list[tuple[str, list[tuple[float, float, float]]]]
    basemap: str | None
    labels_dir: str | None
    layers: dict
    trail_seconds: float
    default_mast_height_m: float


@dataclass
class StateInputs:
    """Everything a state message is built from.
    airborne: marker id -> MainWindow._airborne_emitter_state entry (lat,
    lon, altitude_ft, heading_deg, pitch_deg, bank_deg);
    beams: beam_shapes() results; access: access_entries() results."""
    t: float
    sut: SutState | None
    airborne: dict[int, dict]
    beams: list[dict]
    access: list[dict]


def route_points(latlons: list[tuple[float, float]], alt_m: float) -> list[tuple[float, float, float]]:
    """A 2D route (the map's pattern preview points) at one altitude."""
    return [(lat, lon, alt_m) for lat, lon in latlons]


def sut_route_alt_m(altitude_ft: float) -> float:
    """The SUT's altitude rounded to the nearest 500 ft, in metres."""
    return round(altitude_ft / SUT_ROUTE_ALT_STEP_FT) * SUT_ROUTE_ALT_STEP_FT * _FT_TO_M


def _object(marker: MapMarker, model: dict | None, default_mast_height_m: float) -> dict:
    """One emitter as a scene object. Aircraft get no position (it comes
    in state messages); ground and sea objects their marker position and
    mast height (the default when the marker has none)."""
    kind = KIND_NAMES[marker.kind]
    moving = kind == "aircraft"
    mast = marker.mast_height_agl_m if marker.mast_height_agl_m is not None else default_mast_height_m
    return {
        "id": str(marker.id), "kind": kind, "name": marker.name,
        "lat": None if moving else marker.lat, "lon": None if moving else marker.lon, "alt_m": None,
        "mast_height_m": 0.0 if moving else float(mast),
        "facing_deg": float(marker.facing_deg) if marker.facing_deg is not None else 0.0,
        "range_m": marker.range_km * 1000.0 if marker.range_km else None,
        "model": model, "editable": kind in EDITABLE_KINDS,
    }


def build_scene(inputs: SceneInputs) -> dict:
    """The scene message: the SUT first, then every emitter marker with an
    id, the routes with at least two points, the imagery folders, the
    layer toggles and the trail length."""
    objects = [{"id": "sut", "kind": "sut", "name": inputs.sut_name, "lat": None, "lon": None, "alt_m": None,
                "mast_height_m": 0.0, "facing_deg": 0.0, "range_m": None, "model": inputs.sut_model,
                "editable": False}]
    for marker in inputs.markers:
        if marker.id is not None and marker.kind in KIND_NAMES:
            objects.append(_object(marker, inputs.models.get(marker.id), inputs.default_mast_height_m))
    routes = [{"owner_id": owner, "points": [{"lat": lat, "lon": lon, "alt_m": alt} for lat, lon, alt in points]}
              for owner, points in inputs.routes if len(points) >= 2]
    return {"type": "scene", "objects": objects, "routes": routes, "basemap": inputs.basemap,
            "labels_dir": inputs.labels_dir, "layers": dict(inputs.layers),
            "trail_seconds": float(inputs.trail_seconds)}


def build_state(inputs: StateInputs) -> dict:
    """The state message: the SUT's and each aircraft's pose (altitudes
    converted to metres, an aircraft's roll from its bank_deg), the beams
    and the access entries."""
    moving = []
    if inputs.sut is not None:
        s = inputs.sut
        moving.append({"id": "sut", "lat": s.lat, "lon": s.lon, "alt_m": s.alt_m, "heading_deg": s.heading_deg,
                       "pitch_deg": s.pitch_deg, "roll_deg": s.roll_deg})
    for marker_id, st in inputs.airborne.items():
        moving.append({"id": str(marker_id), "lat": st["lat"], "lon": st["lon"],
                       "alt_m": st["altitude_ft"] * _FT_TO_M, "heading_deg": st["heading_deg"],
                       "pitch_deg": st.get("pitch_deg", 0.0), "roll_deg": st.get("bank_deg", 0.0)})
    return {"type": "state", "t": inputs.t, "moving": moving, "beams": inputs.beams, "access": inputs.access}


def access_entries(readouts: dict[int, AttachmentReadout],
                   attachments_by_owner: dict[int | None, list[Attachment]]) -> list[dict]:
    """One access line per platform attachment with a detection result
    this tick: from its owner to the SUT, green when it detects, with its
    Pd. The SUT's own attachments draw none (their targets are platforms;
    the 2D map shows those)."""
    entries = []
    for owner_id, attachments in attachments_by_owner.items():
        if owner_id is None:
            continue
        for attachment in attachments:
            readout = readouts.get(attachment.id)
            if readout is None:
                continue
            entries.append({"emitter_id": str(owner_id), "attachment_id": attachment.id, "target_id": "sut",
                            "detected": bool(readout.detected), "pd": readout.pd})
    return entries


def _number(message: dict, key: str) -> float:
    """message[key] as a finite float; bools and anything else rejected."""
    value = message.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise EditRejected(f"{key} is not a number: {value!r}")
    return float(value)


def validate_edit(message: dict, markers_by_id: dict[int, MapMarker]) -> tuple[int, dict]:
    """(marker id, Properties fields) for an edit message: {"lat", "lon"}
    or {"facing_deg"} (wrapped to 0..360). Raises EditRejected for an
    unknown or non-editable object, a bad or missing value, or a position
    off the Earth."""
    raw_id = message.get("id")
    if not isinstance(raw_id, str) or not raw_id.isdigit():
        raise EditRejected(f"bad object id {raw_id!r}")
    marker = markers_by_id.get(int(raw_id))
    if marker is None:
        raise EditRejected(f"no object {raw_id}")
    if KIND_NAMES.get(marker.kind) not in EDITABLE_KINDS:
        raise EditRejected(f"{marker.name} can't be moved or turned in 3D")
    if "facing_deg" in message:
        return marker.id, {"facing_deg": _number(message, "facing_deg") % 360.0}
    if "lat" in message or "lon" in message:
        lat, lon = _number(message, "lat"), _number(message, "lon")
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            raise EditRejected(f"position {lat}, {lon} is off the Earth")
        return marker.id, {"lat": lat, "lon": lon}
    raise EditRejected("the edit changes nothing")


def scene_text(scene: dict) -> str:
    """The scene as compact JSON with sorted keys: equal scenes give equal
    text, which is how MainWindow decides whether to resend it."""
    return json.dumps(scene, separators=(",", ":"), sort_keys=True)
```

- [ ] **Step 6: Run the check**

Run: `python tests/check_view3d_feed.py`

Expected: `ok` lines for models (with the real FlightGear paths printed), beams, scene, state, access and edits; then the measured `state tick` time and `VIEW3D_FEED_OK`.

If the `state tick` is over 2 ms, profile it with `cProfile` and fix the hot spot. The usual cause is `beamwidths_deg` doing more than a lookup. Don't raise the budget.

- [ ] **Step 7: Commit**

```bash
git add fgcore/view3d/models.py fgcore/view3d/beams.py fgcore/view3d/scene_feed.py tests/check_view3d_feed.py
git commit -m "feat(view3d): model resolving, 3D beam volumes, scene/state messages and edit validation

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: The 3D View frame, its controller and the MainWindow wiring (Python)

**Files:**
- Create:
  - `fgcore/view3d/panel.py`;
  - `fgcore/view3d/controller.py`;
  - `tests/check_view3d_panel.py`;
  - `tests/check_view3d_embed.py`.
- Modify:
  - `fgcore/settings_store.py`: one key constant and two methods;
  - `fgcore/gui/widgets/map_view.py`: two getters;
  - `fgcore/gui/main_window.py`: imports, `_last_sut_sample`, the `_coverage_items` refactor, five `view3d_*` host methods, the controller, the **View ▸ 3D View** action and the shutdown call.

**Interfaces:**
- Consumes:
  - Task 7: `ViewerLink(command, start_timeout_ms=15000, quit_grace_ms=3000, env=None, parent=None)` with signals `ready(int)`, `message(dict)`, `failed(str)`, `stopped(bool)`, methods `start(list)`, `send(dict) -> bool`, `stop()`, `stop_blocking()` and properties `running`, `is_ready`, `pid`. `tests/fake_fc3d.py` (modes `ok`, `crash`, `userclose`, `chatty`; `FAKE_FC3D_RECORD`; ready hwnd 12345).
  - Task 8: `fgcore.view3d.models.resolve_model(path, fg_root)`, `sut_model(aircraft_id, fg_root, extra_dir)`; `fgcore.view3d.beams.beam_shapes(owner_id, attachment, observer, now_s, ref_az_el, antenna, radius_m) -> list[dict]`; `fgcore.view3d.scene_feed`: `KIND_NAMES`, `DEFAULT_LAYERS`, `EditRejected`, `SutState`, `SceneInputs`, `StateInputs`, `route_points`, `sut_route_alt_m`, `build_scene`, `build_state`, `access_entries`, `validate_edit`, `scene_text`.
  - The protocol (Task 2): FlightCore sends `scene`, `state`, `camera` (`mode` `follow_sut` | `look_at` + `id` | `pose` + `lat`, `lon`, `alt_m`, `heading_deg`, `pitch_deg`, `range_m`), `visible`, `standalone`, `quit`; the viewer sends `ready`, `selected`, `edit`, `key` (`F11` | `Esc`), `camera_pose`.
- Produces:
  - `AppSettingsStore.get_view3d_state() -> dict` (`{}` when never saved) and `set_view3d_state(state: dict)`; the dict's keys are `popped_out`, `full_screen`, `geometry` (base64 text or None), `layers`, `camera` (a `camera_pose` without `type`, or None).
  - `MapView.active_tile_dirs() -> tuple[str | None, str | None]` (basemap folder, labels folder or None) and `MapView.pattern_previews() -> tuple[list[tuple[float, float]], dict[int, list[tuple[float, float]]]]`.
  - `fgcore.view3d.panel`: `View3DPanel`, `window_root(hwnd) -> int`, `is_window(hwnd) -> bool`, the message texts `STARTING_TEXT`, `NOT_BUILT_TEXT`, `STANDALONE_TEXT`.
  - `fgcore.view3d.controller`: `View3DController(host, settings_store, command=None, log_path=None, data_root=REPO_ROOT, dted_dir=None, env=None, parent=None)` with `open()`, `close()`, `shutdown()`, `is_open`, `panel`, `link`; constants `REPO_ROOT`, `VIEWER_EXE`, `STATE_INTERVAL_MS = 100`, `SCENE_INTERVAL_MS = 500`, `EMBED_CHECK_MS = 1000`.
  - The host contract `View3DController` calls, implemented by `MainWindow`:
    - `view3d_scene(layers: dict) -> dict`, a `scene` message;
    - `view3d_state() -> dict`, a `state` message;
    - `view3d_select(marker_id: int) -> None`;
    - `view3d_edit(message: dict) -> None`, which raises `EditRejected`;
    - `view3d_selected_id() -> str | None`.
    The host is also the `QMainWindow` the dock is added to.
  - `MainWindow._view3d` (the controller), `MainWindow._last_sut_sample`, `MainWindow._coverage_items()`, `MainWindow._view3d_action`.

**Rulings this task applies** (recorded in the spec's Amendments):
- The dock is a `QDockWidget` that is movable and closable but **not floatable**, added straight to the main window's right dock area. It is not one of `MainWindow._docks`, so the Layout presets and the dock toggle loop never touch it.
- The popped-out frame is a parentless top-level `QWidget` (`Qt.Window`), so it gets its own taskbar button and minimise, maximise and close buttons. The panel is moved between the two frames. The viewer is never restarted for a move.
- F11 and Esc are `QShortcut`s on the panel (`Qt.WidgetWithChildrenShortcut`), so they work from FlightCore in both frames. The viewer forwards the same keys as `key` messages when it has the keyboard.
- Visibility is polled on the 500 ms scene timer: visible means the frame is shown and not minimised. When docked, the main window must also not be minimised. In standalone mode the viewer is always visible.
- Embedding is checked 1 s after `ready` and after each pop in or out, with `GetAncestor(hwnd, GA_ROOT)`. A failure sends `standalone`.
- Closing the frame sends `quit`. **View ▸ 3D View** always opens: it shows and raises the frame and starts the viewer if needed. It never toggles.
- **Look at selected** uses the marker selected on the map or in the Object Browser. With nothing selected it shows "Select an object on the map or in the Object Browser first" in the toolbar.
- The access lines and the SUT pose stop when FlightCore disconnects: `_disconnect` clears `_last_sut_sample`, and `view3d_state` sends no access entries without it.
- An airborne emitter's route is drawn at its `target_altitude_ft` and is drawn only once it has a live state. The SUT route is drawn at the SUT's altitude rounded to 500 ft, or 0 m before the first telemetry.
- `_VIEW3D_TRAIL_SECONDS = 300.0` in `main_window.py`.

- [ ] **Step 1: Write the failing settings and map getter checks**

`tests/check_view3d_panel.py`, the first part:

```python
"""Self-check of the 3D View's FlightCore side above the link (sub-project
E1, spec section 8): the saved settings, the map getters the scene uses,
the panel's toolbar, the controller against tests/fake_fc3d.py (start,
embed or standalone, scene/state/visible feed, viewer messages in, pop
out and full screen, close and reopen with the camera restored, crash
with Restart, a missing viewer) and the MainWindow wiring. Run from the
repository root:

    python tests/check_view3d_panel.py

Qt runs offscreen, and the controller's embed is replaced by a stand-in
(the real embed is checked by tests/check_view3d_embed.py). Prints
VIEW3D_PANEL_OK when every check passes and stops at the first failing
assert otherwise."""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.map_view import MapView  # noqa: E402
from fgcore.settings_store import AppSettingsStore  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="view3d_panel_"))

# 1. Settings: nothing saved reads as {}, a saved state reads back equal.
settings = AppSettingsStore(tmp / "settings.sqlite3")
assert settings.get_view3d_state() == {}
saved = {"popped_out": True, "full_screen": False, "geometry": None,
         "layers": {"beams": False, "rings": "dome"}, "camera": {"lat": 13.0, "lon": 77.0}}
settings.set_view3d_state(saved)
assert settings.get_view3d_state() == saved
settings.set_view3d_state({})
print("ok settings round trip")

# 2. MapView getters: the active layer's folder (labels only on satellite)
#    and copies of the pattern previews.
view = MapView()
assert view.active_tile_dirs() == (None, None)
view.set_layer_tile_cache_dir("satellite", str(tmp / "sat"))
view.set_layer_tile_cache_dir("terrain", str(tmp / "ter"))
view.set_label_tile_cache_dir(str(tmp / "labels"))
assert view.active_tile_dirs() == (str(tmp / "sat"), str(tmp / "labels"))
view.set_map_layer("terrain")
assert view.active_tile_dirs() == (str(tmp / "ter"), None)
view.set_sut_pattern_preview([(13.0, 77.0), (13.1, 77.1)])
view.set_emitter_pattern_preview(5, [(12.0, 76.0), (12.2, 76.2)])
sut_points, emitter_points = view.pattern_previews()
assert sut_points == [(13.0, 77.0), (13.1, 77.1)] and emitter_points == {5: [(12.0, 76.0), (12.2, 76.2)]}
sut_points.append((0.0, 0.0))
assert len(view.pattern_previews()[0]) == 2, "pattern_previews must return copies"
print("ok map getters")
```

- [ ] **Step 2: Run it and see it fail**

Run: `python tests/check_view3d_panel.py`
Expected: `AttributeError: 'AppSettingsStore' object has no attribute 'get_view3d_state'`.

- [ ] **Step 3: Add the settings methods**

In `fgcore/settings_store.py`, add a key after `_SHOW_COMM_LINKS_KEY`:

```python
_VIEW3D_STATE_KEY = "view3d_state"
```

Add the two methods after `set_rwr_scope_range_km`:

```python
    def get_view3d_state(self) -> dict:
        """The 3D View's saved frame state (fgcore/view3d/controller.py):
        popped_out, full_screen, geometry (base64 text), layers (the
        toolbar toggles) and camera (the last camera pose). {} when the
        3D View was never closed yet or the stored text is unreadable."""
        raw = self._get(_VIEW3D_STATE_KEY)
        if not raw:
            return {}
        try:
            state = json.loads(raw)
        except ValueError:
            return {}
        return state if isinstance(state, dict) else {}

    def set_view3d_state(self, state: dict) -> None:
        """Stores the 3D View's frame state as JSON text."""
        self._set(_VIEW3D_STATE_KEY, json.dumps(state))
```

- [ ] **Step 4: Add the MapView getters**

In `fgcore/gui/widgets/map_view.py`, after `set_label_tile_cache_dir`:

```python
    def active_tile_dirs(self) -> tuple[str | None, str | None]:
        """The tile folders the map shows now, for the 3D View's imagery:
        the active layer's folder ({z}/{x}/{y}.jpg) and the place-names
        overlay's folder ({z}/{x}/{y}.png). The overlay is only drawn on
        the satellite layer, so it is None on the others. (None, None)
        when the map uses a single background image instead of tiles."""
        if not self._tile_mode_active:
            return None, None
        labels = self._label_tile_cache_dir if self._active_layer == "satellite" else None
        return self._layer_tile_dirs.get(self._active_layer), labels
```

After `clear_all_emitter_pattern_previews`:

```python
    def pattern_previews(self) -> tuple[list[tuple[float, float]], dict[int, list[tuple[float, float]]]]:
        """Copies of the drawn route previews: the SUT's (lat, lon) points
        and each airborne emitter's, by marker id. The 3D View draws the
        same routes."""
        return list(self._sut_pattern_preview), {mid: list(points) for mid, points
                                                 in self._emitter_pattern_previews.items()}
```

- [ ] **Step 5: Run the check again**

Run: `python tests/check_view3d_panel.py`
Expected: `ok settings round trip` and `ok map getters`, then the script ends. It does not print `VIEW3D_PANEL_OK` yet.

- [ ] **Step 6: Write the panel**

`fgcore/view3d/panel.py`:

```python
"""The 3D View frame's contents (sub-project E1, spec section 8): a
toolbar over either a message page or the viewer's embedded window.

The toolbar holds the layer toggles (Beams, Access, the Rings choice,
Trails, Routes, Labels, Edit), the camera buttons (Follow SUT, Look at
selected), Pop out/Dock and Full screen, and a status label on the
right. The message page shows "Starting 3D View…", a failure with a
Restart button, or "open in its own window". The embedded page wraps the
viewer's window exactly the way the FlightGear view does (see
fgcore/gui/widgets/flightgear_view_container.py and
fgcore/launcher/window_embed.py): its decorations are stripped, it is
wrapped with QWindow.fromWinId + QWidget.createWindowContainer, resized
by hand on every resize, and handed the keyboard when the user clicks in
it.

The panel only shows things and emits signals; View3DController decides
what they mean."""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QWindow
from PySide6.QtWidgets import (QComboBox, QLabel, QPushButton, QSizePolicy, QStackedLayout, QToolBar,
                               QVBoxLayout, QWidget)

from fgcore.gui.widgets.flightgear_view_container import is_child_mouse_press
from fgcore.launcher import window_embed
from fgcore.view3d.scene_feed import DEFAULT_LAYERS

STARTING_TEXT = "Starting 3D View…"
NOT_BUILT_TEXT = ("The 3D viewer (viewer3d/bin/fc3d.exe) isn't built yet. Build it with viewer3d/build.sh from "
                  "the C++ DevKit, or install FlightCore with its setup program, then press Restart.")
STANDALONE_TEXT = "3D View is open in its own window."

# The on/off layer toggles in toolbar order: (layers key, button text,
# tooltip). Rings is a three-way choice and has its own combo box.
_TOGGLES = (
    ("beams", "Beams", "Radar beams and sensor fields of view as translucent volumes"),
    ("access", "Access", "A line from each platform sensor to the SUT: green when it detects, red when not, "
                         "with its Pd"),
    ("trails", "Trails", "The path the SUT and each aircraft flew in the last 5 minutes"),
    ("routes", "Routes", "The planned routes of the SUT and the airborne emitters"),
    ("labels", "Labels", "Each object's name above it"),
    ("edit", "Edit", "Drag a ground or sea emitter to move it; drag the ring around it to turn it. "
                     "The change goes to its Properties like an Apply"),
)
# The Rings combo's entries: (shown text, layers value).
_RING_CHOICES = (("Rings: Off", "off"), ("Rings: Ring", "ring"), ("Rings: Dome", "dome"))

_GA_ROOT = 2  # GetAncestor: the top-level window at the root of the parent chain
if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.IsWindow.argtypes = [wintypes.HWND]


def is_window(hwnd: int) -> bool:
    """True when hwnd names an existing window (Win32 IsWindow). Always
    False off Windows, where nothing is embedded."""
    return sys.platform == "win32" and bool(_user32.IsWindow(wintypes.HWND(hwnd)))


def window_root(hwnd: int) -> int:
    """The top-level window hwnd currently sits in (GetAncestor with
    GA_ROOT): FlightCore's main window or the popped-out 3D View window
    when embedding worked, hwnd itself when it is still a top-level
    window of its own. 0 when hwnd is not a window or off Windows."""
    if not is_window(hwnd):
        return 0
    return int(_user32.GetAncestor(wintypes.HWND(hwnd), _GA_ROOT) or 0)


class _EmbedHost(QWidget):
    """Holds the viewer's foreign window: the FlightGear view container's
    embedding steps without its placeholder."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hwnd: int | None = None
        self._container: QWidget | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def set_window(self, hwnd: int) -> None:
        """Strips hwnd's title bar and borders, wraps it as a QWindow and
        puts that in a window container filling this widget, sized to it
        right away, then gives it the keyboard."""
        self.clear()
        window_embed.strip_window_decorations(hwnd)
        container = QWidget.createWindowContainer(QWindow.fromWinId(hwnd), self)
        container.setMinimumSize(0, 0)
        container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._layout.addWidget(container)
        self.hwnd = hwnd
        self._container = container
        window_embed.resize_window(hwnd, self.width(), self.height())
        window_embed.set_window_focus(hwnd)

    def clear(self) -> None:
        """Takes the container out (the viewer's window goes with it) and
        gives back the mouse cursor the viewer may hold."""
        if self._container is not None:
            if self.hwnd is not None:
                window_embed.recover_cursor_from_embedded_window(self.hwnd)
            self._layout.removeWidget(self._container)
            self._container.setParent(None)
            self._container.deleteLater()
            self._container = None
        self.hwnd = None

    def nativeEvent(self, event_type, message):
        """A mouse press inside the viewer's window (WM_PARENTNOTIFY) gives
        it the keyboard, since Qt's own focus can't reach a foreign
        window. Always lets Qt go on processing the message."""
        if sys.platform == "win32" and self.hwnd is not None and bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if is_child_mouse_press(msg.message, msg.wParam):
                window_embed.set_window_focus(self.hwnd)
        return False, 0

    def resizeEvent(self, event) -> None:
        """Keeps the foreign window's size equal to this widget's (the
        window container alone does not resize it promptly; see
        window_embed.resize_window)."""
        super().resizeEvent(event)
        if self.hwnd is not None:
            window_embed.resize_window(self.hwnd, self.width(), self.height())


class View3DPanel(QWidget):
    # Every toggle change: the whole layers dict (DEFAULT_LAYERS' keys).
    layers_changed = Signal(dict)
    # A camera message to send as it is, e.g. {"mode": "follow_sut"}.
    camera_requested = Signal(dict)
    # Look at selected was pressed; the controller knows the selection.
    look_at_requested = Signal()
    # Pop out/Dock was pressed.
    pop_out_toggled = Signal()
    # F11 or the Full screen button.
    full_screen_requested = Signal()
    # Esc: leave full screen.
    leave_full_screen_requested = Signal()
    # Restart on the message page.
    restart_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("view3dPanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # The toolbar: one checkable action per toggle, the Rings combo
        # after Access, then the camera, frame and status parts.
        self._toolbar = QToolBar("3D View")
        self._toggles = {}
        for key, text, tip in _TOGGLES:
            action = self._toolbar.addAction(text)
            action.setCheckable(True)
            action.setToolTip(tip)
            action.toggled.connect(self._emit_layers)
            self._toggles[key] = action
            if key == "access":
                self._rings = QComboBox()
                self._rings.setToolTip("Range rings: off, a ring at each emitter's range, or a dome")
                for label, value in _RING_CHOICES:
                    self._rings.addItem(label, value)
                self._rings.currentIndexChanged.connect(self._emit_layers)
                self._toolbar.addWidget(self._rings)
        self._toolbar.addSeparator()
        follow = self._toolbar.addAction("Follow SUT")
        follow.setToolTip("Put the camera behind the SUT and keep it there")
        follow.triggered.connect(lambda: self.camera_requested.emit({"mode": "follow_sut"}))
        look = self._toolbar.addAction("Look at selected")
        look.setToolTip("Turn the camera to the object selected on the map or in the Object Browser")
        look.triggered.connect(self.look_at_requested.emit)
        self._toolbar.addSeparator()
        self._pop_action = self._toolbar.addAction("Pop out")
        self._pop_action.triggered.connect(self.pop_out_toggled.emit)
        full = self._toolbar.addAction("Full screen")
        full.setToolTip("Full screen (F11); Esc leaves it")
        full.triggered.connect(self.full_screen_requested.emit)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._toolbar.addWidget(spacer)
        self._status = QLabel("")
        self._status.setObjectName("view3dStatus")
        self._toolbar.addWidget(self._status)
        layout.addWidget(self._toolbar)

        # Page 0: a centred message with an optional Restart button.
        # Page 1: the embedded viewer window.
        self._stack = QStackedLayout()
        message_page = QWidget()
        message_layout = QVBoxLayout(message_page)
        message_layout.addStretch(1)
        self._message = QLabel(STARTING_TEXT)
        self._message.setAlignment(Qt.AlignCenter)
        self._message.setWordWrap(True)
        message_layout.addWidget(self._message)
        self._restart = QPushButton("Restart")
        self._restart.setToolTip("Start the 3D viewer again")
        self._restart.clicked.connect(self.restart_requested.emit)
        message_layout.addWidget(self._restart, 0, Qt.AlignHCenter)
        message_layout.addStretch(1)
        self._host = _EmbedHost()
        self._stack.addWidget(message_page)
        self._stack.addWidget(self._host)
        layout.addLayout(self._stack, 1)

        # F11 and Esc from anywhere inside the panel, docked or popped out.
        for key, signal in ((Qt.Key_F11, self.full_screen_requested), (Qt.Key_Escape,
                                                                       self.leave_full_screen_requested)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(signal.emit)

        self.set_layers(DEFAULT_LAYERS)
        self.set_popped_out(False)
        self.show_message(STARTING_TEXT)

    # --- layers -----------------------------------------------------------

    def layers(self) -> dict:
        """The toolbar's current layer toggles, with DEFAULT_LAYERS' keys."""
        layers = {key: action.isChecked() for key, action in self._toggles.items()}
        layers["rings"] = self._rings.currentData()
        return layers

    def set_layers(self, layers: dict) -> None:
        """Shows these toggles (missing keys keep their default) without
        emitting layers_changed."""
        merged = {**DEFAULT_LAYERS, **layers}
        for key, action in self._toggles.items():
            action.blockSignals(True)
            action.setChecked(bool(merged[key]))
            action.blockSignals(False)
        index = self._rings.findData(merged["rings"])
        self._rings.blockSignals(True)
        self._rings.setCurrentIndex(index if index >= 0 else 0)
        self._rings.blockSignals(False)

    def _emit_layers(self, *_args) -> None:
        self.set_status("")
        self.layers_changed.emit(self.layers())

    # --- pages and status -------------------------------------------------

    def show_message(self, text: str, restart: bool = False) -> None:
        """Shows the message page with text, and the Restart button when
        restart is True."""
        self._message.setText(text)
        self._restart.setVisible(restart)
        self._stack.setCurrentIndex(0)

    def message_text(self) -> str:
        """The message page's text (for the checks)."""
        return self._message.text()

    def restart_visible(self) -> bool:
        """True when the Restart button is offered (for the checks)."""
        return not self._restart.isHidden()

    def set_status(self, text: str) -> None:
        """A short note at the toolbar's right end ('' clears it)."""
        self._status.setText(text)

    def status_text(self) -> str:
        return self._status.text()

    def set_popped_out(self, popped_out: bool) -> None:
        """Pop out/Dock shows what pressing it will do."""
        self._pop_action.setText("Dock" if popped_out else "Pop out")
        self._pop_action.setToolTip("Put the 3D View back in the main window" if popped_out
                                    else "Move the 3D View to a window of its own")

    # --- embedding --------------------------------------------------------

    @property
    def hwnd(self) -> int | None:
        """The embedded viewer window, or None."""
        return self._host.hwnd

    def embed(self, hwnd: int) -> bool:
        """Embeds the viewer's window and shows it. False, with nothing
        changed, when hwnd is not a window."""
        if not is_window(hwnd):
            return False
        self._host.set_window(hwnd)
        self._stack.setCurrentIndex(1)
        return True

    def release(self) -> None:
        """Takes the viewer's window out (it stopped, or it now has its own
        window). The caller shows a message next."""
        self._host.clear()
```

- [ ] **Step 7: Write the controller**

`fgcore/view3d/controller.py`:

```python
"""Runs the 3D View (sub-project E1, spec sections 5 and 8).

View3DController owns the three parts FlightCore has:
- ViewerLink (link.py), which starts fc3d.exe and carries the messages;
- View3DPanel (panel.py), the toolbar and the embedded viewer window;
- the frame the panel sits in: a dock in the main window, or a plain
  top-level window after Pop out. Never a floating QDockWidget: Qt
  overrides a floating dock's window flags (session 78).

It feeds the viewer from its host (MainWindow; see the host contract in
docs/superpowers/plans/2026-12-16-osgearth-3d-view-e1.md, Task 9):
- a state message every 100 ms while the view is visible;
- the scene every 500 ms, sent only when its text changed, plus at once
  after ready, a toolbar change or an edit;
- visible true/false when the frame is shown, hidden or minimised.

It acts on what the viewer sends: selected (selects that marker in
FlightCore), edit (applied like a Properties Apply, or refused with a
note), key (F11 and Esc), camera_pose (kept and saved).

The frame state (docked or popped out, full screen, window geometry,
toggles, last camera) is saved in the settings store whenever the 3D
View closes or FlightCore quits, and restored by open()."""

import logging
import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QDockWidget, QVBoxLayout, QWidget

from fgcore.view3d.link import ViewerLink
from fgcore.view3d.panel import NOT_BUILT_TEXT, STANDALONE_TEXT, STARTING_TEXT, View3DPanel, window_root
from fgcore.view3d.scene_feed import EditRejected, scene_text

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
# The built viewer; the installer ships it at the same place under the app
# folder, so this path works in the repository and in an installed copy.
VIEWER_EXE = REPO_ROOT / "viewer3d" / "bin" / "fc3d.exe"
STATE_INTERVAL_MS = 100
SCENE_INTERVAL_MS = 500
EMBED_CHECK_MS = 1000
_DEFAULT_WINDOW_SIZE = (1280, 800)
_CAMERA_KEYS = ("lat", "lon", "alt_m", "heading_deg", "pitch_deg", "range_m")


class _View3DDock(QDockWidget):
    """The docked frame: movable and closable, not floatable. Emits
    closed when the user closes it."""
    closed = Signal()

    def __init__(self, parent):
        super().__init__("3D View", parent)
        self.setObjectName("view3dDock")
        self.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
        self.closed.emit()


class _View3DWindow(QWidget):
    """The popped-out frame: a plain top-level window with the normal
    minimise, maximise and close buttons and its own taskbar button.
    Emits closed when the user closes it."""
    closed = Signal()

    def __init__(self):
        super().__init__(None, Qt.Window)
        self.setWindowTitle("FlightCore 3D View")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def hold(self, panel: QWidget) -> None:
        """Moves panel into this window (out of the dock if it was there)."""
        self._layout.addWidget(panel)

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
        self.closed.emit()


class View3DController(QObject):
    def __init__(self, host, settings_store, command: list[str] | None = None, log_path: Path | None = None,
                 data_root: Path = REPO_ROOT, dted_dir: Path | None = None, env: dict | None = None, parent=None):
        """host: the QMainWindow that docks the frame and answers the
        view3d_* calls. command: how to start the viewer (default
        VIEWER_EXE; the checks pass the fake viewer). log_path: the
        viewer's --log file, also named in the failure messages."""
        super().__init__(parent)
        self._host = host
        self._settings = settings_store
        self._command = command
        self._log_path = Path(log_path) if log_path else REPO_ROOT / "fc3d.log"
        self._data_root = Path(data_root)
        self._dted_dir = Path(dted_dir) if dted_dir else self._data_root / "terrain_data" / "dted"

        saved = settings_store.get_view3d_state()
        self._popped_out = bool(saved.get("popped_out", False))
        self._full_screen = bool(saved.get("full_screen", False))
        self._geometry = saved.get("geometry")
        camera = saved.get("camera")
        self._camera = camera if isinstance(camera, dict) and all(k in camera for k in _CAMERA_KEYS) else None

        self.panel = View3DPanel()
        self.panel.set_layers(saved.get("layers") or {})
        self.panel.set_popped_out(self._popped_out)
        self.panel.layers_changed.connect(lambda _layers: self._send_scene(force=True))
        self.panel.camera_requested.connect(self._send_camera)
        self.panel.look_at_requested.connect(self._look_at_selected)
        self.panel.pop_out_toggled.connect(self._toggle_pop_out)
        self.panel.full_screen_requested.connect(self._toggle_full_screen)
        self.panel.leave_full_screen_requested.connect(self._leave_full_screen)
        self.panel.restart_requested.connect(self._start)

        self._dock: _View3DDock | None = None
        self._window: _View3DWindow | None = None
        self._open = False
        self._closing = False
        self._standalone = False
        self._visible: bool | None = None
        self._last_scene: str | None = None

        self.link = ViewerLink(command or [str(VIEWER_EXE)], env=env, parent=self)
        self.link.ready.connect(self._on_ready)
        self.link.message.connect(self._on_message)
        self.link.failed.connect(self._on_failed)
        self.link.stopped.connect(self._on_stopped)

        self._state_timer = QTimer(self)
        self._state_timer.setInterval(STATE_INTERVAL_MS)
        self._state_timer.timeout.connect(self._tick_state)
        self._scene_timer = QTimer(self)
        self._scene_timer.setInterval(SCENE_INTERVAL_MS)
        self._scene_timer.timeout.connect(self._tick_scene)

    # --- opening and closing ---------------------------------------------

    @property
    def is_open(self) -> bool:
        """True from open() until the 3D View is closed."""
        return self._open

    def open(self) -> None:
        """View ▸ 3D View: shows the frame as it was last left (docked or
        popped out, size, full screen) and raises it, then starts the
        viewer unless it is already running."""
        self._open = True
        self._show_frame()
        if not self.link.running:
            self._start()

    def close(self) -> None:
        """Closes the 3D View: saves the frame state, hides the frame and
        asks the viewer to quit (it is killed by PID if still running
        after 3 s)."""
        if self._closing or not self._open:
            return
        self._closing = True
        self._save_state()
        self._open = False
        self._stop_feed()
        self.panel.release()
        self.link.stop()
        for frame in (self._dock, self._window):
            if frame is not None:
                frame.hide()
        self._closing = False

    def shutdown(self) -> None:
        """FlightCore is quitting: saves the frame state if the 3D View is
        open, then quits the viewer and waits for it to end (or kills
        it), so no fc3d.exe is left running."""
        if self._open:
            self._save_state()
        self._open = False
        self._closing = True
        self._stop_feed()
        self.panel.release()
        self.link.stop_blocking()
        if self._window is not None:
            self._window.hide()
            self._window.deleteLater()
            self._window = None

    def _save_state(self) -> None:
        """Writes the frame state to the settings store."""
        if self._window is not None:
            self._full_screen = self._window.isFullScreen()
            self._geometry = bytes(self._window.saveGeometry().toBase64()).decode("ascii")
        self._settings.set_view3d_state({
            "popped_out": self._popped_out, "full_screen": self._full_screen and self._popped_out,
            "geometry": self._geometry, "layers": self.panel.layers(), "camera": self._camera,
        })

    # --- frames -----------------------------------------------------------

    def _ensure_dock(self) -> _View3DDock:
        if self._dock is None:
            self._dock = _View3DDock(self._host)
            self._host.addDockWidget(Qt.RightDockWidgetArea, self._dock)
            self._dock.closed.connect(self._on_frame_closed)
            self._dock.hide()
        return self._dock

    def _ensure_window(self) -> _View3DWindow:
        if self._window is None:
            self._window = _View3DWindow()
            self._window.setWindowIcon(self._host.windowIcon())
            if self._geometry:
                self._window.restoreGeometry(QByteArray.fromBase64(self._geometry.encode("ascii")))
            else:
                self._window.resize(*_DEFAULT_WINDOW_SIZE)
            self._window.closed.connect(self._on_frame_closed)
        return self._window

    def _show_frame(self) -> None:
        """Puts the panel in the dock or the window (per _popped_out),
        shows and raises that frame and hides the other one. hide() never
        runs closeEvent, so moving the panel never closes the 3D View."""
        if self._popped_out:
            window = self._ensure_window()
            window.hold(self.panel)
            if self._dock is not None:
                self._dock.hide()
            if self._full_screen:
                window.showFullScreen()
            else:
                window.showNormal()
            window.raise_()
            window.activateWindow()
        else:
            dock = self._ensure_dock()
            dock.setWidget(self.panel)
            if self._window is not None:
                self._window.hide()
            dock.show()
            dock.raise_()
        self.panel.set_popped_out(self._popped_out)

    def _on_frame_closed(self) -> None:
        """The user closed the dock or the window (not a move)."""
        if not self._closing:
            self.close()

    def _toggle_pop_out(self) -> None:
        """Pop out/Dock: moves the panel to the other frame. The viewer
        keeps running; embedding is checked again after the move."""
        if self._popped_out and self._window is not None:
            self._full_screen = False
            if self._window.isFullScreen():
                self._window.showNormal()
            self._geometry = bytes(self._window.saveGeometry().toBase64()).decode("ascii")
        self._popped_out = not self._popped_out
        self._show_frame()
        if self.panel.hwnd is not None:
            QTimer.singleShot(EMBED_CHECK_MS, self._check_embed)

    def _toggle_full_screen(self) -> None:
        """F11 or Full screen: a docked view pops out first; the window
        then switches between full screen and normal."""
        if not self._popped_out:
            self._toggle_pop_out()
        window = self._ensure_window()
        if window.isFullScreen():
            window.showNormal()
        else:
            window.showFullScreen()
        self._full_screen = window.isFullScreen()

    def _leave_full_screen(self) -> None:
        """Esc: back to a normal window if full screen, else nothing."""
        if self._window is not None and self._window.isFullScreen():
            self._window.showNormal()
            self._full_screen = False

    # --- the viewer process ----------------------------------------------

    def _start(self) -> None:
        """Starts the viewer and shows "Starting 3D View…". A missing
        fc3d.exe (and no other command given) shows how to build it."""
        if self.link.running:
            return
        self.panel.release()
        self._standalone = False
        self._visible = None
        self._last_scene = None
        if self._command is None and not VIEWER_EXE.is_file():
            self.panel.show_message(NOT_BUILT_TEXT, restart=True)
            logger.warning("3D View: %s is missing", VIEWER_EXE)
            return
        self.panel.show_message(STARTING_TEXT)
        self.link.start(["--log", str(self._log_path), "--data-root", str(self._data_root),
                         "--dted-dir", str(self._dted_dir)])

    def _on_ready(self, hwnd: int) -> None:
        """The viewer is up: embed its window (or let it show its own),
        send the scene and the visibility, restore the saved camera and
        start the feed."""
        if self.panel.embed(hwnd):
            QTimer.singleShot(EMBED_CHECK_MS, self._check_embed)
        else:
            self._go_standalone(f"window {hwnd} is not a window")
        self._send_scene(force=True)
        if self._camera is not None:
            self.link.send({"type": "camera", "mode": "pose", **self._camera})
        self._update_visible(force=True)
        self._state_timer.start()
        self._scene_timer.start()

    def _check_embed(self) -> None:
        """After ready or a move: the viewer's window must sit inside the
        panel's top-level window; if not, the viewer shows its own."""
        hwnd = self.panel.hwnd
        if hwnd is None or not self.link.is_ready:
            return
        if window_root(hwnd) != int(self.panel.window().winId()):
            self._go_standalone("its window did not move into FlightCore's")

    def _go_standalone(self, reason: str) -> None:
        logger.warning("3D View: embedding failed (%s); the viewer opens its own window", reason)
        self.panel.release()
        self.panel.show_message(STANDALONE_TEXT)
        self._standalone = True
        self.link.send({"type": "standalone"})
        self._update_visible(force=True)

    def _on_failed(self, reason: str) -> None:
        self._stop_feed()
        self.panel.release()
        self.panel.show_message(f"3D View did not start: {reason} (see {self._log_path})", restart=True)
        logger.warning("3D View did not start: %s", reason)

    def _on_stopped(self, closed_by_user: bool) -> None:
        """The viewer ended without being asked. Exit 0 means the user
        closed its own (standalone) window: the 3D View closes. Anything
        else is a crash or a lost link: the frame offers Restart."""
        self._stop_feed()
        self.panel.release()
        if closed_by_user:
            self.close()
            return
        self.panel.show_message(f"3D View stopped (see {self._log_path})", restart=True)
        logger.warning("3D View stopped unexpectedly")

    def _stop_feed(self) -> None:
        self._state_timer.stop()
        self._scene_timer.stop()

    # --- the feed ---------------------------------------------------------

    def _tick_state(self) -> None:
        """Every 100 ms: the moving objects, beams and access lines,
        only while the view is visible (the viewer pauses otherwise)."""
        if self.link.is_ready and self._visible:
            self.link.send(self._host.view3d_state())

    def _tick_scene(self) -> None:
        """Every 500 ms: the scene if it changed, and the visibility."""
        self._send_scene()
        self._update_visible()

    def _send_scene(self, force: bool = False) -> None:
        """Builds the scene from the host and sends it when its text
        differs from the last one sent (or always, with force)."""
        if not self.link.is_ready:
            return
        scene = self._host.view3d_scene(self.panel.layers())
        text = scene_text(scene)
        if (force or text != self._last_scene) and self.link.send(scene):
            self._last_scene = text

    def _frame_visible(self) -> bool:
        if self._standalone:
            return True
        if self._popped_out:
            return self._window is not None and self._window.isVisible() and not self._window.isMinimized()
        return self._dock is not None and self._dock.isVisible() and not self._host.isMinimized()

    def _update_visible(self, force: bool = False) -> None:
        """Sends visible true/false when it changed (or always, with force)."""
        visible = self._frame_visible()
        if force or visible != self._visible:
            self._visible = visible
            self.link.send({"type": "visible", "value": visible})

    def _send_camera(self, camera: dict) -> None:
        self.panel.set_status("")
        self.link.send({"type": "camera", **camera})

    def _look_at_selected(self) -> None:
        object_id = self._host.view3d_selected_id()
        if object_id is None:
            self.panel.set_status("Select an object on the map or in the Object Browser first")
            return
        self._send_camera({"mode": "look_at", "id": object_id})

    # --- messages from the viewer ----------------------------------------

    def _on_message(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "selected":
            object_id = message.get("id")
            # The SUT has no marker to select (plan ruling 5).
            if isinstance(object_id, str) and object_id.isdigit():
                self._host.view3d_select(int(object_id))
        elif kind == "edit":
            try:
                self._host.view3d_edit(message)
                self.panel.set_status("")
            except EditRejected as error:
                logger.warning("3D View: edit refused: %s", error)
                self.panel.set_status(f"Not applied: {error}")
            # Applied or not, the viewer redraws the object where FlightCore
            # now has it (a refused drag snaps back).
            self._send_scene(force=True)
        elif kind == "key":
            if message.get("key") == "F11":
                self._toggle_full_screen()
            elif message.get("key") == "Esc":
                self._leave_full_screen()
        elif kind == "camera_pose":
            try:
                self._camera = {key: float(message[key]) for key in _CAMERA_KEYS}
            except (KeyError, TypeError, ValueError):
                logger.warning("3D View: bad camera_pose %r", message)
        else:
            logger.warning("3D View: unknown message %r", message)
```

`ViewerLink.send` (Task 7) returns `False` and sends nothing before `ready` or after the connection is gone; the controller relies on that for camera buttons pressed before `ready`.

- [ ] **Step 8: Extend the check: panel and controller**

Append to `tests/check_view3d_panel.py`:

```python
from fgcore.view3d import controller as controller_module  # noqa: E402
from fgcore.view3d.controller import View3DController  # noqa: E402
from fgcore.view3d.panel import NOT_BUILT_TEXT, STANDALONE_TEXT, View3DPanel  # noqa: E402
from fgcore.view3d.scene_feed import DEFAULT_LAYERS, EditRejected  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_fc3d.py")


def wait_until(predicate, timeout_s: float) -> bool:
    """Runs the Qt event loop until predicate() is true or timeout_s passes."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


def recorded(path: Path) -> list[dict]:
    """The messages the fake viewer received, in order."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def types(path: Path) -> list[str]:
    return [m["type"] for m in recorded(path)]


class FakeHost(QMainWindow):
    """The MainWindow side of the host contract, recording each call."""

    def __init__(self):
        super().__init__()
        self.scenes = 0
        self.selected: list[int] = []
        self.edits: list[dict] = []
        self.selection: str | None = None

    def view3d_scene(self, layers: dict) -> dict:
        self.scenes += 1
        return {"type": "scene", "objects": [], "routes": [], "basemap": None, "labels_dir": None,
                "layers": dict(layers), "trail_seconds": 300.0}

    def view3d_state(self) -> dict:
        return {"type": "state", "t": time.monotonic(), "moving": [], "beams": [], "access": []}

    def view3d_select(self, marker_id: int) -> None:
        self.selected.append(marker_id)

    def view3d_edit(self, message: dict) -> None:
        self.edits.append(message)
        if "facing_deg" in message:
            raise EditRejected("turning refused for the check")

    def view3d_selected_id(self) -> str | None:
        return self.selection


def make_controller(mode: str, record: Path, embed_ok: bool = True) -> tuple[View3DController, list[int]]:
    """A controller running the fake viewer in mode, with the panel's
    embed replaced by a stand-in returning embed_ok (and recording the
    hwnd it was given)."""
    embedded: list[int] = []
    control = View3DController(host, settings, command=[sys.executable, FAKE], log_path=tmp / "fc3d.log",
                               env={"FAKE_FC3D_MODE": mode, "FAKE_FC3D_RECORD": str(record)})

    def fake_embed(hwnd: int) -> bool:
        embedded.append(hwnd)
        return embed_ok

    control.panel.embed = fake_embed
    control._check_embed = lambda: None  # no real window to check offscreen
    return control, embedded


# 3. The panel alone: default toggles, a toggle emits the whole dict, the
#    Rings choice, F11/Esc signals exist, message page with Restart.
panel = View3DPanel()
assert panel.layers() == DEFAULT_LAYERS, panel.layers()
emitted: list[dict] = []
panel.layers_changed.connect(emitted.append)
panel._toggles["beams"].setChecked(False)
assert emitted and emitted[-1]["beams"] is False
panel._rings.setCurrentIndex(panel._rings.findData("dome"))
assert emitted[-1]["rings"] == "dome"
panel.set_layers({"labels": False})
assert panel.layers()["labels"] is False and panel.layers()["beams"] is True
panel.show_message("x", restart=True)
assert panel.restart_visible() and panel.message_text() == "x"
print("ok panel toolbar")

host = FakeHost()
host.show()

# 4. A normal start: embed gets the viewer's hwnd; the scene, visible true
#    and states arrive; the chatty viewer's messages reach the host.
record = tmp / "chatty.txt"
control, embedded = make_controller("chatty", record)
control.open()
assert wait_until(lambda: embedded, 10), "the controller never embedded"
assert embedded == [12345]
assert wait_until(lambda: types(record).count("state") >= 3, 5), types(record)
got = types(record)
assert got[0] == "scene" and "visible" in got, got
assert recorded(record)[got.index("visible")]["value"] is True
assert wait_until(lambda: host.selected == [7] and len(host.edits) == 2, 5), (host.selected, host.edits)
assert control.panel.status_text().startswith("Not applied: turning refused"), control.panel.status_text()
assert control._camera == {"lat": 13.0, "lon": 77.0, "alt_m": 900.0, "heading_deg": 10.0, "pitch_deg": -40.0,
                           "range_m": 5000.0}, control._camera
# The fake sent F11: the view popped out to full screen.
assert control._popped_out and control._window is not None and control._window.isFullScreen()
print("ok start, feed and viewer messages")

# 5. Edits resend the scene; a toolbar change resends it at once; camera
#    buttons send camera messages; Look at with nothing selected says so.
scenes_before = types(record).count("scene")
control.panel._toggles["labels"].setChecked(False)
assert wait_until(lambda: types(record).count("scene") > scenes_before, 3)
assert recorded(record)[-1]["type"] in ("scene", "state", "visible")
control.panel.look_at_requested.emit()
assert control.panel.status_text().startswith("Select an object")
host.selection = "7"
control.panel.look_at_requested.emit()
control.panel.camera_requested.emit({"mode": "follow_sut"})
assert wait_until(lambda: [m for m in recorded(record) if m["type"] == "camera"], 3)
cameras = [m for m in recorded(record) if m["type"] == "camera"]
assert cameras[0] == {"type": "camera", "mode": "look_at", "id": "7"}, cameras
assert cameras[-1] == {"type": "camera", "mode": "follow_sut"}, cameras
print("ok scene resend and camera buttons")

# 6. Esc leaves full screen; Dock puts it back in the main window; a
#    minimised window sends visible false and stops states.
control._leave_full_screen()
assert not control._window.isFullScreen()
control._toggle_pop_out()
assert not control._popped_out and control._dock.isVisible() and not control._window.isVisible()
control._toggle_pop_out()
assert control._popped_out and control._window.isVisible()
control._window.showMinimized()
assert wait_until(lambda: control._visible is False, 3), "minimising never sent visible false"
assert {"type": "visible", "value": False} in recorded(record)
states = types(record).count("state")
wait_until(lambda: False, 0.5)
assert types(record).count("state") == states, "states kept coming while minimised"
control._window.showNormal()
assert wait_until(lambda: control._visible is True, 3)
print("ok full screen, dock/pop out, minimise")

# 7. Closing sends quit, ends the viewer and saves the frame state.
control.close()
assert wait_until(lambda: not control.link.running, 6), "viewer still running after close"
assert types(record)[-1] == "quit", types(record)[-3:]
state = settings.get_view3d_state()
assert state["popped_out"] is True and state["layers"]["labels"] is False and state["camera"]["range_m"] == 5000.0
assert state["geometry"], "the window geometry was not saved"
print("ok close saves state")

# 8. Reopening restores the toggles and the camera (sent as a pose).
record2 = tmp / "reopen.txt"
control2, _embedded = make_controller("ok", record2)
assert control2.panel.layers()["labels"] is False
control2.open()
assert wait_until(lambda: "camera" in types(record2), 10), types(record2)
pose = [m for m in recorded(record2) if m["type"] == "camera"][0]
assert pose["mode"] == "pose" and pose["range_m"] == 5000.0, pose
control2.shutdown()
assert not control2.link.running, "shutdown left the viewer running"
print("ok reopen restores camera and toggles")

# 9. Embedding refused: the viewer is told to go standalone.
settings.set_view3d_state({})
record3 = tmp / "standalone.txt"
control3, _embedded = make_controller("ok", record3, embed_ok=False)
control3.open()
assert wait_until(lambda: "standalone" in types(record3), 10), types(record3)
assert control3.panel.message_text() == STANDALONE_TEXT
control3.shutdown()
print("ok standalone fallback")

# 10. A crash shows "3D View stopped" with Restart; Restart starts again.
record4 = tmp / "crash.txt"
control4, embedded4 = make_controller("crash", record4)
control4.open()
assert wait_until(lambda: control4.panel.message_text().startswith("3D View stopped"), 10)
assert control4.panel.restart_visible() and str(tmp / "fc3d.log") in control4.panel.message_text()
control4.panel.restart_requested.emit()
assert wait_until(lambda: len(embedded4) == 2, 10), "Restart did not start the viewer again"
control4.shutdown()
print("ok crash and restart")

# 11. The user closing a standalone viewer (exit 0) closes the 3D View.
control5, _embedded = make_controller("userclose", tmp / "userclose.txt")
control5.open()
assert wait_until(lambda: not control5.is_open, 10), "a user close did not close the 3D View"
print("ok user close")

# 12. No viewer built: the frame says so, with Restart, and starts nothing.
real_exe = controller_module.VIEWER_EXE
controller_module.VIEWER_EXE = tmp / "missing" / "fc3d.exe"
control6 = View3DController(host, settings, log_path=tmp / "fc3d.log")
control6.open()
assert control6.panel.message_text() == NOT_BUILT_TEXT and not control6.link.running
control6.shutdown()
controller_module.VIEWER_EXE = real_exe
print("ok viewer not built")
```

- [ ] **Step 9: Run the check**

Run: `python tests/check_view3d_panel.py`
Expected: every `ok …` line through `ok viewer not built`.

Notes for the implementer:
- If offscreen Qt does not report `isMinimized()` after `showMinimized()`, drive the window state directly in the check with `control._window.setWindowState(Qt.WindowMinimized)` (and `Qt.WindowNoState` to restore), and say so in the report.
- Do not weaken any other assert.

- [ ] **Step 10: Wire MainWindow**

In `fgcore/gui/main_window.py`:

1. **Imports.** Next to the other `fgcore` imports, add:

```python
from typing import NamedTuple

from fgcore.view3d.beams import beam_shapes
from fgcore.view3d.controller import View3DController
from fgcore.view3d.models import resolve_model, sut_model
from fgcore.view3d.scene_feed import (KIND_NAMES, SceneInputs, StateInputs, SutState, access_entries, build_scene,
                                      build_state, route_points, sut_route_alt_m, validate_edit)
```

Put `from typing import NamedTuple` with the stdlib imports at the top. The rest go in the module's `fgcore` import block, in alphabetical position.

2. **Module level.** Under `_DEFAULT_WEDGE_RADIUS_KM = 50.0`:

```python
# How long the 3D View keeps the SUT's and each aircraft's trail.
_VIEW3D_TRAIL_SECONDS = 300.0


class _CoverageItem(NamedTuple):
    """One enabled radar or sensor attachment, ready to draw: its owner
    (None = the SUT), where the owner is now, the attachment, a radar's
    resolved antenna, the direction it tracks or points at (None when
    unknown) and how far its coverage reaches in km. Shared by the 2D
    wedges (_coverage_wedges) and the 3D beams (view3d_state)."""
    owner_id: int | None
    observer: EndState
    attachment: Attachment
    antenna: AntennaSettings | None
    ref: tuple[float, float] | None
    radius_km: float
```

`EndState`, `Attachment` and `AntennaSettings` are already imported (from `fgcore.attachments`).

3. **Last telemetry sample.** In `__init__`, next to `self._last_sut_sample_received_at: float | None = None`:

```python
        # The last telemetry sample, for the 3D View's SUT pose (heading,
        # pitch and roll). None before the first sample and after
        # _disconnect, so the 3D View shows no stale access lines.
        self._last_sut_sample: TelemetrySample | None = None
```

`TelemetrySample` is already imported (`fgcore.models.telemetry`).

In `_on_sample`, after `self._last_aircraft_heading_deg = sample.heading_deg`, add `self._last_sut_sample = sample`. In `_disconnect`, next to `self._last_sut_sample_received_at = None`, add `self._last_sut_sample = None`.

4. **The controller.** In `__init__`, immediately before `self._build_menus()`:

```python
        # The 3D View (fgcore/view3d): built now, started from
        # View ▸ 3D View. Its log sits next to the database.
        self._view3d = View3DController(self, self._settings_store,
                                        log_path=self._db_path.parent / "fc3d.log",
                                        dted_dir=DEFAULT_DTED_FOLDER)
```

5. **The menu action.** In `_build_menus`, after the first `view.addSeparator()` (the one right after the dock toggle loop), add:

```python
        self._view3d_action = view.addAction("3D View")
        self._view3d_action.setToolTip("Open the 3D View: terrain, map imagery, the SUT, every emitter and "
                                       "their coverage, docked or in its own window")
        self._view3d_action.triggered.connect(lambda: self._view3d.open())
```

6. **Shutdown.** In `closeEvent`, immediately before `self._save_workspace_state()`:

```python
        # Quits fc3d.exe (killed by PID after 3 s) and saves the 3D View's
        # frame state, so no viewer outlives FlightCore.
        self._view3d.shutdown()
```

7. **The `_coverage_items` refactor.** Replace `_coverage_wedges` (`fgcore/gui/main_window.py:3741-3793`) with these two methods. The 2D output must stay exactly the same.

```python
    def _coverage_items(self) -> tuple[float, list[_CoverageItem]]:
        """FlightCore's simulation time now and every enabled radar and
        sensor attachment ready to draw, for the 2D wedges and the 3D
        beams. Owners without a position this tick (an aircraft before
        its first tick, the SUT before telemetry) are skipped. A radar's
        ref is where its antenna tracks; a targeted sensor's is its
        target's direction; both None when unknown. Radius: the owner's
        range ring (or _DEFAULT_WEDGE_RADIUS_KM), a sensor's own maximum
        range when it has one (plan ruling 19)."""
        sut = self._sut_end_state()
        platforms = {}
        for marker in self._emitter_markers:
            state = self._platform_map_state(marker) if marker.id is not None else None
            if state is not None:
                platforms[marker.id] = (marker, state)
        now_s = self._sim_elapsed_clock.now()
        owners = [(None, sut, None)] + [(mid, state, marker) for mid, (marker, state) in platforms.items()]
        platform_states = {mid: state for mid, (_marker, state) in platforms.items()}
        items = []
        for owner_id, observer, marker in owners:
            if observer is None:
                continue
            ring_km = marker.range_km if marker is not None and marker.range_km else _DEFAULT_WEDGE_RADIUS_KM
            for attachment in self._attachments_by_owner.get(owner_id, []):
                # Only enabled radars and sensors have a coverage volume; an
                # Antenna, Transmitter or Receiver draws nothing.
                if not attachment.enabled or attachment.type not in (AttachmentType.RADAR, AttachmentType.SENSOR):
                    continue
                ref = None
                antenna = None
                if attachment.type is AttachmentType.RADAR:
                    antenna = self._antenna_for(attachment)
                    ref = self._track_az_el(antenna, observer, sut, platform_states)
                elif attachment.sensor.pointing == POINT_TARGETED:
                    ref = self._ref_az_el(attachment, observer, sut, platform_states)
                radius = ring_km
                if attachment.type is AttachmentType.SENSOR and attachment.sensor.max_range_km is not None:
                    radius = attachment.sensor.max_range_km
                items.append(_CoverageItem(owner_id, observer, attachment, antenna, ref, radius))
        return now_s, items

    def _coverage_wedges(self) -> list[CoverageWedge]:
        """Every enabled attachment's 2D wedge (fov_wedge) from its owner's
        position, for MapView. A radar draws its sector (sector antenna) or
        its -3 dB beam where it points now, plus for a scanning radar its
        faint coverage over a full scan and a sweep line. Antenna,
        Transmitter and Receiver attachments draw nothing. All-round radars
        and 180° cones have none. A targeted sensor's wedge needs its
        target's position this tick; without it (no SUT telemetry yet) it
        draws nothing."""
        now_s, items = self._coverage_items()
        wedges = []
        for item in items:
            observer, attachment, antenna, radius = item.observer, item.attachment, item.antenna, item.radius_km
            is_radar = attachment.type is AttachmentType.RADAR
            wedge = fov_wedge(attachment, observer, now_s, item.ref, antenna)
            if wedge is not None:
                wedges.append(CoverageWedge(observer.lat, observer.lon, wedge[0], wedge[1], radius, is_radar))
            if is_radar and is_scanning(antenna):
                coverage = scan_coverage(antenna, observer)
                if coverage is not None:
                    wedges.append(CoverageWedge(observer.lat, observer.lon, coverage[0], coverage[1], radius,
                                                True, "faint"))
                direction = beam_direction(antenna, observer, now_s, item.ref)
                if direction is not None:
                    wedges.append(CoverageWedge(observer.lat, observer.lon, direction[0], 0.0, radius,
                                                True, "line"))
        return wedges
```

8. **The host methods.** Put them in a block after `_coverage_wedges`:

```python
    # --- 3D View host (fgcore/view3d/controller.py calls these) -------------

    def view3d_scene(self, layers: dict) -> dict:
        """The 3D View's scene message: the SUT with its aircraft's model,
        every emitter with its model (an airborne emitter's is the
        app-wide emitter model setting, every other kind's its Platform
        Profile), the routes the 2D map previews, the map's active tile
        folders, the toolbar toggles and the trail length."""
        fg_root = self._settings_store.get_fg_root_path()
        airborne_model = self._settings_store.get_emitter_model_path()
        profile_paths: dict = {}
        models = {}
        for marker in self._emitter_markers:
            if marker.id is None or marker.kind not in KIND_NAMES:
                continue
            if marker.kind is MarkerKind.EMITTER_AIRBORNE:
                path = airborne_model
            else:
                if marker.kind not in profile_paths:
                    profile_paths[marker.kind] = self._platform_profile_store.get(marker.kind).model_path
                path = profile_paths[marker.kind]
            models[marker.id] = resolve_model(path, fg_root) if path else None
        sut_points, emitter_points = self._map_panel.map_view.pattern_previews()
        routes = []
        if sut_points:
            routes.append(("sut", route_points(sut_points, sut_route_alt_m(self._last_aircraft_altitude_ft or 0.0))))
        for marker_id, points in emitter_points.items():
            state = self._airborne_emitter_state.get(marker_id)
            if state is not None and points:
                altitude_ft = state.get("target_altitude_ft", state["altitude_ft"])
                routes.append((str(marker_id), route_points(points, altitude_ft * 0.3048)))
        basemap, labels = self._map_panel.map_view.active_tile_dirs()
        return build_scene(SceneInputs(
            markers=list(self._emitter_markers), models=models,
            sut_name=self._settings_store.get_aircraft_id() or "SUT",
            sut_model=sut_model(self._settings_store.get_aircraft_id(), fg_root,
                                self._settings_store.get_custom_aircraft_dir()),
            routes=routes, basemap=basemap, labels_dir=labels, layers=layers,
            trail_seconds=_VIEW3D_TRAIL_SECONDS, default_mast_height_m=_LOS_DEFAULT_MAST_HEIGHT_M))

    def view3d_state(self) -> dict:
        """The 3D View's state message: the SUT's last telemetry pose,
        each airborne emitter's live pose, every radar and sensor beam
        (the same items as the 2D wedges) and the platform sensors'
        access lines to the SUT. With no telemetry (never connected, or
        disconnected) there is no SUT pose and no access line."""
        sample = self._last_sut_sample
        sut = None
        if sample is not None:
            sut = SutState(sample.latitude_deg, sample.longitude_deg, sample.altitude_ft * 0.3048,
                           sample.heading_deg, sample.pitch_deg, sample.roll_deg)
        airborne = {m.id: self._airborne_emitter_state[m.id] for m in self._emitter_markers
                    if m.kind is MarkerKind.EMITTER_AIRBORNE and m.id in self._airborne_emitter_state}
        now_s, items = self._coverage_items()
        beams = []
        for item in items:
            owner = "sut" if item.owner_id is None else str(item.owner_id)
            beams.extend(beam_shapes(owner, item.attachment, item.observer, now_s, item.ref, item.antenna,
                                     item.radius_km * 1000.0))
        access = access_entries(self._attachment_readouts, self._attachments_by_owner) if sut is not None else []
        return build_state(StateInputs(time.monotonic(), sut, airborne, beams, access))

    def view3d_select(self, marker_id: int) -> None:
        """An object clicked in the 3D View: selected on the map and in the
        Object Browser, like a map click."""
        if self._marker_by_id(marker_id) is None:
            return
        self._map_panel.map_view.set_selected_marker(marker_id)
        self._on_map_marker_selected(marker_id)

    def view3d_edit(self, message: dict) -> None:
        """An object moved or turned in the 3D View: checked by
        validate_edit (EditRejected propagates to the controller) and
        applied exactly like the Properties window's Apply."""
        markers = {m.id: m for m in self._emitter_markers if m.id is not None}
        marker_id, fields = validate_edit(message, markers)
        self._apply_marker_fields(marker_id, fields)

    def view3d_selected_id(self) -> str | None:
        """The selected emitter's id for Look at selected, or None when
        nothing (or a waypoint, the scenario or the SUT row) is selected."""
        object_id = self._selected_object_id
        if object_id is None or object_id < 1:
            return None
        marker = self._marker_by_id(object_id)
        return str(object_id) if marker is not None and marker.kind in KIND_NAMES else None
```

- [ ] **Step 11: Extend the check: MainWindow wiring**

Append to `tests/check_view3d_panel.py`:

```python
# 13. MainWindow: the View menu action, the host methods and shutdown.
#     A temporary database, so nothing touches the real one.
import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402

main = mw.MainWindow(db_path=str(tmp / "main.sqlite3"))
assert main._view3d_action.text() == "3D View"
assert main._view3d_action in main._menus["view"].actions()
main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
marker = [m for m in main._marker_store.load_all() if m.kind.is_emitter][0]
scene = main.view3d_scene(dict(DEFAULT_LAYERS))
assert scene["type"] == "scene" and scene["objects"][0]["id"] == "sut"
sam = [o for o in scene["objects"] if o["id"] == str(marker.id)][0]
assert sam["kind"] == "facility" and sam["editable"] and abs(sam["lat"] - 13.2) < 1e-9
state = main.view3d_state()
assert state["type"] == "state" and state["access"] == [], "no telemetry: no access lines"
assert all(m["id"] != "sut" for m in state["moving"]), "no telemetry: no SUT pose"
main.view3d_edit({"type": "edit", "id": str(marker.id), "facing_deg": 450.0})
assert main._marker_by_id(marker.id).facing_deg == 90.0
try:
    main.view3d_edit({"type": "edit", "id": "999999", "facing_deg": 0.0})
    raise AssertionError("an unknown id must be refused")
except EditRejected:
    pass
main.view3d_select(marker.id)
assert main._selected_object_id == marker.id and main.view3d_selected_id() == str(marker.id)
now_s, items = main._coverage_items()
assert isinstance(now_s, float) and all(isinstance(i, mw._CoverageItem) for i in items)
assert isinstance(main._coverage_wedges(), list)
main._view3d.shutdown()
print("ok MainWindow wiring")

print("VIEW3D_PANEL_OK")
```

Run: `python tests/check_view3d_panel.py`
Expected: `ok MainWindow wiring`, then `VIEW3D_PANEL_OK`.

Then re-run the existing checks that exercise `_coverage_wedges`, to show the refactor did not change the 2D output. Find them with `grep -l "_coverage_wedges\|CoverageWedge" tests/*.py` and run each with `python`. List them and their results in the report.

- [ ] **Step 12: Write the real-viewer embed check**

`tests/check_view3d_embed.py`:

```python
"""Embeds the real viewer (viewer3d/bin/fc3d.exe) in a real, briefly
shown FlightCore frame and checks the Win32 side the offscreen checks
cannot see (spec section 8): after ready its window sits inside the
dock's main window (GetAncestor GA_ROOT); after Pop out it sits inside
the popped-out window and the viewer process is the same one; closing
ends it cleanly. Nothing is clicked or typed: it only shows windows and
reads window handles.

    python tests/check_view3d_embed.py

Prints VIEW3D_EMBED_OK, or VIEW3D_EMBED_SKIPPED and exits 2 when the
viewer is not built."""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

from fgcore.settings_store import AppSettingsStore  # noqa: E402
from fgcore.view3d.controller import VIEWER_EXE, View3DController  # noqa: E402
from fgcore.view3d.panel import window_root  # noqa: E402

if not VIEWER_EXE.is_file():
    print("VIEW3D_EMBED_SKIPPED: build viewer3d first")
    sys.exit(2)

app = QApplication.instance() or QApplication(sys.argv)
tmp = Path(tempfile.mkdtemp(prefix="view3d_embed_"))


def wait_until(predicate, timeout_s: float) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    app.processEvents()
    return predicate()


class Host(QMainWindow):
    """A bare main window answering the host contract with an empty scene."""

    def view3d_scene(self, layers):
        return {"type": "scene", "objects": [{"id": "sut", "kind": "sut", "name": "SUT", "lat": None, "lon": None,
                                              "alt_m": None, "mast_height_m": 0.0, "facing_deg": 0.0,
                                              "range_m": None, "model": None, "editable": False}],
                "routes": [], "basemap": None, "labels_dir": None, "layers": layers, "trail_seconds": 300.0}

    def view3d_state(self):
        return {"type": "state", "t": time.monotonic(), "moving": [], "beams": [], "access": []}

    def view3d_select(self, marker_id):
        pass

    def view3d_edit(self, message):
        pass

    def view3d_selected_id(self):
        return None


host = Host()
host.resize(1000, 700)
host.show()
control = View3DController(host, AppSettingsStore(tmp / "s.sqlite3"), log_path=tmp / "fc3d.log")
control.open()
assert wait_until(lambda: control.panel.hwnd is not None, 30), \
    f"viewer not embedded: {control.panel.message_text()} (log {tmp / 'fc3d.log'})"
hwnd, pid = control.panel.hwnd, control.link.pid
assert wait_until(lambda: window_root(hwnd) == int(host.winId()), 5), "the viewer's window is not inside FlightCore's"
print("ok docked: viewer window", hwnd, "inside the main window, pid", pid)

control._toggle_pop_out()
assert wait_until(lambda: window_root(hwnd) == int(control._window.winId()), 5), \
    "after Pop out the viewer's window is not inside the 3D View window"
assert control.link.pid == pid and control.panel.hwnd == hwnd, "popping out restarted the viewer"
print("ok popped out: same window, same process")

control._toggle_pop_out()
assert wait_until(lambda: window_root(hwnd) == int(host.winId()), 5), "docking back lost the viewer's window"
print("ok docked again")

control.close()
assert wait_until(lambda: not control.link.running, 6), "the viewer did not quit"
print("VIEW3D_EMBED_OK")
```

- [ ] **Step 13: Run the embed check**

Task 6 already built the real viewer, so run: `python tests/check_view3d_embed.py`
Expected: three `ok` lines and `VIEW3D_EMBED_OK`.

This briefly shows a FlightCore window and the viewer on screen. It does not touch the mouse or keyboard.
- If it fails, read the printed log path, fix the cause, and say in the report what failed and why.
- If the viewer is not built in your worktree, build it first with `viewer3d/build.sh`; see Task 1's build step.

- [ ] **Step 14: Commit**

```bash
git add fgcore/view3d/panel.py fgcore/view3d/controller.py fgcore/settings_store.py \
        fgcore/gui/widgets/map_view.py fgcore/gui/main_window.py \
        tests/check_view3d_panel.py tests/check_view3d_embed.py
git commit -m "feat(view3d): 3D View frame, controller and MainWindow wiring

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 10: Ship the viewer in the FlightCore setup and check it after install

**Files:**
- Modify:
  - `installer/build.py`: an optional `devkit_dir` key, `build_viewer()`, and the stage step copying and self-testing the viewer;
  - `installer/selfcheck.py`: `check_viewer3d(app_dir)`, called from `run_all`, plus its docstring;
  - `installer/flightcore.iss`: uninstall removes `fc3d.log`;
  - `installer/local_paths.example.json`: shows `devkit_dir`;
  - `tests/check_installer_selfcheck.py`: a check 7 for `check_viewer3d`.

**Interfaces:**
- Consumes:
  - Task 1: `viewer3d/build.sh` (builds, tests and installs into `viewer3d/bin`, then bundles every DLL, plugin and data folder; it prints `BUILD_FC3D_OK`);
  - `fc3d.exe --selftest OUT.png --data-root DIR [--dted-dir DIR] --log PATH`, which prints `SELFTEST_OK frame_ms=…` and exits 0 when it passes. The DTED folder defaults to `<data-root>/terrain_data/dted`.
  - E0: `installer/build.py`'s `_optional_local_dir`, `msys_bash(root, script, env)`, `run`, `load_local_paths`, `stage_flightcore`, `SourceError`; `flightcore.iss` already ships `{#AppDir}\*` recursively, so `app/viewer3d/bin` is installed with no `.iss` change.
- Produces:
  - `installer/build.py`: `VIEWER_DEVKIT_DIR`, `VIEWER_DIR`, `build_viewer() -> Path` (the built `viewer3d/bin`) and `selftest_viewer(bin_dir, data_root, dted_dir)`;
  - `installer/selfcheck.py`: `check_viewer3d(app_dir) -> list[tuple[str, bool, str]]` labelled `3D viewer`, plus `VIEWER_SELFTEST_TIMEOUT_S = 180`.

**Rulings this task applies:**
- The stage step builds the viewer from the checkout with the installed C++ DevKit (`devkit_dir`, default `C:/msys64`). If the DevKit is not installed, stage stops and says which setup to install. The built `viewer3d/bin` is git-ignored, so `git archive` never carries it; the stage step copies it into `stage/flightcore/app/viewer3d/bin`.
- The staged copy is self-tested with only `System32` on `PATH`. A missing DLL therefore fails the build here, not on the target PC.

- [ ] **Step 1: Write the failing selfcheck test**

Add a check 7 at the end of the `with` block in `tests/check_installer_selfcheck.py`, after check 6:

```python
    # 7. The 3D viewer: missing fails and names the file; a program that
    #    is not the viewer fails; the real built viewer (when this
    #    checkout has one) passes with its SELFTEST_OK line.
    name, ok, detail = selfcheck.check_viewer3d(tmp)[0]
    assert name == "3D viewer" and not ok and "fc3d.exe" in detail and "missing" in detail, detail
    fake_bin = tmp / "fakeapp" / "viewer3d" / "bin"
    fake_bin.mkdir(parents=True)
    (fake_bin / "fc3d.exe").write_bytes(b"not a program")
    name, ok, detail = selfcheck.check_viewer3d(tmp / "fakeapp")[0]
    assert not ok, "a file that is not the viewer must fail"
    built = REPO / "viewer3d" / "bin" / "fc3d.exe"
    if built.is_file():
        real_app = tmp / "realapp"
        (real_app / "terrain_data").mkdir(parents=True)
        # The viewer reads <data-root>/terrain_data/dted and fgcore/data;
        # link the real ones in rather than copying gigabytes.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(real_app / "terrain_data" / "dted"),
                        str(_main_checkout_dted())], check=True, capture_output=True)
        subprocess.run(["cmd", "/c", "mklink", "/J", str(real_app / "fgcore"), str(REPO / "fgcore")],
                       check=True, capture_output=True)
        subprocess.run(["cmd", "/c", "mklink", "/J", str(real_app / "viewer3d"), str(REPO / "viewer3d")],
                       check=True, capture_output=True)
        name, ok, detail = selfcheck.check_viewer3d(real_app)[0]
        assert ok and "SELFTEST_OK" in detail, detail
        for junction in ("terrain_data/dted", "fgcore", "viewer3d"):
            (real_app / junction).rmdir()  # removes the junction only, never its target
        print("  check_viewer3d passed on the built viewer:", detail)
    else:
        print("  viewer3d not built in this checkout: the real-viewer part of check 7 was skipped")
```

The test removes each junction with `Path.rmdir()`, which deletes only the link. `TemporaryDirectory` cleanup must never follow a junction into the real folders, so all three are removed before the `with` block ends.

- [ ] **Step 2: Run it and see it fail**

Run: `python tests/check_installer_selfcheck.py`
Expected: `AttributeError: module 'selfcheck' has no attribute 'check_viewer3d'`.

- [ ] **Step 3: Add `check_viewer3d`**

In `installer/selfcheck.py`, add `import subprocess` to the imports. After `TILE_FOLDERS`, add:

```python
# How long the viewer's own self-test may take (it loads DTED, renders
# about 2 000 frames and writes a PNG; a few seconds on this PC).
VIEWER_SELFTEST_TIMEOUT_S = 180
```

After `check_dted`:

```python
def check_viewer3d(app_dir) -> list:
    """Runs the 3D viewer's own self-test (fc3d.exe --selftest) in the
    FlightCore folder. It renders the terrain, imagery and a test scene
    off screen and exits 0 only if every part works. The PNG and the log
    go to a temporary folder that is deleted afterwards. Passes on exit 0
    and reports the viewer's SELFTEST_OK line; otherwise reports the
    exit code and the viewer's last output line."""
    label = "3D viewer"
    exe = Path(app_dir) / "viewer3d" / "bin" / "fc3d.exe"
    if not exe.is_file():
        return [(label, False, f"{exe} is missing")]
    with tempfile.TemporaryDirectory(prefix="fc3d-selfcheck-") as tmp:
        cmd = [str(exe), "--selftest", str(Path(tmp) / "selftest.png"), "--data-root", str(app_dir),
               "--log", str(Path(tmp) / "selftest.log")]
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=VIEWER_SELFTEST_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [(label, False, f"{type(exc).__name__}: {exc}")]
    lines = [line for line in (done.stdout or "").splitlines() if line.strip()]
    last = lines[-1] if lines else "(no output)"
    if done.returncode != 0:
        return [(label, False, f"exit {done.returncode}: {last}")]
    return [(label, True, last)]
```

In `run_all`, right after the `check_dted` line:

```python
    results += check_viewer3d(app_dir)
```

In the module docstring, replace the sentence that begins "The only thing it writes is one temporary file" with:

```
It writes only temporary files: one created and deleted at once to test
that the folder is writable, and the 3D viewer's self-test picture and
log in a temporary folder that is deleted afterwards. Reading the
settings creates the database if FlightCore has never run, exactly as
FlightCore would.
```

- [ ] **Step 4: Run the selfcheck test**

Run: `python tests/check_installer_selfcheck.py`
Expected:
- with the viewer built (Task 1 onwards), the `check_viewer3d passed on the built viewer: SELFTEST_OK frame_ms=…` line;
- then `INSTALLER_SELFCHECK_OK`.

- [ ] **Step 5: Build and stage the viewer in `build.py`**

In `installer/build.py`, after `VCPKG_DIR = …`:

```python
# The installed C++ DevKit (installer/cppdevkit.iss) whose UCRT64
# toolchain builds the 3D viewer during the FlightCore stage step.
VIEWER_DEVKIT_DIR = _optional_local_dir("devkit_dir", Path("C:/msys64"))
VIEWER_DIR = REPO_ROOT / "viewer3d"
```

After `export_tracked_files`:

```python
def build_viewer() -> Path:
    """Builds the 3D viewer from this checkout (viewer3d/build.sh: CMake,
    Ninja, the unit tests, install and bundle) with the installed C++
    DevKit, and returns viewer3d/bin. Stops the build when the DevKit is
    not installed or the build fails."""
    bash = VIEWER_DEVKIT_DIR / "usr" / "bin" / "bash.exe"
    if not bash.is_file():
        raise SourceError(f"the 3D viewer needs the C++ DevKit at {VIEWER_DEVKIT_DIR}: install "
                          "installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe, or set \"devkit_dir\" in "
                          "installer/local_paths.json")
    msys_bash(VIEWER_DEVKIT_DIR, 'cd "$(cygpath -u "$VIEWER_DIR")" && bash ./build.sh',
              {"VIEWER_DIR": str(VIEWER_DIR)})
    bin_dir = VIEWER_DIR / "bin"
    if not (bin_dir / "fc3d.exe").is_file():
        raise SourceError(f"viewer3d/build.sh finished but {bin_dir / 'fc3d.exe'} is missing")
    return bin_dir


def selftest_viewer(bin_dir: Path, data_root: Path, dted_dir: Path) -> None:
    """Runs fc3d.exe --selftest from bin_dir with only Windows' own
    folders on PATH, so a DLL the bundle forgot fails here and not on the
    target PC. The picture and log go to installer/cache."""
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    env = {"SystemRoot": system_root, "PATH": f"{system_root}\\system32;{system_root}",
           "TEMP": os.environ.get("TEMP", str(CACHE_DIR)), "TMP": os.environ.get("TMP", str(CACHE_DIR))}
    run([bin_dir / "fc3d.exe", "--selftest", CACHE_DIR / "fc3d_selftest.png", "--data-root", data_root,
         "--dted-dir", dted_dir, "--log", CACHE_DIR / "fc3d_selftest.log"], env=env)
```

In `stage_flightcore`, after the two lines that export the tracked files (`print("[stage] FlightCore files tracked by git")` and the `export_tracked_files` print), add:

```python
    print("[stage] 3D viewer (viewer3d/build.sh with the C++ DevKit)")
    shutil.copytree(build_viewer(), out / "app" / "viewer3d" / "bin")
    selftest_viewer(out / "app" / "viewer3d" / "bin", out / "app", Path(local["dted_dir"]))
```

In the "payload sizes" block, add the viewer to `measured` so its size is printed:

```python
    measured = {"app": out / "app", "viewer3d": out / "app" / "viewer3d" / "bin", "python": out / "python",
                "vlc": out / "vlc", "wheels": WHEELS_DIR}
```

Update the `stage_flightcore` docstring's first sentence to say that `app` also holds the built 3D viewer (`app/viewer3d/bin`).

In `installer/local_paths.example.json`, add the key:

```json
  "devkit_dir": "C:/msys64",
```

In `installer/flightcore.iss` `[UninstallDelete]`, add a line after `install.log`:

```
Type: files; Name: "{app}\fc3d.log"
```

Extend the comment above it so it also names the 3D View's log as a file the setup did not copy.

- [ ] **Step 6: Run the viewer part of the stage step**

The worktree has no E0 download cache. `installer/cache` is git-ignored and holds gigabytes in the main checkout, so the full `--stage stage` cannot run here. Run the two new functions directly instead. They need only the DevKit, which Task 1 installed. From PowerShell in the worktree:

```powershell
python -c "import sys; from pathlib import Path; sys.path.insert(0, 'installer'); import build; b = build.build_viewer(); build.selftest_viewer(b, build.REPO_ROOT, Path(r'D:\Project jaitra\FlightGear Saves\Flight Core V2\terrain_data\dted')); print('STAGE_VIEWER_OK')"
```

Expected:
- the build ending `BUILD_FC3D_OK`;
- the clean-PATH self-test printing `SELFTEST_OK frame_ms=…`;
- `STAGE_VIEWER_OK`.

Also run `python -c "import ast, pathlib; ast.parse(pathlib.Path('installer/build.py').read_text(encoding='utf-8')); print('ok')"`.

The full `python installer\build.py --only flightcore` runs from the main checkout after the merge. The controller does that; it is not part of this task.

- [ ] **Step 7: Commit**

```bash
git add installer/build.py installer/selfcheck.py installer/flightcore.iss installer/local_paths.example.json \
        tests/check_installer_selfcheck.py
git commit -m "feat(installer): build, ship and self-check the 3D viewer

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 11: Code walkthrough of the viewer (C++) and the overview

**Files:**
- Create, in `certification/code_walkthrough/`:
  - `view3d_overview.md`;
  - `view3d_build.md`, covering `viewer3d/CMakeLists.txt`, `build.sh` and `bundle.sh`;
  - `view3d_main_app.md`, covering `src/main.cpp`, `src/app.h` and `src/app.cpp`;
  - `view3d_log_window.md`, covering `src/log.{h,cpp}` and `src/window.{h,cpp}`;
  - `view3d_dted_earth.md`, covering `src/dted_index.{h,cpp}` and `src/earth.{h,cpp}`;
  - `view3d_messages_link.md`, covering `src/messages.{h,cpp}` and `src/link.{h,cpp}`;
  - `view3d_geometry_smoothing.md`, covering `src/geometry.{h,cpp}` and `src/smoothing.{h,cpp}`;
  - `view3d_objects_camera.md`, covering `src/objects.{h,cpp}` and `src/camera.{h,cpp}`;
  - `view3d_overlays.md`, covering `src/overlays.{h,cpp}`;
  - `view3d_edit.md`, covering `src/edit.{h,cpp}`;
  - `view3d_selftest.md`, covering `src/selftest.{h,cpp}` and every `viewer3d/tests/*.cpp`.

A header and its `.cpp` are one unit and share one record. The spec's "one record per file" is met per unit. That is a ruling: the spec is recorded in its Amendments, and an `.h` alone holds only declarations already described with its `.cpp`.

**Interfaces:**
- Consumes: the merged code of Tasks 1–6 as it stands in the worktree. Read every file in full: the records describe the code, not this plan. Where the code and the plan differ, the record follows the code and says so.
- Produces: the eleven records above, in the existing records' format (see `certification/code_walkthrough/property_pages.md`). Task 12 adds the Python records and every `INDEX.md` row.

**Format.** Copy it from the existing records:
- the title `# Code Walkthrough: <subject> (sub-project E1)`;
- the **Status** line, word for word from `property_pages.md`;
- **Lines of code (at time of writing)** per file, counted with `wc -l`;
- **Requirements traced (if any):** "None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.";
- `## 1. Purpose and Role`;
- `## 2. Walkthrough`, with one `###` subsection per class or group of free functions, **every function and method in file order**, saying what it does and how: its inputs, outputs, side effects, the maths, and the osgEarth/OSG calls it relies on;
- `## 3. Known limitations`: honest findings, each with where it is and what it costs;
- `## 4. Verification`: which check covers the file (Catch2 test names, `--selftest` lines, the Python checks) and what each proves.

Plain, direct prose. No marketing words. Units on every number.

**What `view3d_overview.md` must contain:**
1. **The whole design:**
   - the two processes;
   - why there is a separate program (ruling "a" from the design: crash isolation, Qt and OSG event loops kept apart, the C++ DevKit toolchain);
   - the folder layout;
   - the start-up sequence (`QTcpServer` on 127.0.0.1, port and token on the command line, `ready` with the hwnd, embedding, `standalone` fallback);
   - the frame (dock or window, full screen, visible, close → quit → kill after 3 s);
   - offline guarantees: no network layer configured, a local XYZ cache and DTED through a GDAL VRT. Say how the firewall-blocked proof in Task 1 showed it.
2. **The message format, field by field:** a table per message type, for both directions, with every field, its type, its unit, who sends it, when, and what the receiver does with it. Take the field lists from `src/messages.cpp`'s parser and `fgcore/view3d/scene_feed.py`, not from memory. The rules too:
   - one JSON object per line;
   - SI units;
   - string ids (`"sut"` or the marker id);
   - bad lines are logged and skipped on both sides.
3. **Trace 1, a FlightGear telemetry sample becoming a drawn frame.** Name every function on the path, in order:
   - UDP → `MainWindow._on_sample` (stores `_last_sut_sample`);
   - the controller's 100 ms timer → `MainWindow.view3d_state` → `build_state`, `beam_shapes`, `access_entries`;
   - `ViewerLink.send` → TCP;
   - the viewer's reader thread in `link.cpp` → `drain` → `parseLine` → `App::apply` → `ObjectSet::applyState` (`Smoother::push`) and `Overlays::applyState`;
   - the frame loop → `App::updateScene` → `ObjectSet::update` (`Smoother::at(now − kRenderDelay)`, scale) and `Overlays::update…` → `viewer.frame()`.

   Give the time budget at each hop (100 ms send period, 100 ms render delay, frame time) and the total latency from sample to pixels.
4. **Trace 2, a 3D drag becoming a saved emitter change.** Name every function on the path, in order:
   - the mouse PUSH → `EditHandler::handle` → `pickAt` (editable, handle or body);
   - DRAG → `terrainAt` and the ghost;
   - RELEASE → `makeEditPosition` / `makeEditFacing` → `Link::send`;
   - `ViewerLink` → `View3DController._on_message` → `MainWindow.view3d_edit` → `validate_edit` → `_apply_marker_fields` → `MarkerStore.update_fields` (saved in SQLite), `_push_placed_object` (FlightGear) and `_refresh_markers` (2D map);
   - the controller's forced `_send_scene` → `ObjectSet::applyScene` moving the real object, the ghost removed.

   Include the refused case (`EditRejected` → status note → the scene snaps the object back).
5. **Threads and ownership:**
   - the viewer's main thread versus the link's reader thread (what the mutex guards);
   - FlightCore's Qt main thread only;
   - who owns each OSG node (`ref_ptr`) and when each group is cleared.
6. **Performance:**
   - the targets (60 fps at 1920×1080 with 64 emitters; 2 ms per state on the Python side);
   - what the self-test measured on this PC (copy the `frame_ms` numbers from Tasks 5 and 10's reports or re-run `--selftest`);
   - what costs the most and why.
7. **A file map:** every E1 file, C++ and Python, with one line on its job and a link to its record.

- [ ] **Step 1: Read the code**

Read every file of `viewer3d/` in full: the sources, the tests, `CMakeLists.txt`, `build.sh` and `bundle.sh`. Also read `fgcore/view3d/` and the E1 parts of `fgcore/gui/main_window.py`; the overview's traces need them. Do not write from the plan.

- [ ] **Step 2: Write the ten per-unit records**

One file at a time, in the format above. For each record, check that every function and method in the unit has its own paragraph or table row:

```bash
grep -nE "^[A-Za-z].*\(.*\)\s*(const)?\s*\{$|^\s+[A-Za-z].*\(.*\)\s*(const|override)?\s*;$" viewer3d/src/<unit>.h viewer3d/src/<unit>.cpp
```

This lists the declarations and definitions. Tick each one off against the record.

- [ ] **Step 3: Write `view3d_overview.md`**

Follow the seven points above. Re-run the self-test for the performance numbers if Task 5's report does not have them:

```powershell
$env:PATH = "$env:SystemRoot\system32;$env:SystemRoot"
& "<worktree>\viewer3d\bin\fc3d.exe" --selftest "$env:TEMP\fc3d_doc.png" --data-root "<worktree>" --dted-dir "D:\Project jaitra\FlightGear Saves\Flight Core V2\terrain_data\dted" --log "$env:TEMP\fc3d_doc.log" | Out-Host
```

- [ ] **Step 4: Check every link and name**

Every relative link in the eleven files must point to a file that exists. Every function name quoted in backticks must exist in the code:

```bash
grep -ohE "\]\(([a-z0-9_]+\.md)\)" certification/code_walkthrough/view3d_*.md | sort -u
```

Then confirm each listed file exists. Grep the C++ and Python sources for any name you are not sure of.

- [ ] **Step 5: Commit**

```bash
git add certification/code_walkthrough/view3d_overview.md certification/code_walkthrough/view3d_build.md \
        certification/code_walkthrough/view3d_main_app.md certification/code_walkthrough/view3d_log_window.md \
        certification/code_walkthrough/view3d_dted_earth.md certification/code_walkthrough/view3d_messages_link.md \
        certification/code_walkthrough/view3d_geometry_smoothing.md \
        certification/code_walkthrough/view3d_objects_camera.md certification/code_walkthrough/view3d_overlays.md \
        certification/code_walkthrough/view3d_edit.md certification/code_walkthrough/view3d_selftest.md
git commit -m "docs(view3d): code walkthrough of the viewer and the E1 overview

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 12: Code walkthrough of the FlightCore side, the index and the user docs

**Files:**
- Create, in `certification/code_walkthrough/`:
  - `view3d_py_link.md`, covering `fgcore/view3d/link.py` and `tests/fake_fc3d.py`;
  - `view3d_models_beams.md`, covering `fgcore/view3d/models.py` and `fgcore/view3d/beams.py`;
  - `view3d_scene_feed.md`, covering `fgcore/view3d/scene_feed.py`;
  - `view3d_panel_controller.md`, covering `fgcore/view3d/panel.py`, `fgcore/view3d/controller.py`, the E1 parts of `fgcore/gui/main_window.py` (`_CoverageItem`, `_coverage_items`, the `view3d_*` host methods, the menu action, `_last_sut_sample`, the shutdown call), `AppSettingsStore.get_view3d_state`/`set_view3d_state` and `MapView.active_tile_dirs`/`pattern_previews`;
  - `view3d_installer.md`, covering the E1 parts of `installer/build.py` and `installer/selfcheck.py`.
- Modify:
  - `certification/code_walkthrough/INDEX.md`: one row per E1 record, the E1 files in the scope-gap note, and the total;
  - `progress/HOW_TO_USE.md`: a new `## 3D View` section;
  - `progress/PROGRESS_LOG.md`: this session's entry at the top;
  - `INSTALL.md`: the 3D View note.

**Interfaces:**
- Consumes: the merged code of Tasks 7–10; Task 11's records (for links and the shared format); `view3d_overview.md` (the Python records link to its traces instead of repeating them).
- Produces: the documents above.

**Format of the records:** exactly as in Task 11. That is the `property_pages.md` layout: Status, Lines of code, Requirements traced, then Purpose and Role, Walkthrough (every function and method in file order: what it does and how), Known limitations, Verification. Count lines with `wc -l`. For `main_window.py`, give the line ranges of the E1 parts, not the whole file.

- [ ] **Step 1: Read the code**

Read `fgcore/view3d/*.py`, `tests/fake_fc3d.py`, `tests/check_view3d_*.py`, and the E1 diff of `main_window.py`, `settings_store.py`, `map_view.py`, `installer/build.py` and `installer/selfcheck.py`. For the E1 diff, run `git diff <E1 base>..HEAD -- <file>`; the base is the commit before Task 1, which is in the SDD ledger.

- [ ] **Step 2: Write the five records**

Check every `def` and `class` against each record the same way as Task 11:

```bash
grep -nE "^\s*(def|class) " fgcore/view3d/<file>.py
```

- [ ] **Step 3: Update `INDEX.md`**

- Add one table row per E1 record: Task 11's eleven and this task's five. Use the existing column format: source files, the linked record, lines, and a one-sentence summary that names the main finding.
- Put `view3d_overview.md` first among them, with "—" in the Lines column.
- In the scope-gap paragraph, add one sentence: the E1 3D View files (`viewer3d/`, `fgcore/view3d/`) also have no REQ-* IDs.
- Update the **Total lines reviewed** line by adding the new records' line counts to the existing total.

- [ ] **Step 4: Write the "3D View" section of `HOW_TO_USE.md`**

Insert `## 3D View` before `## Property Tree, Data Logging, Console`. It covers, for the user, in short sub-sections:
- **Opening it.** View ▸ 3D View. "Starting 3D View…" is shown until the viewer answers. Everything is offline: it reads the DTED folder and the 2D map's tiles.
- **What you see.** Terrain from the DTED, the 2D map's active imagery and labels, the SUT and every emitter with its model, heading/pitch/roll and label. Moving objects are smoothed about 0.1 s behind live. A missing model shows as a coloured ball.
- **The toolbar.** Every button and what it shows:
  - Beams (solid cones and sectors; a faint sector for a scanning radar's full scan);
  - Access (green or red lines to the SUT, with Pd);
  - Rings (Off, Ring, Dome);
  - Trails (the last 5 minutes);
  - Routes;
  - Labels;
  - Edit;
  - Follow SUT;
  - Look at selected;
  - Pop out/Dock;
  - Full screen.
- **Moving the camera.** The osgEarth mouse controls:
  - left-drag pans;
  - right-drag or the wheel zooms;
  - middle-drag rotates and tilts;
  - double-click zooms in.

  Check these against `EarthManipulator`'s defaults in the code and write what the code does.
- **Editing in 3D.** With Edit on:
  - drag a facility, marine craft or ship to move it;
  - drag the ring around it to turn it;
  - Esc or releasing over the sky cancels;
  - the change is saved like a Properties Apply and the 2D map follows;
  - aircraft and the SUT can't be edited (they follow their routes and FlightGear);
  - a click without a drag selects the object on the map and in the Object Browser.
- **Window controls:**
  - docked by default;
  - Pop out gives a normal window (minimise, maximise, resize, close) on the taskbar, and Dock puts it back;
  - F11 toggles full screen and Esc leaves it;
  - minimising pauses rendering;
  - closing stops the viewer;
  - View ▸ 3D View reopens it as it was (dock or window, size, full screen, toggles, camera).
- **When something goes wrong:**
  - "3D View did not start" and "3D View stopped" (with Restart, and the log path);
  - "isn't built yet" (only in a development checkout);
  - "open in its own window" (embedding failed);
  - "Not applied: …" (a refused edit);
  - where `fc3d.log` is.
- **Limits:**
  - the viewer shows what FlightCore computes; nothing new is calculated in 3D;
  - no terrain masking in 3D yet (E3) and no terrain editing (E2);
  - access lines only for platform sensors to the SUT;
  - the performance figure measured on this PC.

Also add one line to `## Known limitations worth knowing about`. It names the 3D View's limits and points at the new section.

- [ ] **Step 5: Write the `PROGRESS_LOG.md` entry**

At the top, under the `---` after the intro, add `## <date> (session 118) - FlightCore 3D View (sub-project E1 of E)`, in the same style as the session 117 entry:
- the branch and spec;
- what was built, task by task, one line each with the commit;
- the rulings, copied from the spec's Amendments;
- what each check proves: list every `tests/check_view3d_*.py`, the Catch2 tests and `--selftest`, and the measured frame time;
- what was **not** proven:
  - the live checklist (spec section 10) by the user: dock and undock, F11, minimise, close and reopen, drag and turn an emitter, flying with FlightGear;
  - the full installer build if it was not run.

Use the date the work finishes.

- [ ] **Step 6: Write the `INSTALL.md` note**

- In `## Installing FlightCore`, after the "Check FlightCore installation" step, add: the check now also runs the 3D viewer's self-test. The line `OK  3D viewer  SELFTEST_OK frame_ms=…` means the 3D View works on this PC. It takes up to a minute.
- Add to `## Troubleshooting`: **3D viewer FAIL in the check** → the line shows the exit code and the viewer's last message. Common causes are an old graphics driver without OpenGL 3.3 and a missing `viewer3d\bin` folder (reinstall). The 3D View's own log is `fc3d.log` in the FlightCore folder.
- In `## Rebuilding the setups`: the FlightCore stage step now builds the 3D viewer, so the C++ DevKit must be installed (`devkit_dir` in `local_paths.json`, default `C:/msys64`).

- [ ] **Step 7: Check links and names**

Run the same link and name checks as Task 11 Step 4 over the five new records and the changed docs. Also check that `HOW_TO_USE.md` only names toolbar buttons that exist in `fgcore/view3d/panel.py`:

```bash
grep -n "_TOGGLES\|addAction(" fgcore/view3d/panel.py
```

- [ ] **Step 8: Commit**

```bash
git add certification/code_walkthrough/view3d_py_link.md certification/code_walkthrough/view3d_models_beams.md \
        certification/code_walkthrough/view3d_scene_feed.md certification/code_walkthrough/view3d_panel_controller.md \
        certification/code_walkthrough/view3d_installer.md certification/code_walkthrough/INDEX.md \
        progress/HOW_TO_USE.md progress/PROGRESS_LOG.md INSTALL.md
git commit -m "docs(view3d): FlightCore-side walkthrough, index, user guide, install notes, progress log

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## After the last task

The controller (not a task):
1. Runs the final whole-branch review.
2. Merges with the user's OK.
3. Runs `python installer\build.py --only flightcore` from the main checkout, so the setup really ships the viewer.
4. Leaves the user the live checklist from spec section 10.
