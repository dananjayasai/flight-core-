"""Self-check of fgcore/view3d/link.py (sub-project E1, spec sections 5
and 8) against tests/fake_fc3d.py: a normal start, send and quit; the
start time-out; a connection with the wrong token; a crash; the user
closing the viewer; a viewer that ignores quit (killed by PID); viewer
messages in, bad lines skipped; stop_blocking. Run from the repository
root:

    python tests/check_view3d_link.py

Qt runs offscreen with no window. Prints VIEW3D_LINK_OK when every check
passes and stops at the first failing assert otherwise."""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from fgcore.view3d.link import ViewerLink  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_fc3d.py")
app = QCoreApplication.instance() or QCoreApplication([])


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
assert wait_until(lambda: not link.running, 5)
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
print("ok stop_blocking")

print("VIEW3D_LINK_OK")
