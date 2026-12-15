"""Builds FlightCore's offline setups (sub-project E0; spec
docs/superpowers/specs/2026-12-15-offline-installers-e0-design.md).

    python installer\\build.py                      every stage, every setup
    python installer\\build.py --stage gather       fetch only what is missing
    python installer\\build.py --only flightcore    one setup
    python installer\\build.py --with-msvc          also the MSVC setup

Stages, in order:
  gather   The only stage that uses the internet, and only on this
           development PC. Fetches every file in sources.json that is not
           cached yet, the Python wheels, and (later tasks) the MSYS2
           packages and the Microsoft layout, recording SHA-256 hashes in
           sources.json. Installs Inno Setup on this PC if it is missing.
  stage    Checks every cached file against sources.json, then assembles
           each setup's payload under installer/cache/stage/.
  compile  Runs Inno Setup's compiler; the setups land in installer/dist/.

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


def gather(components: set, with_msvc: bool) -> None:
    """The gather stage for the chosen setups."""
    data = sources.load()
    gather_files(data, components | ({"msvc"} if with_msvc else set()))
    ensure_inno_setup(data)
    if "flightcore" in components:
        gather_wheels(data)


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
    """Assembles installer/cache/stage/flightcore: app (the tracked files),
    python (CPython from the NuGet package) and vlc (libVLC and plugins).
    The wheels stay in installer/cache/wheels and the big local folders
    stay where they are (ruling 10); compile points Inno Setup at them."""
    sources.verify_group(data["wheels"], WHEELS_DIR, "wheel")
    for entry_id in ("python", "vlc"):
        item = sources.entry(data, entry_id)
        sources.verify_file(DOWNLOADS_DIR / item["file"], item["sha256"], entry_id)
    local = load_local_paths()

    out = STAGE_DIR / "flightcore"
    remove_tree(out)
    print("[stage] FlightCore files tracked by git")
    print(f"  {export_tracked_files(out / 'app')} files")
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
    measured = {"app": out / "app", "python": out / "python", "vlc": out / "vlc", "wheels": WHEELS_DIR}
    measured.update({key: Path(value) for key, value in local.items()})
    for label, folder in measured.items():
        size, files = folder_size(folder)
        print(f"  {label:<24} {size / 1e9:7.2f} GB  {files:>8} files  {folder}")


def stage(components: set, with_msvc: bool) -> None:
    """The stage step for the chosen setups."""
    data = sources.load()
    if "flightcore" in components:
        stage_flightcore(data)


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


def compile_setups(components: set, with_msvc: bool) -> None:
    """The compile stage for the chosen setups."""
    iscc = find_iscc()
    if iscc is None:
        raise SourceError("Inno Setup 7 is not installed; run the gather stage first")
    version = app_version()
    if "flightcore" in components:
        compile_flightcore(iscc, version)


# ------------------------------------------------------------------ main


def main(argv=None) -> int:
    """Parses the command line and runs the chosen stages in order."""
    parser = argparse.ArgumentParser(description="Build FlightCore's offline setups.")
    parser.add_argument("--stage", choices=("gather", "stage", "compile", "all"), default="all")
    parser.add_argument("--only", choices=("flightcore",), default=None,
                        help="build one setup (default: every setup)")
    parser.add_argument("--with-msvc", action="store_true", help="also build the Microsoft Build Tools setup")
    args = parser.parse_args(argv)
    components = {args.only} if args.only else {"flightcore"}
    try:
        if args.stage in ("gather", "all"):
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
