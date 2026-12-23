"""Check: flying and editing planned routes in the app (docs/superpowers/
specs/2026-12-23-routes-and-positions-design.md, sections 5-7).

1  an airborne emitter with a planned route sits at waypoint 1 while the
   scenario waits at its start, flies the route after Start Scenario (its
   position is the timeline's), and is back at waypoint 1 after Reset;
2  a live Flight Control command takes it off the plan until Reset;
3  the planned route survives a scenario save and open (schema 6);
4  the Route page: table, read-only Arrival/Climb, red rows, Convert to
   waypoints, Pick on Map, Apply stores the route;
5  dragging a planned waypoint on the 2D Map moves it in the marker and on
   an open Route page.

Run: python tests/check_planned_route_ui.py  ->  PLANNED_ROUTE_UI_OK
Qt offscreen, temporary database only, no FlightGear connection."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402
from fgcore.mapping.planned_route import PlannedRoute, PlannedWaypoint, build_timeline  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo  # noqa: E402
from fgcore.scenario_clock import SimElapsedClock  # noqa: E402


class FakeTime:
    """A monotonic clock the check moves by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


LAT0, LON0 = 12.0, 77.0
p1 = destination_point_deg(LAT0, LON0, 90.0, 30.0)
p2 = destination_point_deg(LAT0, LON0, 30.0, 30.0)
plan = PlannedRoute("waypoints", (
    PlannedWaypoint(LAT0, LON0, 5000.0, 300.0),
    PlannedWaypoint(*p1, 8000.0, 350.0, 3.0, 2.0),
    PlannedWaypoint(*p2),
), end_action="repeat")
timeline = build_timeline(plan)

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "plan.sqlite3"))
fake_time = FakeTime()
main._sim_elapsed_clock = SimElapsedClock(monotonic=fake_time)
marker_id = main._on_emitter_added(LAT0 + 1.0, LON0, MarkerKind.EMITTER_AIRBORNE, "Bandit", 40.0, None,
                                   None, None, None, None, None)
assert marker_id is not None
main._apply_marker_fields(marker_id, {"planned_route": plan})
state = main._airborne_emitter_state[marker_id]
assert state["plan"] is not None, "Apply builds the plan"


def tick_and_check(t: float, what: str) -> None:
    """One emitter tick; the emitter must be where the timeline says at t."""
    main._on_airborne_emitter_tick()
    expected = timeline.state_at(t)
    distance_m = haversine_distance_km(state["lat"], state["lon"], expected.lat, expected.lon) * 1000.0
    assert distance_m < 1.0, f"{what}: {distance_m:.1f} m off the plan"
    assert abs(state["altitude_ft"] - expected.altitude_ft) < 0.01, what
    assert abs(state["speed_kt"] - expected.speed_kt) < 0.01, what


# -- 1: waits at its start, flies after Start Scenario, back after Reset -------
main._scenario_info = ScenarioInfo(name="plan", folder=tmp.name)
main._apply_scenario_start()
assert main._scenario_start_armed and main._plan_start_sim is None
tick_and_check(0.0, "waiting at the start")
fake_time.now += 50.0  # paused: the scenario clock doesn't move
tick_and_check(0.0, "still waiting while paused")
main._set_live_playing(True)
fake_time.now += 120.0
tick_and_check(120.0, "flying 120 s after Start Scenario")
fake_time.now += 400.0
tick_and_check(520.0, "flying 520 s after Start Scenario")
main.reset_to_start()
tick_and_check(0.0, "back at the start after Reset to Start")

# -- 2: a live command overrides the plan until Reset --------------------------
main._set_live_playing(True)
fake_time.now += 30.0
tick_and_check(30.0, "flying again")
far = destination_point_deg(LAT0, LON0, 180.0, 80.0)
main._on_airborne_emitter_edited(marker_id, *far, 4000.0, 90.0, 200.0)
assert state["live_override"]
fake_time.now += 10.0
main._on_airborne_emitter_tick()
assert haversine_distance_km(state["lat"], state["lon"], *far) < 2.0, "live command, not the plan"
main.reset_to_start()
assert not state["live_override"]
tick_and_check(0.0, "Reset hands it back to the plan")

# -- 3: save and open keep the plan (schema 6) ---------------------------------
path = str(Path(tmp.name) / "plan.json")
assert main._write_scenario(path)
assert main.open_scenario_file(path)
loaded = [m for m in main._marker_store.load_all() if m.kind is MarkerKind.EMITTER_AIRBORNE]
assert len(loaded) == 1 and loaded[0].planned_route == plan, loaded
marker_id = loaded[0].id
state = main._airborne_emitter_state[marker_id]
assert state["plan"] is not None
tick_and_check(0.0, "opened scenario waits at the plan's start")

# -- 4: the Route page ---------------------------------------------------------
from PySide6.QtCore import Qt  # noqa: E402

from fgcore.gui.widgets.planned_route_form import COL_ARRIVAL, COL_CLIMB, COL_LAT, _mmss  # noqa: E402

main._on_object_properties_requested(marker_id)
window = main._properties_windows.window(("marker", marker_id))
form, binding = window.planned_route_form, window.planned_route_binding
assert form.type_combo.currentData() == "waypoints" and form.table.rowCount() == 3
assert form.table.item(1, COL_ARRIVAL).text() == _mmss(timeline.arrival_times_sec[1])
assert form.table.item(1, COL_CLIMB).text() == f"{timeline.leg_climb_fpm[1]:+.0f}"
assert not form.table.item(1, COL_ARRIVAL).flags() & Qt.ItemIsEditable, "Arrival is read-only"
assert "km" in form.total_label.text() and "one lap" in form.total_label.text()
form.table.item(0, COL_LAT).setText("abc")
assert binding.is_dirty()
errors = binding.validation_errors()
assert "0" in errors, errors
binding.show_errors(errors)
assert form.table.item(0, COL_LAT).background().color().alpha() > 0, "row 0 tinted"
assert form.error_label.isVisibleTo(form) and form.error_label.text()
binding.revert()
assert binding.validation_errors() == {} and not binding.is_dirty()

# Pick on Map through MainWindow: the finished route builder fills the table.
q1 = destination_point_deg(LAT0, LON0, 0.0, 20.0)
q2 = destination_point_deg(*q1, 90.0, 20.0)
main._on_pick_planned_route(marker_id, False)
main._on_multi_point_route_requested([(LAT0, LON0), q1, q2], False)
assert form.table.rowCount() == 3 and form.route().waypoints[0].speed_kt == 300.0
assert form.route().waypoints[1].speed_kt is None and binding.is_dirty()
binding.apply()
stored = main._marker_by_id(marker_id).planned_route
assert stored == form.route() and abs(stored.waypoints[2].lat - q2[0]) < 1e-5  # the table shows 5 decimals
assert state["plan"] is not None and 60.0 < state["plan"].lap_length_km < 68.3, "plan rebuilt from the picked route"
assert any(mid == marker_id and len(dots) == 3 for mid, _n, _p, dots in main._map_panel.map_view._planned_routes)

# Pattern: centre picked on the map, size fields, Convert to waypoints.
form.type_combo.setCurrentIndex(form.type_combo.findData("pattern"))
form.kind_combo.setCurrentIndex(form.kind_combo.findData("circle"))
main._on_pick_planned_route(marker_id, True)
main._on_insert_map_click(LAT0 + 0.5, LON0 + 0.5, MarkerKind.EMITTER_AIRBORNE)
assert abs(form.center_lat_spin.value() - (LAT0 + 0.5)) < 1e-6, "pattern centre from the map click"
assert len([m for m in main._marker_store.load_all() if m.kind is MarkerKind.EMITTER_AIRBORNE]) == 1, "no object created"
form.set_pattern_fields({"diameter_km": 8.0, "altitude_ft": 6000.0, "speed_kt": 250.0, "clockwise": True})
assert binding.validation_errors() == {} and "6000 ft" in form.pattern_summary.text()
form.convert_button.click()
assert form.type_combo.currentData() == "waypoints" and form.table.rowCount() >= 8
assert form.end_combo.currentData() == "repeat"
binding.revert()

# -- 5: dragging a planned waypoint on the map ----------------------------------
moved_to = destination_point_deg(LAT0, LON0, 45.0, 15.0)
main._on_planned_route_point_moved(marker_id, 1, *moved_to)
stored = main._marker_by_id(marker_id).planned_route
assert (stored.waypoints[1].lat, stored.waypoints[1].lon) == moved_to
assert abs(form.route().waypoints[1].lat - moved_to[0]) < 1e-5, "clean page shows the drag"
assert main.isWindowModified()

print("PLANNED_ROUTE_UI_OK")
