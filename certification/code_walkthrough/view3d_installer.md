# Code Walkthrough: building, shipping and self-checking the 3D viewer in the installer (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** the E1 parts only, from `git diff e27f4e49..HEAD`: `installer/build.py` lines 66-70, 343-376, 404-405, 424-426 and 444 (46 lines added, 2 changed; the file is 623 lines in all); `installer/selfcheck.py` lines 10-15, 18-19, 37-39, 106-130 and 172 (38 lines added, 4 changed; the file is 196 lines in all). Also changed, not Python: `installer/flightcore.iss` (one uninstall line for `fc3d.log`) and `installer/local_paths.example.json` (the `devkit_dir` key).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E0 built three offline setups (FlightCore, the C++ DevKit, the optional MSVC tools). E1 adds the 3D viewer to the FlightCore setup in three steps, all in the build and check tools:

1. **Build.** The FlightCore stage step builds `fc3d.exe` from the checkout with the installed C++ DevKit (`viewer3d/build.sh`: CMake, Ninja, the Catch2 tests, install and DLL bundling), see [view3d_build.md](view3d_build.md) for the scripts.
2. **Prove it runs without the DevKit.** The stage step copies the result into the staged app folder and runs `fc3d.exe --selftest` with only Windows' own folders on `PATH`, so a DLL the bundle forgot fails on the build PC and not on the target PC.
3. **Check on the target PC.** "Check FlightCore installation" (`installer/selfcheck.py`) runs the same self-test from the installed folder and reports it as one line.

The rest of the installer (gather, stage, compile, the DevKit and MSVC setups) is E0 and is not part of this record. The viewer's own self-test, which this code runs, is in [view3d_selftest.md](view3d_selftest.md); the whole design is in [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 `installer/build.py`

**`VIEWER_DEVKIT_DIR` and `VIEWER_DIR` (lines 66-70).** `VIEWER_DEVKIT_DIR` is the installed C++ DevKit, read from the optional key `devkit_dir` in `installer/local_paths.json` and defaulting to `C:/msys64` (`_optional_local_dir`, the same helper the E0 optional folders use). `VIEWER_DIR` is `<repo>/viewer3d`.

**`build_viewer(bin_dir=None)` (line 343).** Builds the viewer and returns the folder that holds `fc3d.exe`.
1. It looks for `<devkit>/usr/bin/bash.exe`. If it is missing it raises `SourceError` naming the DevKit setup to install (`installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe`) and the `devkit_dir` key.
2. `bin_dir` defaults to `viewer3d/bin`. It exists so the build can go somewhere else, for example when a hung `fc3d.exe` locks that folder (it happened on this PC: two hung viewers locked the worktree's `viewer3d/bin` and the builds went to `C:\fc3d-bin2`).
3. It runs one `msys_bash` command (the E0 helper: a UCRT64 login shell in the DevKit). The two Windows paths travel in the environment as `VIEWER_DIR` and `FC3D_BIN_WIN`; inside bash, `cygpath -u` turns them into MSYS2 paths, `export FC3D_BIN_DIR=…` hands the folder to `build.sh`, and `cd "<viewer dir>" && bash ./build.sh` builds. A failing step makes `run` raise `CalledProcessError`, which stops the build.
4. It checks `fc3d.exe` exists in `bin_dir` (else `SourceError`) and returns `bin_dir`. `build.sh` ends with `BUILD_FC3D_OK`; this function does not read that line, it relies on the exit code and the file check.

**`selftest_viewer(bin_dir, data_root, dted_dir)` (line 367).** Runs `fc3d.exe --selftest <png> --data-root <data_root> --dted-dir <dted_dir> --log <log>` from `bin_dir`. The environment is built from nothing: `SystemRoot`, `TEMP` and `TMP` (taken from the current environment, with defaults), and `PATH` holding only `%SystemRoot%\system32` and `%SystemRoot%`. A DLL that is not next to `fc3d.exe` therefore cannot be found, and the run fails with an exit code (for example 0xC0000135). The picture and the log go to `installer/cache` (`fc3d_selftest.png`, `fc3d_selftest.log`), which it creates if needed (a worktree has no cache folder). `run` raises on a non-zero exit.

**`stage_flightcore(data)`, the E1 lines (404-405, 424-426, 444).** After the tracked files are exported to `stage/flightcore/app`, the stage step prints "[stage] 3D viewer", copies `build_viewer()`'s folder into `app/viewer3d/bin` with `shutil.copytree`, and runs `selftest_viewer` on that copy with the staged app as the data root and the local DTED folder (`local["dted_dir"]`) as the terrain. The payload-size report gets one more line, `viewer3d`, measured on the copied folder. The self-test runs on the copy that will be shipped, not on the build output.

**`installer/flightcore.iss`.** The uninstaller deletes `{app}\fc3d.log`, the viewer's log, which the setup did not copy and Inno Setup would otherwise leave. Everything else under `viewer3d` ships because the setup already packs the whole staged `app` folder.

### 2.2 `installer/selfcheck.py`

**`VIEWER_SELFTEST_TIMEOUT_S = 180` (line 39).** How long the viewer's self-test may take: it loads DTED, renders its scenes (about 75 s of fixed render times plus 1,140 timed frames) and writes a PNG, 91 s in all on this PC; at 60 ms a frame, about four times this PC's performance-scene time, it would still end in about 2.5 minutes.

**`check_viewer3d(app_dir)` (line 106).** (The `subprocess.run` now passes `encoding="utf-8", errors="replace"`: final review fix 161.) Returns one `("3D viewer", ok, detail)` result.
1. `<app_dir>/viewer3d/bin/fc3d.exe` missing: FAIL with "<path> is missing".
2. It runs `fc3d.exe --selftest <tmp>/selftest.png --data-root <app_dir> --log <tmp>/selftest.log` with output captured and the 180 s time-out, inside a temporary folder that is deleted afterwards (`ignore_cleanup_errors=True`, because Windows may still hold the log briefly). It does not pass `--dted-dir`, so the viewer reads `<app_dir>/terrain_data/dted`, where the setup puts the terrain.
3. `OSError` (the file is not a program) or `TimeoutExpired`: FAIL with the exception's type and text.
4. It takes the last non-empty line of the viewer's standard output as the detail (or "(no output)"). A non-zero exit code is FAIL with "exit N: <last line>"; an exit code 0 is OK with that last line, which is normally `SELFTEST_OK frame_ms=<number>`.

**`run_all`, the E1 line (172).** `check_viewer3d(app_dir)` runs after the DTED check and before the FlightGear and writability checks, so the printed order is imports, VLC, tile folders, DTED, 3D viewer, FlightGear, writable.

The module docstring (lines 10-15) now says the check writes only temporary files, including the viewer's picture and log in a temporary folder that is deleted afterwards.

## 3. Known limitations

All of these are Task 10 review minors, deferred after checking each against the code.
- `check_viewer3d` passes on exit code 0 without requiring the text `SELFTEST_OK`; a program that exits 0 and prints nothing would pass (the detail would read "(no output)").
- In `build_viewer`, `export FC3D_BIN_DIR="$(cygpath -u …)"` hides a `cygpath` failure (an `export` of a failed command substitution returns 0), and `bin_dir` is not made absolute or checked: `build.sh` runs `rm -rf "$bin_dir"`, so a broad folder given as `bin_dir` would be emptied. Nobody passes one today (the stage step uses the default; the one other use was `C:\fc3d-bin2`).
- Every stage run rebuilds and re-bundles the viewer even when nothing changed. On this PC the build plus bundle step took about 10 minutes, nearly all in `bundle.sh`'s DLL loop, which re-scans every file on each pass (Task 10 minor; the script is in [view3d_build.md](view3d_build.md)).
- The setup ships the viewer's sources too: `export_tracked_files` uses `git archive` of everything tracked, which includes `viewer3d/src`.
- The clean-`PATH` self-test proves the bundle has every DLL the self-test loads. Anything loaded only later (a rarely used osgEarth plugin) would show up on a target PC; what the self-test exercises is listed in [view3d_selftest.md](view3d_selftest.md).
- The stage step's self-test and the installed check both run on a PC with a GPU driver. No machine without an OpenGL 3.3 driver was tried; the check then reports FAIL with the exit code (INSTALL.md says so).
- `selftest_viewer`'s frame time varies: 13.03 ms from the installed-folder check in one run, 25.51 ms once from the installer-cache run (Task 10 report; no cause was found). The number is printed, not judged.
- The full `python installer\build.py --only flightcore` run, with the real E0 cache, has not been done from this branch; the build and self-test functions were run on their own (`build_viewer(Path("C:/fc3d-bin2"))` plus `selftest_viewer`, printing `STAGE_VIEWER_OK`). It is the first step after the merge.
- No requirement IDs trace to these files (see `INDEX.md`'s scope-gap note).

## 4. Verification

- `tests/check_installer_selfcheck.py` (prints `INSTALLER_SELFCHECK_OK`), check 7: with no viewer, `check_viewer3d` fails and the detail names `fc3d.exe` and "missing"; with a file that is not a program, it fails; when the checkout has a built `viewer3d/bin/fc3d.exe` it builds a folder of directory junctions to the real terrain, `fgcore` and `viewer3d` folders and requires an OK result containing `SELFTEST_OK` (the junctions are removed afterwards; `rmdir` removes only the link). In the worktree used for this work `viewer3d/bin` was empty (locked by two hung viewers), so the real-viewer branch of check 7 was skipped by the test itself.
- The Task 10 report records the real-viewer branch run by hand through a junction to the bundled folder: `[('3D viewer', True, 'SELFTEST_OK frame_ms=13.03')]`.
- The clean-`PATH` stage self-test passed: `build_viewer(Path("C:/fc3d-bin2"))` ran the whole build (ctest 100% passed, "bundled 195 DLLs and 51 plugins", `BUILD_FC3D_OK`) and `selftest_viewer` then exited 0 (`STAGE_VIEWER_OK`, `SELFTEST_OK frame_ms=25.51` in the installer-cache log).
- Not run: the full installer build from the main checkout, an install of the built setup, and a run with the firewall blocking the viewer (no firewall-blocked offline test was run; the viewer uses only a loopback connection and local files, but that is by reading the code, not by test).

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `selftest_viewer` runs `fc3d.exe --selftest` with only Windows' own folders on `PATH`, so a DLL the bundle forgot fails on the build PC (for example 0xC0000135) and not on the target PC.
- The self-test runs on the copy that will ship (`app/viewer3d/bin`), not on the build output.
- The same self-test is available on the target PC as one line in "Check FlightCore installation" (`check_viewer3d`), with a 250 s time-out sized from a measured 162 s run.
- `build_viewer` checks for the DevKit's `bash.exe` first and raises a `SourceError` that names the setup to install and the `devkit_dir` key, so a missing toolchain is easy to understand.
- `check_terrain_import` runs real `inspect`, `convert` and 200-point `grid` jobs through the shipped `fc3d.exe`, and the grid job also proves qhull is bundled.
- `build_viewer` accepts an alternative `bin_dir`, which allowed building when two hung viewers had locked `viewer3d/bin`.
- The viewer's self-test log and picture go to `installer/cache` or a deleted temp folder, so a check leaves nothing behind on the installed PC.

**Cons and limits**

- `check_viewer3d` passes on exit code 0 without requiring the text `SELFTEST_OK`, so a program that exits 0 and prints nothing would pass.
- `bin_dir` is not made absolute or checked and `build.sh` runs `rm -rf` on it, so a broad folder given as `bin_dir` would be emptied; nobody passes one today. A failed `cygpath` is also hidden by `export`.
- Every stage run rebuilds and re-bundles the viewer even when nothing changed; on the build PC that step took about 10 minutes, mostly the DLL loop in `bundle.sh`.
- The setup also ships the viewer's source, because `export_tracked_files` archives everything tracked, including `viewer3d/src`.
- The clean-`PATH` self-test only proves the DLLs it loads; anything loaded later, such as a rarely used osgEarth plugin, would show up only on a target PC.
- No machine without an OpenGL 3.3 driver was tried, so the check on such a PC is known only to report FAIL with the exit code.
- The full `python installer\build.py --only flightcore` run with the real E0 cache has not been done from this branch, and no firewall-blocked offline test was run (offline is shown by reading the code only).
- The viewer self-test frame time varies between runs (13.03 ms against 25.51 ms) with no cause found; it is printed, not judged.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 task 11. `installer/selfcheck.py` gained `check_terrain_import(app_dir)`, added to `run_all`. It writes a 0.05 degree height file (180 x 180 posts, a sloping plane) in a temporary folder and runs three jobs through `fc3d.exe` with `fgcore.los.terrain_import.run_job` (`FC3D_EXE` is set for the call and restored after): `inspect` (the file must not be refused), `convert` (the output must read back within 0.5 m) and a 200-point `grid` job (the centre must read back within 0.5 m; it triangulates with qhull, so it also proves qhull is bundled). It passes only when all three report ok; a missing viewer fails and names the file. `VIEWER_SELFTEST_TIMEOUT_S` went 180 -> 600 -> **250 s** (the viewer self-test takes 162 s with E2's checks; 180 s would leave 11% headroom). `installer/build.py` needed no change (it ships every tracked file, including `tests/data/e2_fixture*`). Checked by `tests/check_installer_selfcheck.py` (`INSTALLER_SELFCHECK_OK`).
