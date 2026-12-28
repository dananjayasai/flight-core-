"""Persists small user-editable app settings (FlightGear's $FG_HOME path,
needed to install fgcore/protocol/flightcore_emitters.nas; and the
fgfs.exe/FG_ROOT/TerraSync paths + default airport used by the in-GUI
FlightGear launcher, fgcore/launcher/flightgear_launcher.py) to the same
SQLite database everything else already uses - same pattern throughout,
one key/value pair per setting in the generic app_settings table."""

import base64
import json
import os
import tempfile
from pathlib import Path

from fgcore.flightlog import database
from fgcore.mapping.scenario_info import RECENT_SCENARIOS_MAX

# FlightGear's own default $FG_HOME on Windows when nothing overrides it
# (%APPDATA%\flightgear.org\fgfs.log lives directly under $FG_HOME) - used
# only as a starting guess for the path field, always user-editable via
# Browse since installs vary machine to machine (that's the whole point
# of this settings store).
DEFAULT_FG_HOME_GUESS = str(Path(os.environ.get("APPDATA", "")) / "flightgear.org") if os.environ.get("APPDATA") else ""

# scripts/Launch-FlightGear-India.ps1's own default - kept as this store's
# default too so the GUI launcher behaves the same way out of the box.
DEFAULT_AIRPORT_GUESS = "VABB"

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


def fg_home_problem(path: str) -> str | None:
    """Checks whether path looks like a real FlightGear home folder
    ($FG_HOME, where FlightGear writes fgfs.log and where the emitter
    control script is installed under Nasal/). Returns a one-sentence
    description of the problem for the startup warning, or None if it
    looks fine.

    A folder under the system temp directory always counts as a problem:
    that's what a value left behind by a test run looks like (the
    2026-12-06 incident), and FlightGear never uses one. Otherwise the
    folder needs either a Nasal folder (the emitter script was installed)
    or fgfs.log (FlightGear has run with this home at least once)."""
    if not path:
        return "No FlightGear home folder is set."
    folder = Path(path)
    if not folder.is_dir():
        return f"The FlightGear home folder {path} doesn't exist."
    try:
        temp_root = Path(tempfile.gettempdir()).resolve()
        if folder.resolve().is_relative_to(temp_root):
            return f"The FlightGear home folder {path} is inside the temporary-files folder."
    except OSError:
        pass
    if not (folder / "Nasal").is_dir() and not (folder / "fgfs.log").is_file():
        return f"{path} doesn't look like a FlightGear home folder (no Nasal folder and no fgfs.log)."
    return None

_FG_HOME_KEY = "fg_home_path"
_FGFS_EXE_PATH_KEY = "fgfs_exe_path"
_FG_ROOT_PATH_KEY = "fg_root_path"
_TERRASYNC_DIR_PATH_KEY = "terrasync_dir_path"
_DEFAULT_AIRPORT_KEY = "default_airport"
_AIRCRAFT_ID_KEY = "aircraft_id"
_CUSTOM_AIRCRAFT_DIR_KEY = "custom_aircraft_dir_path"
_EMITTER_MODEL_PATH_KEY = "emitter_model_path"
_EMITTER_CHASE_VIEW_ENABLED_KEY = "emitter_chase_view_enabled"
_EMITTER_FEED_ENABLED_KEY = "emitter_feed_enabled"
_AUTO_START_ENGINE_ENABLED_KEY = "auto_start_engine_enabled"
_OFFLINE_SCENERY_KEY = "offline_scenery_enabled"
_SUT_RCS_PRESET_ID_KEY = "sut_rcs_preset_id"
_SUT_EOIR_SIGNATURE_PRESET_ID_KEY = "sut_eoir_signature_preset_id"
_SUT_RCS_OVERRIDES_KEY = "sut_rcs_overrides"
_QUICK_FLY_START_KEY = "quick_fly_start"
_PDW_STREAM_KEY = "pdw_stream"
_RF_STUDIO_FOLDER_KEY = "rf_studio_folder"
# The PDW Stream dock's settings before the user changes any (spec 2.4).
PDW_STREAM_DEFAULTS = {
    "host": "", "scpi_port": 5025, "stream_port": 5033, "lead_ms": 300, "max_level_dbm": 0.0,
    "offset_db": 0.0, "rf_on": False, "sensitivity_dbm": -70.0, "record": False, "format": "csv",
    "path": "", "mode": "stream",
}
_RWR_SCOPE_RANGE_KM_KEY = "rwr_scope_range_km"
_RECENT_SCENARIOS_KEY = "recent_scenarios"
_WORKSPACE_STATE_KEY = "workspace_state"
# The centre view area's layout (2D Map, 3D View and FlightGear docks).
_VIEW_AREA_STATE_KEY = "view_area_state"
_SHOW_COMM_LINKS_KEY = "show_comm_links"
_SHOW_RIDGES_KEY = "show_ridges"
_COORDINATE_FORMAT_KEY = "coordinate_format"
_VIEW3D_STATE_KEY = "view3d_state"
# fgcore/protocol/flightcore_emitters.nas's own built-in default
# (FLIGHTCORE_EMITTER_MODEL_PATH) - kept here too as the pre-filled
# default for the settings field, so the field starts showing exactly
# what "Install Emitter Control Script" would write if never touched.
DEFAULT_EMITTER_MODEL_PATH = "Models/Aircraft/F-15-lowpoly.xml"
# fgcore.los.rcs_presets.RCS_PRESETS' own "typical aircraft, nothing
# stealthy or unusually small" middle-ground preset - a reasonable
# out-of-the-box default that doesn't silently make every SUT look
# artificially hard or easy to detect before the user has picked
# anything.
DEFAULT_SUT_RCS_PRESET_ID = "Large aircraft"

# fgcore.los.eoir_presets.EOIR_SIGNATURE_PRESETS' own middle-ground
# preset - the SUT's own IR/visual signature for EOIR detection
# (fgcore.los.eoir), distinct from DEFAULT_SUT_RCS_PRESET_ID (reflective
# radar cross-section) - two different physical properties, two different
# settings. The SUT's transmitters are its radar attachments.
DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID = "Large aircraft"

# fgcore.gui.widgets.rwr_scope_panel.RANGE_PRESETS_KM's own middle-ground
# preset - the scope's max displayed range until the user picks a
# different one from its dropdown.
DEFAULT_RWR_SCOPE_RANGE_KM = 80.0


class AppSettingsStore:
    def __init__(self, db_path: str | Path):
        self._db_path = db_path

    def get_fg_home_path(self) -> str:
        return self._get(_FG_HOME_KEY) or DEFAULT_FG_HOME_GUESS

    def set_fg_home_path(self, path: str) -> None:
        self._set(_FG_HOME_KEY, path)

    def get_fgfs_exe_path(self) -> str:
        """The fgfs.exe the launcher starts: the saved path, or the
        bundled FlightGear's program when nothing is saved."""
        return self._get(_FGFS_EXE_PATH_KEY) or _bundled_or_empty(BUNDLED_FGFS_EXE)

    def set_fgfs_exe_path(self, path: str) -> None:
        self._set(_FGFS_EXE_PATH_KEY, path)

    def get_fg_root_path(self) -> str:
        """FlightGear's data folder (FG_ROOT): the saved path, or the
        bundled data folder when nothing is saved."""
        return self._get(_FG_ROOT_PATH_KEY) or _bundled_or_empty(BUNDLED_FG_ROOT)

    def set_fg_root_path(self, path: str) -> None:
        self._set(_FG_ROOT_PATH_KEY, path)

    def get_terrasync_dir_path(self) -> str:
        """The scenery folder FlightGear reads: the saved path, or the
        bundled TerraSync folder when nothing is saved."""
        return self._get(_TERRASYNC_DIR_PATH_KEY) or _bundled_or_empty(BUNDLED_TERRASYNC_DIR)

    def set_terrasync_dir_path(self, path: str) -> None:
        self._set(_TERRASYNC_DIR_PATH_KEY, path)

    def get_default_airport(self) -> str:
        return self._get(_DEFAULT_AIRPORT_KEY) or DEFAULT_AIRPORT_GUESS

    def set_default_airport(self, icao: str) -> None:
        self._set(_DEFAULT_AIRPORT_KEY, icao)

    def get_aircraft_id(self) -> str:
        return self._get(_AIRCRAFT_ID_KEY) or ""

    def set_aircraft_id(self, aircraft_id: str) -> None:
        self._set(_AIRCRAFT_ID_KEY, aircraft_id)

    def get_custom_aircraft_dir(self) -> str:
        return self._get(_CUSTOM_AIRCRAFT_DIR_KEY) or ""

    def set_custom_aircraft_dir(self, path: str) -> None:
        self._set(_CUSTOM_AIRCRAFT_DIR_KEY, path)

    def get_emitter_model_path(self) -> str:
        """The FlightGear model (relative to FG_ROOT, or an add-on
        aircraft's own -set.xml-relative Models/ path) airborne emitters
        render as. Applies to ALL emitter slots uniformly (see
        flightcore_emitters.nas's own FLIGHTCORE_EMITTER_MODEL_PATH
        comment for why it can't be per-emitter without a much larger
        redesign) - written into the installed .nas script by
        MainWindow._on_install_emitter_script_requested, so changing this
        needs a re-install + FlightGear restart to take effect, same as
        every other one-time setup step this script already needs."""
        return self._get(_EMITTER_MODEL_PATH_KEY) or DEFAULT_EMITTER_MODEL_PATH

    def set_emitter_model_path(self, path: str) -> None:
        self._set(_EMITTER_MODEL_PATH_KEY, path)

    def get_emitter_chase_view_enabled(self) -> bool:
        """Whether to pass --config=flightcore_emitter_view.xml when
        launching FlightGear via FlightCore's own launcher - off by
        default. Unlike the Nasal script, this mechanism is less
        thoroughly exercised, so it's opt-in rather than always-on."""
        return self._get(_EMITTER_CHASE_VIEW_ENABLED_KEY) == "1"

    def set_emitter_chase_view_enabled(self, enabled: bool) -> None:
        self._set(_EMITTER_CHASE_VIEW_ENABLED_KEY, "1" if enabled else "0")

    def get_emitter_feed_enabled(self) -> bool:
        """Whether to add --generic=socket,in,...,flightcore_emitter_feed
        when launching FlightGear via FlightCore's own launcher - off by
        default. Unlike the Nasal script, this mechanism is less
        thoroughly exercised, so it's opt-in rather than always-on, same
        as chase view above. See fgcore/protocol/flightcore_emitter_feed.
        xml's own header comment for why this exists - a fire-and-forget
        UDP channel for emitter position pushes instead of a telnet round
        trip, since even a perfectly batched telnet round trip still
        costs FlightGear's own ~0.3-0.4s real service delay, far more
        than this channel needs."""
        return self._get(_EMITTER_FEED_ENABLED_KEY) == "1"

    def set_emitter_feed_enabled(self, enabled: bool) -> None:
        self._set(_EMITTER_FEED_ENABLED_KEY, "1" if enabled else "0")

    def get_auto_start_engine_enabled(self) -> bool:
        """Whether to add --prop:/sim/presets/running=true when launching
        FlightGear via FlightCore's own launcher - off by default. This is
        a JSBSim-documented FDM preset property that starts the aircraft
        with engine(s) already running instead of cold-and-dark; it's
        best-effort since not every aircraft's FDM/startup logic honors it
        the same way."""
        return self._get(_AUTO_START_ENGINE_ENABLED_KEY) == "1"

    def set_auto_start_engine_enabled(self, enabled: bool) -> None:
        self._set(_AUTO_START_ENGINE_ENABLED_KEY, "1" if enabled else "0")

    def get_offline_scenery_enabled(self) -> bool:
        """Whether FlightCore's launcher starts FlightGear with TerraSync
        off and only the scenery already on disk (see build_launch_args'
        offline_scenery). On unless the user saved "off": FlightCore is
        for offline use, where TerraSync can only fail."""
        return self._get(_OFFLINE_SCENERY_KEY) != "0"

    def set_offline_scenery_enabled(self, enabled: bool) -> None:
        self._set(_OFFLINE_SCENERY_KEY, "1" if enabled else "0")

    def get_show_comm_links(self) -> bool:
        """View > Show Comm Links (C3 spec 3.4): whether the 2D map draws
        communication links. On by default, so anything but a stored "0"
        reads True."""
        return self._get(_SHOW_COMM_LINKS_KEY) != "0"

    def set_show_comm_links(self, enabled: bool) -> None:
        self._set(_SHOW_COMM_LINKS_KEY, "1" if enabled else "0")

    def get_show_ridges(self) -> bool:
        """View > Show Blocking Ridges (E3): whether the 2D map marks the terrain points blocking an
        emitter's view of the SUT. On by default, so anything but a stored "0" reads True."""
        return self._get(_SHOW_RIDGES_KEY) != "0"

    def set_show_ridges(self, enabled: bool) -> None:
        self._set(_SHOW_RIDGES_KEY, "1" if enabled else "0")

    def get_coordinate_format(self) -> str:
        """The position format ("decimal", the default, "dms" or "mgrs")
        last chosen on a Position page. Each scenario keeps its own position
        setting in its units (group D); this is only the starting value for
        a scenario that has no units saved yet."""
        value = self._get(_COORDINATE_FORMAT_KEY)
        return value if value in ("decimal", "dms", "mgrs") else "decimal"

    def set_coordinate_format(self, value: str) -> None:
        self._set(_COORDINATE_FORMAT_KEY, value)

    def get_sut_rcs_preset_id(self) -> str:
        """Which fgcore.los.rcs_presets.RCS_PRESETS entry represents the
        SUT/aircraft's own radar cross-section, for the detection-
        probability engine (fgcore.los.detection) - set alongside
        aircraft selection on FlightGearLauncherPanel, since both answer
        "what airframe is this" from two different angles (which one to
        launch, vs. what it looks like to a radar)."""
        return self._get(_SUT_RCS_PRESET_ID_KEY) or DEFAULT_SUT_RCS_PRESET_ID

    def set_sut_rcs_preset_id(self, preset_id: str) -> None:
        self._set(_SUT_RCS_PRESET_ID_KEY, preset_id)

    def get_sut_eoir_signature_preset_id(self) -> str:
        """Which fgcore.los.eoir_presets.EOIR_SIGNATURE_PRESETS entry
        represents the SUT's own IR/visual signature, for
        fgcore.los.eoir.check_eoir_detection - distinct from
        get_sut_rcs_preset_id (monostatic radar reflective profile)."""
        return self._get(_SUT_EOIR_SIGNATURE_PRESET_ID_KEY) or DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID

    def set_sut_eoir_signature_preset_id(self, preset_id: str) -> None:
        self._set(_SUT_EOIR_SIGNATURE_PRESET_ID_KEY, preset_id)

    def get_sut_rcs_overrides(self) -> dict | None:
        """Optional per-field overrides on top of the named RCS preset -
        stored but not yet editable from any dialog."""
        raw = self._get(_SUT_RCS_OVERRIDES_KEY)
        return json.loads(raw) if raw else None

    def set_sut_rcs_overrides(self, overrides: dict | None) -> None:
        self._set(_SUT_RCS_OVERRIDES_KEY, json.dumps(overrides) if overrides is not None else "")

    def get_quick_fly_start(self) -> dict | None:
        """The start point Quick Fly last used: {"lat", "lon", "altitude_ft",
        "speed_kt", "heading_deg"}, or None before the first Quick Fly."""
        raw = self._get(_QUICK_FLY_START_KEY)
        return json.loads(raw) if raw else None

    def set_quick_fly_start(self, start: dict) -> None:
        self._set(_QUICK_FLY_START_KEY, json.dumps(start))

    def get_pdw_stream_settings(self) -> dict:
        """The PDW Stream dock's settings: PDW_STREAM_DEFAULTS with whatever
        the user saved on top (keys a newer version added keep defaults)."""
        raw = self._get(_PDW_STREAM_KEY)
        return {**PDW_STREAM_DEFAULTS, **(json.loads(raw) if raw else {})}

    def set_pdw_stream_settings(self, settings: dict) -> None:
        self._set(_PDW_STREAM_KEY, json.dumps(settings))

    def get_rf_studio_folder(self) -> str:
        """Jaitra RF Studio's folder (the UXG app), whose modules the PDW
        stream imports: the saved one, else the copy beside the project
        folder when there is one, else ""."""
        from fgcore.pdw.uxg import default_rf_studio_folder
        return self._get(_RF_STUDIO_FOLDER_KEY) or default_rf_studio_folder()

    def set_rf_studio_folder(self, folder: str) -> None:
        self._set(_RF_STUDIO_FOLDER_KEY, folder)

    def get_rwr_scope_range_km(self) -> float:
        """Max range (km) the RWR Scope window's radar-style display
        currently covers - restored at startup so the user's last choice
        (up to the widget's own 640 km ceiling) sticks across restarts."""
        raw = self._get(_RWR_SCOPE_RANGE_KM_KEY)
        if raw is None:
            return DEFAULT_RWR_SCOPE_RANGE_KM
        try:
            return float(raw)
        except ValueError:
            return DEFAULT_RWR_SCOPE_RANGE_KM

    def set_rwr_scope_range_km(self, range_km: float) -> None:
        self._set(_RWR_SCOPE_RANGE_KM_KEY, str(range_km))

    def get_view3d_state(self) -> dict:
        """The 3D View's saved frame state (fgcore/view3d/controller.py):
        popped_out, full_screen, geometry (base64 text), layers (the
        toolbar toggles) and camera (the last camera pose). {} when the
        3D View was never closed yet or the stored text is unreadable."""
        raw = self._get(_VIEW3D_STATE_KEY)
        if not raw:
            return {}
        try:
            state = json.loads(raw)
        except ValueError:
            return {}
        return state if isinstance(state, dict) else {}

    def set_view3d_state(self, state: dict) -> None:
        """Stores the 3D View's frame state as JSON text."""
        self._set(_VIEW3D_STATE_KEY, json.dumps(state))

    def get_recent_scenarios(self) -> list[str]:
        """Most recently opened or saved scenario files, newest first (at
        most RECENT_SCENARIOS_MAX). Stored as a JSON list; an unreadable
        value reads as empty."""
        raw = self._get(_RECENT_SCENARIOS_KEY)
        try:
            value = json.loads(raw) if raw else []
        except ValueError:
            return []
        if not isinstance(value, list):
            return []
        return [p for p in value if isinstance(p, str)]

    def add_recent_scenario(self, path: str) -> None:
        """Moves path to the front of the recent list. The same file under a
        different case or slash style (Windows paths) replaces its old
        entry instead of appearing twice."""
        key = os.path.normcase(os.path.normpath(path))
        others = [p for p in self.get_recent_scenarios() if os.path.normcase(os.path.normpath(p)) != key]
        self._set(_RECENT_SCENARIOS_KEY, json.dumps([path] + others[: RECENT_SCENARIOS_MAX - 1]))

    def remove_recent_scenario(self, path: str) -> None:
        key = os.path.normcase(os.path.normpath(path))
        kept = [p for p in self.get_recent_scenarios() if os.path.normcase(os.path.normpath(p)) != key]
        self._set(_RECENT_SCENARIOS_KEY, json.dumps(kept))

    def get_workspace_state(self) -> bytes | None:
        """The main window's saved dock and toolbar layout
        (QMainWindow.saveState), stored base64-encoded. None if never saved
        or unreadable."""
        raw = self._get(_WORKSPACE_STATE_KEY)
        if not raw:
            return None
        try:
            return base64.b64decode(raw)
        except ValueError:
            return None

    def set_workspace_state(self, state: bytes) -> None:
        self._set(_WORKSPACE_STATE_KEY, base64.b64encode(bytes(state)).decode("ascii"))

    def get_view_area_state(self) -> bytes | None:
        """The centre view area's saved dock layout (where the 2D Map, 3D
        View and FlightGear docks sit), stored like get_workspace_state.
        None if never saved or unreadable."""
        raw = self._get(_VIEW_AREA_STATE_KEY)
        if not raw:
            return None
        try:
            return base64.b64decode(raw)
        except ValueError:
            return None

    def set_view_area_state(self, state: bytes) -> None:
        self._set(_VIEW_AREA_STATE_KEY, base64.b64encode(bytes(state)).decode("ascii"))

    # -- generic key/value plumbing --------------------------------------------

    def _get(self, key: str) -> str | None:
        conn = database.connect(self._db_path)
        try:
            return database.get_setting(conn, key)
        finally:
            conn.close()

    def _set(self, key: str, value: str) -> None:
        conn = database.connect(self._db_path)
        try:
            database.set_setting(conn, key, value)
        finally:
            conn.close()
