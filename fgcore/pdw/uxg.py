"""The UXG link (PDW live stream spec 2.2): FlightCore talks to a Keysight
N5193A UXG directly, SCPI on port 5025 and raw 28-byte PDWs on TCP port
5033, through Jaitra RF Studio's own modules, imported from RF Studio's
folder (never copied). Qt-free.

The UXG starts its stream clock at the play trigger (*TRG) and plays every
PDW at its time stamp; a PDW that arrives after its time stamp is thrown
away with error +714. So every pulse is scheduled `lead` seconds after its
scenario time: PDW start = lead + (toa - T0), T0 being the scenario time
at *TRG. A sender thread writes the PDWs; a pulse whose play time has
already passed on the PC clock (corrected by the drift check) is counted
late and never sent.
"""
from __future__ import annotations

import importlib
import queue
import re
import sys
import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from fgcore.pdw.pulses import PS_PER_S

# The RF Studio names FlightCore uses, per module; load_rf_studio checks
# each exists so a changed RF Studio fails with a clear message, not later.
REQUIRED_NAMES = {
    "pdw": ("PDW", "encode_many", "decode_many", "build_file", "file_issues", "parse_file", "mark_first_last",
            "LAN_PDW_RATE"),
    "scpi": ("run_checked", "drain_errors", "ensure_streaming_mode", "reset_stream_counts", "code_of"),
    "transport": ("SocketTransport", "TransportError"),
    "streaming": ("tcp_connect", "LAN_PORT"),
}
DRIFT_CHECK_S = 10.0     # how often the stream time and the error queue are read
MAX_DRIFT_S = 1.0        # a clock difference beyond this is a bad reading, not drift
# The stream time reply: a plain (optionally signed) number of picoseconds.
_PS_REPLY = re.compile(r"^[+-]?\d{1,20}(\.\d+)?([eE][+-]?\d{1,2})?$")
STOP_CAP_S = 3.0         # the whole stop never takes longer than this


@dataclass
class RfStudio:
    """RF Studio's modules (uxgapp.pdw, .scpi, .transport, .streaming)."""
    pdw: object
    scpi: object
    transport: object
    streaming: object


class UxgError(Exception):
    """The UXG could not be set up or reached; the message is for the user."""


def default_rf_studio_folder() -> str:
    """RF Studio's folder when it is "UXG app - Copy" two levels above the
    repo (D:\\Project jaitra\\UXG app - Copy beside D:\\Project jaitra\\
    FlightGear Saves\\Flight Core V2, as on this PC and the pen drive
    copy), else ""."""
    candidate = Path(__file__).resolve().parents[4] / "UXG app - Copy"
    return str(candidate) if (candidate / "uxgapp" / "pdw.py").is_file() else ""


def load_rf_studio(folder: str) -> RfStudio | str:
    """Imports RF Studio's modules from folder (put on sys.path) and checks
    every name FlightCore uses is there. Returns the modules, or a message
    for the user: "no RF Studio at <folder>" or the first missing name."""
    if not folder or not (Path(folder) / "uxgapp" / "pdw.py").is_file():
        return f"no RF Studio at {folder or '(no folder set)'}"
    if folder not in sys.path:
        # Appended, not inserted first: RF Studio's folder can never shadow
        # FlightCore's own modules or the standard library.
        sys.path.append(folder)
    modules = {}
    # RF Studio's folder is another project: importing must not write
    # anything into it, so Python's .pyc cache files are switched off for
    # these imports (restored afterwards for FlightCore's own modules).
    writes_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        for name, names in REQUIRED_NAMES.items():
            try:
                module = importlib.import_module(f"uxgapp.{name}")
            except Exception as exc:  # noqa: BLE001 - any import failure is reported to the user
                return f"RF Studio at {folder}: can't load uxgapp.{name} ({exc})"
            missing = next((n for n in names if not hasattr(module, n)), None)
            if missing:
                return f"RF Studio at {folder} has no uxgapp.{name}.{missing} (a different RF Studio version?)"
            modules[name] = module
    finally:
        sys.dont_write_bytecode = writes_bytecode
    return RfStudio(**modules)


def test_connection(rf: RfStudio, host: str, port: int) -> str:
    """The UXG's *IDN? and :INST:SEL? answers, for the dock's Test button.
    Raises UxgError when it can't be reached."""
    try:
        link = rf.transport.SocketTransport(host, port, timeout=5.0, name="uxg-test")
    except rf.transport.TransportError as exc:
        raise UxgError(f"UXG not reachable: {exc}") from exc
    try:
        return f"{link.query('*IDN?').strip()}  |  mode {link.query(':INST:SEL?').strip()}"
    except (OSError, rf.transport.TransportError) as exc:
        raise UxgError(f"UXG did not answer: {exc}") from exc
    finally:
        link.close()


class UxgStream:
    """One live stream to the UXG. start(t0_ps) sets the UXG up and
    triggers it; send(pulses) queues pulses for the sender thread; stats()
    reports progress; stop() ends it. A lost connection sets state "lost";
    nothing here raises after start()."""

    def __init__(self, rf: RfStudio, host: str, scpi_port: int = 5025, stream_port: int = 5033,
                 lead_s: float = 0.3, max_level_dbm: float = 0.0, offset_db: float = 0.0, rf_on: bool = False):
        self.rf, self.host, self.scpi_port, self.stream_port = rf, host, scpi_port, stream_port
        self.lead_s, self.max_level_dbm, self.offset_db, self.rf_on = lead_s, max_level_dbm, offset_db, rf_on
        self.t0_ps = 0
        self._scpi = None            # the SCPI link (SocketTransport)
        self._scpi_lock = threading.Lock()
        self._sock = None            # the stream port socket
        self._queue: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()  # guards the counters below
        self._t_trig = 0.0           # perf_counter() at *TRG
        self._drift_s = 0.0          # how far the UXG's stream clock is ahead of the PC's
        self._first = True           # the next PDW is the stream's first (op 1)
        self._sent = self._late = self._clipped = 0
        self._margin_ms: float | None = None
        self._errors: list[str] = []
        self._noted: set = set()     # problems already reported once
        self._state = "idle"

    # ------------------------------------------------------------------ setup
    def _setup_commands(self) -> list[str]:
        """RF Studio's LAN streaming setup after streaming mode is selected
        (spec 2.2): LAN source, no header, bus trigger, the output level of
        a 0 dB PDW, pulse modulation on, RF on when asked, streaming on."""
        return ([":STR:SOUR LAN", ":STR:EXT:HEAD:CLE", ":STR:TRIG:PLAY:SOUR BUS", f":POW {self.max_level_dbm:g}",
                 ":OUTP:MOD ON"] + ([":OUTP ON"] if self.rf_on else []) + [":STR:STAT ON"])

    def start(self, t0_ps: int) -> None:
        """Sets the UXG up, connects the stream port and sends *TRG, then
        starts the sender and drift threads. T0 (t0_ps) is the scenario time
        at the trigger. Raises UxgError, with setup undone, on any failure."""
        rf = self.rf
        try:
            self._scpi = rf.transport.SocketTransport(self.host, self.scpi_port, timeout=5.0, name="uxg")
        except rf.transport.TransportError as exc:
            raise UxgError(f"UXG not reachable at {self.host}:{self.scpi_port} ({exc})") from exc
        try:
            link = self._scpi
            errors = rf.scpi.run_checked(link, [":STR:STAT OFF"])
            link.query("*OPC?")
            errors += rf.scpi.ensure_streaming_mode(link)
            errors += rf.scpi.run_checked(link, self._setup_commands())
            link.query("*OPC?")
            bad = [f"{command}: {error}" for command, error in errors if rf.scpi.code_of(error) != 0]
            if bad:
                raise UxgError("The UXG reported errors during setup:\n" + "\n".join(bad))
            rf.scpi.reset_stream_counts(link)
            try:
                self._sock = rf.streaming.tcp_connect(self.host, self.stream_port, 5.0)
            except ConnectionRefusedError as exc:
                raise UxgError("The UXG's stream port is in use (perhaps by RF Studio)") from exc
            except OSError as exc:
                raise UxgError(f"Can't connect to the UXG's stream port {self.stream_port} ({exc})") from exc
            link.set_timeout(10.0)
            link.write("*TRG")
            link.query("*OPC?")
            link.set_timeout(5.0)
        except UxgError:
            self._undo()
            raise
        except (OSError, rf.transport.TransportError) as exc:
            self._undo()
            raise UxgError(f"UXG setup failed: {exc}") from exc
        self._t_trig = time.perf_counter()
        self.t0_ps = t0_ps
        self._state = "streaming"
        for target in (self._sender, self._drift_checker):
            thread = threading.Thread(target=target, name=f"uxg-{target.__name__}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def _undo(self) -> None:
        """Takes the UXG out of streaming (and RF off, if FlightCore turned
        it on) and closes both connections, ignoring further errors."""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._scpi is not None:
            try:
                self._scpi.set_timeout(1.0)
                # RF off first (when FlightCore turned it on): the safety step.
                if self.rf_on:
                    self._scpi.write(":OUTP OFF")
                self._scpi.write(":STR:STAT OFF")
                self._scpi.query("*OPC?")
            except Exception:  # noqa: BLE001 - best effort on the way out
                pass
            try:
                self._scpi.close()
            except Exception:  # noqa: BLE001
                pass
            self._scpi = None

    # ------------------------------------------------------------------ running
    def send(self, pulses) -> None:
        """Queues pulses (time order) for the sender thread."""
        if pulses and self._state == "streaming":
            self._queue.put(list(pulses))

    def _note(self, key: str, message: str) -> None:
        """Adds message to the error list the first time key happens."""
        with self._lock:
            if key not in self._noted:
                self._noted.add(key)
                self._errors.append(message)

    def _sender(self) -> None:
        """Turns queued pulses into PDWs and writes them to the stream port.
        A pulse whose start is at or before the UXG's current stream time
        is late: counted and dropped. Power is relative to the UXG's max
        level; above it is clipped to 0 dB and counted."""
        rf = self.rf
        while not self._stop.is_set():
            try:
                pulses = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            now_stream = time.perf_counter() - self._t_trig + self._drift_s
            pdws, late, clipped = [], 0, 0
            for pulse in pulses:
                start = self.lead_s + (pulse.toa_ps - self.t0_ps) / PS_PER_S
                if start <= now_stream:
                    late += 1
                    continue
                power_db = pulse.power_dbm + self.offset_db - self.max_level_dbm
                if power_db > 0.0:
                    clipped += 1
                    power_db = 0.0
                pdws.append(rf.pdw.PDW(op=1 if self._first and not pdws else 0, freq=pulse.frequency_mhz * 1e6,
                                       start=start, width=pulse.width_us * 1e-6, power_db=power_db))
            if pdws:
                try:
                    self._sock.sendall(rf.pdw.encode_many(pdws))
                except OSError as exc:
                    self._state = "lost"
                    self._note("lost", f"UXG stream connection lost: {exc}")
                    return
                self._first = False
            with self._lock:
                self._sent += len(pdws)
                self._late += late
                self._clipped += clipped
                if pdws:
                    self._margin_ms = (pdws[0].start - now_stream) * 1000.0

    def _drift_checker(self) -> None:
        """Every DRIFT_CHECK_S: reads the UXG's stream time
        (:STR:INF:TIME:CPL?, ps since *TRG) to update the PC-to-UXG clock
        offset, and its error queue. A failed read is reported once and the
        stream carries on."""
        rf = self.rf
        while not self._stop.wait(DRIFT_CHECK_S):
            try:
                with self._scpi_lock:
                    before = time.perf_counter()
                    reply = self._scpi.query(":STR:INF:TIME:CPL?")
                    after = time.perf_counter()
                    errors = rf.scpi.drain_errors(self._scpi)
                text = reply.strip().strip('"')
                if not _PS_REPLY.match(text):
                    raise ValueError(f"unexpected reply {text[:40]!r}")
                uxg_s = int(Decimal(text)) / PS_PER_S
                drift_s = uxg_s - ((before + after) / 2 - self._t_trig)
                if abs(drift_s) > MAX_DRIFT_S:
                    raise ValueError(f"clock difference {drift_s:.3f} s is not drift")
                self._drift_s = drift_s
                for _tag, error in errors:
                    self._note(error, f"UXG error: {error}")
            except Exception as exc:  # noqa: BLE001 - reported once, streaming continues
                self._note("drift", f"UXG stream time not readable ({exc}); no drift correction")

    def stats(self) -> dict:
        """sent, rate (PDW/s since the trigger), margin_ms (how far ahead of
        the UXG's clock the last write was), late, clipped, drift_ms,
        errors (list of messages) and state (idle/streaming/lost/stopped)."""
        with self._lock:
            elapsed = time.perf_counter() - self._t_trig if self._t_trig else 0.0
            return {"sent": self._sent, "rate": self._sent / elapsed if elapsed > 0 else 0.0,
                    "margin_ms": self._margin_ms, "late": self._late, "clipped": self._clipped,
                    "drift_ms": self._drift_s * 1000.0, "errors": list(self._errors), "state": self._state}

    def stop(self) -> None:
        """Stops the threads, closes the stream socket and takes the UXG out
        of streaming (RF off if FlightCore turned it on), within STOP_CAP_S."""
        if self._state in ("idle", "stopped"):
            self._state = "stopped"
            return
        deadline = time.perf_counter() + STOP_CAP_S
        self._stop.set()
        for thread in self._threads:
            thread.join(max(0.0, min(1.0, deadline - time.perf_counter())))
        if self._scpi_lock.acquire(timeout=max(0.0, deadline - time.perf_counter())):
            try:
                self._undo()
            finally:
                self._scpi_lock.release()
            self._state = "stopped"
            return
        # The drift thread still holds the SCPI link (a query hanging): close
        # that link to free it, then switch the UXG off over a fresh one.
        try:
            self._scpi.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._scpi = self.rf.transport.SocketTransport(self.host, self.scpi_port, timeout=1.0, name="uxg-stop")
        except Exception:  # noqa: BLE001
            self._scpi = None
            self._state = "stop_failed"
            self._note("stop", "Could not reach the UXG to stop it: its RF output may still be on")
            return
        self._undo()
        self._state = "stopped"

