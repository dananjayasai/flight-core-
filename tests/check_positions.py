"""Check: the Position page's coordinate formats, fixed altitude and Pick on
Map (docs/superpowers/specs/2026-12-23-routes-and-positions-design.md,
section 8).

1  decimal, DMS and MGRS show the same position; typing DMS or MGRS moves
   the stored latitude/longitude; unreadable text is an error that blocks
   Apply; the chosen format is remembered app-wide;
2  a Ship has no altitude row; a Facility at a fixed altitude stores it,
   and detection/line of sight, the 2D fallback and the 3D View use it;
3  Pick on Map moves the unapplied position to the clicked point.

Run: python tests/check_positions.py  ->  POSITIONS_OK
Qt offscreen, temporary database only, no FlightGear connection."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.mgrs import latlon_to_mgrs  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "pos.sqlite3"))


def add(kind: MarkerKind, name: str, lat: float, lon: float) -> int:
    marker_id = main._on_emitter_added(lat, lon, kind, name, 40.0, 10.0, None, None, None, None, None)
    assert marker_id is not None
    return marker_id


def open_form(marker_id: int):
    main._on_object_properties_requested(marker_id)
    window = main._properties_windows.window(("marker", marker_id))
    return window, window.position_form


# -- 1: coordinate formats -----------------------------------------------------
site = add(MarkerKind.EMITTER_STATIC, "Site", 12.9726, 77.5945)
window, form = open_form(site)
assert form.format_combo.currentData() == "decimal", "default format"
form.format_combo.setCurrentIndex(form.format_combo.findData("dms"))
assert main._settings_store.get_coordinate_format() == "dms", "the format is remembered app-wide"
assert form.lat_text.text() == "12°58'21.4\"N", form.lat_text.text()
assert form.lon_text.text() == "77°35'40.2\"E", form.lon_text.text()
form.lat_text.setText("13°00'00\"N")
form.lat_text.textEdited.emit(form.lat_text.text())
assert abs(form.lat_spin.value() - 13.0) < 1e-6 and "lat" in form.touched()
form.lon_text.setText("not a longitude")
form.lon_text.textEdited.emit(form.lon_text.text())
assert "coordinates" in form.validation_errors(), "bad DMS text blocks Apply"
assert not window.apply(), "Apply refuses while the text can't be read"
form.format_combo.setCurrentIndex(form.format_combo.findData("mgrs"))
assert not form.validation_errors(), "switching format rewrites the boxes from the stored position"
assert form.mgrs_text.text() == latlon_to_mgrs(13.0, 77.5945)
target = latlon_to_mgrs(13.1, 77.7)
form.mgrs_text.setText(target.replace(" ", ""))
form.mgrs_text.textEdited.emit(form.mgrs_text.text())
assert abs(form.lat_spin.value() - 13.1) < 2e-5 and abs(form.lon_spin.value() - 77.7) < 2e-5
assert window.apply()
marker = main._marker_by_id(site)
assert abs(marker.lat - 13.1) < 2e-5 and abs(marker.lon - 77.7) < 2e-5, "MGRS position applied"
window.close()
_, again = open_form(site)
assert again.format_combo.currentData() == "mgrs", "a new Properties window starts in the remembered format"
assert again.mgrs_text.text() == target

# -- 2: altitude choice and its use --------------------------------------------
ship = add(MarkerKind.EMITTER_SHIP, "Ship", 12.0, 72.0)
_, ship_form = open_form(ship)
assert ship_form.altitude_combo is None and "altitude_msl_m" not in ship_form.marker_fields()
assert ship_form.format_combo is not None and ship_form.pick_button is not None
window, form = open_form(site)
assert form.altitude_combo is not None and not form.altitude_msl_spin.isEnabled()
assert form.marker_fields()["altitude_msl_m"] is None, "on terrain by default"
form.altitude_combo.setCurrentIndex(1)
assert form.altitude_msl_spin.isEnabled() and not form.mast_height_spin.isEnabled()
form.altitude_msl_spin.setValue(950.0)
labels = [label.text() for label in window.findChildren(QLabel)]
assert "Antenna height: 950.0 m above sea level (fixed altitude)" in labels, "the Position page shows it"
assert window.apply()
marker = main._marker_by_id(site)
assert marker.altitude_msl_m == 950.0


class FlatTerrain:
    """Ground 300 m everywhere."""

    def has_coverage(self, lat, lon):
        return True

    def height_m(self, lat, lon):
        return 300.0


assert main._emitter_lat_lon_height_m(marker, FlatTerrain())[2] == 950.0, "detection uses the fixed altitude"
assert main._platform_map_state(marker).height_m == 950.0, "the 2D fallback uses it too"
main._elevation_grid = FlatTerrain()
assert main._marker_for_3d(marker).mast_height_agl_m == 650.0, "3D View: the mast that reaches 950 m from 300 m"
form.altitude_combo.setCurrentIndex(0)
assert window.apply() and main._marker_by_id(site).altitude_msl_m is None, "back to on terrain"
assert main._emitter_lat_lon_height_m(main._marker_by_id(site), FlatTerrain())[2] == 310.0

# -- 3: Pick on Map -------------------------------------------------------------
form.pick_button.click()
assert main._position_pick_marker_id == site
main._map_panel.map_view.insert_click_requested.emit(14.25, 78.5, MarkerKind.EMITTER_STATIC)
assert main._position_pick_marker_id is None
assert abs(form.lat_spin.value() - 14.25) < 1e-6 and abs(form.lon_spin.value() - 78.5) < 1e-6
assert window.apply()
marker = main._marker_by_id(site)
assert (round(marker.lat, 6), round(marker.lon, 6)) == (14.25, 78.5), "picked position applied"
assert sum(m.kind is MarkerKind.EMITTER_STATIC for m in main._marker_store.load_all()) == 1, "no object created"

print("POSITIONS_OK")
