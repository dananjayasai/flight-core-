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
