"""ScenarioSetupWindow - shown at app startup instead of going straight
to MainWindow (see docs/superpowers/specs/2026-11-02-scenario-setup-
window-design.md). Auto-launches and freezes FlightGear so it's ready
and sitting still in the air by the time the user finishes picking a
mode/building a scenario, then hands off to MainWindow:

- Live Mode: closes immediately, MainWindow opens exactly as before
  (unfrozen first - Live Mode was never meant to sit paused).
- Simulation Mode: stays open. The user builds a scenario using the
  ScenarioOptionsTree (embedded inside the reused MapPanel below, see
  _scenario_options_tree's own comment) next to the real MapPanel
  (reused wholesale - not a copy, so whatever gets placed here is
  already on the exact map MainWindow will show). "Start Scenario"
  repositions the aircraft to the chosen point, unfreezes, and opens
  MainWindow with the scenario already live.

This window owns the FlightGearLauncher/AppSettingsStore instances for
the whole app's lifetime - MainWindow is handed them (see MainWindow.
__init__'s flightgear_launcher/settings_store params) rather than each
constructing its own, so there is exactly one running FlightGear process
and one settings connection, never two independently-launched ones.
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.autopilot.controller import AutopilotController
from fgcore.config import DEFAULT_SETTINGS
from fgcore.gui.main_window import DB_PATH, MainWindow
from fgcore.gui.widgets.map_panel import MapPanel
from fgcore.launcher.flightgear_launcher import (
    DEFAULT_START_ALTITUDE_FT, DEFAULT_START_HEADING_DEG, DEFAULT_START_SPEED_KT, FlightGearLauncher,
)
from fgcore.settings_store import AppSettingsStore


class ScenarioSetupWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FlightCore - Scenario Setup")

        self._flightgear_launcher = FlightGearLauncher(self)
        self._settings_store = AppSettingsStore(DB_PATH)
        self._autopilot: AutopilotController | None = None
        self._main_window: MainWindow | None = None

        self._live_mode_button = QPushButton("Live Mode")
        self._live_mode_button.setCheckable(True)
        self._live_mode_button.setChecked(True)
        self._simulation_mode_button = QPushButton("Simulation Mode")
        self._simulation_mode_button.setCheckable(True)
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        mode_group.addButton(self._live_mode_button)
        mode_group.addButton(self._simulation_mode_button)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        mode_row.addWidget(self._live_mode_button)
        mode_row.addWidget(self._simulation_mode_button)
        mode_row.addStretch(1)

        self._map_panel = MapPanel()
        # MapPanel (Task 7, commit 675e546a) already constructs and wires
        # its own ScenarioOptionsTree internally - it sits directly above
        # map_view inside MapPanel's own column layout (replacing the old
        # EmitterPalettePanel row), fully connected to
        # map_view.set_armed_emitter_kind/set_armed_pattern/
        # set_armed_standoff_orbit/set_armed_straight_line_run and
        # armed_kind_consumed. An EARLIER DRAFT of this file constructed a
        # second, independent ScenarioOptionsTree() here and placed it to
        # the left of MapPanel - that second instance would never be wired
        # to anything (no armed_*_changed connections of its own), so it
        # would sit next to the map as an inert duplicate while the one
        # real, working tree stayed hidden above the map inside MapPanel.
        # Aliasing the existing instance instead - not constructing a
        # second one - keeps "exactly one ScenarioOptionsTree, never two
        # independently-wired ones" (the same principle this window's own
        # docstring already states for the launcher/settings store), and
        # keeps a `_scenario_options_tree` attribute available for
        # anything (including tests) that wants to reach it directly.
        self._scenario_options_tree = self._map_panel._scenario_options_tree

        body_row = QHBoxLayout()
        body_row.addWidget(self._map_panel, stretch=1)

        self._status_label = QLabel("Launching FlightGear...")

        self._start_button = QPushButton("Start Scenario")
        self._start_button.setObjectName("primaryButton")
        self._start_button.setEnabled(False)
        self._start_button.clicked.connect(self._on_start_scenario_clicked)

        self._live_mode_button.clicked.connect(self._on_live_mode_clicked)
        self._simulation_mode_button.clicked.connect(self._on_simulation_mode_clicked)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(mode_row)
        layout.addLayout(body_row, stretch=1)
        layout.addWidget(self._status_label)
        layout.addWidget(self._start_button)
        self.setCentralWidget(central)
        self.resize(1100, 750)

        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)
        self._auto_launch_flightgear()

    # -- FlightGear auto-launch + freeze ---------------------------------

    def _auto_launch_flightgear(self) -> None:
        # Exact same four persisted settings MainWindow._on_flightgear_
        # launch_requested already reads from the real, visible
        # FlightGearLauncherPanel (whose own fields are themselves just a
        # read/write mirror of these same AppSettingsStore getters/
        # setters - see MainWindow.__init__'s fgfs_path_changed/
        # fg_root_path_changed/terrasync_dir_path_changed wiring) - read
        # directly here instead of needing a second, hidden
        # FlightGearLauncherPanel just to get at them.
        fgfs_path = self._settings_store.get_fgfs_exe_path()
        fg_root = self._settings_store.get_fg_root_path()
        terrasync_dir = self._settings_store.get_terrasync_dir_path()
        airport = self._settings_store.get_default_airport()
        if not fgfs_path or not fg_root or not Path(fgfs_path).is_file() or not Path(fg_root).is_dir():
            self._status_label.setText(
                "FlightGear isn't configured yet (fgfs.exe/FG_ROOT) - you can still build a scenario "
                "and launch it later from the Flight tab."
            )
            self._start_button.setEnabled(True)
            return
        if terrasync_dir:
            Path(terrasync_dir).mkdir(parents=True, exist_ok=True)
        self._flightgear_launcher.launch(fgfs_path, fg_root, airport, terrasync_dir, DEFAULT_SETTINGS)

    def _on_flightgear_status_changed(self, status: str) -> None:
        self._status_label.setText(f"FlightGear: {status}")
        if status == "Running":
            self._autopilot = AutopilotController(
                DEFAULT_SETTINGS.fg_host, DEFAULT_SETTINGS.telnet_port, DEFAULT_SETTINGS.telnet_timeout_sec
            )
            self._autopilot.start()
            self._autopilot.set_full_freeze(True)
            self._start_button.setEnabled(True)
        elif status == "Error":
            self._status_label.setText("FlightGear failed to launch - you can still build a scenario here.")
            self._start_button.setEnabled(True)

    # -- mode selection ---------------------------------------------------

    def _on_live_mode_clicked(self) -> None:
        if self._autopilot is not None:
            self._autopilot.set_full_freeze(False)
            self._autopilot.stop()
        self._open_main_window("live")

    def _on_simulation_mode_clicked(self) -> None:
        pass  # window stays open - Start Scenario (below) is the only way forward from here

    def _on_start_scenario_clicked(self) -> None:
        if self._autopilot is not None:
            lat, lon = self._map_panel.map_view.center_latlon()
            self._autopilot.reposition_aircraft(
                lat, lon, DEFAULT_START_ALTITUDE_FT, DEFAULT_START_HEADING_DEG, DEFAULT_START_SPEED_KT,
            )
            self._autopilot.set_full_freeze(False)
            # Deliberately NOT stopped here (unlike _on_live_mode_clicked) -
            # this telnet connection stays alive after MainWindow opens so
            # that reopening this SAME ScenarioSetupWindow instance later
            # (a later task's "Scenario > Setup Window..." menu action,
            # Simulation Mode only) can re-freeze FlightGear again via this
            # same self._autopilot, rather than needing a fresh connection.
            # Live Mode has no reopen path at all, so stopping there is
            # correct - this asymmetry is intentional, not a leaked thread.
        self._open_main_window("simulation")

    def _open_main_window(self, mode: str) -> None:
        self._main_window = MainWindow(
            flightgear_launcher=self._flightgear_launcher, settings_store=self._settings_store, setup_window=self,
        )
        self._main_window.set_app_mode(mode)
        self._main_window.show()
        self._main_window.auto_connect()
        self.close()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._autopilot is not None:
            self._autopilot.set_full_freeze(True)
