"""ScenarioSetupWindow - shown at app startup instead of going straight
to MainWindow (see docs/superpowers/specs/2026-11-02-scenario-setup-
window-design.md). Auto-launches and freezes FlightGear so it's ready
and sitting still in the air by the time the user finishes picking a
mode/building a scenario, then hands off to MainWindow:

- Live Mode: closes immediately, MainWindow opens exactly as before
  (unfrozen first - Live Mode was never meant to sit paused).
- Simulation Mode: first asks a one-time Scenario Plan (how many of each
  emitter type - see _on_simulation_mode_clicked), then stays open. The
  user builds a scenario using the
  ScenarioOptionsTree (embedded inside the MapPanel below, see
  _scenario_options_tree's own comment) on MainWindow's own real
  MapPanel - borrowed into this window for the setup phase, not a copy
  (see "One MapPanel, borrowed" below). "Start Scenario" repositions the
  aircraft to the chosen point, unfreezes, hands the MapPanel back, and
  shows MainWindow with the scenario already live.

This window owns the FlightGearLauncher/AppSettingsStore instances for
the whole app's lifetime - MainWindow is handed them (see MainWindow.
__init__'s flightgear_launcher/settings_store params) rather than each
constructing its own, so there is exactly one running FlightGear process
and one settings connection, never two independently-launched ones.

One AutopilotController, MainWindow's: this window never builds its own
telnet controller. Every freeze/reposition/unfreeze goes through
self._main_window._autopilot, which MainWindow.auto_connect() builds.
That is None until FlightGear is actually answering, so every use is
guarded with `is not None`. An earlier version built a second controller
here as soon as FlightGearLauncher reported "Running". That status fires
the instant QProcess spawns fgfs.exe, not when FlightGear's telnet server
is up (seconds to minutes later). So that controller's one-shot connect
failed silently and the freeze/reposition never reached FlightGear. Its
status_changed handler also stayed connected for the app's lifetime, so a
later relaunch from the Flight tab built yet another controller without
stopping the first.

When FlightGear is "ready": see _start_telnet_probe. A probe connects to
FlightGear's telnet port and waits for the server to send its first bytes
(real FlightGear's "Hello, this is the FlightGear property server..."
banner, or scripts/simulate_fg.py's opening IAC bytes). A TCP connect
alone isn't enough: FlightGear opens its telnet listen socket during
subsystem init, before its main loop services it. TelnetPropertyClient.
connect() only drains the banner for 0.3s, so a client that connected
then would get the late banner as its first command reply, and every
reply after that would be off by one. The probe is asynchronous
(QTcpSocket) because a blocking connect to a closed localhost port on
Windows takes about 1-2 seconds before it is refused. Polling that every
second would freeze this window's map for most of the wait. The probe
runs:
- once at startup, before launching anything, so an already-running
  FlightGear (started by hand or by a script) is used instead of
  launching a second fgfs.exe;
- then every _READINESS_POLL_INTERVAL_MS after a launch, until it
  answers or _READINESS_GIVE_UP_SEC passes.
Once it answers (_on_flightgear_ready): MainWindow.auto_connect(), then
set_full_freeze(True). This happens at most once per ScenarioSetupWindow
instance. A later relaunch from the Flight tab goes through MainWindow's
own, unchanged launch/connect flow.

One MapPanel, borrowed: MainWindow is constructed right here in
__init__, hidden, and this window shows MainWindow's own MapPanel
(reparented out of MainWindow's "Map" _DockablePanel) instead of
building a second MapPanel of its own. Every placement signal that
MapPanel emits (emitter_added_requested, pattern_context_requested,
standoff_orbit_target_requested, straight_line_run_requested, ...) is
already wired to MainWindow's handlers by MainWindow.__init__ itself, so
anything placed during setup goes straight into MainWindow's real
marker store/emitter state - the same offline-placement path MainWindow
already supports before a connection exists (MainWindow._on_autopilot_
connected re-pushes every registered airborne emitter to FlightGear once
auto_connect brings the connection up). An earlier version built its own
separate MapPanel here with none of those signals connected to anything,
so every placement made in this window was silently dropped and
MainWindow opened on a different, empty map. _reclaim_map_panel_into_
main_window/reclaim_map_panel_into_setup_window move the one MapPanel
back and forth between the two windows.
"""

import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QTcpSocket
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QHBoxLayout, QLabel, QMainWindow, QPushButton, QSizePolicy, QVBoxLayout,
    QWidget,
)

from fgcore.config import DEFAULT_SETTINGS
from fgcore.gui.main_window import DB_PATH, MainWindow
from fgcore.gui.widgets.scenario_plan_dialog import ScenarioPlanDialog
from fgcore.launcher import window_embed
from fgcore.launcher.flightgear_launcher import (
    DEFAULT_START_ALTITUDE_FT, DEFAULT_START_HEADING_DEG, DEFAULT_START_SPEED_KT, FlightGearLauncher,
)
from fgcore.mapping.models import MarkerKind
from fgcore.settings_store import AppSettingsStore

# How often the telnet-readiness probe retries after a launch, and when it
# gives up. 120s rather than a tighter limit: a first FlightGear launch on
# this project's real setup (TerraSync scenery, a large airport) can take
# well over a minute before its telnet server starts answering. Giving up
# isn't fatal: Start Scenario / Live Mode still call auto_connect() once
# more at hand-off.
_READINESS_POLL_INTERVAL_MS = 1000
_READINESS_GIVE_UP_SEC = 120.0
# How long a probe that got a TCP connection waits for the server's first
# bytes (see the module docstring's "When FlightGear is ready") before
# counting that attempt as "not ready yet". Real FlightGear sends its
# banner immediately once its main loop services the port.
_PROBE_GREETING_TIMEOUT_MS = 2000

# Statuses FlightGearLauncher.status_changed reports once the process is
# gone - the readiness wait for that process can never succeed after one.
_FLIGHTGEAR_GONE_STATUSES = ("Error", "Not Running", "Stopped")


class ScenarioSetupWindow(QMainWindow):
    def __init__(self, parent=None, db_path=None):
        super().__init__(parent)
        self.setWindowTitle("FlightCore - Scenario Setup")

        self._flightgear_launcher = FlightGearLauncher(self)
        self._settings_store = AppSettingsStore(db_path if db_path is not None else DB_PATH)
        # Constructed now, hidden (never .show()n until _open_main_window),
        # so its MapPanel - with every placement signal already wired to
        # MainWindow's own handlers - can be borrowed into this window
        # below. Exactly one MainWindow for the whole app's lifetime:
        # _open_main_window only shows this same instance, it never
        # constructs another (a second Start Scenario after reopening this
        # window via "Scenario > Setup Window..." just shows it again).
        # Its self._autopilot is also the app's only AutopilotController -
        # see this module's "One AutopilotController" docstring section.
        self._main_window = MainWindow(
            flightgear_launcher=self._flightgear_launcher, settings_store=self._settings_store, setup_window=self,
            db_path=db_path,
        )
        # Set by _open_main_window right before its own self.close(), so
        # closeEvent can tell "handing off to MainWindow" apart from the
        # user closing this window via its title-bar X - see closeEvent.
        self._handing_off = False

        # -- FlightGear readiness state (see _start_telnet_probe) --------
        # True once the readiness question has an answer: FlightGear
        # answered (_flightgear_ready also True), or it never will this
        # time (not configured, didn't start, stopped, or gave up). Start
        # Scenario needs this AND Simulation Mode - see
        # _update_start_button_enabled.
        self._flightgear_settled = False
        self._flightgear_ready = False
        # True only during the one startup probe that decides whether
        # FlightGear is already running (skip launching) or not (launch).
        self._checking_for_running_flightgear = False
        # The one probe connection in flight, or None. A poll tick is
        # skipped while one is still pending, so attempts never overlap.
        self._probe_socket: QTcpSocket | None = None
        self._probe_greeting_timer = QTimer(self)
        self._probe_greeting_timer.setSingleShot(True)
        self._probe_greeting_timer.setInterval(_PROBE_GREETING_TIMEOUT_MS)
        self._probe_greeting_timer.timeout.connect(self._on_probe_failed)
        self._readiness_timer = QTimer(self)
        self._readiness_timer.setInterval(_READINESS_POLL_INTERVAL_MS)
        self._readiness_timer.timeout.connect(self._on_readiness_tick)
        self._readiness_deadline = 0.0

        # Big, "pick one of two" tile buttons (user ask: "make those big
        # buttons bigger like a login type screen where we select between
        # the two") rather than the small inline toggle pair this used to
        # be - same QPushButton/QButtonGroup/checkable mechanism
        # underneath, just sized and styled to read as the dominant choice
        # on screen instead of a minor row of controls.
        self._live_mode_button = self._make_mode_card_button("Live Mode", "Fly now - opens FlightCore immediately,\nunfrozen, exactly as before.")
        self._live_mode_button.setChecked(True)
        self._simulation_mode_button = self._make_mode_card_button(
            "Simulation Mode", "Plan a scenario first - place emitters/waypoints\nwhile FlightGear waits paused, then Start Scenario."
        )
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        mode_group.addButton(self._live_mode_button)
        mode_group.addButton(self._simulation_mode_button)

        # "Show FlightGear" - brings FlightGear's own, still-separate
        # window (not yet embedded into MainWindow - see this module's
        # own module docstring's "FlightGear's own window stays a
        # separate window during setup") to the front, so it can be
        # checked on without alt-tabbing while building a scenario here.
        # See _on_show_flightgear_clicked.
        self._show_flightgear_button = QPushButton("Show FlightGear")
        self._show_flightgear_button.setToolTip(
            "Brings FlightGear's own window to the front, so you can check on the\n"
            "paused aircraft while building a scenario here."
        )
        self._show_flightgear_button.clicked.connect(self._on_show_flightgear_clicked)

        # Aircraft picker - mirrors MainWindow's Flight-tab combo (see
        # FlightGearLauncherPanel.available_aircraft/set_selected_aircraft)
        # so the aircraft used for the actual FlightGear launch can be
        # chosen right here during setup (user ask: "we shld be able to
        # select the custom flights we wanna use in flightgear aswell"),
        # without needing to show the Flight tab (which stays hidden
        # inside MainWindow until hand-off). Not a second, independent
        # picker: every edit here is forwarded straight into the real
        # combo (set_selected_aircraft), so the existing aircraft_changed
        # -> AppSettingsStore persistence fires exactly as if the user had
        # used the Flight tab directly - there is still only one real
        # aircraft selection, this is just a second place to make it.
        self._aircraft_combo = QComboBox()
        self._aircraft_combo.setEditable(True)
        self._aircraft_combo.setMinimumWidth(200)
        self._aircraft_combo.setToolTip("The aircraft FlightGear launches as - same selection as the Flight tab's own picker.")
        launcher_panel = self._main_window._flightgear_launcher_panel
        self._aircraft_combo.addItems(launcher_panel.available_aircraft())
        current_aircraft = launcher_panel.aircraft()
        if current_aircraft:
            self._aircraft_combo.setCurrentText(current_aircraft)
        self._aircraft_combo.currentTextChanged.connect(self._on_aircraft_combo_changed)

        # "Home" (user ask: "after clicking either of those live mode or
        # simulation mode buttons [they] doesnt come up [again] - make a
        # small home button so we can go back to selecting") - once a
        # mode's chosen, _show_builder (below) hides the big tile row
        # instead of leaving it sitting above the builder forever; this
        # is the way back to it without leaving the window entirely (see
        # _on_home_clicked). Lives in aircraft_row, not mode_row_host, so
        # it's still reachable once that row is hidden. Hidden itself
        # until there's actually a builder to come back from.
        self._home_button = QPushButton("⌂ Home")
        self._home_button.setToolTip("Back to the Live Mode / Simulation Mode choice.")
        self._home_button.setVisible(False)
        self._home_button.clicked.connect(self._on_home_clicked)

        aircraft_row = QHBoxLayout()
        aircraft_row.addWidget(self._home_button)
        aircraft_row.addWidget(QLabel("Aircraft:"))
        aircraft_row.addWidget(self._aircraft_combo, stretch=1)
        aircraft_row.addWidget(self._show_flightgear_button)

        mode_row = QHBoxLayout()
        mode_row.addStretch(1)
        mode_row.addWidget(self._live_mode_button)
        mode_row.addSpacing(24)
        mode_row.addWidget(self._simulation_mode_button)
        mode_row.addStretch(1)
        # Wrapped in a host widget (not just a bare layout) so the whole
        # row can be hidden as a unit once a mode is chosen - see
        # _show_builder/_show_selection_screen.
        self._mode_row_host = QWidget()
        self._mode_row_host.setLayout(mode_row)

        # MainWindow's own MapPanel, not a new one - see this module's
        # "One MapPanel, borrowed" docstring section.
        self._map_panel = self._main_window._map_panel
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

        # Where the borrowed MapPanel sits while this window has it. Kept
        # as an attribute so reclaim_map_panel_into_setup_window can put
        # it back here after a reopen. _map_panel_borrowed tracks which
        # window currently holds it, so each reclaim method is a safe
        # no-op if the panel is already where it's being asked to go.
        self._body_host = QWidget()
        self._body_row = QHBoxLayout(self._body_host)
        # Scenario Plan state - see docs/superpowers/specs/2026-11-03-
        # scenario-plan-and-live-parity-design.md, and _on_simulation_
        # mode_clicked/_on_emitter_placed_for_plan/_refresh_scenario_plan_
        # label below for the actual logic. Never persisted to
        # scenario.py's JSON - this is a session-only planning aid, same
        # lifetime as the rest of this window's setup-phase state.
        self._scenario_plan: dict[MarkerKind, int] = {}
        self._scenario_plan_placed: dict[MarkerKind, int] = {}
        self._scenario_plan_confirmed = False
        self._scenario_plan_label = QLabel("")
        self._scenario_plan_label.setVisible(False)
        # "Edit Plan" (user ask: "we shld also be able to change number
        # emitters later aswell... like a give plus option") - reopens
        # ScenarioPlanDialog pre-filled with the current numbers (see
        # _on_edit_plan_clicked) rather than locking the plan in forever
        # after the first confirm. Shown/hidden together with the label
        # it sits next to.
        self._edit_plan_button = QPushButton("Edit Plan")
        self._edit_plan_button.setVisible(False)
        self._edit_plan_button.clicked.connect(self._on_edit_plan_clicked)
        self._map_panel_borrowed = False

        self._status_label = QLabel("Launching FlightGear...")

        self._start_button = QPushButton("Start Scenario")
        self._start_button.setObjectName("primaryButton")
        self._start_button.setEnabled(False)
        self._start_button.clicked.connect(self._on_start_scenario_clicked)

        self._live_mode_button.clicked.connect(self._on_live_mode_clicked)
        # toggled (not clicked) so the Start button follows the checked
        # mode however it changes - see _update_start_button_enabled.
        self._simulation_mode_button.toggled.connect(self._update_start_button_enabled)
        # clicked (in addition to the toggled connection above) - opens
        # the Scenario Plan dialog the first time Simulation Mode is
        # picked. See _on_simulation_mode_clicked.
        self._simulation_mode_button.clicked.connect(self._on_simulation_mode_clicked)
        self._main_window.emitter_marker_created.connect(self._on_emitter_placed_for_plan)

        scenario_plan_row = QHBoxLayout()
        scenario_plan_row.addWidget(self._scenario_plan_label, stretch=1)
        scenario_plan_row.addWidget(self._edit_plan_button)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self._mode_row_host)
        layout.addLayout(aircraft_row)
        layout.addLayout(scenario_plan_row)
        layout.addWidget(self._body_host, stretch=1)
        layout.addWidget(self._status_label)
        layout.addWidget(self._start_button)
        self.setCentralWidget(central)
        self.resize(1100, 750)
        # Borrowed only once _body_row is installed under central, so
        # addWidget reparents the MapPanel straight onto this window's own
        # widget tree (rather than onto a layout with no parent widget yet).
        self.reclaim_map_panel_into_setup_window()
        # The map/tree builder only appears once Simulation Mode's
        # Scenario Plan dialog has been accepted (see
        # _on_simulation_mode_clicked) - Live Mode never needs it, and
        # Simulation Mode shouldn't show it before the plan question is
        # answered. reclaim_map_panel_into_setup_window above still runs
        # unconditionally at startup: it's what makes self._map_panel a
        # child of this window at all, regardless of whether it's shown.
        # This hides _body_host - this window's own body container -
        # never self._map_panel itself. self._map_panel is the one
        # MapPanel shared with MainWindow (see this module's "One
        # MapPanel, borrowed" docstring section); hiding it directly here
        # would stay hidden even after _reclaim_map_panel_into_main_window
        # reparents it into MainWindow's own, shown "Map" dock, since a
        # widget explicitly setVisible(False) stays hidden across a
        # reparent. Hiding the container instead leaves self._map_panel's
        # own visibility alone - it simply inherits whatever its current
        # parent window shows, in either window.
        self._body_host.setVisible(False)

        # Display only - updates the status line and ends a readiness wait
        # whose FlightGear process has died. It never builds or starts a
        # controller (see the module docstring's "One AutopilotController").
        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)
        self._auto_launch_flightgear()

    @staticmethod
    def _make_mode_card_button(title: str, subtitle: str) -> QPushButton:
        """One big "login-screen"-style tile button for the Live/
        Simulation choice - see mode_row's own comment for why these
        replaced the old small toggle pair. Still a plain checkable
        QPushButton (QButtonGroup, clicked/toggled signals, setChecked -
        everything _on_live_mode_clicked/_on_simulation_mode_clicked/
        _update_start_button_enabled already rely on is untouched), just
        sized and styled to dominate the screen instead of sitting in a
        thin row."""
        button = QPushButton(f"{title}\n\n{subtitle}")
        button.setCheckable(True)
        button.setMinimumSize(280, 150)
        button.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        font = QFont()
        font.setPointSize(13)
        font.setBold(True)
        button.setFont(font)
        button.setStyleSheet(
            "QPushButton { text-align: center; border-radius: 10px; }"
            "QPushButton:checked { border: 2px solid #4a90d9; }"
        )
        return button

    def _on_aircraft_combo_changed(self, text: str) -> None:
        """Forwards this setup-window picker's edits into the Flight
        tab's own combo (see its own "Aircraft selection" comment above)
        so aircraft_changed -> AppSettingsStore persistence fires exactly
        as if the user had used that combo directly."""
        text = text.strip()
        if text:
            self._main_window._flightgear_launcher_panel.set_selected_aircraft(text)

    # -- FlightGear auto-launch, readiness wait, freeze --------------------

    def _auto_launch_flightgear(self) -> None:
        """Startup: probe once for an already-running FlightGear. The
        launch decision happens in _on_probe_result once that probe
        answers."""
        self._status_label.setText("Checking whether FlightGear is already running...")
        self._checking_for_running_flightgear = True
        self._start_telnet_probe()

    def _launch_flightgear_via_main_window(self) -> None:
        """Launches FlightGear through MainWindow._on_flightgear_launch_
        requested, the Flight tab's own Launch handler, so the launch is
        exactly the Flight tab's: aircraft, custom aircraft folder,
        chase-view config, auto-start engine, emitter feed, TerraSync
        folder creation with its own error dialog. That panel's fields
        were filled from AppSettingsStore when MainWindow was built.

        The one check made here first (fgfs.exe/FG_ROOT set and existing,
        read from that same panel) only decides between launching and the
        inline "not configured" status line. Without it, an unconfigured
        first run would get the handler's own warning dialog at startup."""
        panel = self._main_window._flightgear_launcher_panel
        fgfs_path = panel.fgfs_path()
        fg_root = panel.fg_root_path()
        if not fgfs_path or not fg_root or not Path(fgfs_path).is_file() or not Path(fg_root).is_dir():
            self._status_label.setText(
                "FlightGear isn't configured yet (fgfs.exe/FG_ROOT) - you can still build a scenario "
                "and launch it later from the Flight tab."
            )
            self._settle_flightgear(ready=False)
            return
        self._main_window._on_flightgear_launch_requested()
        if not self._flightgear_launcher.is_running:
            # The handler returned before launching (e.g. it couldn't
            # create the TerraSync folder, and showed its own error
            # dialog), or the process failed to start at once.
            self._status_label.setText(
                "FlightGear didn't start - you can still build a scenario here, and launch it later "
                "from the Flight tab."
            )
            self._settle_flightgear(ready=False)
            return
        self._start_readiness_wait()

    def _start_readiness_wait(self) -> None:
        self._readiness_deadline = time.monotonic() + _READINESS_GIVE_UP_SEC
        self._readiness_timer.start()
        self._status_label.setText("FlightGear is starting - waiting for it to finish loading...")

    def _on_readiness_tick(self) -> None:
        if time.monotonic() > self._readiness_deadline:
            self.cancel_flightgear_readiness_wait()
            self._status_label.setText(
                f"FlightGear didn't answer on its telnet port within {_READINESS_GIVE_UP_SEC:.0f}s - it may "
                "still be loading. You can keep building; Start Scenario will try to connect again."
            )
            self._settle_flightgear(ready=False)
            return
        self._start_telnet_probe()

    def _start_telnet_probe(self) -> None:
        """One readiness attempt: an async TCP connect to FlightGear's
        telnet port (DEFAULT_SETTINGS' host/port, the same values the
        auto-launch passes to FlightGear and MainWindow's connection bar
        defaults to). Answers through _on_probe_result. See the module
        docstring's "When FlightGear is ready" for why it waits for the
        server's first bytes and why it is asynchronous. No-op while an
        earlier attempt is still pending."""
        if self._probe_socket is not None:
            return
        probe = QTcpSocket(self)
        probe.connected.connect(self._on_probe_connected)
        probe.readyRead.connect(self._on_probe_greeting)
        probe.errorOccurred.connect(self._on_probe_failed)
        self._probe_socket = probe
        host, port = self._telnet_probe_address()
        probe.connectToHost(host, port)

    def _telnet_probe_address(self) -> tuple[str, int]:
        return DEFAULT_SETTINGS.fg_host, DEFAULT_SETTINGS.telnet_port

    def _on_probe_connected(self) -> None:
        # TCP is up; now give the server _PROBE_GREETING_TIMEOUT_MS to
        # send its first bytes (readyRead -> _on_probe_greeting) before
        # this attempt counts as "not ready yet" (_on_probe_failed).
        self._probe_greeting_timer.start()

    def _on_probe_greeting(self) -> None:
        if self._end_probe():
            self._on_probe_result(True)

    def _on_probe_failed(self, *_args) -> None:
        if self._end_probe():
            self._on_probe_result(False)

    def _end_probe(self) -> bool:
        """Closes the in-flight probe connection. Returns whether one was
        open, so a probe only ever reports one result. Its signals are
        blocked before abort(), so nothing from it arrives later."""
        self._probe_greeting_timer.stop()
        probe = self._probe_socket
        if probe is None:
            return False
        self._probe_socket = None
        probe.blockSignals(True)
        probe.abort()
        probe.deleteLater()
        return True

    def _on_probe_result(self, answering: bool) -> None:
        if self._checking_for_running_flightgear:
            self._checking_for_running_flightgear = False
            if answering:
                # Already running (started by hand or by a script) - don't
                # spawn a second fgfs.exe, just connect to this one.
                self._status_label.setText("FlightGear is already running - connecting to it...")
                self._on_flightgear_ready()
            else:
                self._launch_flightgear_via_main_window()
            return
        if answering and self._readiness_timer.isActive():
            self._readiness_timer.stop()
            self._on_flightgear_ready()

    def _on_flightgear_ready(self) -> None:
        """FlightGear's telnet server is answering. Builds the app's one
        AutopilotController (MainWindow.auto_connect - its connect now
        succeeds because the port is really being served), then pauses
        FlightGear for setup. The pause is only sent while this window is
        on screen: if the user already picked Live Mode while FlightGear
        was still loading, this window is closed and nothing should
        pause. showEvent sends it when this window is shown (startup,
        reopen)."""
        self._main_window.auto_connect()
        autopilot = self._main_window._autopilot
        if self.isVisible():
            if autopilot is not None:
                autopilot.set_full_freeze(True)
            self._status_label.setText(
                "FlightGear is ready and paused - pick a mode to continue."
            )
        else:
            self._status_label.setText("FlightGear is ready.")
        self._settle_flightgear(ready=True)

    def _settle_flightgear(self, ready: bool) -> None:
        self._flightgear_settled = True
        self._flightgear_ready = ready
        self._update_start_button_enabled()

    def _on_show_flightgear_clicked(self) -> None:
        """Brings FlightGear's own, still-separate window to the front -
        see window_embed.bring_window_to_front's own docstring. Reads
        MainWindow's own _pending_render_window_hwnd rather than tracking
        a second copy of the hwnd here: that attribute holds exactly
        FlightGear's render-window handle for as long as it's still a
        separate window waiting to be embedded (see MainWindow._on_
        flightgear_render_window_found's own docstring) - precisely the
        window this button exists to help with. It goes back to None
        once MainWindow actually shows and embeds it, at which point
        there's no longer a separate window to raise - handled below as
        an informational status message, not an error, since nothing
        is actually wrong at that point."""
        hwnd = self._main_window._pending_render_window_hwnd
        if hwnd is not None:
            window_embed.bring_window_to_front(hwnd)
            return
        if self._main_window._flightgear_view_container.is_embedded:
            self._status_label.setText("FlightGear's view is already shown inside the main window.")
        else:
            self._status_label.setText("FlightGear isn't ready to show yet.")

    def cancel_flightgear_readiness_wait(self) -> None:
        """Stops the startup probe/readiness poll, if one is running, and
        closes any probe connection in flight. Called on every app-exit
        path (this window's own early closeEvent, MainWindow.closeEvent):
        if the poll fired after teardown it would call auto_connect() and
        build a fresh AutopilotController QThread, and a QThread destroyed
        while still running aborts the process at exit."""
        self._readiness_timer.stop()
        self._checking_for_running_flightgear = False
        self._end_probe()

    def _on_flightgear_status_changed(self, status: str) -> None:
        """FlightGearLauncher.status_changed - display only (see __init__).
        The one other effect: if the launched process dies while the
        readiness wait is still running, the wait ends with a message
        instead of polling a FlightGear that is gone until the give-up
        timeout."""
        waiting = self._readiness_timer.isActive()
        if waiting and status in _FLIGHTGEAR_GONE_STATUSES:
            self.cancel_flightgear_readiness_wait()
            self._status_label.setText(
                f"FlightGear stopped before it was ready ({status}) - you can still build a scenario "
                "here, and launch it later from the Flight tab."
            )
            self._settle_flightgear(ready=False)
            return
        if waiting:
            self._status_label.setText(f"FlightGear: {status} - waiting for it to finish loading...")
        else:
            self._status_label.setText(f"FlightGear: {status}")

    def _update_start_button_enabled(self, *_args) -> None:
        """Start Scenario is enabled only when Simulation Mode is the
        checked mode, the FlightGear readiness question is settled, AND
        a Scenario Plan has been confirmed (see _on_simulation_mode_
        clicked) - without the third condition, Start Scenario could be
        clicked while the plan dialog is still open or was cancelled,
        since the dialog is modal but this method can still be invoked
        by the toggled signal while it's up. "Settled" includes
        "FlightGear won't be available" (not configured, didn't start,
        gave up): the spec lets the user build and start a scenario
        without FlightGear. Only the still-waiting state keeps it
        disabled, so a click can't race the freeze."""
        self._start_button.setEnabled(
            self._flightgear_settled
            and self._simulation_mode_button.isChecked()
            and self._scenario_plan_confirmed
        )

    def show_mode_selection(self) -> None:
        """"Go back to selection" - hides the builder (whatever stage it
        was showing) and shows just the Live/Simulation choice again.
        Called by MainWindow._on_reopen_setup_window before showing this
        window, from either mode (Live or Simulation) - reopening used
        to only make sense from Simulation Mode and always jumped
        straight back to the builder; this makes "Setup Window..." mean
        the same thing from both modes: let the user pick a mode again,
        not just resume where they left off. Also what the small Home
        button (_on_home_clicked) calls to do the same thing without
        leaving this window at all.

        Confirmed plan state (_scenario_plan/_scenario_plan_confirmed/
        _scenario_plan_placed) is untouched - picking Simulation Mode
        again immediately re-reveals the exact same builder state via
        _show_builder below, so nothing already built is lost. This only
        toggles which part of this window is visible."""
        self._body_host.setVisible(False)
        self._scenario_plan_label.setVisible(False)
        self._edit_plan_button.setVisible(False)
        self._home_button.setVisible(False)
        self._mode_row_host.setVisible(True)

    def _show_builder(self) -> None:
        """The inverse of show_mode_selection: hides the big Live/
        Simulation tile row (user ask: "after clicking either of those
        ... buttons doesnt come up [again]") and shows the builder plus
        the small Home button that leads back to show_mode_selection.
        Shared by both of _on_simulation_mode_clicked's paths (a fresh
        confirm, and the already-confirmed early return) so they can't
        drift out of sync on which widgets that means."""
        self._mode_row_host.setVisible(False)
        self._scenario_plan_label.setVisible(True)
        self._edit_plan_button.setVisible(True)
        self._body_host.setVisible(True)
        self._home_button.setVisible(True)

    def _on_home_clicked(self) -> None:
        self.show_mode_selection()

    def _on_simulation_mode_clicked(self) -> None:
        """Simulation Mode's click handler. Asks for a Scenario Plan once
        per session: if one was already confirmed (this click, or on a
        reopen via "Scenario > Setup Window..."), the builder is shown
        again directly, with nothing more to ask.

        Bug fixed here: show_mode_selection (called by every reopen, see
        its own docstring) always hides the label/edit button/builder,
        and this method used to just return early once already confirmed
        - leaving them hidden instead of actually re-revealing anything,
        contrary to what this docstring already claimed. Re-showing them
        on the early-return path too (not just the fresh-confirm path
        below) is what makes that claim true."""
        if self._scenario_plan_confirmed:
            self._show_builder()
            return
        dialog = ScenarioPlanDialog(self)
        if dialog.exec() != QDialog.Accepted:
            # Leaves the window in an unambiguous state rather than
            # "Simulation Mode selected, builder still hidden".
            self._live_mode_button.setChecked(True)
            return
        self._scenario_plan = dialog.plan()
        self._scenario_plan_confirmed = True
        self._refresh_scenario_plan_label()
        self._show_builder()
        self._update_start_button_enabled()

    def _on_edit_plan_clicked(self) -> None:
        """Reopens ScenarioPlanDialog pre-filled with the currently
        confirmed plan, so counts can be raised (or lowered) any time
        after the first confirm instead of being locked in forever (user
        ask - see _edit_plan_button's own docstring). Already-placed
        counts (_scenario_plan_placed) are untouched either way - this
        only changes the target numbers the label checks them against."""
        dialog = ScenarioPlanDialog(self, initial_plan=self._scenario_plan)
        if dialog.exec() != QDialog.Accepted:
            return
        self._scenario_plan = dialog.plan()
        self._refresh_scenario_plan_label()

    def _on_emitter_placed_for_plan(self, kind) -> None:
        """MainWindow.emitter_marker_created fires once per brand-new
        emitter marker actually created, from whichever of the two real
        creation points that happens: MainWindow._on_emitter_added (the
        right-click/tree-drag/arm-then-click path, and Load Scenario's
        non-pattern restore, which calls that method directly) or
        MainWindow._on_pattern_start_requested (the Patterns tab, the
        tree's pattern entries, and Load Scenario's pattern-tagged route
        reconstruction, all of which create a new airborne emitter marker
        directly rather than going through MapPanel.emitter_added_
        requested at all - an earlier version of this checklist listened
        to that signal instead and silently never counted any
        pattern-created or loaded emitter). This is purely an
        informational counter: an emitter placed beyond, or outside, the
        plan is never blocked, just reflected in the label. It never
        decrements - removing a marker later (in either window, including
        after Live Mode hand-off) doesn't un-count it, since this is a
        session-only planning aid, not a live inventory."""
        self._scenario_plan_placed[kind] = self._scenario_plan_placed.get(kind, 0) + 1
        self._refresh_scenario_plan_label()

    def _refresh_scenario_plan_label(self) -> None:
        if not self._scenario_plan and not self._scenario_plan_placed:
            self._scenario_plan_label.setText("Scenario Plan: (none planned)")
            return
        # Planned kinds first (in plan order), then any kind placed
        # beyond the plan (see _on_emitter_placed_for_plan's docstring -
        # those placements are reflected here too, with a 0 plan count,
        # rather than silently dropped from the label).
        kinds = list(self._scenario_plan)
        kinds += [kind for kind in self._scenario_plan_placed if kind not in self._scenario_plan]
        parts = [
            f"{kind.display_name} {self._scenario_plan_placed.get(kind, 0)}/{self._scenario_plan.get(kind, 0)} placed"
            for kind in kinds
        ]
        self._scenario_plan_label.setText("Scenario Plan: " + " · ".join(parts))

    # -- mode selection ---------------------------------------------------

    def _on_live_mode_clicked(self) -> None:
        # MainWindow keeps this same controller for Live Mode - unfreeze
        # only, never stop it here (MainWindow._disconnect owns stopping).
        autopilot = self._main_window._autopilot
        if autopilot is not None:
            autopilot.set_full_freeze(False)
        self._open_main_window("live")

    def _on_start_scenario_clicked(self) -> None:
        autopilot = self._main_window._autopilot
        if autopilot is not None:
            # Same controller, same worker queue: reposition is queued
            # before the unfreeze, so it is sent first.
            lat, lon = self._map_panel.map_view.center_latlon()
            autopilot.reposition_aircraft(
                lat, lon, DEFAULT_START_ALTITUDE_FT, DEFAULT_START_HEADING_DEG, DEFAULT_START_SPEED_KT,
            )
            autopilot.set_full_freeze(False)
        self._open_main_window("simulation")

    def _open_main_window(self, mode: str) -> None:
        # Shows the one MainWindow built in __init__ - never constructs a
        # new one, so a second Start Scenario after reopening this window
        # just re-shows the same, already-connected instance.
        self._reclaim_map_panel_into_main_window()
        self._main_window.set_app_mode(mode)
        self._main_window.show()
        # While the readiness wait is still running (only reachable via
        # Live Mode - Start Scenario is disabled until it settles), the
        # poll itself calls auto_connect() once FlightGear answers.
        # Connecting now would only fail against a FlightGear that isn't
        # serving telnet yet. Once settled, this is either a no-op
        # (already connected) or one last try (the wait gave up / failed).
        if self._flightgear_settled:
            self._main_window.auto_connect()
        self._handing_off = True
        self.close()
        self._handing_off = False

    # -- borrowing MainWindow's MapPanel ----------------------------------
    #
    # MainWindow's MapPanel normally lives inside MainWindow's "Map"
    # _DockablePanel, appended to that panel's own QVBoxLayout right after
    # its header row (see _DockablePanel.__init__: header layout first,
    # then `layout.addWidget(panel, stretch=1)`). The _DockablePanel itself
    # is what moves between MainWindow's floating map window and its docked
    # splitter - the MapPanel never leaves it - so the dockable's layout is
    # the one fixed "home" to borrow from and return to, whichever of those
    # two places the dockable happens to be in. It is not inside any
    # QStackedWidget directly (MainWindow's _flight_view_stack holds the
    # map *page*, which holds the docked splitter, not the MapPanel), so
    # there is no stack index bookkeeping to fix up here.

    def reclaim_map_panel_into_setup_window(self) -> None:
        """Moves MainWindow's MapPanel out of MainWindow's "Map"
        _DockablePanel and into this window's body row. Called once from
        __init__, and again by MainWindow._on_reopen_setup_window before
        re-showing this window. No-op if this window already holds it."""
        if self._map_panel_borrowed:
            return
        self._main_window._map_dockable.layout().removeWidget(self._map_panel)
        self._body_row.addWidget(self._map_panel, stretch=1)
        self._map_panel_borrowed = True

    def _reclaim_map_panel_into_main_window(self) -> None:
        """Reverse of reclaim_map_panel_into_setup_window: puts the
        MapPanel back at the end of MainWindow's "Map" _DockablePanel
        layout (its original slot, right after the header row), with the
        same stretch=1 _DockablePanel.__init__ originally gave it. No-op if
        MainWindow already holds it."""
        if not self._map_panel_borrowed:
            return
        self._body_row.removeWidget(self._map_panel)
        self._main_window._map_dockable.layout().addWidget(self._map_panel, stretch=1)
        self._map_panel_borrowed = False

    def showEvent(self, event) -> None:
        """Pauses FlightGear whenever this window is shown with a live
        connection - the reopen case ("Scenario > Setup Window..."), or
        startup if FlightGear answered before the first show. A repeated
        freeze is a harmless, idempotent property write."""
        super().showEvent(event)
        autopilot = self._main_window._autopilot
        if autopilot is not None:
            autopilot.set_full_freeze(True)

    def closeEvent(self, event) -> None:
        """Handles this window being closed WITHOUT a mode hand-off (the
        title-bar X) - _open_main_window's own self.close() sets
        _handing_off first and is passed straight through.

        - MainWindow already visible (this window was reopened via
          "Scenario > Setup Window..."): hand the MapPanel back and
          unfreeze, i.e. the same as returning to the running scenario
          without moving the aircraft.
        - MainWindow never shown (closed at startup before picking a
          mode): MainWindow exists (built hidden in __init__) with a
          running FlightLogger thread, possibly the app's one
          AutopilotController (if FlightGear already answered), and the
          shared FlightGearLauncher. Qt would quit the app as soon as this
          last visible window closes without ever running MainWindow.
          closeEvent's cleanup. So the readiness wait is cancelled first
          (a late poll would build a new controller thread during exit),
          then MainWindow is closed explicitly. Its closeEvent's
          _disconnect() stops the controller and its force_stop() stops
          FlightGear. This window no longer owns a controller of its own,
          so there is nothing else to stop here."""
        if not self._handing_off:
            if self._main_window.isVisible():
                self._reclaim_map_panel_into_main_window()
                autopilot = self._main_window._autopilot
                if autopilot is not None:
                    autopilot.set_full_freeze(False)
            else:
                self.cancel_flightgear_readiness_wait()
                self._main_window.close()
        super().closeEvent(event)
