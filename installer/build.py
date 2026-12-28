"""Builds FlightCore's offline setups (sub-project E0; spec
docs/superpowers/specs/2026-12-15-offline-installers-e0-design.md).

    python installer\\build.py                      every stage, every setup
    python installer\\build.py --stage gather       fetch only what is missing
    python installer\\build.py --only flightcore    one setup
    python installer\\build.py --with-msvc          also the MSVC setup
    python installer\\build.py --offline            no internet: build from installer/cache only

Stages, in order:
  gather   The only stage that uses the internet, and only on this
           development PC. Fetches every file in sources.json that is not
           cached yet, the Python wheels, and (later tasks) the MSYS2
           packages and the Microsoft layout, recording SHA-256 hashes in
           sources.json. Installs Inno Setup on this PC if it is missing.
  stage    Checks every cached file against sources.json, then assembles
           each setup's payload under installer/cache/stage/.
  compile  Runs Inno Setup's compiler; the setups land in installer/dist/.

--offline (a PC with no internet, e.g. one set up from the pen drive copy):
the gather stage downloads nothing; it only installs Inno Setup from the
cached installer if it is missing. stage then checks every cached file
against sources.json as usual, so a missing or changed file still stops
the build with its name.

installer/build_installers.ps1 is a thin PowerShell wrapper around this
file. Every failure stops the build with a message naming what failed.
"""

import argparse
import datetime
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import sources
from sources import CACHE_DIR, DOWNLOADS_DIR, INSTALLER_DIR, SourceError

REPO_ROOT = INSTALLER_DIR.parent
STAGE_DIR = CACHE_DIR / "stage"
DIST_DIR = INSTALLER_DIR / "dist"
WHEELS_DIR = CACHE_DIR / "wheels"
TOOLS_DIR = CACHE_DIR / "tools"
LOCAL_PATHS_JSON = INSTALLER_DIR / "local_paths.json"
REQUIREMENTS = (INSTALLER_DIR / "requirements-runtime.txt", INSTALLER_DIR / "requirements-extras.txt")
MSYS2_PKGS_DIR = CACHE_DIR / "msys2-pkgs"
CPP_PACKAGES = INSTALLER_DIR / "cpp-packages.txt"
DEVKIT_DIR = INSTALLER_DIR / "devkit"
# Every name in cpp-packages.txt is a UCRT64 package: this prefix is added.
MSYS2_PREFIX = "mingw-w64-ucrt-x86_64-"


def _optional_local_dir(key: str, default: Path) -> Path:
    """Returns the folder local_paths.json names under an optional key, or
    the default inside installer/cache. Two tools need short, space-free
    folders: Microsoft's bootstrapper refuses a layout path of 80 characters
    or more (exit code 5007), and vcpkg's OpenCV build cannot find pkgconf
    when its folder path has spaces. A deep checkout or worktree breaks both."""
    if LOCAL_PATHS_JSON.is_file():
        override = json.loads(LOCAL_PATHS_JSON.read_text(encoding="utf-8")).get(key)
        if override:
            return Path(override)
    return default


VS_LAYOUT_DIR = _optional_local_dir("vs_layout_dir", CACHE_DIR / "vs-layout")
VCPKG_DIR = _optional_local_dir("vcpkg_dir", CACHE_DIR / "vcpkg")
# The installed C++ DevKit (installer/cppdevkit.iss) whose UCRT64
# toolchain builds the 3D viewer during the FlightCore stage step.
VIEWER_DEVKIT_DIR = _optional_local_dir("devkit_dir", Path("C:/msys64"))
VIEWER_DIR = REPO_ROOT / "viewer3d"
VCPKG_EXPORT_DIR = CACHE_DIR / "vcpkg-export"
VCPKG_PORTS = INSTALLER_DIR / "vcpkg-ports.txt"
VCPKG_URL = "https://github.com/microsoft/vcpkg"
VCPKG_TAG = "2026.10.16"
VS_WORKLOAD = "Microsoft.VisualStudio.Workload.VCTools"
VSWHERE = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"

# The folders local_paths.json must name for the FlightCore setup, with a
# short description for error messages.
LOCAL_PATH_KEYS = {
    "dted_dir": "the DTED tiles (terrain_data/dted in the main checkout)",
    "flightgear_program_dir": "the installed FlightGear 2024.1 folder (holds bin\\fgfs.exe)",
    "flightgear_data_dir": "FlightGear's data folder fgdata_2024_1",
    "terrasync_dir": "the offline TerraSync scenery folder",
}

# Tracked paths that never go into the FlightCore setup: the knowledge
# graph and Claude Code's own folder are development tooling.
EXCLUDED_PREFIXES = ("graphify-out/", ".claude/")

# Where Inno Setup 7's compiler can be, in the order they are tried: a
# per-user install (what gather does), then a machine-wide one.
ISCC_CANDIDATES = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 7" / "ISCC.exe",
    Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Inno Setup 7" / "ISCC.exe",
    Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Inno Setup 7" / "ISCC.exe",
)


def run(cmd, **kwargs) -> subprocess.CompletedProcess:
    """Runs one program, printing its command line first, and raises
    CalledProcessError (which stops the build) if it fails."""
    print("  > " + subprocess.list2cmdline([str(part) for part in cmd]), flush=True)
    return subprocess.run([str(part) for part in cmd], check=True, **kwargs)


def remove_tree(path: Path) -> None:
    """Deletes a folder tree, first clearing the read-only flag on any file
    that has it (git and MSYS2 leave some), so Windows lets it go."""

    def _clear_and_retry(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if Path(path).exists():
        shutil.rmtree(path, onexc=_clear_and_retry)


def load_local_paths() -> dict:
    """Reads installer/local_paths.json and checks every folder it names
    exists. The file is per-PC and git-ignored; local_paths.example.json is
    the template."""
    if not LOCAL_PATHS_JSON.is_file():
        raise SourceError(f"{LOCAL_PATHS_JSON} is missing: copy local_paths.example.json to it and edit the paths")
    paths = json.loads(LOCAL_PATHS_JSON.read_text(encoding="utf-8"))
    for key, meaning in LOCAL_PATH_KEYS.items():
        value = paths.get(key, "")
        if not value or not Path(value).is_dir():
            raise SourceError(f"local_paths.json '{key}' must be {meaning}; '{value}' is not a folder")
    return paths


def find_iscc():
    """Returns the path of Inno Setup 7's command-line compiler, or None."""
    for candidate in ISCC_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def app_version() -> str:
    """The version shown in Windows' installed-apps list: today's date and
    the commit the setup was built from, e.g. 2026.12.15-9b2c686f."""
    commit = subprocess.check_output(["git", "-C", str(REPO_ROOT), "rev-parse", "--short=8", "HEAD"], text=True).strip()
    return f"{datetime.date.today():%Y.%m.%d}-{commit}"


# ---------------------------------------------------------------- gather


def gather_files(data: dict, components: set) -> None:
    """Downloads every sources.json file entry for the chosen components
    (plus the build tools), saving sources.json each time a hash is
    recorded so an interruption never loses one."""
    for item in data["files"]:
        if item["component"] in components or item["component"] == "tool":
            print(f"[gather] {item['id']}")
            if sources.fetch_entry(item):
                sources.save(data)


def ensure_inno_setup(data: dict) -> Path:
    """Installs Inno Setup 7 for the current user from the cached installer
    if its compiler is not on this PC yet, and returns the compiler path."""
    iscc = find_iscc()
    if iscc is None:
        installer = DOWNLOADS_DIR / sources.entry(data, "innosetup")["file"]
        print("[gather] installing Inno Setup for the current user")
        run([installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CURRENTUSER"])
        iscc = find_iscc()
    if iscc is None:
        raise SourceError("Inno Setup was installed but ISCC.exe was not found in " + ", ".join(map(str, ISCC_CANDIDATES)))
    return iscc


def gather_wheels(data: dict) -> None:
    """Downloads Windows x64 / CPython 3.14 wheels for both requirement
    lists and every dependency into a fresh folder, then makes it the
    wheel cache and records each wheel's hash. A wheel whose name was seen
    before must have the same hash, or the build stops."""
    fresh = CACHE_DIR / "wheels.new"
    remove_tree(fresh)
    cmd = [sys.executable, "-m", "pip", "download", "--only-binary=:all:", "--platform", "win_amd64",
           "--python-version", "3.14", "--implementation", "cp", "--abi", "cp314", "--dest", fresh]
    for requirement_file in REQUIREMENTS:
        cmd += ["-r", requirement_file]
    print("[gather] Python wheels")
    run(cmd)
    recorded = sources.record_group(fresh, [p.name for p in fresh.glob("*.whl")])
    for name, digest in recorded.items():
        previous = data["wheels"].get(name)
        if previous and previous != digest:
            raise SourceError(f"wheel {name} now has SHA-256 {digest}, sources.json recorded {previous}")
    remove_tree(WHEELS_DIR)
    fresh.rename(WHEELS_DIR)
    data["wheels"] = recorded
    sources.save(data)


def msys_bash(root: Path, script: str, env=None) -> subprocess.CompletedProcess:
    """Runs a bash script inside an MSYS2 folder's UCRT64 environment (a
    login shell, so /etc/profile sets PATH and, on the very first run,
    creates the home folder and the pacman keyring). Extra environment
    variables pass Windows paths in; scripts turn them into MSYS2 paths
    with cygpath."""
    full_env = dict(os.environ, MSYSTEM="UCRT64", CHERE_INVOKING="1", **(env or {}))
    return run([Path(root) / "usr" / "bin" / "bash.exe", "-lc", script], env=full_env)


def ensure_tool_msys2(data: dict) -> Path:
    """Unpacks the cached MSYS2 base archive into installer/cache/tools once
    and initialises it. This private copy is only the build's download
    tool; the DevKit's own copy is made fresh in the stage step."""
    root = TOOLS_DIR / "msys64"
    if not (root / "usr" / "bin" / "bash.exe").is_file():
        TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        sfx = DOWNLOADS_DIR / sources.entry(data, "msys2-base")["file"]
        run([sfx, "-y", f"-o{TOOLS_DIR}"])
        msys_bash(root, "exit 0")
    return root


def gather_msys2_packages(data: dict) -> None:
    """Downloads every package in cpp-packages.txt plus all dependencies.
    pacman works against a throwaway empty root, so it fetches the full
    dependency closure, not just what the tool copy lacks; it checks each
    package's signature with the MSYS2 keyring while downloading. The
    exact file list (-Sp) is recorded with hashes in sources.json."""
    tool = ensure_tool_msys2(data)
    names = [MSYS2_PREFIX + name for name in sources.read_list(CPP_PACKAGES)]
    MSYS2_PKGS_DIR.mkdir(parents=True, exist_ok=True)
    list_file = CACHE_DIR / "msys2-files.txt"
    script = r'''
set -euo pipefail
root=$(mktemp -d)
mkdir -p "$root/var/lib/pacman"
pkgdir=$(cygpath -u "$PKG_DIR")
# The tool copy's keyring is created once; the throwaway root has none, so
# pacman is pointed at the tool copy's keyring with --gpgdir.
if [ ! -d /etc/pacman.d/gnupg/private-keys-v1.d ]; then
    pacman-key --init
    pacman-key --populate msys2
fi
opts=(--root "$root" --dbpath "$root/var/lib/pacman" --gpgdir /etc/pacman.d/gnupg)
pacman "${opts[@]}" -Sy --noconfirm
pacman "${opts[@]}" -Sp --print-format '%f' $PACKAGES > "$(cygpath -u "$LIST_FILE")"
pacman "${opts[@]}" -Sw --noconfirm --cachedir "$pkgdir" $PACKAGES
rm -rf "$root"
'''
    print("[gather] MSYS2 packages")
    msys_bash(tool, script, {"PKG_DIR": str(MSYS2_PKGS_DIR), "LIST_FILE": str(list_file), "PACKAGES": " ".join(names)})
    files = [line.strip() for line in list_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    recorded = sources.record_group(MSYS2_PKGS_DIR, files)
    for name, digest in recorded.items():
        previous = data["msys2_packages"].get(name)
        if previous and previous != digest:
            raise SourceError(f"MSYS2 package {name} now has SHA-256 {digest}, sources.json recorded {previous}")
    data["msys2_packages"] = recorded
    sources.save(data)
    print(f"  {len(recorded)} packages")


def find_vs_install():
    """Returns the folder of an installed Visual Studio product that has the
    MSVC x64 compiler, as vswhere reports it, or None."""
    if not VSWHERE.is_file():
        return None
    found = subprocess.run([str(VSWHERE), "-products", "*", "-latest", "-requires",
                            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                           capture_output=True, text=True).stdout.strip()
    return Path(found) if found else None


def gather_msvc(data: dict) -> None:
    """Builds Microsoft's offline layout of the C++ Build Tools (the
    bootstrapper downloads it from Microsoft), then the vcpkg export. The
    export needs MSVC installed on this PC: if it is not, the build stops
    and says how to install it from the layout (Windows asks for admin
    rights, so a person starts that step)."""
    if len(str(VS_LAYOUT_DIR)) >= 80:
        raise SourceError(f"the layout path {VS_LAYOUT_DIR} is {len(str(VS_LAYOUT_DIR))} characters; Microsoft's bootstrapper needs "
                          'fewer than 80. Set "vs_layout_dir" in installer/local_paths.json to a short folder such as D:/fc-vs-layout')
    bootstrapper = DOWNLOADS_DIR / sources.entry(data, "vs_buildtools")["file"]
    print("[gather] Microsoft C++ Build Tools offline layout")
    run([bootstrapper, "--layout", VS_LAYOUT_DIR, "--add", VS_WORKLOAD, "--includeRecommended",
         "--lang", "en-US", "--passive", "--wait"])
    if find_vs_install() is None:
        raise SourceError(
            "Microsoft C++ Build Tools are not installed on this PC yet; the vcpkg libraries are built with them.\n"
            f"Install them from the layout (Windows will ask for admin rights):\n"
            f'  "{VS_LAYOUT_DIR / "vs_BuildTools.exe"}" --noweb --passive --wait --norestart --add {VS_WORKLOAD} --includeRecommended\n'
            "then run the gather stage with --with-msvc again.")
    print("[gather] vcpkg libraries")
    if not (VCPKG_DIR / ".git").is_dir():
        run(["git", "clone", "--branch", VCPKG_TAG, "--depth", "1", VCPKG_URL, VCPKG_DIR])
    vcpkg_env = dict(os.environ, VCPKG_DISABLE_METRICS="1")
    if not (VCPKG_DIR / "vcpkg.exe").is_file():
        run(["cmd", "/c", VCPKG_DIR / "bootstrap-vcpkg.bat", "-disableMetrics"], cwd=VCPKG_DIR, env=vcpkg_env)
    ports = [f"{port}:x64-windows" for port in sources.read_list(VCPKG_PORTS)]
    run([VCPKG_DIR / "vcpkg.exe", "install", *ports], cwd=VCPKG_DIR, env=vcpkg_env)
    remove_tree(VCPKG_EXPORT_DIR)
    run([VCPKG_DIR / "vcpkg.exe", "export", *ports, "--raw", f"--output-dir={CACHE_DIR}", "--output=vcpkg-export"],
        cwd=VCPKG_DIR, env=vcpkg_env)


def gather(components: set, with_msvc: bool) -> None:
    """The gather stage for the chosen setups."""
    data = sources.load()
    gather_files(data, components | ({"msvc"} if with_msvc else set()))
    ensure_inno_setup(data)
    if "flightcore" in components:
        gather_wheels(data)
    if "cppdevkit" in components:
        gather_msys2_packages(data)
        if with_msvc:
            gather_msvc(data)


# ----------------------------------------------------------------- stage


def export_tracked_files(dest: Path) -> int:
    """Writes every file git tracks at HEAD (minus EXCLUDED_PREFIXES) into
    dest, streaming `git archive` through tarfile so nothing untracked or
    uncommitted (a local edit, the database) can reach the setup. Returns
    the number of files written."""
    dest.mkdir(parents=True)
    process = subprocess.Popen(["git", "-C", str(REPO_ROOT), "archive", "--format=tar", "HEAD"], stdout=subprocess.PIPE)
    count = 0
    with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
        for member in archive:
            # The slash is appended so the bare directory entries
            # ("graphify-out", ".claude") are skipped too, not left as empty folders.
            if (member.name + "/").startswith(EXCLUDED_PREFIXES):
                continue
            archive.extract(member, dest, filter="data")
            count += member.isfile()
    if process.wait() != 0:
        raise SourceError("git archive failed")
    return count


def build_viewer(bin_dir: Path | None = None) -> Path:
    """Builds the 3D viewer from this checkout (viewer3d/build.sh: CMake,
    Ninja, the unit tests, install and bundle) with the installed C++
    DevKit, and returns the folder holding fc3d.exe. Stops the build when
    the DevKit is not installed or the build fails.

    bin_dir exists for building somewhere other than the checkout's
    viewer3d/bin (for example when a stuck fc3d.exe locks that folder);
    it is handed to build.sh as FC3D_BIN_DIR. The default is viewer3d/bin."""
    bash = VIEWER_DEVKIT_DIR / "usr" / "bin" / "bash.exe"
    if not bash.is_file():
        raise SourceError(f"the 3D viewer needs the C++ DevKit at {VIEWER_DEVKIT_DIR}: install "
                          "installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe, or set \"devkit_dir\" in "
                          "installer/local_paths.json")
    bin_dir = Path(bin_dir) if bin_dir is not None else VIEWER_DIR / "bin"
    # cygpath turns the Windows paths passed in the environment into MSYS2 paths.
    msys_bash(VIEWER_DEVKIT_DIR,
              'export FC3D_BIN_DIR="$(cygpath -u "$FC3D_BIN_WIN")"; cd "$(cygpath -u "$VIEWER_DIR")" && bash ./build.sh',
              {"VIEWER_DIR": str(VIEWER_DIR), "FC3D_BIN_WIN": str(bin_dir)})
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
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    run([bin_dir / "fc3d.exe", "--selftest", CACHE_DIR / "fc3d_selftest.png", "--data-root", data_root,
         "--dted-dir", dted_dir, "--log", CACHE_DIR / "fc3d_selftest.log"], env=env)


def extract_zip_folder(archive_path: Path, inner_prefix: str, dest: Path) -> None:
    """Extracts the members of a zip under inner_prefix into dest, dropping
    the prefix (the NuGet package keeps Python in tools/, the VLC zip in
    vlc-3.0.24/)."""
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if not info.filename.startswith(inner_prefix) or info.is_dir():
                continue
            target = dest / info.filename[len(inner_prefix):]
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)


def folder_size(path: Path) -> tuple:
    """Returns (total bytes, file count) of a folder tree."""
    total = files = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            total += os.path.getsize(os.path.join(root, name))
            files += 1
    return total, files


def stage_flightcore(data: dict) -> None:
    """Assembles installer/cache/stage/flightcore: app (the tracked files plus
    the built 3D viewer in app/viewer3d/bin),
    python (CPython from the NuGet package) and vlc (libVLC and plugins).
    The wheels stay in installer/cache/wheels and the big local folders
    stay where they are (ruling 10); compile points Inno Setup at them."""
    sources.verify_group(data["wheels"], WHEELS_DIR, "wheel")
    # flightcore.iss ships every *.whl in the folder and pip --find-links would
    # install any of them, so a wheel sources.json does not record must not ride along.
    strays = sorted(path.name for path in WHEELS_DIR.glob("*.whl") if path.name not in data["wheels"])
    if strays:
        raise SourceError(f"{WHEELS_DIR} holds wheels sources.json does not record: {strays}; delete them or re-run gather")
    for entry_id in ("python", "vlc"):
        item = sources.entry(data, entry_id)
        sources.verify_file(DOWNLOADS_DIR / item["file"], item["sha256"], entry_id)
    local = load_local_paths()

    out = STAGE_DIR / "flightcore"
    remove_tree(out)
    print("[stage] FlightCore files tracked by git")
    print(f"  {export_tracked_files(out / 'app')} files")
    print("[stage] 3D viewer (viewer3d/build.sh with the C++ DevKit)")
    shutil.copytree(build_viewer(), out / "app" / "viewer3d" / "bin")
    selftest_viewer(out / "app" / "viewer3d" / "bin", out / "app", Path(local["dted_dir"]))
    print("[stage] Python 3.14 runtime")
    extract_zip_folder(DOWNLOADS_DIR / sources.entry(data, "python")["file"], "tools/", out / "python")
    if not (out / "python" / "python.exe").is_file() or not (out / "python" / "pythonw.exe").is_file():
        raise SourceError("the Python package has no python.exe/pythonw.exe under tools/")
    run([out / "python" / "python.exe", "-c", "import sys, ensurepip; print(sys.version)"])
    print("[stage] libVLC runtime")
    extract_zip_folder(DOWNLOADS_DIR / sources.entry(data, "vlc")["file"], "vlc-3.0.24/", out / "vlc")
    if not (out / "vlc" / "libvlc.dll").is_file() or not (out / "vlc" / "plugins").is_dir():
        raise SourceError("the VLC zip has no libvlc.dll/plugins under vlc-3.0.24/")
    print("[stage] checking the bundled wheels install offline (pip --dry-run --no-index)")
    cmd = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--no-index",
           "--find-links", WHEELS_DIR]
    for requirement_file in REQUIREMENTS:
        cmd += ["-r", requirement_file]
    run(cmd)

    print("[stage] payload sizes")
    measured = {"app": out / "app", "viewer3d": out / "app" / "viewer3d" / "bin", "python": out / "python", "vlc": out / "vlc", "wheels": WHEELS_DIR}
    measured.update({key: Path(value) for key, value in local.items()})
    for label, folder in measured.items():
        size, files = folder_size(folder)
        print(f"  {label:<24} {size / 1e9:7.2f} GB  {files:>8} files  {folder}")


def stage_cppdevkit(data: dict) -> None:
    """Assembles installer/cache/stage/cppdevkit/msys64: a fresh MSYS2 from
    the base archive with every recorded package installed offline
    (pacman -U on the local files, ruling 4), the check scripts copied in,
    and the DevKit check run once right here. Then the per-builder parts
    are removed: the home folders, the package cache, temp files and the
    pacman keyring (each installation creates its own on first launch)."""
    sources.verify_group(data["msys2_packages"], MSYS2_PKGS_DIR, "MSYS2 package")
    item = sources.entry(data, "msys2-base")
    sources.verify_file(DOWNLOADS_DIR / item["file"], item["sha256"], "msys2-base")
    # CppDevKit-Setup ships the Git for Windows installer too, so it is hash-checked like the base archive.
    git_item = sources.entry(data, "git")
    sources.verify_file(DOWNLOADS_DIR / git_item["file"], git_item["sha256"], "git")
    out = STAGE_DIR / "cppdevkit"
    remove_tree(out)
    out.mkdir(parents=True)
    print("[stage] MSYS2 base")
    run([DOWNLOADS_DIR / item["file"], "-y", f"-o{out}"])
    root = out / "msys64"
    msys_bash(root, "exit 0")
    list_file = out / "packages.txt"
    # newline="\n" keeps Windows from writing CRLF, which bash would read as part of each file name.
    with open(list_file, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(str(MSYS2_PKGS_DIR / name) for name in data["msys2_packages"]) + "\n")
    print(f"[stage] installing {len(data['msys2_packages'])} packages offline")
    script = r'''
set -euo pipefail
# pacman -U checks each package's signature file, so the keyring must exist
# first; it is deleted again below.
pacman-key --init
pacman-key --populate msys2
mapfile -t files < <(while IFS= read -r line; do cygpath -u "${line%$'\r'}"; done < "$(cygpath -u "$LIST_FILE")")
pacman -U --noconfirm --needed "${files[@]}"
'''
    msys_bash(root, script, {"LIST_FILE": str(list_file)})
    list_file.unlink()
    # MSYS2's first-start script (07-pacman-key.post) runs
    # "pacman-key --refresh-keys" after creating the keyring, which contacts
    # keyserver.ubuntu.com. The DevKit must start offline, and the keyring
    # package already holds every key needed, so that one line is removed.
    post_install = root / "etc" / "post-install" / "07-pacman-key.post"
    lines = post_install.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if "--refresh-keys" not in line]
    if len(kept) != len(lines) - 1:
        raise SourceError(f"{post_install} no longer has exactly one --refresh-keys line; review the first-start script")
    post_install.write_text("".join(kept), encoding="utf-8", newline="")
    for name in ("devkit_check.sh", "devkit_check.cmd", "env.cmd"):
        shutil.copy2(DEVKIT_DIR / name, root / name)
    print("[stage] running the DevKit check in the staged copy")
    run([root / "devkit_check.cmd", "--no-pause"])
    for leftover in ("home", "tmp", "var/cache/pacman/pkg", "etc/pacman.d/gnupg"):
        remove_tree(root / leftover)
    (root / "home").mkdir()
    (root / "tmp").mkdir()
    size, files = folder_size(root)
    print(f"  msys64 {size / 1e9:.2f} GB, {files} files")


def stage_msvc(data: dict) -> None:
    """Checks the MSVC payload: the bootstrapper's hash, Microsoft's own
    verification of the layout (ruling 7), and that the vcpkg export holds
    its CMake toolchain file."""
    item = sources.entry(data, "vs_buildtools")
    sources.verify_file(DOWNLOADS_DIR / item["file"], item["sha256"], "vs_buildtools")
    print("[stage] verifying the Microsoft layout")
    run([VS_LAYOUT_DIR / "vs_BuildTools.exe", "--layout", VS_LAYOUT_DIR, "--verify", "--passive", "--wait"])
    if not (VCPKG_EXPORT_DIR / "scripts" / "buildsystems" / "vcpkg.cmake").is_file():
        raise SourceError(f"{VCPKG_EXPORT_DIR} has no scripts/buildsystems/vcpkg.cmake; run gather --with-msvc")


def stage(components: set, with_msvc: bool) -> None:
    """The stage step for the chosen setups."""
    data = sources.load()
    if "flightcore" in components:
        stage_flightcore(data)
    if "cppdevkit" in components:
        stage_cppdevkit(data)
    if "cppdevkit" in components and with_msvc:
        stage_msvc(data)


# --------------------------------------------------------------- compile


def compile_flightcore(iscc: Path, version: str) -> None:
    """Compiles installer/flightcore.iss (Task 5) with every source folder
    passed as a /D define, into installer/dist/FlightCore-Setup/."""
    local = load_local_paths()
    out = STAGE_DIR / "flightcore"
    defines = {
        "AppVersion": version,
        "OutputDir": DIST_DIR / "FlightCore-Setup",
        "AppDir": out / "app",
        "PythonDir": out / "python",
        "VlcDir": out / "vlc",
        "WheelsDir": WHEELS_DIR,
        "DtedDir": local["dted_dir"],
        "FGProgramDir": local["flightgear_program_dir"],
        "FGDataDir": local["flightgear_data_dir"],
        "TerraSyncDir": local["terrasync_dir"],
    }
    remove_tree(DIST_DIR / "FlightCore-Setup")
    run([iscc, "/Qp", *[f"/D{key}={value}" for key, value in defines.items()], INSTALLER_DIR / "flightcore.iss"])


def compile_cppdevkit(iscc: Path, version: str) -> None:
    """Compiles installer/cppdevkit.iss into installer/dist/CppDevKit-Setup/."""
    data = sources.load()
    defines = {
        "AppVersion": version,
        "OutputDir": DIST_DIR / "CppDevKit-Setup",
        "Msys64Dir": STAGE_DIR / "cppdevkit" / "msys64",
        "GitInstaller": DOWNLOADS_DIR / sources.entry(data, "git")["file"],
    }
    remove_tree(DIST_DIR / "CppDevKit-Setup")
    run([iscc, "/Qp", *[f"/D{key}={value}" for key, value in defines.items()], INSTALLER_DIR / "cppdevkit.iss"])


def compile_msvc(iscc: Path, version: str) -> None:
    """Compiles installer/msvc.iss into installer/dist/CppDevKit-MSVC-Setup/."""
    defines = {
        "AppVersion": version,
        "OutputDir": DIST_DIR / "CppDevKit-MSVC-Setup",
        "LayoutDir": VS_LAYOUT_DIR,
        "VcpkgExportDir": VCPKG_EXPORT_DIR,
        "Workload": VS_WORKLOAD,
    }
    remove_tree(DIST_DIR / "CppDevKit-MSVC-Setup")
    run([iscc, "/Qp", *[f"/D{key}={value}" for key, value in defines.items()], INSTALLER_DIR / "msvc.iss"])


def compile_setups(components: set, with_msvc: bool) -> None:
    """The compile stage for the chosen setups."""
    iscc = find_iscc()
    if iscc is None:
        raise SourceError("Inno Setup 7 is not installed; run the gather stage first")
    version = app_version()
    if "flightcore" in components:
        compile_flightcore(iscc, version)
    if "cppdevkit" in components:
        compile_cppdevkit(iscc, version)
    if "cppdevkit" in components and with_msvc:
        compile_msvc(iscc, version)


# ------------------------------------------------------------------ main


def main(argv=None) -> int:
    """Parses the command line and runs the chosen stages in order."""
    parser = argparse.ArgumentParser(description="Build FlightCore's offline setups.")
    parser.add_argument("--stage", choices=("gather", "stage", "compile", "all"), default="all")
    parser.add_argument("--only", choices=("flightcore", "cppdevkit"), default=None,
                        help="build one setup (default: every setup)")
    parser.add_argument("--with-msvc", action="store_true", help="also build the Microsoft Build Tools setup")
    parser.add_argument("--offline", action="store_true",
                        help="no internet: skip every download and build only from installer/cache")
    args = parser.parse_args(argv)
    components = {args.only} if args.only else {"flightcore", "cppdevkit"}
    try:
        if args.stage in ("gather", "all"):
            if args.offline:
                # Nothing is fetched: Inno Setup comes from its cached
                # installer, and stage verifies every other cached file.
                ensure_inno_setup(sources.load())
            else:
                gather(components, args.with_msvc)
        if args.stage in ("stage", "all"):
            stage(components, args.with_msvc)
        if args.stage in ("compile", "all"):
            compile_setups(components, args.with_msvc)
    except (SourceError, subprocess.CalledProcessError, OSError) as exc:
        print(f"BUILD FAILED: {exc}", file=sys.stderr)
        return 1
    print("BUILD_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
