"""Checks E2's terrain editing in FlightCore (spec 6, 7.3, 9, 11): the terrain.json store (round trip, a
damaged file set aside), TerrainEditController (both save places, order, on/off, undo/redo 100 deep, brush
strokes joining one entry, a newer change dropping an older bake, a failed bake keeping the old terrain),
MainWindow (the composed terrain reaching line of sight, masks dropped and held 1 s, emitter ground heights
following, scenario version 5 round trip, versions 1-4 still loading with no edits, a bad edit refusing the
whole file), and the 3D View's terrain message. Offscreen, temporary database. Prints TERRAIN_EDITOR_UI_OK."""

import json
import math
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
    _, edits, problem = store.load()
    assert [e["id"] for e in edits] == ["h1"]  # one bad entry dropped, the rest kept
    assert problem and "1 invalid" in problem, problem  # ... and the user is told (final fix M4)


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


def remove_during_bake(folder: Path, base, force_close: bool) -> list:
    """Runs the I2 scenario (see check_fix_round_1) and returns the errors the held bake hit. With
    force_close the removed import's files are closed and deleted at once (_finish_removals called straight
    after remove_import), which restores the old delete-at-once behaviour (used to prove the check
    discriminates). Without it, the folder must be gone once the rebake has landed."""
    import threading
    import numpy as np
    from fgcore.gui.terrain_edit_controller import TerrainEditController
    from fgcore.los.height_raster import HeightRaster, write_height_raster

    c = TerrainEditController(folder)
    statuses, errors = [], []
    c.status_changed.connect(statuses.append)
    c.compose(base)
    (folder / "imports" / "imp1").mkdir(parents=True)
    write_height_raster(folder / "imports" / "imp1" / "a.flt", np.full((100, 100), 5.0, dtype=np.float32),
                        77.59, 13.35, 1 / 3600)
    c.add_import({"id": "imp1", "name": "I", "enabled": True, "files": ["a.flt"], "sources": [], "unit": "m",
                  "offset_m": 0.0})
    c.add_edit(hill())
    pump(c)  # bake 1 reads the import, so its file is mapped now
    entered, release = threading.Event(), threading.Event()
    original = HeightRaster.grid_heights

    def held(self, lats, lons):
        """Blocks the worker just before it reads, records any error the read raises."""
        entered.set()
        release.wait(10)
        try:
            return original(self, lats, lons)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
            raise

    HeightRaster.grid_heights = held
    try:
        c.add_edit(hill(id="h2", name="Hill 2", lat=13.336, height_m=10.0))  # bake 2, held in the worker
        assert entered.wait(10), "the bake never reached the import"
        c.remove_import("imp1")
        if force_close:
            c._finish_removals()  # noqa: SLF001 - old behaviour: close and delete at once
        release.set()
        pump(c)
    finally:
        HeightRaster.grid_heights = original
        release.set()
    assert not any("failed" in t.lower() for t in statuses if not force_close), statuses
    if not force_close:
        assert not (folder / "imports" / "imp1").exists() and c._store.delete_later == []  # noqa: SLF001
    c.shutdown()
    return errors


def check_fix_round_1(tmp: Path, base):
    """Fix round 1: save failures stay visible (I1), remove_import during a bake (I2), switching the last
    layer off tells consumers even when the bake fails (I3), unsafe import ids (I4), unvalidated scenario
    edits (I5) and the atomic scenario write (I6)."""
    import numpy as np
    from fgcore.gui.terrain_edit_controller import TerrainEditController
    from fgcore.los.height_raster import write_height_raster
    from fgcore.mapping import scenario as sc

    # I1: terrain.json is a directory, so every save fails; the last status still names it.
    folder = tmp / "i1"
    (folder / "terrain.json").mkdir(parents=True)
    c = TerrainEditController(folder)
    statuses = []
    c.status_changed.connect(statuses.append)
    c.compose(base)
    c.save_to = "everywhere"
    c.add_edit(hill())
    pump(c)
    assert "Could not save terrain.json" in statuses[-1], statuses

    # Panel status keeps the save failure through bake statuses, clears after a good save, and is seeded.
    from fgcore.gui.widgets.terrain_editor_panel import TerrainEditorPanel
    panel = TerrainEditorPanel(c, lambda: base)
    assert "Could not save terrain.json" in panel._status_label.text()  # failure from before the panel existed
    c.add_edit(hill(id="h9", name="Hill 9", lat=13.5))  # save fails again, then "Updating terrain..."
    assert "Updating terrain..." in panel._status_label.text() and "Could not save" in panel._status_label.text()
    pump(c)
    assert "Could not save terrain.json" in panel._status_label.text()
    (folder / "terrain.json").rmdir()
    c.delete_edit("h9")  # the next save works
    pump(c)
    assert panel._status_label.text() == ""
    c.shutdown()

    # I2: removing an import while a bake is blocked mid-read must not break that bake. Deterministic: a
    # first bake maps the import file, then a second bake is held on an Event pair just before it reads
    # the import, remove_import runs, and the Event is released. The old close-always behaviour closed the
    # map, so the folder could be deleted and the held bake then failed to reopen the file.
    assert remove_during_bake(tmp / "i2", base, force_close=False) == []
    assert remove_during_bake(tmp / "i2b", base, force_close=True), "the check must fail on close-always"

    # I3: disabling the only layer tells consumers at once, even when the bake then fails.
    c = TerrainEditController(tmp / "i3")
    changes = []
    c.terrain_changed.connect(changes.append)
    c.compose(base)
    c.add_edit(hill())
    pump(c)
    assert isinstance(c.compose(base), LayeredTerrain)
    blocker = tmp / "i3-blocker"
    blocker.write_text("x", encoding="utf-8")
    c._baked_folder = blocker / "baked"  # noqa: SLF001 - make the next bake fail
    before = len(changes)
    c.set_enabled("h1", False)
    assert len(changes) == before + 1 and changes[-1] is None and c.compose(base) is base
    statuses = []
    c.status_changed.connect(statuses.append)
    pump(c)
    assert any("failed" in t.lower() for t in statuses) and c.compose(base) is base
    c.shutdown()

    # I4: unsafe import ids are refused at load and never deleted.
    folder = tmp / "i4"
    (folder / "imports" / "keep").mkdir(parents=True)
    entry = {"name": "x", "enabled": True, "files": ["a.flt"], "sources": [], "unit": "m", "offset_m": 0.0}
    ids = ["..", ".", "a/b", "C:\\x", "ok_1"]
    TerrainStore(folder).save([{**entry, "id": i} for i in ids], [])
    c = TerrainEditController(folder)
    assert [i["id"] for i in c.imports] == ["ok_1"]
    for bad in ids[:4]:
        try:
            c._import_dir(bad)  # noqa: SLF001
            raise AssertionError(bad)
        except ValueError:
            pass
        c.imports = [{**entry, "id": bad}]  # even if one got in, remove_import refuses to delete
        try:
            c.remove_import(bad)
        except ValueError:
            pass
    assert (folder / "imports" / "keep").is_dir() and folder.is_dir()
    c.shutdown()

    # I5: stray terrain_edits in a v4 file are reported, and a valid one loads as no edits.
    v4 = sc.build_scenario_dict("t", [], None, None, terrain_edits=[hill(slope_deg=95.0)])
    v4["schema_version"] = 4
    assert sc.validate_scenario_dict(v4) == ["terrain_edits[0]: 'slope_deg' must be > 0 and <= 89"]
    c = TerrainEditController(tmp / "i5")
    for bad in ([hill(slope_deg=95.0)], [hill(), hill()]):
        try:
            c.set_scenario_edits(bad)
            raise AssertionError("accepted")
        except ValueError:
            pass
    assert c.scenario_edits() == []
    c.shutdown()
    import fgcore.gui.main_window as mw
    mw.DEFAULT_DTED_FOLDER = main_checkout_dted()
    main = mw.MainWindow(db_path=str(tmp / "i5.sqlite3"))
    try:
        v4_ok = sc.build_scenario_dict("t", [], None, None, terrain_edits=[hill()])
        v4_ok["schema_version"] = 4
        main._populate_scenario(v4_ok)
        assert main._terrain.scenario_edits() == []
    finally:
        main._view3d.shutdown()
        main._mask_builder.shutdown()
        main._terrain.shutdown()

    # I6: the scenario save is atomic.
    import json as _json
    from unittest import mock
    target = tmp / "s6.fcscenario.json"
    sc.save_scenario_file(str(target), {"a": 1})
    assert _json.loads(target.read_text(encoding="utf-8")) == {"a": 1} and not Path(str(target) + ".tmp").exists()
    with mock.patch.object(sc.json, "dump", side_effect=RuntimeError("disk full")):
        try:
            sc.save_scenario_file(str(target), {"a": 2})
            raise AssertionError("no error")
        except RuntimeError:
            pass
    assert _json.loads(target.read_text(encoding="utf-8")) == {"a": 1} and not Path(str(target) + ".tmp").exists()


def check_final_fixes(tmp: Path, base):
    """The E2 final fix wave, controller level: one id never in both lists (I1), a removed import's files kept
    until the rebake without it lands (I2), a bake failure kept as state through a later save (I4), and a
    missing import warned about once (M1)."""
    import logging
    import numpy as np
    from fgcore.gui.terrain_edit_controller import TerrainEditController
    from fgcore.los.height_raster import write_height_raster

    h0 = base.height_m(13.335, 77.61)
    # I1: save the scenario with a hill, move the hill to Everywhere, then reopen the saved scenario (the
    # user discarded the move in the scenario). The hill must be applied once (60 m), not twice (120 m).
    c = TerrainEditController(tmp / "f1")
    statuses = []
    c.status_changed.connect(statuses.append)
    c.compose(base)
    c.add_edit(hill())
    pump(c)
    saved = c.scenario_edits()
    c.move_to("h1", "everywhere")
    pump(c)
    c.set_scenario_edits(saved)
    pump(c)
    assert [e["id"] for e in c.everywhere] == ["h1"] and c.scenario == [], (c.everywhere, c.scenario)
    assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 60.0)) < 0.5, c.compose(base).height_m(13.335, 77.61)
    assert "already in Everywhere" in statuses[-1], statuses[-3:]
    # The copies differ: the Everywhere one was renamed after the move, or the scenario copy has another
    # height. The scenario copy is still dropped (Everywhere wins): one copy, the ground rises once (+60 m).
    c.rename("h1", "Renamed")  # the next change clears the one-off note
    assert "already" not in statuses[-1], statuses[-1]
    pump(c)
    for reopened in (saved, [hill(height_m=10.0)]):
        c.set_scenario_edits(reopened)
        pump(c)
        ids = [e["id"] for e in c.everywhere + c.scenario]
        assert ids == ["h1"] and c.everywhere[0]["name"] == "Renamed", (c.everywhere, c.scenario)
        assert abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 60.0)) < 0.5, c.compose(base).height_m(13.335, 77.61)
        assert "already in Everywhere" in statuses[-1], statuses[-1]
    c.add_edit(hill(id="s1", name="Scenario hill", lat=13.5))
    c.undo()  # undo clears the one-off note too
    assert "already" not in statuses[-1], statuses[-1]
    c.set_scenario_edits([hill(id="s2", name="Scenario hill 2", lat=13.5)])
    # Every other path refuses or keeps ids apart: add_edit with a used id, move_to, undo/redo.
    try:
        c.add_edit(hill(name="again"))
        raise AssertionError("a used id was added")
    except ValueError:
        pass
    c.move_to("s2", "everywhere")
    c.undo()
    c.redo()
    ids = [e["id"] for e in c.everywhere + c.scenario]
    assert len(ids) == len(set(ids)), ids
    c.shutdown()

    # I2: with nothing holding the files, removing one of two imports keeps its folder until the rebake
    # lands; a read in between (a 10 Hz line-of-sight tick) works; then the folder is deleted.
    folder = tmp / "f2"
    c = TerrainEditController(folder)
    c.compose(base)
    for i, iid in enumerate(("aaaa", "bbbb")):
        (folder / "imports" / iid).mkdir(parents=True)
        write_height_raster(folder / "imports" / iid / "0.flt", np.full((11, 11), 100.0 * (i + 1), dtype=np.float32),
                            77.0 + i, 13.0, 0.01)
        c.add_import({"id": iid, "name": iid, "enabled": True, "files": ["0.flt"], "sources": [], "unit": "m",
                      "offset_m": 0.0})
    pump(c)
    assert c.compose(base).height_m(12.95, 77.05) == 100.0
    c.remove_import("aaaa")
    assert (folder / "imports" / "aaaa").is_dir(), "deleted while the terrain in use still reads it"
    assert c.compose(base).height_m(12.95, 77.05) == 100.0  # raised FileNotFoundError before the fix
    assert "imports/aaaa" in json.loads((folder / "terrain.json").read_text(encoding="utf-8"))["delete_later"]
    pump(c)
    assert not (folder / "imports" / "aaaa").exists() and c._store.delete_later == []  # noqa: SLF001
    assert abs(c.compose(base).height_m(12.95, 77.05) - base.height_m(12.95, 77.05)) < 1e-6
    # A disabled import is not read by anything, so it is deleted at once.
    c.set_import_enabled("bbbb", False)
    pump(c)
    c.remove_import("bbbb")
    assert not (folder / "imports" / "bbbb").exists()
    c.shutdown()

    # I4: a failed bake is kept as state: a later terrain.json save does not wipe it; the next bake clears it.
    c = TerrainEditController(tmp / "f4")
    statuses = []
    c.status_changed.connect(statuses.append)
    c.compose(base)
    blocker = tmp / "f4-blocker"
    blocker.write_text("x", encoding="utf-8")
    good, c._baked_folder = c._baked_folder, blocker / "baked"  # noqa: SLF001 - make the bake fail
    c.add_edit(hill())
    pump(c)
    assert c.bake_error().startswith("Terrain update failed") and "failed" in statuses[-1]
    c._save()  # noqa: SLF001 - any later terrain.json save emits _status("")
    assert "Terrain update failed" in statuses[-1], statuses[-1]
    c._baked_folder = good  # noqa: SLF001
    c.retry()
    assert c.bake_error() == ""
    pump(c)
    assert statuses[-1] == "" and abs(c.compose(base).height_m(13.335, 77.61) - (h0 + 60.0)) < 0.5
    c.shutdown()

    # M1: a missing import is warned about once, not on every terrain request.
    folder = tmp / "f5"
    TerrainStore(folder).save([{"id": "gone", "name": "g", "enabled": True, "files": ["0.flt"], "sources": [],
                                "unit": "m", "offset_m": 0.0}], [])
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    log = logging.getLogger("fgcore.gui.terrain_edit_controller")
    log.addHandler(handler)
    try:
        c = TerrainEditController(folder)
        for _ in range(100):
            c.compose(base)
        assert len(records) == 1, len(records)
        c.shutdown()
    finally:
        log.removeHandler(handler)


def check_panel(tmp: Path):
    """The Terrain Editor dock (task 8): menu, groups, tool values, settings editing, context menu, save place,
    undo/redo buttons and shortcuts, and the status line."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QComboBox, QLabel, QTreeWidget
    import fgcore.gui.main_window as mw
    mw.DEFAULT_DTED_FOLDER = main_checkout_dted()
    main = mw.MainWindow(db_path=str(tmp / "panel.sqlite3"))
    try:
        base = main._get_elevation_grid()
        c = main._terrain
        dock = main._docks["terrainEditorDock"]
        assert dock.objectName() == "terrainEditorDock" and not dock.isVisibleTo(main)
        from PySide6.QtWidgets import QMenu
        menu = next(m for m in main._menus["tools"].findChildren(QMenu) if m.title() == "Terrain")
        assert [a.text() for a in menu.actions()] == [
            "Terrain Editor", "Import Terrain...", "Download Region Scenery...", "Terrain Status..."]
        menu.actions()[0].trigger()
        main._view3d.open_at_start = False  # never start the real 3D viewer here
        main.show()
        APP.processEvents()
        assert dock.isVisible()
        panel = dock.widget().widget()
        tree = panel.findChild(QTreeWidget)

        def groups():
            return {tree.topLevelItem(i).text(0): tree.topLevelItem(i) for i in range(tree.topLevelItemCount())}

        def texts():
            return [(g.text(0), g.child(j).text(0)) for g in groups().values() for j in range(g.childCount())]

        assert [tree.topLevelItem(i).text(0) for i in range(3)] == ["Imports", "Everywhere", "This scenario"]
        labels = [w.text() for w in panel.findChildren(QLabel)]
        assert f"DTED tiles in use: {len(base.tiles)}" in labels

        # A tool shows its starting values and base width; the signal fires.
        seen = []
        panel.tool_changed.connect(seen.append)
        panel.set_tool("hill")
        assert seen == ["hill"] and panel.tool() == "hill"
        assert (panel._spins["height_m"].value(), panel._spins["top_width_m"].value(),
                panel._spins["slope_deg"].value()) == (50.0, 30.0, 25.0)
        assert "Base width: 244 m" in [w.text() for w in panel.findChildren(QLabel)]
        assert panel.tool_values()["height_m"] == 50.0

        # An added edit appears under This scenario, ticked; selecting it shows its numbers.
        c.add_edit(hill())
        pump(c)
        item = groups()["This scenario"].child(0)
        assert item.text(0) == "Hill 1" and item.checkState(0) == Qt.Checked and item.data(0, Qt.UserRole) == "h1"
        tree.setCurrentItem(item)
        assert c.selected_id == "h1" and panel._spins["height_m"].value() == 60.0
        # Typing 75 + Enter replaces the edit.
        spin = panel._spins["height_m"]
        spin.lineEdit().setText("75")
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)
        assert c.find("h1")[1]["height_m"] == 75.0
        # Focus-out without a change adds no undo step; a real change keeps the form (same widgets).
        undo_n, can_redo = len(c._undo), c.can_redo()
        slope = panel._spins["slope_deg"]
        panel._spins["height_m"].editingFinished.emit()
        slope.editingFinished.emit()
        assert len(c._undo) == undo_n and c.can_redo() == can_redo
        panel._spins["height_m"].lineEdit().setText("80")
        QTest.keyClick(panel._spins["height_m"], Qt.Key_Return)
        pump(c)
        assert c.find("h1")[1]["height_m"] == 80.0 and len(c._undo) == undo_n + 1
        assert panel._spins["slope_deg"] is slope and panel._spins["height_m"].value() == 80.0
        panel._spins["height_m"].lineEdit().setText("75")
        QTest.keyClick(panel._spins["height_m"], Qt.Key_Return)
        pump(c)
        # 95 degrees is refused: red, message in the tooltip, the controller keeps 25.
        spin = panel._spins["slope_deg"]
        spin.lineEdit().setText("95")
        QTest.keyClick(spin, Qt.Key_Return)
        assert c.find("h1")[1]["slope_deg"] == 25.0
        assert "e05050" in spin.styleSheet() and "slope_deg" in spin.toolTip() and "89" in spin.toolTip()
        assert panel._spins["slope_deg"] is spin  # the form was not rebuilt over the red field
        spin.lineEdit().setText("30")  # a second change on the kept form must not undo the first
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)
        assert c.find("h1")[1]["slope_deg"] == 30.0 and c.find("h1")[1]["height_m"] == 75.0
        spin.lineEdit().setText("25")
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)

        # Context menu: the six actions; Move to Everywhere moves the row.
        menu = panel.context_menu_for(groups()["This scenario"].child(0))
        assert [a.text() for a in menu.actions()] == [
            "Rename", "Move up", "Move down", "Zoom to", "Delete", "Move to Everywhere"]
        # Final fix I3: Zoom to fits the 2D map to the edit and, with the 3D View open, sends a pose camera.
        from fgcore.los import terrain_edits as te
        map_ = main._map_panel.map_view
        map_._zoom = 6.0
        map_.center_on(20.0, 80.0)
        cameras = []
        main._view3d.panel.camera_requested.connect(cameras.append)
        from unittest import mock
        with mock.patch.object(type(main._view3d), "is_open", new_callable=mock.PropertyMock, return_value=True):
            menu.actions()[3].trigger()
        w, s_, e, n = te.edit_bounds(c.find("h1")[1])
        lat, lon = map_.center_latlon()
        fit = map_._fit_zoom_for_bounds({"min_lat": s_, "max_lat": n, "min_lon": w, "max_lon": e})
        assert abs(lat - (s_ + n) / 2) < 1e-9 and abs(lon - (w + e) / 2) < 1e-9, (lat, lon)
        assert fit > 14 and map_._zoom == min(fit, map_._max_zoom_for_content()) > 6.0, (fit, map_._zoom)
        corner = map_._to_pixel(n, e)
        assert 0 <= corner.x() <= map_.width() and 0 <= corner.y() <= map_.height(), "the edit does not fit the view"
        assert cameras and cameras[-1]["mode"] == "pose" and abs(cameras[-1]["lat"] - (s_ + n) / 2) < 1e-9, cameras
        assert cameras[-1]["range_m"] >= 500.0 and cameras[-1]["alt_m"] > 100.0, cameras
        menu.actions()[-1].trigger()
        pump(c)
        assert [t for t in texts() if t[1] == "Hill 1"] == [("Everywhere", "Hill 1")]
        # Unticking disables the edit.
        groups()["Everywhere"].child(0).setCheckState(0, Qt.Unchecked)
        pump(c)
        assert c.find("h1")[1]["enabled"] is False

        # Where new edits go.
        assert panel._save_radios["scenario"].isChecked() and c.save_to == "scenario"
        panel._save_radios["everywhere"].setChecked(True)
        assert c.save_to == "everywhere"
        panel._save_radios["scenario"].setChecked(True)

        # Undo/Redo buttons (labelled in words, final fix) and Ctrl+Z / Ctrl+Y.
        assert panel._undo_button.text() == "Undo" and "Ctrl+Z" in panel._undo_button.toolTip()
        assert panel._redo_button.text() == "Redo" and "Ctrl+Y" in panel._redo_button.toolTip()

        def buttons():
            assert panel._undo_button.isEnabled() == c.can_undo() and panel._redo_button.isEnabled() == c.can_redo()
        buttons()
        main.activateWindow()
        panel._tree.setFocus()
        APP.processEvents()
        before = len(c._undo)
        QTest.keyClick(panel, Qt.Key_Z, Qt.ControlModifier)
        pump(c)
        assert len(c._undo) == before - 1 and c.can_redo()
        buttons()
        QTest.keyClick(panel, Qt.Key_Y, Qt.ControlModifier)
        pump(c)
        assert len(c._undo) == before and not c.can_redo()
        buttons()

        # Status line: Updating while a bake runs, then masks or nothing.
        c.add_edit(hill(id="h2", name="Hill 2", lat=13.4))
        assert panel._status_label.text() == "Updating terrain..."
        pump(c)
        assert panel._status_label.text() == ""
        panel.set_mask_progress(2, 5)
        assert panel._status_label.text() == "Masks rebuilding (2 of 5)"
        panel.set_mask_progress(0, 0)
        assert panel._status_label.text() == ""

        # Final fix I4: a failed bake shows a Retry button (only then); a later save keeps the failure shown;
        # Retry bakes again and the button goes.
        assert not panel._retry_button.isVisibleTo(panel)
        good = c._baked_folder  # noqa: SLF001
        blocker = tmp / "panel-blocker"
        blocker.write_text("x", encoding="utf-8")
        c._baked_folder = blocker / "baked"  # noqa: SLF001
        c.add_edit(hill(id="h3", name="Hill 3", lat=13.45))
        pump(c)
        assert panel._retry_button.isVisibleTo(panel) and "failed" in panel._status_label.text()
        c._save()  # noqa: SLF001 - a terrain.json save emits _status("")
        assert panel._retry_button.isVisibleTo(panel) and "failed" in panel._status_label.text()
        c._baked_folder = good  # noqa: SLF001
        panel._retry_button.click()
        pump(c)
        assert not panel._retry_button.isVisibleTo(panel) and panel._status_label.text() == ""
        assert c.find("h3") and isinstance(c.compose(base), LayeredTerrain)
        c.delete_edit("h3")
        pump(c)

        # Mask progress never sticks: a terrain reload and a finished marker both clear it.
        main._mask_batch.update({7, 8})
        main._mask_pending.update({7, 8})
        main._mask_progress(7)
        assert panel._status_label.text() == "Masks rebuilding (1 of 2)"
        main._mask_progress(8)
        assert panel._status_label.text() == "" and not main._mask_batch
        main._mask_batch.add(9)
        main._mask_pending.add(9)
        main._reload_terrain()
        assert panel._status_label.text() == "" and not main._mask_pending

        # Area edit on a kept form: later closures must use the stored edit, not the one the form was built from.
        area = {"id": "a1", "name": "Area 1", "enabled": True, "kind": "area", "operation": "raise",
                "points": [[13.3, 77.6], [13.3, 77.61], [13.31, 77.61], [13.31, 77.6]],
                "amount_m": 10.0, "blend_m": 20.0}
        c.add_edit(area)
        pump(c)
        spin = panel._spins["blend_m"]
        spin.lineEdit().setText("40")
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)
        assert panel._spins["blend_m"] is spin and c.find("a1")[1]["blend_m"] == 40.0
        combo = panel.findChild(QComboBox)
        combo.setCurrentText("set")
        pump(c)
        assert c.find("a1")[1]["operation"] == "set" and c.find("a1")[1]["blend_m"] == 40.0
        spin = panel._spins["level_m"]
        spin.lineEdit().setText("12")
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)
        spin = panel._spins["blend_m"]
        spin.lineEdit().setText("999999")  # refused: red
        QTest.keyClick(spin, Qt.Key_Return)
        assert "e05050" in spin.styleSheet()
        spin.lineEdit().setText("45")  # a good commit clears the red
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)
        assert spin.styleSheet() == ""
        from PySide6.QtWidgets import QPushButton
        spin = panel._spins["level_m"]
        spin.lineEdit().setText("33")
        QTest.keyClick(spin, Qt.Key_Return)
        pump(c)
        next(b for b in panel.findChildren(QPushButton) if b.text() == "Flatten").click()
        pump(c)
        stored = c.find("a1")[1]
        # Flatten built on the stored edit: the blend change made after the form was built survives (a stale
        # dict would bring back 40). The level is the measured mean, which already includes this edit.
        assert stored["operation"] == "set" and stored["blend_m"] == 45.0
        # Flatten measures the natural ground: an enabled "set" area far from the DTED, moved, then flattened,
        # gets the DTED mean inside the polygon at its new place, not the level it already sets.
        c.replace_edit("a1", {**c.find("a1")[1], "level_m": 800.0})
        c.move_edit("a1", 0.01, 0.01)
        pump(c)
        moved = c.find("a1")[1]
        import numpy as np
        la = np.linspace(13.31, 13.32, 21)
        lo = np.linspace(77.61, 77.62, 21)
        expect = float(np.nanmean(base.heights_m(*[m.ravel() for m in np.meshgrid(la, lo, indexing="ij")])))
        next(b for b in panel.findChildren(QPushButton) if b.text() == "Flatten").click()
        pump(c)
        got = c.find("a1")[1]["level_m"]
        assert abs(got - expect) < 0.5 and abs(got - 800.0) > 10, (got, expect)
        assert c.find("a1")[1]["blend_m"] == 45.0
        c.delete_edit("a1")
        pump(c)

        # Closing the dock returns to Select and tells the overlays.
        flags = []
        main.terrain_editing_changed.connect(flags.append)
        dock.hide()
        assert panel.tool() == "select" and flags == [False]
    finally:
        main._view3d.shutdown()
        main._mask_builder.shutdown()
        main._terrain.shutdown()


def check_map_tools(tmp: Path):
    """Task 9: the terrain tools and outlines on the 2D map, driven with Qt-synthesised mouse and key events
    on the MapView inside the offscreen app (never OS input)."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent, QPainter, QPicture
    from PySide6.QtTest import QTest
    import fgcore.gui.main_window as mw
    from fgcore.mapping.models import MapMarker, MarkerKind
    mw.DEFAULT_DTED_FOLDER = main_checkout_dted()
    (tmp / "maptools").mkdir()  # its own folder: terrain_user/ sits beside the database
    main = mw.MainWindow(db_path=str(tmp / "maptools" / "db.sqlite3"))
    try:
        c, panel, dock = main._terrain, main._terrain_panel, main._docks["terrainEditorDock"]
        map_ = main._map_panel.map_view
        ov = map_.terrain_overlay
        main._view3d.open_at_start = False  # never start the real 3D viewer here
        main.show()
        dock.show()
        APP.processEvents()
        assert ov.is_active()
        map_._zoom = 14.0
        map_.center_on(13.335, 77.61)
        APP.processEvents()
        cx, cy = map_.width() // 2, map_.height() // 2
        left = Qt.LeftButton

        def P(dx, dy):
            return QPoint(cx + dx, cy + dy)

        def click(dx, dy):
            QTest.mouseClick(map_, left, Qt.NoModifier, P(dx, dy))

        def latlon(dx, dy):
            return map_._to_latlon(QPointF(cx + dx, cy + dy))

        def send(kind, dx, dy, button, buttons):
            """A synthesised mouse event (the right-button drags QTest cannot express)."""
            pos = QPointF(cx + dx, cy + dy)
            QApplication.sendEvent(map_, QMouseEvent(kind, pos, map_.mapToGlobal(pos), button, buttons, Qt.NoModifier))

        def edits(kind):
            return [e for e in c.everywhere + c.scenario if e["kind"] == kind]

        # Hill: one click adds one hill at the clicked pixel.
        panel.set_tool("hill")
        click(0, 0)
        (hill_edit,) = edits("hill")
        lat, lon = latlon(0, 0)
        assert abs(hill_edit["lat"] - lat) < 1e-9 and abs(hill_edit["lon"] - lon) < 1e-9
        assert hill_edit["name"] == "Hill 1" and c.selected_id == hill_edit["id"]
        assert len(ov._outlines) == 1 and ov._outlines[0]["selected"]

        # Berm: three clicks, Backspace drops the last, one more click, Enter -> three points.
        panel.set_tool("berm")
        for dx in (-100, -60, -20):
            click(dx, -100)
        QTest.keyClick(map_, Qt.Key_Backspace)
        click(20, -100)
        assert not edits("berm")
        QTest.keyClick(map_, Qt.Key_Return)
        (berm,) = edits("berm")
        assert len(berm["points"]) == 3
        got = [tuple(p) for p in berm["points"]]
        want = [latlon(-100, -100), latlon(-60, -100), latlon(20, -100)]
        assert all(abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9 for a, b in zip(got, want))
        # A double-click finishes too (its first click adds the last point).
        click(-100, -140)
        click(-60, -140)
        # The sequence a real double-click delivers: press, release, double-click, release (QTest's own
        # mouseDClick sends a lone double-click event).
        click(-20, -140)
        send(QEvent.MouseButtonDblClick, -20, -140, left, left)
        send(QEvent.MouseButtonRelease, -20, -140, left, Qt.NoButton)
        assert len(edits("berm")) == 2 and len(edits("berm")[1]["points"]) == 3, (len(edits("berm")), ov._points, edits("berm")[-1]["points"])
        # A click on the previous point is the double-click guard's case: ignored.
        click(-100, -170)
        click(-95, -170)
        assert len(ov._points) == 1
        QTest.keyClick(map_, Qt.Key_Escape)
        assert not ov._points

        # Area: three points needed; Enter with two does nothing.
        panel.set_tool("area")
        click(-100, 60)
        click(-60, 60)
        QTest.keyClick(map_, Qt.Key_Return)
        assert not edits("area") and len(ov._points) == 2
        click(-80, 100)
        QTest.keyClick(map_, Qt.Key_Return)
        assert len(edits("area")) == 1 and len(edits("area")[0]["points"]) == 3

        # Esc: drops the points and keeps the tool; a second Esc returns to Select.
        panel.set_tool("berm")
        click(100, -100)
        click(140, -100)
        assert len(ov._points) == 2
        QTest.keyClick(map_, Qt.Key_Escape)
        assert not ov._points and panel.tool() == "berm"
        QTest.keyClick(map_, Qt.Key_Escape)
        assert panel.tool() == "select" and not ov.drawing_tool()
        assert len(edits("berm")) == 2

        # Brush: press, three moves, release = one entry with one stroke of >= 4 points and the panel's radius.
        panel.set_tool("brush")
        QTest.mousePress(map_, left, Qt.NoModifier, P(0, 120))
        for dx in (10, 20, 30):
            QTest.mouseMove(map_, P(dx, 120))
        QTest.mouseRelease(map_, left, Qt.NoModifier, P(30, 120))
        (brush,) = edits("brush")
        assert len(brush["strokes"]) == 1 and len(brush["strokes"][0]["path"]) >= 4
        assert brush["strokes"][0]["radius_m"] == panel.tool_values()["radius_m"]
        assert brush["strokes"][0]["level_m"] is None
        QTest.mousePress(map_, left, Qt.NoModifier, P(0, 150))
        for dx in (10, 20, 30):
            QTest.mouseMove(map_, P(dx, 150))
        QTest.mouseRelease(map_, left, Qt.NoModifier, P(30, 150))
        (brush,) = edits("brush")
        assert len(brush["strokes"]) == 2
        assert ov._radius_px(QPointF(cx, cy)) > 5  # the circle's size follows the radius in metres

        # Point: the new height starts at the ground height there (the user edits the number afterwards).
        panel.set_tool("point")
        click(0, -200)
        (point,) = edits("point")
        grid = main._get_elevation_grid()
        plat, plon = latlon(0, -200)
        assert abs(point["height_m"] - round(float(grid.height_m(plat, plon)), 1)) < 0.2, point

        # Final fix I5: a Flat pad starts level with the natural ground at the click (not 0 m above sea level),
        # from the 2D map and from the 3D View; a level the user typed for the tool is kept.
        panel.set_tool("pad")
        click(100, -200)
        (pad,) = edits("pad")
        plat, plon = latlon(100, -200)
        natural = float(main._elevation_grid.height_m(plat, plon))
        assert natural > 100 and abs(pad["level_m"] - round(natural, 1)) < 0.2, (pad["level_m"], natural)
        assert panel._values["pad"]["level_m"] == round(natural, 1)
        tlat, tlon = latlon(160, -200)
        main.view3d_terrain_gesture({"type": "terrain_gesture", "tool": "click", "points": [[tlat, tlon]]})
        assert abs(edits("pad")[-1]["level_m"] - round(float(main._elevation_grid.height_m(tlat, tlon)), 1)) < 0.2
        panel.set_tool("select")
        panel.set_tool("pad")
        spin = panel._spins["level_m"]
        spin.lineEdit().setText("123")
        QTest.keyClick(spin, Qt.Key_Return)
        click(220, -200)
        assert edits("pad")[-1]["level_m"] == 123.0, edits("pad")[-1]
        for e in edits("pad"):
            c.delete_edit(e["id"])
        # A "set" area starts at the natural mean ground inside its polygon (the Flatten button's level).
        panel.set_tool("area")
        panel._set_operation("set")
        for dx, dy in ((-260, 150), (-200, 150), (-230, 200)):
            click(dx, dy)
        QTest.keyClick(map_, Qt.Key_Return)
        area = edits("area")[-1]
        want = c.level_inside(area["points"], main._elevation_grid)
        assert area["operation"] == "set" and abs(area["level_m"] - round(want, 1)) < 0.2 and want > 100, (area, want)
        c.delete_edit(area["id"])
        panel._set_operation("raise")
        # M6: a brush path longer than the edit format allows is thinned, not refused.
        panel.set_tool("brush")
        n = len(edits("brush")[0]["strokes"]) if edits("brush") else 0
        long_path = [[13.30 + i * 1e-6, 77.60] for i in range(2500)]
        c.select(edits("brush")[0]["id"])
        main._on_terrain_gesture("brush", long_path)
        stroke = edits("brush")[0]["strokes"][-1]
        assert len(edits("brush")[0]["strokes"]) == n + 1 and len(stroke["path"]) == 2000
        assert stroke["path"][0] == long_path[0] and stroke["path"][-1] == long_path[-1]
        c.undo()
        panel.set_tool("select")

        # The 2D scale bar (final fix): 1, 2 or 5 x 10^n metres, 80 to 200 px long, in m below 1 km.
        from fgcore.gui.widgets.map_view import scale_bar_length
        from fgcore.mapping import web_mercator
        for zoom in (5.0, 9.0, 14.0, 17.5):
            mpp = web_mercator.meters_per_pixel(13.3, zoom)
            metres, label = scale_bar_length(mpp)
            mantissa = metres / 10 ** math.floor(math.log10(metres))
            assert 80 <= metres / mpp <= 200 and round(mantissa, 6) in (1.0, 2.0, 5.0), (zoom, metres, mpp)
            assert label == (f"{metres / 1000:g} km" if metres >= 1000 else f"{metres:g} m"), label
        assert scale_bar_length(web_mercator.meters_per_pixel(13.3, 17.5))[1].endswith(" m")
        assert scale_bar_length(web_mercator.meters_per_pixel(13.3, 5.0))[1].endswith(" km")

        # Select: a click on an outline selects; dragging its handle 50 px moves it; Delete removes it.
        panel.set_tool("select")
        c.select(None)
        vertex = map_._to_pixel(*next(o for o in ov._outlines if o["id"] == hill_edit["id"])["lines"][0]["points"][0])
        QTest.mouseClick(map_, left, Qt.NoModifier, vertex.toPoint())
        assert c.selected_id == hill_edit["id"]
        QTest.mousePress(map_, left, Qt.NoModifier, P(0, 0))
        for dx in (10, 25, 40, 50):
            QTest.mouseMove(map_, P(dx, 0))
        QTest.mouseRelease(map_, left, Qt.NoModifier, P(50, 0))
        moved = c.find(hill_edit["id"])[1]
        lat, lon = latlon(50, 0)
        assert abs(moved["lat"] - lat) < 1e-6 and abs(moved["lon"] - lon) < 1e-6, (moved, lat, lon)
        QTest.keyClick(map_, Qt.Key_Delete)
        assert c.find(hill_edit["id"]) is None and not edits("hill")

        # Panning: a right drag with a drawing tool, and a left drag on empty map with Select, both pan.
        panel.set_tool("berm")
        before = map_.center_latlon()
        send(QEvent.MouseButtonPress, 0, 0, Qt.RightButton, Qt.RightButton)
        send(QEvent.MouseMove, 60, 30, Qt.NoButton, Qt.RightButton)
        send(QEvent.MouseButtonRelease, 60, 30, Qt.RightButton, Qt.NoButton)
        assert map_.center_latlon() != before and not ov._points
        panel.set_tool("select")
        before = map_.center_latlon()
        send(QEvent.MouseButtonPress, 0, 250, left, left)
        send(QEvent.MouseMove, 40, 250, Qt.NoButton, left)
        send(QEvent.MouseButtonRelease, 40, 250, left, Qt.NoButton)
        assert map_.center_latlon() != before
        map_.center_on(13.335, 77.61)
        APP.processEvents()

        # Emitters: Select clicks one as before; a drawing tool does not (it draws instead).
        map_.set_markers([MapMarker(kind=MarkerKind.EMITTER_STATIC, name="E1", lat=latlon(0, 250)[0],
                                    lon=latlon(0, 250)[1], id=4242)])
        click(0, 250)
        assert map_.selected_marker_id() == 4242
        map_.set_selected_marker(None)
        panel.set_tool("hill")
        count = len(edits("hill"))
        click(0, 250)
        assert map_.selected_marker_id() is None and len(edits("hill")) == count + 1
        panel.set_tool("select")

        # Fix round 1 (P2): a quick second click or stroke arrives as a double-click event and counts as a press.
        panel.set_tool("hill")
        n = len(edits("hill"))
        click(-200, 200)
        send(QEvent.MouseButtonDblClick, -200, 200, left, left)
        send(QEvent.MouseButtonRelease, -200, 200, left, Qt.NoButton)
        assert len(edits("hill")) == n + 2
        panel.set_tool("brush")
        c.select(edits("brush")[0]["id"])  # new strokes join the selected brush entry
        strokes = len(edits("brush")[0]["strokes"])
        for first in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            send(first, 0, 180, left, left)
            for dx in (10, 20, 30):
                send(QEvent.MouseMove, dx, 180, Qt.NoButton, left)
            send(QEvent.MouseButtonRelease, 30, 180, left, Qt.NoButton)
        assert len(edits("brush")[0]["strokes"]) == strokes + 2
        # P4: every edit gets "Kind N", brush entries too.
        assert edits("brush")[0]["name"] == "Brush 1"
        # P5: an edit the validator refuses is not added; its reason reaches the panel's status line.
        panel.set_tool("hill")
        good = dict(panel._values["hill"])
        panel._values["hill"].update(height_m=3000.0, top_width_m=20000.0, slope_deg=5.0)
        n = len(edits("hill"))
        click(200, 200)
        assert len(edits("hill")) == n and "km across" in panel._status_label.text(), panel._status_label.text()
        panel._values["hill"].update(good)
        # I1: a drawing tool does not own the mouse while another placement (the route builder) is armed.
        panel.set_tool("berm")
        map_.set_armed_route_builder(False)
        assert not ov.is_live()
        before = map_.center_latlon()
        send(QEvent.MouseButtonPress, 0, 0, Qt.RightButton, Qt.RightButton)
        send(QEvent.MouseMove, 60, 30, Qt.NoButton, Qt.RightButton)
        send(QEvent.MouseButtonRelease, 60, 30, Qt.RightButton, Qt.NoButton)
        assert map_.center_latlon() == before
        from PySide6.QtGui import QContextMenuEvent
        import fgcore.gui.widgets.map_view as map_view_module
        from PySide6.QtWidgets import QMenu
        shown = []

        class RecordingMenu(QMenu):
            """A QMenu whose exec() records the action texts and returns at once (no modal popup)."""
            def exec(self, *args):
                shown.append([a.text() for a in self.actions()])
                return None
        real_menu = map_view_module.QMenu
        map_view_module.QMenu = RecordingMenu
        try:
            map_.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, P(0, 0), map_.mapToGlobal(P(0, 0))))
        finally:
            map_view_module.QMenu = real_menu
        assert shown and "Cancel Route" in shown[0], shown
        map_.set_armed_route_builder(None)
        assert ov.is_live()
        panel.set_tool("select")
        # P1: with 51 visible edits a repaint of an unchanged view comes from the cache and is much cheaper.
        from PySide6.QtGui import QImage
        import time as _time
        from fgcore.los import terrain_edits as te
        crowd = []
        for i in range(51):
            e = {**HILL, "id": f"x{i}", "name": f"Hill {i}", "lat": latlon(0, 0)[0], "lon": latlon(0, 0)[1]}
            e["lat"], e["lon"] = latlon(-300 + (i % 10) * 60, -150 + (i // 10) * 60)
            crowd.append({"id": e["id"], "name": e["name"], "selected": False, "handle": te.edit_handle(e),
                          "lines": te.edit_outline(e)})
        ov.set_outlines(crowd)
        image = QImage(map_.size(), QImage.Format_ARGB32)

        def paint_once() -> float:
            painter = QPainter(image)
            start = _time.perf_counter()
            ov.paint(painter)
            took = _time.perf_counter() - start
            painter.end()
            return took

        cold = paint_once()
        warm = min(paint_once() for _ in range(5))
        print(f"overlay paint, 51 edits: first {cold * 1000:.2f} ms, unchanged view {warm * 1000:.2f} ms")
        assert warm * 3 < cold, (cold, warm)
        main._refresh_terrain_outlines()

        # Outlines draw only while the panel is open; closed, clicks behave as before E2.
        def painted() -> int:
            picture = QPicture()
            painter = QPainter(picture)
            ov.paint(painter)
            painter.end()
            return picture.size()

        open_size = painted()
        assert open_size > 0
        dock.hide()
        APP.processEvents()
        assert not ov.is_active() and painted() < open_size and panel.tool() == "select"
        selected = c.selected_id
        outline = map_._to_pixel(*ov._outlines[0]["lines"][0]["points"][0]).toPoint()
        QTest.mouseClick(map_, left, Qt.NoModifier, outline)
        assert c.selected_id == selected
        # Closing the panel can resize the 2D Map dock, so click where the
        # marker is drawn now rather than at the old offset.
        e1 = next(m for m in map_._markers if m.id == 4242)
        QTest.mouseClick(map_, left, Qt.NoModifier, map_._to_pixel(e1.lat, e1.lon).toPoint())
        assert map_.selected_marker_id() == 4242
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
        check_fix_round_1(tmp, base)
        check_final_fixes(tmp, base)
        check_panel(tmp)
        check_map_tools(tmp)
    print("TERRAIN_EDITOR_UI_OK")
