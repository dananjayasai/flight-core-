"""Persists small user-editable app settings (currently just FlightGear's
$FG_HOME path, needed to install fgcore/protocol/flightcore_emitters.nas)
to the same SQLite database everything else already uses - same pattern as
MapBackgroundStore."""

import os
from pathlib import Path

from fgcore.flightlog import database

# FlightGear's own default $FG_HOME on Windows when nothing overrides it
# (confirmed by the existing fgfs.log path already referenced in
# progress/NOTES.md's session-3 root-cause writeup:
# %APPDATA%\flightgear.org\fgfs.log lives directly under $FG_HOME) - used
# only as a starting guess for the path field, always user-editable via
# Browse since installs vary machine to machine (that's the whole point
# of this settings store).
DEFAULT_FG_HOME_GUESS = str(Path(os.environ.get("APPDATA", "")) / "flightgear.org") if os.environ.get("APPDATA") else ""

_FG_HOME_KEY = "fg_home_path"


class AppSettingsStore:
    def __init__(self, db_path: str | Path):
        self._db_path = db_path

    def get_fg_home_path(self) -> str:
        conn = database.connect(self._db_path)
        try:
            value = database.get_setting(conn, _FG_HOME_KEY)
        finally:
            conn.close()
        return value if value else DEFAULT_FG_HOME_GUESS

    def set_fg_home_path(self, path: str) -> None:
        conn = database.connect(self._db_path)
        try:
            database.set_setting(conn, _FG_HOME_KEY, path)
        finally:
            conn.close()
