"""Check for running a scenario route (docs/superpowers/specs/
2026-12-23-scenario-route-start-design.md, sections 3-5):

1  opening a scenario with a route places the SUT at the start pointed at
   waypoint 1, shows Start Scenario, and draws the route (draggable);
2  a waypoint dragged on the map is stored and marks the scenario modified;
3  Start Scenario un-pauses, starts the route as a SUT pattern carrying the
   profile, engages Speed Hold, hides the button and locks the route;
4  along the route the altitude and speed targets follow the profile
   (steady climb, per-leg speed);
5  past the last waypoint everything pauses and "Scenario finished" shows;
6  Reset to Start arms the start again;
7  a scenario without a route: Start Scenario only un-pauses.

Run from the repository root:

    python tests/check_scenario_route_run.py

Qt offscreen, temporary database only, a fake FlightGear connection that
records what it was sent. Prints SCENARIO_ROUTE_RUN_OK when every check
passes."""

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.autopilot.controller import SPEED_LOCK_PATH, TARGET_ALTITUDE_PATH, TARGET_SPEED_PATH  # noqa: E402
from fgcore.mapping.geo import destination_point_deg  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition  # noqa: E402
from fgcore.mapping.scenario_route import RouteWaypoint  # noqa: E402
from fgcore.models.telemetry import TelemetrySample  # noqa: E402


class FakeAutopilot:
    """Stands in for AutopilotController: every call is recorded in
    self.calls as (method name, args)."""

    def __init__(self):
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.calls.append((name, args))

    def named(self, name: str) -> list[tuple]:
        return [args for method, args in self.calls if method == name]


def sample_at(lat: float, lon: float) -> TelemetrySample:
    """A level, airborne telemetry sample at lat/lon heading east at 120 kt."""
    return TelemetrySample(0.0, lat, lon, 4000.0, 4000.0, 120.0, 120.0, 0.0, 90.0, 0.0, 0.0, 0.6, 2300.0, 50.0, False)


START_LAT, START_LON = 12.0, 77.0
wp1 = destination_point_deg(START_LAT, START_LON, 90.0, 10.0)
wp2 = destination_point_deg(*wp1, 90.0, 10.0)
start = StartPosition(mode="airborne", lat=START_LAT, lon=START_LON, altitude_ft=3000.0, speed_kt=100.0, heading_deg=0.0)
route = (RouteWaypoint(*wp1, None, 120.0), RouteWaypoint(*wp2, 5000.0, None))

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "route.sqlite3"))
fake = FakeAutopilot()
main._autopilot = fake
view = main._map_panel.map_view
toolbar = main._animation_toolbar

# -- 1: open: at the start, pointed at waypoint 1, button shown, route drawn -----
main._scenario_info = ScenarioInfo(name="route", folder=tmp.name, start_position=start, route=route)
main._apply_scenario_start()
repositions = fake.named("reposition_in_air")
assert len(repositions) == 1, repositions
assert abs(repositions[0][3] - 90.0) < 0.5, repositions  # heading toward waypoint 1, not the 0 deg typed
assert main._scenario_start_armed and toolbar.start_scenario_action().isVisible()
assert len(view._scenario_route) == 2 and view._scenario_route_editable, view._scenario_route
assert view._scenario_route[0][2] == "1 - (4000 ft)" and view._scenario_route[1][2] == "2 - 5000 ft", view._scenario_route

# -- 2: drag a waypoint --------------------------------------------------------
main._set_scenario_modified(False)
view.scenario_route_point_moved.emit(0, wp1[0] + 0.01, wp1[1])
assert abs(main._scenario_info.route[0].lat - (wp1[0] + 0.01)) < 1e-9, main._scenario_info.route
assert main.isWindowModified()
view.scenario_route_point_moved.emit(0, *wp1)  # put it back for the run

# -- 3: Start Scenario ---------------------------------------------------------
fake.calls.clear()
toolbar.start_scenario_requested.emit()
assert ("set_paused", (False,)) in fake.calls, fake.calls
pattern = main._sut_pattern
assert pattern is not None and pattern["pattern_params"]["scenario_route"] is not None
assert any(args[0] == SPEED_LOCK_PATH for args in fake.named("set_axis_mode")), fake.named("set_axis_mode")
assert not main._scenario_start_armed and not toolbar.start_scenario_action().isVisible()
assert not view._scenario_route_editable

# -- 4: targets follow the profile ------------------------------------------------
for km in range(1, 16):
    main._update_sut_pattern_guidance(sample_at(*destination_point_deg(START_LAT, START_LON, 90.0, km)))
assert main._sut_pattern is not None, "route ended early"
# Allow the next target straight away, then fly to 15.5 km: half-way along
# leg 2 is 4500 ft (3000 -> 5000 over 20 km), leg 2 speed carries 120 kt.
fake.calls.clear()
sent = main._sut_pattern["route_targets_sent"]
sent["altitude"] = (sent["altitude"][0], 0.0)
sent["speed"] = (0.0, 0.0)
main._update_sut_pattern_guidance(sample_at(*destination_point_deg(START_LAT, START_LON, 90.0, 15.5)))
altitude_targets = [args[1] for args in fake.named("set_property") if args[0] == TARGET_ALTITUDE_PATH]
speed_targets = [args[1] for args in fake.named("set_property") if args[0] == TARGET_SPEED_PATH]
assert altitude_targets and abs(altitude_targets[-1] - 4550.0) < 30.0, altitude_targets
assert speed_targets == [120.0], speed_targets

# -- 5: the end pauses everything ---------------------------------------------
fake.calls.clear()
for km in (16, 17, 18, 19, 19.9, 20.3):
    main._update_sut_pattern_guidance(sample_at(*destination_point_deg(START_LAT, START_LON, 90.0, km)))
    if main._sut_pattern is None:
        break
assert main._sut_pattern is None, "the route did not finish"
assert ("set_paused", (True,)) in fake.calls, fake.calls
assert not main._live_playing
assert "Scenario finished" in main.statusBar().currentMessage(), main.statusBar().currentMessage()

# -- 6: Reset to Start arms again ---------------------------------------------
main.reset_to_start()
assert main._scenario_start_armed and toolbar.start_scenario_action().isVisible()
assert view._scenario_route_editable

# -- 7: no route: Start only un-pauses ------------------------------------------
main._scenario_info = replace(main._scenario_info, route=())
main._apply_scenario_start()
assert view._scenario_route == [], view._scenario_route
fake.calls.clear()
toolbar.start_scenario_requested.emit()
assert ("set_paused", (False,)) in fake.calls and main._sut_pattern is None

main._autopilot = None
main._set_scenario_modified(False)
main.close()
print("SCENARIO_ROUTE_RUN_OK")
