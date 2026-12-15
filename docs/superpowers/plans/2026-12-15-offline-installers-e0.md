# Offline Installers (Sub-project E0) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `FlightCore-Setup` (FlightCore, a private Python 3.14 with every library, OpenCV, VLC, map data, DTED, FlightGear) and `CppDevKit-Setup` (MSYS2/UCRT64 C++ toolchain and libraries incl. osgEarth), plus an optional `CppDevKit-MSVC-Setup`, all installable with no internet.

**Architecture:** One Python build tool (`installer/build.py`) runs three stages: gather (the only network use, on this development PC), stage (hash-check everything and assemble payloads), compile (Inno Setup 7). The setups copy pre-assembled folders; the only install-time program runs are pip from local wheels and, in the MSVC setup, Microsoft's offline layout installer.

**Tech Stack:** Python 3.14 (this PC's `python`), Inno Setup 7.1.1, MSYS2 (base 2026-11-20, pacman), Microsoft Visual Studio 2022 Build Tools layout, vcpkg 2026.10.16, PowerShell 5.1 (wrapper only).

**Spec:** `docs/superpowers/specs/2026-12-15-offline-installers-e0-design.md` (commits `9b2c686f`, `60d74f67`). Executors read it.

## Global Constraints

- **Offline rule.** Nothing either setup does, and nothing FlightCore does at run time, touches the network: pip runs with `--no-index`, MSYS2 packages are installed from local files, Microsoft's layout installer runs with `--noweb`. Only `build.py`'s gather stage (and Task 7's vcpkg build, part of gather) downloads.
- **Downloads only from these official sources:** api.nuget.org, pypi.org (via `pip download`), a VideoLAN mirror (see ruling 9), github.com (msys2-installer, jrsoftware/issrc, git-for-windows, microsoft/vcpkg), repo.msys2.org (via pacman), aka.ms/download.visualstudio.microsoft.com.
- **Every downloaded file is SHA-256 checked** at the stage step against `installer/sources.json`; a mismatch or missing file stops the build naming the file and both hashes.
- **Never run a recursive `grep -r` over `fgcore/`** (about 300,000 tracked map-tile files). Use `git grep -n "pattern" -- "*.py"` or name the files.
- **Comments and docstrings** explain what the code does and how, in full sentences, in every file (Python, PowerShell, Inno Setup Pascal, bash, cmd). Standing user rule.
- **Tests** are plain scripts in `tests/` run from the repo root with `python tests/<name>.py`; each prints one `..._OK` line last. Exit code 127 or a 0xC0000409 Qt teardown crash after the last line are known harmless quirks on this PC.
- **Staging:** stage by explicit path only. Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/` or `fgcore/launcher/flightgear_launcher.py`. Never commit anything under `installer/cache/` or `installer/dist/`.
- **Never use `git stash`** (the stash stack is shared with other sessions).
- Commit messages end with `Co-Authored-By: <the model that made the commit> <noreply@anthropic.com>`.
- **Worktree:** `d:\Project jaitra\FlightGear Saves\Flight Core V2\.claude\worktrees\offline-installers-e0`, branch `feature/offline-installers-e0`, cut from `master` `60d74f67` or later. `terrain_data/dted` is git-ignored and exists only in the main checkout; `installer/local_paths.json` points at it.
- **UAC / admin:** no step may simulate clicks or keystrokes on the user's screen. A step that needs administrator rights (Task 7 Step 4) is run by asking the user to start it and click the Windows prompt.
- **Long commands** (gather, stage, compile, installs) run with `run_in_background` or a 600000 ms timeout; never assume they finished.

## Rulings made while writing this plan

1. **FlightGear is copied, not installed.** The installed `FlightGear 2024.1` folder ships its own Microsoft runtime (`vcruntime140.dll`, `msvcp140*.dll`, `ucrtbase.dll`, the `api-ms-win-*` set), so the setup copies it into `{app}\FlightGear` instead of running FlightGear's installer (spec §3 said "run silently"). Result: the whole FlightCore setup needs no admin rights.
2. **The build logic is Python** (`installer/build.py`, `installer/sources.py`), so it can be unit-tested; `installer/build_installers.ps1` (the spec's entry point) is a ten-line wrapper that calls it.
3. **Offline scenery is on by default.** `AppSettingsStore.get_offline_scenery_enabled()` returns True unless the user saved "off". With no internet, TerraSync can only fail; a saved choice still wins.
4. **MSYS2 packages are installed at stage time** into the `msys64` folder the DevKit setup ships (MSYS2 is relocatable), instead of `pacman -U` at install time (spec §4.1). Fewer install-time failure points; the pacman keyring is removed from the payload so each installation creates its own on first launch.
5. **MSVC is a third setup**, `CppDevKit-MSVC-Setup.exe` (admin), built only with `--with-msvc`, instead of a component inside the admin-free DevKit setup (Inno Setup cannot elevate one component and still read its exit code).
6. **vcpkg ships as its prebuilt export only** (headers, libraries, DLLs and `scripts/buildsystems/vcpkg.cmake`), not the vcpkg repository/tool: offline, the tool cannot install anything (every port downloads its source).
7. **Microsoft's layout is checked with Microsoft's own `--verify`**, not our SHA-256 list (thousands of signed files, its own catalogue).
8. **Uninstall never deletes user data** (the database, scenarios the user saved); there is no prompt (spec §3 said "asks, default keep"). It removes everything the setup installed plus the pip-installed libraries.
9. **VLC comes from the RWTH Aachen VideoLAN mirror** (`ftp.halifax.rwth-aachen.de/videolan`): `download.videolan.org`'s TLS handshake stalls from this PC. The SHA-256 `fcf30850371ad10c9373cc4f0f4501e7dee49e3e9ae9f20c72fb2661a1ca6323` is pinned; the RWTH and OSUOSL mirrors publish the same value.
10. **Large local folders are read in place by Inno Setup** (measured 2026-12-15: map tiles 3.1 GB, DTED 967 MB, FlightGear program 307 MB, fgdata 2.8 GB, TerraSync 2.0 GB) (DTED, FlightGear program, FlightGear data, TerraSync; paths in `installer/local_paths.json`), not copied into the stage folder.
11. **Pinned versions** (checked 2026-12-15): Python 3.14.11 (NuGet `python`), PySide6 6.11.1, numpy 2.5.2, openpyxl 3.1.5, opencv-python 5.1.0.95, python-vlc 3.0.21203, VLC 3.0.24, Inno Setup 7.1.1, MSYS2 base 20261120, Git for Windows 2.56.1.2, vcpkg 2026.10.16, Visual Studio 2022 Build Tools (`aka.ms/vs/17`). Every MSYS2 package in `cpp-packages.txt` exists in the UCRT64 repo (osgEarth 3.8.1, OpenSceneGraph 3.6.5).

## File map

| File | Task | Responsibility |
|---|---|---|
| `fgcore/settings_store.py` | 1 | bundled FlightGear fallback, offline-scenery default |
| `tests/check_installer_settings.py` | 1 | test for Task 1 |
| `installer/sources.py` | 2 | download, record and verify SHA-256 |
| `installer/sources.json` | 2 (+4,6,7 fill hashes) | every downloaded file; wheel and MSYS2 package hashes |
| `installer/requirements-runtime.txt`, `requirements-extras.txt`, `cpp-packages.txt`, `vcpkg-ports.txt` | 2 | the plain-text lists |
| `installer/local_paths.example.json`, `.gitignore` | 2 | local folder paths; ignored build output |
| `tests/check_installer_sources.py` | 2 | test for `sources.py` |
| `installer/selfcheck.py`, `tests/check_installer_selfcheck.py` | 3 | installation self-check and its test |
| `installer/build.py`, `installer/build_installers.ps1` | 4 (+6,7) | the build tool and its wrapper |
| `installer/common.iss`, `installer/flightcore.iss` | 5 | FlightCore setup |
| `installer/cppdevkit.iss`, `installer/devkit/*` | 6 | C++ DevKit setup and its check scripts |
| `installer/msvc.iss`, `installer/devkit/devkit_check_msvc.cmd`, `installer/devkit/msvc_licence.txt` | 7 | MSVC setup |
| `INSTALL.md`, `README.md`, `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md` | 8 | docs |

---

### Task 1: Bundled FlightGear fallback and offline scenery default

Spec §6; rulings 1 and 3.

**Files:**
- Modify: `fgcore/settings_store.py` (module constants after `DEFAULT_AIRPORT_GUESS`; `get_fgfs_exe_path`, `get_fg_root_path`, `get_terrasync_dir_path`, `get_offline_scenery_enabled`)
- Create: `tests/check_installer_settings.py`

**Interfaces:**
- Produces: `settings_store.BUNDLED_FGFS_EXE`, `BUNDLED_FG_ROOT`, `BUNDLED_TERRASYNC_DIR` (`pathlib.Path`, module globals read at call time); getters return `str`. Task 3's self-check relies on these getters.

- [ ] **Step 1: Write the failing test** — create `tests/check_installer_settings.py`:

```python
"""In-repo test for sub-project E0's settings change (spec section 6).

When no FlightGear path is saved, FlightCore uses the FlightGear the
FlightCore setup bundles next to main.py; a saved path always wins; and
offline scenery is on unless the user turned it off. The test points the
bundled-path constants at a temporary folder and uses a temporary
database, so the real flightgear_logs.sqlite3 is never touched. Prints
INSTALLER_SETTINGS_OK when every check passes.

Run from the repo root:  python tests/check_installer_settings.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fgcore import settings_store  # noqa: E402
from fgcore.settings_store import AppSettingsStore  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_name:
    tmp = Path(tmp_name)
    # Point the bundled locations at the temporary folder. The getters
    # read these module globals each time they are called.
    settings_store.BUNDLED_FGFS_EXE = tmp / "FlightGear" / "bin" / "fgfs.exe"
    settings_store.BUNDLED_FG_ROOT = tmp / "FlightGear-data" / "fgdata_2024_1"
    settings_store.BUNDLED_TERRASYNC_DIR = tmp / "FlightGear-scenery" / "TerraSync"
    store = AppSettingsStore(tmp / "settings.sqlite3")

    # 1. Nothing saved and nothing bundled: the getters stay empty, as before E0.
    assert store.get_fgfs_exe_path() == "", "no bundled program yet"
    assert store.get_fg_root_path() == "", "no bundled FG_ROOT yet"
    assert store.get_terrasync_dir_path() == "", "no bundled TerraSync yet"

    # 2. The bundled FlightGear exists: empty settings fall back to it.
    settings_store.BUNDLED_FGFS_EXE.parent.mkdir(parents=True)
    settings_store.BUNDLED_FGFS_EXE.write_bytes(b"")
    settings_store.BUNDLED_FG_ROOT.mkdir(parents=True)
    settings_store.BUNDLED_TERRASYNC_DIR.mkdir(parents=True)
    assert store.get_fgfs_exe_path() == str(settings_store.BUNDLED_FGFS_EXE), "bundled program used"
    assert store.get_fg_root_path() == str(settings_store.BUNDLED_FG_ROOT), "bundled FG_ROOT used"
    assert store.get_terrasync_dir_path() == str(settings_store.BUNDLED_TERRASYNC_DIR), "bundled TerraSync used"

    # 3. A saved path always wins over the bundled one.
    store.set_fgfs_exe_path("C:/elsewhere/fgfs.exe")
    store.set_fg_root_path("C:/elsewhere/fgdata")
    store.set_terrasync_dir_path("C:/elsewhere/TerraSync")
    assert store.get_fgfs_exe_path() == "C:/elsewhere/fgfs.exe", "saved program wins"
    assert store.get_fg_root_path() == "C:/elsewhere/fgdata", "saved FG_ROOT wins"
    assert store.get_terrasync_dir_path() == "C:/elsewhere/TerraSync", "saved TerraSync wins"

    # 4. Offline scenery: on when never set, then follows the saved choice.
    assert store.get_offline_scenery_enabled() is True, "offline scenery on by default"
    store.set_offline_scenery_enabled(False)
    assert store.get_offline_scenery_enabled() is False, "saved off is respected"
    store.set_offline_scenery_enabled(True)
    assert store.get_offline_scenery_enabled() is True, "saved on is respected"

print("INSTALLER_SETTINGS_OK")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python tests/check_installer_settings.py`
Expected: `AssertionError: bundled program used`

- [ ] **Step 3: Implement** — in `fgcore/settings_store.py`, directly after the `DEFAULT_AIRPORT_GUESS = "VABB"` line, add:

```python

# Where the FlightCore setup (installer/flightcore.iss) puts the FlightGear
# it bundles, relative to the project root (the folder holding main.py).
# The FlightGear path getters below fall back to these only when the user
# has not saved a path of their own, and only if the file or folder
# exists, so a development checkout without a bundled FlightGear behaves
# exactly as before.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUNDLED_FGFS_EXE = _PROJECT_ROOT / "FlightGear" / "bin" / "fgfs.exe"
BUNDLED_FG_ROOT = _PROJECT_ROOT / "FlightGear-data" / "fgdata_2024_1"
BUNDLED_TERRASYNC_DIR = _PROJECT_ROOT / "FlightGear-scenery" / "TerraSync"


def _bundled_or_empty(path: Path) -> str:
    """Returns the bundled FlightGear path as a string if it exists on
    disk, or "" (the getters' old "not set" value) if it does not."""
    return str(path) if path.exists() else ""
```

Then replace the three getters and the offline-scenery getter:

```python
    def get_fgfs_exe_path(self) -> str:
        """The fgfs.exe the launcher starts: the saved path, or the
        bundled FlightGear's program when nothing is saved."""
        return self._get(_FGFS_EXE_PATH_KEY) or _bundled_or_empty(BUNDLED_FGFS_EXE)
```

```python
    def get_fg_root_path(self) -> str:
        """FlightGear's data folder (FG_ROOT): the saved path, or the
        bundled data folder when nothing is saved."""
        return self._get(_FG_ROOT_PATH_KEY) or _bundled_or_empty(BUNDLED_FG_ROOT)
```

```python
    def get_terrasync_dir_path(self) -> str:
        """The scenery folder FlightGear reads: the saved path, or the
        bundled TerraSync folder when nothing is saved."""
        return self._get(_TERRASYNC_DIR_PATH_KEY) or _bundled_or_empty(BUNDLED_TERRASYNC_DIR)
```

```python
    def get_offline_scenery_enabled(self) -> bool:
        """Whether FlightCore's launcher starts FlightGear with TerraSync
        off and only the scenery already on disk (see build_launch_args'
        offline_scenery). On unless the user saved "off": FlightCore is
        for offline use, where TerraSync can only fail."""
        return self._get(_OFFLINE_SCENERY_KEY) != "0"
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python tests/check_installer_settings.py`
Expected last line: `INSTALLER_SETTINGS_OK`

Also run `python tests/check_property_pages.py` (expected `PROPERTY_PAGES_OK`), and copy in, run and delete `$SCRATCH/verify_terrain_ui_b4.py` and `$SCRATCH/verify_workspace_smoke_t16.py` (expected `ALL_CHECKS_PASSED` each), where in bash `SCRATCH="/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad"`. Never commit a scratch script.

- [ ] **Step 5: Commit**

```bash
git add fgcore/settings_store.py tests/check_installer_settings.py
git commit -m "feat(settings): fall back to the bundled FlightGear; offline scenery on by default"
```

---

### Task 2: Source list, hash checking and the plain-text lists

Spec §5 and §8.

**Files:**
- Create: `installer/sources.py`, `installer/sources.json`, `installer/requirements-runtime.txt`, `installer/requirements-extras.txt`, `installer/cpp-packages.txt`, `installer/vcpkg-ports.txt`, `installer/local_paths.example.json`, `tests/check_installer_sources.py`
- Modify: `.gitignore` (append)

**Interfaces:**
- Produces (module `installer/sources.py`, imported by Task 4's `build.py` as `import sources` with `installer/` on `sys.path`):
  - `INSTALLER_DIR: Path`, `SOURCES_JSON: Path`, `CACHE_DIR: Path` (= `installer/cache`), `DOWNLOADS_DIR: Path` (= `installer/cache/downloads`)
  - `class SourceError(Exception)`
  - `sha256_of(path: Path) -> str` (lower-case hex)
  - `load(path: Path = SOURCES_JSON) -> dict`; `save(data: dict, path: Path = SOURCES_JSON) -> None`
  - `download(url: str, dest: Path) -> None`
  - `entry(data: dict, entry_id: str) -> dict` (raises `SourceError` if unknown)
  - `fetch_entry(entry: dict, downloads_dir: Path = DOWNLOADS_DIR) -> bool` (True if a hash was recorded)
  - `verify_file(path: Path, expected: str, label: str) -> None`
  - `verify_group(group: dict[str, str], folder: Path, label: str) -> None`
  - `record_group(folder: Path, names: list[str]) -> dict[str, str]`
  - `read_list(path: Path) -> list[str]` (non-blank lines, `#` comments removed)
- `sources.json` shape: `{"files": [{"id", "component", "url", "file", "sha256"}], "wheels": {name: sha256}, "msys2_packages": {name: sha256}}`; `component` is `"tool"`, `"flightcore"`, `"cppdevkit"` or `"msvc"`.

- [ ] **Step 1: Write the failing test** — create `tests/check_installer_sources.py`:

```python
"""In-repo test for installer/sources.py (sub-project E0, spec sections 5
and 8): downloading a listed file records its SHA-256 the first time,
never downloads a cached file again, and refuses a file whose content
no longer matches the recorded hash. Downloads come from a small HTTP
server on 127.0.0.1 started by this test, so it needs no internet.
Prints INSTALLER_SOURCES_OK when every check passes.

Run from the repo root:  python tests/check_installer_sources.py
"""

import functools
import hashlib
import http.server
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))

import sources  # noqa: E402


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Serves files from one folder without printing a log line per request."""

    def log_message(self, format, *args):
        pass


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_name:
    tmp = Path(tmp_name)
    served = tmp / "served"
    served.mkdir()
    payload = b"FlightCore offline installer test payload\n" * 1000
    (served / "tool.bin").write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()

    handler = functools.partial(_QuietHandler, directory=str(served))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/tool.bin"
    downloads = tmp / "downloads"

    # 1. A new entry (empty hash) downloads and records the hash.
    item = {"id": "tool", "component": "tool", "url": url, "file": "tool.bin", "sha256": ""}
    assert sources.fetch_entry(item, downloads) is True, "hash recorded on first download"
    assert item["sha256"] == expected, "recorded hash is the file's SHA-256"
    assert (downloads / "tool.bin").read_bytes() == payload, "file cached"
    assert not (downloads / "tool.bin.part").exists(), "no .part file left behind"

    # 2. A cached file is not downloaded again: the server copy can vanish.
    (served / "tool.bin").unlink()
    assert sources.fetch_entry(item, downloads) is False, "nothing new to record"

    # 3. A cached file whose content changed is refused.
    (downloads / "tool.bin").write_bytes(payload + b"tampered")
    try:
        sources.fetch_entry(item, downloads)
        raise AssertionError("a tampered cached file must be refused")
    except sources.SourceError as exc:
        assert "tool.bin" in str(exc) and expected in str(exc), "message names the file and the expected hash"

    # 4. verify_group: every listed file must exist with its hash.
    group_dir = tmp / "group"
    group_dir.mkdir()
    (group_dir / "a.whl").write_bytes(b"a")
    recorded = sources.record_group(group_dir, ["a.whl"])
    assert recorded == {"a.whl": hashlib.sha256(b"a").hexdigest()}, "record_group hashes the named files"
    sources.verify_group(recorded, group_dir, "wheel")
    try:
        sources.verify_group({"missing.whl": "00"}, group_dir, "wheel")
        raise AssertionError("a missing file must be refused")
    except sources.SourceError as exc:
        assert "missing.whl" in str(exc) and "gather" in str(exc), "message says to run the gather stage"

    # 5. read_list drops blank lines and comments.
    listing = tmp / "list.txt"
    listing.write_text("# comment\n\ngcc\n  cmake   # build tool\n", encoding="utf-8")
    assert sources.read_list(listing) == ["gcc", "cmake"], "read_list strips comments and blanks"

    # 6. The committed sources.json is well formed.
    data = sources.load()
    ids = [e["id"] for e in data["files"]]
    assert len(ids) == len(set(ids)), "ids are unique"
    for e in data["files"]:
        assert e["component"] in ("tool", "flightcore", "cppdevkit", "msvc"), e
        assert e["url"].startswith("https://") and e["file"], e
    assert sources.entry(data, "vlc")["sha256"] == "fcf30850371ad10c9373cc4f0f4501e7dee49e3e9ae9f20c72fb2661a1ca6323", "VLC hash pinned"
    server.shutdown()

print("INSTALLER_SOURCES_OK")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python tests/check_installer_sources.py`
Expected: `ModuleNotFoundError: No module named 'sources'`

- [ ] **Step 3: Create `installer/sources.py`**

```python
"""Downloads, records and checks the files FlightCore's setups are built
from (sub-project E0, spec sections 5 and 8).

installer/sources.json lists every file fetched from the internet by id:
its official URL, the name it is cached under in installer/cache/downloads/,
and its SHA-256. An entry may start with an empty "sha256"; the first
download records the hash (taken from the official source), and every
later run checks the cached file against it, so a corrupted or swapped
file stops the build instead of reaching a setup. Groups of files that
are fetched by another tool (the Python wheels by pip, the MSYS2 packages
by pacman) are recorded the same way, as {file name: sha256} maps.

download() is the only function in the installer project that uses the
network, and only build.py's gather stage calls it.
"""

import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

INSTALLER_DIR = Path(__file__).resolve().parent
SOURCES_JSON = INSTALLER_DIR / "sources.json"
CACHE_DIR = INSTALLER_DIR / "cache"
DOWNLOADS_DIR = CACHE_DIR / "downloads"


class SourceError(Exception):
    """A file is missing from the cache, or its content does not match the
    SHA-256 recorded in sources.json."""


def sha256_of(path: Path) -> str:
    """Returns the SHA-256 of a file as lower-case hex, reading it in 1 MiB
    blocks so multi-gigabyte files never sit in memory whole."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load(path: Path = SOURCES_JSON) -> dict:
    """Reads sources.json."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(data: dict, path: Path = SOURCES_JSON) -> None:
    """Writes sources.json back with two-space indentation and a final
    newline, keeping the entries in their existing order so a recorded
    hash shows up as a one-line change in git."""
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def entry(data: dict, entry_id: str) -> dict:
    """Returns the sources.json file entry with this id."""
    for item in data["files"]:
        if item["id"] == entry_id:
            return item
    raise SourceError(f"sources.json has no entry with id '{entry_id}'")


def download(url: str, dest: Path) -> None:
    """Fetches url into dest. The bytes go to dest + ".part" first and are
    renamed only when the whole file has arrived, so an interrupted
    download never leaves a file that looks complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "FlightCore-installer-build"})
    with urllib.request.urlopen(request, timeout=300) as response, open(part, "wb") as out:
        shutil.copyfileobj(response, out, 1 << 20)
    part.replace(dest)


def verify_file(path: Path, expected: str, label: str) -> None:
    """Raises SourceError unless path exists and its SHA-256 equals expected.
    The message names the file and, on a mismatch, both hashes."""
    if not expected:
        raise SourceError(f"{label}: no SHA-256 recorded for {Path(path).name}; run the gather stage")
    if not Path(path).is_file():
        raise SourceError(f"{label}: {path} is missing; run the gather stage")
    actual = sha256_of(path)
    if actual != expected:
        raise SourceError(f"{label}: {Path(path).name} has SHA-256 {actual}, sources.json expects {expected}")


def fetch_entry(item: dict, downloads_dir: Path = DOWNLOADS_DIR) -> bool:
    """Downloads one sources.json file entry unless it is already cached.
    An entry with no hash gets the downloaded file's hash recorded (and
    True is returned so the caller saves sources.json); an entry with a
    hash has the cached file checked against it."""
    dest = Path(downloads_dir) / item["file"]
    if not dest.is_file():
        print(f"  downloading {item['url']}")
        download(item["url"], dest)
    if not item.get("sha256"):
        item["sha256"] = sha256_of(dest)
        print(f"  recorded SHA-256 of {item['file']}: {item['sha256']}")
        return True
    verify_file(dest, item["sha256"], item["id"])
    return False


def verify_group(group: dict, folder: Path, label: str) -> None:
    """Checks every {file name: sha256} pair of a group (the wheels, the
    MSYS2 packages) against the files in folder."""
    for name, expected in group.items():
        verify_file(Path(folder) / name, expected, label)


def record_group(folder: Path, names: list) -> dict:
    """Returns {file name: sha256} for the named files in folder, in name
    order, ready to store in sources.json."""
    return {name: sha256_of(Path(folder) / name) for name in sorted(names)}


def read_list(path: Path) -> list:
    """Reads one of the plain-text package lists: one item per line,
    everything after a "#" ignored, blank lines skipped."""
    items = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            items.append(text)
    return items
```

- [ ] **Step 4: Create the data files**

`installer/sources.json` (the three GitHub hashes are GitHub's published digests; VLC's is ruling 9; the rest are recorded by the first gather):

```json
{
  "files": [
    {
      "id": "innosetup",
      "component": "tool",
      "url": "https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe",
      "file": "innosetup-7.1.1-x64.exe",
      "sha256": "8a5a6711c3766a6e5fb74f280ba0e3551e719ce94538d901fdbd1f8f9920b3f0"
    },
    {
      "id": "python",
      "component": "flightcore",
      "url": "https://api.nuget.org/v3-flatcontainer/python/3.14.11/python.3.14.11.nupkg",
      "file": "python.3.14.11.nupkg",
      "sha256": ""
    },
    {
      "id": "vlc",
      "component": "flightcore",
      "url": "https://ftp.halifax.rwth-aachen.de/videolan/vlc/3.0.24/win64/vlc-3.0.24-win64.zip",
      "file": "vlc-3.0.24-win64.zip",
      "sha256": "fcf30850371ad10c9373cc4f0f4501e7dee49e3e9ae9f20c72fb2661a1ca6323"
    },
    {
      "id": "msys2-base",
      "component": "cppdevkit",
      "url": "https://github.com/msys2/msys2-installer/releases/download/2026-11-20/msys2-base-x86_64-20261120.sfx.exe",
      "file": "msys2-base-x86_64-20261120.sfx.exe",
      "sha256": "4f6dadfdb2c9be5fc1938e30b635cb72bb4344c35e8b6fd225bc3250fcab5897"
    },
    {
      "id": "git",
      "component": "cppdevkit",
      "url": "https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/Git-2.56.1.2-64-bit.exe",
      "file": "Git-2.56.1.2-64-bit.exe",
      "sha256": "4666c08263a3d9e2b2631cc27a4b4b4fac67ce9815470b8fe10219dc09bd8b1f"
    },
    {
      "id": "vs_buildtools",
      "component": "msvc",
      "url": "https://aka.ms/vs/17/release/vs_BuildTools.exe",
      "file": "vs_BuildTools.exe",
      "sha256": ""
    }
  ],
  "wheels": {},
  "msys2_packages": {}
}
```

`installer/requirements-runtime.txt`:

```text
# Python libraries FlightCore itself imports (checked 2026-12-15 by listing
# every third-party import under fgcore/ and main.py). Exact versions, so
# every setup built from this list installs the same code. The FlightCore
# setup installs these offline from the wheels bundled with it.
PySide6==6.11.1
numpy==2.5.2
openpyxl==3.1.5
```

`installer/requirements-extras.txt`:

```text
# Extra Python libraries the FlightCore setup installs for the user's other
# work (requested 2026-12-15). FlightCore does not import them.
opencv-python==5.1.0.95
# python-vlc is the Python binding; the setup also installs the libVLC
# runtime it loads into <FlightCore>\runtime\vlc.
python-vlc==3.0.21203
```

`installer/cpp-packages.txt`:

```text
# MSYS2 packages the C++ DevKit setup installs (spec section 4.1). Each name
# gets the UCRT64 prefix "mingw-w64-ucrt-x86_64-" in build.py; every
# dependency is fetched too. All names checked against repo.msys2.org
# 2026-12-15.

# Compilers, debuggers and build tools
gcc
gdb
clang
clang-tools-extra   # clangd, clang-tidy, clang-format
lldb
cmake
ninja
make
pkgconf
ccache

# Libraries
boost
eigen3
fmt
spdlog
nlohmann-json
gtest
catch               # Catch2
sqlite3
zlib
openssl
protobuf
gdal
proj
geos
OpenSceneGraph
osgEarth
opencv
qt6-base
```

`installer/vcpkg-ports.txt`:

```text
# vcpkg ports built with MSVC and shipped, ready to use, in the optional
# CppDevKit-MSVC setup (spec section 4.2). Triplet x64-windows.
eigen3
fmt
spdlog
nlohmann-json
gtest
opencv
```

`installer/local_paths.example.json` (copy to `installer/local_paths.json`, which git ignores, and edit on another PC):

```json
{
  "dted_dir": "D:/Project jaitra/FlightGear Saves/Flight Core V2/terrain_data/dted",
  "flightgear_program_dir": "D:/Project jaitra/Flight gear/folder 1/FlightGear 2024.1",
  "flightgear_data_dir": "D:/Project jaitra/Flight gear/FlightGear-2024.1.3-data/fgdata_2024_1",
  "terrasync_dir": "D:/Project jaitra/Flight gear/TerraSync"
}
```

Append to `.gitignore`:

```text
# Sub-project E0 offline installers: downloads, staged payloads and the
# finished setups are build output (several GB); installer/local_paths.json
# holds this PC's folder paths (copy local_paths.example.json to make it).
installer/cache/
installer/dist/
installer/local_paths.json
```

Then create the working copy: `cp installer/local_paths.example.json installer/local_paths.json` (not committed).

- [ ] **Step 5: Run the test to verify it passes**

Run: `python tests/check_installer_sources.py`
Expected last line: `INSTALLER_SOURCES_OK`

- [ ] **Step 6: Commit**

```bash
git add installer/sources.py installer/sources.json installer/requirements-runtime.txt installer/requirements-extras.txt installer/cpp-packages.txt installer/vcpkg-ports.txt installer/local_paths.example.json tests/check_installer_sources.py .gitignore
git commit -m "feat(installer): source list with SHA-256 checking and the package lists"
```

---

### Task 3: Installation self-check

Spec §7.

**Files:**
- Create: `installer/selfcheck.py`, `tests/check_installer_selfcheck.py`

**Interfaces:**
- Consumes: Task 1's `AppSettingsStore` getters; `fgcore.los.dted.TerrainLibrary` (`.tiles`, `.skipped`, `.close()`).
- Produces: `selfcheck.main() -> int`; result tuples `(name: str, ok: bool, detail: str)`; functions `check_imports(names)`, `check_libvlc()`, `check_tile_folders(data_dir)`, `check_dted(folder)`, `check_flightgear(store)`, `check_writable(folder)`, `run_all(app_dir)`. Last printed line `SELFCHECK_OK` or `SELFCHECK_FAILED (<n> of <m> checks)`. Task 5 runs it in the installed copy.

- [ ] **Step 1: Write the failing test** — create `tests/check_installer_selfcheck.py`:

```python
"""In-repo test for installer/selfcheck.py (sub-project E0, spec section 7).
Each check is called directly with folders and settings this test builds,
so the result does not depend on what is installed on this PC. Prints
INSTALLER_SELFCHECK_OK when every check passes.

Run from the repo root:  python tests/check_installer_selfcheck.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "installer"))

import selfcheck  # noqa: E402
from fgcore.settings_store import AppSettingsStore  # noqa: E402


def _main_checkout_dted() -> Path:
    """terrain_data/dted is git-ignored, so a worktree has none; the main
    checkout (git's common directory's parent) holds the real tiles."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_name:
    tmp = Path(tmp_name)

    # 1. Imports: a standard module passes, a missing one fails with its error.
    results = selfcheck.check_imports(["json", "no_such_module_e0"])
    assert [ok for _, ok, _ in results] == [True, False], results
    assert "ModuleNotFoundError" in results[1][2], "the failure names the error"

    # 2. Writable folder: an existing temp folder passes, a missing one fails.
    assert selfcheck.check_writable(tmp)[0][1] is True, "temp folder is writable"
    assert selfcheck.check_writable(tmp / "missing")[0][1] is False, "missing folder is not"

    # 3. Map tiles: all three folders present and non-empty pass; an empty one fails.
    data_dir = tmp / "data"
    for name in selfcheck.TILE_FOLDERS:
        (data_dir / name / "4").mkdir(parents=True)
    assert all(ok for _, ok, _ in selfcheck.check_tile_folders(data_dir)), "three tile folders"
    (data_dir / "tile_cache_terrain" / "4").rmdir()
    assert [ok for _, ok, _ in selfcheck.check_tile_folders(data_dir)] == [True, True, False], "empty folder fails"

    # 4. DTED: an empty folder fails; the real Karnataka tiles pass.
    assert selfcheck.check_dted(tmp)[0][1] is False, "no tiles in an empty folder"
    real = _main_checkout_dted()
    assert real.is_dir(), f"expected the real DTED folder at {real}"
    name, ok, detail = selfcheck.check_dted(real)[0]
    assert ok and "tiles" in detail, detail

    # 5. FlightGear: saved paths that exist pass; an unset path fails with the hint.
    exe = tmp / "fg" / "fgfs.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    (tmp / "fgdata").mkdir()
    (tmp / "TerraSync").mkdir()
    store = AppSettingsStore(tmp / "settings.sqlite3")
    store.set_fgfs_exe_path(str(exe))
    store.set_fg_root_path(str(tmp / "fgdata"))
    store.set_terrasync_dir_path(str(tmp / "TerraSync"))
    assert all(ok for _, ok, _ in selfcheck.check_flightgear(store)), "saved paths exist"
    store.set_fg_root_path(str(tmp / "nowhere"))
    flags = [ok for _, ok, _ in selfcheck.check_flightgear(store)]
    assert flags == [True, False, True], flags

    # 6. The library list is exactly what the setup promises.
    assert selfcheck.LIBRARIES == ("PySide6", "numpy", "openpyxl", "cv2", "vlc"), "the promised libraries"

print("INSTALLER_SELFCHECK_OK")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python tests/check_installer_selfcheck.py`
Expected: `ModuleNotFoundError: No module named 'selfcheck'`

- [ ] **Step 3: Create `installer/selfcheck.py`**

```python
"""Checks that a FlightCore installation is complete and working
(sub-project E0, spec section 7).

Run it with FlightCore's own Python from the FlightCore folder:

    python\\python.exe installer\\selfcheck.py

The Start Menu's "Check FlightCore installation" does exactly that. It
prints one OK or FAIL line per check, then SELFCHECK_OK or
SELFCHECK_FAILED, and exits 0 only when every check passes. The only
thing it writes is one temporary file (created and deleted at once) to
test that the folder is writable; reading the settings creates the
database if FlightCore has never run, exactly as FlightCore would.
"""

import importlib
import sys
import tempfile
from pathlib import Path

# The FlightCore folder: this file lives in <FlightCore>\installer\.
APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

# Every third-party library the FlightCore setup promises: FlightCore's
# own (requirements-runtime.txt) and the extras (requirements-extras.txt),
# by the name each is imported under.
LIBRARIES = ("PySide6", "numpy", "openpyxl", "cv2", "vlc")

# The three map tile caches the 2D map reads, under fgcore/data.
TILE_FOLDERS = ("tile_cache", "tile_cache_standard", "tile_cache_terrain")


def check_imports(names) -> list:
    """Imports each library. OK with its version if it imports; FAIL with
    the error otherwise. Any exception counts as a failure, because a
    library whose DLL is missing raises OSError rather than ImportError."""
    results = []
    for name in names:
        label = f"Python library {name}"
        try:
            module = importlib.import_module(name)
        except Exception as exc:
            results.append((label, False, f"{type(exc).__name__}: {exc}"))
            continue
        results.append((label, True, f"version {getattr(module, '__version__', 'unknown')}"))
    return results


def check_libvlc() -> list:
    """Starts libVLC through python-vlc. The setup installs libVLC into
    runtime\\vlc and points PYTHON_VLC_LIB_PATH and PYTHON_VLC_MODULE_PATH
    at it; vlc.Instance() returns None when it cannot load the DLL or its
    plugins."""
    label = "libVLC runtime"
    try:
        import vlc

        instance = vlc.Instance("--quiet")
    except Exception as exc:
        return [(label, False, f"{type(exc).__name__}: {exc}")]
    if instance is None:
        return [(label, False, "vlc.Instance() returned None: libvlc.dll or its plugins folder was not found")]
    version = vlc.libvlc_get_version().decode(errors="replace")
    instance.release()
    return [(label, True, f"version {version}")]


def check_tile_folders(data_dir) -> list:
    """Each map tile cache folder must exist and hold at least one entry
    (its zoom-level folders)."""
    results = []
    for name in TILE_FOLDERS:
        folder = Path(data_dir) / name
        ok = folder.is_dir() and any(folder.iterdir())
        results.append((f"Map tiles {name}", ok, str(folder) if ok else f"{folder} is missing or empty"))
    return results


def check_dted(folder) -> list:
    """Opens the DTED folder with the same reader line of sight uses and
    reports how many tiles it can read; zero readable tiles is a failure."""
    label = "DTED terrain"
    try:
        from fgcore.los.dted import TerrainLibrary

        library = TerrainLibrary([folder])
    except Exception as exc:
        return [(label, False, f"{type(exc).__name__}: {exc}")]
    count, skipped = len(library.tiles), len(library.skipped)
    library.close()
    if count == 0:
        return [(label, False, f"no readable DTED tile under {folder}")]
    detail = f"{count} tiles in {folder}" + (f", {skipped} unreadable" if skipped else "")
    return [(label, True, detail)]


def check_flightgear(store) -> list:
    """FlightGear's program, data folder (FG_ROOT) and scenery folder as
    FlightCore's launcher will use them: the saved setting, or the bundled
    FlightGear when nothing is saved (AppSettingsStore's fallback)."""
    hint = "install the FlightGear component, or set the path in FlightCore's FlightGear launcher"
    checks = (
        ("FlightGear program", store.get_fgfs_exe_path(), Path.is_file),
        ("FlightGear data (FG_ROOT)", store.get_fg_root_path(), Path.is_dir),
        ("FlightGear scenery (TerraSync)", store.get_terrasync_dir_path(), Path.is_dir),
    )
    results = []
    for label, value, exists in checks:
        if not value:
            results.append((label, False, f"not set and not bundled: {hint}"))
        elif not exists(Path(value)):
            results.append((label, False, f"{value} does not exist: {hint}"))
        else:
            results.append((label, True, value))
    return results


def check_writable(folder) -> list:
    """Creates and deletes one temporary file in folder; FlightCore keeps
    its database there, so the folder must be writable."""
    label = "Install folder writable"
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix="selfcheck-"):
            pass
    except OSError as exc:
        return [(label, False, f"{folder}: {exc}")]
    return [(label, True, str(folder))]


def run_all(app_dir=APP_DIR) -> list:
    """Runs every check against a FlightCore folder and returns the results
    in the order they are printed."""
    app_dir = Path(app_dir)
    results = check_imports(LIBRARIES) + check_libvlc()
    results += check_tile_folders(app_dir / "fgcore" / "data")
    results += check_dted(app_dir / "terrain_data" / "dted")
    try:
        from fgcore.settings_store import AppSettingsStore

        results += check_flightgear(AppSettingsStore(app_dir / "flightgear_logs.sqlite3"))
    except Exception as exc:
        results.append(("FlightGear settings", False, f"{type(exc).__name__}: {exc}"))
    results += check_writable(app_dir)
    return results


def main() -> int:
    """Prints every result as an aligned OK/FAIL line, then the verdict,
    and returns the process exit code (0 only if everything passed)."""
    results = run_all()
    width = max(len(label) for label, _, _ in results)
    for label, ok, detail in results:
        print(f"{'OK  ' if ok else 'FAIL'}  {label:<{width}}  {detail}")
    failed = sum(1 for _, ok, _ in results if not ok)
    print("SELFCHECK_OK" if failed == 0 else f"SELFCHECK_FAILED ({failed} of {len(results)} checks)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python tests/check_installer_selfcheck.py`
Expected last line: `INSTALLER_SELFCHECK_OK`

Also run `python installer/selfcheck.py` in the worktree once and note the output in the report: on this development PC `cv2`, `vlc` and libVLC are expected to FAIL (not installed in this PC's Python) and DTED to FAIL (no `terrain_data` in a worktree); the rest should be OK. Nothing to fix for those.

- [ ] **Step 5: Commit**

```bash
git add installer/selfcheck.py tests/check_installer_selfcheck.py
git commit -m "feat(installer): installation self-check"
```

---

### Task 4: The build tool, FlightCore gather and stage

Spec §3 and §5; rulings 2, 9, 10, 11.

**Files:**
- Create: `installer/build.py`, `installer/build_installers.ps1`
- Modify: `installer/sources.json` (hashes and wheels recorded by the real gather run)

**Interfaces:**
- Consumes: Task 2's `sources` module; `installer/local_paths.json`.
- Produces (used by Tasks 5–7): `build.py` constants `REPO_ROOT`, `STAGE_DIR` (= `installer/cache/stage`), `DIST_DIR` (= `installer/dist`), `WHEELS_DIR` (= `installer/cache/wheels`), `TOOLS_DIR` (= `installer/cache/tools`); functions `run(cmd, **kwargs)`, `load_local_paths() -> dict`, `find_iscc() -> Path | None`, `app_version() -> str`, `remove_tree(path)`; stage output `installer/cache/stage/flightcore/{app,python,vlc}`; CLI `python installer/build.py [--stage gather|stage|compile|all] [--only flightcore|cppdevkit] [--with-msvc]` (in this task `--only` accepts `flightcore` and the default runs FlightCore only; Task 6 adds `cppdevkit`).

- [ ] **Step 1: Create `installer/build.py`**

```python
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
            if member.name.startswith(EXCLUDED_PREFIXES):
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
```

- [ ] **Step 2: Create `installer/build_installers.ps1`**

```powershell
# Builds FlightCore's offline setups (sub-project E0). A thin wrapper: all
# the logic lives in installer\build.py, run with this PC's Python, which
# takes the same choices. Examples, from the repo root:
#   .\installer\build_installers.ps1
#   .\installer\build_installers.ps1 -Stage gather -Only flightcore
#   .\installer\build_installers.ps1 -WithMsvc
param(
    [ValidateSet("all", "gather", "stage", "compile")][string]$Stage = "all",
    [ValidateSet("", "flightcore", "cppdevkit")][string]$Only = "",
    [switch]$WithMsvc
)
$arguments = @("$PSScriptRoot\build.py", "--stage", $Stage)
if ($Only) { $arguments += @("--only", $Only) }
if ($WithMsvc) { $arguments += "--with-msvc" }
& python @arguments
exit $LASTEXITCODE
```

- [ ] **Step 3: Run the real gather** (network, this PC only; several hundred MB)

Run (background, timeout 600000 ms): `python installer/build.py --stage gather --only flightcore`
Expected: `BUILD_OK`; `installer/cache/downloads/` holds `innosetup-7.1.1-x64.exe`, `python.3.14.11.nupkg`, `vlc-3.0.24-win64.zip`; `installer/cache/wheels/` holds wheels for PySide6, PySide6_Essentials, PySide6_Addons, shiboken6, numpy, openpyxl, et_xmlfile, opencv_python, python_vlc; `ISCC.exe` exists in one of `ISCC_CANDIDATES`; `git diff installer/sources.json` shows only the `python` entry's hash filled in and the `wheels` map. Run it a second time: it must download nothing and still print `BUILD_OK`.

If `pip download` rejects `--abi cp314` for the abi3 PySide6/opencv wheels, add `"--abi", "abi3", "--abi", "none"` after it (pip accepts `--abi` more than once) and say so in the report.

- [ ] **Step 4: Run the stage step**

Run (background, timeout 600000 ms): `python installer/build.py --stage stage --only flightcore`
Expected: `BUILD_OK`, the size table printed (record it in the report), `installer/cache/stage/flightcore/app/main.py`, `.../python/python.exe`, `.../vlc/libvlc.dll` exist, and `installer/cache/stage/flightcore/app/graphify-out` does not.

Tamper check: append one byte to `installer/cache/downloads/vlc-3.0.24-win64.zip` copy (`cp` it aside first, append, run stage, restore the copy). Expected the stage run prints `BUILD FAILED: vlc: vlc-3.0.24-win64.zip has SHA-256 ... sources.json expects fcf30850...` and exits 1. Restore and re-run stage to `BUILD_OK`.

- [ ] **Step 5: Re-run the earlier tests**

Run: `python tests/check_installer_sources.py` (`INSTALLER_SOURCES_OK`), `python tests/check_installer_selfcheck.py` (`INSTALLER_SELFCHECK_OK`).

- [ ] **Step 6: Commit**

```bash
git add installer/build.py installer/build_installers.ps1 installer/sources.json
git commit -m "feat(installer): build tool with FlightCore gather and stage"
```

---

### Task 5: FlightCore setup script, compile and install test

Spec §3, §7, §8, §10; rulings 1, 8, 10.

**Files:**
- Create: `installer/common.iss`, `installer/flightcore.iss`

**Interfaces:**
- Consumes: Task 4's stage output and `compile_flightcore` defines (`AppVersion`, `OutputDir`, `AppDir`, `PythonDir`, `VlcDir`, `WheelsDir`, `DtedDir`, `FGProgramDir`, `FGDataDir`, `TerraSyncDir`); Task 3's `installer/selfcheck.py` (inside `AppDir`).
- Produces: `installer/dist/FlightCore-Setup/FlightCore-Setup.exe` (+ `.bin` parts); `common.iss` Pascal function `RunLogged(StepName, Exe, Params, LogFile, OkCodes: String): Boolean` reused by Tasks 6 and 7.

- [ ] **Step 1: Create `installer/common.iss`**

```pascal
; Shared Inno Setup code for FlightCore's setups (sub-project E0). Each
; setup script includes it with  #include "common.iss".

[Code]
// Runs one install step (a program and its parameters) through cmd.exe so
// everything it prints is appended to LogFile, and returns True when its
// exit code is one of OkCodes (a comma-separated list such as '0' or
// '0,3010'). The log gets a header naming the step and the command first.
// On failure the user is told which step failed and where the log is
// (silent installs skip the message box), and the setup can simply be run
// again to repair the installation.
function RunLogged(const StepName, Exe, Params, LogFile, OkCodes: String): Boolean;
var
  ResultCode: Integer;
  CmdLine: String;
begin
  SaveStringToFile(LogFile, #13#10 + '== ' + StepName + ' ==' + #13#10 +
    '"' + Exe + '" ' + Params + #13#10, True);
  CmdLine := '/c ""' + Exe + '" ' + Params + ' >> "' + LogFile + '" 2>&1"';
  Result := Exec(ExpandConstant('{cmd}'), CmdLine, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)
    and (Pos(',' + IntToStr(ResultCode) + ',', ',' + OkCodes + ',') > 0);
  if Result then
    SaveStringToFile(LogFile, '== ' + StepName + ': OK' + #13#10, True)
  else
  begin
    SaveStringToFile(LogFile, '== ' + StepName + ': FAILED, exit code ' + IntToStr(ResultCode) + #13#10, True);
    Log(StepName + ' failed with exit code ' + IntToStr(ResultCode));
    SuppressibleMsgBox(StepName + ' failed (exit code ' + IntToStr(ResultCode) + ').' + #13#10 +
      'Details are in ' + LogFile + '.' + #13#10 +
      'Run this setup again to repair the installation.', mbError, MB_OK, IDOK);
  end;
end;
```

- [ ] **Step 2: Create `installer/flightcore.iss`**

```pascal
; FlightCore offline setup (sub-project E0, spec section 3). Compile it with
; installer\build.py (compile stage), which passes every source folder as a
; /D define; running ISCC on this file by hand fails at the check below.
#ifndef AppDir
  #error AppDir is not defined: build this setup with installer\build.py
#endif

[Setup]
AppId={{8E3C7A52-4F1B-4C9A-9B1E-6A2D5C0F7E11}
AppName=FlightCore
AppVersion={#AppVersion}
AppPublisher=FlightCore
DefaultDirName={%USERPROFILE}\FlightCore
DisableProgramGroupPage=yes
; FlightCore installs for the current user only and needs no admin rights
; (FlightGear is copied, not installed: ruling 1).
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=FlightCore-Setup
; Map tiles, DTED and FlightGear data are mostly already compressed, so a
; fast setting keeps compile time reasonable for little size cost.
Compression=lzma2/fast
SolidCompression=no
; The payload is several GB: split it into setup.exe plus .bin parts.
DiskSpanning=yes
DiskSliceSize=max
ChangesEnvironment=yes
SetupLogging=yes
UninstallDisplayName=FlightCore
WizardStyle=modern

[Types]
Name: "full"; Description: "FlightCore with FlightGear"
Name: "compact"; Description: "FlightCore only (use a FlightGear installed elsewhere)"
Name: "custom"; Description: "Choose components"; Flags: iscustom

[Components]
Name: "core"; Description: "FlightCore, Python 3.14 and libraries (incl. OpenCV), VLC, map data, DTED"; Types: full compact custom; Flags: fixed
Name: "flightgear"; Description: "FlightGear 2024.1.3 with its data and offline scenery"; Types: full

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
; FlightCore itself: every file git tracks, staged by build.py.
Source: "{#AppDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
Source: "{#DtedDir}\*"; DestDir: "{app}\terrain_data\dted"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
; The private Python, the wheels it installs from, and libVLC.
Source: "{#PythonDir}\*"; DestDir: "{app}\python"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
Source: "{#WheelsDir}\*.whl"; DestDir: "{app}\wheels"; Flags: ignoreversion; Components: core
Source: "{#VlcDir}\*"; DestDir: "{app}\runtime\vlc"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
; FlightGear, copied from the installed folder (it carries its own
; Microsoft runtime), its data and the offline scenery.
Source: "{#FGProgramDir}\*"; DestDir: "{app}\FlightGear"; Excludes: "unins000.*"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: flightgear
Source: "{#FGDataDir}\*"; DestDir: "{app}\FlightGear-data\fgdata_2024_1"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: flightgear
Source: "{#TerraSyncDir}\*"; DestDir: "{app}\FlightGear-scenery\TerraSync"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: flightgear

[Registry]
; python-vlc finds libVLC through these two user environment variables.
Root: HKCU; Subkey: "Environment"; ValueType: string; ValueName: "PYTHON_VLC_LIB_PATH"; ValueData: "{app}\runtime\vlc\libvlc.dll"; Flags: uninsdeletevalue; Components: core
Root: HKCU; Subkey: "Environment"; ValueType: string; ValueName: "PYTHON_VLC_MODULE_PATH"; ValueData: "{app}\runtime\vlc\plugins"; Flags: uninsdeletevalue; Components: core

[Icons]
Name: "{autoprograms}\FlightCore\FlightCore"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"
Name: "{autoprograms}\FlightCore\FlightCore (console)"; Filename: "{app}\python\python.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"
Name: "{autoprograms}\FlightCore\Check FlightCore installation"; Filename: "{cmd}"; Parameters: "/k """"{app}\python\python.exe"" ""{app}\installer\selfcheck.py"""""; WorkingDir: "{app}"
Name: "{autoprograms}\FlightCore\FlightCore install guide"; Filename: "{app}\INSTALL.md"
Name: "{autodesktop}\FlightCore"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"; Tasks: desktopicon

[UninstallDelete]
; pip-installed libraries and the install log are not files the setup
; copied, so Inno would leave them; the database and the user's own
; scenarios are deliberately kept (ruling 8).
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{app}\install.log"

#include "common.iss"

[Code]
// After the files are copied: install pip (it ships inside Python, no
// download), then every library from the bundled wheels with --no-index,
// so pip never contacts the internet. Both steps log to {app}\install.log.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Python, Wheels, LogFile: String;
begin
  if CurStep <> ssPostInstall then
    Exit;
  Python := ExpandConstant('{app}\python\python.exe');
  Wheels := ExpandConstant('{app}\wheels');
  LogFile := ExpandConstant('{app}\install.log');
  if RunLogged('Set up pip', Python, '-m ensurepip --default-pip', LogFile, '0') then
    RunLogged('Install Python libraries', Python,
      '-m pip install --no-index --no-warn-script-location --find-links "' + Wheels + '"' +
      ' -r "' + ExpandConstant('{app}\installer\requirements-runtime.txt') + '"' +
      ' -r "' + ExpandConstant('{app}\installer\requirements-extras.txt') + '"', LogFile, '0');
end;
```

- [ ] **Step 3: Add the compile stage call** — nothing to change in `build.py` (Task 4 already wired `compile_flightcore`). Run (background, timeout 600000 ms; it may need more than one 600 s window, so run it with `run_in_background` and wait for the completion notice):

`python installer/build.py --stage compile --only flightcore`

Expected: `BUILD_OK`; `installer/dist/FlightCore-Setup/FlightCore-Setup.exe` exists (plus `FlightCore-Setup-*.bin` parts). Record the total size of `installer/dist/FlightCore-Setup/` and the compile time in the report. If ISCC reports a syntax error specific to Inno Setup 7, fix the script, say what changed in the report, and recompile.

- [ ] **Step 4: Silent install into a fresh folder (no admin needed)**

Run (background):

```bash
"installer/dist/FlightCore-Setup/FlightCore-Setup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="D:\FlightCoreInstallTest" /COMPONENTS="core,flightgear" /LOG="D:\FlightCoreInstallTest-setup.log"
```

Expected: exits 0; `D:\FlightCoreInstallTest\install.log` ends with `== Install Python libraries: OK`; `D:\FlightCoreInstallTest\FlightGear\bin\fgfs.exe`, `...\FlightGear-data\fgdata_2024_1`, `...\FlightGear-scenery\TerraSync`, `...\terrain_data\dted`, `...\runtime\vlc\libvlc.dll` exist.

- [ ] **Step 5: Check the installed copy**

The environment variables the setup wrote only reach newly started Explorer processes, so pass them explicitly:

```bash
cd /d/FlightCoreInstallTest
PYTHON_VLC_LIB_PATH='D:\FlightCoreInstallTest\runtime\vlc\libvlc.dll' PYTHON_VLC_MODULE_PATH='D:\FlightCoreInstallTest\runtime\vlc\plugins' ./python/python.exe installer/selfcheck.py
```
Expected: every line OK, last line `SELFCHECK_OK`. Also confirm `reg query HKCU\Environment /v PYTHON_VLC_LIB_PATH` shows the install path.

Then, still in `D:\FlightCoreInstallTest`, with the installed Python: `./python/python.exe tests/check_property_pages.py` (`PROPERTY_PAGES_OK`), `./python/python.exe tests/check_installer_settings.py` (`INSTALLER_SETTINGS_OK`); copy `$SCRATCH/verify_workspace_smoke_t16.py` in, run it with `./python/python.exe` (`ALL_CHECKS_PASSED`), delete it. Finally start the app offscreen for 20 s and confirm it is still running (no crash at start-up), then stop it by its own process id:

```bash
QT_QPA_PLATFORM=offscreen ./python/python.exe main.py > ../FlightCoreInstallTest-run.log 2>&1 &
pid=$!; sleep 20; kill -0 $pid && echo STILL_RUNNING; kill $pid
```
Expected: `STILL_RUNNING`, and the log holds no Python traceback.

- [ ] **Step 6: Uninstall test**

Run: `"D:\FlightCoreInstallTest\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART` (background, wait for it).
Expected: `D:\FlightCoreInstallTest\python`, `main.py`, `FlightGear` gone; `D:\FlightCoreInstallTest\flightgear_logs.sqlite3` still there (user data kept, ruling 8); `reg query HKCU\Environment /v PYTHON_VLC_LIB_PATH` reports the value is not found; the Start Menu `FlightCore` folder is gone. Then delete `D:\FlightCoreInstallTest`, `D:\FlightCoreInstallTest-setup.log` and `D:\FlightCoreInstallTest-run.log` yourself.

- [ ] **Step 7: Commit**

```bash
git add installer/common.iss installer/flightcore.iss
git commit -m "feat(installer): FlightCore offline setup, tested by install, self-check and uninstall"
```

---

### Task 6: C++ DevKit setup (MSYS2 / UCRT64)

Spec §4.1; rulings 4, 11.

**Files:**
- Create: `installer/devkit/devkit_check.sh`, `installer/devkit/devkit_check.cmd`, `installer/devkit/env.cmd`, `installer/devkit/devkit_notes.txt`, `installer/cppdevkit.iss`
- Modify: `installer/build.py` (new functions and wiring below), `installer/sources.json` (msys2 package hashes)

**Interfaces:**
- Consumes: Task 4's `build.py` helpers; Task 5's `common.iss` `RunLogged`.
- Produces: `build.py` constants `MSYS2_PKGS_DIR` (= `installer/cache/msys2-pkgs`), `MSYS2_PREFIX = "mingw-w64-ucrt-x86_64-"`; functions `msys_bash(root: Path, script: str, env: dict | None = None)`, `ensure_tool_msys2(data) -> Path`; stage output `installer/cache/stage/cppdevkit/msys64`; `installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe`; `--only cppdevkit`.

- [ ] **Step 1: Create the check and helper scripts**

`installer/devkit/devkit_check.sh`:

```bash
#!/usr/bin/env bash
# Checks the C++ DevKit by building and running small programs in a fresh
# temporary folder: hello world with g++ and clang++, a CMake + Ninja
# project, an OpenCV program that draws into an image in memory, and an
# osgEarth program that prints its version. Prints OK or FAIL per check
# and DEVKIT_OK last when all pass; the exit code is the number of failures.
# Run it through devkit_check.cmd (which starts the UCRT64 environment).
set -u
work=$(mktemp -d)
cd "$work" || exit 1
failures=0

# Runs one check: its command's output goes to <name>.log in the work folder.
check() {
    local name=$1
    shift
    if "$@" >"$work/${name// /_}.log" 2>&1; then
        echo "OK    $name"
    else
        echo "FAIL  $name (see $work/${name// /_}.log)"
        failures=$((failures + 1))
    fi
}

cat > hello.cpp <<'EOF'
// Prints one line; proves the compiler, its C++ library and the linker work.
#include <iostream>
int main() { std::cout << "hello from the C++ DevKit\n"; return 0; }
EOF
check "g++ hello" bash -c 'g++ -std=c++20 hello.cpp -o hello_gcc.exe && ./hello_gcc.exe'
check "clang++ hello" bash -c 'clang++ -std=c++20 hello.cpp -o hello_clang.exe && ./hello_clang.exe'

mkdir -p cmake_hello
cp hello.cpp cmake_hello/
cat > cmake_hello/CMakeLists.txt <<'EOF'
# The smallest CMake project: one executable from hello.cpp.
cmake_minimum_required(VERSION 3.20)
project(devkit_hello CXX)
add_executable(devkit_hello hello.cpp)
EOF
check "cmake + ninja" bash -c 'cmake -S cmake_hello -B cmake_build -G Ninja && cmake --build cmake_build && ./cmake_build/devkit_hello.exe'

cat > cv.cpp <<'EOF'
// Draws a filled white circle into a black image and checks pixels changed.
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <iostream>
int main() {
    cv::Mat image(64, 64, CV_8UC1, cv::Scalar(0));
    cv::circle(image, cv::Point(32, 32), 20, cv::Scalar(255), -1);
    int lit = cv::countNonZero(image);
    std::cout << "OpenCV " << CV_VERSION << ", lit pixels " << lit << "\n";
    return lit > 0 ? 0 : 1;
}
EOF
# OpenCV 5 installs pkg-config file opencv5; older builds use opencv4.
check "OpenCV" bash -c 'g++ -std=c++17 cv.cpp -o cv.exe $(pkg-config --cflags --libs opencv5 2>/dev/null || pkg-config --cflags --libs opencv4) && ./cv.exe'

cat > osgearth.cpp <<'EOF'
// Prints osgEarth's version; proves its headers and DLLs are installed.
#include <osgEarth/Version>
#include <iostream>
int main() { std::cout << "osgEarth " << osgEarthGetVersion() << "\n"; return 0; }
EOF
check "osgEarth" bash -c 'g++ -std=c++17 osgearth.cpp -o osgearth.exe -losgEarth -losg -lOpenThreads && ./osgearth.exe'

if [ "$failures" -eq 0 ]; then
    echo "DEVKIT_OK"
    rm -rf "$work"
else
    echo "DEVKIT_FAILED ($failures)"
fi
exit "$failures"
```

`installer/devkit/devkit_check.cmd`:

```bat
@echo off
rem Runs the C++ DevKit check (devkit_check.sh) in this MSYS2 folder's
rem UCRT64 environment. Pass --no-pause to skip the final "press a key"
rem (used by automated runs).
setlocal
set "MSYSTEM=UCRT64"
set "CHERE_INVOKING=1"
"%~dp0usr\bin\bash.exe" -lc "/devkit_check.sh"
set "RESULT=%ERRORLEVEL%"
if not "%~1"=="--no-pause" pause
exit /b %RESULT%
```

`installer/devkit/env.cmd`:

```bat
@echo off
rem Puts the C++ DevKit's UCRT64 compilers and tools (gcc, clang, cmake,
rem ninja, gdb) on PATH for this Windows console only. Use it as
rem   call C:\msys64\env.cmd
rem from cmd.exe; the "UCRT64 console" Start Menu entry does this for you.
set "PATH=%~dp0ucrt64\bin;%PATH%"
echo C++ DevKit (UCRT64) tools are on PATH for this console.
```

`installer/devkit/devkit_notes.txt` (shown before installing):

```text
C++ DevKit (offline)

This setup installs MSYS2 with its UCRT64 environment: the GCC and Clang
compilers, GDB and LLDB debuggers, CMake, Ninja, Make, pkg-config and
ccache, and these libraries: Boost, Eigen, fmt, spdlog, nlohmann-json,
GoogleTest, Catch2, SQLite, zlib, OpenSSL, Protobuf, GDAL, PROJ, GEOS,
OpenSceneGraph, osgEarth, OpenCV and Qt 6.

Everything installs from files inside this setup; no internet is needed.
Git for Windows is installed too if this PC has no git.

After installing, run "Check C++ DevKit" from the Start Menu: it builds and
runs small test programs and prints DEVKIT_OK when everything works.

MSYS2 and the packages are open-source software under their own licences
(mostly GPL with runtime exceptions, LGPL, MIT, BSD and Apache-2.0); the
programs you build with them are yours.
```

- [ ] **Step 2: Add the DevKit parts to `installer/build.py`**

After the `LOCAL_PATHS_JSON = ...` / `REQUIREMENTS = ...` lines add:

```python
MSYS2_PKGS_DIR = CACHE_DIR / "msys2-pkgs"
CPP_PACKAGES = INSTALLER_DIR / "cpp-packages.txt"
DEVKIT_DIR = INSTALLER_DIR / "devkit"
# Every name in cpp-packages.txt is a UCRT64 package: this prefix is added.
MSYS2_PREFIX = "mingw-w64-ucrt-x86_64-"
```

In the gather section, after `gather_wheels`, add:

```python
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
pacman --root "$root" --dbpath "$root/var/lib/pacman" -Sy --noconfirm
pacman --root "$root" --dbpath "$root/var/lib/pacman" -Sp --print-format '%f' $PACKAGES > "$(cygpath -u "$LIST_FILE")"
pacman --root "$root" --dbpath "$root/var/lib/pacman" -Sw --noconfirm --cachedir "$pkgdir" $PACKAGES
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
```

In `gather()`, after the `if "flightcore" in components:` block, add:

```python
    if "cppdevkit" in components:
        gather_msys2_packages(data)
```

In the stage section, before `def stage(`, add:

```python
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
    out = STAGE_DIR / "cppdevkit"
    remove_tree(out)
    out.mkdir(parents=True)
    print("[stage] MSYS2 base")
    run([DOWNLOADS_DIR / item["file"], "-y", f"-o{out}"])
    root = out / "msys64"
    msys_bash(root, "exit 0")
    list_file = out / "packages.txt"
    list_file.write_text("\n".join(str(MSYS2_PKGS_DIR / name) for name in data["msys2_packages"]) + "\n", encoding="utf-8")
    print(f"[stage] installing {len(data['msys2_packages'])} packages offline")
    script = r'''
set -euo pipefail
mapfile -t files < <(while IFS= read -r line; do cygpath -u "${line%$'\r'}"; done < "$(cygpath -u "$LIST_FILE")")
pacman -U --noconfirm --needed "${files[@]}"
'''
    msys_bash(root, script, {"LIST_FILE": str(list_file)})
    list_file.unlink()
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
```

In `stage()`, add after the flightcore block:

```python
    if "cppdevkit" in components:
        stage_cppdevkit(data)
```

In the compile section, before `def compile_setups(`, add:

```python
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
```

In `compile_setups()`, add after the flightcore line:

```python
    if "cppdevkit" in components:
        compile_cppdevkit(iscc, version)
```

In `main()`, change the `--only` choices and the default component set:

```python
    parser.add_argument("--only", choices=("flightcore", "cppdevkit"), default=None,
                        help="build one setup (default: every setup)")
```

```python
    components = {args.only} if args.only else {"flightcore", "cppdevkit"}
```

- [ ] **Step 3: Create `installer/cppdevkit.iss`**

```pascal
; C++ DevKit offline setup (sub-project E0, spec section 4.1): MSYS2 with
; its UCRT64 toolchain and libraries, pre-installed by build.py's stage step
; (ruling 4), plus Git for Windows when the PC has no git. Compile it with
; installer\build.py; running ISCC by hand fails at the check below.
#ifndef Msys64Dir
  #error Msys64Dir is not defined: build this setup with installer\build.py
#endif

[Setup]
AppId={{3B9F1C64-7D2E-4A8B-8C51-2E7F0D4A9B36}
AppName=C++ DevKit (MSYS2 UCRT64)
AppVersion={#AppVersion}
AppPublisher=FlightCore
; MSYS2's usual home. Any folder without spaces works.
DefaultDirName=C:\msys64
DisableProgramGroupPage=yes
; Ordinary users may create a folder at the root of C:, so no admin is
; needed; Git for Windows then installs for the current user too.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=CppDevKit-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=max
SetupLogging=yes
InfoBeforeFile=devkit\devkit_notes.txt
UninstallDisplayName=C++ DevKit (MSYS2 UCRT64)
WizardStyle=modern

[Components]
Name: "core"; Description: "MSYS2 UCRT64: GCC, Clang, GDB, LLDB, CMake, Ninja and the libraries"; Types: full compact custom; Flags: fixed
Name: "git"; Description: "Git for Windows (installed only if this PC has no git)"; Types: full compact custom

[Files]
Source: "{#Msys64Dir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
Source: "{#GitInstaller}"; DestDir: "{tmp}"; DestName: "git-setup.exe"; Flags: deleteafterinstall; Components: git; Check: NoGitOnPath
Source: "..\INSTALL.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist; Components: core

[Icons]
Name: "{autoprograms}\C++ DevKit\UCRT64 shell"; Filename: "{app}\ucrt64.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\C++ DevKit\UCRT64 console (Windows cmd)"; Filename: "{cmd}"; Parameters: "/k call ""{app}\env.cmd"""
Name: "{autoprograms}\C++ DevKit\Check C++ DevKit"; Filename: "{app}\devkit_check.cmd"; WorkingDir: "{app}"
Name: "{autoprograms}\C++ DevKit\Install guide"; Filename: "{app}\INSTALL.md"

[UninstallDelete]
; Files MSYS2 creates after installation (the keyring, packages installed
; later, temp files) are removed with it. The home folder is deliberately
; kept: it holds the user's own projects.
Type: filesandordirs; Name: "{app}\ucrt64"
Type: filesandordirs; Name: "{app}\usr"
Type: filesandordirs; Name: "{app}\etc"
Type: filesandordirs; Name: "{app}\var"
Type: filesandordirs; Name: "{app}\tmp"
Type: files; Name: "{app}\install.log"

#include "common.iss"

[Code]
// True when no git.exe is found on PATH, so Git for Windows is installed
// only on PCs that do not already have it.
function NoGitOnPath(): Boolean;
begin
  Result := FileSearch('git.exe', GetEnv('PATH')) = '';
end;

// After the files are copied: run MSYS2's first login once (it creates the
// home folder and a pacman keyring unique to this installation), then
// install Git for Windows for the current user if it was copied.
procedure CurStepChanged(CurStep: TSetupStep);
var
  LogFile: String;
begin
  if CurStep <> ssPostInstall then
    Exit;
  LogFile := ExpandConstant('{app}\install.log');
  RunLogged('First MSYS2 start', ExpandConstant('{app}\usr\bin\bash.exe'), '-lc "exit 0"', LogFile, '0');
  if FileExists(ExpandConstant('{tmp}\git-setup.exe')) then
    RunLogged('Install Git for Windows', ExpandConstant('{tmp}\git-setup.exe'),
      '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER', LogFile, '0');
end;
```

- [ ] **Step 4: Gather, stage and compile the DevKit**

Run (each in the background, waiting for its completion notice; the package download is about 2–4 GB):

```bash
python installer/build.py --stage gather --only cppdevkit
python installer/build.py --stage stage --only cppdevkit
python installer/build.py --stage compile --only cppdevkit
```

Expected: each prints `BUILD_OK`; the stage run prints `DEVKIT_OK` from the staged copy (all five checks OK) and the msys64 size; `installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe` exists. Record sizes and times in the report. If a package name in `cpp-packages.txt` is unknown to pacman, the gather fails naming it: fix the list (say what changed) and re-run. If the OpenCV or osgEarth check fails, read its log in the printed folder and fix the compile line in `devkit_check.sh` (e.g. the pkg-config name, an extra `-l` library), not the packages.

- [ ] **Step 5: Install into a fresh folder and check it**

Run (background): `"installer/dist/CppDevKit-Setup/CppDevKit-Setup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="D:\DevKitInstallTest\msys64" /LOG="D:\DevKitInstallTest-setup.log"`

Expected: exits 0; `D:\DevKitInstallTest\msys64\install.log` shows `== First MSYS2 start: OK` (Git is skipped on this PC because git is on PATH); `D:\DevKitInstallTest\msys64\etc\pacman.d\gnupg` exists again (created by the first start). Then run `"D:\DevKitInstallTest\msys64\devkit_check.cmd" --no-pause`; expected last line `DEVKIT_OK`.

Uninstall: `"D:\DevKitInstallTest\msys64\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`; expected `D:\DevKitInstallTest\msys64\ucrt64` and `\usr` gone and `\home` kept. Delete `D:\DevKitInstallTest` and the setup log yourself.

- [ ] **Step 6: Re-run the in-repo tests** — `python tests/check_installer_sources.py`, `python tests/check_installer_selfcheck.py`, `python tests/check_installer_settings.py`.

- [ ] **Step 7: Commit**

```bash
git add installer/build.py installer/cppdevkit.iss installer/devkit/devkit_check.sh installer/devkit/devkit_check.cmd installer/devkit/env.cmd installer/devkit/devkit_notes.txt installer/sources.json
git commit -m "feat(installer): offline C++ DevKit setup (MSYS2 UCRT64 with osgEarth, OpenCV, Qt 6)"
```

---

### Task 7: Optional Microsoft Build Tools setup

Spec §4.2; rulings 5, 6, 7.

**Files:**
- Create: `installer/msvc.iss`, `installer/devkit/devkit_check_msvc.cmd`, `installer/devkit/msvc_licence.txt`
- Modify: `installer/build.py`, `installer/sources.json` (vs_BuildTools hash)

**Interfaces:**
- Consumes: Tasks 4/6 `build.py` helpers, `common.iss`.
- Produces: `build.py` constants `VS_LAYOUT_DIR` (= `installer/cache/vs-layout`), `VCPKG_DIR` (= `installer/cache/vcpkg`), `VCPKG_EXPORT_DIR` (= `installer/cache/vcpkg-export`), `VS_WORKLOAD = "Microsoft.VisualStudio.Workload.VCTools"`, `VCPKG_TAG = "2026.10.16"`; functions `find_vs_install() -> Path | None`; `installer/dist/CppDevKit-MSVC-Setup/CppDevKit-MSVC-Setup.exe`.

- [ ] **Step 1: Create the MSVC check and licence text**

`installer/devkit/devkit_check_msvc.cmd`:

```bat
@echo off
rem Checks the Microsoft C++ Build Tools and the vcpkg libraries shipped
rem with them: builds hello world with cl.exe, then a program using fmt
rem from the vcpkg export, and runs both. Prints MSVC_DEVKIT_OK when both
rem work. Usage: devkit_check_msvc.cmd [vcpkg export folder] [--no-pause]
rem (the folder defaults to the "vcpkg" folder next to this script).
setlocal
set "EXPORT=%~1"
if "%EXPORT%"=="" set "EXPORT=%~dp0vcpkg"
if "%EXPORT%"=="--no-pause" set "EXPORT=%~dp0vcpkg"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -products * -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%i"
if not defined VS (echo FAIL  Microsoft C++ Build Tools not found & set "RESULT=1" & goto :end)
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul
set "WORK=%TEMP%\msvc_check_%RANDOM%"
mkdir "%WORK%" & cd /d "%WORK%"
> hello.cpp echo #include ^<iostream^>
>> hello.cpp echo int main() { std::cout ^<^< "hello from MSVC\n"; return 0; }
cl /nologo /EHsc /std:c++20 hello.cpp >hello.log 2>&1 && hello.exe || (echo FAIL  cl hello & set "RESULT=1" & goto :end)
echo OK    cl hello
> fmt_check.cpp echo #include ^<fmt/core.h^>
>> fmt_check.cpp echo int main() { fmt::print("fmt {} from vcpkg\n", FMT_VERSION); return 0; }
set "VCPKG_TREE=%EXPORT%\installed\x64-windows"
cl /nologo /EHsc /std:c++20 /I"%VCPKG_TREE%\include" fmt_check.cpp /link /LIBPATH:"%VCPKG_TREE%\lib" fmt.lib >fmt.log 2>&1 || (echo FAIL  vcpkg fmt build & set "RESULT=1" & goto :end)
set "PATH=%VCPKG_TREE%\bin;%PATH%"
fmt_check.exe || (echo FAIL  vcpkg fmt run & set "RESULT=1" & goto :end)
echo OK    vcpkg fmt
echo MSVC_DEVKIT_OK
set "RESULT=0"
:end
if not "%~2"=="--no-pause" if not "%~1"=="--no-pause" pause
exit /b %RESULT%
```

`installer/devkit/msvc_licence.txt`:

```text
Microsoft C++ Build Tools (offline)

This setup installs Microsoft's Visual Studio 2022 Build Tools (the MSVC
C++ compiler, the Windows SDK and CMake) from Microsoft's own offline
layout, and a ready-built set of vcpkg libraries for them (Eigen, fmt,
spdlog, nlohmann-json, GoogleTest, OpenCV) in the "vcpkg" folder. Use the
vcpkg libraries from CMake with
  -DCMAKE_TOOLCHAIN_FILE=<this folder>\vcpkg\scripts\buildsystems\vcpkg.cmake

Licence: the Build Tools are covered by Microsoft's Visual Studio licence
terms. They are free for individuals, open-source projects, classroom and
academic use, and small organisations; larger organisations need Visual
Studio licences for the people who use them. Only install this on a PC
whose use is covered.

Windows asks for administrator rights for this setup. No internet is
needed.
```

- [ ] **Step 2: Add the MSVC parts to `installer/build.py`**

After the `MSYS2_PREFIX` line add:

```python
VS_LAYOUT_DIR = CACHE_DIR / "vs-layout"
VCPKG_DIR = CACHE_DIR / "vcpkg"
VCPKG_EXPORT_DIR = CACHE_DIR / "vcpkg-export"
VCPKG_PORTS = INSTALLER_DIR / "vcpkg-ports.txt"
VCPKG_URL = "https://github.com/microsoft/vcpkg"
VCPKG_TAG = "2026.10.16"
VS_WORKLOAD = "Microsoft.VisualStudio.Workload.VCTools"
VSWHERE = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
```

In the gather section, after `gather_msys2_packages`, add:

```python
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
```

In `gather()`, inside the `if "cppdevkit" in components:` block, add after `gather_msys2_packages(data)`:

```python
        if with_msvc:
            gather_msvc(data)
```

In the stage section, before `def stage(`, add:

```python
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
    shutil.copy2(DEVKIT_DIR / "devkit_check_msvc.cmd", STAGE_DIR / "devkit_check_msvc.cmd")
```

In `stage()`, inside/after the cppdevkit block add:

```python
    if "cppdevkit" in components and with_msvc:
        stage_msvc(data)
```

In the compile section, before `def compile_setups(`, add:

```python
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
```

In `compile_setups()`, add:

```python
    if "cppdevkit" in components and with_msvc:
        compile_msvc(iscc, version)
```

- [ ] **Step 3: Create `installer/msvc.iss`**

```pascal
; Optional Microsoft C++ Build Tools offline setup (sub-project E0, spec
; section 4.2; a separate setup per ruling 5). Installs the Build Tools from
; Microsoft's offline layout with --noweb, and the ready-built vcpkg
; libraries. Compile it with installer\build.py --with-msvc.
#ifndef LayoutDir
  #error LayoutDir is not defined: build this setup with installer\build.py --with-msvc
#endif

[Setup]
AppId={{C5A1E0B7-2F49-4D63-9E18-7B3D6F2A0C95}
AppName=C++ DevKit - Microsoft Build Tools
AppVersion={#AppVersion}
AppPublisher=FlightCore
DefaultDirName={autopf}\CppDevKit-MSVC
DisableProgramGroupPage=yes
; Microsoft's installer needs administrator rights.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=CppDevKit-MSVC-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=max
SetupLogging=yes
InfoBeforeFile=devkit\msvc_licence.txt
UninstallDisplayName=C++ DevKit - Microsoft Build Tools (vcpkg libraries)
WizardStyle=modern

[Files]
; Microsoft's layout goes to the temporary folder and is deleted after use.
Source: "{#LayoutDir}\*"; DestDir: "{tmp}\vs-layout"; Flags: recursesubdirs createallsubdirs ignoreversion deleteafterinstall
Source: "{#VcpkgExportDir}\*"; DestDir: "{app}\vcpkg"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "devkit\devkit_check_msvc.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\INSTALL.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\C++ DevKit\Check Microsoft Build Tools"; Filename: "{app}\devkit_check_msvc.cmd"; WorkingDir: "{app}"

#include "common.iss"

[Code]
// After the files are copied: run Microsoft's installer from the layout,
// offline (--noweb). Exit code 3010 means "installed, restart needed".
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    Exit;
  RunLogged('Install Microsoft C++ Build Tools', ExpandConstant('{tmp}\vs-layout\vs_BuildTools.exe'),
    '--noweb --passive --wait --norestart --add {#Workload} --includeRecommended',
    ExpandConstant('{app}\install.log'), '0,3010');
end;
```

- [ ] **Step 4: Gather (the user installs MSVC once)**

Run (background, waiting for completion; the layout is several GB): `python installer/build.py --stage gather --only cppdevkit --with-msvc`

Expected the first time on this PC: the layout is built, then `BUILD FAILED: Microsoft C++ Build Tools are not installed on this PC yet ...` with the install command. **Stop and ask the user** to run that exact command in a terminal and click "Yes" on the Windows admin prompt (installing Microsoft's Build Tools on this PC, offline, from the layout; this also proves the layout installs with `--noweb`). Do not click anything yourself. When the user says it finished, re-run the same gather command; expected `BUILD_OK` after vcpkg builds the ports (OpenCV with MSVC takes tens of minutes) and `installer/cache/vcpkg-export/scripts/buildsystems/vcpkg.cmake` exists.

- [ ] **Step 5: Stage, compile and check**

```bash
python installer/build.py --stage stage --only cppdevkit --with-msvc
python installer/build.py --stage compile --only cppdevkit --with-msvc
installer/cache/stage/devkit_check_msvc.cmd installer/cache/vcpkg-export --no-pause
```

Expected: `BUILD_OK` twice (the stage run also re-runs the DevKit check, `DEVKIT_OK`); `installer/dist/CppDevKit-MSVC-Setup/CppDevKit-MSVC-Setup.exe` exists; the check prints `OK    cl hello`, `OK    vcpkg fmt`, `MSVC_DEVKIT_OK`. The MSVC setup itself is not installed again on this PC (it would only re-run the same Microsoft installer already proven in Step 4, behind another admin prompt); say so in the report.

- [ ] **Step 6: Commit**

```bash
git add installer/build.py installer/msvc.iss installer/devkit/devkit_check_msvc.cmd installer/devkit/msvc_licence.txt installer/sources.json
git commit -m "feat(installer): optional offline Microsoft Build Tools setup with vcpkg libraries"
```

---

### Task 8: Install guide, docs and the full rebuild

Spec §9 and §10.

**Files:**
- Create: `INSTALL.md`
- Modify: `README.md` (install section), `progress/HOW_TO_USE.md` (FlightGear launcher paths and offline scenery default), `progress/PROGRESS_LOG.md` (new top entry)

**Interfaces:**
- Consumes: everything above; the sizes and times recorded in the Task 4–7 reports.

- [ ] **Step 1: Write `INSTALL.md`** at the repo root with exactly these sections, filled with the real numbers from the Task 4–7 reports:

```markdown
# Installing FlightCore offline

FlightCore and its tools install on a Windows PC with **no internet**. Three setups are built on a development PC (see "Rebuilding the setups"); copy each setup's whole folder (setup.exe and its .bin parts) to the new PC, e.g. on a USB drive.

| Setup | Folder in installer\dist | Size | Admin rights | What it installs |
|---|---|---|---|---|
| FlightCore | FlightCore-Setup | <size from Task 5> | no | FlightCore, a private Python 3.14 with PySide6, numpy, openpyxl, OpenCV and python-vlc, the VLC runtime, map data, Karnataka DTED, and (component "FlightGear", ticked by default) FlightGear 2024.1.3 with its data and offline scenery |
| C++ DevKit | CppDevKit-Setup | <size from Task 6> | no | MSYS2 UCRT64: GCC, Clang, GDB, LLDB, CMake, Ninja, Make, pkg-config, ccache; Boost, Eigen, fmt, spdlog, nlohmann-json, GoogleTest, Catch2, SQLite, zlib, OpenSSL, Protobuf, GDAL, PROJ, GEOS, OpenSceneGraph, osgEarth, OpenCV, Qt 6; Git for Windows if the PC has no git |
| Microsoft Build Tools (optional) | CppDevKit-MSVC-Setup | <size from Task 7> | yes | Visual Studio 2022 Build Tools (MSVC, Windows SDK, CMake) and ready-built vcpkg libraries (Eigen, fmt, spdlog, nlohmann-json, GoogleTest, OpenCV). Microsoft licence: free for individuals, open source and small organisations; larger organisations need Visual Studio licences. |

## System requirements
Windows 10 or 11, 64-bit; free disk space: FlightCore <n> GB with FlightGear (<n> GB without), C++ DevKit <n> GB, Build Tools <n> GB.

## Installing FlightCore
1. Run FlightCore-Setup.exe from its folder.
2. Choose the folder (default C:\Users\<you>\FlightCore) and the type: "FlightCore with FlightGear" or "FlightCore only".
3. When it finishes, open Start > FlightCore > "Check FlightCore installation". Every line should say OK and the last line SELFCHECK_OK.
4. Start FlightCore from Start > FlightCore > FlightCore. With the FlightGear component installed, the FlightGear launcher's paths are already filled in, and offline scenery is on.

Your other Python work can use FlightCore's Python: `<FlightCore>\python\python.exe` has OpenCV (`import cv2`) and VLC (`import vlc`).

## Installing the C++ DevKit
1. Run CppDevKit-Setup.exe; keep the folder C:\msys64 (any folder without spaces works).
2. Open Start > C++ DevKit > "Check C++ DevKit": it builds and runs small programs and ends with DEVKIT_OK.
3. Work in Start > C++ DevKit > "UCRT64 shell" (bash), or in a Windows console with `call C:\msys64\env.cmd`.
4. CMake projects find the libraries automatically in the UCRT64 shell, e.g. `cmake -G Ninja -B build && cmake --build build`.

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
- **Microsoft Build Tools setup fails:** it needs admin rights and about <n> GB free on C:.

## Uninstalling
Use Windows Settings > Apps. FlightCore's uninstaller keeps your database (flightgear_logs.sqlite3) and the scenarios you saved; delete the folder yourself if you want them gone. The C++ DevKit uninstaller removes everything it installed and anything installed into MSYS2 later, but keeps the home folder (your own files); delete it yourself if you want it gone.

## Rebuilding the setups (development PC, with internet)
1. Copy installer\local_paths.example.json to installer\local_paths.json and set the four folders (DTED, installed FlightGear, FlightGear data, TerraSync).
2. From the repo root: `.\installer\build_installers.ps1` (add `-WithMsvc` for the Build Tools setup; `-Only flightcore` or `-Only cppdevkit` for one setup; `-Stage gather|stage|compile` for one stage).
3. The gather stage is the only step that uses the internet; it fetches only what is missing and records every file's SHA-256 in installer\sources.json. The stage step refuses any file whose hash changed.
4. The setups appear in installer\dist\.

### Adding a library later
- Python: add `name==version` to installer\requirements-extras.txt (or requirements-runtime.txt if FlightCore imports it), rebuild.
- C++ (MSYS2): add the package name without its "mingw-w64-ucrt-x86_64-" prefix to installer\cpp-packages.txt, rebuild.
- C++ (MSVC): add the vcpkg port to installer\vcpkg-ports.txt, rebuild with -WithMsvc.
Commit the changed list and installer\sources.json together.
```

Replace every `<size ...>` / `<n>` with the measured value; none may remain.

- [ ] **Step 2: Update `README.md`** — in its setup section (the `python -m venv .venv` / `pip install -r requirements.txt` steps), add one line before step 1: "For an offline PC, use the setups described in [INSTALL.md](INSTALL.md) instead of the steps below; these steps are for a development checkout." Update `requirements.txt`'s numpy/PySide6/openpyxl floors only if they now differ from `installer/requirements-runtime.txt`'s pins in a way that matters (they need not be equal; say what you decided).

- [ ] **Step 3: Update `progress/HOW_TO_USE.md`** — in the FlightGear launcher section, add: when no FlightGear path is saved, FlightCore uses the FlightGear installed with it (the FlightCore setup's FlightGear component); offline scenery is now on by default and stays as you set it. Find the section with `git grep -n "Offline" -- progress/HOW_TO_USE.md`.

- [ ] **Step 4: Full rebuild and re-check**

Run (background): `.\installer\build_installers.ps1 -WithMsvc` (PowerShell) or `python installer/build.py --with-msvc`.
Expected: `BUILD_OK`; nothing downloaded (everything cached); all three setups rebuilt. Then repeat Task 5 Steps 4–6 (FlightCore install, self-check, tests, uninstall) and Task 6 Step 5 (DevKit install and check) against the rebuilt setups; record the last lines.

- [ ] **Step 5: Write the PROGRESS_LOG entry** — new top entry `## 2026-12-15 (session 117) - Offline installers (sub-project E0 of E)` (use the next session number after the current top entry): what was built (three setups, sizes), the rulings 1–11 in one line each, the tests and their last lines, the install/uninstall results, and the open item: **the first install on a second, offline PC (INSTALL.md checklist) has not been done.**

- [ ] **Step 6: Commit**

```bash
git add INSTALL.md README.md progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "docs(installer): offline install guide, README pointer, user guide and progress log"
```

Then run `graphify update .` once; if it segfaults or changes nothing (a known problem here), say so and carry on. Never stage `graphify-out/`.
