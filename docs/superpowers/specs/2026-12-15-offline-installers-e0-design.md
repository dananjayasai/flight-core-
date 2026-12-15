# Offline Installers (Sub-project E0) Design

**Date:** 2026-12-15
**Initiative:** STK parity, sub-project E (re-scoped 2026-12-15). E0 is the first of four: E0 offline installers, E1 osgEarth 3D window, E3 terrain and body masking, E2 user terrain import and editing. Order E0 → E1 → E3 → E2.
**Status:** approved in brainstorming (sections 1–3), awaiting spec review.

## 1. Goal

Make FlightCore, every library it uses, and a general-purpose C++ toolchain installable on a PC that has **no internet at all**, from setup files built on this development PC. The setups also carry OpenCV and VLC for the user's other work, and the osgEarth stack E1 needs.

**Offline rule** (standing, see the project memory `feedback_offline_only.md`): nothing in either setup, and nothing FlightCore does at run time, may touch the network. The only network use in E0 is the gather stage of the build script, on this development PC, which fetches each file once from its official source.

## 2. Scope

In scope:

- `FlightCore-Setup.exe`: FlightCore and everything it needs to run (section 3).
- `CppDevKit-Setup.exe`: a C++ workbench, MSYS2/UCRT64 core plus an optional Microsoft Build Tools component (section 4).
- One build script and plain-text package lists that produce both (section 5).
- One FlightCore code change: an empty FlightGear path setting falls back to the bundled FlightGear (section 6).
- An installation self-check (section 7) and `INSTALL.md` (section 9).

Out of scope here (later sub-projects): the osgEarth viewer itself (E1; E0 only installs the libraries it will link), masking (E3), terrain editing (E2), and the STK Sensor/Transmitter/Radar/Receiver/Fonts page gaps the user sent on 2026-12-15 (a gap analysis folds them into E1/E3 or a new sub-project).

## 3. FlightCore setup

| Component | Contents | Installed to | Notes |
|---|---|---|---|
| Python runtime | CPython 3.14 for Windows x64, the official build (the python.org NuGet package: a plain folder, no registry entries) | `{app}\python` | Private to FlightCore. Other scripts may use `{app}\python\python.exe`. |
| Python libraries | `requirements-runtime.txt` (PySide6, numpy, openpyxl: what FlightCore imports) and `requirements-extras.txt` (opencv-python, python-vlc), exact versions pinned | into `{app}\python` | `pip install --no-index --find-links {app}\wheels`. The wheels folder stays for repair. |
| VLC runtime | VideoLAN's official win64 VLC 3.0.x zip (libvlc.dll, libvlccore.dll, plugins) | `{app}\runtime\vlc` | Setup sets user environment variables `PYTHON_VLC_LIB_PATH` and `PYTHON_VLC_MODULE_PATH` so `import vlc` finds it. No admin. |
| FlightCore | The tracked repo contents (app, scenarios, map tiles) and the git-ignored `terrain_data/dted` (Karnataka DTED Level 2) | `{app}` | Same layout as the repo, so every relative path in the code works unchanged. The database is created in `{app}`. Start Menu and optional desktop shortcut run `{app}\python\pythonw.exe {app}\main.py`; a "FlightCore (console)" shortcut runs `python.exe` for troubleshooting. |
| FlightGear (optional, ticked by default) | `flightgear-2024.1.3-windows-amd64.exe` (run silently), the extracted `fgdata_2024_1` folder, the user's `TerraSync` scenery folder | `{app}\FlightGear`, `{app}\FlightGear-data\fgdata_2024_1`, `{app}\FlightGear-scenery\TerraSync` | FlightGear's own installer runs with `/VERYSILENT /DIR=...`; it needs admin and brings its own Microsoft runtime. The data is shipped extracted (built from the `.txz` at build time) so the target PC needs no extraction tool. |

- Install folder: the user chooses; default `C:\Users\<user>\FlightCore`. FlightCore itself needs no admin rights; only the FlightGear component asks for elevation.
- Uninstall removes `{app}` except the database and user scenarios, which it asks about (default: keep).
- Expected size: several GB, dominated by FlightGear data (1.9 GB packed), map data in `fgcore/data` (3.1 GB measured), DTED (967 MB measured) and the TerraSync folder (measured by the build script and printed). The setup is split into `setup.exe` plus `.bin` parts when it passes 2 GB (Inno Setup disk spanning); the whole output folder is what gets copied.

## 4. C++ DevKit setup

### 4.1 Core: MSYS2 / UCRT64 (always installed)

- The official MSYS2 installer, run silently into the chosen folder (default `C:\msys64`).
- Every package in `cpp-packages.txt` plus all dependencies, as `.pkg.tar.zst` files inside the setup, installed in one offline `pacman -U` step.
- Package list (UCRT64 variants, `mingw-w64-ucrt-x86_64-*` unless noted):
  - Compilers and tools: gcc, gdb, clang, clang-tools-extra (clangd, clang-tidy, clang-format), lldb, cmake, ninja, make, pkgconf, ccache.
  - Libraries: boost, eigen3, fmt, spdlog, nlohmann-json, gtest, catch, sqlite3, zlib, openssl, protobuf, gdal, proj, geos, OpenSceneGraph, osgEarth, opencv, qt6-base.
  - Git for Windows' offline installer (used by vcpkg and general work), installed only if no `git.exe` is on PATH.
- Shortcuts: "UCRT64 shell" and an `env.cmd` that puts `C:\msys64\ucrt64\bin` on PATH for a Windows console.
- If a listed package does not exist under that name in MSYS2 at gather time, the build stops and names it; the list is corrected rather than silently skipped.

### 4.2 Optional: Microsoft Build Tools (MSVC), unticked by default

- Microsoft's supported offline layout (`vs_BuildTools.exe --layout`), workload `Microsoft.VisualStudio.Workload.VCTools` with recommended components (MSVC compiler, Windows SDK, CMake), installed with `vs_setup.exe --noweb --quiet --wait`. Needs admin.
- vcpkg: a copy of the vcpkg repository plus a prebuilt export (`vcpkg export --raw`) of `vcpkg-ports.txt`: eigen3, fmt, spdlog, nlohmann-json, gtest, opencv. Built on this PC once, after the MSVC layout is installed here.
- The setup's licence page states Microsoft's terms: Build Tools are free for individuals, open-source work and small organisations; larger organisations need Visual Studio licences. The user decides whether to tick it.

## 5. Build pipeline (development PC)

New folder `installer/` in the repo:

```
installer/
  build_installers.ps1        one entry point: gather, stage, compile
  requirements-runtime.txt    FlightCore's Python libraries, pinned
  requirements-extras.txt     opencv-python, python-vlc, pinned
  cpp-packages.txt            MSYS2 packages
  vcpkg-ports.txt             vcpkg starter set
  sources.json                every downloaded file: URL, version, SHA-256
  flightcore.iss              Inno Setup script, FlightCore setup
  cppdevkit.iss               Inno Setup script, C++ DevKit setup
  selfcheck.py                installation self-check (section 7)
  cache/                      downloads (git-ignored)
  dist/                       finished setups (git-ignored)
```

Stages of `build_installers.ps1` (each can be run alone: `-Stage gather|stage|compile`, `-Only flightcore|cppdevkit`, `-WithMsvc`):

1. **Gather** (the only stage that uses the network, development PC only). Downloads anything in `sources.json` not yet in `cache/` from its official source (python.org/NuGet, PyPI via `pip download`, VideoLAN, MSYS2 mirrors via a throwaway pacman database root so every dependency is fetched, Microsoft, GitHub for vcpkg and Git for Windows, jrsoftware.org for Inno Setup itself). Records the SHA-256 of each new file in `sources.json`. Installs Inno Setup and MSYS2 on this PC if missing (both needed to build).
2. **Stage**. Verifies every cached file against `sources.json`; any mismatch or missing file stops the build with the file name and both hashes. Assembles each setup's payload in `installer/cache/stage/`. Prints the size of each component.
3. **Compile**. Runs Inno Setup's compiler on both `.iss` files into `installer/dist/`.

Adding a library later: add it to the right list, run the script; gather fetches only the new files.

## 6. FlightCore code change

`fgcore/settings_store.py`: when the saved FlightGear program, FG_ROOT or TerraSync path is empty, `get_fgfs_exe_path`, `get_fg_root_path` and `get_terrasync_dir_path` return the bundled location if it exists (`<project root>\FlightGear\bin\fgfs.exe`, `<project root>\FlightGear-data\fgdata_2024_1`, `<project root>\FlightGear-scenery\TerraSync`), otherwise `""` as today. A saved path always wins. Nothing changes on a development checkout that has no bundled FlightGear. Covered by one in-repo test.

## 7. Installation self-check

`selfcheck.py`, installed as Start Menu "Check FlightCore installation" and runnable from the console. It prints OK or FAIL with a one-line reason for each of:

- each library imports (PySide6, numpy, openpyxl, cv2, vlc) and reports its version;
- libVLC loads (`vlc.Instance()` succeeds);
- the map tile folders and the DTED folder exist and FlightCore's DTED reader opens at least one tile;
- FlightGear's program, FG_ROOT and TerraSync paths (saved or bundled) exist;
- the install folder is writable (the database lives there).

It exits 0 only if everything is OK. The C++ DevKit gets an equivalent `devkit_check.cmd` that compiles and runs four small programs in a temporary folder: hello world with g++ and clang++, an OpenCV program that builds an image in memory, an osgEarth program that prints its version; with MSVC installed, also a `cl` + vcpkg fmt program.

## 8. Errors and integrity

- Every install step that runs a program (pip, FlightGear's installer, the MSYS2 installer, pacman, the Microsoft layout) checks its exit code. A failure shows a message naming the step, writes the step's output to `{app}\install.log`, and leaves the setup re-runnable as a repair.
- Downloads come only from the official sources listed in `sources.json`, and every file is hash-checked at the stage step, so a corrupted or swapped download cannot reach a setup.
- No step in either setup contacts the network: pip runs with `--no-index`, pacman with `-U` on local files, the Microsoft layout with `--noweb`.

## 9. Documentation

- New `INSTALL.md` at the repo root (also copied into both setups): what each setup contains; system requirements (Windows 10/11 x64, free disk space per component); install steps with screenshots-free numbered instructions; running the self-checks; adding a library and rebuilding; troubleshooting (FlightGear needs admin, VLC not found, MSVC licence); uninstall; a first-install checklist for a second, offline PC.
- `README.md` points to `INSTALL.md`; `HOW_TO_USE.md` mentions the bundled FlightGear default; `PROGRESS_LOG.md` gets the session entry.

## 10. Testing

- In-repo test for the section 6 fallback (saved path wins; empty path with bundled FlightGear present returns it; empty without it returns `""`).
- Build both setups (FlightCore with FlightGear; DevKit core, then with `-WithMsvc`).
- Install FlightCore into a fresh folder on this PC, run `selfcheck.py`, `tests/check_property_pages.py` and the workspace smoke test with the installed Python, and launch the app once.
- Install the DevKit into a fresh folder and run `devkit_check.cmd`.
- Limit stated plainly: Windows Sandbox (a clean, network-less test PC) is not available on Windows 11 Home, so the first install on a second PC is the true offline test; `INSTALL.md`'s checklist covers it.

## 11. Risks and open points

- **Python 3.14 packaging:** if the python.org NuGet package is unavailable for the pinned 3.14 release, the gather stage falls back to the python.org full installer run per-user with `TargetDir={app}\python` and no PATH or file associations. The plan decides after checking.
- **Wheel availability:** every pinned library must have a `cp314` or `abi3` Windows x64 wheel; gather fails loudly otherwise.
- **Size:** the FlightCore setup will be several GB and the DevKit with MSVC likely 10+ GB. Both are folders of parts, not single files.
- **TerraSync size** is unknown until measured; if it is very large the build prints it and the FlightGear component stays optional.
- **MSVC licence:** stated in the setup; the user decides per PC.
- **osgEarth in MSYS2:** if the UCRT64 osgEarth package is missing or broken at gather time, E0 ships without it and E1's plan builds osgEarth from source with the same toolchain.
