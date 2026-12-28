# Installing FlightCore offline

FlightCore and its tools install on a Windows PC with **no internet**. Three setups are built on a development PC (see "Rebuilding the setups"); copy each setup's whole folder (setup.exe and its .bin part) to the new PC, e.g. on a USB drive.

| Setup | Folder in installer\dist | Size | Admin rights | What it installs |
|---|---|---|---|---|
| FlightCore | FlightCore-Setup | 5.9 GB (41 MB exe + 5.9 GB .bin) | no | FlightCore, a private Python 3.14 with PySide6, numpy, openpyxl, OpenCV and python-vlc, the VLC runtime, map data, Karnataka DTED, and (component "FlightGear", ticked by default) FlightGear 2024.1.3 with its data and offline scenery |
| C++ DevKit | CppDevKit-Setup | 1.8 GB (14.6 MB exe + 1.79 GB .bin) | no | MSYS2 UCRT64: GCC, Clang, GDB, LLDB, CMake, Ninja, Make, pkg-config, ccache; Boost, Eigen, fmt, spdlog, nlohmann-json, GoogleTest, Catch2, SQLite, zlib, OpenSSL, Protobuf, GDAL, PROJ, GEOS, OpenSceneGraph, osgEarth, OpenCV, Qt 6; Git for Windows if the PC has no git |
| Microsoft Build Tools (optional) | CppDevKit-MSVC-Setup | 2.9 GB (2.4 MB exe + 2.9 GB .bin) | yes | Visual Studio 2022 Build Tools (MSVC, Windows SDK, CMake) and ready-built vcpkg libraries (Eigen, fmt, spdlog, nlohmann-json, GoogleTest, OpenCV). Microsoft licence: free for individuals, open source and small organisations; larger organisations need Visual Studio licences. |

## System requirements
Windows 10 or 11, 64-bit. Free disk space after installing: FlightCore about 10 GB with FlightGear (about 5 GB without), C++ DevKit about 8 GB (the MSYS2 tree is 7.1 GB), Build Tools about 10 GB (an estimate: the Build Tools setup was built and checked on the build PC but not installed there). Keep the same amount free again while a setup runs.

**Terrain mask cache:** FlightCore creates a `mask_cache` folder beside its database (`flightgear_logs.sqlite3`) the first time it builds a terrain horizon table for a ground or sea emitter. It holds one small file per table (a few MB each), keeps at most 400 (about 1 GB), and removes the oldest first. It is only a cache: deleting the folder is safe, and the tables rebuild in the background. The installed 3D viewer self-check reads one test table from `tests\data\mask_fixture.fcmask` in the install folder, so do not delete that file.

**Terrain imports and edits (`terrain_user`):** FlightCore keeps the terrain you import and the elevation edits you make for "Everywhere" in a `terrain_user` folder beside the database (`flightgear_logs.sqlite3`). It holds `terrain.json` (the imports list and the Everywhere edits), `imports\` (a converted copy of each imported file, one folder per import) and `baked\` (the height tiles made from your edits). Edits saved "This scenario" are in that scenario's file, not here. **To move to another PC, copy `terrain_user` beside the database there.** `baked\` may be left out: it is rebuilt from the edits automatically the next time they are needed. Do not leave out `terrain.json` or `imports\`: they cannot be rebuilt (the original files you imported are not needed, only their copies).

Installing takes time: FlightCore 20 to 50 minutes (it copies about 330,000 files), C++ DevKit about 6 minutes.

## Installing FlightCore
1. Run FlightCore-Setup.exe from its folder.
2. Choose the folder (default C:\Users\<you>\FlightCore) and the type: "FlightCore with FlightGear" or "FlightCore only".
3. When it finishes, open Start > FlightCore > "Check FlightCore installation". Every line should say OK and the last line SELFCHECK_OK. The check also runs the 3D viewer's own self-test; the line `OK  3D viewer  SELFTEST_OK frame_ms=...` means the 3D View works on this PC. That takes about a minute and a half (91 s on the build PC), longer with a slower graphics card; the check gives up after 3 minutes. The frame time is only information and never fails the check.
4. Start FlightCore from Start > FlightCore > FlightCore. With the FlightGear component installed, the FlightGear launcher's paths are already filled in, and offline scenery is on.

Your other Python work can use FlightCore's Python: `<FlightCore>\python\python.exe` has OpenCV (`import cv2`) and VLC (`import vlc`).

Silent install (for scripts): run it from **PowerShell**, not Git Bash (Git Bash rewrites `/SWITCHES` into file paths):
`& ".\FlightCore-Setup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="D:\FlightCore" /COMPONENTS=core,flightgear | Out-Null`
(the pipe to Out-Null makes PowerShell wait for the setup to finish). Use `/COMPONENTS=core` for "FlightCore only". The uninstaller takes the same switches.
The same applies to the C++ DevKit and Build Tools setups and to all three uninstallers (unins000.exe): run any of them with switches from PowerShell, never Git Bash.
A silent install exits 0 even if a step failed, so check that install.log ends with `Install Python libraries: OK`, or run `python\python.exe installer\selfcheck.py` in the install folder and use its exit code.

## Installing the C++ DevKit
1. Run CppDevKit-Setup.exe; keep the folder C:\msys64 (any folder without spaces works).
2. Open Start > C++ DevKit > "Check C++ DevKit": it builds and runs small programs and ends with DEVKIT_OK.
3. Work in Start > C++ DevKit > "UCRT64 shell" (bash), or in a Windows console with `call C:\msys64\env.cmd`.
4. CMake projects find the libraries automatically in the UCRT64 shell, e.g. `cmake -G Ninja -B build && cmake --build build`.

The first MSYS2 start creates the package keyring from the bundled msys2-keyring package; it does not contact a keyserver.

## Installing the Microsoft Build Tools (optional)
1. Run CppDevKit-MSVC-Setup.exe and accept the admin prompt; read the licence note first.
2. Open Start > C++ DevKit > "Check Microsoft Build Tools": it ends with MSVC_DEVKIT_OK.
3. Use the vcpkg libraries from CMake with `-DCMAKE_TOOLCHAIN_FILE=<install folder>\vcpkg\scripts\buildsystems\vcpkg.cmake`.

## First install on a new, offline PC: checklist
- [ ] Network cable unplugged / Wi-Fi off before running any setup.
- [ ] FlightCore setup finishes with no error message; install.log ends with "Install Python libraries: OK".
- [ ] "Check FlightCore installation" prints SELFCHECK_OK.
- [ ] FlightCore starts; File > New Scenario works; the 2D map shows tiles.
- [ ] FlightCore's FlightGear launcher starts FlightGear and it loads scenery (offline scenery on).
- [ ] "Check C++ DevKit" prints DEVKIT_OK.
- [ ] (If installed) "Check Microsoft Build Tools" prints MSVC_DEVKIT_OK.

## Troubleshooting
- **A step failed during setup:** the message names the step; details are in install.log in the install folder. Run the same setup again to repair.
- **`import vlc` fails in your own script:** sign out and back in once after installing (Windows passes the new PYTHON_VLC_LIB_PATH / PYTHON_VLC_MODULE_PATH variables only to programs started afterwards), or run the script with FlightCore's Python.
- **FlightGear paths are empty in FlightCore:** the FlightGear component was not installed; install it (run the setup again, choose it) or set the paths in the launcher to an existing FlightGear.
- **pacman in the C++ DevKit says the keyring is missing:** run `pacman-key --init && pacman-key --populate msys2` in the UCRT64 shell. Installing new packages needs their .pkg.tar.zst files (no internet): copy them in and use `pacman -U <files>`.
- **3D viewer FAIL in the check:** the line shows the viewer's exit code and its last message. Common causes are a graphics driver without OpenGL 3.3 (update the driver) and a missing `viewer3d\bin` folder (run the FlightCore setup again). The 3D View's own log is `fc3d.log` in the FlightCore folder, next to `flightgear_logs.sqlite3`.
- **Microsoft Build Tools setup fails:** it needs admin rights and about 10 GB (estimate) free on C:.

## Uninstalling
Use Windows Settings > Apps. FlightCore's uninstaller keeps your database (flightgear_logs.sqlite3) and the scenarios you saved; delete the folder yourself if you want them gone. The C++ DevKit uninstaller removes everything it installed and anything installed into MSYS2 later, but keeps the home folder (your own files); delete it yourself if you want it gone. The Build Tools themselves are removed separately, under Settings > Apps > "Visual Studio Build Tools 2022".

## Developer copy on a pen drive (run, change and rebuild on another offline PC)
`.\installer\make_pendrive.ps1 -Drive E:` copies the project (source, git history, database, DTED, the setups and the build cache), the FlightGear folders from installer\local_paths.json and the UXG app onto a pen drive. That's about 22 GB, so use a 32 GB or bigger drive formatted exFAT or NTFS (not FAT32). Add `-SizeOnly` to see the size first. Run it again later and only the changed files are copied. Its START-HERE.md (installer\PENDRIVE.md) gives the steps on the other PC. That PC builds the setups with `.\installer\build_installers.ps1 -Offline`, which downloads nothing.

## Rebuilding the setups (development PC, with internet)
1. Copy installer\local_paths.example.json to installer\local_paths.json and set the four folders (DTED, installed FlightGear, FlightGear data, TerraSync). Two more keys are optional and only matter for the Build Tools setup:
   - `vs_layout_dir`: where Microsoft's offline layout is downloaded. Microsoft's bootstrapper rejects layout paths of 80 or more characters, so use a short folder (here `D:/fc-vs-layout`).
   - `vcpkg_dir`: where vcpkg is checked out and built. vcpkg's OpenCV build fails under paths with spaces, so use a short folder without spaces (here `D:/fc-vcpkg`).
2. From the repo root, in PowerShell: `.\installer\build_installers.ps1` (add `-WithMsvc` for the Build Tools setup; `-Only flightcore` or `-Only cppdevkit` for one setup; `-Stage gather|stage|compile` for one stage), or `python installer\build.py --with-msvc`. A full build takes hours: the FlightCore compile alone is about an hour. The FlightCore stage step now also builds the 3D viewer (`viewer3d\build.sh`), so the C++ DevKit must be installed on the build PC (`devkit_dir` in `local_paths.json`, default `C:/msys64`). The viewer build and bundle step took about 10 minutes on this PC, most of it the DLL-bundling loop, and it runs on every FlightCore stage.
3. The gather stage is the only step that uses the internet; it fetches only what is missing and records every file's SHA-256 in installer\sources.json. The stage step refuses any file whose hash changed.
4. The setups appear in installer\dist\.

Building the Build Tools setup needs the Visual Studio 2022 Build Tools installed once on the build PC, from the layout that gather downloads (gather stops and prints the install command; run it, then run gather again).

The `vs_buildtools` hash in installer\sources.json is of a moving aka.ms URL, so Microsoft may publish a newer file. If a re-gather on a fresh cache reports a hash mismatch for it, delete that entry's `sha256` line in sources.json and run gather again; it records the new hash. Check the new file is the one you want, then commit sources.json.

### Adding a library later
- Python: add `name==version` to installer\requirements-extras.txt (or requirements-runtime.txt if FlightCore imports it), rebuild.
- C++ (MSYS2): add the package name without its "mingw-w64-ucrt-x86_64-" prefix to installer\cpp-packages.txt, rebuild.
- C++ (MSVC): add the vcpkg port to installer\vcpkg-ports.txt, rebuild with -WithMsvc.
Commit the changed list and installer\sources.json together.
