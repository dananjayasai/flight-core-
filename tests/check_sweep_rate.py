"""Self-check that the 2D Map's coverage wedges (a radar's beam, its faint
scan coverage and its sweep line) are sent on every 50 ms emitter tick,
not only with the once-a-second line-of-sight check, so a scanning radar's
sweep line turns smoothly. Run from the repository root:

    python tests/check_sweep_rate.py

Qt runs offscreen; MainWindow uses a throwaway database. Prints
SWEEP_RATE_OK when the check passes and stops at the first failing assert."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import fgcore.gui.main_window as mw  # noqa: E402

# mkdtemp, not TemporaryDirectory: MainWindow keeps the database open, so
# Windows would refuse the cleanup at exit.
tmp = Path(tempfile.mkdtemp(prefix="sweep_rate_"))
main = mw.MainWindow(db_path=str(tmp / "sweep.sqlite3"))
main._airborne_emitter_timer.stop()  # ticks are driven by hand below

# Count the wedge pushes to the map over ten ticks. The line-of-sight check
# has just run (its clock reads now), so it stays quiet for these ticks:
# any push here comes from the per-tick path.
pushes = []
original = main._map_panel.map_view.set_coverage_wedges
main._map_panel.map_view.set_coverage_wedges = lambda wedges: (pushes.append(wedges), original(wedges))
main._last_los_check_time = mw.time.monotonic()
for _ in range(10):
    main._on_airborne_emitter_tick()
assert len(pushes) == 10, f"{len(pushes)} wedge pushes in 10 ticks; expected one per tick"
print("ok one wedge push per tick")
print("SWEEP_RATE_OK")
