"""Launches FlightGear as a subprocess with FlightCore's connection flags
already baked in - the in-GUI equivalent of manually running
scripts/Launch-FlightGear-India.ps1 (see that script and README.md's
"Launching FlightGear" section for why each flag below exists).

FlightGear's own render window can additionally be embedded inside
FlightCore's window (see fgcore/gui/widgets/flightgear_view_container.py
and fgcore/launcher/window_embed.py) - a prior session's research pass
concluded this wasn't possible; re-investigated properly and that
conclusion didn't hold up (real prior art exists for embedding a foreign
GPU-rendering app's window in Qt this way). This class starts/stops the
process, reports status, and polls for the render window's handle once
launched; the actual embedding lives in the two files above.
"""

import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from fgcore.config import ConnectionSettings
from fgcore.launcher import window_embed

# Matches the c172p's cold-and-dark KAP 140 self-test failure worked around
# in scripts/Launch-FlightGear-India.ps1 / README.md - starting airborne
# runs the aircraft's own startup logic (state_manager()) automatically
# instead of needing manual switch-flipping in the cockpit.
DEFAULT_START_ALTITUDE_FT = 3000.0
DEFAULT_START_SPEED_KT = 100.0
DEFAULT_START_HEADING_DEG = 270.0

# A predictable initial size before embedding takes over the actual sizing
# (Qt's own createWindowContainer docs recommend not grabbing a foreign
# window before it's fully sized/ready) - not the final size once embedded,
# just avoids an unpredictable initial geometry while FlightGear is still
# loading. See fgcore/gui/widgets/flightgear_view_container.py's
# set_render_window/resizeEvent (session 16) for why "not load-bearing"
# used to be an assumption, not something actually enforced - Qt's
# automatic container resize wasn't reliably reaching this specific foreign
# (OpenSceneGraph-owned, not Qt-created) window, which is what made the
# embedded view look "squeezed" report against the container's real size;
# that's now driven explicitly instead of assumed. Raised from 1280x720 to
# 1600x900 (still 16:9, a step up) as a better-looking starting point while
# FlightGear is loading, before the explicit resize takes over.
DEFAULT_GEOMETRY = "1600x900"

# QProcess.terminate() asks nicely (WM_CLOSE on Windows); if fgfs.exe hasn't
# exited on its own after this long, kill() forces it. Checked via a
# non-blocking QTimer rather than QProcess.waitForFinished(), which would
# freeze the GUI thread for the whole wait.
_STOP_GRACE_PERIOD_MS = 5000

# How often to poll for the render window appearing, and how long to keep
# trying before giving up - FlightGear takes 30-90s to load per this
# project's own prior sessions' launches, so this is deliberately generous
# rather than timing out during a normal-speed load.
_RENDER_WINDOW_POLL_INTERVAL_MS = 1000
_RENDER_WINDOW_POLL_TIMEOUT_SEC = 90.0


# Every *-set.xml under an aircraft's own folder is a launchable variant
# (e.g. Aircraft/c172p/ has c172p-set.xml, c172p-float-set.xml, ...) - the
# aircraft id --aircraft= wants is that filename with "-set.xml" stripped.
_AIRCRAFT_SET_SUFFIX = "-set.xml"


def discover_aircraft(fg_root: str, extra_dir: str = "") -> list[str]:
    """Scans <fg_root>/Aircraft/*/*-set.xml (mirroring how FlightGear's own
    launcher finds aircraft) plus, if given, a second folder in the same
    <extra_dir>/*/*-set.xml layout - so a custom/downloaded aircraft
    dropped outside FG_ROOT (extra_dir passed to fgfs.exe as
    --fg-aircraft=, which appends rather than replaces the search path)
    shows up in the picker too, not just whatever ships with FG_ROOT.
    Pure/side-effect-free path scan, so it's directly testable and safe to
    call from the GUI thread. Returns sorted, de-duplicated aircraft ids;
    empty list (not an error) if fg_root doesn't exist yet."""
    ids: set[str] = set()
    for base in (fg_root, extra_dir):
        if not base:
            continue
        aircraft_dir = Path(base) / "Aircraft" if Path(base).name != "Aircraft" else Path(base)
        if not aircraft_dir.is_dir():
            continue
        for set_xml in aircraft_dir.glob("*/*-set.xml"):
            ids.add(set_xml.name[: -len(_AIRCRAFT_SET_SUFFIX)])
    return sorted(ids)


def build_launch_args(
    fg_root: str,
    airport: str,
    terrasync_dir: str,
    connection: ConnectionSettings,
    aircraft: str = "",
    aircraft_dir: str = "",
    altitude_ft: float = DEFAULT_START_ALTITUDE_FT,
    vc_kt: float = DEFAULT_START_SPEED_KT,
    heading_deg: float = DEFAULT_START_HEADING_DEG,
    geometry: str = DEFAULT_GEOMETRY,
    emitter_chase_view_config_path: str = "",
    auto_start_engine: bool = False,
    emitter_feed_enabled: bool = False,
) -> list[str]:
    """Builds fgfs.exe's argument list - a pure function of its inputs, so
    it's directly testable without ever spawning a real process. Mirrors
    scripts/Launch-FlightGear-India.ps1's $fgArgs exactly: fg-root/airport/
    TerraSync, then the same --generic=/--telnet= flags
    fgcore/config.py's ConnectionSettings already describes, then the
    airborne-start flags. No --launcher flag is ever added (never was) -
    per window_embed.py's docstring, that's what makes FlightGear skip its
    own separate Qt launcher screen and go straight to the one render
    window we actually want to find, given --airport is always supplied.

    aircraft is omitted (not defaulted to c172p here) when blank, so
    FlightGear falls back to its own last-used-aircraft behavior exactly as
    it did before this flag existed - only pass one once the GUI's picker
    actually has a selection. aircraft_dir, when given, is passed as
    --fg-aircraft= (FlightGear appends it to the aircraft search path
    rather than replacing FG_ROOT's own Aircraft/ folder), letting a
    custom/downloaded aircraft installed outside FG_ROOT actually launch.

    emitter_feed_enabled (session 57) adds a second --generic= flag (an
    "in" direction one, alongside the always-on "out" telemetry one) for
    the fast/experimental UDP emitter-position channel - see this
    function's own handling of it below for the full story."""
    args = [
        f"--fg-root={fg_root}",
        f"--airport={airport}",
        "--enable-terrasync",
        f"--terrasync-dir={terrasync_dir}",
        f"--generic=socket,out,{connection.telemetry_rate_hz},{connection.fg_host},"
        f"{connection.telemetry_udp_port},udp,telemetry",
        f"--telnet={connection.telnet_port}",
        f"--altitude={altitude_ft}",
        f"--vc={vc_kt}",
        f"--heading={heading_deg}",
        f"--geometry={geometry}",
    ]
    if aircraft_dir:
        args.append(f"--fg-aircraft={aircraft_dir}")
    if aircraft:
        args.append(f"--aircraft={aircraft}")
    if auto_start_engine:
        # Session 37 - "auto start button for sut" - /sim/presets/running
        # is JSBSim's own documented FDM preset property for starting with
        # engine(s) already running instead of cold-and-dark (confirmed via
        # JSBSim/FlightGear docs, not guessed). Launch-time only, like the
        # altitude/vc/heading presets above; best-effort since not every
        # aircraft's startup logic honors it identically.
        args.append("--prop:/sim/presets/running=true")
    if emitter_chase_view_config_path:
        # Session 33/34 - "Enable emitter chase view" setting, off by
        # default. --config= merges a PropertyList XML file into the
        # property tree exactly like preferences.xml (confirmed FlightGear
        # behavior, not guessed - see flightcore_emitter_view.xml's own
        # header comment) - this is what actually registers the new
        # view flightcore_emitters.nas's chase-target mirror and
        # AutopilotController.view_airborne_emitter() then drive.
        args.append(f"--config={emitter_chase_view_config_path}")
    if emitter_feed_enabled:
        # Session 57 - "Enable fast emitter position feed" setting, off by
        # default (EXPERIMENTAL, same as chase view above - not yet
        # confirmed live). Registers FlightGear's generic-protocol INPUT
        # reader bound to flightcore_emitter_feed.xml (installed into
        # FG_ROOT/Protocol/ by "Install Emitter Control Script", same step
        # that installs the Nasal script) - see that XML file's own header
        # comment for why this exists and what it actually does (a
        # fire-and-forget UDP channel for emitter position pushes, instead
        # of a telnet round trip). Host field left blank - only meaningful
        # for the "out" direction telemetry's own --generic= flag above
        # uses (where to SEND to); "in" just listens on the given port.
        args.append(
            f"--generic=socket,in,{connection.emitter_feed_rate_hz},,"
            f"{connection.emitter_feed_udp_port},udp,flightcore_emitter_feed"
        )
    return args


class FlightGearLauncher(QObject):
    """Thin QProcess wrapper - launch()/stop() plus a status_changed signal
    the GUI can bind a status label to. Runs on the GUI thread (unlike
    AutopilotController's worker thread): QProcess itself is async/
    signal-driven, so nothing here blocks."""

    status_changed = Signal(str)  # "Not Running" / "Starting" / "Running" / "Stopped" / "Error"
    process_error = Signal(str)
    render_window_found = Signal(int)  # HWND, once window_embed locates it

    def __init__(self, parent=None):
        super().__init__(parent)
        self._process = QProcess(self)
        self._process.started.connect(self._on_started)
        self._process.errorOccurred.connect(self._on_error)
        self._process.finished.connect(self._on_finished)

        self._render_window_timer = QTimer(self)
        self._render_window_timer.setInterval(_RENDER_WINDOW_POLL_INTERVAL_MS)
        self._render_window_timer.timeout.connect(self._poll_for_render_window)
        self._render_window_poll_deadline = 0.0

    @property
    def is_running(self) -> bool:
        return self._process.state() != QProcess.NotRunning

    def launch(
        self,
        fgfs_path: str,
        fg_root: str,
        airport: str,
        terrasync_dir: str,
        connection: ConnectionSettings,
        aircraft: str = "",
        aircraft_dir: str = "",
        altitude_ft: float = DEFAULT_START_ALTITUDE_FT,
        vc_kt: float = DEFAULT_START_SPEED_KT,
        heading_deg: float = DEFAULT_START_HEADING_DEG,
        emitter_chase_view_config_path: str = "",
        auto_start_engine: bool = False,
        emitter_feed_enabled: bool = False,
    ) -> None:
        if self.is_running:
            return
        args = build_launch_args(
            fg_root, airport, terrasync_dir, connection, aircraft, aircraft_dir, altitude_ft, vc_kt, heading_deg,
            emitter_chase_view_config_path=emitter_chase_view_config_path,
            auto_start_engine=auto_start_engine,
            emitter_feed_enabled=emitter_feed_enabled,
        )
        self.status_changed.emit("Starting")
        self._process.start(fgfs_path, args)

    def stop(self) -> None:
        if not self.is_running:
            return
        self._render_window_timer.stop()
        self.status_changed.emit("Stopped")
        self._process.terminate()
        # Session 61 bug found by review: self._process is the same
        # QProcess instance reused across launch()/stop() cycles - this
        # scheduled callback used to only check `self.is_running` when it
        # fired, with no way to tell WHICH process that was. If FlightGear
        # actually exited quickly after terminate() and the user clicked
        # Launch again within the grace window, `is_running` would be
        # True again by the time this fires - but for the brand-new
        # process, not the one stop() was originally called for - so this
        # would force-kill a just-started FlightGear a few seconds into
        # loading, reported as an ordinary crash with no obvious cause.
        # Capturing the OS pid stop() was actually called for and
        # comparing it when the timer fires makes this specific to that
        # one process - a new process gets a new pid from the OS, so a
        # relaunch in the meantime is left alone.
        pid_at_stop = self._process.processId()
        QTimer.singleShot(_STOP_GRACE_PERIOD_MS, lambda: self._kill_if_still_running(pid_at_stop))

    def _kill_if_still_running(self, pid_expected: int) -> None:
        if self.is_running and self._process.processId() == pid_expected:
            self._process.kill()

    def force_stop(self) -> None:
        """Real live bug found this session ("doesnt exit correctly"):
        closing FlightCore's own window never stopped FlightGear at all -
        MainWindow.closeEvent only tore down the telnet/UDP connections
        and the logger, leaving fgfs.exe running (or, once it noticed its
        own window is gone, in an undefined state) in the background.
        Matches a class of incident already flagged once before (session
        24's orphan fgfs.exe, found independently of this fix) - a process
        that outlives what looked like a clean shutdown.

        Deliberately NOT just stop() (the in-app "Stop" button's graceful
        terminate()-then-kill()-after-5s): that 5-second fallback needs
        the Qt event loop to still be alive for its QTimer to ever fire,
        which app exit does not guarantee (MainWindow closing can end
        app.exec() immediately, with nothing left to run that timer).
        Separately, terminate() itself (WM_CLOSE on Windows) targets a
        real top-level window - once FlightGear's render window has been
        embedded (window_embed.strip_window_decorations +
        FlightGearViewContainer.set_render_window reparent it as a CHILD
        of FlightCore's own window and strip its title bar/system menu),
        there may be no top-level window of fgfs.exe's own left for
        terminate() to reach at all, independent of the timing issue.
        kill() (TerminateProcess on Windows) doesn't depend on window
        messaging in any way, so it's used directly here instead - blunt,
        but this is app-exit, not a moment to wait and hope."""
        self._render_window_timer.stop()
        if self.is_running:
            self._process.kill()

    def _on_started(self) -> None:
        self.status_changed.emit("Running")
        self._render_window_poll_deadline = time.monotonic() + _RENDER_WINDOW_POLL_TIMEOUT_SEC
        self._render_window_timer.start()

    def _poll_for_render_window(self) -> None:
        hwnd = window_embed.find_flightgear_render_window(self._process.processId())
        if hwnd is not None:
            self._render_window_timer.stop()
            self.render_window_found.emit(hwnd)
            return
        if time.monotonic() > self._render_window_poll_deadline:
            self._render_window_timer.stop()
            self.process_error.emit(
                "FlightGear's render window wasn't found within "
                f"{_RENDER_WINDOW_POLL_TIMEOUT_SEC:.0f}s of starting - it may still be "
                "loading (check its own window), or this FlightGear build's window class "
                "doesn't match what embedding expects. Use the Map/FlightGear View toggle "
                "to keep flying with FlightGear in its own window meanwhile."
            )

    def _on_finished(self, *_args) -> None:
        self._render_window_timer.stop()
        self.status_changed.emit("Not Running")

    def _on_error(self, _error: QProcess.ProcessError) -> None:
        self._render_window_timer.stop()
        self.status_changed.emit("Error")
        self.process_error.emit(self._process.errorString())
