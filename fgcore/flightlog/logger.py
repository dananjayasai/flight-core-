"""Background SQLite writer for telemetry samples.

Samples arrive at up to telemetry_rate_hz (see config.py) and are queued
from the GUI thread via log_sample(); a dedicated worker thread batches
them into the database every second (or every FLUSH_SIZE samples,
whichever comes first) so disk I/O never stalls telemetry processing or
the UI.
"""

import queue
import time

from PySide6.QtCore import QObject, QThread, Signal

from fgcore.flightlog import database
from fgcore.models.telemetry import TelemetrySample

_STOP = object()
_FLUSH_INTERVAL_SEC = 1.0
_FLUSH_SIZE = 50


class FlightLogger(QObject):
    session_started = Signal(int, str)
    session_ended = Signal(int)
    error = Signal(str)

    def __init__(self, db_path: str):
        # No QObject parent: moveToThread() requires this object to be parentless.
        super().__init__()
        self._db_path = db_path
        self._queue: "queue.Queue" = queue.Queue()
        self._thread = QThread()
        self.moveToThread(self._thread)
        self._thread.started.connect(self._run)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(_STOP)
        self._thread.quit()
        self._thread.wait(2000)

    def start_session(self, name: str) -> None:
        self._queue.put(("start_session", name))

    def end_session(self) -> None:
        self._queue.put(("end_session", None))

    def log_sample(self, sample: TelemetrySample) -> None:
        self._queue.put(("sample", sample))

    def _run(self) -> None:
        try:
            conn = database.connect(self._db_path)
        except Exception as exc:  # noqa: BLE001 - report any DB open failure to the GUI
            self.error.emit(f"Could not open log database '{self._db_path}': {exc}")
            return

        session_id: int | None = None
        buffer: list[TelemetrySample] = []
        last_flush = time.monotonic()

        def flush() -> None:
            nonlocal buffer, last_flush
            if buffer and session_id is not None:
                database.insert_samples(conn, session_id, buffer)
            buffer = []
            last_flush = time.monotonic()

        while True:
            try:
                item = self._queue.get(timeout=0.25)
            except queue.Empty:
                item = None

            if item is _STOP:
                flush()
                if session_id is not None:
                    database.end_session(conn, session_id, time.time())
                break

            if item is not None:
                kind, payload = item
                if kind == "start_session":
                    flush()
                    session_id = database.start_session(conn, payload, time.time())
                    self.session_started.emit(session_id, payload)
                elif kind == "end_session":
                    flush()
                    if session_id is not None:
                        database.end_session(conn, session_id, time.time())
                        self.session_ended.emit(session_id)
                        session_id = None
                elif kind == "sample":
                    if session_id is not None:
                        buffer.append(payload)

            if buffer and (
                len(buffer) >= _FLUSH_SIZE
                or time.monotonic() - last_flush >= _FLUSH_INTERVAL_SEC
            ):
                flush()

        conn.close()
