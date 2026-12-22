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


def remove_during_bake(folder: Path, base, force_close: bool) -> list:
    """Runs the I2 scenario (see check_fix_round_1) and returns the errors the held bake hit. With
    force_close the controller is made to believe nothing is in flight, which restores the old
    close-always behaviour of remove_import (used to prove the check discriminates)."""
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
        if force_close:
            real_inflight = c._inflight  # noqa: SLF001
            c._inflight = 0  # noqa: SLF001 - old behaviour: close the cached rasters regardless
        c.remove_import("imp1")
        if force_close:
            c._inflight = real_inflight + 1  # noqa: SLF001 - undo the pretence (remove_import queued one bake)
        release.set()
        pump(c)
    finally:
        HeightRaster.grid_heights = original
        release.set()
    assert not any("failed" in t.lower() for t in statuses if not force_close), statuses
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

        # Undo/Redo buttons and Ctrl+Z / Ctrl+Y.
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
        check_panel(tmp)
    print("TERRAIN_EDITOR_UI_OK")
