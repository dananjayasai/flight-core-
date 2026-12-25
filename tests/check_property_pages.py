"""Self-check of the STK-style Properties pages (sub-project D,
docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md): group
headers in the page tree, error-page routing, every window's page tree,
the new Terrain, Global Attributes, Position, AzElMask and Description
pages, and the per-emitter description's round trip through the database
and scenario files. Run from the repository root:

    python tests/check_property_pages.py

It runs Qt offscreen, uses a temporary database (never the real
flightgear_logs.sqlite3), prints PROPERTY_PAGES_OK when every check
passes and stops at the first failing assert otherwise. Plain asserts,
no test framework."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage  # noqa: E402

app = QApplication.instance() or QApplication([])


# -- 1. Group headers and error pages (spec section 3) ------------------------

class _Binding(EditBinding):
    """A binding whose validation errors and error page the test sets."""

    def __init__(self):
        super().__init__()
        self.errors: dict[str, str] = {}
        self.page_for_errors: tuple[str, ...] | None = None
        self.applied = 0

    def validation_errors(self):
        return dict(self.errors)

    def error_page(self, errors):
        return self.page_for_errors

    def apply(self):
        self.applied += 1
        self.set_dirty(False)

    def revert(self):
        self.set_dirty(False)


binding = _Binding()
window = PropertiesWindow("Test", [
    PropertyPage(("Basic", "Time"), QLabel("time"), binding),
    PropertyPage(("Basic", "Description"), QLabel("description"), binding),
    PropertyPage(("2D Graphics", "Range"), QLabel("range"), binding),
    PropertyPage(("Attachments",), QLabel("attachments")),
])
tree = window._tree
assert [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())] == [
    "Basic", "2D Graphics", "Attachments"], "headers are created once, in page order"
basic = tree.topLevelItem(0)
assert [basic.child(i).text(0) for i in range(basic.childCount())] == ["Time", "Description"]
assert window.current_page_path() == ("Basic", "Time"), "the first page opens first"
assert window.page_paths() == [("Basic", "Time"), ("Basic", "Description"), ("2D Graphics", "Range"),
                               ("Attachments",)], "headers are not pages"

window.select_page(("2D Graphics",))
assert window.current_page_path() == ("2D Graphics", "Range"), "a header selects its first child"
window.select_page(("Attachments",))
tree.setCurrentItem(basic)
assert window.current_page_path() == ("Basic", "Time"), "clicking a header shows its first child"

window.set_page_hidden(("Basic", "Time"), True)
window.select_page(("Basic",))
assert window.current_page_path() == ("Basic", "Description"), "a header skips hidden children"
window.set_page_hidden(("Basic", "Time"), False)

binding.set_dirty(True)
binding.errors = {"name": "Enter a name."}
binding.page_for_errors = ("Basic", "Description")
window.select_page(("Attachments",))
assert window.apply() is False and binding.applied == 0
assert window.current_page_path() == ("Basic", "Description"), "Apply shows the page the binding names"
binding.page_for_errors = None
window.select_page(("Attachments",))
assert window.apply() is False
assert window.current_page_path() == ("Basic", "Time"), "without an error page, the binding's first page"
binding.errors = {}
assert window.apply() is True and binding.applied == 1
window.reject()


# -- 2. Per-emitter description: database, store and scenario file (spec 4.5) --

import sqlite3  # noqa: E402
import tempfile  # noqa: E402

from fgcore.flightlog import database  # noqa: E402
from fgcore.mapping.marker_store import MarkerStore  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.mapping.scenario import SCHEMA_VERSION, build_scenario_dict, validate_scenario_dict  # noqa: E402

temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db_path = Path(temp_dir.name) / "check.sqlite3"
store = MarkerStore(db_path)
facility = store.add(MapMarker(MarkerKind.EMITTER_STATIC, "SAM North", 13.0, 77.5, description="SA-6 battery"))
plain = store.add(MapMarker(MarkerKind.EMITTER_SHIP, "Ship 1", 13.1, 77.6))
loaded = {m.id: m for m in store.load_all()}
assert loaded[facility.id].description == "SA-6 battery"
assert loaded[plain.id].description == "", "a marker without a description reads as empty"
store.update_fields(plain.id, description="Picket ship\nsecond line")
assert {m.id: m for m in store.load_all()}[plain.id].description == "Picket ship\nsecond line"
store.close()

# A database made before the column existed gains it, and its rows read "".
old_path = Path(temp_dir.name) / "old.sqlite3"
old = sqlite3.connect(old_path)
old.execute(
    "CREATE TABLE map_markers (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, "
    "lat REAL NOT NULL, lon REAL NOT NULL, range_km REAL, mast_height_agl_m REAL)"
)
old.execute("INSERT INTO map_markers (kind, name, lat, lon) VALUES ('emitter_static', 'Old', 1.0, 2.0)")
old.commit()
old.close()
old_store = MarkerStore(old_path)
assert [m.description for m in old_store.load_all()] == [""]
old_store.close()

# Scenario files: "description" is optional, and must be a string if present.
base_emitter = {"kind": "emitter_static", "name": "SAM North", "lat": 13.0, "lon": 77.5, "attachments": []}
assert validate_scenario_dict(build_scenario_dict("S", [base_emitter], None, None)) == []
assert validate_scenario_dict(build_scenario_dict("S", [dict(base_emitter, description="notes")], None, None)) == []
errors = validate_scenario_dict(build_scenario_dict("S", [dict(base_emitter, description=5)], None, None))
assert errors == ["emitters[0]: 'description' must be a string if present"], errors
assert SCHEMA_VERSION == 9, "scenario files are at version 9 (scenario-wide settings)"
assert "description" in database.EDITABLE_MARKER_COLUMNS


# -- 3. Terrain horizon mask and ground height readout (spec 4.3, 4.4) -------

import math  # noqa: E402

from fgcore.gui.widgets.terrain_widgets import AzElMaskPage, ground_height_lines, mask_summary  # noqa: E402
from fgcore.los.engine import AzElMask
from fgcore.los.terrain_mask import AZ_STEP_DEG as AZIMUTH_STEP_DEG  # noqa: E402


class _Terrain:
    """A terrain library stand-in: 800 m ground, rising to 1100 m (a
    300 m ridge) north of 13.05 N, with coverage only south of 14 N."""

    def has_coverage(self, lat, lon):
        return lat < 14.0

    def height_m(self, lat, lon):
        return 1100.0 if 13.05 < lat < 14.0 else 800.0

    # The vectorised reads horizon tables (terrain_mask) use: same rule as height_m, per point.
    def heights_m(self, lats, lons):
        import numpy as np
        lats = np.asarray(lats)
        return np.where((lats > 13.05) & (lats < 14.0), 1100.0, 800.0)

    def post_spacing_m(self, lat, lon):
        return 90.0


class _NoTerrain:
    def has_coverage(self, lat, lon):
        return False

    def height_m(self, lat, lon):
        return 0.0

    def heights_m(self, lats, lons):
        import numpy as np
        return np.zeros(np.shape(lats))

    def post_spacing_m(self, lat, lon):
        return 90.0


assert ground_height_lines(_Terrain(), 13.0, 77.5, 15.0) == (
    "Ground height: 800.0 m (terrain)", "Antenna height: 815.0 m above sea level")
assert ground_height_lines(None, 13.0, 77.5, 10.0) == (
    "Ground height: no terrain data here (sea level, 0 m, is used)", "Antenna height: 10.0 m above sea level")
assert ground_height_lines(_Terrain(), 15.0, 77.5, 10.0)[0].startswith("Ground height: no terrain data")

flat = AzElMask(13.0, 77.5, 10.0, _NoTerrain())
profile = flat.horizon_profile()
assert len(profile) == round(360 / AZIMUTH_STEP_DEG) and profile[0][0] == 0.0 and profile[1][0] == AZIMUTH_STEP_DEG
assert len({el for _az, el in profile}) == 1, "smooth earth: every azimuth sees the same horizon"
# A 10 m mast over a smooth 4/3 earth: horizon dip of about sqrt(2h/R_eff).
dip_deg = -math.degrees(math.sqrt(2 * 10.0 / (6371000.0 * 4 / 3)))
assert abs(profile[0][1] - dip_deg) < 0.005, (profile[0][1], dip_deg)
assert "smooth earth" in mask_summary(flat)

ridge = AzElMask(13.0, 77.5, 815.0, _Terrain())
by_az = dict(ridge.horizon_profile())
assert by_az[0.0] > 2.5, "the ridge to the north raises the mask"
assert by_az[180.0] < 0.0, "flat ground to the south stays below the horizon"
summary = mask_summary(ridge)
assert "at azimuth 0°" in summary and "DTED terrain" in summary, summary

masks = [ridge]
page = AzElMaskPage(lambda: masks[0])
page.show()
assert page.plot.profile == ridge.horizon_profile() and page.summary.text() == summary
masks[0] = None
page.hide()
page.show()
assert page.plot.profile == [] and "No mask" in page.plot.message, "refreshed on every show"
page.close()


# -- 4. Emitter Properties trees, Position lines, Description and MainWindow --

from PySide6.QtWidgets import QMessageBox, QWidget  # noqa: E402

from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog  # noqa: E402
from fgcore.gui.widgets.object_property_pages import ViewshedForm, build_emitter_properties_window  # noqa: E402

for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)


def _noop(*_args):
    return None


# Graphics pages (group B): Attributes first in each group, as in STK.
graphics_paths = [("2D Graphics", "Attributes"), ("2D Graphics", "Range"), ("2D Graphics", "Contours"),
                  ("3D Graphics", "Attributes"), ("3D Graphics", "Model")]
ground_paths = [("Basic", "Position"), ("Basic", "AzElMask"), ("Basic", "Description"), ("Attachments",)] \
    + graphics_paths
for kind in (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_SHIP, MarkerKind.EMITTER_MARINE):
    w = build_emitter_properties_window(MapMarker(kind, "E", 13.0, 77.5, id=5), "m.ac", QWidget(), _noop, _noop, _noop)
    assert w.page_paths() == ground_paths, (kind, w.page_paths())
    w.reject()
air = build_emitter_properties_window(
    MapMarker(MarkerKind.EMITTER_AIRBORNE, "A", 13.0, 77.5, id=6), "", QWidget(), _noop, _noop, _noop)
assert air.page_paths() == [("Basic", "Definition"), ("Basic", "Route"), ("Basic", "Description"),
                            ("Attachments",)] + graphics_paths
air.reject()

applied = []
site = MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.0, 77.5, range_km=40.0, mast_height_agl_m=15.0,
                 description="old", id=7)
w = build_emitter_properties_window(site, "m.ac", QWidget(), lambda mid, fields: applied.append((mid, fields)),
                                    _noop, _noop, get_terrain=_Terrain, get_mask=lambda: ridge)
w.show()
w.select_page(("Basic",))
assert w.current_page_path() == ("Basic", "Position"), "Rename's ('Basic',) lands on the name field"
position_body = w._pages[0]._scroll.widget()
assert position_body.ground_label.text() == "Ground height: 800.0 m (terrain)"
form = w._pages[0].binding._form
form.lat_spin.setValue(15.0)
assert position_body.ground_label.text().startswith("Ground height: no terrain data"), "follows unapplied edits"
assert position_body.antenna_label.text() == "Antenna height: 15.0 m above sea level"
assert form.description_edit.toPlainText() == "old"
form.description_edit.setPlainText("  SA-6 battery, seen 12 Dec  ")
form.range_spin.setValue(60.0)
assert w.apply()
assert applied[-1][0] == 7 and applied[-1][1]["description"] == "SA-6 battery, seen 12 Dec"
assert applied[-1][1]["range_km"] == 60.0 and applied[-1][1]["lat"] == 15.0
w.select_page(("Basic", "AzElMask"))
assert w._pages[1]._scroll.widget().plot.profile == ridge.horizon_profile()
w.reject()

# Apply pressed while the AzElMask page is visible redraws the chart.
mask_now = [flat]
site2 = MapMarker(MarkerKind.EMITTER_STATIC, "SAM2", 13.0, 77.5, range_km=40.0, mast_height_agl_m=15.0, id=8)
w = build_emitter_properties_window(site2, "m.ac", QWidget(), lambda mid, fields: mask_now.__setitem__(0, ridge),
                                    _noop, _noop, get_terrain=_Terrain, get_mask=lambda: mask_now[0])
w.show()
w.select_page(("Basic", "AzElMask"))
shown = w._pages[1]._scroll.widget()
assert shown.plot.profile == flat.horizon_profile()
w._pages[0].binding._form.mast_height_spin.setValue(400.0)
assert w.apply()
assert shown.plot.profile == ridge.horizon_profile(), "AzElMask chart refreshes after Apply on its own page"
shown.plot.grab()  # exercises the horizon chart's paintEvent once
w.reject()

# Up from the first child of a group leaves the group; clicking a header or
# select_page(("Basic",)) still lands on the group's first child.
w = build_emitter_properties_window(
    MapMarker(MarkerKind.EMITTER_STATIC, "K", 13.0, 77.5, id=9), "m.ac", QWidget(), _noop, _noop, _noop)
w.show()
tree = w._tree
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

w.select_page(("3D Graphics", "Attributes"))
tree.setFocus()
assert w.current_page_path() == ("3D Graphics", "Attributes")
QTest.keyClick(tree, Qt.Key_Up)
assert w.current_page_path() != ("3D Graphics", "Attributes"), "Up from a group's first child leaves the group"
QTest.keyClick(tree, Qt.Key_Down)
assert w.current_page_path() == ("3D Graphics", "Attributes"), "Down still enters the group's first child"
header3d = tree.currentItem().parent()
w.select_page(("Basic", "Position"))
tree.setCurrentItem(header3d)  # what clicking a header does
assert w.current_page_path() == ("3D Graphics", "Attributes"), "a header click selects its first child"
w.select_page(("Basic",))
assert w.current_page_path() == ("Basic", "Position")
w.reject()

dialog = AddEmitterDialog(MarkerKind.EMITTER_STATIC)
assert dialog.form.group("range").window() is dialog, "the Add Emitter dialog still shows the range ring"
dialog.form.range_spin.setValue(33.0)
assert dialog.range_km() == 33.0
dialog.reject()

import fgcore.gui.main_window as mw  # noqa: E402

main = mw.MainWindow(db_path=str(Path(temp_dir.name) / "main.sqlite3"))
main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
marker_id = [m for m in main._marker_store.load_all() if m.kind.is_emitter][0].id
# The horizon table is built in the background (E3): ask for it and pump the event loop (bounded, 30 s)
# until it lands, so the AzElMask page below is built from a finished mask.
import time  # noqa: E402

main._applied_az_el_mask(marker_id)
_end = time.monotonic() + 30
while marker_id not in main._az_el_masks and time.monotonic() < _end:
    app.processEvents()
    time.sleep(0.01)
assert marker_id in main._az_el_masks, "the background mask build finished"
main._on_object_properties_requested(marker_id)
win = main._properties_windows.window(("marker", marker_id))
assert win.page_paths() == ground_paths
win.select_page(("Basic", "AzElMask"))
mask_page = win._pages[1]._scroll.widget()
assert mask_page.plot.profile and mask_page.plot.profile == main._applied_az_el_mask(marker_id).horizon_profile()
win._pages[0].binding._form.description_edit.setPlainText("Battery notes")
assert win.apply()
assert main._marker_by_id(marker_id).description == "Battery notes"
assert marker_id in main._az_el_masks, "a description edit keeps the built mask"
# E3: the 3D viewshed box on the AzElMask page. Apply stores it and, because neither the position nor the
# mast height changed, keeps the built mask.
viewshed_form = mask_page.findChildren(ViewshedForm)[0]
viewshed_form.show_check.setChecked(True)
viewshed_form.mode_combo.setCurrentIndex(viewshed_form.mode_combo.findData("agl"))
viewshed_form.height_spin.setValue(250.0)
assert win.apply()
assert main._marker_by_id(marker_id).viewshed == {"on": True, "mode": "agl", "height_m": 250.0}
assert marker_id in main._az_el_masks, "a viewshed edit keeps the built mask"
win.reject()

# E3: every attachment window ends with a Body Mask page; Apply stores the mask, Cancel puts it back.
main._add_menu_attachment(marker_id, "radar")
radar = main._attachments_by_owner[marker_id][0]
att_win = main._build_attachment_properties_window(radar)
assert att_win.page_paths()[-1] == ("Body Mask",)
assert att_win.body_page.import_text("0,10,0,10\n", "file:t.csv") == ""  # a facility lists only "None" as a preset
assert att_win.apply() and main._attachment_by_id(radar.id).body_mask.source == "file:t.csv"
att_win.body_page.clear_button.click()
assert att_win.body_page.mask() is None
att_win.attachment_binding.revert()
assert att_win.body_page.mask().source == "file:t.csv", "Cancel restores the applied mask"
# Apply, then paint a cell and move the mount, then Cancel: the stored and restored mask is the applied one.
applied = main._attachment_by_id(radar.id).body_mask
snapshot = (applied.blocked.copy(), applied.mount_m, applied.source)
att_win.body_page.mount_x.setValue(3.0)
att_win.body_page.picture._button = Qt.LeftButton

att_win.body_page.picture._paint_at(QPointF(100, 50))
stored = main._attachment_by_id(radar.id).body_mask
assert (stored.blocked == snapshot[0]).all() and stored.mount_m == snapshot[1] and stored.source == snapshot[2]
att_win.attachment_binding.revert()
back = att_win.body_page.mask()
assert (back.blocked == snapshot[0]).all() and back.mount_m == snapshot[1] and back.source == snapshot[2]
att_win.reject()

data = main._build_scenario_data()
saved = [e for e in data["emitters"] if e["name"] == "SAM 1"][0]
assert saved["description"] == "Battery notes" and validate_scenario_dict(data) == []
main._on_emitter_added(13.3, 77.8, MarkerKind.EMITTER_SHIP, "Ship 2", None, 10.0, None, None, None, None, None)
assert "description" not in [e for e in main._build_scenario_data()["emitters"] if e["name"] == "Ship 2"][0], \
    "no description key when there are no notes"
main._clear_scenario_objects()
assert main._populate_scenario(data)
reloaded = [m for m in main._marker_store.load_all() if m.name == "SAM 1"]
assert len(reloaded) == 1 and reloaded[0].description == "Battery notes", "a description survives save and load"
assert reloaded[0].viewshed == {"on": True, "mode": "agl", "height_m": 250.0}, "viewshed survives save and load"
main._set_scenario_modified(False)
main.close()


# -- 5. Scenario and SUT trees, Terrain and Global Attributes (spec 4.1, 4.2) -

from types import SimpleNamespace  # noqa: E402

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QPushButton  # noqa: E402

from fgcore.gui.widgets.scenario_property_pages import GlobalAttributesPage, TerrainSourcesPage  # noqa: E402


def _tile(name, lat, lon, step):
    return SimpleNamespace(path=Path("dted") / name, origin_lat=lat, origin_lon=lon, max_lat=lat + 1,
                           max_lon=lon + 1, lat_step=step, lon_step=step, spacing_deg=step)


libraries = [SimpleNamespace(tiles=[_tile("n12.dt2", 12.0, 77.0, 1 / 3600), _tile("n13.dt1", 13.0, 77.0, 3 / 3600)],
                             skipped=[(Path("bad.dt2"), "not a DTED file")])]
calls = []
terrain_page = TerrainSourcesPage(lambda: libraries[0], lambda: calls.append("reload"),
                                  lambda: calls.append("import"), lambda: calls.append("download"))
assert terrain_page.table.rowCount() == 2
assert [terrain_page.table.item(0, c).text() for c in range(7)] == [
    "n12.dt2", "Level 2", "12.0000", "77.0000", "13.0000", "78.0000", '1"']
assert terrain_page.table.item(1, 1).text() == "Level 1" and terrain_page.table.item(1, 6).text() == '3"'
assert "2 DTED tile(s)" in terrain_page.summary.text()
assert "bad.dt2: not a DTED file" in terrain_page.skipped.text()
libraries[0] = None
for button_text, call in (("Reload", "reload"), ("Import Terrain...", "import"), ("Download Region Scenery...", "download")):
    next(b for b in terrain_page.findChildren(QPushButton) if b.text() == button_text).click()
    assert calls[-1] == call
assert calls == ["reload", "import", "download"]
assert terrain_page.table.rowCount() == 0 and "No DTED tiles" in terrain_page.summary.text(), "refilled"

map_box = QCheckBox("map")
map_box.setChecked(True)
view_action = QAction("view")
view_action.setCheckable(True)
attributes = GlobalAttributesPage([("Trails", map_box), ("Coverage", view_action)])
assert attributes.boxes["Trails"].isChecked() and not attributes.boxes["Coverage"].isChecked()
attributes.boxes["Trails"].setChecked(False)
assert not map_box.isChecked(), "the page drives the map control"
view_action.setChecked(True)
assert attributes.boxes["Coverage"].isChecked(), "the menu action drives the page"
attributes.deleteLater()
app.processEvents()
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402

QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
map_box.setChecked(True)
view_action.setChecked(False)  # no crash once the page is gone

main = mw.MainWindow(db_path=str(Path(temp_dir.name) / "main2.sqlite3"))
from fgcore.mapping.scenario_info import ScenarioInfo  # noqa: E402

main._scenario_info = ScenarioInfo(name="Run 1", folder=temp_dir.name)
main.open_scenario_properties()
scenario_window = main._properties_windows.window("scenario")
assert scenario_window.page_paths() == [
    ("Basic", "Time"), ("Basic", "Units"), ("Basic", "Terrain"), ("Basic", "Description"), ("2D Graphics", "Global Attributes"),
    ("2D Graphics", "Fonts"), ("3D Graphics", "Global Attributes"), ("3D Graphics", "Fonts"), ("3D Graphics", "Models"), ("Environment",), ("RF", "Environment"),
    ("RF", "Radar Cross Section"), ("RF", "Radar Clutter"), ("FlightGear",)]
main._on_platform_library_requested()
assert scenario_window.current_page_path() == ("3D Graphics", "Models")
main.open_scenario_properties(page=("FlightGear",))
assert scenario_window.current_page_path() == ("FlightGear",)

attributes = scenario_window._pages[4]._scroll.widget()  # after Time, Units, Terrain, Description
assert len(attributes.boxes) == 7
trail_box = attributes.boxes["SUT aircraft and trail"]
trail_box.setChecked(False)
assert not main._map_panel.map_view._show_aircraft_trail, "the page switches the map layer"
main._show_coverage_action.setChecked(False)
assert not attributes.boxes["Sensor coverage (radar sectors and sensor fields of view)"].isChecked()
main._show_coverage_action.setChecked(True)

basic_form = scenario_window._pages[0].binding._form
basic_form.name_edit.setText("")
scenario_window.select_page(("FlightGear",))
assert not scenario_window.apply()
assert scenario_window.current_page_path() == ("Basic", "Description"), "a name error opens Description"
basic_form.name_edit.setText("Run 2")
basic_form.stop_edit.setDateTime(basic_form.start_edit.dateTime())
assert not scenario_window.apply()
assert scenario_window.current_page_path() == ("Basic", "Time"), "a stop-time error opens Time"
scenario_window.reject()
app.processEvents()

main.open_sut_properties()
sut_window = main._properties_windows.window("sut")
assert sut_window.page_paths() == [
    ("Basic", "Start Position"), ("Basic", "Scenario Route"), ("Basic", "FlightGear Route"), ("Signature",), ("Attachments",),
    ("2D Graphics", "Attributes"), ("3D Graphics", "Attributes"),
]
main._on_object_properties_requested(mw.SUT_ROUTE_OBJECT_ID)
assert sut_window.current_page_path() == ("Basic", "FlightGear Route")
sut_window.reject()
main._set_scenario_modified(False)
main.close()

print("PROPERTY_PAGES_OK")
