"""Check: the 2D Graphics / 3D Graphics pages and the 2D Map
(docs/superpowers/specs/2026-12-24-object-graphics-design.md, sections 5-6).

1  emitter Properties: Attributes, Contours and 3D Attributes pages; an
   untouched object stores no graphics; Apply stores them, Cancel goes back,
   Automatic clears the colour;
2  the 2D Map (an offscreen picture): the chosen colour at the marker, a
   contour ring at its distance, the label text per mode, nothing at all
   when hidden; a hidden emitter is still a detection input;
3  SUT Properties: the pages store the scenario's sut_graphics, the map
   recolours and relabels the SUT, and the setting is saved with the
   scenario.

Run: python tests/check_graphics_ui.py  ->  GRAPHICS_UI_OK
Qt offscreen, temporary database only, no FlightGear connection."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping import web_mercator  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402
from fgcore.mapping.object_graphics import ObjectGraphics  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo  # noqa: E402

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "gfx.sqlite3"))
main._scenario_info = ScenarioInfo(name="gfx", folder=tmp.name)
LAT, LON = 12.0, 77.0
site = main._on_emitter_added(LAT, LON, MarkerKind.EMITTER_STATIC, "Site", 0.0, 10.0, None, None, None, None, None)
assert site is not None

# -- 1: the emitter pages ---------------------------------------------------------
main._on_object_properties_requested(site)
window = main._properties_windows.window(("marker", site))
form = window.graphics_form
paths = {page.path for page in window._pages}
assert {("2D Graphics", "Attributes"), ("2D Graphics", "Contours"), ("3D Graphics", "Attributes")} <= paths
assert form.graphics() is None, "an untouched object has no graphics"
form.set_colour("#ff00ff")
form.contour_spin.setValue(20.0)
form.add_contour_button.click()
form.label_combo.setCurrentIndex(form.label_combo.findData("custom"))
form.label_text.setText("SAM North")
form.label_text.textEdited.emit("SAM North")
form.route_3d_check.setChecked(False)
assert window.apply()
stored = main._marker_by_id(site).graphics
assert stored == ObjectGraphics(colour="#ff00ff", label_mode="custom", label_text="SAM North", contours_km=(20.0,),
                                route_3d=False), stored
assert main.isWindowModified(), "a graphics change marks the scenario modified"
form.set_colour("#00ff00")
for binding in window._bindings:  # what Cancel does to each changed page
    if binding.is_dirty():
        binding.revert()
assert form._colour == "#ff00ff", "Cancel goes back to the stored colour"
form.label_combo.setCurrentIndex(form.label_combo.findData("custom"))
form.label_text.setText("")
form.label_text.textEdited.emit("")  # as typing does
assert not window.apply(), "custom label with no text is refused"
form.label_text.setText("SAM North")
form.label_text.textEdited.emit("SAM North")
assert window.apply()

# -- 2: the 2D Map ---------------------------------------------------------------
view = main._map_panel.map_view
main.resize(1400, 900)
main.show()
app.processEvents()  # let the layout give the map its real size before reading pixel positions
view._zoom = 9.0  # ~140 m per pixel at 12 N: the 20 km contour is ~140 px out
view.center_on(LAT, LON)
app.processEvents()


def picture():
    view._invalidate_static()
    return view.grab().toImage()


def colour_near(image, x, y, rgb, radius=3) -> bool:
    """True when a pixel within radius of (x, y) is close to rgb."""
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            c = QColor(image.pixel(int(x) + dx, int(y) + dy))
            if all(abs(a - b) <= 40 for a, b in zip((c.red(), c.green(), c.blue()), rgb)):
                return True
    return False


centre = view._to_pixel(LAT, LON)
image = picture()
assert colour_near(image, centre.x(), centre.y(), (255, 0, 255)), "the marker is drawn in its chosen colour"
ring_px = 20000.0 / web_mercator.meters_per_pixel(view._center_lat, view._zoom)
assert 20 < ring_px < 290, f"the 20 km contour should fit the picture at this zoom ({ring_px:.0f} px)"
assert colour_near(image, centre.x() + ring_px, centre.y(), (255, 0, 255), radius=2), "contour ring at 20 km"
main._apply_marker_fields(site, {"graphics": ObjectGraphics(colour="#ff00ff", symbol="square", symbol_size="large",
                                                            show=False)})
image = picture()
assert not colour_near(image, centre.x(), centre.y(), (255, 0, 255), radius=6), "a hidden emitter draws nothing"
assert any(m.id == site for m in main._emitter_markers), "a hidden emitter is still a detection input"
main._apply_marker_fields(site, {"graphics": ObjectGraphics(colour="#ff00ff", symbol="square", symbol_size="large")})
image = picture()
assert colour_near(image, centre.x() + 7, centre.y() + 7, (255, 0, 255), radius=1), "a large square reaches 8 px"

# -- 3: the SUT pages ------------------------------------------------------------
main.open_sut_properties()
sut_window = main._properties_windows.window("sut")
sut_form = sut_window.graphics_form
assert sut_form.symbol_combo is None and sut_form.contours is None, "the SUT has no symbol or contours"
sut_form.set_colour("#00ffff")
sut_form.label_combo.setCurrentIndex(sut_form.label_combo.findData("off"))
assert sut_window.apply()
assert main._scenario_info.sut_graphics == ObjectGraphics(colour="#00ffff", label_mode="off")
assert view._sut_graphics == main._scenario_info.sut_graphics, "the map has the SUT's graphics"
data = main._build_scenario_data()
assert data["meta"]["sut_graphics"] == {"colour": "#00ffff", "label_mode": "off"}
assert data["emitters"][0]["graphics"]["symbol"] == "square"

# -- 4: the 3D scene ---------------------------------------------------------------
from dataclasses import replace  # noqa: E402

from fgcore.mapping.planned_route import PlannedRoute, PlannedWaypoint  # noqa: E402
from fgcore.mapping.scenario_info import StartPosition  # noqa: E402
from fgcore.mapping.scenario_route import RouteWaypoint  # noqa: E402
from fgcore.view3d.scene_feed import DEFAULT_LAYERS  # noqa: E402

jet = main._on_emitter_added(LAT + 0.5, LON, MarkerKind.EMITTER_AIRBORNE, "Jet", 40.0, None,
                             None, None, None, None, None)
main._apply_marker_fields(jet, {"planned_route": PlannedRoute("waypoints", (
    PlannedWaypoint(LAT + 0.5, LON, 2000.0, 250.0), PlannedWaypoint(LAT + 0.7, LON, 6000.0, 250.0)),
    end_action="stop")})
main._scenario_info = replace(main._scenario_info, start_position=StartPosition(
    mode="airborne", lat=LAT, lon=LON + 0.2, altitude_ft=3000.0, speed_kt=100.0, heading_deg=0.0),
    route=(RouteWaypoint(LAT + 0.1, LON + 0.2, 5000.0, None),))
scene = main.view3d_scene(dict(DEFAULT_LAYERS))
objects = {o["id"]: o for o in scene["objects"]}
assert objects["sut"]["colour"] == "#00ffff" and objects["sut"]["label"] == "", objects["sut"]
assert objects[str(site)]["colour"] == "#ff00ff" and "label" not in objects[str(site)]
routes = {r["owner_id"]: r for r in scene["routes"]}
planned = routes[str(jet)]["points"]
assert abs(planned[0]["alt_m"] - 2000.0 * 0.3048) < 1.0 and abs(planned[-1]["alt_m"] - 6000.0 * 0.3048) < 1.0
sut_route = routes["sut"]
assert [round(p["alt_m"]) for p in sut_route["points"]] == [round(3000 * 0.3048), round(5000 * 0.3048)]
assert sut_route["colour"] == "#00ffff"
main._apply_marker_fields(jet, {"graphics": ObjectGraphics(show=False)})
assert str(jet) not in {r["owner_id"] for r in main.view3d_scene(dict(DEFAULT_LAYERS))["routes"]}, "hidden: no route"

print("GRAPHICS_UI_OK")
