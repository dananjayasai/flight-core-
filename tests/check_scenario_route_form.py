"""Check for SUT Properties > Basic > Scenario Route (ScenarioRouteForm):

1  set_values fills one row per waypoint, blanks stay blank, and
   apply_to reads the same route back;
2  the Climb column shows each leg's rate and is red past the limit;
3  Add puts a point 5 km on; Move Up/Down and Remove reorder and delete;
4  set_picked_points replaces the rows with blank altitude/speed;
5  an unreadable cell becomes a validation error under the table;
6  the page in the real SUT Properties window applies a typed route to
   the scenario, reload_if_clean refreshes it after an outside change, and
   Pick on Map fills it from clicked map points.

Run from the repository root:

    python tests/check_scenario_route_form.py

Qt offscreen, temporary database only. Prints SCENARIO_ROUTE_FORM_OK when
every check passes."""

import math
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
from fgcore.gui.widgets.scenario_route_form import (  # noqa: E402
    COL_ALT, COL_CLIMB, COL_LAT, COL_SPEED, ScenarioRouteForm,
)
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition, validate_scenario_info  # noqa: E402
from fgcore.mapping.scenario_route import RouteWaypoint  # noqa: E402

START = StartPosition(mode="airborne", lat=12.0, lon=77.0, altitude_ft=3000.0, speed_kt=100.0, heading_deg=90.0)
p1 = destination_point_deg(12.0, 77.0, 90.0, 10.0)
p2 = destination_point_deg(*p1, 90.0, 1.0)
ROUTE = (RouteWaypoint(*p1, 3500.0, 120.0), RouteWaypoint(*p2, 6000.0, None))
info = ScenarioInfo(name="Form", folder=tempfile.mkdtemp(), start_position=START, route=ROUTE)

form = ScenarioRouteForm()
changes = []
form.changed.connect(lambda: changes.append(1))

# 1. Fill and read back.
form.set_values(info)
assert form.table.rowCount() == 2 and not changes, (form.table.rowCount(), changes)
assert form.table.item(0, COL_ALT).text() == "3500" and form.table.item(1, COL_SPEED).text() == ""
read = form.apply_to(info).route
assert len(read) == 2 and read[0].altitude_ft == 3500.0 and read[1].speed_kt is None, read
assert abs(read[1].altitude_ft - 6000.0) < 1e-9 and abs(read[0].lat - p1[0]) < 1e-5, read

# 2. Climb column: leg 1 climbs 500 ft over 10 km (gentle); leg 2 climbs
#    2500 ft over 1 km at 120 kt (steep, red).
climb0, climb1 = form.table.item(0, COL_CLIMB), form.table.item(1, COL_CLIMB)
assert climb0.text().startswith("+") and climb1.text().startswith("+"), (climb0.text(), climb1.text())
assert climb1.foreground().color().name() == "#d9534f", climb1.foreground().color().name()
assert climb0.foreground().color().name() != "#d9534f"

# 3. Add, move, remove.
form._on_add()
assert form.table.rowCount() == 3 and changes, form.table.rowCount()
added = form.route()[2]
assert abs(haversine_distance_km(p2[0], p2[1], added.lat, added.lon) - 5.0) < 0.01
form.table.selectRow(2)
form._move_selected(-1)
assert abs(form.route()[1].lat - added.lat) < 1e-5 and form.table.currentRow() == 1
form._on_remove()
assert form.table.rowCount() == 2 and abs(form.route()[1].lat - p2[0]) < 1e-5

# 4. Picked points.
form.set_picked_points([(12.5, 77.5), (12.6, 77.6), (12.7, 77.7)])
picked = form.route()
assert len(picked) == 3 and all(w.altitude_ft is None and w.speed_kt is None for w in picked), picked

# 5. Unreadable cell.
form.table.item(0, COL_LAT).setText("abc")
assert math.isnan(form.route()[0].lat)
errors = validate_scenario_info(form.apply_to(info))
assert "latitude" in errors["route"], errors
form.show_errors(errors)
assert form._error_label.isVisibleTo(form) and "latitude" in form._error_label.text()

# 6. The real page.
mw.DB_PATH = os.path.join(tempfile.mkdtemp(), "check.db")
main = mw.MainWindow(db_path=mw.DB_PATH)
main._scenario_info = info
main.open_sut_properties(page=("Basic", "Scenario Route"))
window = main._properties_windows.window("sut")
page_form = window.scenario_route_form
assert page_form.table.rowCount() == 2
page_form.table.item(0, COL_ALT).setText("4500")
assert window.scenario_route_binding.is_dirty()
assert window.apply(), "Apply refused a valid route"
assert main._scenario_info.route[0].altitude_ft == 4500.0, main._scenario_info.route
main._scenario_info = replace(main._scenario_info, route=main._scenario_info.route[1:])
window.scenario_route_binding.reload_if_clean()
assert page_form.table.rowCount() == 1, page_form.table.rowCount()
# Pick on Map: arms the route builder; the finished clicks fill the page
# instead of flying a route.
view = main._map_panel.map_view
page_form.pick_on_map_requested.emit()
assert main._scenario_route_pick_pending and view._route_builder_fly_with_sut is not None
view.multi_point_route_requested.emit([(13.0, 78.0), (13.1, 78.1), (13.2, 78.2)], True)
view.armed_kind_consumed.emit()
assert page_form.table.rowCount() == 3 and main._sut_pattern is None, page_form.table.rowCount()
assert not main._scenario_route_pick_pending
window.reject()
main._set_scenario_modified(False)
main.close()

print("SCENARIO_ROUTE_FORM_OK")
