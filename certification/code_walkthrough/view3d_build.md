# Code Walkthrough: the viewer's build files (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 75 (`viewer3d/CMakeLists.txt`) + 25 (`viewer3d/build.sh`) + 48 (`viewer3d/bundle.sh`) + 2 (`viewer3d/src/fc3d.rc`) + 29 (`viewer3d/src/fc3d.manifest`) = 179, counted with `wc -l` (67 CMake lines when first written).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

These three files turn the C++ sources in `viewer3d/src` and `viewer3d/tests` into `viewer3d/bin/fc3d.exe` plus everything it needs to run on a PC that has no MSYS2: `CMakeLists.txt` says what to compile and link, `build.sh` runs configure, build, test and install in order, and `bundle.sh` copies the run-time DLLs, OSG/osgEarth plugins and GDAL/PROJ data next to the program. The overall design is in [view3d_overview.md](view3d_overview.md). The Python side that calls `build.sh` for the installer is Task 10 (`installer/build.py`) and is recorded with the Python files.

## 2. Walkthrough

### 2.1 `CMakeLists.txt`

The project is `fc3d`, C++17 with the standard required. `add_compile_definitions(WIN32_LEAN_AND_MEAN NOMINMAX)` applies to every target. `WIN32_LEAN_AND_MEAN` stops `<windows.h>` pulling in the old `winsock.h`, which would clash with `winsock2.h` in `link.h`. `NOMINMAX` removes the `min`/`max` macros that break `std::min`/`std::max`.

Packages found: OpenSceneGraph (components osgDB, osgGA, osgUtil, osgViewer, osgText), osgEarth, GDAL, nlohmann_json, spdlog and Catch2 version 3. Each is `REQUIRED`, so a missing one stops configure.

Three targets:

- `fc3dcore`, a static library of the code that needs no window and no GPU: `log.cpp`, `dted_index.cpp`, `messages.cpp`, `link.cpp`, `geometry.cpp`, `smoothing.cpp`. Its include directory `src` is `PUBLIC`, and it links `nlohmann_json`, `spdlog`, `GDAL` and `ws2_32` publicly. The split exists so the Catch2 tests link these files directly.
- `fc3d`, the program, declared `WIN32` so it uses the Windows GUI subsystem and no console window opens when FlightCore starts it. Sources: `main.cpp`, `app.cpp`, `window.cpp`, `earth.cpp`, `objects.cpp`, `camera.cpp`, `overlays.cpp`, `edit.cpp`, `selftest.cpp`. It links `fc3dcore`, `osgEarth::osgEarth`, the OSG libraries and `opengl32`. The comment above it ("Later tasks add objects/camera/overlays/edit here") is out of date: all of those are already listed.
- `fc3d_tests`, the five Catch2 test files linked to `fc3dcore` and `Catch2::Catch2WithMain`. `enable_testing()` and `add_test(NAME fc3d_tests ...)` let `ctest` run it.

**The manifest (E3).** `fc3d.rc` embeds `fc3d.manifest` in `fc3d.exe` (resource type 24), replacing the toolchain's default manifest, whose two parts (run without elevation, supported Windows versions) it repeats. Its `activeCodePage` of UTF-8 (Windows 10 1903 and later) makes the program's arguments, `fopen` and every narrow Windows call use UTF-8, so an install, data or log folder with letters outside the PC's ANSI code page works. `fc3d_tests` has no manifest, on purpose: its non-ASCII test then proves `loadFcmask` alone does not depend on it.

`install(TARGETS fc3d RUNTIME DESTINATION .)` copies only `fc3d.exe`; everything else comes from `bundle.sh`.

### 2.2 `build.sh`

A bash script run under the C++ DevKit's MSYS2 UCRT64 shell. `set -euo pipefail` stops on the first error. It reads two optional environment variables: `FC3D_BUILD_DIR` (default `viewer3d/build`) and `FC3D_BIN_DIR` (default `viewer3d/bin`). The steps, in order:

1. `cmake -S <viewer3d> -B <build> -G Ninja -DCMAKE_BUILD_TYPE=Release` configures.
2. `cmake --build` compiles.
3. `ctest --output-on-failure` runs the unit tests; a failing test stops the script before anything is installed.
4. `rm -rf "$bin_dir"` then `cmake --install ... --prefix "$bin_dir"` gives a clean `fc3d.exe` copy.
5. `bundle.sh "$bin_dir"` makes the folder self-contained.
6. It prints `BUILD_FC3D_OK`, which the caller looks for.

### 2.3 `bundle.sh`

Takes the target folder as `$1`. It finds the OSG plugin folder name (`osgPlugins-<version>`) with `ls -d /ucrt64/bin/osgPlugins-* | head -1`, and creates `$bin/<plugin folder>` and `$bin/share`.

**Step 1, plugins.** For each of `osgdb_ac osgdb_jpeg osgdb_png osgdb_rgb osgdb_osg osgdb_freetype osgdb_glsl osgdb_earth osgdb_stbdxt` it copies `mingw_<name>.dll` if the file exists. The `mingw_` prefix is how MSYS2 names every OSG plugin, and OSG looks the plugin up by that exact name. `osgdb_stbdxt` is OSG's DXT/S3TC image processor: osgEarth compresses tile textures through it. When it was missing, every textured frame raised the GL error "invalid enumerant" after `RenderBin::draw` (found in Task 1 with `OSG_NOTIFY_LEVEL=INFO`; with the plugin copied the error count went to 0). It then copies every `mingw_osgdb_osgearth_*.dll`, the OSG serializer wrappers `mingw_osgdb_serializers_osg*.dll` (needed by `osgdb_osg`) and `mingw_osgdb_deprecated_osg*.dll`. Those three `cp` lines end in `|| true`, so a missing group is not an error.

**Step 2, DLL closure.** A `while true` loop counts the DLLs in `$bin`, then for `fc3d.exe`, every DLL in `$bin` and every DLL in the plugin folder runs `ldd`, keeps the dependency paths under `/ucrt64/bin/` (Windows' own DLLs are on every PC), and copies any not yet present. It repeats until a pass adds nothing, because a newly copied DLL can need others.

**Step 3, data.** Deletes and re-copies `/ucrt64/share/gdal` and `/ucrt64/share/proj` into `$bin/share`. `App::configureOffline` sets `GDAL_DATA` and `PROJ_DATA` to those folders (see [view3d_main_app.md](view3d_main_app.md)). The last line prints the DLL and plugin counts (the Task 10 run printed "bundled 195 DLLs and 51 plugins").

(Final review fix M5: the comment above `add_executable(fc3d ...)` now describes the program instead of "later tasks add ...".)

## 3. Known limitations

- `bundle.sh` copies each named plugin only `if [ -f ... ]`. If `osgdb_stbdxt` is absent from a build machine, the script says nothing and the bundle silently lacks it; the symptom comes back as GL "invalid enumerant" lines. The self-test does not count GL errors, so it would not catch this either.
- `build.sh` runs `rm -rf "$bin_dir"` on whatever `FC3D_BIN_DIR` names, with no check that it is a sensible folder. A wrong value from the caller deletes that folder.
- The `ldd` loop re-scans every file on every pass. On this PC the bundling step takes about 10 minutes.
- The comment above the `fc3d` target in `CMakeLists.txt` still says later tasks add `objects/camera/overlays/edit`; they are already in the list.
- The exit-time hang that `exitProcess` works around (see [view3d_main_app.md](view3d_main_app.md)) has no root cause; nothing in the build files addresses it.

## 4. Verification

- `ctest` inside `build.sh` runs `fc3d_tests` (see [view3d_selftest.md](view3d_selftest.md) for the cases); the script stops if any fail.
- `BUILD_FC3D_OK` on the last line is the success marker the installer code reads.
- `fc3d.exe --selftest` run with a clean `PATH` (system folders only) proves the bundle is complete: a missing DLL or plugin stops the program or the image/terrain checks. The installer's `selfcheck.check_viewer3d` does this (Task 10).
- No test checks `bundle.sh`'s plugin list directly.

## E3 update (terrain and body masking)

`CMakeLists.txt` changes only: `src/masks.cpp` joins the window-free `fc3dcore` library, `src/viewshed.cpp` joins the `fc3d` executable, `tests/test_masks.cpp` joins `fc3d_tests`, and `fc3d_tests` gets `FC3D_TEST_DATA` (line 69), the folder of shared fixtures (`tests/data`). The `fc3d` target has no such definition: the self-test finds its fixture under the data root. `build.sh` and `bundle.sh` are unchanged; `build.sh` still runs the unit tests, so a failing `test_masks` stops the build.

## 5. Pros and cons

The strengths of the viewer's build files, and their costs and limits as the code stands at master d24a01a2.

**Pros**

- The code that needs no window or GPU is a static library (`fc3dcore`) that the Catch2 tests link directly, so unit tests run without a display.
- `build.sh` runs configure, build, `ctest` and install in order under `set -euo pipefail`, and a failing test stops the script before anything is installed (so a failing `test_masks` stops the build).
- `bundle.sh` makes `viewer3d/bin` self-contained: its `ldd` loop repeats until a pass adds nothing, so DLLs that need other DLLs are all copied, and the program runs on a PC with no MSYS2 (the Task 10 run bundled 195 DLLs and 51 plugins).
- `fc3d` is built with the `WIN32` subsystem flag, so no console window opens when FlightCore starts it.
- `fc3d.manifest` sets an `activeCodePage` of UTF-8, so an install, data or log folder with letters outside the PC's ANSI code page works; `fc3d_tests` deliberately has no manifest so its non-ASCII test proves `loadFcmask` does not depend on it.
- `BUILD_FC3D_OK` on the last line is an explicit success marker the installer code reads, and `fc3d.exe --selftest` with a clean `PATH` proves the bundle is complete.
- `osgdb_stbdxt` is bundled, which removed the GL "invalid enumerant" error on every textured frame (the count went to 0 once the plugin was copied).

**Cons and limits**

- `bundle.sh` copies each named plugin only `if [ -f ... ]`, so if `osgdb_stbdxt` is absent on a build machine nothing is reported and the bundle lacks it; the self-test does not count GL errors, so it would not catch this either.
- `build.sh` runs `rm -rf "$bin_dir"` on whatever `FC3D_BIN_DIR` names with no check that it is a sensible folder, so a wrong value deletes that folder.
- The `ldd` loop re-scans every file on every pass, and bundling takes about 10 minutes on the build PC.
- The build needs the C++ DevKit's MSYS2 UCRT64 shell with every package installed (each `find_package` is `REQUIRED`), so it cannot be built on a plain Windows PC; it is Windows-only.
- No test checks `bundle.sh`'s plugin list directly.
- The exit-time hang that `exitProcess` works around has no root cause, and nothing in the build files addresses it.
