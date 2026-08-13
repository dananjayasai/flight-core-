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
# via the Qt layout (Qt's own createWindowContainer docs recommend not
# grabbing a foreign window before it's fully sized/ready) - not load-
# bearing once embedded, just avoids an unpredictable initial geometry.
DEFAULT_GEOMETRY = "1280x720"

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


def build_launch_args(
    fg_root: str,
    airport: str,
    terrasync_dir: str,
    connection: ConnectionSettings,
    altitude_ft: float = DEFAULT_START_ALTITUDE_FT,
    vc_kt: float = DEFAULT_START_SPEED_KT,
    heading_deg: float = DEFAULT_START_HEADING_DEG,
    geometry: str = DEFAULT_GEOMETRY,
) -> list[str]:
    """Builds fgfs.exe's argument list - a pure function of its inputs, so
    it's directly testable without ever spawning a real process. Mirrors
    scripts/Launch-FlightGear-India.ps1's $fgArgs exactly: fg-root/airport/
    TerraSync, then the same --generic=/--telnet= flags
    fgcore/config.py's ConnectionSettings already describes, then the
    airborne-start flags. No --launcher flag is ever added (never was) -
    per window_embed.py's docstring, that's what makes FlightGear skip its
    own separate Qt launcher screen and go straight to the one render
    window we actually want to find, given --airport is always supplied."""
    return [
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
        altitude_ft: float = DEFAULT_START_ALTITUDE_FT,
        vc_kt: float = DEFAULT_START_SPEED_KT,
        heading_deg: float = DEFAULT_START_HEADING_DEG,
    ) -> None:
        if self.is_running:
            return
        args = build_launch_args(fg_root, airport, terrasync_dir, connection, altitude_ft, vc_kt, heading_deg)
        self.status_changed.emit("Starting")
        self._process.start(fgfs_path, args)

    def stop(self) -> None:
        if not self.is_running:
            return
        self._render_window_timer.stop()
        self.status_changed.emit("Stopped")
        self._process.terminate()
        QTimer.singleShot(_STOP_GRACE_PERIOD_MS, self._kill_if_still_running)

    def _kill_if_still_running(self) -> None:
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
