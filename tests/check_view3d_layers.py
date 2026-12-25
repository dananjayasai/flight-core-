"""3D Global Attributes (group D2, spec section 5): the Contours layer
drops every object's contour rings from the scene, the Scenario
Properties page and the 3D toolbar stay in step, and the switches are
saved with the scenario. Run: python tests/check_view3d_layers.py"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.object_graphics import ObjectGraphics
from fgcore.mapping.scenario import validate_scenario_dict
from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_from_dict, scenario_meta_dict
from fgcore.view3d.scene_feed import DEFAULT_LAYERS, SceneInputs, build_scene, view3d_layers_errors

# 1. Contours off drops the contour rings; on keeps them.
ringed = MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.1, 77.2, range_km=40.0, id=5,
                   graphics=ObjectGraphics(contours_km=(10.0, 20.0)))
inputs = SceneInputs(markers=[ringed], models={5: None}, sut_name="SUT", sut_model=None, routes=[], basemap=None,
                     labels_dir=None, layers=dict(DEFAULT_LAYERS), trail_seconds=300.0, default_mast_height_m=10.0)
assert build_scene(inputs)["objects"][1]["contours_m"] == [10000.0, 20000.0]
off = build_scene(SceneInputs(**{**inputs.__dict__, "layers": {**DEFAULT_LAYERS, "contours": False}}))
assert "contours_m" not in off["objects"][1] and "contour_labels" not in off["objects"][1]

# 2. Validation: known switches only, never Edit, rings off/ring/dome.
assert view3d_layers_errors(None) == {} and view3d_layers_errors({"beams": False, "rings": "dome"}) == {}
assert view3d_layers_errors({"edit": True}) and view3d_layers_errors({"rings": "cone"})
assert view3d_layers_errors({"beams": "yes"}) and view3d_layers_errors({"warp": True})

# 3. Saved with the scenario and read back; a bad block fails validation.
layers = {key: value for key, value in DEFAULT_LAYERS.items() if key != "edit"} | {"contours": False}
meta = scenario_meta_dict(ScenarioInfo(name="L", view3d_layers=layers))
data = {"schema_version": 9, "name": "L", "emitters": [], "meta": meta}
assert validate_scenario_dict(data) == [], validate_scenario_dict(data)
assert scenario_info_from_dict(data, "C:/x/L.json").view3d_layers == layers
assert validate_scenario_dict({**data, "meta": {**meta, "view3d_layers": {"rings": 3}}})

# 4. MainWindow (temporary database): the page and the toolbar stay in
# step, a toolbar change is stored in the open scenario, and opening a
# scenario shows its switches on the toolbar.
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from fgcore.gui import main_window as mw  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    main = mw.MainWindow(db_path=str(Path(folder) / "layers.sqlite3"))
    panel = main._view3d.panel
    main._scenario_info = ScenarioInfo(name="Layers", view3d_layers={"beams": False, "rings": "dome"})
    assert panel.layers()["beams"] is False and panel.layers()["rings"] == "dome", panel.layers()
    main.open_scenario_properties(("3D Graphics", "Global Attributes"))
    window = main._properties_windows.window("scenario")
    from fgcore.gui.widgets.scenario_property_pages import GlobalAttributesPage
    page = next(p for p in window.findChildren(GlobalAttributesPage) if p.rings_combo is not None)
    assert "Edit" not in page.boxes and page.boxes["Beams"].isChecked() is False
    page.boxes["Contours"].setChecked(False)                    # page -> toolbar -> scenario
    assert panel.layers()["contours"] is False
    assert main._scenario_info.view3d_layers["contours"] is False and main.isWindowModified()
    assert "edit" not in main._scenario_info.view3d_layers
    dict(panel.toggle_actions())["Beams"].setChecked(True)       # toolbar -> page
    assert page.boxes["Beams"].isChecked() and main._scenario_info.view3d_layers["beams"] is True
    page.rings_combo.setCurrentIndex(page.rings_combo.findData("ring"))
    assert panel.layers()["rings"] == "ring" == main._scenario_info.view3d_layers["rings"]
    window.close()
    main._set_scenario_modified(False)
    main.close()

print("check_view3d_layers: OK")
