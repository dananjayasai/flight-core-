"""Scenario fonts (group D2, spec section 4): defaults and validation,
the per-object Label font, the map view drawing with the scenario's 2D
fonts, the Fonts pages saving and reloading, and (3D) font files found
offline in the Windows fonts folder.
Run: python tests/check_fonts.py"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fgcore.fonts import DEFAULT_FONTS, font_file, font_value, fonts_errors, outline_value, smaller
from fgcore.mapping.object_graphics import ObjectGraphics, graphics_from_dict, graphics_to_dict
from fgcore.mapping.scenario import validate_scenario_dict
from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_from_dict, scenario_meta_dict

# 1. Defaults, overrides and sizes.
assert font_value(None, "2d", None) == {"family": "Segoe UI", "size": 8, "bold": False, "italic": False}
assert font_value(None, "3d", "large")["size"] == 20 and outline_value(None) == {"style": "thin", "colour": "#000000"}
assert font_value({"2d": {"medium": {"size": 10}}}, "2d", "medium") == {**DEFAULT_FONTS["2d"]["medium"], "size": 10}
assert (smaller(None), smaller("large"), smaller("small")) == ("small", "medium", "small")

# 2. Validation.
assert fonts_errors(None) == {} and fonts_errors({"2d": {"small": {"size": 9, "bold": True}}}) == {}
assert fonts_errors({"2d": {"small": {"size": 100}}}), "2D size above 48 pt"
assert fonts_errors({"3d": {"medium": {"family": ""}}}), "empty family"
assert fonts_errors({"3d": {"outline": {"style": "glow"}}}) and fonts_errors({"3d": {"outline": {"colour": "black"}}})
assert fonts_errors({"4d": {}}) and fonts_errors({"2d": {"huge": {}}}) and fonts_errors({"2d": {"outline": {}}})

# 3. Label font in an object's graphics; fonts saved with the scenario.
g = ObjectGraphics(label_font="large")
assert graphics_from_dict(graphics_to_dict(g)) == g and graphics_from_dict({"label_font": "huge"}) == ObjectGraphics()
fonts = {"2d": {"medium": {"family": "Arial", "size": 10, "bold": True, "italic": False}},
         "3d": {"outline": {"style": "thick", "colour": "#ffffff"}}}
meta = scenario_meta_dict(ScenarioInfo(name="F", fonts=fonts))
data = {"schema_version": 9, "name": "F", "emitters": [], "meta": meta}
assert validate_scenario_dict(data) == [], validate_scenario_dict(data)
assert scenario_info_from_dict(data, "C:/x/F.json").fonts == fonts
assert validate_scenario_dict({**data, "meta": {**meta, "fonts": {"2d": {"small": {"size": 1}}}}})

# 4. 3D font files from the Windows fonts folder (offline), with fallbacks.
fake = {"arial (truetype)": __file__, "arial bold (truetype)": os.path.abspath(sys.argv[0])}
assert font_file("Arial", True, False, fake) == os.path.abspath(sys.argv[0])
assert font_file("Arial", False, True, fake) == __file__, "no italic face: the regular one"
assert font_file("No Such Font", False, False, fake) == __file__, "unknown family: Arial"
if sys.platform == "win32":
    for args in (("Arial", False, False), ("Arial", True, False), ("Arial", False, True)):
        path = font_file(*args)
        assert os.path.isfile(path) and path.lower().endswith((".ttf", ".otf")), (args, path)
    assert font_file("Arial", True, False) != font_file("Arial", False, False), "a real bold face"

# The 3D scene carries the font files, pixel sizes and outline; an object
# with its own Label font says so.
from fgcore.view3d.scene_feed import DEFAULT_LAYERS, SceneInputs, build_scene  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402

scene = build_scene(SceneInputs(
    markers=[MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.0, 77.0, id=1, graphics=ObjectGraphics(label_font="small"))],
    models={1: None}, sut_name="SUT", sut_model=None, routes=[], basemap=None, labels_dir=None,
    layers=dict(DEFAULT_LAYERS), trail_seconds=300.0, default_mast_height_m=10.0,
    fonts={"3d": {"large": {"size": 30}, "outline": {"style": "thick", "colour": "#ffffff"}}}))
assert scene["fonts"]["large"]["size_px"] == 30 and scene["fonts"]["medium"]["size_px"] == 14
assert scene["outline"] == {"style": "thick", "colour": "#ffffff"}
assert scene["objects"][1]["label_font"] == "small" and "label_font" not in scene["objects"][0]
if sys.platform == "win32":
    assert all(os.path.isfile(f["file"]) for f in scene["fonts"].values()), scene["fonts"]

# 5. The Fonts pages and the map view (temporary database).
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from fgcore.gui import main_window as mw  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    main = mw.MainWindow(db_path=str(Path(folder) / "fonts.sqlite3"))
    view = main._map_panel.map_view
    assert view._font(None).pointSize() == 8, "no scenario: the default Medium"
    main._scenario_info = ScenarioInfo(name="Fonts", folder=folder, fonts=fonts)
    assert view._font(None).pointSize() == 10 and view._font(None).bold() and view._font("small").pointSize() == 7
    main.open_scenario_properties(("2D Graphics", "Fonts"))
    window = main._properties_windows.window("scenario")
    box2d, box3d = window.fonts_boxes["2d"], window.fonts_boxes["3d"]
    assert box2d.value()["medium"]["size"] == 10 and box3d.value()["outline"]["style"] == "thick"
    box2d._rows["large"][1].setValue(14)                         # Large: 14 pt
    box3d.outline_combo.setCurrentIndex(box3d.outline_combo.findData("none"))
    assert window.apply()
    stored = main._scenario_info.fonts
    assert stored["2d"]["large"]["size"] == 14 and stored["2d"]["medium"]["bold"] is True, stored
    assert stored["3d"]["outline"] == {"style": "none", "colour": "#ffffff"}, stored
    assert fonts_errors(stored) == {}, fonts_errors(stored)
    assert view._font("large").pointSize() == 14, "Apply reaches the map"
    window.close()
    # A labelled emitter with a Large label font and contours paints.
    view.set_markers([MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.0, 77.0, range_km=20.0, id=1,
                                graphics=ObjectGraphics(label_font="large", contours_km=(5.0,)))])
    view.resize(400, 300)
    assert not view.grab().isNull()
    main._set_scenario_modified(False)
    main.close()

print("check_fonts: OK")
