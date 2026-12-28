"""WelcomeWindow - FlightCore's startup window (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 1). It replaced the old
Live/Simulation mode chooser.

It owns the app's one FlightGearLauncher and one AppSettingsStore and
builds the one MainWindow (hidden), so there is a single FlightGear
process and a single settings connection. At startup it only checks
whether FlightGear is already running (and connects if so); otherwise it
launches FlightGear once a scenario is chosen, at that scenario's start
point (in the air, or on its runway), so FlightGear never loads at an
airport first. It runs the telnet readiness probe (see "When FlightGear
is ready" below) and shows a FlightGear status line.

Buttons: Create a Scenario (New Scenario wizard), Open a Scenario (file
picker on scenarios/), Recent scenarios (last 8; a missing file is
greyed out and removed when clicked), Quick Fly (Live Mode: an unsaved
scenario with only the SUT, started at the point the Quick Fly box asks
for, FlightGear unfrozen at once), How to Use
(progress/HOW_TO_USE.md in the default viewer) and Exit. Every scenario
choice hands off to MainWindow and hides this window. MainWindow's File >
Close Scenario shows it again (show_welcome).

A banner warns when the saved FlightGear home folder looks wrong
(fgcore.settings_store.fg_home_problem) and offers the default
%APPDATA%\\flightgear.org.

When FlightGear is ready: a probe connects to FlightGear's telnet port,
sends an empty line and waits for the reply (FlightGear's "/> " prompt).
A TCP connect alone isn't enough, because FlightGear opens its telnet
socket before its main loop services it. FlightGear 2024.1 sends nothing
on its own when a client connects (checked live 2026-12-23), so waiting
for a banner without sending anything never succeeds. The probe is asynchronous (QTcpSocket) so this
window stays responsive. It runs once at startup, before launching
anything, so an already-running FlightGear is used instead of starting a
second fgfs.exe; after a launch it repeats every _READINESS_POLL_INTERVAL_MS
until FlightGear answers or _READINESS_GIVE_UP_SEC passes. Once FlightGear
answers: MainWindow.auto_connect(), then pause it while this window is
showing."""

import logging
import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtNetwork import QTcpSocket
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QVBoxLayout, QWidget,
)

from fgcore.config import DEFAULT_SETTINGS
from fgcore.gui.icons import icon
from fgcore.gui.main_window import DB_PATH, SCENARIOS_DIR, MainWindow
from fgcore.gui.widgets.quick_fly_dialog import QuickFlyDialog
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.mapping.scenario_info import ScenarioInfo
from fgcore.settings_store import DEFAULT_FG_HOME_GUESS, AppSettingsStore, fg_home_problem

logger = logging.getLogger(__name__)

# How often the telnet-readiness probe retries after a launch, and when it
# gives up. 120s rather than a tighter limit: a first FlightGear launch on
# this project's real setup (TerraSync scenery, a large airport) can take
# well over a minute before its telnet server starts answering. Giving up
# isn't fatal: opening a scenario still calls auto_connect() once more.
_READINESS_POLL_INTERVAL_MS = 1000
_READINESS_GIVE_UP_SEC = 120.0
# How long a probe that got a TCP connection waits for the reply to its
# empty line (see the module docstring's "When FlightGear is ready") before
# counting that attempt as "not ready yet". Real FlightGear answers with
# its "/> " prompt once its main loop services the port (0.5 s measured).
_PROBE_GREETING_TIMEOUT_MS = 2000
# Statuses FlightGearLauncher.status_changed reports once the process is
# gone - the readiness wait for that process can never succeed after one.
_FLIGHTGEAR_GONE_STATUSES = ("Error", "Not Running", "Stopped")
# The user guide the How to Use button opens in the default viewer.
HOW_TO_USE_PATH = Path(__file__).resolve().parents[3] / "progress" / "HOW_TO_USE.md"
# Text colour of a recent-list entry whose file no longer exists.
_MISSING_COLOR = QColor("#4c5c6c")


class WelcomeWindow(QWidget):
    def __init__(self, parent=None, db_path=None, auto_launch: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Welcome to FlightCore")
        self.setMinimumSize(720, 460)
        resolved_db = db_path if db_path is not None else DB_PATH
        self._flightgear_launcher = FlightGearLauncher(self)
        self._settings_store = AppSettingsStore(resolved_db)
        self._main_window = MainWindow(
            flightgear_launcher=self._flightgear_launcher, settings_store=self._settings_store,
            welcome_window=self, db_path=resolved_db,
        )
        # -- FlightGear readiness state (see _start_telnet_probe) --------
        # True once the readiness question has an answer: FlightGear
        # answered, or it never will this time (not configured, didn't
        # start, stopped, or gave up). _hand_off only calls
        # MainWindow.auto_connect() itself once this is set; before that,
        # _on_flightgear_ready does it.
        self._flightgear_settled = False
        # True once the startup probe found no FlightGear running: the next
        # scenario choice (_hand_off) launches it, at that scenario's start
        # point (MainWindow._launch_location), instead of at an airport now.
        self._launch_on_hand_off = False
        # True only during the one startup probe that decides whether
        # FlightGear is already running (skip launching) or not (launch).
        self._checking_for_running_flightgear = False
        # The one probe connection in flight, or None. A poll tick is
        # skipped while one is still pending, so attempts never overlap.
        self._probe_socket: QTcpSocket | None = None
        # time.monotonic() value after which the readiness wait gives up.
        self._readiness_deadline = 0.0
        # Set from a recent-list click or Enter until the deferred open has
        # run, so one user action that Qt reports through both itemClicked
        # and itemActivated opens the scenario only once.
        self._recent_handling = False
        self._readiness_timer = QTimer(self)
        self._readiness_timer.setInterval(_READINESS_POLL_INTERVAL_MS)
        self._readiness_timer.timeout.connect(self._on_readiness_tick)
        self._probe_greeting_timer = QTimer(self)
        self._probe_greeting_timer.setSingleShot(True)
        self._probe_greeting_timer.setInterval(_PROBE_GREETING_TIMEOUT_MS)
        self._probe_greeting_timer.timeout.connect(self._on_probe_failed)
        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)

        self._build_ui()
        self._refresh_recent_list()
        self._refresh_fg_home_banner()
        if auto_launch:
            self._auto_launch_flightgear()
        else:
            self._status_label.setText("FlightGear: not started (auto-launch off)")

    @property
    def main_window(self) -> MainWindow:
        return self._main_window

    # -- layout ------------------------------------------------------------------

    def _build_ui(self) -> None:
        title = QLabel("FlightCore")
        title.setObjectName("welcomeTitle")
        subtitle = QLabel("Scenario workspace - FlightGear flies, FlightCore plans and analyses.")
        subtitle.setObjectName("welcomeSubtitle")

        self._banner = QFrame()
        self._banner.setObjectName("bannerWarning")
        self._banner_label = QLabel()
        self._banner_label.setWordWrap(True)
        self._use_default_home_button = QPushButton("Use the default folder")
        self._use_default_home_button.clicked.connect(self._on_use_default_fg_home)
        dismiss_button = QPushButton("Dismiss")
        dismiss_button.clicked.connect(self._banner.hide)
        banner_layout = QHBoxLayout(self._banner)
        banner_layout.setContentsMargins(8, 8, 8, 8)
        banner_layout.setSpacing(8)
        warning_icon = QLabel()
        warning_icon.setPixmap(icon("warning").pixmap(20, 20))
        banner_layout.addWidget(warning_icon)
        banner_layout.addWidget(self._banner_label, stretch=1)
        banner_layout.addWidget(self._use_default_home_button)
        banner_layout.addWidget(dismiss_button)

        actions = QVBoxLayout()
        actions.setSpacing(8)
        for text, icon_name, handler in (
            ("Create a Scenario...", "new", self._on_create_clicked),
            ("Open a Scenario...", "open", self._on_open_clicked),
            ("Quick Fly (Live Mode)", "aircraft", self._on_quick_fly_clicked),
            ("How to Use FlightCore", "help", self._on_help_clicked),
            ("Exit", "exit", self.close),
        ):
            button = QPushButton(icon(icon_name), text)
            button.setObjectName("welcomeAction")
            button.clicked.connect(handler)
            actions.addWidget(button)
        actions.addStretch(1)

        recent_title = QLabel("Recent scenarios")
        recent_title.setObjectName("pageTitle")
        self._recent_list = QListWidget()
        self._recent_list.setObjectName("recentScenarios")
        # Click opens a scenario; Enter (itemActivated) does too. Some
        # styles report one click through both signals, which
        # _on_recent_activated collapses into one open.
        self._recent_list.itemActivated.connect(self._on_recent_activated)
        self._recent_list.itemClicked.connect(self._on_recent_activated)
        recent_column = QVBoxLayout()
        recent_column.setSpacing(8)
        recent_column.addWidget(recent_title)
        recent_column.addWidget(self._recent_list, stretch=1)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(actions, stretch=1)
        body.addLayout(recent_column, stretch=1)

        self._status_label = QLabel("FlightGear: checking...")
        self._status_label.setObjectName("apLiveReadout")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 16)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._banner)
        layout.addLayout(body, stretch=1)
        layout.addWidget(self._status_label)

    def _refresh_recent_list(self) -> None:
        """Lists the stored recent scenarios. A file that no longer exists
        is greyed out with "(missing)"; activating it removes it."""
        self._recent_list.clear()
        for path in self._settings_store.get_recent_scenarios():
            exists = os.path.exists(path)
            item = QListWidgetItem(icon("scenario"), Path(path).stem + ("" if exists else "  (missing)"))
            item.setToolTip(path)
            item.setData(Qt.UserRole, path)
            if not exists:
                item.setForeground(_MISSING_COLOR)
            self._recent_list.addItem(item)
        if self._recent_list.count() == 0:
            placeholder = QListWidgetItem("No recent scenarios yet")
            placeholder.setFlags(Qt.NoItemFlags)
            self._recent_list.addItem(placeholder)

    def _refresh_fg_home_banner(self) -> None:
        """Shows the warning banner when the saved FlightGear home folder
        looks wrong (fg_home_problem), with a button to switch to the
        default folder when that one is valid; hides it otherwise."""
        problem = fg_home_problem(self._settings_store.get_fg_home_path())
        if problem is None:
            self._banner.hide()
            return
        default_ok = bool(DEFAULT_FG_HOME_GUESS) and fg_home_problem(DEFAULT_FG_HOME_GUESS) is None
        self._banner_label.setText(
            problem + (f" The default is {DEFAULT_FG_HOME_GUESS}." if default_ok else
                       " Set it in Scenario Properties > FlightGear.")
        )
        self._use_default_home_button.setVisible(default_ok)
        self._banner.show()

    def _on_use_default_fg_home(self) -> None:
        """Banner button: saves the default FlightGear home folder, shows it
        in the FlightGear home field (Scenario Properties > FlightGear) and
        re-checks the banner."""
        self._settings_store.set_fg_home_path(DEFAULT_FG_HOME_GUESS)
        self._main_window._emitters_panel.set_fg_home_path(DEFAULT_FG_HOME_GUESS)
        self._refresh_fg_home_banner()

    def show_welcome(self) -> None:
        """Shown at startup and again by MainWindow.close_scenario."""
        self._refresh_recent_list()
        self._refresh_fg_home_banner()
        self.show()
        self.raise_()
        self.activateWindow()

    # -- scenario choices --------------------------------------------------------

    def _on_create_clicked(self) -> None:
        dialog = self._main_window.build_new_scenario_dialog()
        dialog.setParent(self, dialog.windowFlags())
        if dialog.exec() == QDialog.Accepted:
            self._create_scenario(dialog.scenario_info())

    def _create_scenario(self, info: ScenarioInfo) -> bool:
        """Starts the scenario the New Scenario wizard described. Returns
        False and stays on this window if the file couldn't be written."""
        if not self._main_window.start_new_scenario(info):
            return False
        self._hand_off()
        return True

    def _on_open_clicked(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Open Scenario", str(SCENARIOS_DIR), "FlightCore scenarios (*.json)"
        )
        if path:
            self._open_path(path)

    def _open_path(self, path: str) -> bool:
        """Opens a scenario file in MainWindow and hands off to it. Returns
        False and stays on this window if the file couldn't be opened."""
        if not self._main_window.open_scenario_file(path):
            return False
        self._hand_off()
        return True

    def _on_recent_activated(self, item: QListWidgetItem) -> None:
        """A recent-list entry was clicked or activated. Only the entry's
        path string is read here; the real work, _open_recent_path, is
        deferred with a zero-delay timer. One user action can arrive twice
        (click plus activate), and the second signal finds the pending flag
        set and does nothing. Deferring also means no list item is touched
        after the work has rebuilt the list, even if a message box runs a
        nested event loop."""
        if self._recent_handling:
            return
        path = item.data(Qt.UserRole)
        if not path:
            return
        self._recent_handling = True
        QTimer.singleShot(0, lambda: self._open_recent_path(path))

    def _open_recent_path(self, path: str) -> None:
        """Opens a recent scenario, or reports a missing file and removes it
        from the recent list. Clears the pending flag when done."""
        try:
            self._open_recent_path_now(path)
        finally:
            self._recent_handling = False

    def _open_recent_path_now(self, path: str) -> None:
        """The work of _open_recent_path, without the flag handling."""
        if not os.path.exists(path):
            QMessageBox.information(
                self, "Scenario not found", f"{path}\n\nno longer exists. It has been removed from the recent list."
            )
            self._settings_store.remove_recent_scenario(path)
            self._refresh_recent_list()
            return
        self._open_path(path)

    def _on_quick_fly_clicked(self) -> None:
        """Quick Fly: asks where to start (pre-filled with last time's start
        point, else the map centre), saves it for next time and starts there."""
        lat, lon = self._main_window._map_panel.map_view.center_latlon()
        dialog = QuickFlyDialog(self._settings_store.get_quick_fly_start(), lat, lon, self)
        if dialog.exec() != QDialog.Accepted:
            return
        self._settings_store.set_quick_fly_start(dialog.start_dict())
        self._main_window.start_quick_fly(dialog.start_position())
        self._hand_off()

    def _on_help_clicked(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(HOW_TO_USE_PATH)))

    def _hand_off(self) -> None:
        """Shows the workspace and hides this window. With no FlightGear
        running yet (_launch_on_hand_off), launches it now, at the chosen
        scenario's start point, and waits for it to be ready. Otherwise
        connects to FlightGear now if the readiness wait already finished;
        while it is still running, its own _on_flightgear_ready connects."""
        logger.info("Welcome hand-off (FlightGear readiness settled: %s)", self._flightgear_settled)
        self._main_window.show()
        self.hide()
        if self._launch_on_hand_off:
            self._launch_on_hand_off = False
            self._launch_flightgear_via_main_window()
        elif self._flightgear_settled:
            self._main_window.auto_connect()

    # -- FlightGear auto-launch, readiness wait, pause --

    def _auto_launch_flightgear(self) -> None:
        """Startup: probe once for an already-running FlightGear. The
        launch decision happens in _on_probe_result once that probe
        answers."""
        self._status_label.setText("Checking whether FlightGear is already running...")
        self._checking_for_running_flightgear = True
        self._start_telnet_probe()

    def _launch_flightgear_via_main_window(self) -> None:
        """Launches FlightGear through MainWindow._on_flightgear_launch_
        requested, the FlightGear tile's own Launch handler, so the launch
        is exactly that tile's: aircraft, custom aircraft folder,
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
                "FlightGear isn't configured yet (fgfs.exe/FG_ROOT) - set it in Scenario Properties > "
                "FlightGear, then use Launch on the FlightGear tile."
            )
            self._settle_flightgear(ready=False)
            return
        self._main_window._on_flightgear_launch_requested()
        if not self._flightgear_launcher.is_running:
            # The handler returned before launching (e.g. it couldn't
            # create the TerraSync folder, and showed its own error
            # dialog), or the process failed to start at once.
            self._status_label.setText(
                "FlightGear didn't start - you can launch it later from the FlightGear tile."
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
            logger.warning("FlightGear readiness wait gave up after %.0f s", _READINESS_GIVE_UP_SEC)
            self.cancel_flightgear_readiness_wait()
            self._status_label.setText(
                f"FlightGear didn't answer within {_READINESS_GIVE_UP_SEC:.0f}s - it may still be loading. "
                "Use Connect in the status bar once it's up."
            )
            self._settle_flightgear(ready=False)
            return
        self._start_telnet_probe()

    def _start_telnet_probe(self) -> None:
        """One readiness attempt: an async TCP connect to FlightGear's
        telnet port (DEFAULT_SETTINGS' host/port, the same values the
        auto-launch passes to FlightGear and MainWindow's connection settings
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
        # TCP is up; send an empty line, which FlightGear answers with its
        # "/> " prompt, and give it _PROBE_GREETING_TIMEOUT_MS to reply
        # (readyRead -> _on_probe_greeting) before this attempt counts as
        # "not ready yet" (_on_probe_failed).
        self._probe_socket.write(b"\r\n")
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
        logger.info("FlightGear telnet probe: %s", "answering" if answering else "not answering")
        if self._checking_for_running_flightgear:
            self._checking_for_running_flightgear = False
            if answering:
                # Already running (started by hand or by a script) - don't
                # spawn a second fgfs.exe, just connect to this one.
                self._status_label.setText("FlightGear is already running - connecting to it...")
                self._on_flightgear_ready()
            elif self.isVisible():
                # Not running: FlightGear starts with the scenario, at its
                # start point, rather than at an airport now.
                self._launch_on_hand_off = True
                self._status_label.setText("FlightGear starts when you open a scenario, at its start point.")
            else:
                # A scenario was already chosen while this probe ran.
                self._launch_flightgear_via_main_window()
            return
        if answering and self._readiness_timer.isActive():
            self._readiness_timer.stop()
            self._on_flightgear_ready()

    def _on_flightgear_ready(self) -> None:
        """FlightGear's telnet server is answering. Builds the app's one
        AutopilotController (MainWindow.auto_connect - its connect now
        succeeds because the port is really being served), then pauses
        FlightGear until a scenario starts. The pause is only sent while
        this window is on screen: if the user already picked a scenario
        while FlightGear was still loading, this window is hidden and
        nothing should pause. showEvent sends it when this window is
        shown (startup, Close Scenario)."""
        logger.info("FlightGear is ready; connecting")
        self._main_window.auto_connect()
        autopilot = self._main_window._autopilot
        if self.isVisible():
            if autopilot is not None:
                autopilot.set_paused(True)
            self._status_label.setText(
                "FlightGear is ready (paused until a scenario starts)."
            )
        else:
            self._status_label.setText("FlightGear is ready.")
        self._settle_flightgear(ready=True)

    def _settle_flightgear(self, ready: bool) -> None:
        """Records that the readiness question has an answer (see
        _flightgear_settled), so _hand_off connects by itself from now on.
        ready says whether FlightGear answered; nothing here needs it, but
        every call site states the outcome."""
        self._flightgear_settled = True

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
                f"FlightGear stopped before it was ready ({status}) - launch it again from the FlightGear tile."
            )
            self._settle_flightgear(ready=False)
            return
        if waiting:
            self._status_label.setText(f"FlightGear: {status} - waiting for it to finish loading...")
        else:
            self._status_label.setText(f"FlightGear: {status}")

    def showEvent(self, event) -> None:
        """Pauses FlightGear whenever the Welcome window is shown with a live
        connection (startup, or after Close Scenario). Pausing again is a
        harmless repeat."""
        super().showEvent(event)
        autopilot = self._main_window._autopilot
        if autopilot is not None:
            autopilot.set_paused(True)

    def closeEvent(self, event) -> None:
        """Exit or the title-bar X while no scenario is open: MainWindow was
        built hidden and owns the logger thread, the controller and the
        FlightGear process, and Qt would quit without running its
        closeEvent. So the readiness wait is cancelled first (a late poll
        would build a new controller thread during exit), then MainWindow
        is closed explicitly; its closeEvent stops FlightGear. Hiding for a
        hand-off never reaches here (hide() isn't close())."""
        if not self._main_window.isVisible():
            self.cancel_flightgear_readiness_wait()
            if not self._main_window.close():
                # The user cancelled MainWindow's unsaved-changes prompt (or
                # it otherwise refused to close), so the app must not exit
                # without MainWindow's teardown.
                event.ignore()
                return
        super().closeEvent(event)
