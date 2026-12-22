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

    # 7. The 3D viewer: missing fails and names the file; a program that
    #    is not the viewer fails; the real built viewer (when this
    #    checkout has one) passes with its SELFTEST_OK line.
    name, ok, detail = selfcheck.check_viewer3d(tmp)[0]
    assert name == "3D viewer" and not ok and "fc3d.exe" in detail and "missing" in detail, detail
    name, ok, detail = selfcheck.check_terrain_import(tmp)[0]
    assert name == "Terrain import" and not ok and "missing" in detail, detail  # no viewer: fails and says so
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
        # The self-test loads tests/data/mask_fixture.fcmask, which the installer ships. Without it the
        # viewer must finish and report a failure, not crash (a crash exits with a huge code and no output).
        name, ok, detail = selfcheck.check_viewer3d(real_app)[0]
        assert not ok and "SELFTEST_FAILED" in detail, detail
        subprocess.run(["cmd", "/c", "mklink", "/J", str(real_app / "tests"), str(REPO / "tests")],
                       check=True, capture_output=True)
        name, ok, detail = selfcheck.check_viewer3d(real_app)[0]
        assert ok and "SELFTEST_OK" in detail, detail
        # 8. The terrain converter: inspect, convert and a 200-point grid job (qhull) through the same viewer.
        name, ok, detail = selfcheck.check_terrain_import(real_app)[0]
        assert name == "Terrain import" and ok, detail
        print("  check_terrain_import passed on the built viewer:", detail)
        for junction in ("terrain_data/dted", "fgcore", "viewer3d", "tests"):
            (real_app / junction).rmdir()  # removes the junction only, never its target
        print("  check_viewer3d passed on the built viewer:", detail)
    else:
        print("  viewer3d not built in this checkout: the real-viewer parts of checks 7 and 8 were skipped")

print("INSTALLER_SELFCHECK_OK")
