"""Self-check of fgcore/view3d/link.py (sub-project E1, spec sections 5
and 8) against tests/fake_fc3d.py: a normal start, send and quit; the
start time-out; a connection with the wrong token; a crash; the user
closing the viewer; a viewer that ignores quit (killed by PID); viewer
messages in, bad lines skipped; stop_blocking. Run from the repository
root:

    python tests/check_view3d_link.py

Qt runs offscreen with no window. Prints VIEW3D_LINK_OK when every check
passes and stops at the first failing assert otherwise."""

import logging
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from fgcore.view3d.link import ViewerLink  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_fc3d.py")
app = QApplication.instance() or QApplication([])


def wait_until(predicate, timeout_s: float) -> bool:
    """Runs the Qt event loop until predicate() is true or timeout_s passes."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


class Recorder:
    """Collects every signal one ViewerLink emits."""

    def __init__(self, link: ViewerLink):
        self.ready: list[int] = []
        self.messages: list[dict] = []
        self.failed: list[str] = []
        self.stopped: list[bool] = []
        link.ready.connect(self.ready.append)
        link.message.connect(self.messages.append)
        link.failed.connect(self.failed.append)
        link.stopped.connect(self.stopped.append)


def start(mode: str, record: str | None = None, **kwargs) -> tuple[ViewerLink, Recorder]:
    """A ViewerLink running the fake viewer in mode."""
    env = {"FAKE_FC3D_MODE": mode}
    if record:
        env["FAKE_FC3D_RECORD"] = record
    link = ViewerLink([sys.executable, FAKE], env=env, **kwargs)
    recorder = Recorder(link)
    link.start(["--log", "unused.log"])
    return link, recorder


tmp = tempfile.mkdtemp(prefix="view3d_link_")

# 1. Normal start: ready with the viewer's hwnd; a sent message arrives; stop
#    sends quit and the process ends with no stopped signal.
record = os.path.join(tmp, "ok.txt")
link, rec = start("ok", record)
assert wait_until(lambda: rec.ready, 10), "no ready from the fake viewer"
assert rec.ready == [12345] and link.is_ready and link.running and link.pid > 0
assert link.send({"type": "visible", "value": True})
# NaN has no JSON form: refused, not raised, and nothing is written.
assert link.send({"type": "state", "t": float("nan")}) is False
pid = link.pid
link.stop()
assert wait_until(lambda: not link.running, 5), "viewer still running after quit"
assert rec.stopped == [] and rec.failed == []
lines = Path(record).read_text(encoding="utf-8").splitlines()
assert lines == ['{"type":"visible","value":true}', '{"type":"quit"}'], lines
assert not link.send({"type": "quit"}), "send after stop must refuse"
print("ok start/send/quit: pid", pid)

# 2. Silent viewer: the start time-out fires, the reason says so, the
#    process is killed.
link, rec = start("silent", start_timeout_ms=1500)
assert wait_until(lambda: rec.failed, 5), "no failure from the start time-out"
assert "did not answer within 1.5 s" in rec.failed[0], rec.failed
assert wait_until(lambda: not link.running, 5), "silent viewer not killed"
assert rec.ready == [] and rec.stopped == []
print("ok start time-out")

# 3. Wrong token: the connection is refused, never ready, then the time-out.
link, rec = start("badtoken", start_timeout_ms=1500)
assert wait_until(lambda: rec.failed, 5)
assert rec.ready == [] and not link.is_ready
assert "token" in rec.failed[0] or "refused" in rec.failed[0], rec.failed
assert wait_until(lambda: not link.running, 5), "viewer with the wrong token was not killed"
assert rec.stopped == []
print("ok wrong token refused")

# 4. Crash after ready: stopped(False).
link, rec = start("crash")
assert wait_until(lambda: rec.stopped, 10), "no stopped signal after a crash"
assert rec.ready == [12345] and rec.stopped == [False] and rec.failed == []
print("ok crash reported")

# 5. The user closes the viewer (exit 0 nobody asked for): stopped(True).
link, rec = start("userclose")
assert wait_until(lambda: rec.stopped, 10)
assert rec.stopped == [True]
print("ok closed by the user")

# 6. A viewer that ignores quit is killed after the grace period.
link, rec = start("ignorequit", quit_grace_ms=500)
assert wait_until(lambda: rec.ready, 10)
link.stop()
assert wait_until(lambda: not link.running, 5), "viewer that ignores quit was not killed"
assert rec.stopped == []
print("ok killed after quit grace")

# 7. Viewer messages arrive in order; the bad line is skipped; the unknown
#    type is still passed on (the controller ignores types it doesn't know).
link, rec = start("chatty")
assert wait_until(lambda: len(rec.messages) >= 6, 10), rec.messages
types = [m["type"] for m in rec.messages]
assert types == ["selected", "edit", "edit", "key", "camera_pose", "mystery"], types
link.stop()
assert wait_until(lambda: not link.running, 5)
print("ok messages in, bad line skipped")

# 8. stop_blocking returns only once the process is gone, even when the
#    viewer ignores quit.
link, rec = start("ignorequit", quit_grace_ms=500)
assert wait_until(lambda: rec.ready, 10)
t0 = time.monotonic()
link.stop_blocking()
assert not link.running and time.monotonic() - t0 < 4.0
assert rec.stopped == [] and rec.failed == []
print("ok stop_blocking")



def socket_closed(sock: socket.socket) -> bool:
    """True once the peer closed the connection (recv returns b'' or resets)."""
    sock.setblocking(False)
    try:
        return sock.recv(1) == b""
    except BlockingIOError:
        return False
    except OSError:
        return True


# 9. Impostor sockets. While the viewer is still starting, a connection with
#    a wrong token is refused (closed, no ready). After ready, a second
#    connection is closed at once and the link stays ready and running.
link, rec = start("silent", start_timeout_ms=5000)
impostor = socket.create_connection(("127.0.0.1", link._server.serverPort()), timeout=5)
impostor.sendall(b'{"type":"ready","token":"nope","hwnd":7,"version":"1"}\n')
assert wait_until(lambda: socket_closed(impostor), 5), "impostor was not closed"
assert rec.ready == [] and not link.is_ready
impostor.close()
link.stop()
assert wait_until(lambda: not link.running, 5)
link, rec = start("ok")
assert wait_until(lambda: rec.ready, 10)
second = socket.socket()
second.settimeout(2)
try:
    second.connect(("127.0.0.1", link._server.serverPort() if link._server else 1))
    refused_at_connect = False
except OSError:
    refused_at_connect = True  # the server is already closed: also a refusal
if not refused_at_connect:
    assert wait_until(lambda: socket_closed(second), 5), "second connection stayed open"
second.close()
assert link.is_ready and link.running and rec.ready == [12345] and rec.failed == [] and rec.stopped == []
link.stop()
assert wait_until(lambda: not link.running, 5)
print("ok impostor sockets refused")

# 10. A program that does not exist: failed once, nothing else.
link = ViewerLink([os.path.join(tmp, "no_such_viewer.exe")])
rec = Recorder(link)
link.start([])
assert wait_until(lambda: rec.failed, 5)
assert wait_until(lambda: False, 0.5) is False  # let any stray second signal arrive
assert len(rec.failed) == 1 and rec.failed[0] and rec.ready == [] and rec.stopped == []
assert not link.running
print("ok bad executable path")

# 11. stop() before ready: silent and fast, and a late viewer is never accepted.
link, rec = start("silent")
link.stop()
assert wait_until(lambda: not link.running, 1.5), "stop before ready did not end the process"
wait_until(lambda: False, 0.3)
assert rec.ready == [] and rec.failed == [] and rec.stopped == []
link, rec = start("ok")
link.stop()  # the viewer would connect during the stop: must not become ready
assert wait_until(lambda: not link.running, 1.5)
wait_until(lambda: False, 0.5)
assert rec.ready == [] and rec.failed == [] and rec.stopped == [] and not link.is_ready
link, rec = start("silent")
t0 = time.monotonic()
link.stop_blocking()
assert not link.running and time.monotonic() - t0 < 2.5
assert rec.failed == [] and rec.stopped == []
print("ok stop before ready")

# 12. exited() fires once after a requested stop (which emits neither failed
#     nor stopped), and start() called from that slot gives a fresh viewer.
link, rec = start("ok")
assert wait_until(lambda: rec.ready, 5)
exits = []


def on_exited() -> None:
    exits.append(1)
    if len(exits) == 1:
        link.start(["--log", "unused.log"])


link.exited.connect(on_exited)
link.stop()
assert wait_until(lambda: len(rec.ready) == 2, 8), (rec.ready, exits)
assert exits == [1] and rec.failed == [] and rec.stopped == []
link.stop_blocking()
print("ok exited signal and restart from it")

# 13. E2 task 10: the terrain tools. A real MainWindow (temporary database) with the Terrain Editor "open" and
#     the Hill tool, a real controller and the fake viewer in terrain mode. The fake sends a click at
#     13.335, 77.61, selects the new edit, moves it +0.001 degrees, sends Undo and one malformed gesture.
import json  # noqa: E402

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.view3d.controller import View3DController  # noqa: E402

tmp13 = Path(tempfile.mkdtemp(prefix="fc3d_terrain_link_"))
record13 = tmp13 / "record.txt"
main13 = mw.MainWindow(db_path=str(tmp13 / "main.sqlite3"))
control13 = View3DController(main13, main13._settings_store, command=[sys.executable, FAKE],
                             log_path=tmp13 / "fc3d.log", data_root=ROOT,
                             env={"FAKE_FC3D_MODE": "terrain", "FAKE_FC3D_RECORD": str(record13)})
control13.panel.embed = lambda hwnd: True
control13._check_embed = lambda: None
main13._view3d = control13  # the host's terrain hooks call this controller
main13._terrain_panel.set_tool("hill")
main13.terrain_editing_changed.emit(True)  # the Terrain Editor counts as open
logged: list[str] = []
logging.getLogger("fgcore.view3d.controller").addHandler(
    type("Collect", (logging.Handler,), {"emit": lambda self, record: logged.append(record.getMessage())})())
control13.open()


def sent_types() -> list[str]:
    """The types of the messages the fake viewer has received so far, in order."""
    if not record13.exists():
        return []
    return [json.loads(line)["type"] for line in record13.read_text(encoding="utf-8").splitlines() if line]


assert wait_until(lambda: "Not applied" in control13.panel.status_text(), 15), (
    control13.panel.status_text(), sent_types())
assert "points" in control13.panel.status_text(), control13.panel.status_text()  # the reason names the field
assert any("terrain_gesture refused" in line for line in logged), logged  # the malformed gesture is logged
edits13 = main13._terrain.everywhere + main13._terrain.scenario
assert len(edits13) == 1 and edits13[0]["kind"] == "hill", edits13
assert (edits13[0]["lat"], edits13[0]["lon"]) == (13.335, 77.61), edits13[0]  # the move was undone
assert main13._terrain.selected_id == edits13[0]["id"]
types13 = sent_types()
assert "terrain" in types13 and "terrain_ui" in types13, types13  # received after the fake's ready
control13.shutdown()
main13._terrain.shutdown()
print("ok terrain tools: gesture, select, move, undo, malformed")

print("VIEW3D_LINK_OK")
