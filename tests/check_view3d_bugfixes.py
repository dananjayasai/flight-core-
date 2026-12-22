"""Regression checks for four 3D View link bugs (bug hunt C, 2026-12-22):

1. _on_ready: one start-up message that raises while being built no longer
   skips the terrain or the saved camera (each is sent on its own).
2. ViewerLink: the camera_pose the viewer sends right before it exits is
   read and emitted, both on stop() and on stop_blocking() (FlightCore quit).
3. ViewerLink.send refuses a line over the viewer's 4 MiB limit (returns
   False, so the controller tries again), and build_terrain_ui thins a big
   brush edit's strokes so its message stays well under that limit.
4. validate_edit rounds a 3D drag's lat/lon to the Properties form's 6
   decimals, so a later name-only Apply doesn't move the object.

Run from the repository root:

    python tests/check_view3d_bugfixes.py

Qt runs offscreen; the link checks use tests/fake_fc3d.py, never fc3d.exe.
Prints VIEW3D_BUGFIXES_OK when every check passes and stops at the first
failing assert otherwise."""

import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])

from fgcore.gui.widgets.attachment_forms import make_spin  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.settings_store import AppSettingsStore  # noqa: E402
from fgcore.view3d.controller import View3DController  # noqa: E402
from fgcore.view3d.link import _MAX_LINE_BYTES, ViewerLink  # noqa: E402
from fgcore.view3d.scene_feed import MAX_TOTAL_POINTS, build_terrain_ui, validate_edit  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_fc3d.py")
tmp = Path(tempfile.mkdtemp(prefix="view3d_bugfixes_"))
# The expected exception in check 1 and the expected warning in check 3 would only clutter the output.
logging.disable(logging.CRITICAL)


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


# -- 1. _on_ready sends every start-up message on its own ----------------------

class FakeLink:
    """Records what the controller sends; send() answers with self.accept."""

    def __init__(self):
        self.sent, self.is_ready, self.running, self.accept = [], True, True, True

    def send(self, message):
        self.sent.append(message)
        return self.accept

    def stop(self):
        pass

    def stop_blocking(self):
        pass


class Host(QMainWindow):
    """The MainWindow side the controller calls; view3d_scene raises when scene_raises is set."""
    scene_raises = False

    def view3d_scene(self, layers):
        if self.scene_raises:
            raise RuntimeError("scene failed")
        return {"type": "scene", "objects": [], "routes": [], "basemap": None, "labels_dir": None,
                "layers": dict(layers), "trail_seconds": 300.0}

    def view3d_state(self):
        return {"type": "state", "t": 0.0, "moving": [], "beams": [], "access": []}

    def view3d_masks(self):
        return {"type": "masks", "emitters": []}

    def view3d_terrain(self):
        return {"type": "terrain", "imports": [{"id": "imp1", "files": ["C:/x.tif"]}], "tiles": []}

    def view3d_terrain_ui(self):
        return {"type": "terrain_ui", "active": False, "tool": {"gesture": "select", "radius_m": 0.0},
                "outlines": []}


host = Host()
host.show()
settings = AppSettingsStore(tmp / "settings.sqlite3")
settings.set_view3d_state({"camera": {"lat": 13.0, "lon": 77.0, "alt_m": 900.0, "heading_deg": 10.0,
                                      "pitch_deg": -30.0, "range_m": 5000.0}})
control = View3DController(host, settings, command=["unused"], log_path=tmp / "fc3d.log")
control.link = FakeLink()
control.panel.embed = lambda hwnd: True
control._check_embed = lambda: None
control._open = True
control._show_frame()
host.scene_raises = True
escaped = None
try:
    control._on_ready(1)
except RuntimeError as error:  # before the fix the exception escaped, after the visible message
    escaped = error
sent = [m["type"] for m in control.link.sent]
assert "terrain" in sent and "camera" in sent, f"a failed scene skipped the terrain or camera: {sent}"
assert escaped is None, f"the scene's exception escaped _on_ready: {escaped}"
assert "scene" not in sent, sent
assert sent[-1] == "visible" and control._scene_timer.isActive() and control._state_timer.isActive(), sent
host.scene_raises = False
assert wait_until(lambda: any(m["type"] == "scene" for m in control.link.sent), 2), "the scene timer never resent"
control._stop_feed()

# Check 3's controller side: a message send() refused is not marked as sent, so it is tried again.
control.link.accept = False
control._last_terrain_ui = None
control.send_terrain_ui()
assert control._last_terrain_ui is None, "a refused terrain_ui was marked as sent"
control.link.accept = True
control.send_terrain_ui()
assert control._last_terrain_ui is not None
print("ok 1: start-up sends are independent")

# -- 2. The viewer's final camera_pose survives its exit ------------------------

for how in ("stop_blocking", "stop"):
    link = ViewerLink([sys.executable, FAKE], env={"FAKE_FC3D_MODE": "finalpose"})
    messages = []
    link.message.connect(messages.append)
    link.start([])
    assert wait_until(lambda: link.is_ready, 10), "no ready from the fake viewer"
    if how == "stop_blocking":
        link.stop_blocking()  # no event loop runs, as during FlightCore's own shutdown
    else:
        # With the event loop running, readyRead can deliver the pose before the process's finished
        # signal, so this variant passes with or without the fix: it checks the normal path still works.
        # Only stop_blocking above is the deterministic regression test. The wait is on a condition
        # (link.running turning False), not a fixed sleep, so it doesn't depend on timing.
        link.stop()
        assert wait_until(lambda: not link.running, 5), "the fake viewer did not exit"
    app.processEvents()
    poses = [m for m in messages if m["type"] == "camera_pose"]
    assert poses and poses[0]["lat"] == 20.0, f"{how}: the final camera_pose was lost: {messages}"
print("ok 2: the final camera_pose is read before the socket closes")

# -- 3. Over-long lines are refused; big brush edits are thinned ------------------

link = ViewerLink([sys.executable, FAKE], env={"FAKE_FC3D_MODE": "ok"})
link.start([])
assert wait_until(lambda: link.is_ready, 10), "no ready from the fake viewer"
huge = {"type": "terrain_ui", "pad": "x" * _MAX_LINE_BYTES}
assert link.send(huge) is False, "a line over the viewer's limit was reported as sent"
just_fits = {"type": "scene", "pad": ""}
just_fits["pad"] = "x" * (_MAX_LINE_BYTES - len(json.dumps(just_fits, separators=(",", ":"))))
assert link.send(just_fits) is True, "a line exactly at the limit was refused"
assert link.send({"type": "visible", "value": True}) is True
link.stop_blocking()
assert "kMaxPending = 4u * 1024 * 1024;" in (ROOT / "viewer3d" / "src" / "link.cpp").read_text(encoding="utf-8"), \
    "link.cpp's kMaxPending changed: update _MAX_LINE_BYTES in fgcore/view3d/link.py to match"


def brush_outline(strokes: int, points: int) -> dict:
    """One brush edit's outline as MainWindow._terrain_outlines makes it: one open line per stroke."""
    lines = [{"closed": False, "points": [[13.0 + i * 1e-3 + k * 1.234567e-6, 77.0 + k * 1.234567e-6]
                                          for k in range(points)]} for i in range(strokes)]
    return {"id": "abc", "name": "Brush 1", "selected": True, "handle": [13.0, 77.0], "lines": lines}


big = brush_outline(200, 2000)  # 400,000 points: a 13 MiB line before the fix
message = build_terrain_ui(True, "brush", 50.0, [big])
size = len(json.dumps(message, separators=(",", ":")))
assert size < _MAX_LINE_BYTES // 2, f"terrain_ui is {size} bytes for a big brush edit"
sent_lines = message["outlines"][0]["lines"]
assert len(sent_lines) == 200 and sum(len(line["points"]) for line in sent_lines) <= MAX_TOTAL_POINTS
for line, original in zip(sent_lines, big["lines"]):
    assert line["points"][0] == original["points"][0] and line["points"][-1] == original["points"][-1]
small = brush_outline(3, 50)
assert build_terrain_ui(True, "brush", 50.0, [small])["outlines"][0]["lines"] == small["lines"]
print(f"ok 3: over-long lines refused; a 400,000-point brush edit sends {size / 1048576:.2f} MiB")

# -- 4. A 3D drag's position keeps the Properties form's 6 decimals ---------------

emitter = MapMarker(lat=13.2, lon=77.7, kind=MarkerKind.EMITTER_STATIC, name="SAM 1", id=5)
_, fields = validate_edit({"type": "edit", "id": "5", "lat": 13.123456789123, "lon": 77.987654321987},
                          {5: emitter})
assert fields == {"lat": 13.123457, "lon": 77.987654}, fields
spin = make_spin(-90.0, 90.0, 6, 0.0, "")
spin.setValue(fields["lat"])
assert spin.value() == fields["lat"], "the 6-decimal Properties spin box would change the dragged position"
print("ok 4: 3D drag positions are rounded to 6 decimals")

print("VIEW3D_BUGFIXES_OK")
