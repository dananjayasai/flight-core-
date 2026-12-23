"""Regression check for "FlightGear always starts at noon":

1  fgfs is launched with --timeofday=noon;
2  a scenario start sets FlightGear's clock to local noon at the start
   position's longitude on the scenario's start date, while the scenario
   clock keeps the scenario's own start time (22:00 UTC here);
3  the 1 Hz GMT poll then reads FlightGear's noon clock back without
   pulling the scenario clock to noon;
4  FlightGear's startup clock reset is corrected back to noon, not to the
   scenario time;
5  Environment > Time of Day still moves FlightGear and the scenario clock
   together (no noon offset left behind);
6  Quick Fly also starts FlightGear at local noon.

Run from the repository root:

    python tests/check_noon_start.py

Qt offscreen, temporary database only (never the real one), a fake
FlightGear connection that records what it was sent. Prints NOON_START_OK
when every check passes; stops at the first failing assert otherwise."""

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.autopilot.controller import FG_GMT_PATH, time_of_day_target_utc  # noqa: E402
from fgcore.config import ConnectionSettings  # noqa: E402
from fgcore.launcher.flightgear_launcher import build_launch_args  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition  # noqa: E402


class FakeAutopilot:
    """Stands in for AutopilotController: set_utc_time calls are recorded in
    self.clock_sets; every other method is accepted and ignored."""

    def __init__(self):
        self.clock_sets: list[datetime] = []

    def set_utc_time(self, target_utc: datetime) -> None:
        self.clock_sets.append(target_utc)

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def gmt_text(utc: datetime) -> str:
    """utc in FlightGear's /sim/time/gmt format."""
    return utc.strftime("%Y-%m-%dT%H:%M:%S")


def poll_gmt(main, utc: datetime) -> None:
    """Delivers a GMT poll reply, as if no local time change was recent."""
    main._last_local_time_control = 0.0
    main._on_fg_time_property(FG_GMT_PATH, gmt_text(utc))


# -- 1: launch argument ---------------------------------------------------------
args = build_launch_args("C:/fg", "VABB", "C:/ts", ConnectionSettings())
assert "--timeofday=noon" in args, args

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "noon.sqlite3"))
fake = FakeAutopilot()
main._autopilot = fake

# -- 2: scenario start goes to noon, scenario clock keeps 22:00 -----------------
VABB_LON = 72.8679
start = datetime(2026, 6, 1, 22, 0, tzinfo=timezone.utc)
main._scenario_info = ScenarioInfo(
    name="noon", start_utc=start, stop_utc=start + timedelta(hours=2),
    start_position=StartPosition(mode="airborne", lat=19.0887, lon=VABB_LON, altitude_ft=3000, speed_kt=200),
)
main._apply_scenario_start()
expected_noon = time_of_day_target_utc("noon", VABB_LON, start)
assert fake.clock_sets == [expected_noon], fake.clock_sets
assert expected_noon.date() == start.date() and expected_noon.hour == 7, expected_noon  # 12:00 local ~ 07:09 UTC
assert abs((main._scenario_clock.now_utc() - start).total_seconds()) < 2, main._scenario_clock.now_utc()

# -- 3: GMT poll of FlightGear's noon clock leaves the scenario clock alone ------
poll_gmt(main, expected_noon + timedelta(seconds=5))
assert abs((main._scenario_clock.now_utc() - start).total_seconds()) < 10, main._scenario_clock.now_utc()
assert len(fake.clock_sets) == 1, fake.clock_sets  # in tolerance: nothing resent

# -- 4: startup clock reset is corrected back to noon ---------------------------
poll_gmt(main, datetime(2026, 12, 23, 1, 33, tzinfo=timezone.utc))
assert len(fake.clock_sets) == 2, fake.clock_sets
assert abs((fake.clock_sets[-1] - expected_noon).total_seconds()) < 10, fake.clock_sets[-1]
assert abs((main._scenario_clock.now_utc() - start).total_seconds()) < 10, main._scenario_clock.now_utc()

# -- 5: a Time of Day preset moves both clocks, no offset left ------------------
main._on_time_of_day_requested("evening")
evening = fake.clock_sets[-1]
assert main._fg_clock_offset == timedelta(0), main._fg_clock_offset
assert abs((main._scenario_clock.now_utc() - evening).total_seconds()) < 2

# -- 6: Quick Fly starts FlightGear at noon too ---------------------------------
main._last_aircraft_position = (19.0887, VABB_LON)
main.start_quick_fly()
quick = fake.clock_sets[-1]
expected_quick = time_of_day_target_utc("noon", main._noon_longitude_deg(), quick)
assert quick == expected_quick, (quick, expected_quick)
real_now = datetime.now(timezone.utc)
assert abs((main._scenario_clock.now_utc() - real_now).total_seconds()) < 10  # toolbar keeps the real time

main._autopilot = None
main.close()
print("NOON_START_OK")
