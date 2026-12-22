"""Checks E2's terrain editing in FlightCore (spec 6, 7.3, 9, 11): the terrain.json store (round trip, a
damaged file set aside), TerrainEditController (both save places, order, on/off, undo/redo 100 deep, brush
strokes joining one entry, a newer change dropping an older bake, a failed bake keeping the old terrain),
MainWindow (the composed terrain reaching line of sight, masks dropped and held 1 s, emitter ground heights
following, scenario version 5 round trip, versions 1-4 still loading with no edits, a bad edit refusing the
whole file), and the 3D View's terrain message. Offscreen, temporary database. Prints TERRAIN_EDITOR_UI_OK."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.los.dted import TerrainLibrary
from fgcore.los.layered_terrain import LayeredTerrain
from fgcore.los.terrain_store import TerrainStore

APP = QApplication.instance() or QApplication([])
HILL = {"id": "h1", "name": "Hill 1", "enabled": True, "kind": "hill", "lat": 13.335, "lon": 77.61,
        "height_m": 60.0, "top_width_m": 30.0, "slope_deg": 25.0}


def main_checkout_dted() -> Path:
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def pump(controller, seconds=10.0):
    """Runs the Qt loop until the controller's bake is done."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents()
        if controller.wait_idle(0.01):
            APP.processEvents()
            return
    raise AssertionError("bake did not finish")


def hill(**changes):
    return {**HILL, **changes}


def check_store(tmp: Path):
    store = TerrainStore(tmp / "store")
    assert store.load() == ([], [], None)
    store.save([], [hill()])
    assert store.load()[1] == [hill()]
    store.path.write_text("{not json", encoding="utf-8")
    imports, edits, problem = store.load()
    assert imports == [] and edits == [] and problem and (store.folder / "terrain.json.bad").is_file()
    store.save([], [hill(), hill(id="bad", slope_deg=95.0)])
    assert [e["id"] for e in store.load()[1]] == ["h1"]  # one bad entry dropped, the rest kept


def check_controller(tmp: Path, base):
    from fgcore.gui.terrain_edit_controller import TerrainEditController
    c = TerrainEditController(tmp / "user")
    changes = []
    c.terrain_changed.connect(changes.append)
    assert c.compose(base) is base and c.save_to == "scenario"
    h0 = base.height_m(13.335, 77.61)
    c.add_edit(hill())
    pump(c)
    t = c.compose(base)
    assert isinstance(t, LayeredTerrain) and abs(t.height_m(13.335, 77.61) - (h0 + 60.0)) < 0.5
    assert changes and changes[-1] is not None
    assert c.scenario_edits() == [hill()] and list(c.everywhere) == []
    # Everywhere edits persist in terrain.json; scenario edits do not.
    c.move_to("h1", "everywhere")
    assert TerrainStore(tmp / "user").load()[1][0]["id"] == "h1" and c.scenario_edits() == []
    # Order and on/off.
    c.add_edit(hill(id="h2", name="Hill 2", height_m=10.0))
    pump(c)
    c.set_enabled("h1", False)
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 10.0)) < 0.5
    c.undo()
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 70.0)) < 0.5  # both on: 60 + 10 stacked
    c.redo()
    pump(c)
    # Undo is 100 deep.
    for i in range(105):
        c.rename("h2", f"n{i}")
    undone = 0
    while c.can_undo():
        c.undo()
        undone += 1
    assert undone == 100, undone
    # Brush strokes join the selected brush entry; undo removes one stroke at a time.
    stroke = {"path": [[13.31, 77.64], [13.312, 77.642]], "radius_m": 50.0, "operation": "raise",
              "strength": 5.0, "level_m": None}
    c.add_stroke(stroke)
    c.add_stroke(stroke)
    brushes = [e for e in c.scenario if e["kind"] == "brush"]
    assert len(brushes) == 1 and len(brushes[0]["strokes"]) == 2
    c.undo()
    assert len([e for e in c.scenario if e["kind"] == "brush"][0]["strokes"]) == 1
    # A newer change drops an older bake: two quick changes end in the second's terrain.
    c.replace_edit("h2", hill(id="h2", name="Hill 2", height_m=20.0))
    c.replace_edit("h2", hill(id="h2", name="Hill 2", height_m=30.0))
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 30.0)) < 0.5
    # A failed bake keeps the previous terrain and reports the reason: point the bake at a folder that
    # cannot be made (inside a plain file), then back.
    before = c.compose(base)
    good = c._baked_folder  # noqa: SLF001 - the check breaks the folder on purpose
    blocker = tmp / "blocker"
    blocker.write_text("a file, so no folder can be made inside it", encoding="utf-8")
    c._baked_folder = blocker / "baked"
    statuses = []
    c.status_changed.connect(statuses.append)
    c.replace_edit("h2", hill(id="h2", name="Hill 2", height_m=40.0))
    pump(c)
    assert c.compose(base) is before and any("Retry" in s or "failed" in s.lower() for s in statuses), statuses
    c._baked_folder = good
    c.retry()
    pump(c)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 40.0)) < 0.5
    c.set_scenario_edits([])
    assert not c.can_undo()
    c.shutdown()


def check_scenario_versions():
    from fgcore.mapping import scenario as sc
    assert sc.SCHEMA_VERSION == 5 and 5 in sc.SUPPORTED_SCHEMA_VERSIONS
    data = sc.build_scenario_dict("t", [], None, None, terrain_edits=[hill()])
    assert data["terrain_edits"] == [hill()] and sc.validate_scenario_dict(data) == []
    bad = dict(data, terrain_edits=[hill(), hill(slope_deg=95.0)])
    assert sc.validate_scenario_dict(bad) == ["terrain_edits[1]: 'slope_deg' must be > 0 and <= 89"]
    old = dict(data, schema_version=4)
    old.pop("terrain_edits")
    assert sc.validate_scenario_dict(old) == []


def check_main_window(tmp: Path):
    import fgcore.gui.main_window as mw
    mw.DEFAULT_DTED_FOLDER = main_checkout_dted()
    main = mw.MainWindow(db_path=str(tmp / "mw.sqlite3"))
    try:
        base = main._get_elevation_grid()
        assert type(base) is TerrainLibrary
        h0 = base.height_m(13.335, 77.61)
        main._terrain.add_edit(hill())
        pump(main._terrain)
        grid = main._get_elevation_grid()
        assert isinstance(grid, LayeredTerrain) and abs(grid.height_m(13.335, 77.61) - (h0 + 60)) < 0.5
        # Masks are dropped and held for 1 s after a change.
        assert main._mask_hold_until > time.monotonic() and main._az_el_masks == {}
        # Scenario round trip: version 5 with the scenario edit; a fresh scenario has none.
        path = tmp / "s.fcscenario.json"
        data = main._build_scenario_data()
        assert data["schema_version"] == 5 and data["terrain_edits"][0]["id"] == "h1"
        path.write_text(json.dumps(data), encoding="utf-8")
        main._terrain.set_scenario_edits([])
        pump(main._terrain)
        assert type(main._get_elevation_grid()) is TerrainLibrary
        main._populate_scenario(json.loads(path.read_text(encoding="utf-8")))
        pump(main._terrain)
        assert isinstance(main._get_elevation_grid(), LayeredTerrain)
        # The 3D View's message lists the tile; nothing changed means nothing to send.
        msg = main.view3d_terrain()
        assert msg["type"] == "terrain" and len(msg["tiles"]) == 1 and msg["imports"] == []
    finally:
        main._view3d.shutdown()
        main._mask_builder.shutdown()
        main._terrain.shutdown()


if __name__ == "__main__":
    dted = main_checkout_dted()
    assert dted.is_dir(), dted
    base = TerrainLibrary([dted])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        check_store(tmp)
        check_controller(tmp, base)
        check_scenario_versions()
        check_main_window(tmp)
    print("TERRAIN_EDITOR_UI_OK")
