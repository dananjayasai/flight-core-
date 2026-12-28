"""Regression check for FlightGear's frame-rate cap (it shares the GPU with
the 3D View):

1  fgfs is launched with the hidden cap (/sim/frame-rate-throttle-hz);
2  on telnet connect, with the FlightGear tab not on screen, MainWindow sends
   the hidden cap;
3  showing the FlightGear tab sends the shown cap, hiding it again the hidden
   cap.

    python tests/check_fg_frame_cap.py

Qt offscreen, temporary database, a fake FlightGear connection that records
the properties it is sent. Prints FG_FRAME_CAP_OK."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.config import ConnectionSettings  # noqa: E402
from fgcore.launcher.flightgear_launcher import (  # noqa: E402
    FRAME_CAP_HIDDEN_HZ, FRAME_CAP_SHOWN_HZ, build_launch_args,
)

CAP = "/sim/frame-rate-throttle-hz"


class FakeAutopilot:
    """Records set_property calls; every other method is accepted and ignored."""

    def __init__(self):
        self.sets: list[tuple[str, object]] = []

    def set_property(self, path, value):
        self.sets.append((path, value))

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def last_cap(fake):
    caps = [v for p, v in fake.sets if p == CAP]
    return caps[-1] if caps else None


# 1: launch argument.
args = build_launch_args("C:/fg", "VABB", "C:/ts", ConnectionSettings())
assert f"--prop:{CAP}={FRAME_CAP_HIDDEN_HZ}" in args, args

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "cap.sqlite3"))
main.show()
app.processEvents()
fake = FakeAutopilot()
main._autopilot = fake

# 2: connect with the FlightGear tab behind the 2D Map.
main._flightgear_dock.hide()
app.processEvents()
main._on_autopilot_connected()
assert last_cap(fake) == FRAME_CAP_HIDDEN_HZ, fake.sets

# 3: the tab shown, then hidden.
main._flightgear_dock.show()
main._flightgear_dock.raise_()
app.processEvents()
assert last_cap(fake) == FRAME_CAP_SHOWN_HZ, fake.sets
main._flightgear_dock.hide()
app.processEvents()
assert last_cap(fake) == FRAME_CAP_HIDDEN_HZ, fake.sets

main._autopilot = None
main.close()
print("FG_FRAME_CAP_OK")
