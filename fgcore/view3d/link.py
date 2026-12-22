"""The 3D viewer process and its connection (spec sections 4, 5 and 8).

ViewerLink listens on 127.0.0.1 at a port the OS picks, makes a random
one-time token, and starts the viewer with --port and --token (plus any
extra arguments). The viewer connects back and its first line must be
{"type": "ready", "token": <the token>, "hwnd": <int>, ...}; any other
connection or first line is closed. After that every line is one JSON
message: incoming ones are emitted as message(dict), outgoing ones are
written by send(dict).

Failures, all reported once:
- no valid ready within start_timeout_ms (15 s): failed("...did not
  answer within 15 s"), and the process is killed;
- the process can't start, or exits before ready: failed(reason);
- after ready, an exit nobody asked for: stopped(True) when it exited
  with code 0 (the user closed the viewer's own window, plan ruling 4),
  stopped(False) for anything else (crash, lost connection).
stop() sends quit and kills that one process if it is still alive after
quit_grace_ms (3 s); an asked-for stop emits nothing."""

import json
import logging
import secrets

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer, QTcpSocket

logger = logging.getLogger(__name__)

START_TIMEOUT_MS = 15000
QUIT_GRACE_MS = 3000
PROTOCOL_VERSION = "1"
# The longest line either side handles: a received line longer than this
# without a newline is not the protocol and is dropped, and send() refuses to
# write a longer one, because the viewer drops it too (kMaxPending, the same
# 4 MiB, in viewer3d/src/link.cpp Link::readLoop). Keep the two equal.
_MAX_LINE_BYTES = 4 * 1024 * 1024


def _disconnect_all(signal) -> None:
    """Disconnects every slot from a Qt signal; a signal with none is
    fine (PySide6 raises or warns for that case, depending on version)."""
    try:
        signal.disconnect()
    except (RuntimeError, TypeError):
        pass


class ViewerLink(QObject):
    """Owns one viewer process and its local TCP connection.

    Signals: ready(hwnd) once the viewer's valid ready line arrives;
    message(dict) for each later JSON line; failed(reason) when it never
    became ready; stopped(closed_by_user) for an unrequested exit after
    ready; exited() once the process has ended for ANY reason (after
    failed/stopped, and also after an exit that stop() asked for), so a
    caller that wants a new viewer right after stop() knows when start()
    is allowed again. Methods start/send/stop/stop_blocking drive it; running,
    is_ready and pid report its state."""

    ready = Signal(int)
    message = Signal(dict)
    failed = Signal(str)
    stopped = Signal(bool)
    exited = Signal()

    def __init__(self, command: list[str], start_timeout_ms: int = START_TIMEOUT_MS,
                 quit_grace_ms: int = QUIT_GRACE_MS, env: dict[str, str] | None = None, parent=None):
        """command is the program and its leading arguments ([fc3d.exe], or
        [python, fake_fc3d.py] in the checks); env adds environment
        variables for the viewer."""
        super().__init__(parent)
        self._command = list(command)
        self._start_timeout_ms = start_timeout_ms
        self._quit_grace_ms = quit_grace_ms
        self._env = dict(env or {})
        # Message types already warned about for holding NaN/infinity, or for
        # being longer than _MAX_LINE_BYTES (send()).
        self._warned_non_finite: set[str] = set()
        self._warned_too_long: set[str] = set()
        self._server: QTcpServer | None = None
        self._process: QProcess | None = None
        self._socket: QTcpSocket | None = None
        self._pending: dict[QTcpSocket, bytearray] = {}
        self._buffer = bytearray()
        self._token = ""
        self._is_ready = False
        self._stopping = False
        self._failed = False
        self._refused = False  # a connection without the right ready line was refused
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._on_start_timeout)
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._kill)

    @property
    def running(self) -> bool:
        """True while the viewer process exists."""
        return self._process is not None and self._process.state() != QProcess.NotRunning

    @property
    def is_ready(self) -> bool:
        """True from a valid ready line until the process ends."""
        return self._is_ready

    @property
    def pid(self) -> int:
        """The viewer's process id, 0 when there is none."""
        return int(self._process.processId()) if self._process is not None else 0

    def start(self, extra_args: list[str]) -> None:
        """Listens, makes the token and starts the viewer. Reports
        problems through failed(), never by raising (except when already
        running, a programming error)."""
        if self._process is not None:
            raise RuntimeError("ViewerLink.start: the viewer is already running")
        self._is_ready = self._stopping = self._failed = False
        self._refused = False
        self._buffer = bytearray()
        self._server = QTcpServer(self)
        if not self._server.listen(QHostAddress(QHostAddress.LocalHost), 0):
            reason = f"could not listen on 127.0.0.1: {self._server.errorString()}"
            self._server = None
            self.failed.emit(reason)
            return
        self._server.newConnection.connect(self._on_new_connection)
        self._token = secrets.token_hex(16)
        process = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        for key, value in self._env.items():
            environment.insert(key, value)
        process.setProcessEnvironment(environment)
        process.setStandardOutputFile(QProcess.nullDevice())
        process.setStandardErrorFile(QProcess.nullDevice())
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_process_error)
        self._process = process
        args = self._command[1:] + ["--port", str(self._server.serverPort()), "--token", self._token]
        args += list(extra_args)
        logger.info("3D View: starting %s on port %d", self._command[0], self._server.serverPort())
        process.start(self._command[0], args)
        self._start_timer.start(self._start_timeout_ms)

    def send(self, message: dict) -> bool:
        """Writes one compact JSON line to the viewer. False (nothing sent)
        before ready or after the connection is gone, or when the message
        holds a NaN or infinity: those have no JSON form (the viewer would
        reject the whole line), so it is refused here, logged once per
        message type, and never raises. A line longer than _MAX_LINE_BYTES
        is refused the same way (the viewer would drop it unread); callers
        mark a message as sent only when this returns True, so they try
        again with the next one."""
        if self._socket is None or not self._is_ready or self._socket.state() != QTcpSocket.ConnectedState:
            return False
        try:
            line = json.dumps(message, separators=(",", ":"), allow_nan=False) + "\n"
        except ValueError:
            kind = str(message.get("type"))
            if kind not in self._warned_non_finite:
                self._warned_non_finite.add(kind)
                logger.warning("3D View: not sending a %r message holding NaN or infinity", kind)
            return False
        data = line.encode("utf-8")
        if len(data) - 1 > _MAX_LINE_BYTES:  # the newline is not part of the line
            kind = str(message.get("type"))
            if kind not in self._warned_too_long:
                self._warned_too_long.add(kind)
                logger.warning("3D View: not sending a %r message of %d bytes, over the viewer's %d-byte line limit",
                               kind, len(data) - 1, _MAX_LINE_BYTES)
            return False
        self._socket.write(data)
        return True

    def stop(self) -> None:
        """Asks the viewer to quit, and kills that one process if it is
        still running after the quit grace period. Emits nothing."""
        if not self.running:
            self._close_network()
            return
        self._stopping = True
        self._start_timer.stop()
        if not self._is_ready:
            # No link yet, so there is nothing to send quit on: kill the
            # process at once. _on_finished stays silent because _stopping is set.
            self._kill()
            self._close_network()
            return
        if self.send({"type": "quit"}):
            self._socket.flush()
        self._kill_timer.start(self._quit_grace_ms)

    def stop_blocking(self) -> None:
        """stop(), then waits for the process to end, killing it after the
        grace period. For FlightCore's own shutdown, when no event loop
        will run afterwards."""
        if not self.running:
            self._close_network()
            return
        was_ready = self._is_ready
        self.stop()
        if self._socket is not None:
            self._socket.waitForBytesWritten(500)
        process = self._process
        # Killed before ready: it dies at once, so only a short wait is needed.
        if not process.waitForFinished(self._quit_grace_ms if was_ready else 2000):
            logger.warning("3D View: viewer (pid %d) ignored quit; killing it", self.pid)
            process.kill()
            process.waitForFinished(2000)

    # -- connection handling -----------------------------------------------

    def _on_new_connection(self) -> None:
        """Holds each new connection until its first line shows whether it
        is our viewer. Once one is accepted, any other is closed at once."""
        while self._server is not None and self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if self._is_ready:
                sock.abort()
                continue
            self._pending[sock] = bytearray()
            sock.readyRead.connect(lambda s=sock: self._on_pending_data(s))
            sock.disconnected.connect(lambda s=sock: self._pending.pop(s, None))

    def _on_pending_data(self, sock: QTcpSocket) -> None:
        """Checks a held connection's first line: a ready message with our
        token and an integer hwnd accepts it (and closes the server, so no
        one else can connect); anything else closes it."""
        buffer = self._pending.get(sock)
        if buffer is None or self._is_ready:
            return
        if self._stopping:
            # A stop was requested: never accept a viewer that is being killed.
            self._pending.pop(sock, None)
            sock.abort()
            return
        buffer += bytes(sock.readAll())
        if b"\n" not in buffer:
            if len(buffer) > _MAX_LINE_BYTES:
                self._pending.pop(sock, None)
                sock.abort()
            return
        line, _, rest = bytes(buffer).partition(b"\n")
        try:
            first = json.loads(line)
        except ValueError:
            first = None
        hwnd = first.get("hwnd") if isinstance(first, dict) else None
        if not (isinstance(first, dict) and first.get("type") == "ready" and first.get("token") == self._token
                and isinstance(hwnd, int) and not isinstance(hwnd, bool)):
            logger.warning("3D View: refused a connection without the right ready line")
            self._refused = True
            self._pending.pop(sock, None)
            sock.abort()
            return
        del self._pending[sock]
        _disconnect_all(sock.readyRead)
        for other in list(self._pending):
            other.abort()
        self._pending.clear()
        self._socket = sock
        self._buffer = bytearray(rest)
        sock.readyRead.connect(self._on_data)
        sock.disconnected.connect(self._on_socket_lost)
        self._server.close()
        self._is_ready = True
        self._start_timer.stop()
        if first.get("version") != PROTOCOL_VERSION:
            logger.warning("3D View: viewer speaks protocol %r, FlightCore %r", first.get("version"),
                           PROTOCOL_VERSION)
        logger.info("3D View: viewer ready (pid %d, window %#x)", self.pid, hwnd)
        self.ready.emit(hwnd)
        self._drain_lines()

    def _on_data(self) -> None:
        """Appends received bytes and emits every complete line."""
        if self._socket is None:
            return
        self._buffer += bytes(self._socket.readAll())
        self._drain_lines()

    def _drain_lines(self) -> None:
        """Emits message(dict) for each complete line holding a JSON object
        with a string type; logs and skips anything else."""
        while b"\n" in self._buffer:
            line, _, rest = bytes(self._buffer).partition(b"\n")
            self._buffer = bytearray(rest)
            try:
                message = json.loads(line)
            except ValueError:
                message = None
            if isinstance(message, dict) and isinstance(message.get("type"), str):
                self.message.emit(message)
            else:
                logger.warning("3D View: skipped a bad line from the viewer: %r", line[:200])
        if len(self._buffer) > _MAX_LINE_BYTES:
            logger.warning("3D View: dropped %d bytes without a line end", len(self._buffer))
            self._buffer = bytearray()

    def _on_socket_lost(self) -> None:
        """The connection closed. The viewer exits on its own when it
        loses the link; if it hasn't after the grace period, it is killed."""
        if self.running and not self._stopping:
            logger.warning("3D View: connection to the viewer lost")
            self._kill_timer.start(self._quit_grace_ms)

    # -- process handling ----------------------------------------------------

    def _on_start_timeout(self) -> None:
        """The start timer fired: if no valid ready line has arrived yet,
        report the failure and kill the process."""
        if not self._is_ready:
            reason = f"the viewer did not answer within {self._start_timeout_ms / 1000:g} s"
            if self._refused:
                reason += " (a connection with a wrong token was refused)"
            self._fail(reason)

    def _fail(self, reason: str) -> None:
        """Reports a failed start once, kills the process and closes the
        network side."""
        if self._failed:
            return
        self._failed = True
        self._stopping = True
        self._start_timer.stop()
        logger.error("3D View did not start: %s", reason)
        self._kill()
        self._close_network()
        self.failed.emit(reason)

    def _kill(self) -> None:
        """Kills our viewer process (only that one PID), if still running."""
        if self.running:
            logger.warning("3D View: killing viewer pid %d", self.pid)
            self._process.kill()

    def _on_process_error(self, error) -> None:
        """QProcess could not start the program at all (finished never
        comes for that case)."""
        if error == QProcess.FailedToStart:
            reason = f"could not start {self._command[0]}: {self._process.errorString()}"
            self._process = None
            self._fail(reason)

    def _on_finished(self, exit_code: int, exit_status) -> None:
        """The process ended: tidy up, then report it unless it was asked
        for or already reported."""
        self._kill_timer.stop()
        self._start_timer.stop()
        was_ready, asked, already_failed = self._is_ready, self._stopping, self._failed
        if self._socket is not None:
            # The viewer sends its final camera_pose right before it exits, and
            # Qt often reports the exit before that line's readyRead (during
            # stop_blocking no event loop runs at all). So wait briefly for
            # what the socket still holds, read it and emit its lines before
            # the socket is closed.
            self._socket.waitForReadyRead(100)
            if self._socket is not None:
                self._buffer += bytes(self._socket.readAll())
                self._drain_lines()
        self._close_network()
        if self._process is not None:
            self._process.deleteLater()
        self._process = None
        self._is_ready = False
        logger.info("3D View: viewer exited with code %d", exit_code)
        if not (asked or already_failed):
            if not was_ready:
                self._failed = True
                self.failed.emit(f"the viewer exited before it was ready (exit code {exit_code})")
            else:
                self.stopped.emit(exit_status == QProcess.NormalExit and exit_code == 0)
        # Last, after the process reference is cleared and failed/stopped
        # have been handled, so a slot may call start() from here.
        self.exited.emit()

    def _close_network(self) -> None:
        """Closes the server, the accepted connection and any held one."""
        for sock in list(self._pending):
            sock.abort()
        self._pending.clear()
        if self._socket is not None:
            _disconnect_all(self._socket.disconnected)
            self._socket.abort()
            self._socket.deleteLater()
            self._socket = None
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
