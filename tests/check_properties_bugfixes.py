"""Regression check for the Properties window bug fixes (bug hunt A-I):

A  an open Scenario window's Apply no longer undoes "Extend 1 h";
B  ... nor a Save As rename (and Save As refreshes the window's title);
   A and B are also checked with the window already edited (dirty) when
   the Extend and Save As happen;
C  a pattern-flown aircraft keeps its name, range ring and mast height
   through a scenario save and reload;
D  an emitter Apply doesn't invent heading 0 / mast 10 m for unset fields,
   but stores them when the user sets them (by value or by typing);
D2 a Description-only Apply leaves a map-placed emitter's full-precision
   latitude/longitude and its heading exactly as stored (no move, no
   horizon mask rebuild);
E  a Body Mask preset can be picked again after painting on it;
F  a bad model path on an untouched Models page doesn't block other edits
   (an edited Models page is still validated);
G  an unrelated SUT Apply doesn't round the stored start position;
H  a terrain change refreshes every open emitter window, not only the
   selected one;
I  a Platform Library Apply updates open emitter windows' Model page.

Run from the repository root:

    python tests/check_properties_bugfixes.py

Qt offscreen, temporary database only (never the real one). Prints
PROPERTIES_BUGFIXES_OK when every check passes; stops at the first failing
assert otherwise. Plain asserts, no test framework."""

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QVBoxLayout, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from fgcore.gui.widgets.body_mask_page import BodyMaskPage  # noqa: E402
from fgcore.gui.widgets.object_property_pages import build_emitter_properties_window  # noqa: E402
from fgcore.gui.widgets.scenario_forms import AirportChoice  # noqa: E402
from fgcore.gui.widgets.scenario_property_pages import (  # noqa: E402
    build_scenario_properties_window, build_sut_properties_window,
)
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition  # noqa: E402
from fgcore.platform_models.platform_profiles import default_profile  # noqa: E402

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
noop = lambda *a: None  # noqa: E731

# -- D: unset heading and mast stay unset on an unrelated Apply ---------------
applied = []
site = MapMarker(MarkerKind.EMITTER_STATIC, "Old site", 13.0, 77.5, range_km=40.0, mast_height_agl_m=None,
                 facing_deg=None, id=3)
w = build_emitter_properties_window(site, "", QWidget(), lambda i, f: applied.append(f), noop, noop)
form = w._pages[0].binding._form
form.description_edit.setPlainText("note")
assert w.apply()
assert applied[-1]["description"] == "note"
assert "facing_deg" not in applied[-1] and "mast_height_agl_m" not in applied[-1], f"D: {applied[-1]}"
form.heading_spin.setValue(45.0)
form.mast_height_spin.setValue(20.0)
assert w.apply()
assert applied[-1]["facing_deg"] == 45.0 and applied[-1]["mast_height_agl_m"] == 20.0, "D: real edits still stored"
w.reject()
# An explicit heading 0 (north) / mast 10 m on an unset marker is a real edit and is stored: once by
# changing the value away and back, once by retyping the shown value (textEdited is the user's typing).
for retype in (False, True):
    applied.clear()
    w = build_emitter_properties_window(site, "", QWidget(), lambda i, f: applied.append(f), noop, noop)
    form = w._pages[0].binding._form
    if retype:
        form.heading_spin.lineEdit().textEdited.emit("0.0")
        form.mast_height_spin.lineEdit().textEdited.emit("10.0")
    else:
        form.heading_spin.setValue(90.0)
        form.heading_spin.setValue(0.0)
        form.mast_height_spin.setValue(25.0)
        form.mast_height_spin.setValue(10.0)
    assert w.is_dirty(), f"D: explicit edit marks the window dirty (retype={retype})"
    assert w.apply()
    assert applied[-1].get("facing_deg") == 0.0 and applied[-1].get("mast_height_agl_m") == 10.0, \
        f"D: explicit 0 / 10 m stored (retype={retype}): {applied[-1]}"
    w.reject()

# -- E: re-picking a preset after painting on it ------------------------------
page = BodyMaskPage("sut", lambda: None)
page.preset_combo.setCurrentIndex(page.preset_combo.findData("top"))
assert page.mask().source == "preset:top"
page.picture._button = Qt.LeftButton
page.picture._paint_at(QPointF(100, 20))
assert page.mask().source == "custom"
assert page.preset_combo.currentIndex() == -1, "E: the combo no longer shows a preset for a painted mask"
page.preset_combo.setCurrentIndex(page.preset_combo.findData("top"))
assert page.mask().source == "preset:top", f"E: {page.mask().source}"
page.close()

# -- F: a missing model file blocks only an edited Models page ----------------
gone = str(Path(tmp.name) / "moved_away.ac")
profiles = [replace(default_profile(k), model_path=gone) if k is MarkerKind.EMITTER_SHIP else default_profile(k)
            for k in (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_MARINE,
                      MarkerKind.EMITTER_SHIP)]
info = [ScenarioInfo(name="Run 1", folder=tmp.name)]
holder = QWidget()
QVBoxLayout(holder)
sw = build_scenario_properties_window(lambda: info[0], lambda i: info.__setitem__(0, i), profiles, noop,
                                      QWidget(), [QWidget()], holder)
sw._pages[0].binding._form.description_edit.setPlainText("just a note")
assert sw.apply(), "F: an untouched Models page doesn't block a Description edit"
assert info[0].description == "just a note"
library_binding = next(p.binding for p in sw._pages if p.path == ("3D Graphics", "Models"))
library_binding.set_dirty(True)  # the user edited the Library page
assert not sw.apply(), "F: an edited Models page is still validated"
assert sw.current_page_path() == ("3D Graphics", "Models")
sw.reject()

# -- G: unrelated SUT Apply keeps the stored precision ------------------------
airports = [AirportChoice("VOBG", "Bangalore HAL", 12.95, 77.668), AirportChoice("VOBL", "Bengaluru Intl", 13.2, 77.7)]
start = StartPosition(mode="airborne", airport_icao="VOBL", lat=13.1234567, lon=77.6543219, altitude_ft=4500.6,
                      speed_kt=180.4, heading_deg=359.95)
sut_info = [ScenarioInfo(name="Run", folder=tmp.name, sut_aircraft="c172p", start_position=start)]
uw = build_sut_properties_window(lambda: sut_info[0], lambda i: sut_info.__setitem__(0, i), ["c172p", "ufo"],
                                 airports, QWidget(), QWidget(), holder, QWidget())
sut_form = uw._pages[0].binding._form
sut_form.aircraft_combo.setCurrentText("ufo")
assert uw.apply()
assert sut_info[0].sut_aircraft == "ufo"
assert sut_info[0].start_position == start, f"G: {sut_info[0].start_position}"
sut_form.altitude_spin.setValue(6000.0)
assert uw.apply()
assert sut_info[0].start_position == replace(start, altitude_ft=6000.0), f"G: {sut_info[0].start_position}"
uw.reject()

# -- MainWindow checks (temporary database) -----------------------------------
import fgcore.gui.main_window as mw  # noqa: E402

main = mw.MainWindow(db_path=str(Path(tmp.name) / "bugfixes.sqlite3"))
main._scenario_info = ScenarioInfo(name="Run 1", folder=tmp.name)

# -- A: Extend 1 h survives an Apply in the open Scenario window -------------
main.open_scenario_properties()
win = main._properties_windows.window("scenario")
old_stop = main._scenario_info.stop_utc
main._on_stop_time_extend()
extended = main._scenario_info.stop_utc
assert extended != old_stop
form = win._pages[0].binding._form
form.description_edit.setPlainText("notes")
assert win.apply()
assert main._scenario_info.description == "notes"
assert main._scenario_info.stop_utc == extended, f"A: stop went back to {main._scenario_info.stop_utc}"

# -- B: Save As rename survives an Apply; the title follows ------------------
target = str(Path(tmp.name) / "Renamed Run.json")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (target, ""))
assert main.save_scenario_as()
assert win.windowTitle() == "Renamed Run - Scenario Properties", f"B: title {win.windowTitle()!r}"
form.description_edit.setPlainText("notes 2")
assert win.apply()
assert main._scenario_info.name == "Renamed Run", f"B: name went back to {main._scenario_info.name!r}"
win.reject()

# -- A/B with the window dirty: the user's unapplied edit is merged, not lost -
main.open_scenario_properties()
win = main._properties_windows.window("scenario")
form = win._pages[0].binding._form
form.description_edit.setPlainText("typed before")
assert win.is_dirty()
main._on_stop_time_extend()
extended = main._scenario_info.stop_utc
target = str(Path(tmp.name) / "Dirty Run.json")
assert main.save_scenario_as()
assert win.apply()
assert main._scenario_info.stop_utc == extended, f"A dirty: stop went back to {main._scenario_info.stop_utc}"
assert main._scenario_info.name == "Dirty Run", f"B dirty: name went back to {main._scenario_info.name!r}"
assert main._scenario_info.description == "typed before", "A/B dirty: the unapplied edit is kept"
win.reject()

# -- D2: a Description-only Apply doesn't round a map-placed emitter ----------
main._on_emitter_added(13.123456789123, 77.987654321987, MarkerKind.EMITTER_STATIC, "Click site", 50.0, 10.0,
                       None, None, 123.4567)
site = [m for m in main._marker_store.load_all() if m.name == "Click site"][0]
dropped = []
main._drop_az_el_mask = lambda marker_id: dropped.append(marker_id)
main._on_object_properties_requested(site.id)
w = main._properties_windows.window(("marker", site.id))
w._pages[0].binding._form.description_edit.setPlainText("just a note")
assert w.apply()
after = main._marker_by_id(site.id)
assert (after.lat, after.lon, after.facing_deg) == (site.lat, site.lon, site.facing_deg) == \
    (13.123456789123, 77.987654321987, 123.4567), f"D2: {after.lat, after.lon, after.facing_deg}"
assert after.description == "just a note"
assert not dropped, "D2: the horizon mask is kept"
del main._drop_az_el_mask
w.reject()

# -- C: pattern aircraft name/range/mast through save and reload -------------
main._on_pattern_start_requested("circle", {"center_lat": 13.0, "center_lon": 77.5, "diameter_km": 10.0,
                                            "altitude_ft": 5000.0, "speed_kt": 250.0, "repeat": True})
mid = [m for m in main._marker_store.load_all() if m.kind is MarkerKind.EMITTER_AIRBORNE][-1].id
main._on_object_properties_requested(mid)
w = main._properties_windows.window(("marker", mid))
f = w._pages[0].binding._form
f.name_edit.setText("Bandit 1")
f.range_spin.setValue(120.0)
f.mast_height_spin.setValue(3.0)
assert w.apply()
w.reject()
data = main._build_scenario_data()
main._clear_scenario_objects()
main._populate_scenario(data)
r = [m for m in main._marker_store.load_all() if m.kind is MarkerKind.EMITTER_AIRBORNE][-1]
assert (r.name, r.range_km, r.mast_height_agl_m) == ("Bandit 1", 120.0, 3.0), f"C: {r.name, r.range_km, r.mast_height_agl_m}"

# -- H: terrain change refreshes every open emitter window -------------------
ids = []
for name in ("Site A", "Site B"):
    main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_SHIP, name, 50.0, 10.0, None, None, None, None, None)
    ids.append([m for m in main._marker_store.load_all() if m.name == name][0].id)
refreshed = []
for marker_id in ids:
    main._on_object_properties_requested(marker_id)
    binding = main._properties_windows.window(("marker", marker_id))._pages[0].binding
    binding.refresh_terrain = lambda marker_id=marker_id: refreshed.append(marker_id)
main._selected_object_id = ids[0]
main._on_terrain_changed(None)
assert sorted(refreshed) == sorted(ids), f"H: refreshed only {refreshed}"

# -- I: Platform Library Apply updates the open Model page -------------------
ship_window = main._properties_windows.window(("marker", ids[0]))
model_body = next(p for p in ship_window._pages if p.path == ("3D Graphics", "Model"))._scroll.widget()
new_model = str(Path(tmp.name) / "new_ship.ac")
main._apply_platform_profiles([replace(main._platform_profile_store.get(MarkerKind.EMITTER_SHIP), model_path=new_model)])
label_text = model_body.findChild(QLabel).text()
assert new_model in label_text, f"I: Model page still shows {label_text!r}"

main._properties_windows.close_all()
main._set_scenario_modified(False)
main.close()

print("PROPERTIES_BUGFIXES_OK")
