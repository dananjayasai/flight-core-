"""UDP receiver for FlightGear's Generic Protocol telemetry stream.

Runs as a QObject moved to a QThread (see start()) so parsing never blocks
the GUI event loop. New samples are emitted via the `sample_received`
signal; the receive loop wakes up periodically (socket timeout) purely so
it can notice `stop()` being called - it does not busy-wait.
"""

import logging
import socket
import time

from PySide6.QtCore import QObject, QThread, Signal

from fgcore.models.telemetry import TelemetrySample

logger = logging.getLogger(__name__)

_POLL_TIMEOUT_SEC = 0.5


class UdpTelemetryWorker(QObject):
    sample_received = Signal(TelemetrySample)
    error = Signal(str)
    status = Signal(str)

    def __init__(self, host: str, port: int):
        super().__init__()
        self._host = host
        self._port = port
        self._sock: socket.socket | None = None
        self._stop_requested = False

    def run(self) -> None:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.settimeout(_POLL_TIMEOUT_SEC)
            self._sock.bind((self._host, self._port))
        except OSError as exc:
            # self._sock is already a real OS socket handle by the time
            # bind() can fail (e.g. WinError 10048 "address already in
            # use" - a lingering previous FlightCore/fgfs process still
            # holding the port, or two instances started at once), so it
            # must be closed explicitly here rather than left for Python's
            # GC to eventually finalize - otherwise every reconnect
            # attempt after a failed bind leaks another handle.
            if self._sock is not None:
                self._sock.close()
                self._sock = None
            self.error.emit(f"Could not bind UDP {self._host}:{self._port} - {exc}")
            return

        self.status.emit(f"Listening for telemetry on {self._host}:{self._port}")

        while not self._stop_requested:
            try:
                data, _addr = self._sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break

            received_at = time.time()
            for line in data.decode("ascii", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    sample = TelemetrySample.from_csv_line(line, received_at)
                except ValueError as exc:
                    self.error.emit(f"Malformed telemetry packet: {exc}")
                    continue
                self.sample_received.emit(sample)

        self._sock.close()
        self.status.emit("Telemetry receiver stopped")

    def stop(self) -> None:
        self._stop_requested = True


class UdpTelemetryReceiver(QObject):
    """Owns the worker + QThread lifecycle; this is what the GUI talks to."""

    sample_received = Signal(TelemetrySample)
    error = Signal(str)
    status = Signal(str)

    def __init__(self, host: str, port: int, parent: QObject | None = None):
        super().__init__(parent)
        self._thread = QThread()
        self._worker = UdpTelemetryWorker(host, port)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.sample_received.connect(self.sample_received)
        self._worker.error.connect(self.error)
        self._worker.status.connect(self.status)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._worker.stop()
        self._thread.quit()
        if not self._thread.wait(2000):
            logger.error("UDP telemetry thread didn't stop within 2 s")
