"""Self-check of starting FlightGear at the scenario's start point and of
finding an object from the Object Browser:

  1. build_launch_args: an in-air start point gives --lat/--lon (no
     --airport) with its altitude, speed and heading; a runway start gives
     --airport and --runway.
  2. MainWindow._launch_location for an in-air scenario (heading towards
     route waypoint 1), a runway scenario and no scenario.
  3. WelcomeWindow: a startup probe that finds no FlightGear launches
     nothing, and the scenario hand-off then launches it; a FlightGear
     already running is connected to instead.
  4. The Quick Fly box round-trips its saved start point, and Quick Fly
     stores it as the scenario's in-air start.
  5. Object Browser double-click on an object asks to find it (scenario row
     still opens Properties); finding centres the 2D Map and flashes there.
  6. New scenarios default to an in-air start.

Run from the repository root:

    python tests/check_start_point_launch.py

Qt runs offscreen with a throwaway database; nothing is launched for real.
Prints START_POINT_LAUNCH_OK when every check passes."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.config import ConnectionSettings  # noqa: E402
from fgcore.launcher.flightgear_launcher import build_launch_args  # noqa: E402

# -- 1: launch arguments ----------------------------------------------------------
air = build_launch_args("C:/fg", "", "C:/ts", ConnectionSettings(), altitude_ft=5000, vc_kt=200, heading_deg=90,
                        start_point=(19.2, 73.1))
assert "--lat=19.2" in air and "--lon=73.1" in air, air
assert not any(a.startswith("--airport") for a in air), air
assert "--altitude=5000" in air and "--vc=200" in air and "--heading=90" in air, air
runway = build_launch_args("C:/fg", "VOBG", "C:/ts", ConnectionSettings(), altitude_ft=0, vc_kt=0, runway="27")
assert "--airport=VOBG" in runway and "--runway=27" in runway and not any(a.startswith("--lat") for a in runway)
plain = build_launch_args("C:/fg", "VOBG", "C:/ts", ConnectionSettings())
assert "--airport=VOBG" in plain and not any(a.startswith("--runway") for a in plain)
print("ok launch arguments")

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition  # noqa: E402
from fgcore.mapping.scenario_route import RouteWaypoint  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="start_point_launch_"))

# -- 2: launch location -------------------------------------------------------------
main = mw.MainWindow(db_path=str(tmp / "main.sqlite3"))
main._scenario_info = ScenarioInfo(name="Air", start_position=StartPosition(
    mode="airborne", lat=13.0, lon=77.0, altitude_ft=4000, speed_kt=180, heading_deg=270))
location = main._launch_location()
assert location == {"airport": "", "start_point": (13.0, 77.0), "altitude_ft": 4000, "vc_kt": 180,
                    "heading_deg": 270}, location
main._scenario_info.route = [RouteWaypoint(lat=13.5, lon=77.0, altitude_ft=4000, speed_kt=180)]
assert abs(main._launch_location()["heading_deg"] - 0.0) < 0.5, main._launch_location()  # due north to waypoint 1
main._scenario_info = ScenarioInfo(name="Rwy", start_position=StartPosition(mode="runway", airport_icao="VOBG",
                                                                            runway="09"))
assert main._launch_location() == {"airport": "VOBG", "runway": "09", "altitude_ft": 0.0, "vc_kt": 0.0}
main._scenario_info = None
assert set(main._launch_location()) == {"airport"} and main._launch_location()["airport"]
print("ok launch location")
main.close()

# -- 3: Welcome launches with the scenario, not at startup -------------------------
from fgcore.gui.widgets import welcome_window as ww  # noqa: E402

welcome = ww.WelcomeWindow(db_path=str(tmp / "welcome.sqlite3"), auto_launch=False)
launches = []
welcome._launch_flightgear_via_main_window = lambda: launches.append("launch")
welcome.show()
welcome._checking_for_running_flightgear = True
welcome._on_probe_result(False)  # startup probe: nothing running
assert launches == [] and welcome._launch_on_hand_off, launches
welcome._main_window.start_quick_fly(StartPosition(mode="airborne", lat=12.9, lon=77.6, altitude_ft=3000,
                                                    speed_kt=150))
welcome._hand_off()
assert launches == ["launch"] and not welcome._launch_on_hand_off, launches
print("ok Welcome launches FlightGear at the scenario hand-off")

connects = []
welcome2 = ww.WelcomeWindow(db_path=str(tmp / "welcome2.sqlite3"), auto_launch=False)
welcome2._launch_flightgear_via_main_window = lambda: launches.append("second")
welcome2._main_window.auto_connect = lambda: connects.append("connect")
welcome2.show()
welcome2._checking_for_running_flightgear = True
welcome2._on_probe_result(True)  # already running
assert connects == ["connect"] and not welcome2._launch_on_hand_off and launches == ["launch"]
print("ok an already-running FlightGear is connected to, not launched")

# -- 4: Quick Fly box and stored start ------------------------------------------------
from fgcore.gui.widgets.quick_fly_dialog import QuickFlyDialog  # noqa: E402

first = QuickFlyDialog(None, 13.1, 77.2)
assert abs(first.lat_spin.value() - 13.1) < 1e-6 and abs(first.lon_spin.value() - 77.2) < 1e-6
saved = {"lat": 19.1, "lon": 72.9, "altitude_ft": 6000.0, "speed_kt": 220.0, "heading_deg": 45.0}
welcome._settings_store.set_quick_fly_start(saved)
assert welcome._settings_store.get_quick_fly_start() == saved
again = QuickFlyDialog(welcome._settings_store.get_quick_fly_start(), 0.0, 0.0)
assert again.start_dict() == saved, again.start_dict()
position = again.start_position()
assert (position.mode, position.lat, position.altitude_ft, position.speed_kt) == ("airborne", 19.1, 6000.0, 220.0)
quick = welcome._main_window
quick.start_quick_fly(position)
assert quick._scenario_info.start_position == position
assert quick._launch_location()["start_point"] == (19.1, 72.9)
print("ok Quick Fly start point")

# -- 5: double-click finds the object ----------------------------------------------------
from fgcore.gui.widgets.object_browser_panel import ObjectBrowserPanel, SCENARIO_OBJECT_ID  # noqa: E402
from fgcore.gui.widgets import object_browser_panel as obp  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from PySide6.QtWidgets import QTreeWidgetItem  # noqa: E402

panel = ObjectBrowserPanel()
found, opened = [], []
panel.zoom_to_requested.connect(found.append)
panel.properties_requested.connect(opened.append)
row = QTreeWidgetItem()
row.setData(0, obp._ROLE_ROW_KIND, "object")
row.setData(0, obp._ROLE_OBJECT_ID, 7)
panel._on_item_double_clicked(row, 0)
row.setData(0, obp._ROLE_OBJECT_ID, SCENARIO_OBJECT_ID)
panel._on_item_double_clicked(row, 0)
assert found == [7] and opened == [SCENARIO_OBJECT_ID], (found, opened)

marker_id = quick._marker_store.add(MapMarker(MarkerKind.EMITTER_STATIC, "Radar A", 13.4, 77.7)).id
quick._refresh_markers()
quick._on_object_zoom_to_requested(marker_id)
view = quick._map_panel.map_view
assert view.center_latlon() == (13.4, 77.7), view.center_latlon()
assert view._flash is not None and view._flash[:2] == (13.4, 77.7) and view._flash_timer.isActive()
view._flash = (13.4, 77.7, view._flash[2] - 10.0)  # long past
view._on_flash_tick()
assert view._flash is None and not view._flash_timer.isActive()
print("ok double-click finds the object and flashes it")

# -- 6: new scenarios start in the air -----------------------------------------------------
dialog = quick.build_new_scenario_dialog()
assert dialog.scenario_info().start_position.mode == "airborne", dialog.scenario_info().start_position
print("ok new scenarios default to an in-air start")

for window in (welcome, welcome2):
    window._main_window.close()
    window.close()
print("START_POINT_LAUNCH_OK")
