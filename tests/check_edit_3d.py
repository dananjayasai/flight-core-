"""Check: editing from the 3D View (docs/superpowers/specs/
2026-12-26-edit-from-3d-design.md). FlightCore's side only: the viewer's
messages are built by hand here.
1  edit_ops: offsets round-trip, a moved route keeps its leg lengths, an
   altitude shift is clamped, antenna heights become Position page fields;
2  validate_edit / validate_route_point accept the new gestures and refuse
   bad ones;
3  MainWindow (temporary database): dragging and Shift+dragging an
   aircraft, its route points, the SUT's start point and route, and a
   facility's antenna; route handles and units in the scene.
Run: python tests/check_edit_3d.py  ->  EDIT_3D_OK
Qt offscreen, temporary database only, no FlightGear, no viewer."""
import math
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.mapping.geo import destination_point_deg, haversine_distance_km  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.mapping.planned_route import PlannedRoute, PlannedWaypoint  # noqa: E402
from fgcore.view3d.edit_ops import (antenna_fields, enu_offset, offset_point, offset_route,  # noqa: E402
                                    shift_route_altitude)
from fgcore.view3d.scene_feed import EditRejected, validate_edit, validate_route_point  # noqa: E402


def refused(call) -> bool:
    """True when call() raises EditRejected."""
    try:
        call()
    except EditRejected:
        return True
    return False


# 1. edit_ops.
north, east = enu_offset(12.0, 77.0, *offset_point(12.0, 77.0, 1500.0, -2500.0))
assert abs(north - 1500.0) < 0.01 and abs(east + 2500.0) < 1.0, (north, east)
assert offset_point(0.0, 179.99, 0.0, 5000.0)[1] < -179.0, "wraps across the date line"
LAT0, LON0 = 12.0, 77.0
p1 = destination_point_deg(LAT0, LON0, 90.0, 30.0)
p2 = destination_point_deg(LAT0, LON0, 30.0, 30.0)
route = PlannedRoute("waypoints", (PlannedWaypoint(LAT0, LON0, 5000.0, 300.0), PlannedWaypoint(*p1),
                                   PlannedWaypoint(*p2, 8000.0)))
moved = offset_route(route, 20000.0, 10000.0)


def legs(r):
    return [haversine_distance_km(a.lat, a.lon, b.lat, b.lon) for a, b in zip(r.waypoints, r.waypoints[1:])]


assert all(abs(a - b) / a < 0.001 for a, b in zip(legs(route), legs(moved))), (legs(route), legs(moved))
assert abs(haversine_distance_km(LAT0, LON0, moved.waypoints[0].lat, moved.waypoints[0].lon) - math.hypot(20, 10)) < 0.05
pattern = PlannedRoute("pattern", pattern_kind="circle",
                       pattern_params={"center_lat": LAT0, "center_lon": LON0, "diameter_km": 20.0,
                                       "altitude_ft": 6000.0, "speed_kt": 300.0})
assert offset_route(pattern, 1000.0, 0.0).pattern_params["center_lat"] > LAT0
shifted = shift_route_altitude(route, 1000.0, 3000.0)
assert [w.altitude_ft for w in shifted.waypoints] == [6000.0, None, 9000.0], "blank stays blank"
assert shift_route_altitude(route, -10000.0, 3000.0).waypoints[0].altitude_ft == 1.0, "clamped above 0"
blank = PlannedRoute("waypoints", (PlannedWaypoint(LAT0, LON0), PlannedWaypoint(*p1)))
assert [w.altitude_ft for w in shift_route_altitude(blank, 500.0, 3000.0).waypoints] == [3500.0, None]
assert shift_route_altitude(pattern, 2000.0, 0.0).pattern_params["altitude_ft"] == 8000.0
assert antenna_fields(950.0, 900.0, sea=False, fixed_altitude=False) == {"mast_height_agl_m": 50.0}
assert antenna_fields(850.0, 900.0, sea=False, fixed_altitude=False) == {"mast_height_agl_m": 0.0}
assert antenna_fields(1234.56, 900.0, sea=False, fixed_altitude=True) == {"altitude_msl_m": 1234.6}
assert antenna_fields(30.0, 0.0, sea=True, fixed_altitude=False) == {"mast_height_agl_m": 30.0}
assert antenna_fields(900.0, 0.0, sea=True, fixed_altitude=False) == {"mast_height_agl_m": 500.0}

# 2. Validation.
markers = {1: MapMarker(MarkerKind.EMITTER_STATIC, "SAM", LAT0, LON0, id=1),
           2: MapMarker(MarkerKind.EMITTER_AIRBORNE, "Bandit", LAT0, LON0, id=2),
           3: MapMarker(MarkerKind.WAYPOINT, "W", LAT0, LON0, id=3)}
assert validate_edit({"id": "1", "antenna_alt_m": 950}, markers) == (1, {"antenna_alt_m": 950.0})
_, fields = validate_edit({"id": "2", "from": [LAT0, LON0], "to": list(offset_point(LAT0, LON0, 100.0, 0.0))},
                          markers)
assert abs(fields["offset_m"][0] - 100.0) < 0.01 and abs(fields["offset_m"][1]) < 0.01
assert validate_edit({"id": "2", "alt_delta_m": -150}, markers) == (2, {"alt_delta_m": -150.0})
for bad in ({"id": "2", "lat": 1, "lon": 2}, {"id": "2", "alt_delta_m": float("nan")},
            {"id": "2", "alt_delta_m": 1e9}, {"id": "2", "from": [LAT0, LON0], "to": [99, 0]},
            {"id": "1", "from": [LAT0, LON0], "to": [LAT0, LON0]}, {"id": "3", "antenna_alt_m": 1},
            {"id": "1", "antenna_alt_m": True}, {"id": "9", "alt_delta_m": 1}):
    assert refused(lambda: validate_edit(bad, markers)), bad
counts = {"sut": 3, "2": 2}
assert validate_route_point({"owner": "sut", "index": 0, "lat": 1.23456789, "lon": 2.0}, counts) == \
    ("sut", 0, {"lat": 1.234568, "lon": 2.0})
assert validate_route_point({"owner": "2", "index": 1, "alt_m": 3000}, counts) == ("2", 1, {"alt_m": 3000.0})
for bad in ({"owner": "1", "index": 0, "alt_m": 1}, {"owner": "sut", "index": 3, "alt_m": 1},
            {"owner": "sut", "index": True, "alt_m": 1}, {"owner": "2", "index": 0, "lat": 1},
            {"owner": "2", "index": 0, "lat": 91, "lon": 0}, {"owner": "2", "index": 0, "alt_m": "x"}):
    assert refused(lambda: validate_route_point(bad, counts)), bad

# 3. MainWindow.
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition  # noqa: E402
from fgcore.mapping.scenario_route import RouteWaypoint  # noqa: E402
from fgcore.view3d.scene_feed import DEFAULT_LAYERS  # noqa: E402

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "edit3d.sqlite3"))
main._scenario_info = ScenarioInfo(
    name="Edit3D", start_position=StartPosition("airborne", lat=LAT0, lon=LON0, altitude_ft=4000.0,
                                                speed_kt=250.0, heading_deg=90.0),
    route=(RouteWaypoint(*p1, 6000.0, 280.0), RouteWaypoint(*p2, 7000.0)))

# An aircraft flying a planned waypoint route.
air_id = main._on_emitter_added(LAT0 + 1.0, LON0, MarkerKind.EMITTER_AIRBORNE, "Bandit", 40.0, None,
                                None, None, None, None, None)
main._apply_marker_fields(air_id, {"planned_route": route})
scene = main.view3d_scene(dict(DEFAULT_LAYERS))
handles = {h["owner"]: h["points"] for h in scene["route_handles"]}
assert len(handles[str(air_id)]) == 3 and len(handles["sut"]) == 3, handles.keys()
assert abs(handles[str(air_id)][0]["alt_m"] - 5000.0 * 0.3048) < 1.0, handles[str(air_id)][0]
assert abs(handles["sut"][0]["alt_m"] - 4000.0 * 0.3048) < 1.0 and scene["units"] == {"air": "ft", "ground": "m"}

# Drag the aircraft: the whole route moves by the drag, keeping its shape.
to = offset_point(LAT0, LON0, 5000.0, 0.0)
main.view3d_edit({"type": "edit", "id": str(air_id), "from": [LAT0, LON0], "to": list(to)})
now = main._marker_by_id(air_id).planned_route
assert abs(haversine_distance_km(LAT0, LON0, now.waypoints[0].lat, now.waypoints[0].lon) - 5.0) < 0.01
assert all(abs(a - b) / a < 0.001 for a, b in zip(legs(route), legs(now)))
assert main._airborne_emitter_state[air_id]["plan"] is not None and main.isWindowModified()
# Shift+drag it up 300 m: every explicit altitude rises by ~984 ft.
main.view3d_edit({"type": "edit", "id": str(air_id), "alt_delta_m": 300.0})
now = main._marker_by_id(air_id).planned_route
assert abs(now.waypoints[0].altitude_ft - (5000.0 + 300.0 / 0.3048)) < 0.01 and now.waypoints[1].altitude_ft is None
# A route point dragged, then Shift+dragged.
main.view3d_route_point({"type": "route_point", "owner": str(air_id), "index": 1, "lat": 12.3, "lon": 77.4})
assert main._marker_by_id(air_id).planned_route.waypoints[1].lat == 12.3
main.view3d_route_point({"type": "route_point", "owner": str(air_id), "index": 1, "alt_m": 3048.0})
assert main._marker_by_id(air_id).planned_route.waypoints[1].altitude_ft == 10000.0
# The SUT: start point moved, then raised; a route waypoint raised and moved.
main.view3d_route_point({"type": "route_point", "owner": "sut", "index": 0, "lat": 12.01, "lon": 77.02})
start = main._scenario_info.start_position
assert (start.lat, start.lon, start.altitude_ft) == (12.01, 77.02, 4000.0)
main.view3d_route_point({"type": "route_point", "owner": "sut", "index": 0, "alt_m": 1524.0})
assert main._scenario_info.start_position.altitude_ft == 5000.0
main.view3d_route_point({"type": "route_point", "owner": "sut", "index": 2, "alt_m": 2438.4})
assert main._scenario_info.route[1].altitude_ft == 8000.0
main.view3d_route_point({"type": "route_point", "owner": "sut", "index": 1, "lat": 12.2, "lon": 77.3})
assert (main._scenario_info.route[0].lat, main._scenario_info.route[0].lon) == (12.2, 77.3)
assert refused(lambda: main.view3d_route_point({"type": "route_point", "owner": "sut", "index": 3, "alt_m": 1}))

# A pattern: no handles (it moves only with its aircraft), and a drag moves its centre.
main._apply_marker_fields(air_id, {"planned_route": pattern})
assert str(air_id) not in {h["owner"] for h in main.view3d_scene(dict(DEFAULT_LAYERS))["route_handles"]}
main.view3d_edit({"type": "edit", "id": str(air_id), "from": [LAT0, LON0], "to": list(to)})
assert abs(main._marker_by_id(air_id).planned_route.pattern_params["center_lat"] - to[0]) < 1e-6

# No plan: the drag moves its live position, Shift+drag its target altitude.
main._apply_marker_fields(air_id, {"planned_route": None})
state = main._airborne_emitter_state[air_id]
before = (state["lat"], state["lon"])
main.view3d_edit({"type": "edit", "id": str(air_id), "from": [LAT0, LON0], "to": list(to)})
assert abs(haversine_distance_km(*before, state["lat"], state["lon"]) - 5.0) < 0.01
alt_before = state.get("target_altitude_ft", state["altitude_ft"])
main.view3d_edit({"type": "edit", "id": str(air_id), "alt_delta_m": 304.8})
assert abs(state.get("target_altitude_ft", state["altitude_ft"]) - (alt_before + 1000.0)) < 0.01

# A facility on the terrain (no terrain loaded: ground 0 m) and at a fixed altitude.
sam_id = main._on_emitter_added(LAT0, LON0 + 1.0, MarkerKind.EMITTER_STATIC, "SAM", 40.0, None,
                                None, None, None, None, None)
main._on_object_properties_requested(sam_id)
main.view3d_edit({"type": "edit", "id": str(sam_id), "antenna_alt_m": 42.0})
assert main._marker_by_id(sam_id).mast_height_agl_m == 42.0
window = main._properties_windows.window(("marker", sam_id))
binding = next(b for b in window.bindings() if hasattr(b, "update_position"))
assert binding._form.marker_fields()["mast_height_agl_m"] == 42.0, "open Position page shows the 3D height"
main._apply_marker_fields(sam_id, {"altitude_msl_m": 800.0})
main.view3d_edit({"type": "edit", "id": str(sam_id), "antenna_alt_m": 950.0})
assert main._marker_by_id(sam_id).altitude_msl_m == 950.0 and main._marker_by_id(sam_id).mast_height_agl_m == 42.0
window.close()

# 4. The 3D right-click menu (the 2D Map's own, with the 3D items first)
# and double-click Properties. exec_context_menu is replaced so nothing is
# shown; build_context_menu gives the items it would show.
shown = []
main._map_panel.map_view.exec_context_menu = lambda *args: shown.append(args)


def menu_for(message):
    """(texts of the 3D items, texts of every top-level item) for a context message."""
    shown.clear()
    main.view3d_context({"type": "context", "screen_x": 10, "screen_y": 20, **message})
    if not shown:
        return None
    _pos, lat, lon, marker, extra = shown[0]
    menu, _handle = main._map_panel.map_view.build_context_menu(lat, lon, marker, extra)
    texts = [a.text() for a in menu.actions() if a.text()]
    menu.deleteLater()
    return [label for label, _call in extra], texts


extra, texts = menu_for({"object_id": str(sam_id), "lat": LAT0, "lon": LON0 + 1.0})
assert extra == ["Properties...", "Look at", "Hide in 3D"] and texts[:3] == extra, texts
assert "Move SUT Here..." in texts and 'Remove "SAM"' in texts, texts
assert menu_for({"object_id": None, "lat": None, "lon": None}) is None, "sky with nothing under it: no menu"
extra, texts = menu_for({"object_id": "sut", "lat": None, "lon": None})
assert texts == ["Properties..."], texts
main._apply_marker_fields(air_id, {"planned_route": route})
# The no-plan drags above were live commands, which keep it off its plan
# (and without route handles) until Reset to Start; this is what Reset does.
main._airborne_emitter_state[air_id]["live_override"] = False
extra, _ = menu_for({"route": {"owner": str(air_id), "index": 1}, "lat": LAT0, "lon": LON0})
assert extra == ["Delete Waypoint"], extra
assert menu_for({"route": {"owner": "sut", "index": 0}, "lat": LAT0, "lon": LON0})[0] == [], "start can't go"
assert menu_for({"route": {"owner": str(air_id), "index": 7}, "lat": LAT0, "lon": LON0})[0] == [], "stale handle"
extra, _ = menu_for({"leg": {"owner": str(air_id), "after": 0, "lat": 12.1, "lon": 77.1}, "lat": 12.1, "lon": 77.1})
assert extra == ["Insert Waypoint Here"], extra

# Running the items.
dict(shown[0][4])["Insert Waypoint Here"]()
waypoints = main._marker_by_id(air_id).planned_route.waypoints
assert len(waypoints) == 4 and (waypoints[1].lat, waypoints[1].lon) == (12.1, 77.1) and waypoints[1].altitude_ft is None
menu_for({"route": {"owner": str(air_id), "index": 1}, "lat": LAT0, "lon": LON0})
dict(shown[0][4])["Delete Waypoint"]()
assert main._marker_by_id(air_id).planned_route == route, "insert then delete gives the route back"
for _ in range(2):
    menu_for({"route": {"owner": str(air_id), "index": 0}, "lat": LAT0, "lon": LON0})
    dict(shown[0][4])["Delete Waypoint"]()
assert len(main._marker_by_id(air_id).planned_route.waypoints) == 2, "never below 2"
assert "at least 2" in main._view3d.panel.status_text(), main._view3d.panel.status_text()
sut_before = len(main._scenario_info.route)
menu_for({"leg": {"owner": "sut", "after": 0, "lat": 12.05, "lon": 77.05}, "lat": 12.05, "lon": 77.05})
dict(shown[0][4])["Insert Waypoint Here"]()
info = main._scenario_info
assert len(info.route) == sut_before + 1 and info.route[0].lat == 12.05
assert info.route[0].altitude_ft == round((info.start_position.altitude_ft + info.route[1].altitude_ft) / 2)
menu_for({"route": {"owner": "sut", "index": len(info.route)}, "lat": LAT0, "lon": LON0})
dict(shown[0][4])["Delete Waypoint"]()  # the last waypoint: the new last keeps an altitude
assert len(main._scenario_info.route) == sut_before and main._scenario_info.route[-1].altitude_ft is not None
menu_for({"object_id": str(sam_id), "lat": LAT0, "lon": LON0 + 1.0})
dict(shown[0][4])["Hide in 3D"]()
assert main._marker_by_id(sam_id).graphics.show_3d is False
sam_entry = next(o for o in main.view3d_scene(dict(DEFAULT_LAYERS))["objects"] if o["id"] == str(sam_id))
assert sam_entry.get("visible") is False, sam_entry
main.view3d_open_properties({"type": "open_properties", "id": str(sam_id)})
assert main._properties_windows.window(("marker", sam_id)) is not None
main._properties_windows.window(("marker", sam_id)).close()
main.view3d_open_properties({"type": "open_properties", "id": "999"})  # unknown: ignored
# The 2D Map's own right-click still goes through the same menu, with no 3D items.
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QContextMenuEvent  # noqa: E402

shown.clear()
view = main._map_panel.map_view
view.resize(400, 300)
view.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(200, 150), QPoint(700, 500)))
assert len(shown) == 1 and len(shown[0]) == 4 and shown[0][1] is not None, shown  # no extra items

main._set_scenario_modified(False)
main.close()
print("EDIT_3D_OK")
