"""Launches FlightGear as a subprocess with FlightCore's connection flags
already baked in - the in-GUI equivalent of manually running
scripts/Launch-FlightGear-India.ps1 (see that script and README.md's
"Launching FlightGear" section for why each flag below exists).

FlightGear's own render window can additionally be embedded inside
FlightCore's window (see fgcore/gui/widgets/flightgear_view_container.py
and fgcore/launcher/window_embed.py) - embedding a foreign
GPU-rendering app's window in Qt this way has real prior art. This class
starts/stops the process, reports status, and polls for the render
window's handle once launched; the actual embedding lives in the two
files above.
"""

import gzip
import re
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
# set_render_window/resizeEvent, which explicitly drives this foreign
# (OpenSceneGraph-owned, not Qt-created) window's size rather than relying
# on Qt's automatic container resize, which doesn't reliably reach it.
# 1600x900 (16:9) is used as a better-looking starting point while
# FlightGear is loading, before that explicit resize takes over.
DEFAULT_GEOMETRY = "1600x900"

# FlightGear's frame-rate caps (/sim/frame-rate-throttle-hz). Uncapped it draws
# as fast as it can (61 fps measured) on the same GPU as the 3D View, which then
# waits its turn: an empty 3D globe took 38 ms a frame with FlightGear uncapped
# and 6 ms with it capped at 15 fps. FlightGear's flight model runs at its own
# fixed rate whatever the frame rate, so the cap does not change how it flies.
# It does pace FlightGear's telemetry and telnet replies (one round per frame),
# so the hidden cap stays at 20 fps rather than lower. MainWindow switches
# between the two as the FlightGear tab is shown or hidden; FlightGear starts
# with the hidden cap.
FRAME_CAP_SHOWN_HZ = 30
FRAME_CAP_HIDDEN_HZ = 20

# QProcess.terminate() asks nicely (WM_CLOSE on Windows); if fgfs.exe hasn't
# exited on its own after this long, kill() forces it. Checked via a
# non-blocking QTimer rather than QProcess.waitForFinished(), which would
# freeze the GUI thread for the whole wait.
_STOP_GRACE_PERIOD_MS = 5000

# How often to poll for the render window appearing, and how long to keep
# trying before giving up. Matches scenario_setup_window.py's own telnet
# readiness budget (_READINESS_GIVE_UP_SEC = 120s) rather than a shorter,
# independent guess: that module's own docstring already notes "a first
# FlightGear launch on this project's real setup (TerraSync scenery, a
# large airport) can take well over a minute" - the render window and the
# telnet server are two symptoms of the same slow first load, so giving up
# on one sooner than the other just moves the same failure earlier. A
# previous, shorter value here (90s) gave up on embedding before this kind
# of slow load finished, leaving FlightGear's window stuck separate for
# the rest of the session with no retry.
_RENDER_WINDOW_POLL_INTERVAL_MS = 1000
_RENDER_WINDOW_POLL_TIMEOUT_SEC = 120.0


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


def airport_known(fg_root: str, icao: str) -> bool | None:
    """Whether FlightGear's own airport database (FG_ROOT/Airports/
    apt.dat.gz) has this ICAO code as an airport, seaplane base or
    heliport header (row codes 1, 16, 17). FlightGear given an unknown
    --airport= doesn't fail: it logs "seems to be unknown" and starts at
    KSFO. FlightGear 2024.1's database has no VOBL (Kempegowda) for one;
    Bengaluru is VOBG (HAL). Returns None when apt.dat.gz can't be read,
    so the caller doesn't block a launch on a check it couldn't make.
    Reads the whole 100 MB file, about 0.2-0.5 s."""
    try:
        with gzip.open(Path(fg_root) / "Airports" / "apt.dat.gz", "rb") as f:
            data = f.read()
    except OSError:
        return None
    pattern = rb"^(?:1|16|17)[ \t]+\S+[ \t]+\S+[ \t]+\S+[ \t]+" + re.escape(icao.upper().encode()) + rb"\b"
    return re.search(pattern, data, re.MULTILINE) is not None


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
    offline_scenery: bool = False,
    start_point: tuple[float, float] | None = None,
    runway: str = "",
) -> list[str]:
    """Builds fgfs.exe's argument list - a pure function of its inputs, so
    it's directly testable without ever spawning a real process. Mirrors
    scripts/Launch-FlightGear-India.ps1's $fgArgs exactly: fg-root/airport/
    TerraSync, then the same --generic=/--telnet= flags
    fgcore/config.py's ConnectionSettings already describes, then the
    airborne-start flags. No --launcher flag is ever added (never was) -
    per window_embed.py's docstring, that's what makes FlightGear skip its
    own separate Qt launcher screen and go straight to the one render
    window we actually want to find, given a start location (--airport, or
    --lat/--lon for start_point) is always supplied.

    aircraft is omitted (not defaulted to c172p here) when blank, so
    FlightGear falls back to its own last-used-aircraft behavior exactly as
    it did before this flag existed - only pass one once the GUI's picker
    actually has a selection. aircraft_dir, when given, is passed as
    --fg-aircraft= (FlightGear appends it to the aircraft search path
    rather than replacing FG_ROOT's own Aircraft/ folder), letting a
    custom/downloaded aircraft installed outside FG_ROOT actually launch.

    emitter_feed_enabled adds a second --generic= flag (an "in" direction
    one, alongside the always-on "out" telemetry one) for the
    fast/experimental UDP emitter-position channel - see this function's
    own handling of it below.

    offline_scenery (the launcher's "Offline scenery only" box) starts
    FlightGear with its TerraSync downloader switched off, and adds the
    TerraSync folder to the scenery path with --fg-scenery= so the tiles
    already downloaded there (Tools > Terrain > Download Region Scenery)
    still load. Without it, FlightGear keeps retrying the scenery server
    when there's no network.

    start_point (lat, lon) starts FlightGear there, in the air at
    altitude_ft, vc_kt and heading_deg (a scenario's in-air start point),
    with --lat/--lon in place of --airport: FlightGear never loads at an
    airport first. Without it FlightGear starts at airport, on runway when
    one is given (blank lets FlightGear pick the active runway)."""
    if start_point is not None:
        location_args = [f"--lat={start_point[0]}", f"--lon={start_point[1]}"]
    else:
        location_args = [f"--airport={airport}"] + ([f"--runway={runway}"] if runway else [])
    if offline_scenery:
        scenery_args = ["--disable-terrasync"] + ([f"--fg-scenery={terrasync_dir}"] if terrasync_dir else [])
    else:
        scenery_args = ["--enable-terrasync", f"--terrasync-dir={terrasync_dir}"]
    args = [
        f"--fg-root={fg_root}",
        *location_args,
        *scenery_args,
        f"--generic=socket,out,{connection.telemetry_rate_hz},{connection.fg_host},"
        f"{connection.telemetry_udp_port},udp,telemetry",
        f"--telnet={connection.telnet_port}",
        f"--altitude={altitude_ft}",
        f"--vc={vc_kt}",
        f"--heading={heading_deg}",
        f"--geometry={geometry}",
        # FlightGear always starts in daylight: local noon at the start
        # point (or airport). A scenario start later sets the clock again, also to
        # noon (MainWindow._send_fg_clock).
        "--timeofday=noon",
        f"--prop:/sim/frame-rate-throttle-hz={FRAME_CAP_HIDDEN_HZ}",
    ]
    if aircraft_dir:
        args.append(f"--fg-aircraft={aircraft_dir}")
    if aircraft:
        args.append(f"--aircraft={aircraft}")
    if auto_start_engine:
        # /sim/presets/running is JSBSim's own documented FDM preset
        # property for starting with engine(s) already running instead of
        # cold-and-dark. Launch-time only, like the altitude/vc/heading
        # presets above; best-effort since not every aircraft's startup
        # logic honors it identically.
        args.append("--prop:/sim/presets/running=true")
    if emitter_chase_view_config_path:
        # "Enable emitter chase view" setting, off by default. --config=
        # merges a PropertyList XML file into the property tree exactly
        # like preferences.xml (see flightcore_emitter_view.xml's own
        # header comment) - this is what actually registers the new view
        # flightcore_emitters.nas's chase-target mirror and
        # AutopilotController.view_airborne_emitter() then drive.
        args.append(f"--config={emitter_chase_view_config_path}")
    if emitter_feed_enabled:
        # "Enable fast emitter position feed" setting, off by default
        # (EXPERIMENTAL, same as chase view above). Registers FlightGear's
        # generic-protocol INPUT reader bound to
        # flightcore_emitter_feed.xml (installed into FG_ROOT/Protocol/ by
        # "Install Emitter Control Script", same step that installs the
        # Nasal script) - see that XML file's own header comment for what
        # it does (a fire-and-forget UDP channel for emitter position
        # pushes, instead of a telnet round trip). Host field left blank -
        # only meaningful for the "out" direction telemetry's own
        # --generic= flag above (where to SEND to); "in" just listens on
        # the given port.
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
        self._render_window_hwnd: int | None = None
        self._render_window_timeout_reported = False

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
        offline_scenery: bool = False,
        start_point: tuple[float, float] | None = None,
        runway: str = "",
    ) -> None:
        """Starts fgfs.exe with build_launch_args' arguments (see there for
        start_point and runway). Does nothing while it is already running."""
        if self.is_running:
            return
        args = build_launch_args(
            fg_root, airport, terrasync_dir, connection, aircraft, aircraft_dir, altitude_ft, vc_kt, heading_deg,
            emitter_chase_view_config_path=emitter_chase_view_config_path,
            auto_start_engine=auto_start_engine,
            emitter_feed_enabled=emitter_feed_enabled,
            offline_scenery=offline_scenery,
            start_point=start_point,
            runway=runway,
        )
        self.status_changed.emit("Starting")
        self._process.start(fgfs_path, args)

    def stop(self) -> None:
        if not self.is_running:
            return
        self._render_window_timer.stop()
        self.status_changed.emit("Stopped")
        self._process.terminate()
        # self._process is the same QProcess instance reused across
        # launch()/stop() cycles, so this scheduled callback can't just
        # check `self.is_running` when it fires - that flag says nothing
        # about WHICH process it refers to. If FlightGear exits quickly
        # after terminate() and a new launch happens within the grace
        # window, `is_running` would be True again by the time this fires,
        # but for the brand-new process, not the one stop() was originally
        # called for - force-killing it would end a just-started
        # FlightGear a few seconds into loading. Capturing the OS pid
        # stop() was actually called for and comparing it when the timer
        # fires makes this specific to that one process - a new process
        # gets a new pid from the OS, so a relaunch in the meantime is
        # left alone.
        pid_at_stop = self._process.processId()
        QTimer.singleShot(_STOP_GRACE_PERIOD_MS, lambda: self._kill_if_still_running(pid_at_stop))

    def _kill_if_still_running(self, pid_expected: int) -> None:
        if self.is_running and self._process.processId() == pid_expected:
            self._process.kill()

    def force_stop(self) -> None:
        """Called from MainWindow.closeEvent so that closing FlightCore's
        own window also stops FlightGear, rather than leaving fgfs.exe
        running (or, once it notices its own window is gone, in an
        undefined state) in the background as an orphan process once
        FlightCore's telnet/UDP connections and logger tear down.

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
        # The window last handed out by render_window_found, and whether the
        # "not found" message was already shown for this launch.
        self._render_window_hwnd = None
        self._render_window_timeout_reported = False
        self._render_window_timer.start()

    def _poll_for_render_window(self) -> None:
        """Runs every _RENDER_WINDOW_POLL_INTERVAL_MS while FlightGear runs.
        While the window handed out last still exists there is nothing to
        do. Otherwise (none found yet, or FlightGear closed it) it looks for
        FlightGear's render window again and emits render_window_found for a
        new one. FlightGear 2024.1 opens a first render window, closes it a
        few seconds later and opens the real one (seen 2026-12-23: the
        first handle was already invalid when Qt tried to embed it), so
        stopping at the first window found left the real one outside
        FlightCore. If none is found within _RENDER_WINDOW_POLL_TIMEOUT_SEC
        the message below is shown once, and the search goes on."""
        if self._render_window_hwnd is not None and window_embed.window_exists(self._render_window_hwnd):
            return
        hwnd = window_embed.find_flightgear_render_window(self._process.processId())
        if hwnd is not None:
            self._render_window_hwnd = hwnd
            self.render_window_found.emit(hwnd)
            return
        if (self._render_window_hwnd is None and not self._render_window_timeout_reported
                and time.monotonic() > self._render_window_poll_deadline):
            self._render_window_timeout_reported = True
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
