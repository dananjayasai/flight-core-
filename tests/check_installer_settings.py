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
