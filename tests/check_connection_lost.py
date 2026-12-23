"""Regression check for "FlightCore keeps polling after FlightGear has gone"
(seen live 2026-12-23: after FlightGear exited, the 1 Hz autopilot poll
logged six "connection aborted" errors every second until FlightCore was
closed).

A fake FlightGear telnet server answers "/> " to every line, then closes
the connection. MainWindow connects to it with the real
AutopilotController; once FlightGear has closed the connection the next
poll must make MainWindow disconnect by itself (no controller left, the
poll timer stopped), after only a handful of errors, with a status
message. A timeout alone must not count as a lost connection.

Run from the repository root:

    python tests/check_connection_lost.py

Qt offscreen, temporary database only. Prints CONNECTION_LOST_OK."""

import os
import socket
import sys
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.autopilot.controller import is_connection_lost  # noqa: E402
from fgcore.network.telnet_client import TelnetConnectionLost  # noqa: E402

assert is_connection_lost(TelnetConnectionLost("x")) and is_connection_lost(ConnectionAbortedError())
assert not is_connection_lost(socket.timeout()) and not is_connection_lost(ValueError())

# -- fake FlightGear: answers lines until told to hang up ------------------------
listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen(1)
port = listener.getsockname()[1]
hang_up = threading.Event()


def serve():
    """Accepts one client, answers "/> " to each line, closes on hang_up."""
    conn, _ = listener.accept()
    conn.settimeout(0.05)
    while not hang_up.is_set():
        try:
            data = conn.recv(4096)
        except socket.timeout:
            continue
        if not data:
            break
        conn.sendall(b"/> " * data.count(b"\n"))
    conn.close()


threading.Thread(target=serve, daemon=True).start()

udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("127.0.0.1", 0))
udp_port = udp.getsockname()[1]
udp.close()

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "lost.sqlite3"))
main._connection_settings = replace(main._connection_settings, telnet_port=port, udp_port=udp_port)
errors = []
main._on_error = errors.append


def pump(seconds, until=lambda: False):
    """Runs the event loop for up to `seconds`, or until until() is true."""
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        app.processEvents()
        time.sleep(0.01)


main._connect()
pump(5, lambda: main._ap_poll_timer.isActive())
assert main._ap_poll_timer.isActive(), "never connected to the fake FlightGear"
pump(1.5)
assert main._autopilot is not None
errors_before = len(errors)

hang_up.set()  # FlightGear exits
pump(6, lambda: main._autopilot is None)
assert main._autopilot is None, "MainWindow kept the dead connection"
assert main._telemetry_receiver is None and not main._ap_poll_timer.isActive()
new_errors = len(errors) - errors_before
assert new_errors <= 8, (new_errors, errors[-3:])
assert "FlightGear closed the connection" in main.statusBar().currentMessage()

main.close()
print("CONNECTION_LOST_OK")
