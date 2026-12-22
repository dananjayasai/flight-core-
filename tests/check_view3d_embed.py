"""Embeds the real viewer (viewer3d/bin/fc3d.exe) in a real, briefly
shown FlightCore frame and checks the Win32 side the offscreen checks
cannot see (spec section 8): after ready its window sits inside the
dock's main window (GetAncestor GA_ROOT); after Pop out it sits inside
the popped-out window and the viewer process is the same one; closing
ends it cleanly. Nothing is clicked or typed: it only shows windows and
reads window handles.

    python tests/check_view3d_embed.py

Prints VIEW3D_EMBED_OK, or VIEW3D_EMBED_SKIPPED and exits 2 when the
viewer is not built."""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

from fgcore.settings_store import AppSettingsStore  # noqa: E402
from fgcore.view3d.controller import VIEWER_EXE, View3DController  # noqa: E402
from fgcore.view3d.panel import window_root  # noqa: E402

# FC3D_EXE, when set, names the viewer to run instead of VIEWER_EXE: a build
# machine whose viewer3d/bin cannot hold the exe (a locked folder, or a
# bundled copy kept elsewhere) points it at the bundled fc3d.exe. Only this
# check honours it; the app itself always uses VIEWER_EXE.
EXE = Path(os.environ["FC3D_EXE"]) if os.environ.get("FC3D_EXE") else VIEWER_EXE
# The DTED folder the viewer reads terrain from; FC3D_DTED_DIR overrides the
# repository's terrain_data/dted, which a fresh worktree does not have.
DTED_DIR = Path(os.environ["FC3D_DTED_DIR"]) if os.environ.get("FC3D_DTED_DIR") else None

if not EXE.is_file():
    print("VIEW3D_EMBED_SKIPPED: build viewer3d first")
    sys.exit(2)

app = QApplication.instance() or QApplication(sys.argv)
tmp = Path(tempfile.mkdtemp(prefix="view3d_embed_"))


def wait_until(predicate, timeout_s: float) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    app.processEvents()
    return predicate()


class Host(QMainWindow):
    """A bare main window answering the host contract with an empty scene."""

    def view3d_scene(self, layers):
        return {"type": "scene", "objects": [{"id": "sut", "kind": "sut", "name": "SUT", "lat": None, "lon": None,
                                              "alt_m": None, "mast_height_m": 0.0, "facing_deg": 0.0,
                                              "range_m": None, "model": None, "editable": False}],
                "routes": [], "basemap": None, "labels_dir": None, "layers": layers, "trail_seconds": 300.0}

    def view3d_state(self):
        return {"type": "state", "t": time.monotonic(), "moving": [], "beams": [], "access": []}

    def view3d_masks(self):
        return {"type": "masks", "emitters": []}

    def view3d_terrain(self):
        return {"type": "terrain", "imports": [], "tiles": []}

    def view3d_terrain_ui(self):
        return {"type": "terrain_ui", "active": False, "tool": {"gesture": "select", "radius_m": 0.0}, "outlines": []}

    def view3d_escape(self):
        pass

    def view3d_select(self, marker_id):
        pass

    def view3d_edit(self, message):
        pass

    def view3d_selected_id(self):
        return None


host = Host()
host.resize(1000, 700)
host.show()
control = View3DController(host, AppSettingsStore(tmp / "s.sqlite3"), log_path=tmp / "fc3d.log",
                           command=[str(EXE)] if EXE != VIEWER_EXE else None, dted_dir=DTED_DIR)
control.open()
assert wait_until(lambda: control.panel.hwnd is not None, 30), \
    f"viewer not embedded: {control.panel.message_text()} (log {tmp / 'fc3d.log'})"
hwnd, pid = control.panel.hwnd, control.link.pid
assert wait_until(lambda: window_root(hwnd) == int(host.winId()), 5), "the viewer's window is not inside FlightCore's"
print("ok docked: viewer window", hwnd, "inside the main window, pid", pid)

control._toggle_pop_out()
assert wait_until(lambda: window_root(hwnd) == int(control._window.winId()), 5), \
    "after Pop out the viewer's window is not inside the 3D View window"
assert control.link.pid == pid and control.panel.hwnd == hwnd, "popping out restarted the viewer"
print("ok popped out: same window, same process")

control._toggle_pop_out()
assert wait_until(lambda: window_root(hwnd) == int(host.winId()), 5), "docking back lost the viewer's window"
print("ok docked again")

control.close()
assert wait_until(lambda: not control.link.running, 6), "the viewer did not quit"
print("VIEW3D_EMBED_OK")
