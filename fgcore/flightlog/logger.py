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
        if not self._thread.wait(2000):
            # Session 61 - found by review: this return value (False if
            # the thread hasn't actually finished within the timeout - a
            # large pending flush against a slow disk, say) used to be
            # silently discarded. Callers (MainWindow.closeEvent) proceed
            # to close the marker store and force-stop FlightGear right
            # after this returns either way - surfaced here so that if a
            # session's ended_at/last samples ever go missing on a
            # slow-disk shutdown, there's a real diagnostic trail instead
            # of a silent gap.
            self.error.emit(
                "Flight logger did not shut down within 2s - a pending write may not have finished."
            )

    def start_session(self, name: str) -> None:
        self._queue.put(("start_session", name))

    def end_session(self) -> None:
        self._queue.put(("end_session", None))

    def log_sample(self, sample: TelemetrySample) -> None:
        self._queue.put(("sample", sample))

    def log_emitter_snapshot(self, wall_time: float, entries: list[dict]) -> None:
        """entries: list of {"marker_id", "kind", "name", "lat", "lon",
        "altitude_ft", "heading_deg", "speed_kt", "bank_deg", "pitch_deg",
        "vertical_speed_fps"} dicts - one snapshot of every currently-
        placed emitter, called unconditionally (like log_sample)
        regardless of whether a session is actually being logged right
        now - silently dropped below if not, same as an ordinary
        telemetry sample would be. See MainWindow._log_emitter_snapshot
        for the call site (the airborne-emitter tick, ~4Hz). bank_deg
        added session 33 - fgcore.mapping.emitters.compute_bank_deg's
        coordinated-turn bank angle, 0 for anything not currently turning
        (including every non-airborne emitter kind). pitch_deg/vertical_
        speed_fps added session 62/63 - step_altitude_ft_toward's real
        climb/descent rate and compute_pitch_deg's derived angle from it,
        same "0 for anything not doing that" rule."""
        self._queue.put(("emitter_snapshot", (wall_time, entries)))

    def log_pattern_event(
        self,
        wall_time: float,
        marker_id: int | None,
        source_name: str,
        pattern_kind: str,
        dims_text: str | None,
        event: str,
    ) -> None:
        """A pattern starting or stopping, for the SUT (marker_id=None) or
        a specific airborne emitter (session 60 - see database.py's
        pattern_events table for why this exists). Written immediately by
        _run below rather than buffered with the sample/emitter_snapshot
        batches - see insert_pattern_event's own docstring."""
        self._queue.put(("pattern_event", (wall_time, marker_id, source_name, pattern_kind, dims_text, event)))

    def _run(self) -> None:
        try:
            conn = database.connect(self._db_path)
        except Exception as exc:  # noqa: BLE001 - report any DB open failure to the GUI
            self.error.emit(f"Could not open log database '{self._db_path}': {exc}")
            return

        session_id: int | None = None
        buffer: list[TelemetrySample] = []
        emitter_buffer: list[tuple] = []
        last_flush = time.monotonic()

        def flush() -> None:
            nonlocal buffer, emitter_buffer, last_flush
            if session_id is not None:
                if buffer:
                    database.insert_samples(conn, session_id, buffer)
                if emitter_buffer:
                    database.insert_emitter_samples(conn, session_id, emitter_buffer)
            buffer = []
            emitter_buffer = []
            last_flush = time.monotonic()

        while True:
            try:
                item = self._queue.get(timeout=0.25)
            except queue.Empty:
                item = None

            if item is _STOP:
                # Session 61 bug found by review: a failure in this final
                # flush/end_session (e.g. the disk filled up, or a locked
                # WAL file) used to propagate straight out of _run and
                # silently kill the thread - conn.close() below never ran,
                # and nothing ever told the GUI why. Reported instead of
                # left to crash the thread; still breaks out either way
                # since there's nothing left queued for a dead session.
                try:
                    flush()
                    if session_id is not None:
                        database.end_session(conn, session_id, time.time())
                except Exception as exc:  # noqa: BLE001 - see comment above
                    self.error.emit(f"Error finishing flight log session: {exc}")
                break

            if item is not None:
                kind, payload = item
                # Session 61 bug found by review: every branch below used
                # to run unguarded - any exception raised by a real DB
                # write (disk full, a locked file, any other write
                # failure) propagated straight out of _run and silently
                # killed this whole background thread. The GUI kept
                # showing "Logging session #N..." forever (no session_
                # ended ever fired), Stop just re-queued a _STOP nothing
                # was left running to process, and nothing ever reached
                # the user's Console via the `error` signal - exactly the
                # "exception in a background thread silently kills it"
                # class of bug. Now reported AND the loop keeps running
                # (dropping just this one item, not the whole logger) -
                # matches how the initial database.connect() failure just
                # above already reports rather than crashing.
                try:
                    if kind == "start_session":
                        flush()
                        if session_id is not None:
                            # Session 61 bug found by review: a second
                            # start_session while one was already open
                            # (e.g. a double-click on Start Logging before
                            # the GUI's own button got disabled) used to
                            # silently abandon the first session with
                            # ended_at left NULL forever - end_session's
                            # own sibling branch already guards this same
                            # case, this one just never did. Auto-ends the
                            # still-open one first so every session this
                            # logger ever creates gets a real ended_at.
                            database.end_session(conn, session_id, time.time())
                            self.session_ended.emit(session_id)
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
                    elif kind == "emitter_snapshot":
                        if session_id is not None:
                            wall_time, entries = payload
                            emitter_buffer.extend(
                                (
                                    wall_time, entry["marker_id"], entry["kind"], entry["name"],
                                    entry["lat"], entry["lon"], entry["altitude_ft"],
                                    entry["heading_deg"], entry["speed_kt"], entry.get("bank_deg", 0.0),
                                    entry.get("pitch_deg", 0.0), entry.get("vertical_speed_fps", 0.0),
                                )
                                for entry in entries
                            )
                    elif kind == "pattern_event":
                        if session_id is not None:
                            wall_time, marker_id, source_name, pattern_kind, dims_text, event = payload
                            database.insert_pattern_event(
                                conn, session_id, wall_time, marker_id, source_name, pattern_kind, dims_text, event
                            )
                except Exception as exc:  # noqa: BLE001 - see comment above
                    self.error.emit(f"Flight log write failed ({kind}): {exc}")

            try:
                if (buffer or emitter_buffer) and (
                    len(buffer) >= _FLUSH_SIZE
                    or len(emitter_buffer) >= _FLUSH_SIZE
                    or time.monotonic() - last_flush >= _FLUSH_INTERVAL_SEC
                ):
                    flush()
            except Exception as exc:  # noqa: BLE001 - see comment above
                self.error.emit(f"Flight log periodic flush failed: {exc}")

        conn.close()
