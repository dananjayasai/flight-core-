# FlightCore developer copy - setting up a PC with no internet

This pen drive has everything you need to run FlightCore, change its code and build its setup .exe on another PC, with no internet. It was made with `installer\make_pendrive.ps1`.

**What's on it.** `FlightCore-DevKit\D\...` holds the folders exactly as they were on drive D: of the PC that made it:
- `Project jaitra\FlightGear Saves\Flight Core V2`: the FlightCore source, its whole git history (every branch), the database and scenarios, the DTED terrain, the built 3D viewer, the setups (`installer\dist`) and the build cache (`installer\cache`).
- `Project jaitra\Flight gear\...`: FlightGear (program, data, TerraSync scenery).
- `Project jaitra\UXG app - Copy`: the UXG app (RF Studio), if it was there.

Needs Windows 10 or 11, 64-bit, and about 40 GB free on D: (check the size of `FlightCore-DevKit` on the pen drive).

## 1. Copy the folders to the PC

Open PowerShell and run this, with your pen drive's letter in place of `E:`:

    robocopy E:\FlightCore-DevKit\D D:\ /E /MT:16

It copies about 500,000 files, so it can take an hour or more. If it stops partway, run the same command again; it skips the files that are already there.

**No D: drive on this PC?** Copy to another drive (for example `robocopy E:\FlightCore-DevKit\D C:\ /E /MT:16`). Then:
- edit the paths in `installer\local_paths.json`;
- in FlightCore's FlightGear tab, set the fgfs.exe, FlightGear data and TerraSync folders.

## 2. Install the tools (each takes a few minutes, no internet needed)

Every path below is inside `D:\Project jaitra\FlightGear Saves\Flight Core V2`.

1. **Git**: run `installer\cache\downloads\Git-2.56.1.2-64-bit.exe`, accepting the defaults.
2. **Python, with FlightCore's libraries**: run `installer\dist\FlightCore-Setup\FlightCore-Setup.exe` and choose **"FlightCore only"**. You don't need its FlightGear, because you copied it in step 1. This installs a private Python at `C:\Users\<you>\FlightCore\python`, which has PySide6, numpy, openpyxl, OpenCV and VLC. It also installs a ready-to-use FlightCore in the Start menu.
3. **C++ DevKit** (needed to build the 3D viewer): run `installer\dist\CppDevKit-Setup\CppDevKit-Setup.exe` and keep the folder `C:\msys64`.
4. *(Optional, only if the pen drive was made with `-WithMsvc`)*: `installer\dist\CppDevKit-MSVC-Setup\CppDevKit-MSVC-Setup.exe`.

Then put the private Python on PATH, so `python` works in every new window:

    $py = "$env:USERPROFILE\FlightCore\python"
    [Environment]::SetEnvironmentVariable("Path", "$py;$py\Scripts;" + [Environment]::GetEnvironmentVariable("Path", "User"), "User")

Close PowerShell and open a new one.

## 3. Run FlightCore from the source

    cd "D:\Project jaitra\FlightGear Saves\Flight Core V2"
    python main.py

It uses the same database, scenarios and FlightGear paths as the PC the pen drive came from.

Then check git:

    git status
    git worktree prune

`git status` should show the same branch and history. `git worktree prune` forgets the Claude worktree folders, which weren't copied.

## 4. Rebuild the 3D viewer (after changing C++ code in viewer3d)

Open Start > C++ DevKit > **UCRT64 shell** and run:

    cd "/d/Project jaitra/FlightGear Saves/Flight Core V2/viewer3d"
    ./build.sh

It ends with `BUILD_FC3D_OK`, and the new viewer is in `viewer3d\bin`.

## 5. Build the setup .exe

In PowerShell:

    cd "D:\Project jaitra\FlightGear Saves\Flight Core V2"
    .\installer\build_installers.ps1 -Offline -Only flightcore

- `-Offline` means nothing is downloaded: every file comes from `installer\cache`, checked against its recorded SHA-256. The first run installs Inno Setup from the cache.
- To rebuild both FlightCore-Setup and CppDevKit-Setup, leave out `-Only flightcore`.
- The build packs what git has committed (`HEAD`), so commit your changes first.
- It rebuilds the 3D viewer with the C++ DevKit, and needs the FlightGear folders named in `installer\local_paths.json`.
- It ends with `BUILD_OK`. The new setup is in `installer\dist\FlightCore-Setup`, and installing it is described in `INSTALL.md`.

Adding a new Python or C++ library needs the internet: do that on a PC that has it (see "Adding a library later" in `INSTALL.md`), then make the pen drive again.

## Updating the pen drive later

On the PC with the newest code, run this again:

    .\installer\make_pendrive.ps1 -Drive E:

Only changed files are copied. On the other PC, run step 1's robocopy command again.
