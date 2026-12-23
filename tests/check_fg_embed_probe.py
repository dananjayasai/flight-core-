"""Regression check for the two FlightGear start-up bugs seen live on
2026-12-23:

1  the Welcome window's readiness probe waited for a telnet banner that
   FlightGear 2024.1 never sends, so it never saw FlightGear as ready. It
   now sends an empty line and counts the "/> " prompt as the answer. A
   fake telnet server here stays silent until it receives a line, exactly
   like real FlightGear.
2  FlightGear opens a first render window, closes it and opens the real
   one; the launcher stopped looking after the first, so the real window
   stayed outside FlightCore. It now keeps watching: a window that
   disappears is replaced by the next one found, an existing one is never
   re-sent, and the "not found" message is shown once.

Run from the repository root:

    python tests/check_fg_embed_probe.py

Qt offscreen, temporary database only (never the real one). Prints
FG_EMBED_PROBE_OK when every check passes; stops at the first failing
assert otherwise."""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtNetwork import QHostAddress, QTcpServer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from fgcore.gui.widgets.welcome_window import WelcomeWindow  # noqa: E402
from fgcore.launcher import flightgear_launcher, window_embed  # noqa: E402

# -- 1: probe against a server that only answers a line ------------------------
server = QTcpServer()
assert server.listen(QHostAddress.LocalHost, 0)
clients = []


def on_new_connection():
    """Like FlightGear's props server: silent on connect, "/> " per line."""
    sock = server.nextPendingConnection()
    clients.append(sock)
    sock.readyRead.connect(lambda: (sock.readAll(), sock.write(b"/> ")))


server.newConnection.connect(on_new_connection)

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
welcome = WelcomeWindow(db_path=str(Path(tmp.name) / "probe.sqlite3"), auto_launch=False)
welcome._telnet_probe_address = lambda: ("127.0.0.1", server.serverPort())
results = []
welcome._on_probe_result = results.append
welcome._start_telnet_probe()
deadline = time.monotonic() + 5.0
while not results and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert results == [True], results

# -- 2: the launcher keeps watching for FlightGear's window --------------------
alive: set[int] = set()
candidates: list[int | None] = [None]
window_embed.window_exists = lambda hwnd: hwnd in alive
window_embed.find_flightgear_render_window = lambda pid: candidates[0]

launcher = flightgear_launcher.FlightGearLauncher()
found, errors = [], []
launcher.render_window_found.connect(found.append)
launcher.process_error.connect(errors.append)
launcher._on_started()
launcher._render_window_timer.stop()  # polls are driven by hand below

launcher._poll_for_render_window()  # nothing yet
assert found == [] and errors == []
candidates[0] = 111
alive.add(111)
launcher._poll_for_render_window()
launcher._poll_for_render_window()  # still alive: not sent again
assert found == [111], found
alive.discard(111)  # FlightGear closes its first window...
candidates[0] = 222  # ...and opens the real one
alive.add(222)
launcher._poll_for_render_window()
assert found == [111, 222], found

launcher._on_started()
launcher._render_window_timer.stop()
candidates[0] = None
launcher._render_window_poll_deadline = time.monotonic() - 1
launcher._poll_for_render_window()
launcher._poll_for_render_window()
assert len(errors) == 1, errors  # shown once, search goes on
candidates[0] = 333
alive.add(333)
launcher._poll_for_render_window()
assert found[-1] == 333, found

welcome._main_window.close()
print("FG_EMBED_PROBE_OK")
